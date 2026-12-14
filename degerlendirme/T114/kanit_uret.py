"""T114 kanıtı: uydurma değerli örnek Word dosyalarını üretir, temizler ve sonucu bu klasöre yazar.

Kullanım (depo kökünden):  python degerlendirme/T114/kanit_uret.py

Üretilenler (hepsi sentetik; kişi, büro ya da müvekkil bilgisi yok):
* ornek-izli.docx / ornek-izli-temiz.docx: yorum, izli değişiklik (bilerek bırakıldı), gizli metin, rsid, özel
  özellik, şablon ve yerel yol, belge değişkeni, veri bağlı içerik denetimi, küçük resim.
* ornek-ek.docx / ornek-ek-temiz.docx: aynıları izli değişiklik olmadan; ek olarak görsel (dosya adı taşıyan),
  düzenleme izni ve yazıcı ayarları.
* sonuc.json: her örnek için özgünün tam raporu, Claude'a giden maskeli rapor, temiz kopyanın raporu, özgünün
  SHA-256 özeti (temizlikten önce ve sonra) ve görünen metnin eşitliği.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))

from arthur_mask import temizlik  # noqa: E402
from tests.test_temizlik import _gorunur, ornek_docx  # noqa: E402

KLASOR = Path(__file__).resolve().parent


def main() -> int:
    sonuc = {}
    with tempfile.TemporaryDirectory() as gecici:
        gecici = Path(gecici)
        ornekler = {
            "ornek-izli.docx": (ornek_docx(izli=True), True),
            "ornek-ek.docx": (ornek_docx(izli=False, gorsel_yolu=gecici / "Gizli_Kisi_kimlik.png", ek=True), False),
        }
        for ad, (veri, izli) in ornekler.items():
            yol = KLASOR / ad
            for eski in KLASOR.glob(ad[:-5] + "-temiz*.docx"):
                eski.unlink()
            yol.write_bytes(veri)
            tam = temizlik.rapor(veri, ad)
            try:
                yazildi = temizlik.temiz_kopya_yaz(yol)
                onaysiz = "yazıldı"
            except temizlik.TemizlikHatasi as hata:
                onaysiz = f"yazılmadı: {hata}"
                yazildi = temizlik.temiz_kopya_yaz(yol, izli_birak=izli)  # avukat izli değişiklikleri bilerek bırakır
            yazildi_yol = yazildi["hedef"]
            ozet_once, ozet_sonra = yazildi["ozgun_sha256_once"], yazildi["ozgun_sha256_sonra"]
            temiz = yazildi_yol.read_bytes()
            sonuc[ad] = {
                "ozgun_rapor": tam,
                "claudea_giden_rapor": temizlik.maskeli_rapor(tam),
                "onaysiz_yazma": onaysiz,
                "temiz_kopya": yazildi_yol.name,
                "temiz_kopyanin_raporu": temizlik.rapor(temiz, yazildi_yol.name),
                "ozgun_sha256_once": ozet_once,
                "ozgun_sha256_sonra": ozet_sonra,
                "ozgun_diskte_degismedi": temizlik._ozet(yol.read_bytes()) == temizlik._ozet(veri),
                "gorunur_metin_ayni": _gorunur(temiz) == _gorunur(veri),
            }
    (KLASOR / "sonuc.json").write_text(json.dumps(sonuc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for ad, s in sonuc.items():
        print(ad, "→", s["temiz_kopya"], "| onaysız:", s["onaysiz_yazma"][:60], "| özgün değişmedi:",
              s["ozgun_diskte_degismedi"], "| görünen metin aynı:", s["gorunur_metin_ayni"],
              "| temiz kopyada bulgu:", s["temiz_kopyanin_raporu"]["bulgu_var"])
    shutil.rmtree(KLASOR / "__pycache__", ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
