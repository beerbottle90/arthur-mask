"""Göndermeden önce temizle: avukatın kendi Word dosyasının gizli bilgisi raporlanır, temiz kopya özgünün yanına yazılır.

Örnek dosyaları test üretir (python-docx + elle eklenen parçalar); bütün adlar ve değerler uydurmadır.
"""

import hashlib
import html
import io
import struct
import zlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest
from docx import Document

from arthur_mask import temizlik
from arthur_mask.temizlik import TemizlikHatasi

from .test_servis_kopru import _istek, _mcp_cagir, islem, yerel  # noqa: F401  (fixture)

YAZAR = "Deneme Yazarkişi"
KAYDEDEN = "Örnek Kaydedenkişi"
YORUMCU = "Yorumcu Denemekişi"
DEGISTIREN = "Değiştiren Denemekişi"
SIRKET = "Deneme Ortaklığı Hukuk Bürosu"
YONETICI = "Yönetici Denemekişi"
GIZLI_GOVDE = "GİZLİ-NOT-4711"
GIZLI_UST = "ÜST-GİZLİ-0815"
YORUM_METNI = "İç not: müvekkile sorulacak kalem"
SABLON_YOLU = "file:///C:/Users/deneme.avukat/AppData/Roaming/Microsoft/Templates/Buro%20Sablonu.dotm"
YEREL_BAGLANTI = "file:///C:/Users/deneme.avukat/Belgeler/ic-yazisma.docx"
OZEL_DEGER = "DOSYA-2026-0077"
BELGE_DEGISKENI = "DegiskenDeneme"
GERCEK_DEGERLER = [YAZAR, KAYDEDEN, YORUMCU, DEGISTIREN, SIRKET, YONETICI, GIZLI_GOVDE, GIZLI_UST, YORUM_METNI,
                   "deneme.avukat", OZEL_DEGER, BELGE_DEGISKENI, "Gizli Başlık Deneme", "anahtar-sozcuk-deneme"]
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R_NS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def _degistir(parcalar: dict, ad: str, eski: str, yeni: str) -> None:
    metin = parcalar[ad].decode("utf-8")
    assert eski in metin, (ad, eski)
    parcalar[ad] = metin.replace(eski, yeni, 1).encode("utf-8")


