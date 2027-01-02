"""T114 Kalite r2 bulguları F5 ile F8 regresyon testi (fix r3). Dosyalar QA'nın r2 üreticisiyle (`qa_t114_r2_belge.py`,
kod değiştirilmeden alındı) ya da onun yapı taşlarıyla üretilir; hepsi sentetiktir.

* F5: çevrim içi videonun adresi `wp15:webVideoPr embeddedHtml` içinde de durur; ilişkisi değişse de kalıyordu.
* F6: hücre ekleme, silme, birleştirme (`w:cellIns`, `w:cellDel`, `w:cellMerge`) izli değişiklik sayılmıyordu.
* F7: CDATA, XML yorumuyla bölünmüş ya da önekli `app.xml` değerleri kalıyor, ikinci tarama da görmüyordu.
* F8: Office eklentisi ayarları (`word/webextensions/webextension*.xml` `we:property`) raporlanmıyordu.
"""

import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile

import pytest

from arthur_mask import docx as docx_modulu
from arthur_mask import temizlik
from arthur_mask.temizlik import TemizlikHatasi

from . import qa_t114_r2_belge as qa
from .test_servis_kopru import _mcp_cagir, islem  # noqa: F401  (fixture)

ARAC = "arthur_mask_gondermeden_once_temizle"
WE = "{http://schemas.microsoft.com/office/webextensions/webextension/2010/11}"
DATE = re.compile(r"\sw:date=")


def _uret(tmp_path, ad, parcalar=None):
    yol = tmp_path / ad
    qa.yaz(yol, parcalar if parcalar is not None else qa.DOSYALAR[ad]())
    return yol


def _parcalar(veri: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(veri)) as zf:
        return {i.filename: zf.read(i.filename) for i in zf.infolist()}


def _isaretler(veri: bytes) -> set:
    return {m.decode() for v in _parcalar(veri).values() for m in re.findall(rb"ZZQ\w*", v)}


def _hicbir_sey_eslesmez():
    return re.compile(r"(?!x)x")


# -- F5: çevrim içi video --------------------------------------------------------------------------------------------
def test_f5_video_gomme_kodu_raporlanir_kopyada_kalmaz_claudea_gitmez(tmp_path):
    yol = _uret(tmp_path, "r2-dis-iliski.docx")
    r = temizlik.rapor(yol.read_bytes(), yol.name)
    video = [y["deger"] for y in r["yollar"] if y["tur"] == "Çevrim içi video adresi"]
    assert video == ["https://zzqburo-my.sharepoint.com/personal/ZZQ_VIDEO_HTML_USER/_layouts/15/embed.aspx"]
    maskeli = temizlik.maskeli_rapor(r)
    assert maskeli["sablon_ve_dis_yollar"]["Çevrim içi video adresi"] == 1
    assert "ZZQ" not in json.dumps(maskeli, ensure_ascii=False)

    sonuc = temizlik.temiz_kopya_yaz(yol)
    veri = sonuc["hedef"].read_bytes()
    assert "ZZQ_VIDEO_HTML_USER" not in _isaretler(veri)
    belge = _parcalar(veri)["word/document.xml"].decode("utf-8")
    assert "embeddedHtml" not in belge and "<wp15:webVideoPr " in belge  # öğe kalır, gömme kodu gider
    assert 'r:link="rIdVideo"' in belge
    iliski = re.search(r'<Relationship Id="rIdVideo"[^>]*>', _parcalar(veri)["word/_rels/document.xml.rels"].decode()).group(0)
    assert 'Target="maskeli.invalid"' in iliski
    assert not [y for y in temizlik.rapor(veri, "k.docx")["yollar"]]


def test_f5_ikinci_tarama_gomme_kodunu_ve_adres_yinelemesini_yakalar(tmp_path, monkeypatch):
    veri = _uret(tmp_path, "r2-dis-iliski.docx").read_bytes()
    monkeypatch.setattr(temizlik.docx, "_GOMULU_HTML", _hicbir_sey_eslesmez())
    with pytest.raises(TemizlikHatasi, match="video:word/document.xml"):
        temizlik.temizle(veri, "a.docx")
    monkeypatch.undo()
    assert temizlik._bagimsiz_tarama({"word/document.xml": (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:wp15="http://schemas.microsoft.com/office/word/2012/wordprocessingDrawing">'
        '<wp15:webVideoPr embeddedHtml="&lt;iframe src=&quot;https://a.example/v&quot;&gt;"/></w:document>').encode()}) \
        == ["video:word/document.xml"]


