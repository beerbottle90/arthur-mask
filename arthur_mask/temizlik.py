"""Göndermeden önce temizle: avukatın kendi (maskelenmemiş) Word dosyasındaki gizli bilgiyi raporlar ve, avukat
onaylarsa, yanına temiz bir kopya yazar. Özgün dosyaya dokunulmaz.

Bu bir maskeleme değildir: görünen metin (gövde, üst/alt bilgi, dipnot) aynen kalır. Temizlenen yalnız belgeyle
birlikte giden ve Word'de görünmeyen bilgidir:

* belge özellikleri (yazar, son kaydeden, şirket, yönetici, başlık, konu, anahtar sözcükler, yayımcı, katkıda
  bulunan, şablon, köprü tabanı, köprü adres listesi (`HLinks`), özel özellikler, oluşturma / değiştirme / yazdırma
  tarihi, düzeltme sayısı, toplam düzenleme süresi; CDATA, XML yorumu ya da başka önekle yazılmış olsalar da),
* yorumlar (metin, yazar, kişi listesi) ve yorumların gövdedeki imleri,
* izli değişikliklerin yazarı ve tarihi (değişiklikler kabul ya da reddedilmez; varsa avukatın açık onayı aranır;
  hücre ekleme, silme, birleştirme ve özel XML imi değişiklikleri dahil),
* düzeltme kimlikleri (`w:rsid*` öznitelikleri, `w:rsids` listesi, biçemlerdeki `w:rsid`), gizli metin (`w:vanish` ile doğrudan gizlenmiş run'ların metni),
* özel XML verisi (`customXml/`: belge yönetim sistemi ve SharePoint alanları) ve içerik denetimi veri bağları,
* yerel yollar, ağ paylaşımları; şablon, bağlı görsel, OLE bağlantısı, çerçeve, alt belge gibi köprü olmayan
  her dış ilişki (adresin şeması ne olursa olsun, SharePoint `https` dahil); belge değişkenleri; görsellerin alternatif metni ve dosya adı;
  küçük resim; yazıcı ayarları; düzenleme izinlerindeki kullanıcı adları; baş harfler ve hesap kimlikleri,
* çevrim içi videonun gömme kodu (`embeddedHtml`, video adresini taşır) ve değiştirilen bir dış adresi yineleyen
  öteki öznitelikler; Office eklentilerinin belgeye kaydettiği ayarlar (`word/webextensions/`).

Maskeli kopyanın temizliğiyle aynı kalıplar kullanılır (`docx._Ustveri`); burada yalnız ona eklenenler tanımlıdır.
Word dışı programların tek tırnaklı öznitelikleri önce çift tırnağa çevrilir (değer aynı kalır), böylece aynı kalıplar
onları da görür. Yazılan kopya yazılmadan önce yeniden raporlanır, ayrıca ElementTree ile bağımsız olarak taranır
(düzeltme kimliği, yazar adı, izli değişiklik tarihi, dış ilişki ve onu yineleyen öznitelik, köprü listesi, core.xml ve
app.xml'in her alanı, video gömme kodu, eklenti ayarı), görünen metni özgünle karşılaştırılır ve her
XML parçası ile her iç ilişki hedefi denetlenir; biri tutmazsa kopya yazılmaz.
"""

import hashlib
import html
import io
import os
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import unquote

from . import docx
from .dil import cevN
from .docx_agac import Oge, agac, oznitelik
from .sinirlar import arsiv_oku

_GOVDE = re.compile(r"^word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$")
_YORUM_PARCASI = re.compile(r"^word/(comments|commentsExtended|commentsIds|commentsExtensible|people)\.xml$")
_OZEL_XML_OGESI = re.compile(r"^customXml/item\d+\.xml$")
_ETIKET = re.compile(r"<[^>]+>")
_YORUM = re.compile(r"<w:comment\b[^>]*>")
_YORUM_IMI = re.compile(r"<w:comment(?:RangeStart|RangeEnd|Reference)\b[^>]*/>")
# WordprocessingML izli değişiklik öğeleri (ECMA-376 Kısım 1 §17.13.5): metin, taşıma, biçim, tablo, hücre ve özel XML
# imi değişiklikleri. Taşıma aralığı imleri (`moveFromRangeStart`, `moveToRangeStart`) bir taşımanın sınırıdır, taşınan
# içerik `moveFrom` / `moveTo` olarak zaten sayılır: yalnız yazarları alınır.
_IZLI = re.compile(r"<w:(?:ins|del|moveFrom|moveTo|rPrChange|pPrChange|tblPrChange|tblPrExChange|trPrChange|tcPrChange|"
                   r"sectPrChange|tblGridChange|numberingChange|cellIns|cellDel|cellMerge|"
                   r"customXml(?:Ins|Del|MoveFrom|MoveTo)RangeStart)\b[^>]*>")