def _png() -> bytes:
    """1x1 piksellik geçerli PNG."""
    def parca(tur, veri):
        return struct.pack(">I", len(veri)) + tur + veri + struct.pack(">I", zlib.crc32(tur + veri) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + parca(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + parca(b"IDAT", zlib.compress(b"\x00\xff\xff\xff")) + parca(b"IEND", b""))


def ornek_docx(izli: bool = True, gorsel_yolu: Path = None, ek: bool = False) -> bytes:
    """`ek`: düzenleme izni, yazıcı ayarları ve adres mektup birleştirme de eklenir."""
    d = Document()
    cp = d.core_properties
    cp.author, cp.last_modified_by, cp.title = YAZAR, KAYDEDEN, "Gizli Başlık Deneme"
    cp.keywords, cp.comments, cp.revision = "anahtar-sozcuk-deneme", "Açıklama deneme", 7
    p = d.add_paragraph("Birinci paragraf görünür. ")
    p.add_run(GIZLI_GOVDE).font.hidden = True
    p.add_run(" Devamı da görünür.")
    yorumlu = d.add_paragraph("Yorumlu cümle burada.")
    d.add_comment(yorumlu.runs, text=YORUM_METNI, author=YORUMCU, initials="YD")
    ust = d.sections[0].header.paragraphs[0]
    ust.text = "Üst bilgi görünür."
    ust.add_run(" " + GIZLI_UST).font.hidden = True
    if gorsel_yolu:
        gorsel_yolu.write_bytes(_png())
        d.add_picture(str(gorsel_yolu))
    tampon = io.BytesIO()
    d.save(tampon)

    with zipfile.ZipFile(io.BytesIO(tampon.getvalue())) as zf:
        sira = [b.filename for b in zf.infolist()]
        parcalar = {ad: zf.read(ad) for ad in sira}

    ek_govde = ""
    if izli:
        ek_govde += (
            f'<w:p><w:r><w:t xml:space="preserve">Önce </w:t></w:r>'
            f'<w:ins w:id="901" w:author="{DEGISTIREN}" w:date="2026-01-02T10:00:00Z"><w:r><w:t>eklenen metin</w:t></w:r></w:ins>'
            f'<w:del w:id="902" w:author="{DEGISTIREN}" w:date="2026-01-02T10:01:00Z"><w:r><w:delText>silinen metin</w:delText></w:r></w:del>'
            f'</w:p>'
        )
    ek_govde += (
        '<w:p><w:hyperlink r:id="rIdPosta"><w:r><w:t>iletisim@ornek.invalid</w:t></w:r></w:hyperlink>'
        '<w:r><w:t xml:space="preserve"> · </w:t></w:r>'
        '<w:hyperlink r:id="rIdWeb"><w:r><w:t>mevzuat bağlantısı</w:t></w:r></w:hyperlink>'
        '<w:r><w:t xml:space="preserve"> · </w:t></w:r>'
        '<w:hyperlink r:id="rIdYerel"><w:r><w:t>iç yazışma</w:t></w:r></w:hyperlink></w:p>'
        '<w:sdt><w:sdtPr><w:dataBinding w:prefixMappings="" w:xpath="/kok/alan" '
        'w:storeItemID="{11111111-2222-3333-4444-555555555555}"/><w:text/></w:sdtPr>'
        '<w:sdtContent><w:p><w:r><w:t>Bağlı alan değeri</w:t></w:r></w:p></w:sdtContent></w:sdt>'
    )
    belge = parcalar["word/document.xml"].decode("utf-8")
    belge = belge.replace("<w:p>", '<w:p w:rsidR="00A1B2C3" w:rsidRDefault="00A1B2C3">', 2)
    belge = belge.replace("<w:sectPr", ek_govde + "<w:sectPr", 1)
    parcalar["word/document.xml"] = belge.encode("utf-8")
    _degistir(parcalar, "word/_rels/document.xml.rels", "</Relationships>",
              '<Relationship Id="rIdPosta" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
              'Target="mailto:iletisim@ornek.invalid" TargetMode="External"/>'
              '<Relationship Id="rIdWeb" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
              'Target="https://www.mevzuat.gov.tr/" TargetMode="External"/>'
              '<Relationship Id="rIdYerel" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
              f'Target="{YEREL_BAGLANTI}" TargetMode="External"/></Relationships>')
    _degistir(parcalar, "word/settings.xml", "<w:defaultTabStop", '<w:attachedTemplate r:id="rIdSablon"/><w:defaultTabStop')
    _degistir(parcalar, "word/settings.xml", "<w:rsids>",
              f'<w:docVars><w:docVar w:name="{BELGE_DEGISKENI}" w:val="deger-1"/></w:docVars><w:rsids>')
    parcalar["word/_rels/settings.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdSablon" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/attachedTemplate" '
        f'Target="{SABLON_YOLU}" TargetMode="External"/></Relationships>').encode("utf-8")
    sira.append("word/_rels/settings.xml.rels")
    _degistir(parcalar, "docProps/app.xml", "<TotalTime>0</TotalTime>",
              f"<TotalTime>412</TotalTime><Manager>{YONETICI}</Manager><Company>{SIRKET}</Company>"
              "<HyperlinkBase>\\\\sunucu\\paylasim\\</HyperlinkBase>")
    parcalar["docProps/custom.xml"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
        '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="DosyaNo">'
        f'<vt:lpwstr>{OZEL_DEGER}</vt:lpwstr></property></Properties>').encode("utf-8")
    sira.append("docProps/custom.xml")
    _degistir(parcalar, "[Content_Types].xml", "</Types>",
              '<Override PartName="/docProps/custom.xml" '
              'ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/></Types>')
    _degistir(parcalar, "_rels/.rels", "</Relationships>",
              '<Relationship Id="rIdOzel" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties" '
              'Target="docProps/custom.xml"/></Relationships>')

    if ek:
        _degistir(parcalar, "word/document.xml", "<w:sectPr",
                  '<w:p><w:permStart w:id="5" w:ed="BURO\\deneme.kullanici"/><w:r><w:t>İzinli alan</w:t></w:r>'
                  '<w:permEnd w:id="5"/></w:p><w:sectPr')
        parcalar["word/printerSettings/printerSettings1.bin"] = "\\\\BURO-SUNUCU\\Yazici-3".encode("utf-16-le")
        sira.append("word/printerSettings/printerSettings1.bin")
        _degistir(parcalar, "word/_rels/document.xml.rels", "</Relationships>",
                  '<Relationship Id="rIdYazici" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/printerSettings" '
                  'Target="printerSettings/printerSettings1.bin"/></Relationships>')
        _degistir(parcalar, "[Content_Types].xml", "</Types>",
                  '<Override PartName="/word/printerSettings/printerSettings1.bin" '
                  'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.printerSettings"/></Types>')

    cikti = io.BytesIO()
    with zipfile.ZipFile(cikti, "w", zipfile.ZIP_DEFLATED) as zf:
        for ad in sira:
            zf.writestr(ad, parcalar[ad])
    return cikti.getvalue()


def _parcalar(veri: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(veri)) as zf:
        return {ad: zf.read(ad) for ad in zf.namelist()}


def _gorunur(veri: bytes) -> dict:
    """Bağımsız okuma (ElementTree): her gövde parçasında gizli olmayan run'ların metni."""
    sonuc = {}
    for ad, icerik in _parcalar(veri).items():
        if not re.match(r"^word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$", ad):
            continue
        kok = ET.fromstring(icerik)
        parcalar = []
        for r in kok.iter(W + "r"):
            rpr = r.find(W + "rPr")
            gizli = rpr is not None and rpr.find(W + "vanish") is not None
            if not gizli:
                parcalar += [c.text or "" for c in r if c.tag in (W + "t", W + "delText")]
        sonuc[ad] = "".join(parcalar)
    return sonuc


def _ozet(yol: Path) -> str:
    return hashlib.sha256(yol.read_bytes()).hexdigest()


# -- rapor ---------------------------------------------------------------------------------------------------------
def test_rapor_her_grubu_gercek_degerleriyle_bulur():
    r = temizlik.rapor(ornek_docx(), "sozlesme.docx")
    alanlar = {o["alan"]: o["deger"] for o in r["ozellikler"]}
    assert alanlar["Yazar"] == YAZAR and alanlar["Son kaydeden"] == KAYDEDEN
    assert alanlar["Şirket"] == SIRKET and alanlar["Yönetici"] == YONETICI
    assert alanlar["Başlık"] == "Gizli Başlık Deneme" and alanlar["Düzeltme sayısı"] == "7"
    assert alanlar["Toplam düzenleme süresi (dakika)"] == "412" and alanlar["Şablon"] == "Normal.dotm"
    assert alanlar["Özel özellik: DosyaNo"] == OZEL_DEGER
    assert r["yorumlar"] == {"sayi": 1, "yazarlar": [YORUMCU]}
    assert r["izli"] == {"sayi": 2, "yazarlar": [DEGISTIREN]}
    assert r["rsid"]["sayi"] >= 4
    assert r["gizli_metin"]["sayi"] == 2 and GIZLI_GOVDE in r["gizli_metin"]["ornekler"]
    assert r["ozel_xml"]["sayi"] == 1
    yollar = {y["tur"]: y["deger"] for y in r["yollar"]}
    assert yollar["Şablon yolu"] == SABLON_YOLU and yollar["Yerel dosya bağlantısı"] == YEREL_BAGLANTI
    diger = {d["alan"]: d["sayi"] for d in r["diger"]}
    assert diger["Küçük resim (ilk sayfanın görüntüsü)"] == 1 and diger["Belge değişkenleri"] == 1
    assert "izli değişiklik" in r["uyarilar"][0] and "kendiliğinden" in r["uyarilar"][0]
    assert r["bulgu_var"] is True


def test_maskeli_rapor_yalniz_alan_adi_ve_sayi_tasir():
    giden = json.dumps(temizlik.maskeli_rapor(temizlik.rapor(ornek_docx(), "sozlesme.docx")), ensure_ascii=False)
    for deger in GERCEK_DEGERLER + [SABLON_YOLU, YEREL_BAGLANTI, "Normal.dotm", "412", "DosyaNo"]:
        assert deger not in giden, deger
    m = json.loads(giden)
    assert m["yorum"] == {"sayi": 1, "yazar_sayisi": 1}
    assert m["kabul_edilmemis_izli_degisiklik"] == {"sayi": 2, "yazar_sayisi": 1}
    assert "Yazar" in m["belge_ozellikleri"] and "özel özellik (1)" in m["belge_ozellikleri"]
    assert m["gizli_metin"]["run"] == 2


# -- izli değişiklik: kendiliğinden kabul yok -------------------------------------------------------------------------
def test_izli_degisiklik_varsa_onaysiz_kopya_yazilmaz(tmp_path):
    yol = tmp_path / "sozlesme.docx"
    yol.write_bytes(ornek_docx())
    with pytest.raises(TemizlikHatasi, match="kabul edin ya da reddedin"):
        temizlik.temiz_kopya_yaz(yol)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["sozlesme.docx"]


def test_bilerek_birakilan_izli_degisiklik_kabul_edilmez_yazari_ve_tarihi_silinir():
    cikti, _ = temizlik.temizle(ornek_docx(), "sozlesme.docx", izli_birak=True)
    govde = _parcalar(cikti)["word/document.xml"].decode("utf-8")
    assert govde.count("<w:ins ") == 1 and govde.count("<w:del ") == 1
    assert "eklenen metin" in govde and "<w:delText>silinen metin</w:delText>" in govde
    assert 'w:author="Yazar 1"' in govde and "w:date=" not in govde


# -- temiz kopya ---------------------------------------------------------------------------------------------------
def test_temiz_kopya_ozgunun_yanina_yazilir_ozgun_baytlari_degismez(tmp_path):
    yol = tmp_path / "Kira sözleşmesi.docx"
    yol.write_bytes(ornek_docx())
    once = _ozet(yol)
    sonuc = temizlik.temiz_kopya_yaz(yol, izli_birak=True)
    assert sonuc["hedef"] == tmp_path / "Kira sözleşmesi-temiz.docx" and sonuc["hedef"].is_file()
    assert _ozet(yol) == once == sonuc["ozgun_sha256_once"] == sonuc["ozgun_sha256_sonra"]
    # İkinci temizlik var olan kopyanın üzerine yazmaz.
    ikinci = temizlik.temiz_kopya_yaz(yol, izli_birak=True)
    assert ikinci["hedef"].name == "Kira sözleşmesi-temiz-2.docx"
    assert sonuc["hedef"].read_bytes() == ikinci["hedef"].read_bytes() and _ozet(yol) == once


def test_temiz_kopyada_gizli_bilgi_kalmaz():
    cikti, _ = temizlik.temizle(ornek_docx(), "sozlesme.docx", izli_birak=True)
    parcalar = _parcalar(cikti)
    tum = "\n".join(v.decode("utf-8", "replace") for v in parcalar.values())
    for deger in GERCEK_DEGERLER:
        assert deger not in tum, deger
    assert "w:rsid" not in tum and "w:date=" not in tum and "dataBinding" not in tum and "commentReference" not in tum
    assert not [a for a in parcalar if a.startswith("customXml/") or "comments" in a or "thumbnail" in a]
    core = parcalar["docProps/core.xml"].decode("utf-8")
    assert "dcterms:created" not in core and "cp:revision" not in core and "cp:lastPrinted" not in core
    assert "<TotalTime>0</TotalTime>" in parcalar["docProps/app.xml"].decode("utf-8")
    assert "<property" not in parcalar["docProps/custom.xml"].decode("utf-8")
    iliskiler = parcalar["word/_rels/document.xml.rels"].decode("utf-8")
    # İçerik olan bağlantılar kalır: e-posta ve web; yerel yol gider.
    assert "mailto:iletisim@ornek.invalid" in iliskiler and "https://www.mevzuat.gov.tr/" in iliskiler
    assert "file:///" not in tum


def test_gorunur_metin_ozgunle_ayni_gizli_metin_gider():
    ozgun = ornek_docx()
    cikti, _ = temizlik.temizle(ozgun, "sozlesme.docx", izli_birak=True)
    assert _gorunur(cikti) == _gorunur(ozgun)
    assert "Birinci paragraf görünür.  Devamı da görünür." in _gorunur(cikti)["word/document.xml"]
    assert "Bağlı alan değeri" in _gorunur(cikti)["word/document.xml"]
    # python-docx de (ikinci okuyucu) aynı paragrafları okur; gizli run'lar boş kalır.
    paragraflar = [p.text for p in Document(io.BytesIO(cikti)).paragraphs]
    assert "Birinci paragraf görünür.  Devamı da görünür." in paragraflar and "Yorumlu cümle burada." in paragraflar


def test_temiz_kopyanin_paketi_butun():
    cikti, _ = temizlik.temizle(ornek_docx(), "sozlesme.docx", izli_birak=True)
    parcalar = _parcalar(cikti)
    for ad, icerik in parcalar.items():
        if ad.endswith((".xml", ".rels")):
            ET.fromstring(icerik)
    for ad, icerik in parcalar.items():
        if not ad.endswith(".rels"):
            continue
        for etiket in re.findall(r"<Relationship\b[^>]*>", icerik.decode("utf-8")):
            if 'TargetMode="External"' in etiket:
                continue
            hedef = re.search(r'Target="([^"]*)"', etiket).group(1)
            assert temizlik._iliski_hedefi(ad, hedef) in parcalar, (ad, hedef)
    for parca in re.findall(r'PartName="/([^"]*)"', parcalar["[Content_Types].xml"].decode("utf-8")):
        assert parca in parcalar, parca


def test_izin_yazici_ve_gorsel_dosya_adi_temizlenir(tmp_path):
    veri = ornek_docx(izli=False, gorsel_yolu=tmp_path / "Gizli_Kisi_kimlik.png", ek=True)
    r = temizlik.rapor(veri, "a.docx")
    diger = {d["alan"]: d["sayi"] for d in r["diger"]}
    assert diger["Görsel dosya adları"] == 1 and diger["Düzenleme izinleri (kullanıcı adı)"] == 2
    assert diger["Yazıcı ayarları (yazıcı adı)"] == 1
    cikti, _ = temizlik.temizle(veri, "a.docx")
    parcalar = _parcalar(cikti)
    tum = "\n".join(v.decode("utf-8", "replace") for a, v in parcalar.items() if a.endswith((".xml", ".rels")))
    assert "Gizli_Kisi" not in tum and "deneme.kullanici" not in tum and "printerSettings" not in tum
    assert not [a for a in parcalar if "printerSettings" in a]
    assert any(a.startswith("word/media/") for a in parcalar)  # görselin kendisi kalır
    assert _gorunur(cikti) == _gorunur(veri)
    assert temizlik.rapor(cikti, "a-temiz.docx")["diger"] == []


def test_temiz_kopyanin_raporu_bos():
    cikti, _ = temizlik.temizle(ornek_docx(izli=False), "sozlesme.docx")
    r = temizlik.rapor(cikti, "sozlesme-temiz.docx")
    assert r["bulgu_var"] is False, r
    assert r["uyarilar"] == []


def test_zaten_temiz_belge_degismeden_kalir():
    cikti, _ = temizlik.temizle(ornek_docx(izli=False), "a.docx")
    ikinci, _ = temizlik.temizle(cikti, "a-temiz.docx")
    assert _parcalar(ikinci) == _parcalar(cikti)


# -- uyarılar ve hatalar -------------------------------------------------------------------------------------------
def test_temizlenmeyenler_uyari_olarak_soylenir():
    veri = ornek_docx(izli=False)
    parcalar = _parcalar(veri)
    alan = ('<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> INCLUDETEXT '
            '"C:\\\\Users\\\\deneme\\\\ek.docx" </w:instrText></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')
    _degistir(parcalar, "word/document.xml", "<w:sectPr", alan + "<w:sectPr")
    _degistir(parcalar, "word/styles.xml", "</w:styles>",
              '<w:style w:type="character" w:styleId="GizliBicem"><w:name w:val="Gizli Biçem"/>'
              '<w:rPr><w:vanish/></w:rPr></w:style></w:styles>')
    parcalar["word/media/image1.png"] = b"\x89PNG\r\n"
    _degistir(parcalar, "word/settings.xml", "<w:defaultTabStop",
              '<w:mailMerge><w:mainDocumentType w:val="formLetters"/><w:dataType w:val="native"/></w:mailMerge><w:defaultTabStop')
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as zf:
        for ad, icerik in parcalar.items():
            zf.writestr(ad, icerik)
    uyarilar = " | ".join(temizlik.rapor(tampon.getvalue(), "a.docx")["uyarilar"])
    assert "1 alan kodunda" in uyarilar and "biçemler metni gizliyor" in uyarilar and "1 görsel" in uyarilar
    assert "adres mektup birleştirme" in uyarilar


def test_word_olmayan_dosya_anlasilir_hatayla_reddedilir():
    with pytest.raises(TemizlikHatasi, match="geçerli bir .docx değil"):
        temizlik.rapor(b"duz metin", "not.docx")


def test_temiz_ad():
    assert temizlik.temiz_ad("Sözleşme.DOCX") == "Sözleşme-temiz.docx"
    assert temizlik.temiz_ad("/a/b/c.docx") == "c-temiz.docx"


# -- MCP ve yerel arayüz -------------------------------------------------------------------------------------------
def test_mcp_araci_rapor_verir_onayla_ozgunun_yanina_yazar(islem, tmp_path):  # noqa: F811
    yol = tmp_path / "gonderilecek.docx"
    yol.write_bytes(ornek_docx())
    once = _ozet(yol)
    rapor = _mcp_cagir(islem, "arthur_mask_gondermeden_once_temizle", {"dosya": str(yol)})
    giden = json.dumps(rapor, ensure_ascii=False)
    for deger in GERCEK_DEGERLER + [SABLON_YOLU, YEREL_BAGLANTI]:
        assert deger not in giden, deger
    assert rapor["durum"] == "rapor" and "maskelenmez" in rapor["not"]
    assert rapor["rapor"]["yorum"]["sayi"] == 1 and not (tmp_path / "gonderilecek-temiz.docx").exists()

    hata = _mcp_cagir(islem, "arthur_mask_gondermeden_once_temizle", {"dosya": str(yol), "yaz": True})
    assert "izli değişiklik" in hata["hata"] and not (tmp_path / "gonderilecek-temiz.docx").exists()

    yazildi = _mcp_cagir(islem, "arthur_mask_gondermeden_once_temizle",
                         {"dosya": str(yol), "yaz": True, "izli_degisiklikleri_birak": True})
    assert yazildi["temiz_kopya"] == "gonderilecek-temiz.docx" and yazildi["ozgun_degismedi"] is True
    assert (tmp_path / "gonderilecek-temiz.docx").is_file() and _ozet(yol) == once
    assert str(tmp_path) not in json.dumps(yazildi, ensure_ascii=False)


def test_mcp_araci_cevaplar_disina_ve_word_disina_cikmaz(islem, tmp_path):  # noqa: F811
    (tmp_path / "not.txt").write_text("x", encoding="utf-8")
    for dosya in ["../../../etc/passwd", str(tmp_path / "not.txt"), "yok.docx"]:
        yanit = _mcp_cagir(islem, "arthur_mask_gondermeden_once_temizle", {"dosya": dosya})
        assert "hata" in yanit, dosya


def test_mcp_araci_etkin_dosyadaki_cevabi_temizler(islem):  # noqa: F811
    klasor = islem.depo.aktif_dosya
    cevap = islem.depo.dosya_yolu(klasor) / "cevaplar" / "20261214-120000 ihtarname.docx"
    cevap.parent.mkdir(exist_ok=True)
    cevap.write_bytes(ornek_docx(izli=False))
    yanit = _mcp_cagir(islem, "arthur_mask_gondermeden_once_temizle", {"dosya": cevap.name, "yaz": True})
    assert yanit["temiz_kopya"] == "20261214-120000 ihtarname-temiz.docx"
    assert (cevap.parent / yanit["temiz_kopya"]).is_file()


def test_yerel_arayuz_rapor_ve_indirilen_temiz_kopya(yerel):  # noqa: F811
    from urllib.parse import quote

    veri = ornek_docx()
    basliklar = {"X-Dosya-Adi": quote("Kira sözleşmesi.docx")}
    durum, govde = _istek(yerel, "POST", "/api/temizlik/rapor", veri, basliklar=basliklar)
    assert durum == 200
    r = json.loads(govde)
    assert r["yorumlar"]["yazarlar"] == [YORUMCU] and r["temiz_ad"] == "Kira sözleşmesi-temiz.docx"

    durum, govde = _istek(yerel, "POST", "/api/temizlik/kopya", veri, basliklar=basliklar)
    assert durum == 422 and "izli" in json.loads(govde)["hata"]
    durum, govde = _istek(yerel, "POST", "/api/temizlik/kopya", veri, basliklar={**basliklar, "X-Izli-Birak": "1"})
    assert durum == 200 and govde[:2] == b"PK"
    assert _gorunur(govde) == _gorunur(veri)
    assert _istek(yerel, "POST", "/api/temizlik/rapor", veri, belirtec=None)[0] == 401
    durum, govde = _istek(yerel, "POST", "/api/temizlik/rapor", veri, basliklar={"X-Dosya-Adi": "a.pdf"})
    assert durum == 422


# -- QA r1 bulguları (F1, F2, F3, G1): her bulgu bir regresyon testi -----------------------------------------------------
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
HLINKS_YOLU = "file:///C:\\Users\\deneme.hlinks\\Dava\\ic-not.docx"
SP_SABLON = "https://denemeburo.sharepoint.com/sites/Muvekkil-Deneme-AS/Sablonlar/Dilekce.dotx"
# Köprü olmayan dış ilişkiler (QA'nın denemediği türler dahil): adres https olsa da görünmez, kopyada kalmamalı.
DIS_ILISKILER = {
    "rIdBagliGorsel": ("image", "https://denemeburo.sharepoint.com/sites/Gizli-Dava/logo.png"),
    "rIdOle": ("oleObject", "https://denemeburo.sharepoint.com/sites/Gizli-Dava/hesap.xlsx"),
    "rIdOleYerel": ("oleObject", "file:///C:/Users/deneme.ole/Belgeler/hesap.xlsx"),
    "rIdCerceve": ("frame", "https://denemeburo.example/cerceve/Gizli-Dava.html"),
    "rIdAltBelge": ("subDocument", "\\\\BURO-SUNUCU\\Davalar\\Gizli-Dava\\ek.docx"),
    "rIdVideo": ("video", "https://video.example/izle?dosya=Gizli-Dava"),
}
QA_DEGERLER = ["deneme.hlinks", "Muvekkil-Deneme-AS", "Gizli-Dava", "deneme.ole"]


def _paketi_degistir(veri: bytes, **degistiriciler) -> bytes:
    """`word__document_xml=lambda xml: ...` biçiminde parça adı (`/` → `__`, `.` → `_`) ile parçaları değiştirir."""
    girdiler = []
    with zipfile.ZipFile(io.BytesIO(veri)) as zf:
        for bilgi in zf.infolist():
            girdiler.append((bilgi.filename, zf.read(bilgi.filename)))
    cikti = io.BytesIO()
    with zipfile.ZipFile(cikti, "w", zipfile.ZIP_DEFLATED) as zf:
        for ad, icerik in girdiler:
            anahtar = ad.replace("/", "__").replace(".", "_")
            if anahtar in degistiriciler:
                icerik = degistiriciler[anahtar](icerik.decode("utf-8")).encode("utf-8")
            zf.writestr(ad, icerik)
    return cikti.getvalue()


def _hlinks(xml: str) -> str:
    return xml.replace("</Properties>", (
        '<HLinks><vt:vector size="6" baseType="variant">'
        "<vt:variant><vt:i4>1</vt:i4></vt:variant><vt:variant><vt:i4>0</vt:i4></vt:variant>"
        "<vt:variant><vt:i4>0</vt:i4></vt:variant><vt:variant><vt:i4>5</vt:i4></vt:variant>"
        f"<vt:variant><vt:lpwstr>{html.escape(HLINKS_YOLU)}</vt:lpwstr></vt:variant>"
        "<vt:variant><vt:lpwstr></vt:lpwstr></vt:variant></vt:vector></HLinks></Properties>"))


def _qa_docx(izli: bool = False) -> bytes:
    """F1 + F2 + öteki dış ilişki türleri: HLinks yerel yolu, SharePoint şablonu, bağlı görsel, OLE, çerçeve, alt belge."""
    dis = "".join(f'<Relationship Id="{i}" Type="{_REL}/{t}" Target="{html.escape(h)}" TargetMode="External"/>'
                  for i, (t, h) in DIS_ILISKILER.items())
    return _paketi_degistir(
        ornek_docx(izli=izli),
        docProps__app_xml=_hlinks,
        word___rels__settings_xml_rels=lambda x: x.replace(SABLON_YOLU, SP_SABLON),
        word___rels__document_xml_rels=lambda x: x.replace("</Relationships>", dis + "</Relationships>"),
    )


def _hepsi(veri: bytes) -> str:
    return "\n".join(v.decode("utf-8", "replace") for v in _parcalar(veri).values())


def test_f1_hlinks_yerel_yolu_raporlanir_ve_kopyada_kalmaz():
    veri = _qa_docx()
    alanlar = {o["alan"]: o["deger"] for o in temizlik.rapor(veri, "a.docx")["ozellikler"]}
    assert alanlar["Köprü adres listesi"] == HLINKS_YOLU
    assert "Köprü adres listesi" in temizlik.maskeli_rapor(temizlik.rapor(veri, "a.docx"))["belge_ozellikleri"]
    cikti, _ = temizlik.temizle(veri, "a.docx")
    app = _parcalar(cikti)["docProps/app.xml"].decode("utf-8")
    assert "HLinks" not in app and "deneme.hlinks" not in _hepsi(cikti)
    ET.fromstring(app)


def test_f2_sharepoint_sablonu_raporlanir_ve_degistirilir():
    veri = _qa_docx()
    r = temizlik.rapor(veri, "a.docx")
    yollar = {y["deger"]: y["tur"] for y in r["yollar"]}
    assert yollar[SP_SABLON] == "Şablon yolu"
    cikti, _ = temizlik.temizle(veri, "a.docx")
    ayarlar = _parcalar(cikti)["word/_rels/settings.xml.rels"].decode("utf-8")
    assert "sharepoint" not in ayarlar and 'Target="maskeli.invalid"' in ayarlar
    assert temizlik.rapor(cikti, "a-temiz.docx")["bulgu_var"] is False


def test_f2_kopru_olmayan_her_dis_iliski_semasina_bakilmadan_degisir_kopru_kalir():
    veri = _qa_docx()
    r = temizlik.rapor(veri, "a.docx")
    raporlanan = {y["deger"] for y in r["yollar"]}
    assert {h for _, h in DIS_ILISKILER.values()} <= raporlanan
    cikti, _ = temizlik.temizle(veri, "a.docx")
    iliskiler = _parcalar(cikti)["word/_rels/document.xml.rels"].decode("utf-8")
    for kimlik in DIS_ILISKILER:
        etiket = re.search(rf'<Relationship Id="{kimlik}"[^>]*>', iliskiler).group(0)
        assert 'Target="maskeli.invalid"' in etiket, etiket  # ilişki durur (gövde kimliğe başvurur), adresi gider
    for deger in QA_DEGERLER:
        assert deger not in _hepsi(cikti), deger
    # Gövdedeki köprülerin web ve e-posta adresi görünen içeriktir: kalır.
    assert "https://www.mevzuat.gov.tr/" in iliskiler and "mailto:iletisim@ornek.invalid" in iliskiler
    m = temizlik.maskeli_rapor(r)
    assert m["sablon_ve_dis_yollar"]["Dış kaynak yolu"] == len(DIS_ILISKILER)
    assert not any(deger in json.dumps(m, ensure_ascii=False) for deger in QA_DEGERLER + [SP_SABLON])


def _tek_tirnakli(veri: bytes) -> bytes:
    """Word dışı üretici: tek tırnaklı öznitelikler, dc:publisher, dc:contributor, adı bilinmeyen dc:rights."""
    def govde(x):
        x = re.sub(r'(w:rsid\w*)="([^"]*)"', r"\1='\2'", x)
        return x.replace(f'w:author="{DEGISTIREN}"', f"w:author = '{DEGISTIREN}'")
    return _paketi_degistir(
        veri,
        word__document_xml=govde,
        word__comments_xml=lambda x: x.replace(f'w:author="{YORUMCU}"', f"w:author='{YORUMCU}'"),
        docProps__core_xml=lambda x: x.replace("</cp:coreProperties>",
                                               "<dc:publisher>Yayımcı Denemekişi</dc:publisher>"
                                               "<dc:contributor>Katkı Denemekişi</dc:contributor>"
                                               "<dc:rights>Telif Denemekişi</dc:rights>"
                                               "<dc:language>tr-TR</dc:language></cp:coreProperties>"),
    )


def test_f3_tek_tirnakli_oznitelikler_ve_core_yayimci_katki():
    ozgun = ornek_docx()
    veri = _tek_tirnakli(ozgun)
    assert "w:rsidR='" in _parcalar(veri)["word/document.xml"].decode("utf-8")
    r, r_ozgun = temizlik.rapor(veri, "a.docx"), temizlik.rapor(ozgun, "a.docx")
    assert r["rsid"]["sayi"] == r_ozgun["rsid"]["sayi"] >= 4
    assert r["izli"] == {"sayi": 2, "yazarlar": [DEGISTIREN]} and r["yorumlar"]["yazarlar"] == [YORUMCU]
    alanlar = {o["alan"]: o["deger"] for o in r["ozellikler"]}
    assert alanlar["Yayımcı"] == "Yayımcı Denemekişi" and alanlar["Katkıda bulunan"] == "Katkı Denemekişi"
    assert alanlar["Öteki belge özelliği: dc:rights"] == "Telif Denemekişi"
    assert not any("language" in a for a in alanlar)

    cikti, _ = temizlik.temizle(veri, "a.docx", izli_birak=True)
    tum = _hepsi(cikti)
    for deger in ["Denemekişi", DEGISTIREN, YORUMCU]:
        assert deger not in tum, deger
    assert "rsid" not in tum and "w:author='" not in tum
    assert "<dc:language>tr-TR</dc:language>" in _parcalar(cikti)["docProps/core.xml"].decode("utf-8")
    assert _gorunur(cikti) == _gorunur(ozgun)


def test_tirnak_esitleme_degeri_korur_cdata_ve_yorumlara_dokunmaz():
    xml = ("<?xml version='1.0'?><!-- a='b' --><k x='a\"b' y = \"c'd\" z=\"e\"><![CDATA[<t q='1'>]]></k>")
    yeni = temizlik._tirnak_esitle(xml)
    assert yeni == ("<?xml version='1.0'?><!-- a='b' --><k x=\"a&quot;b\" y=\"c'd\" z=\"e\"><![CDATA[<t q='1'>]]></k>")
    eski, sonra = ET.fromstring(xml.encode()), ET.fromstring(yeni.encode())
    assert eski.attrib == sonra.attrib and eski.text == sonra.text
    word = _parcalar(ornek_docx())["word/document.xml"].decode("utf-8")
    assert temizlik._tirnak_esitle(word) == word  # Word'ün yazdığı belge aynen kalır


def test_bagimsiz_tarama_kalan_her_izi_yakalar(monkeypatch):
    """Kalıplardan biri bir değeri kaçırsa da ElementTree taraması kopyayı durdurur (QA r1: 'post clean check')."""
    veri = _tek_tirnakli(_qa_docx())
    monkeypatch.setattr(temizlik.docx, "_HLINKS", re.compile(r"(?!x)x"))
    with pytest.raises(TemizlikHatasi, match="hlinks"):
        temizlik.temizle(veri, "a.docx", izli_birak=True)
    monkeypatch.undo()
    for parca, beklenen in [
        ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         f'<Relationship Id="r1" Type="{_REL}/attachedTemplate" Target="{SP_SABLON}" TargetMode="External"/>'
         "</Relationships>", "dis_iliski"),
        ('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><HLinks/>'
         "</Properties>", "hlinks"),
        ('<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
         'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:publisher>X</dc:publisher></cp:coreProperties>', "core:publisher"),
        (f'<w:document xmlns:w="{W[1:-1]}"><w:p w:rsidR=\'00AA\'/></w:document>', "rsid"),
        (f'<w:document xmlns:w="{W[1:-1]}"><w:ins w:author=\'Gerçek Ad\'/></w:document>', "yazar"),
    ]:
        ad = {"dis_iliski": "word/_rels/settings.xml.rels", "hlinks": "docProps/app.xml",
              "core:publisher": "docProps/core.xml"}.get(beklenen, "word/document.xml")
        assert any(k.startswith(beklenen) for k in temizlik._bagimsiz_tarama({ad: parca.encode("utf-8")})), beklenen
    # Temiz kopyada tarama boş döner.
    cikti, _ = temizlik.temizle(veri, "a.docx", izli_birak=True)
    assert temizlik._bagimsiz_tarama(_parcalar(cikti)) == []