def _yineleyen_belge() -> dict:
    """Bağlı görselin (köprü olmayan dış ilişki) adresi bir öznitelikte de geçer (çizim köprüsünün ipucu)."""
    adres = "https://zzqburo.sharepoint.com/sites/ZZQ_REPEAT_SITE/logo.png"
    govde = ('<w:p><w:r><w:drawing><wp:inline><wp:extent cx="914400" cy="914400"/>'
             f'<wp:docPr id="5" name="Resim 5"><a:hlinkClick r:id="rIdX" tooltip="{adres}"/></wp:docPr>'
             '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>'
             '<pic:nvPicPr><pic:cNvPr id="5" name="Resim 5"/><pic:cNvPicPr/></pic:nvPicPr>'
             '<pic:blipFill><a:blip r:link="rIdImg"/></pic:blipFill><pic:spPr/></pic:pic></a:graphicData></a:graphic>'
             '</wp:inline></w:drawing></w:r></w:p>' + qa.p("GORUNUR_R3_YINELEME")
             + '<w:p><w:r><w:fldSimple w:instr=" INCLUDEPICTURE &quot;https://zzqkeep.example.com/KEEP_FIELD/a.png&quot; "/></w:r></w:p>')
    return qa.temel(govde, doc_rels=[("rIdImg", "image", adres, True),
                                     ("rIdX", "hyperlink", "https://zzqkeep.example.com/KEEP_LINK", True)])


def test_f5_degisen_dis_adresi_yineleyen_oznitelik_de_degisir(tmp_path, monkeypatch):
    yol = _uret(tmp_path, "r3-yineleme.docx", _yineleyen_belge())
    veri = yol.read_bytes()
    cikti, rapor = temizlik.temizle(veri, yol.name)
    assert any("ZZQ_REPEAT_SITE" in y["deger"] for y in rapor["yollar"])
    belge = _parcalar(cikti)["word/document.xml"].decode("utf-8")
    assert "ZZQ_REPEAT_SITE" not in belge and 'tooltip="maskeli.invalid"' in belge
    assert "KEEP_FIELD" in belge  # alan kodu içeriktir, kalır
    assert "KEEP_LINK" in _parcalar(cikti)["word/_rels/document.xml.rels"].decode("utf-8")
    monkeypatch.setattr(temizlik, "_adres_yinelemesi", lambda a, cikan: a.group(0))
    with pytest.raises(TemizlikHatasi, match="dis_adres:word/document.xml"):
        temizlik.temizle(veri, yol.name)


def test_f5_maskeli_kopya_da_video_gomme_kodunu_tasimaz(tmp_path):
    """Ortak `_Ustveri` kodu: maskeli kopyada video ilişkisi zaten değişiyordu (r2), gömme kodu da artık gider."""
    yol = _uret(tmp_path, "r2-dis-iliski.docx")
    hedef = tmp_path / "r2-dis-iliski.maskeli.docx"
    docx_modulu.maskelenmis_yaz(docx_modulu.oku(yol), [], hedef)
    veri = hedef.read_bytes()
    assert "ZZQ_VIDEO_HTML_USER" not in _isaretler(veri)
    assert b"embeddedHtml" not in _parcalar(veri)["word/document.xml"]


# -- F6: izli değişiklik öğeleri -------------------------------------------------------------------------------------
_A = 'w:author="ZZQ_{0}_AUTHOR" w:date="2026-12-03T11:00:00Z"'
_TABLO = ('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr><w:tblGrid><w:gridCol w:w="4000"/>'
          '<w:gridCol w:w="4000"/></w:tblGrid><w:tr><w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/></w:tcPr>'
          + qa.p("GORUNUR_R3_A") + '</w:tc><w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/>{0}</w:tcPr><w:p/></w:tc>'
          '</w:tr></w:tbl>' + qa.p("GORUNUR_R3_B"))
_TEK_SATIR = ('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/></w:tblPr><w:tblGrid><w:gridCol w:w="4000"/></w:tblGrid>'
              '{0}<w:tr><w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/></w:tcPr>' + qa.p("GORUNUR_R3_A")
              + '</w:tc></w:tr></w:tbl>' + qa.p("GORUNUR_R3_B"))