_IZLI_ARALIK = re.compile(r"<w:move(?:From|To)RangeStart\b[^>]*>")
_RSID = re.compile(r'\sw:rsid\w*="[^"]*"')
_RSID_LISTESI = re.compile(r"<w:rsids\b(?:[^>]*/>|.*?</w:rsids>)", re.S)
_RSID_OGESI = re.compile(r"<w:rsid\b[^>]*/>")  # biçemlerdeki (styles.xml) düzeltme kimliği
_TARIH = re.compile(r'\s(?:w:date|w16du:dateUtc)="[^"]*"')
_VERI_BAGI = re.compile(r"<w:dataBinding\b[^>]*/>")
_CORE_EK = re.compile(r"<(cp:lastPrinted|cp:revision|dcterms:created|dcterms:modified)\b[^>]*>([^<]*)</\1>")
_CORE_DIGER = re.compile(r"(<((?:dc|cp|dcterms):\w+)\b[^>]*>)([^<]*)(</\2>)")  # adı bilinmeyen öteki özellikler
_CORE_KALABILIR = {"dc:language"}  # belge dili kimseyi tanıtmaz
_TOPLAM_SURE = re.compile(r"(<((?:\w+:)?TotalTime)>)([^<]*)(</\2>)")
# Belge özelliği parçalarında (docProps) CDATA ve XML yorumu: Word yazmaz; değer kalıpların göreceği düz metne çevrilir.
_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)
_XML_YORUMU = re.compile(r"<!--.*?-->", re.S)
# app.xml içinde değeri kalabilecek alanlar (sayılar, uygulama adı, ayarlar); öteki her alanda değer kalırsa kopya yazılmaz.
_APP_KALABILIR = {"Application", "AppVersion", "DocSecurity", "Pages", "Words", "Characters", "CharactersWithSpaces",
                  "Lines", "Paragraphs", "Slides", "Notes", "HiddenSlides", "MMClips", "PresentationFormat", "ScaleCrop",
                  "LinksUpToDate", "SharedDoc", "HyperlinksChanged", "HeadingPairs"}
# Office eklentisi (Word web eklentisi) ayarları: eklentinin belgeye kaydettiği değerler (kullanıcı, dosya kimliği olabilir).
_EKLENTI_PARCASI = re.compile(r"^word/webextensions/webextension\d*\.xml$")
_EKLENTI_AYARI = re.compile(r"<(?:\w+:)?property\b(?:[^>]*/>|[^>]*>.*?</(?:\w+:)?property>)", re.S)
_EKLENTI_KIMLIGI = re.compile(r'<(?:\w+:)?reference\b[^>]*\sid="([^"]*)"')
_EKLENTI_KIMLIGI_YEDEK = re.compile(r'<(?:\w+:)?webextension\b[^>]*\sid="([^"]*)"')
_VIDEO_KAYNAGI = re.compile(r"""\ssrc\s*=\s*["']([^"']+)""", re.I)
_OZNITELIK_DEGERI = re.compile(r'(\s([^\s=/>]+)=")([^"]*)(")')
_OVERRIDE = re.compile(r'<Override\b[^>]*\sPartName="([^"]*)"[^>]*/>')
_OZELLIK_ADI = re.compile(r'\sname="([^"]*)"')
_YEREL_YOL = re.compile(r'[A-Za-z]:\\|\\\\[^\\\s"]|file:/|/Users/|/home/', re.I)
_BELGE_DEGISKENI = re.compile(r"<w:docVar\b")
_DUZENLEME_IZNI = re.compile(r"<w:perm(?:Start|End)\b[^>]*/>")  # w:ed: izin verilen kullanıcının adı
_GORSEL_ADI = re.compile(r'(\sname=")([^"]*)(")')
_DOSYA_ADI_GIBI = re.compile(r"\.\w{2,5}$|[\\/]")
_YAZICI = re.compile(r"^word/printerSettings/")
_GIZLEYEN_BICEM = re.compile(r"<w:style\b(?:(?!</w:style>).)*?<w:rPr>(?:(?!</w:rPr>).)*?<w:vanish(?:\s*/>|\s+w:val=\"(?:1|true|on)\")",
                             re.S)
TEMIZ_GECERSIZ = "maskeli.invalid"  # docx._Ustveri yerel yolu buna çevirir
_ICERIK_ADRESI = re.compile(r"(?:https?|mailto):", re.I)  # gövde köprüsünde görünen içerik olarak kalan adresler
# Tek tırnaklı öznitelik (Word dışı üreticiler): CDATA, yorum ve işlem talimatı olduğu gibi kalır.
_ISARETLEME = re.compile(r"<!\[CDATA\[.*?\]\]>|<!--.*?-->|<[?!][^>]*>"
                         r"|<[A-Za-z_][^\s/>]*(?:\s+[^\s=/>]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*\s*/?>", re.S)