def test_g1_maskeli_kopya_da_hlinks_ve_kopru_olmayan_dis_iliskiyi_temizler(tmp_path):
    """Bilinçli davranış değişikliği (T114 r2): maskeli kopya ortak `_Ustveri` kodundan geçer, HLinks listesi ve
    köprü olmayan dış ilişkiler (https şablon dahil) maskelenen bir değer taşımasa da gider; gövde köprüsü kalır."""
    from arthur_mask import docx as docx_modulu

    kaynak = tmp_path / "g1.docx"
    kaynak.write_bytes(_qa_docx(izli=False))
    hedef = tmp_path / "g1.maskeli.docx"
    docx_modulu.maskelenmis_yaz(docx_modulu.oku(kaynak), [], hedef)
    veri = hedef.read_bytes()
    parcalar = _parcalar(veri)
    tum = _hepsi(veri)
    assert "HLinks" not in parcalar["docProps/app.xml"].decode("utf-8")
    for deger in QA_DEGERLER + ["sharepoint"]:
        assert deger not in tum, deger
    iliskiler = parcalar["word/_rels/document.xml.rels"].decode("utf-8")
    assert "https://www.mevzuat.gov.tr/" in iliskiler  # maskeli değer taşımayan web köprüsü önceki gibi kalır
    for kimlik in DIS_ILISKILER:
        assert 'Target="maskeli.invalid"' in re.search(rf'<Relationship Id="{kimlik}"[^>]*>', iliskiler).group(0)
    for ad, icerik in parcalar.items():
        if ad.endswith((".xml", ".rels")):
            ET.fromstring(icerik)