_CXML = '<w:customXml w:uri="urn:zzq" w:element="taraf">{0}<w:r><w:t>GORUNUR_R3_A</w:t></w:r>{1}</w:customXml>'
IZLI_OGELER = {
    # F6: QA r2'nin bulduğu üç hücre öğesi
    "cellIns": _TABLO.format(f'<w:cellIns w:id="1" {_A.format("CELLINS")}/>'),
    "cellDel": _TABLO.format(f'<w:cellDel w:id="1" {_A.format("CELLDEL")}/>'),
    "cellMerge": _TABLO.format(f'<w:cellMerge w:id="1" w:vMerge="cont" {_A.format("CELLMERGE")}/>'),
    # Belirtimde olup r2'de eksik kalan öteki öğeler
    "tblPrExChange": _TEK_SATIR.format(
        f'<w:tr><w:tblPrEx><w:jc w:val="center"/><w:tblPrExChange w:id="1" {_A.format("TBLPREX")}><w:tblPrEx/>'
        '</w:tblPrExChange></w:tblPrEx><w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/></w:tcPr><w:p/></w:tc></w:tr>'),
    "customXmlInsRangeStart": '<w:p>' + _CXML.format(
        f'<w:customXmlInsRangeStart w:id="1" {_A.format("CXINS")}/><w:customXmlInsRangeEnd w:id="1"/>', "") + '</w:p>',
    "customXmlDelRangeStart": '<w:p>' + _CXML.format(
        f'<w:customXmlDelRangeStart w:id="1" {_A.format("CXDEL")}/><w:customXmlDelRangeEnd w:id="1"/>', "") + '</w:p>',
    "customXmlMoveFromRangeStart": '<w:p>' + _CXML.format(
        f'<w:customXmlMoveFromRangeStart w:id="1" {_A.format("CXMF")}/><w:customXmlMoveFromRangeEnd w:id="1"/>', "") + '</w:p>',
    "customXmlMoveToRangeStart": '<w:p>' + _CXML.format(
        f'<w:customXmlMoveToRangeStart w:id="1" {_A.format("CXMT")}/><w:customXmlMoveToRangeEnd w:id="1"/>', "") + '</w:p>',
    "numberingChange": (f'<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/>'
                        f'<w:numberingChange w:id="1" {_A.format("NUMCH")} w:original="%1."/></w:numPr></w:pPr>'
                        '<w:r><w:t>GORUNUR_R3_A</w:t></w:r></w:p>'),
}


@pytest.mark.parametrize("oge", sorted(IZLI_OGELER))
def test_f6_her_izli_degisiklik_ogesi_once_uyarir_onaysiz_yazilmaz_kabul_edilmez(tmp_path, oge):
    yol = _uret(tmp_path, f"r3-izli-{oge}.docx", qa.temel(IZLI_OGELER[oge]))
    r = temizlik.rapor(yol.read_bytes(), yol.name)
    assert r["izli"]["sayi"] == 1 and len(r["izli"]["yazarlar"]) == 1 and r["izli"]["yazarlar"][0].startswith("ZZQ_")
    assert r["uyarilar"][0].startswith("Belgede kabul edilmemiş 1 izli değişiklik var")
    with pytest.raises(TemizlikHatasi, match="kabul edin ya da reddedin"):
        temizlik.temiz_kopya_yaz(yol)
    assert not (tmp_path / f"r3-izli-{oge}-temiz.docx").exists()
    sonuc = temizlik.temiz_kopya_yaz(yol, izli_birak=True)
    belge = _parcalar(sonuc["hedef"].read_bytes())["word/document.xml"].decode("utf-8")
    assert f"<w:{oge} " in belge  # işaret durur: kabul ya da reddedilmedi
    assert re.findall(r'w:author="([^"]*)"', belge) == ["Yazar 1"] and not DATE.search(belge)
    assert not _isaretler(sonuc["hedef"].read_bytes())


def test_f6_qa_hucre_dosyasi_ve_tasima_araligi_yazarlari(tmp_path):
    hucre = _uret(tmp_path, "r2-izli-hucre.docx")
    assert temizlik.rapor(hucre.read_bytes(), hucre.name)["izli"] == {"sayi": 1, "yazarlar": ["ZZQ_CELLINS_AUTHOR"]}
    with pytest.raises(TemizlikHatasi, match="kabul edin ya da reddedin"):
        temizlik.temiz_kopya_yaz(hucre)
    tasima = _uret(tmp_path, "r2-izli-tasima.docx")
    r = temizlik.rapor(tasima.read_bytes(), tasima.name)
    assert r["izli"]["sayi"] == 2  # aralık imleri taşımanın sınırı, ayrı değişiklik sayılmaz
    assert {"ZZQ_MOVFROMRANGE_AUTHOR", "ZZQ_MOVTORANGE_AUTHOR", "ZZQ_MOVFROM_AUTHOR", "ZZQ_MOVTO_AUTHOR"} == set(r["izli"]["yazarlar"])