_OZNITELIK = re.compile(r"""(\s+)([^\s=/>]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_W15_NS = "{http://schemas.microsoft.com/office/word/2012/wordml}"
_W16DU_NS = "{http://schemas.microsoft.com/office/word/2023/wordml/word16du}"
_ILISKI_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"

# Arayüzde ve raporda görünen alan adları (sunucu Türkçe üretir, arayüz seçili dile çevirir).
_ALAN_ADLARI = {
    "dc:creator": cevN("Yazar"), "cp:lastModifiedBy": cevN("Son kaydeden"), "cp:keywords": cevN("Anahtar sözcükler"),
    "dc:description": cevN("Açıklama"), "dc:subject": cevN("Konu"), "dc:title": cevN("Başlık"),
    "cp:category": cevN("Kategori"), "cp:contentStatus": cevN("Durum"), "dc:identifier": cevN("Tanımlayıcı"),
    "cp:lastPrinted": cevN("Son yazdırma"), "cp:revision": cevN("Düzeltme sayısı"),
    "dcterms:created": cevN("Oluşturma tarihi"), "dcterms:modified": cevN("Son değiştirme tarihi"),
    "Company": cevN("Şirket"), "Manager": cevN("Yönetici"), "HyperlinkBase": cevN("Köprü tabanı"),
    "Template": cevN("Şablon"), "TotalTime": cevN("Toplam düzenleme süresi (dakika)"),
    "TitlesOfParts": cevN("Bölüm başlıkları"),
    "dc:publisher": cevN("Yayımcı"), "dc:contributor": cevN("Katkıda bulunan"),
    "HLinks": cevN("Köprü adres listesi"),
}


def _yerel_ad(ad: str) -> str:
    """`ep:Company` → `Company` (önek ne olursa olsun alan adı)."""
    return ad.rsplit(":", 1)[-1]


class TemizlikHatasi(Exception):
    pass


def _ac(veri: bytes, ad: str) -> List[Tuple[zipfile.ZipInfo, bytes]]:
    try:
        with zipfile.ZipFile(io.BytesIO(veri)) as zf:
            girdiler = arsiv_oku(zf, ad, TemizlikHatasi)
    except zipfile.BadZipFile as hata:
        raise TemizlikHatasi(cevN("{0} geçerli bir .docx değil (Word 97-2003 .doc ise .docx olarak kaydedin).")
                             .format(ad)) from hata
    if not any(b.filename == "word/document.xml" for b, _ in girdiler):
        raise TemizlikHatasi(cevN("{0} bir Word belgesi değil.").format(ad))
    return girdiler


def _tirnak_esitle(xml: str) -> str:
    """Etiketlerdeki tek tırnaklı öznitelikleri çift tırnağa çevirir (değer aynı kalır); `=` çevresindeki boşluk
    da kalkar. Word ve LibreOffice zaten bu biçimde yazar; değişmeyen belge aynı kalır."""
    def oznitelik(a: re.Match) -> str:
        deger = a.group(3) if a.group(3) is not None else a.group(4).replace('"', "&quot;")
        return f'{a.group(1)}{a.group(2)}="{deger}"'

    def etiket(m: re.Match) -> str:
        t = m.group(0)
        return t if t[1] in "?!" else _OZNITELIK.sub(oznitelik, t)
    return _ISARETLEME.sub(etiket, xml)


def _ozellik_xml_duzle(xml: str) -> str:
    """Belge özelliği parçasında XML yorumu silinir, CDATA kaçışlı düz metne çevrilir (değer aynı kalır). Word ikisini de
    yazmaz; değişmeyen belge aynı kalır."""
    return _CDATA.sub(lambda m: html.escape(m.group(1), quote=False), _XML_YORUMU.sub("", xml))


def _esitle(girdiler: List[Tuple[zipfile.ZipInfo, bytes]]) -> List[Tuple[zipfile.ZipInfo, bytes]]:
    sonuc = []
    for bilgi, veri in girdiler:
        if _xml_parcasi(bilgi.filename) or bilgi.filename == "[Content_Types].xml":
            try:
                xml = veri.decode("utf-8-sig")
            except UnicodeDecodeError:
                pass  # _metin anlaşılır hatayla durdurur
            else:
                yeni = _tirnak_esitle(xml)
                if bilgi.filename.startswith("docProps/"):
                    yeni = _ozellik_xml_duzle(yeni)
                if yeni != xml:
                    veri = yeni.encode("utf-8")
        sonuc.append((bilgi, veri))
    return sonuc


def _metin(veri: bytes, parca: str, ad: str) -> str:
    try:
        return veri.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise TemizlikHatasi(cevN("{0} içindeki {1} okunamadı; belge güvenle temizlenemiyor.").format(ad, parca)) from None


def _xml_parcasi(parca: str) -> bool:
    return parca.endswith(".xml") or parca.endswith(".rels")


def _gizli_runlar(kok: Oge, xml: str):
    """Biçimi doğrudan `w:vanish` olan run'lar (Word'de 'Gizli' yazı tipi seçeneği)."""
    for r in kok.torunlar("w:r"):
        rpr = r.cocuk("w:rPr")
        gizli = rpr.cocuk("w:vanish") if rpr else None
        if gizli is None:
            continue
        deger = oznitelik(xml, gizli, "w:val")
        if deger is not None and deger.lower() in ("0", "false", "off"):
            continue
        yield r


def _run_metni(xml: str, r: Oge, adlar=("w:t",)) -> str:
    return "".join(html.unescape(xml[c.ic_bas:c.ic_son]) for c in r.cocuklar if c.ad in adlar and not c.bos)


def _gorunur_metin(xml: str) -> str:
    """Gizli olmayan run'ların metni (izli silinen metin dahil: izli değişiklikler temizlikte değişmez)."""
    kok = agac(xml)
    gizli = {id(r) for r in _gizli_runlar(kok, xml)}
    return "".join(_run_metni(xml, r, ("w:t", "w:delText")) for r in kok.torunlar("w:r") if id(r) not in gizli)


def _iliski_sahibi(rels: str) -> str:
    """`word/_rels/document.xml.rels` → `word/document.xml`; paket ilişkileri (`_rels/.rels`) → ''."""
    klasor, dosya = posixpath.split(rels)
    return posixpath.join(posixpath.dirname(klasor), dosya[: -len(".rels")]) if dosya != ".rels" else ""


def _iliski_hedefi(rels: str, hedef: str) -> str:
    hedef = html.unescape(hedef).split("#")[0]
    if hedef.startswith("/"):
        return hedef.lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(_iliski_sahibi(rels)), hedef))


def _ozellik_degeri(xml: str, m: re.Match) -> str:
    return html.unescape(xml[m.end(1):m.start(3)]).strip()


