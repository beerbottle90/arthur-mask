"""T114 Kalite r1 durumları regresyon testi: QA'nın kendi sentetik dosyaları (`qa_t114_belge.py`) temizlenir, kopyanın her
parçası QA'nın yöntemiyle taranır (ElementTree okuyucu, ArthurMask'in kendi doğrulamasından bağımsız).

Dört dosya: `qa-tam` (her gizli bilgi türü, HLinks dahil), `qa-izli` (7 izli değişiklik), `qa-sablon-http` (SharePoint
şablonu), `qa-uretici` (Word dışı üretici: tek tırnaklı öznitelik, dc:publisher, dc:contributor). Kalabilecek işaretler
yalnız tasarım gereği temizlenmeyen ve raporda uyarılanlardır: biçemle gizli metin, onun biçem adı, alan kodundaki yol.
"""

import hashlib
import io
import json
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from arthur_mask import docx as docx_modulu
from arthur_mask import temizlik
from arthur_mask.temizlik import TemizlikHatasi

from . import qa_t114_belge as qa
from .test_servis_kopru import _mcp_cagir, islem  # noqa: F401  (fixture)

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
GOVDE = re.compile(r"^word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$")
TASARIM_GEREGI = {"ZZQ", "ZZQGizliBicem", "ZZQ_STYLE_HIDDEN", "ZZQ_FIELD_USER"}
DOSYALAR = {
    "qa-tam.docx": dict(izli=False, sablon_http=False),
    "qa-izli.docx": dict(izli=True, sablon_http=False),
    "qa-sablon-http.docx": dict(izli=False, sablon_http=True),
    "qa-uretici.docx": dict(izli=False, sablon_http=False, uzak_tirnak=True),
}


def _uret(klasor: Path, ad: str) -> Path:
    yol = klasor / ad
    qa.yaz(yol, qa.belge(**DOSYALAR[ad]))
    return yol


def _parcalar(veri: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(veri)) as zf:
        return {i.filename: zf.read(i.filename) for i in zf.infolist()}


def _gorunur(xml: bytes) -> str:
    """QA'nın okuyucusu: doğrudan gizlenmemiş run'ların w:t ve w:delText metni, paragraf sonu '\\n'."""
    satirlar = []
    for p in ET.fromstring(xml).iter(W + "p"):
        sat = []
        for r in p.iter(W + "r"):
            rpr = r.find(W + "rPr")
            v = rpr.find(W + "vanish") if rpr is not None else None
            if v is not None and v.get(W + "val", "true").lower() not in ("0", "false", "off"):
                continue
            sat += [c.text or "" for c in r if c.tag in (W + "t", W + "delText")]
        satirlar.append("".join(sat))
    return "\n".join(satirlar)


def _isaretler(veri: bytes) -> set:
    return {m.decode() for v in _parcalar(veri).values() for m in re.findall(rb"ZZQ\w*", v)}


@pytest.mark.parametrize("ad", sorted(DOSYALAR))
def test_qa_dosyasi_temiz_kopyada_iz_birakmaz(tmp_path, ad):
    yol = _uret(tmp_path, ad)
    once = hashlib.sha256(yol.read_bytes()).hexdigest()
    izli = DOSYALAR[ad]["izli"]
    if izli:
        with pytest.raises(TemizlikHatasi, match="kabul edin ya da reddedin"):
            temizlik.temiz_kopya_yaz(yol)
        assert not (tmp_path / "qa-izli-temiz.docx").exists()
    sonuc = temizlik.temiz_kopya_yaz(yol, izli_birak=izli)
    assert hashlib.sha256(yol.read_bytes()).hexdigest() == once == sonuc["ozgun_sha256_sonra"]

    ozgun, temiz = _parcalar(yol.read_bytes()), _parcalar(sonuc["hedef"].read_bytes())
    kalan = {}
    for parca, v in temiz.items():
        fazla = {m.decode() for m in re.findall(rb"ZZQ\w*", v)} - TASARIM_GEREGI
        if fazla:
            kalan[parca] = sorted(fazla)
        assert b"rsid" not in v, parca
    assert kalan == {}, kalan
    gorunen = lambda parcalar: {m for v in parcalar.values() for m in re.findall(rb"GORUNUR_\w+", v)}  # noqa: E731
    assert gorunen(ozgun) == gorunen(temiz)
    for parca in ozgun:
        if GOVDE.match(parca):
            assert _gorunur(ozgun[parca]) == _gorunur(temiz[parca]), parca

    # Paket bütün: her XML ayrışır, her iç ilişki ve içerik türü kaydı bir parçaya çıkar.
    for parca, v in temiz.items():
        if parca.endswith((".xml", ".rels")):
            kok = ET.fromstring(v)
        if parca.endswith(".rels"):
            klasor, dosya = posixpath.split(parca)
            sahip = posixpath.join(posixpath.dirname(klasor), dosya[:-5]) if dosya != ".rels" else ""
            for iliski in kok:
                if iliski.get("TargetMode") == "External":
                    continue
                h = iliski.get("Target")
                hedef = h.lstrip("/") if h.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(sahip), h))
                assert hedef in temiz, (parca, h)
    for kayit in ET.fromstring(temiz["[Content_Types].xml"]):
        if kayit.get("PartName"):
            assert kayit.get("PartName").lstrip("/") in temiz

    r = temizlik.rapor(sonuc["hedef"].read_bytes(), sonuc["hedef"].name)
    assert r["bulgu_var"] is izli  # izli değişiklikler bilerek bırakıldıysa yalnız onlar kalır
    if izli:
        assert r["izli"]["sayi"] == 7 and all(re.fullmatch(r"Yazar \d", y) for y in r["izli"]["yazarlar"])