def test_f6_ikinci_tarama_izli_degisiklik_tarihini_yakalar():
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    parca = f'<w:document xmlns:w="{w}"><w:cellIns w:id="1" w:author="Yazar 1" w:date="2026-12-03T11:00:00Z"/></w:document>'
    assert temizlik._bagimsiz_tarama({"word/document.xml": parca.encode()}) == ["tarih:word/document.xml"]


# -- F7: app.xml ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ad,degerler", [
    ("r2-kapi-app-cdata.docx", {"Şirket": "ZZQ_APP_CDATA_COMPANY", "Yönetici": "ZZQ_APP_MANAGER_SPLIT"}),
    ("r2-kapi-app-onek.docx", {"Şirket": "ZZQ_APP_PREFIX_COMPANY", "Yönetici": "ZZQ_APP_PREFIX_MANAGER",
                               "Şablon": "ZZQ_APP_PREFIX_TPL"}),
])
def test_f7_cdata_yorum_ve_onekli_app_degerleri_raporlanir_ve_temizlenir(tmp_path, ad, degerler):
    yol = _uret(tmp_path, ad)
    r = temizlik.rapor(yol.read_bytes(), ad)
    assert {o["alan"]: o["deger"] for o in r["ozellikler"]} == degerler
    assert "ZZQ" not in json.dumps(temizlik.maskeli_rapor(r), ensure_ascii=False)
    sonuc = temizlik.temiz_kopya_yaz(yol)
    assert not _isaretler(sonuc["hedef"].read_bytes())
    ET.fromstring(_parcalar(sonuc["hedef"].read_bytes())["docProps/app.xml"])


def test_f7_core_cdata_artik_temizlenir(tmp_path):
    """r2'de kapı durduruyordu (fail closed); belge özelliği parçasında CDATA düz metne çevrildiği için artık raporlanır
    ve temizlenir. Önekli Dublin Core (`d:creator`) kalıplara görünmez; kapı yazmayı önceki gibi durdurur."""
    yol = _uret(tmp_path, "r2-kapi-core-cdata.docx")
    assert temizlik.rapor(yol.read_bytes(), yol.name)["ozellikler"] == [{"alan": "Yazar", "deger": "ZZQ_CDATA_CREATOR"}]
    assert not _isaretler(temizlik.temiz_kopya_yaz(yol)["hedef"].read_bytes())
    onek = _uret(tmp_path, "r2-kapi-core-onek.docx")
    with pytest.raises(TemizlikHatasi, match="core:creator"):
        temizlik.temiz_kopya_yaz(onek)