# -- rapor ------------------------------------------------------------------------------------------------------
def _rapor(girdiler: List[Tuple[zipfile.ZipInfo, bytes]], ad: str) -> Dict:
    parcalar = {b.filename: v for b, v in girdiler}
    metinler = {p: _metin(v, p, ad) for p, v in parcalar.items() if _xml_parcasi(p)}
    bos = ""

    ozellikler: List[Dict[str, str]] = []
    core = metinler.get("docProps/core.xml", bos)
    for m in docx._CORE_TEMIZLE.finditer(core):
        if _ozellik_degeri(core, m):
            ozellikler.append({"alan": _ALAN_ADLARI[m.group(2)], "deger": _ozellik_degeri(core, m)})
    for m in _CORE_EK.finditer(core):
        if m.group(2).strip():
            ozellikler.append({"alan": _ALAN_ADLARI[m.group(1)], "deger": html.unescape(m.group(2).strip())})
    for m in _CORE_DIGER.finditer(core):
        if m.group(2) not in _ALAN_ADLARI and m.group(2) not in _CORE_KALABILIR and m.group(3).strip():
            ozellikler.append({"alan": cevN("Öteki belge özelliği: {0}").format(m.group(2)),
                               "deger": html.unescape(m.group(3).strip())})
    app = metinler.get("docProps/app.xml", bos)
    for m in docx._APP_TEMIZLE.finditer(app):
        if _ozellik_degeri(app, m):
            ozellikler.append({"alan": _ALAN_ADLARI[_yerel_ad(m.group(2))], "deger": _ozellik_degeri(app, m)})
    for m in _TOPLAM_SURE.finditer(app):
        if m.group(3).strip() not in ("", "0"):
            ozellikler.append({"alan": _ALAN_ADLARI["TotalTime"], "deger": m.group(3).strip()})
    for m in docx._APP_BASLIKLAR.finditer(app):
        basliklar = [html.unescape(t.group(0)[t.end(1) - t.start(0):t.start(2) - t.start(0)]).strip()
                     for t in docx._VT_METIN.finditer(m.group(0))]
        if any(basliklar):
            ozellikler.append({"alan": _ALAN_ADLARI["TitlesOfParts"], "deger": "; ".join(b for b in basliklar if b)})
    for m in docx._HLINKS.finditer(app):
        adresler = [html.unescape(t.group(0)[t.end(1) - t.start(0):t.start(2) - t.start(0)]).strip()
                    for t in docx._VT_METIN.finditer(m.group(0))]
        if any(adresler):
            ozellikler.append({"alan": _ALAN_ADLARI["HLinks"], "deger": "; ".join(a for a in adresler if a)})
    ozel = metinler.get("docProps/custom.xml", bos)
    for m in docx._OZEL_OZELLIK.finditer(ozel):
        ozellik_adi = _OZELLIK_ADI.search(m.group(0))
        deger = html.unescape("".join(docx._METIN_DUGUMU.findall(m.group(0)))).strip()
        ozellikler.append({"alan": cevN("Özel özellik: {0}").format(html.unescape(ozellik_adi.group(1)) if ozellik_adi else "?"),
                           "deger": deger, "ozel": True})

    yorum_yazarlari: List[str] = []
    yorum_sayisi = 0
    for etiket in _YORUM.findall(metinler.get("word/comments.xml", bos)):
        yorum_sayisi += 1
        yazar = docx._YAZAR.search(etiket)
        if yazar and html.unescape(yazar.group(2)) not in yorum_yazarlari:
            yorum_yazarlari.append(html.unescape(yazar.group(2)))

    izli_yazarlari: List[str] = []
    izli_sayisi = rsid_sayisi = gizli_run = gizli_karakter = 0
    gizli_ornekler: List[str] = []
    for p, xml in metinler.items():
        if not p.startswith("word/") or _YORUM_PARCASI.match(p):
            continue
        izler = _IZLI.findall(xml)
        izli_sayisi += len(izler)
        for etiket in izler + _IZLI_ARALIK.findall(xml):
            yazar = docx._YAZAR.search(etiket)
            if yazar and html.unescape(yazar.group(2)) not in izli_yazarlari:
                izli_yazarlari.append(html.unescape(yazar.group(2)))
        rsid_sayisi += sum(len(_RSID.findall(e)) for e in _ETIKET.findall(xml))
        for m in _RSID_LISTESI.finditer(xml):
            rsid_sayisi += m.group(0).count("<w:rsid ") + m.group(0).count("<w:rsidRoot ")
        rsid_sayisi += len(_RSID_OGESI.findall(_RSID_LISTESI.sub("", xml)))
        if _GOVDE.match(p):
            kok = agac(xml)
            for r in _gizli_runlar(kok, xml):
                metin = _run_metni(xml, r)
                if metin:
                    gizli_run += 1
                    gizli_karakter += len(metin)
                    if len(gizli_ornekler) < 3:
                        gizli_ornekler.append(metin[:80])

    yollar: List[Dict[str, str]] = []
    for p, xml in metinler.items():
        if not p.endswith(".rels"):
            continue
        for etiket in docx._ILISKI.findall(xml):
            hedef = docx._HEDEF.search(etiket)
            if 'TargetMode="External"' not in etiket or not hedef:
                continue
            url = html.unescape(hedef.group(2))
            tur = (docx._TUR.search(etiket) or [None, ""])[1]
            # Gövde köprüsünün web ve e-posta adresi görünen içeriktir; öteki her dış ilişki (şablon, bağlı görsel,
            # OLE, çerçeve, alt belge) şemasına bakılmadan raporlanır ve kopyada değiştirilir.
            if url == TEMIZ_GECERSIZ or (tur.endswith("/hyperlink") and _ICERIK_ADRESI.match(url)):
                continue
            yollar.append({"tur": cevN("Şablon yolu") if tur.endswith("/attachedTemplate")
                           else cevN("Yerel dosya bağlantısı") if tur.endswith("/hyperlink")
                           else cevN("Dış kaynak yolu"), "deger": url})
    for p, xml in metinler.items():
        if not p.startswith("word/"):
            continue
        for etiket in docx._WEB_VIDEO.findall(xml):
            for m in docx._GOMULU_HTML.finditer(etiket):
                gomulu = html.unescape(m.group(1)).strip()
                if gomulu:
                    kaynak = _VIDEO_KAYNAGI.search(gomulu)
                    yollar.append({"tur": cevN("Çevrim içi video adresi"),
                                   "deger": kaynak.group(1) if kaynak else gomulu[:200]})

    diger: List[Dict] = []
    if any(docx._KUCUK_RESIM.match(p) for p in parcalar):
        diger.append({"alan": cevN("Küçük resim (ilk sayfanın görüntüsü)"), "sayi": 1})
    degisken = sum(len(_BELGE_DEGISKENI.findall(m.group(0)))
                   for m in docx._BELGE_DEGISKENLERI.finditer(metinler.get("word/settings.xml", bos)))
    if degisken:
        diger.append({"alan": cevN("Belge değişkenleri"), "sayi": degisken})
    alt_metin = kimlik = gorsel_adi = izin = 0
    for p, xml in metinler.items():
        if not p.startswith("word/") or _YORUM_PARCASI.match(p):
            continue
        for etiket in docx._ALT_METNI_OLAN.findall(xml):
            alt_metin += sum(1 for m in docx._ALT_METIN.finditer(etiket) if etiket[m.end(1):m.start(2)].strip())
            gorsel_adi += sum(1 for m in _GORSEL_ADI.finditer(etiket) if _DOSYA_ADI_GIBI.search(m.group(2)))
        izin += len(_DUZENLEME_IZNI.findall(xml))
        kimlik += sum(1 for m in docx._BAS_HARFLER.finditer(xml) if xml[m.end(1):m.start(2)])
        kimlik += sum(1 for m in docx._KISI_KIMLIGI.finditer(xml) if xml[m.end(1):m.start(2)])
    if alt_metin:
        diger.append({"alan": cevN("Görsellerin alternatif metni"), "sayi": alt_metin})
    if gorsel_adi:
        diger.append({"alan": cevN("Görsel dosya adları"), "sayi": gorsel_adi})
    if izin:
        diger.append({"alan": cevN("Düzenleme izinleri (kullanıcı adı)"), "sayi": izin})
    yazici = sum(1 for p in parcalar if _YAZICI.match(p))
    if yazici:
        diger.append({"alan": cevN("Yazıcı ayarları (yazıcı adı)"), "sayi": yazici})
    if kimlik:
        diger.append({"alan": cevN("Baş harfler ve hesap kimlikleri"), "sayi": kimlik})
    eklentiler: List[str] = []
    eklenti_ayari = 0
    for p, xml in sorted(metinler.items()):
        if _EKLENTI_PARCASI.match(p):
            sayi = len(_EKLENTI_AYARI.findall(xml))
            if sayi:
                eklenti_ayari += sayi
                kim = _EKLENTI_KIMLIGI.search(xml) or _EKLENTI_KIMLIGI_YEDEK.search(xml)
                kim = html.unescape(kim.group(1)) if kim else "?"
                if kim not in eklentiler:
                    eklentiler.append(kim)
    if eklenti_ayari:
        # Eklentinin kimliği yalnız avukatın ekranına (deger); Claude'a giden raporda yalnız alan adı ve sayı.
        diger.append({"alan": cevN("Office eklentisi ayarları"), "sayi": eklenti_ayari, "deger": "; ".join(eklentiler)})

    ozel_xml = sum(1 for p in parcalar if _OZEL_XML_OGESI.match(p))

    uyarilar: List[str] = []
    if izli_sayisi:
        uyarilar.append(cevN("Belgede kabul edilmemiş {0} izli değişiklik var: karşı taraf silinen ve eklenen metni görür. "
                             "Göndermeden önce Word'de kabul edin ya da reddedin; ArthurMask değişiklikleri kendiliğinden "
                             "kabul etmez.").format(izli_sayisi))
    alan_yolu = sum(1 for p, xml in metinler.items() if _GOVDE.match(p)
                    for desen in (docx._ALAN_KODU, docx._OZNITELIK_METNI)
                    for m in desen.finditer(xml) if _YEREL_YOL.search(html.unescape(m.group(2))))
    if alan_yolu:
        uyarilar.append(cevN("{0} alan kodunda bu bilgisayardaki bir dosya yolu geçiyor. Alan kodu belgenin içeriğidir ve "
                             "temizlenmez; Word'de alan kodlarını gösterip kontrol edin.").format(alan_yolu))
    if _GIZLEYEN_BICEM.search(metinler.get("word/styles.xml", bos)):
        uyarilar.append(cevN("Bazı biçemler metni gizliyor. Biçemle gizlenen metin temizlenmez; Word'de gizli metni "
                             "gösterip kontrol edin."))
    if "<w:mailMerge" in metinler.get("word/settings.xml", bos):
        uyarilar.append(cevN("Belge bir adres mektup birleştirme belgesi; veri kaynağının bağlantı bilgisi ve sorgusu "
                             "temizlenmez. Göndermeden önce Word'de birleştirmeyi normal belgeye çevirin."))
    gorsel = sum(1 for p in parcalar if p.startswith("word/media/"))
    if gorsel:
        uyarilar.append(cevN("Belgede {0} görsel var; görsellerin kendi içindeki bilgiler (fotoğrafın çekildiği yer, "
                             "cihaz, yazar) temizlenmez.").format(gorsel))
    gomulu = sum(1 for p in parcalar if p.startswith("word/embeddings/"))
    if gomulu:
        uyarilar.append(cevN("Belgede {0} gömülü nesne var (Excel tablosu gibi); gömülü dosyaların içindeki bilgiler "
                             "temizlenmez.").format(gomulu))
    if any(p.startswith("word/glossary/") for p in parcalar):
        uyarilar.append(cevN("Belgede yapı taşları (Hızlı Bölümler) var; içlerindeki metin temizlenmez."))

    bulgu = bool(ozellikler or yorum_sayisi or izli_sayisi or rsid_sayisi or gizli_run or ozel_xml or yollar or diger)
    return {
        "ad": ad,
        "ozellikler": ozellikler,
        "yorumlar": {"sayi": yorum_sayisi, "yazarlar": yorum_yazarlari},
        "izli": {"sayi": izli_sayisi, "yazarlar": izli_yazarlari},
        "rsid": {"sayi": rsid_sayisi},
        "gizli_metin": {"sayi": gizli_run, "karakter": gizli_karakter, "ornekler": gizli_ornekler},
        "ozel_xml": {"sayi": ozel_xml},
        "yollar": yollar,
        "diger": diger,
        "uyarilar": uyarilar,
        "bulgu_var": bulgu,
    }