@pytest.mark.parametrize("ad", sorted(DOSYALAR))
def test_qa_dosyasinin_raporu_f1_f2_f3_degerlerini_gosterir_claudea_gondermez(tmp_path, ad):
    veri = _uret(tmp_path, ad).read_bytes()
    r = temizlik.rapor(veri, ad)
    alanlar = {o["alan"]: o["deger"] for o in r["ozellikler"]}
    assert "ZZQ_HLINKS_USER" in alanlar["Köprü adres listesi"]  # F1
    sablon = [y["deger"] for y in r["yollar"] if y["tur"] == "Şablon yolu"]
    assert len(sablon) == 1 and ("ZZQ_SP_SITE" in sablon[0]) is DOSYALAR[ad]["sablon_http"]  # F2
    assert {"ZZQ_LINKIMG_USER", "ZZQ_UNC_SHARE"} <= {m for y in r["yollar"] for m in re.findall(r"ZZQ\w*", y["deger"])}
    if ad == "qa-uretici.docx":  # F3
        assert alanlar["Yayımcı"] == "ZZQ_DC_PUBLISHER" and alanlar["Katkıda bulunan"] == "ZZQ_DC_CONTRIB"
        assert r["rsid"]["sayi"] == temizlik.rapor(_uret(tmp_path, "qa-tam.docx").read_bytes(), "x")["rsid"]["sayi"]
    giden = json.dumps(temizlik.maskeli_rapor(r), ensure_ascii=False)
    assert re.findall(r"ZZQ\w*", giden) == [] and "Users" not in giden


def test_qa_sablon_http_mcp_raporu_ve_kopyasi(islem, tmp_path):  # noqa: F811
    yol = _uret(tmp_path, "qa-sablon-http.docx")
    rapor = _mcp_cagir(islem, "arthur_mask_gondermeden_once_temizle", {"dosya": str(yol)})
    assert re.findall(r"ZZQ\w*", json.dumps(rapor, ensure_ascii=False)) == []
    assert rapor["rapor"]["sablon_ve_dis_yollar"]["Şablon yolu"] == 1
    yazildi = _mcp_cagir(islem, "arthur_mask_gondermeden_once_temizle", {"dosya": str(yol), "yaz": True})
    kopya = tmp_path / yazildi["temiz_kopya"]
    assert not {"ZZQ_SP_SITE", "ZZQ_SP_TEMPLATE", "ZZQ_HLINKS_USER", "ZZQ_HLINKS_FILE"} & _isaretler(kopya.read_bytes())


def test_qa_g1_maskeli_kopya_f1_f2_degerlerini_tasimaz(tmp_path):
    """QA gözlemi G1: maskeli kopya yolu (değişiklik olmadan çağrıldığında) da F1 ve F2 değerlerini taşımaz."""
    yol = _uret(tmp_path, "qa-sablon-http.docx")
    hedef = tmp_path / "qa-sablon-http.maskeli.docx"
    docx_modulu.maskelenmis_yaz(docx_modulu.oku(yol), [], hedef)
    assert not {"ZZQ_SP_SITE", "ZZQ_SP_TEMPLATE", "ZZQ_HLINKS_USER", "ZZQ_HLINKS_FILE"} & _isaretler(hedef.read_bytes())