def test_f7_ikinci_tarama_app_xml_in_her_alanina_bakar(tmp_path, monkeypatch):
    veri = _uret(tmp_path, "r2-kapi-app-onek.docx").read_bytes()
    monkeypatch.setattr(temizlik.docx, "_APP_TEMIZLE", re.compile(r"(?!x)(x)(x)(x)"))  # üç grup: sub kalıbı
    with pytest.raises(TemizlikHatasi, match=r"app:Company, app:Manager, app:Template"):
        temizlik.temizle(veri, "a.docx")
    monkeypatch.undo()
    ep = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
    vt = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
    tara = lambda xml: temizlik._bagimsiz_tarama({"docProps/app.xml": xml.encode("utf-8")})  # noqa: E731
    assert tara(f'<x:Properties xmlns:x="{ep}"><x:Company><![CDATA[A]]></x:Company><x:Manager>B<!-- c -->D</x:Manager>'
                '<x:DigSig/><x:Bilinmeyen>E</x:Bilinmeyen></x:Properties>') == ["app:Company", "app:Manager", "app:Bilinmeyen"]
    assert tara(f'<Properties xmlns="{ep}" xmlns:vt="{vt}"><TitlesOfParts><vt:vector size="1" baseType="lpstr">'
                '<vt:lpstr>Gizli Başlık</vt:lpstr></vt:vector></TitlesOfParts><TotalTime>12</TotalTime></Properties>') \
        == ["app:lpstr", "app:TotalTime"]
    # Word'ün normal app.xml'i (temizlenmiş): sayılar, uygulama, başlık çiftleri kalır.
    assert tara(f'<Properties xmlns="{ep}" xmlns:vt="{vt}"><Template></Template><TotalTime>0</TotalTime><Pages>1</Pages>'
                '<Words>3</Words><Characters>20</Characters><Application>Microsoft Office Word</Application>'
                '<DocSecurity>0</DocSecurity><Lines>1</Lines><Paragraphs>1</Paragraphs><ScaleCrop>false</ScaleCrop>'
                '<HeadingPairs><vt:vector size="2" baseType="variant"><vt:variant><vt:lpstr>Başlık</vt:lpstr></vt:variant>'
                '<vt:variant><vt:i4>1</vt:i4></vt:variant></vt:vector></HeadingPairs><TitlesOfParts><vt:vector size="1" '
                'baseType="lpstr"><vt:lpstr></vt:lpstr></vt:vector></TitlesOfParts><Company></Company>'
                '<LinksUpToDate>false</LinksUpToDate><CharactersWithSpaces>22</CharactersWithSpaces><SharedDoc>false</SharedDoc>'
                '<HyperlinksChanged>false</HyperlinksChanged><AppVersion>16.0000</AppVersion></Properties>') == []


# -- F8: Office eklentisi ayarları --------------------------------------------------------------------------------------
def test_f8_eklenti_ayarlari_raporlanir_temizlenir_claudea_yalniz_sayi(tmp_path):
    yol = _uret(tmp_path, "r2-dis-iliski.docx")
    r = temizlik.rapor(yol.read_bytes(), yol.name)
    eklenti = [d for d in r["diger"] if d["alan"] == "Office eklentisi ayarları"]
    assert eklenti == [{"alan": "Office eklentisi ayarları", "sayi": 2, "deger": "wa000000000"}]
    maskeli = json.dumps(temizlik.maskeli_rapor(r), ensure_ascii=False)
    assert temizlik.maskeli_rapor(r)["diger"]["Office eklentisi ayarları"] == 2
    assert "wa000000000" not in maskeli and "ZZQ" not in maskeli

    veri = temizlik.temiz_kopya_yaz(yol)["hedef"].read_bytes()
    assert not {"ZZQ_WEBEXT_USER", "ZZQ_WEBEXT_MATTER"} & _isaretler(veri)
    kok = ET.fromstring(_parcalar(veri)["word/webextensions/webextension1.xml"])
    assert kok.find(WE + "properties") is not None and kok.find(WE + "properties").findall(WE + "property") == []
    assert kok.find(WE + "reference").get("id") == "wa000000000"  # eklentinin kendisi kalır
    assert not [d for d in temizlik.rapor(veri, "k.docx")["diger"] if d["alan"] == "Office eklentisi ayarları"]


def test_f8_ikinci_tarama_eklenti_ayarini_yakalar(tmp_path, monkeypatch):
    veri = _uret(tmp_path, "r2-dis-iliski.docx").read_bytes()
    monkeypatch.setattr(temizlik, "_EKLENTI_AYARI", _hicbir_sey_eslesmez())
    with pytest.raises(TemizlikHatasi, match="eklenti:word/webextensions/webextension1.xml"):
        temizlik.temizle(veri, "a.docx")


def test_f5_f8_mcp_raporu_ve_kopyasi(islem, tmp_path):  # noqa: F811
    yol = _uret(tmp_path, "r2-dis-iliski.docx")
    rapor = _mcp_cagir(islem, ARAC, {"dosya": str(yol)})
    giden = json.dumps(rapor, ensure_ascii=False)
    assert "ZZQ" not in giden and "wa000000000" not in giden and "sharepoint" not in giden.lower()
    assert rapor["rapor"]["sablon_ve_dis_yollar"]["Çevrim içi video adresi"] == 1
    assert rapor["rapor"]["diger"]["Office eklentisi ayarları"] == 2
    yazildi = _mcp_cagir(islem, ARAC, {"dosya": str(yol), "yaz": True})
    kopya = tmp_path / yazildi["temiz_kopya"]
    assert not {"ZZQ_VIDEO_HTML_USER", "ZZQ_WEBEXT_USER", "ZZQ_WEBEXT_MATTER"} & _isaretler(kopya.read_bytes())