def rapor(veri: bytes, ad: str) -> Dict:
    """Gerçek değerlerle tam rapor: yalnız avukatın ekranına (yerel arayüz) gider."""
    return _rapor(_esitle(_ac(veri, ad)), ad)


def maskeli_rapor(r: Dict) -> Dict:
    """Claude'a giden rapor: alan adları ve sayılar; değer, yazar adı, yol ve gizli metin yok."""
    turler: Dict[str, int] = {}
    for y in r["yollar"]:
        turler[y["tur"]] = turler.get(y["tur"], 0) + 1
    # Özel özelliğin adı da avukatın yazdığı metindir (ör. müvekkil adı): Claude'a yalnız sayısı gider.
    ozel = [o for o in r["ozellikler"] if o.get("ozel")]
    alanlar = [o["alan"] for o in r["ozellikler"] if not o.get("ozel")]
    if ozel:
        alanlar.append(f"özel özellik ({len(ozel)})")
    return {
        "belge_ozellikleri": alanlar,
        "yorum": {"sayi": r["yorumlar"]["sayi"], "yazar_sayisi": len(r["yorumlar"]["yazarlar"])},
        "kabul_edilmemis_izli_degisiklik": {"sayi": r["izli"]["sayi"], "yazar_sayisi": len(r["izli"]["yazarlar"])},
        "duzeltme_kimligi_rsid": r["rsid"]["sayi"],
        "gizli_metin": {"run": r["gizli_metin"]["sayi"], "karakter": r["gizli_metin"]["karakter"]},
        "ozel_xml_parcasi": r["ozel_xml"]["sayi"],
        "sablon_ve_dis_yollar": turler,
        "diger": {d["alan"]: d["sayi"] for d in r["diger"]},
        "uyarilar": r["uyarilar"],
        "bulgu_var": r["bulgu_var"],
    }


