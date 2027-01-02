"""Claude Desktop köprüsü: tek süreçte MCP (stdio) + yerel arayüz (HTTP) + model ön yüklemesi.

Claude Desktop bu süreci başlatır ve kapatır (K11). Claude'a verilen araçlar yalnız
maskeli metin döndürür; çözme yerelde yapılır ve gerçek değer araç sonucuna eklenmez.
"""

import argparse
import logging
import os
import sys
import threading
from typing import Optional

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import __version__
from .anahtar import ana_anahtar, kurtarma_kodu, ozel_izinler
from .depo import Depo
from .islem import Islem, IslemHatasi
from .sunucu import VARSAYILAN_PORT, YerelSunucu

gunluk = logging.getLogger("arthur_mask.kopru")

TALIMAT = (
    "ArthurMask, avukatın cihazında maskelenmiş belgeleri verir. Kurallar:\n"
    "1) Belgeyi yalnız arthur_mask_belge_getir ile al; kullanıcıdan ham belge isteme.\n"
    "2) {{TÜR-NN}} biçimindeki maske etiketlerini (ör. {{KİŞİ-01}}) harfi harfine koru; "
    "ek getirirken kesme işareti kullan: {{KİŞİ-01}}'in.\n"
    "3) Etiketlerin gerçek değerini tahmin etmeye ya da yeniden kurmaya çalışma.\n"
    "4) İçtihat/mevzuat araştırma sorgularına etiket yazma.\n"
    "5) Avukatın yüklediği belgeyi düzeltmek/revize etmek için arthur_mask_belgeyi_revize_et kullan: değişiklikler "
    "özgün düzene (çift sütunlu tablolar, biçim) Word izli değişiklik olarak işlenir. Her değişiklikte 'eski' metni "
    "belgeden birebir ve tek paragraf/hücre içinden kopyala; her değişikliğe tek cümlelik 'gerekce' yaz (Word'de yorum olarak görünür). Çift dilli belgede her iki dil sütununu da ayrı ayrı revize et.\n"
    "6) Yeni bir belge (görüş, cetvel, dilekçe) yazıyorsan arthur_mask_teslim kullan; Markdown tablo ve başlıklar "
    "Word'e tablo ve başlık olarak aktarılır. Kaynak belge çift dilliyse yeni belgeyi de aynı dillerde, iki sütunlu tabloyla yaz.\n"
    "7) Belge 'hazir' değilse avukattan ArthurMask'te incelemeyi tamamlamasını iste.\n"
    "8) Avukat sözleşmenin iki sürümünü (kendi özgün metni ve karşı tarafın yeni sürümü) karşılaştırmanı isterse "
    "arthur_mask_surumleri_karsilastir kullan: yalnız maskeli 'ne değişti' özeti gelir, izli değişiklikli Word dosyası "
    "avukatın ekranındadır. Risk yorumunu ve karşı öneriyi bu özete göre yaz; karşı öneriyi yeni sürüme izli değişiklik "
    "olarak işlemek için arthur_mask_belgeyi_revize_et'i yeni sürümün kimliğiyle kullan.\n"
    "9) Sözleşmenin iç tutarlılığı (tanımlı terimler, iç atıflar, taraf unvanları, çift dilli sütun farkları) için "
    "arthur_mask_tutarlilik_denetimi kullan; bulgular kurallarla bulunur, önceliklendir ve belge metniyle teyit et.\n"
    "10) Avukat bir Word dosyasını karşı tarafa göndermeden önce gizli bilgiden (belge özellikleri, yorumlar, izli "
    "değişiklik yazarları, gizli metin, şablon yolu) temizlemek isterse arthur_mask_gondermeden_once_temizle kullan: önce "
    "yaz=false ile raporu al ve avukata göster; kabul edilmemiş izli değişiklik varsa avukattan Word'de kabul ya da "
    "reddetmesini iste; avukat açıkça onaylarsa yaz=true ile çağır. Bu araç içeriği maskelemez."
)

# MCP araç işaretleri (annotations). İstemci salt okur işaretli araca kalıcı izin verebildiği için yazan araç salt
# okur görünmemeli. Her yanıt, hata dahil, Claude'a gitmeden önce yerel "Claude'a gidenler" kaydına eklenir
# (Islem.mcp_cikis, Depo.giden_kaydet); bu kayıt tutma yazımı salt okumayı bozmaz (aynı ilke masadaki
# al_masaya_yaz'da). Listeleme, getirme, karşılaştırma ve tutarlılık denetimi salt okurdur; revize ve teslim yeni
# cevap dosyası yazar. Hiçbiri silmez, ağa çıkmaz. Dört işaret açıkça verilir; tests/test_arac_isaretleri.py
# beklenen tabloyla denetler.
_OKUR = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
_YAZAR = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)


