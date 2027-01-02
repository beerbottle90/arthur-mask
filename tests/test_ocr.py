"""Taranmış belge: yerel OCR, metin maskeleme ve görüntüye kalıcı etiket basma."""

from pathlib import Path
from types import SimpleNamespace

import pytest

rapidocr = pytest.importorskip("rapidocr")
pytest.importorskip("pypdfium2")

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from arthur_mask import belgeler  # noqa: E402
from arthur_mask.goruntu import ETIKET_ZEMIN, OcrMotoru, maskeli_goruntu  # noqa: E402
from arthur_mask.kasa import Kasa  # noqa: E402
from arthur_mask.servis import maskele_belge  # noqa: E402

SATIRLAR = [
    "DAVACI : Şebnem KURT (T.C. Kimlik No: 12345678950)",
    "Adres : Barbaros Mah. Lale Sk. No:14 D:3 Ataşehir/İSTANBUL",
    "SELLER: Harrow & Vale Holdings Limited, Passport No: U12345678",
]


def _tarama(yol, bicim):
    yollar = ("C:/Windows/Fonts/times.ttf", "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf")  # Linux (OSS Scanner imajı)
    font = ImageFont.truetype(next((y for y in yollar if Path(y).exists()), yollar[0]), 34)
    img = Image.new("RGB", (1654, 700), "white")
    ciz = ImageDraw.Draw(img)
    for i, satir in enumerate(SATIRLAR):
        ciz.text((120, 120 + 90 * i), satir, fill=(20, 20, 20), font=font)
    img.save(yol, bicim, **({"quality": 80} if bicim == "JPEG" else {"resolution": 200}))


@pytest.mark.parametrize("uzanti, bicim", [(".jpg", "JPEG"), (".pdf", "PDF")])
def test_taranmis_belge_maskelenir_ve_goruntuye_basilir(tmp_path, motor, uzanti, bicim):
    kaynak = tmp_path / f"tarama{uzanti}"
    _tarama(kaynak, bicim)
    belge = belgeler.ac(kaynak)
    assert belge.ocr and belge.cikti_uzantisi == ".pdf"
    sonuc = maskele_belge(belge, motor, Kasa())
    for deger in ("Şebnem", "12345678950", "Barbaros", "Harrow", "U12345678"):
        assert deger not in sonuc.maskeli_metin, (deger, sonuc.maskeli_metin)

    hedef = tmp_path / "maskeli.pdf"
    belge.yaz(sonuc.degisiklikler, hedef)
    # Maskeli PDF yalnız görüntüdür: metin katmanı yoktur ve yeniden OCR'da gerçek değer çıkmaz.
    from pypdf import PdfReader
    assert not (PdfReader(str(hedef)).pages[0].extract_text() or "").strip()
    yeniden = belgeler.ac(hedef)
    for deger in ("12345678950", "U12345678", "Barbaros"):
        assert deger not in yeniden.metin, (deger, yeniden.metin)


def _oku(*satirlar):
    """(metin, x0, y0, x1, y1) satırlarını OCR sonucu gibi verir; okuyucunun kendisi çalışmaz, yalnız dizilim denenir."""
    kutular = [[(x0, y0), (x1, y0), (x1, y1), (x0, y1)] for _, x0, y0, x1, y1 in satirlar]
    sonuc = SimpleNamespace(boxes=kutular, txts=[s[0] for s in satirlar], scores=[0.99] * len(satirlar), word_results=None)
    okuyucu = OcrMotoru.__new__(OcrMotoru)
    okuyucu._ocr = lambda _: sonuc
    return okuyucu.oku(Image.new("RGB", (1000, 600), "white"))


def test_farkli_yukseklikte_ardisik_satirlar_yukaridan_asagi_dizilir():
    sayfa = _oku(("KİRA SÖZLEŞMESİ", 100, 100, 500, 130),
                 ("Kiraya veren: Deniz Örnek", 100, 150, 700, 200),
                 ("Kiracı: Ada Deneme", 100, 215, 600, 245),
                 ("Adres: Lale Sokak", 100, 262, 600, 306))
    assert sayfa.metin.split("\n") == ["KİRA SÖZLEŞMESİ", "Kiraya veren: Deniz Örnek", "Kiracı: Ada Deneme", "Adres: Lale Sokak"]


def test_yan_yana_iki_sutun_soldan_saga_dizilir():
    # Sağ sütunun kutusu daha yüksek ve üst kenarı daha yukarıda; yine de aynı satırdır.
    sayfa = _oku(("Taraflar", 100, 100, 300, 130),
                 ("Ada Deneme", 520, 144, 800, 188),
                 ("Kiracı", 100, 152, 300, 182),
                 ("Lale Sokak", 520, 205, 800, 235),
                 ("Adres", 100, 209, 300, 239))
    assert sayfa.metin.split("\n") == ["Taraflar", "Kiracı", "Ada Deneme", "Adres", "Lale Sokak"]


def test_dizilim_sozcuk_konumunu_ve_maskelenen_yeri_bozmaz():
    sayfa = _oku(("Kira bedeli", 100, 100, 500, 130),
                 ("Kiraya veren Deniz", 100, 150, 700, 200),
                 ("Son satır", 100, 215, 600, 245))
    assert all(sayfa.metin[s.bas:s.son] == s.metin for s in sayfa.sozcukler)
    bas = sayfa.metin.index("Deniz")
    maskeli = maskeli_goruntu(sayfa, [(bas, bas + len("Deniz"), "")])
    assert maskeli.getpixel((620, 175)) == ETIKET_ZEMIN
    for nokta in ((150, 175), (300, 115), (300, 230)):  # aynı satırın başı, üst ve alt satır
        assert maskeli.getpixel(nokta) == (255, 255, 255)