# -- temiz kopya --------------------------------------------------------------------------------------------------
def _gizli_metni_sil(xml: str) -> str:
    kok = agac(xml)
    araliklar = [(c.ic_bas, c.ic_son) for r in _gizli_runlar(kok, xml) for c in r.cocuklar if c.ad == "w:t" and not c.bos]
    for bas, son in sorted(araliklar, reverse=True):
        xml = xml[:bas] + xml[son:]
    return xml


def _etiketlerde(desen: re.Pattern, yeni: str, xml: str) -> str:
    """Öznitelik kalıbını yalnız etiketlerin içinde uygular (metin düğümüne dokunmaz)."""
    return _ETIKET.sub(lambda m: desen.sub(yeni, m.group(0)), xml)


def _iliskileri_ayikla(rels: str, xml: str, kaldirilan: set) -> str:
    def ayikla(m: re.Match) -> str:
        etiket = m.group(0)
        hedef = docx._HEDEF.search(etiket)
        if not hedef or 'TargetMode="External"' in etiket:
            return etiket
        return "" if _iliski_hedefi(rels, hedef.group(2)) in kaldirilan else etiket
    return docx._ILISKI.sub(ayikla, xml)


def _adres_kalibi(adres: str) -> str:
    """Karşılaştırma biçimi: kaçışsız, yüzde kodu çözülmüş, küçük harf. Kısa ya da yolsuz adres (ör. `a.png`) boş döner:
    öznitelikte rastlantıyla geçebilir."""
    duz = unquote(html.unescape(adres or "")).strip().lower()
    return duz if len(duz) >= 10 and ("/" in duz or "\\" in duz) else ""


def _adres_yinelemesi(a: re.Match, cikan: set) -> str:
    """Değiştirilen bir dış adresi yineleyen öznitelik değeri `maskeli.invalid` olur. Alan kodu (`w:instr`) içeriktir,
    kalır (yerel yol için uyarı verilir)."""
    if a.group(2) == "w:instr":
        return a.group(0)
    deger = unquote(html.unescape(a.group(3))).lower()
    return a.group(1) + TEMIZ_GECERSIZ + a.group(4) if any(c in deger for c in cikan) else a.group(0)