def sunucu_olustur(islem: Islem) -> MCPServer:
    mcp = MCPServer(name="arthur-mask", title="ArthurMask", version=__version__, instructions=TALIMAT)

    def _hata_sar(islev, *args, **kwargs):
        klasor = None
        try:
            klasor = islem.depo.aktif_dosya
            yanit = islev(*args, **kwargs)
        except IslemHatasi as hata:
            yanit = {"hata": str(hata)}
        except Exception as hata:  # noqa: BLE001 - istisna metni (dosya adı, belge parçası) Claude'a ve günlüğe gitmez
            gunluk.error("%s beklenmeyen hata: %s", islev.__name__, type(hata).__name__)
            yanit = {"hata": f"ArthurMask beklenmeyen bir hatayla karşılaştı ({type(hata).__name__}). "
                             "Avukattan ArthurMask'i yeniden başlatmasını isteyin."}
        # Her yanıt, hata iletileri dahil, Claude'a gitmeden önce çıkış kapısından geçer.
        return islem.mcp_cikis(islev.__name__, yanit, klasor)

    @mcp.tool(
        name="arthur_mask_belgeler",
        title="Maskeli belgeleri listele",
        description="Etkin dosyadaki maskelenmiş belgeleri listeler (kimlik, durum, etiket türleri). Gerçek değer içermez.",
        annotations=_OKUR,
    )
    def arthur_mask_belgeler() -> dict:
        return _hata_sar(islem.mcp_belgeler)

    @mcp.tool(
        name="arthur_mask_belge_getir",
        title="Maskeli belgeyi getir",
        description=(
            "Durumu 'hazir' olan maskeli belgenin metnini parça parça döndürür. "
            "Metindeki {{TÜR-NN}} etiketleri gerçek kişisel verinin yerini tutar ve aynen korunmalıdır."
        ),
        annotations=_OKUR,
    )
    def arthur_mask_belge_getir(kimlik: str, parca: int = 1) -> dict:
        return _hata_sar(islem.mcp_belge_getir, kimlik, parca)

    @mcp.tool(
        name="arthur_mask_belgeyi_revize_et",
        title="Yüklenen belgeyi düzeni koruyarak revize et",
        description=(
            "Avukatın yüklediği Word/UDF belgesine değişiklikleri işler; tablo, çift sütun ve biçim korunur. "
            "Word'de değişiklikler izli (kabul/ret edilebilir) olur. degisiklikler: [{'eski': belgedeki birebir metin "
            "(tek paragraf ya da hücre), 'yeni': yerine gelecek metin, 'gerekce': değişikliğin tek cümlelik gerekçesi (Word'de yorum olur; izli kipte, ana metinde), 'hepsi': true ise her geçişte}]. "
            "Etiketleri ({{KİŞİ-01}}) koru. Yanıtta gerçek değer bulunmaz."
        ),
        annotations=_YAZAR,
    )
    def arthur_mask_belgeyi_revize_et(kimlik: str, degisiklikler: list[dict], baslik: str = "revizyon", izli: bool = True) -> dict:
        return _hata_sar(islem.mcp_revize, kimlik, degisiklikler, baslik, izli)

    @mcp.tool(
        name="arthur_mask_teslim",
        title="Taslağı avukata teslim et",
        description=(
            "Etiketli nihai taslağı avukatın cihazına teslim eder; ArthurMask etiketleri yerelde çözer ve "
            "Word (docx), UYAP (udf) ya da metin (txt) olarak kaydeder. Yanıtta gerçek değer bulunmaz."
        ),
        annotations=_YAZAR,
    )
    def arthur_mask_teslim(metin: str, bicim: str = "docx", baslik: str = "cevap") -> dict:
        return _hata_sar(islem.mcp_teslim, metin, bicim, baslik)

    @mcp.tool(
        name="arthur_mask_surumleri_karsilastir",
        title="İki sürümü karşılaştır (maskeli özet)",
        description=(
            "Avukatın özgün Word belgesi ile karşı tarafın yeni sürümü arasındaki farkları maskeli bir 'ne değişti' "
            "listesi olarak döndürür (değişen, eklenen, silinen paragraflar ve tablo satırları; madde ve tablo yeriyle). "
            "Kimlik verilmezse dosyadaki son karşılaştırma kullanılır. İzli değişiklikli Word dosyası avukatın "
            "bilgisayarında açılır; bu yanıtta gerçek değer bulunmaz. Risk yorumu ve karşı öneri bu özete göre yazılır."
        ),
        annotations=_OKUR,
    )
    def arthur_mask_surumleri_karsilastir(ozgun: str = "", yeni: str = "", parca: int = 1) -> dict:
        return _hata_sar(islem.mcp_surum_karsilastir, ozgun, yeni, parca)

    @mcp.tool(
        name="arthur_mask_tutarlilik_denetimi",
        title="Sözleşmenin iç tutarlılık denetimi (maskeli rapor)",
        description=(
            "Hazır belgenin kurallarla, yerelde yapılmış iç tutarlılık raporu: tanımlanıp kullanılmayan ya da "
            "tanımlanmadan kullanılan terimler, var olmayan maddeye/fıkraya iç atıflar, taraf unvanı tutarsızlıkları ve "
            "çift dilli (iki sütunlu) belgelerde sütunlar arası madde numarası, tutar, oran, tarih farkları. Rapor "
            "maskelidir; avukat aynı raporu gerçek adlarla ArthurMask'te görür."
        ),
        annotations=_OKUR,
    )
    def arthur_mask_tutarlilik_denetimi(kimlik: str, parca: int = 1) -> dict:
        return _hata_sar(islem.mcp_tutarlilik, kimlik, parca)

    @mcp.tool(
        name="arthur_mask_gondermeden_once_temizle",
        title="Göndermeden önce gizli bilgiyi temizle (maskeleme yapmaz)",
        description=(
            "Avukatın karşı tarafa göndereceği kendi Word (.docx) dosyasındaki gizli bilgiyi raporlar ve, yaz=true ise, "
            "özgünün yanına '<ad>-temiz.docx' kopyasını yazar; özgün dosya değişmez. İÇERİĞİ MASKELEMEZ: görünen metin "
            "aynen kalır, yalnız belge özellikleri (yazar, şirket, şablon, tarihler, özel özellikler), yorumlar, izli "
            "değişikliklerin yazar ve tarihi, düzeltme kimlikleri (rsid), gizli metin, özel XML verisi, yerel ve şablon "
            "yolları temizlenir. dosya: etkin dosyadaki bir cevabın adı (arthur_mask_teslim / belgeyi_revize_et "
            "yanıtındaki 'dosya') ya da Word dosyasının tam yolu. Önce yaz=false ile raporu al ve avukata göster; "
            "yaz=true yalnız avukat açıkça onaylarsa. Kabul edilmemiş izli değişiklik varsa araç yazmaz: avukat Word'de "
            "kabul ya da reddeder; bilerek bırakmak isterse izli_degisiklikleri_birak=true. Yanıtta yalnız alan adları ve "
            "sayılar vardır; yazar adı, yol ve gizli metin bulunmaz."
        ),
    )
    def arthur_mask_gondermeden_once_temizle(dosya: str, yaz: bool = False, izli_degisiklikleri_birak: bool = False) -> dict:
        return _hata_sar(islem.mcp_temizle, dosya, yaz, izli_degisiklikleri_birak)

    return mcp