def temizle(veri: bytes, ad: str, izli_birak: bool = False) -> Tuple[bytes, Dict]:
    """Temiz kopyanın baytları ve özgünün raporu. Kabul edilmemiş izli değişiklik varsa `izli_birak` olmadan
    yazılmaz: değişiklikler kendiliğinden kabul ya da reddedilmez."""
    girdiler = _esitle(_ac(veri, ad))
    once = _rapor(girdiler, ad)
    if once["izli"]["sayi"] and not izli_birak:
        raise TemizlikHatasi(cevN("Belgede kabul edilmemiş izli değişiklik var. Önce Word'de kabul edin ya da reddedin; "
                                  "değişiklikleri bilerek bırakacaksanız bunu onaylayın."))

    adlar = [b.filename for b, _ in girdiler]
    kaldirilan = {p for p in adlar if _YORUM_PARCASI.match(p) or p.startswith("customXml/") or docx._KUCUK_RESIM.match(p)
                  or _YAZICI.match(p)}
    kaldirilan |= {p for p in adlar if p.endswith(".rels") and _iliski_sahibi(p) in kaldirilan}
    ustveri = docx._Ustveri(None, (), mailto_koru=True)
    # Kopyada değiştirilen dış adresler; Word'ün bir öznitelikte yinelediği aynısı da (ör. video gömme kodu) değişir.
    cikan = {_adres_kalibi(y["deger"]) for y in once["yollar"]} - {""}

    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as zf:
        for bilgi, icerik in girdiler:
            p = bilgi.filename
            if p in kaldirilan:
                continue
            if p == "[Content_Types].xml":
                xml = _metin(icerik, p, ad)
                xml = _OVERRIDE.sub(lambda m: "" if html.unescape(m.group(1)).lstrip("/") in kaldirilan else m.group(0), xml)
                icerik = xml.encode("utf-8")
            elif p.endswith(".rels"):
                xml = _metin(ustveri.parca(p, icerik), p, ad)
                icerik = _iliskileri_ayikla(p, xml, kaldirilan).encode("utf-8")
            elif p.startswith("word/") and p.endswith(".xml"):
                if _GOVDE.match(p):
                    xml = ustveri.govde(_gizli_metni_sil(_metin(icerik, p, ad)))
                else:
                    xml = _metin(ustveri.parca(p, icerik), p, ad)
                xml = _YORUM_IMI.sub("", xml)
                xml = _VERI_BAGI.sub("", xml)
                xml = _DUZENLEME_IZNI.sub("", xml)
                xml = docx._ALT_METNI_OLAN.sub(lambda m: _GORSEL_ADI.sub(
                    lambda a: a.group(1) + ("Resim" if _DOSYA_ADI_GIBI.search(a.group(2)) else a.group(2)) + a.group(3),
                    m.group(0)), xml)
                if _EKLENTI_PARCASI.match(p):
                    xml = _EKLENTI_AYARI.sub("", xml)
                if cikan:
                    xml = _ETIKET.sub(lambda m: _OZNITELIK_DEGERI.sub(lambda a: _adres_yinelemesi(a, cikan), m.group(0)), xml)
                xml = _etiketlerde(_RSID, "", xml)
                xml = _etiketlerde(_TARIH, "", xml)
                xml = _RSID_OGESI.sub("", _RSID_LISTESI.sub("", xml))
                icerik = xml.encode("utf-8")
            elif p.startswith("docProps/") and p.endswith(".xml"):
                xml = _metin(ustveri.parca(p, icerik), p, ad)
                if p == "docProps/core.xml":
                    xml = _CORE_EK.sub("", xml)
                    xml = _CORE_DIGER.sub(lambda m: m.group(0) if m.group(2) in _CORE_KALABILIR
                                          else m.group(1) + m.group(4), xml)
                elif p == "docProps/app.xml":
                    xml = _TOPLAM_SURE.sub(r"\g<1>0\4", xml)
                icerik = xml.encode("utf-8")
            zf.writestr(bilgi, icerik)
    cikti = tampon.getvalue()
    _dogrula(girdiler, cikti, once, ad)
    return cikti, once


def _dogrula(girdiler, cikti: bytes, once: Dict, ad: str) -> None:
    """Kopya yazılmadan önce: kalan bulgu yok, görünen metin aynı, XML parçaları ve iç ilişki hedefleri sağlam."""
    sonra_girdiler = _ac(cikti, ad)
    sonra = _rapor(_esitle(sonra_girdiler), ad)
    kalan = [ad_ for ad_, var in (
        ("ozellikler", sonra["ozellikler"]), ("yorumlar", sonra["yorumlar"]["sayi"]), ("rsid", sonra["rsid"]["sayi"]),
        ("gizli_metin", sonra["gizli_metin"]["sayi"]), ("ozel_xml", sonra["ozel_xml"]["sayi"]),
        ("yollar", sonra["yollar"]), ("diger", sonra["diger"]),
    ) if var]
    if sonra["izli"]["sayi"] != once["izli"]["sayi"] or any(not re.fullmatch(r"Yazar \d+", y) for y in sonra["izli"]["yazarlar"]):
        kalan.append("izli")
    ozgun = {b.filename: v for b, v in girdiler}
    yeni = {b.filename: v for b, v in sonra_girdiler}
    for p in ozgun:
        if _GOVDE.match(p) and _gorunur_metin(_metin(ozgun[p], p, ad)) != _gorunur_metin(_metin(yeni.get(p, b""), p, ad)):
            kalan.append("gorunur_metin:" + p)
    for p, v in yeni.items():
        if _xml_parcasi(p) or p == "[Content_Types].xml":
            try:
                ET.fromstring(v)
            except ET.ParseError:
                kalan.append("xml:" + p)
        if p.endswith(".rels"):
            for etiket in docx._ILISKI.findall(_metin(v, p, ad)):
                hedef = docx._HEDEF.search(etiket)
                if hedef and 'TargetMode="External"' not in etiket and _iliski_hedefi(p, hedef.group(2)) not in yeni:
                    kalan.append("iliski:" + p)
    for m in _OVERRIDE.finditer(_metin(yeni["[Content_Types].xml"], "[Content_Types].xml", ad)):
        if html.unescape(m.group(1)).lstrip("/") not in yeni:
            kalan.append("icerik_turu")
    kalan += _bagimsiz_tarama(yeni, _dis_adresler(ozgun))
    if kalan:
        # Ayrıntı (parça adları) yalnız geliştiriciye anlamlıdır; avukata kopyanın yazılmadığı söylenir.
        raise TemizlikHatasi(cevN("Temiz kopya doğrulanamadı, yazılmadı ({0}). Özgün dosyanız değişmedi.")
                             .format(", ".join(sorted(set(kalan)))))


def _kalacak_dis_iliski(iliski: ET.Element) -> bool:
    hedef = iliski.get("Target") or ""
    return (iliski.get("TargetMode") != "External" or hedef == TEMIZ_GECERSIZ
            or ((iliski.get("Type") or "").endswith("/hyperlink") and bool(_ICERIK_ADRESI.match(hedef))))


def _dis_adresler(parcalar: Dict[str, bytes]) -> set:
    """Özgünde temizlenmesi gereken dış adresler (köprü olmayan ya da yerel dış ilişkiler, video gömme kodundaki
    adres), ElementTree ile, kalıplardan bağımsız."""
    adresler = set()
    for p, v in parcalar.items():
        if not _xml_parcasi(p):
            continue
        try:
            kok = ET.fromstring(v)
        except ET.ParseError:
            continue
        for e in kok.iter():
            if p.endswith(".rels") and e.tag == _ILISKI_NS + "Relationship" and not _kalacak_dis_iliski(e):
                adresler.add(_adres_kalibi(e.get("Target") or ""))
            gomulu = e.get("embeddedHtml")
            if gomulu:
                kaynak = _VIDEO_KAYNAGI.search(gomulu)
                adresler.add(_adres_kalibi(kaynak.group(1) if kaynak else ""))
    return adresler - {""}


def _app_degerleri(e: ET.Element) -> Iterable[str]:
    """app.xml içinde değer taşıyan ve kalmaması gereken alanlar (önek ve CDATA ElementTree için fark etmez)."""
    yerel = _yerel_ad(e.tag.rsplit("}", 1)[-1])
    if yerel in _APP_KALABILIR:
        return
    if yerel == "HLinks":
        yield "hlinks"
        return
    metin = (e.text or "").strip()
    if metin and not (yerel == "TotalTime" and metin == "0"):
        yield "app:" + yerel
    for c in e:
        yield from _app_degerleri(c)


def _bagimsiz_tarama(parcalar: Dict[str, bytes], cikan: Iterable[str] = ()) -> List[str]:
    """Kalıplardan bağımsız ikinci tarama (ElementTree, tırnak biçimi, önek, CDATA ve XML yorumundan etkilenmez):
    kopyada düzeltme kimliği, takma ad olmayan yazar, izli değişiklik tarihi, köprü olmayan ya da yerel bir dış
    ilişki, köprü adres listesi, değeri kalan belge özelliği (core.xml ve app.xml'in her alanı), çevrim içi video
    gömme kodu, Office eklentisi ayarı ya da özgünde temizlenmesi gereken bir dış adresi yineleyen öznitelik (`cikan`)
    varsa kopya yazılmaz."""
    kalan: List[str] = []
    cikan = [c for c in cikan if c]
    for p, v in parcalar.items():
        if not _xml_parcasi(p):
            continue
        try:
            kok = ET.fromstring(v)
        except ET.ParseError:
            continue  # _dogrula "xml:" olarak bildirir
        if not p.endswith(".rels"):
            for e in kok.iter():
                if e.get("embeddedHtml"):
                    kalan.append("video:" + p)
                if cikan and any(c in unquote(d).lower() for oz, d in e.attrib.items() if oz != _W_NS + "instr"
                                 for c in cikan):
                    kalan.append("dis_adres:" + p)
        if _EKLENTI_PARCASI.match(p) and any(_yerel_ad(e.tag.rsplit("}", 1)[-1]) == "property" for e in kok.iter()):
            kalan.append("eklenti:" + p)
        if p.endswith(".rels"):
            for iliski in kok.iter(_ILISKI_NS + "Relationship"):
                if not _kalacak_dis_iliski(iliski):
                    kalan.append("dis_iliski:" + p)
        elif p == "docProps/app.xml":
            kalan += _app_degerleri(kok)
        elif p == "docProps/core.xml":
            for e in kok:
                yerel = e.tag.rsplit("}", 1)[-1]
                if (e.text or "").strip() and not (yerel == "language" and e.tag.startswith("{http://purl.org/dc/")):
                    kalan.append("core:" + yerel)
        elif p.startswith("word/"):
            for e in kok.iter():
                if e.tag in (_W_NS + "rsid", _W_NS + "rsids", _W_NS + "rsidRoot"):
                    kalan.append("rsid:" + p)
                for oz, deger in e.attrib.items():
                    if oz.startswith(_W_NS + "rsid"):
                        kalan.append("rsid:" + p)
                    elif oz in (_W_NS + "author", _W15_NS + "author") and deger and not re.fullmatch(r"Yazar \d+", deger):
                        kalan.append("yazar:" + p)
                    elif oz in (_W_NS + "date", _W16DU_NS + "dateUtc"):
                        kalan.append("tarih:" + p)
    return kalan


def temiz_ad(ad: str) -> str:
    """`sozlesme.docx` → `sozlesme-temiz.docx`."""
    kok = Path(ad).name
    return (kok[:-5] if kok.lower().endswith(".docx") else kok) + "-temiz.docx"


def _ozet(veri: bytes) -> str:
    return hashlib.sha256(veri).hexdigest()


def temiz_kopya_yaz(yol: Path, izli_birak: bool = False) -> Dict:
    """Özgünün yanına `<ad>-temiz.docx` yazar (varsa `<ad>-temiz-2.docx`...; var olan dosyanın üzerine yazılmaz).
    Özgünün baytları önce ve sonra özetlenir; değişmişse hata verilir."""
    once_veri = yol.read_bytes()
    once_ozet = _ozet(once_veri)
    cikti, rapor_ = temizle(once_veri, yol.name, izli_birak)
    hedef: Optional[Path] = None
    for sira in range(1, 100):
        aday = yol.with_name(temiz_ad(yol.name) if sira == 1 else temiz_ad(yol.name)[:-5] + f"-{sira}.docx")
        try:
            with open(aday, "xb") as f:
                hedef = aday
                try:
                    f.write(cikti)
                except BaseException:
                    f.close()
                    os.unlink(aday)
                    raise
            break
        except FileExistsError:
            continue
    if hedef is None:
        raise TemizlikHatasi(cevN("Temiz kopya için ad bulunamadı; klasördeki eski temiz kopyaları kaldırın."))
    sonra_ozet = _ozet(yol.read_bytes())
    if sonra_ozet != once_ozet:
        raise TemizlikHatasi(cevN("Özgün dosya temizlik sırasında değişti; temiz kopyayı kullanmayın."))
    return {"hedef": hedef, "rapor": rapor_, "ozgun_sha256_once": once_ozet, "ozgun_sha256_sonra": sonra_ozet}