def _gunluk_ayarla() -> None:
    from .anahtar import uygulama_klasoru

    yol = uygulama_klasoru() / "kopru.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(yol, encoding="utf-8"), logging.StreamHandler(sys.stderr)],
    )
    for gurultulu in ("presidio-analyzer", "presidio_analyzer", "transformers", "gliner", "httpx"):
        logging.getLogger(gurultulu).setLevel(logging.WARNING)


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(prog="arthur-mask-kopru")
    ap.add_argument("--port", type=int, default=int(os.environ.get("ARTHUR_MASK_PORT", VARSAYILAN_PORT)))
    ap.add_argument("--yalniz-arayuz", action="store_true", help="MCP olmadan yalnız yerel arayüz (geliştirme)")
    args = ap.parse_args(argv)

    ozel_izinler()
    _gunluk_ayarla()
    anahtar = ana_anahtar()
    islem = Islem(Depo(anahtar))
    islem.motoru_arkaplanda_yukle()
    from . import guncelleme

    guncelleme.arkaplanda_denetle()
    silinen = islem.depo.temizle()
    if silinen:
        logging.info("Süresi dolan %s maskeli ara kopya silindi.", silinen)

    yerel = YerelSunucu(islem, port=args.port, kurtarma_kodu=kurtarma_kodu(anahtar), kopru=not args.yalniz_arayuz)
    islem.arayuz_adresi = yerel.adres

    if args.yalniz_arayuz:
        if not yerel.baslat():
            return 0  # arayüzü başka bir süreç sunuyor; boşta bekleyen ikinci bir süreç kalmaz
        print(f"ArthurMask arayüzü: {yerel.adres}  (durdurmak için Ctrl+C)", file=sys.stderr)
        try:
            yerel.devredildi.wait()  # Claude'un köprüsü isteyince arayüz ona geçer ve bu süreç kapanır
        except KeyboardInterrupt:
            pass
        yerel.durdur()
        return 0

    yerel.baslat_ya_da_devral()
    sunucu_olustur(islem).run("stdio")
    yerel.durdur()
    return 0


if __name__ == "__main__":
    sys.exit(main())
