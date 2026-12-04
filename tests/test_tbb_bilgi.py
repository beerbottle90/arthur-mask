"""TBB rehberi bilgi satırı (C1): inceleme penceresinde sabit bir satır, UYAP köprüsüyle aynı sözlerle, üç dilde.

Satır yalnız bilgi verir: düğme, kutu, bağlantı ya da kod içermez; Onayla isteği ondan bir alan beklemez, teslim
engellenmez. Pencere Windows ve macOS'ta aynı arayüz dosyasıdır."""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

ARAYUZ = Path(__file__).resolve().parents[1] / "arthur_mask" / "arayuz"

# arthur-uyap server.py TBB_UYARISI ile dil-az.json ve dil-en.json karşılıkları (harfi harfine aynı kalmalı).
TBB = {
    "tr": "TBB rehberine göre dava ve icra evrakı incelemesi özel güvenceye bağlıdır (s. 15); bireysel Claude "
          "ya da ChatGPT planı kapalı sistem sayılmayabilir. Büronuzun politikasına göre devam edin.",
    "az": "TBB bələdçisinə görə məhkəmə işi və icra sənədlərinin araşdırılması xüsusi təminata bağlıdır (s. 15); "
          "fərdi Claude və ya ChatGPT planı qapalı sistem sayılmaya bilər. Büronuzun siyasətinə uyğun davam edin.",
    "en": "Under the TBB guide, reviewing case and enforcement documents requires special safeguards (p. 15); "
          "an individual Claude or ChatGPT plan may not count as a closed system. Continue according to your "
          "office's policy.",
}


class _Satir(HTMLParser):
    """#tbb-bilgi ögesini, içindeki etiketleri ve hangi section içinde olduğunu toplar."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.bolum = None
        self.bolum_ici = None
        self.oznitelik = None
        self.icerik = []
        self.ic_etiketler = []
        self._icinde = False

    def handle_starttag(self, etiket, oznitelikler):
        o = dict(oznitelikler)
        if etiket == "section":
            self.bolum = o.get("id")
        if self._icinde:
            self.ic_etiketler.append(etiket)
        if o.get("id") == "tbb-bilgi":
            self._icinde, self.oznitelik, self.bolum_ici = True, o, self.bolum

    def handle_endtag(self, etiket):
        if self._icinde and etiket == "p":
            self._icinde = False
        if etiket == "section":
            self.bolum = None

    def handle_data(self, veri):
        if self._icinde:
            self.icerik.append(veri)


@pytest.fixture(scope="module")
def satir():
    s = _Satir()
    s.feed((ARAYUZ / "index.html").read_text(encoding="utf-8"))
    assert s.oznitelik is not None, "inceleme penceresinde TBB bilgi satırı yok"
    return s


def test_satir_inceleme_penceresinde_ve_turkce(satir):
    assert satir.bolum_ici == "inceleme"
    assert "".join(satir.icerik).strip() == TBB["tr"]
    assert "data-cev" in satir.oznitelik  # seçili dile çevrilir
    assert "hidden" not in satir.oznitelik


@pytest.mark.parametrize("dil", ["az", "en"])
def test_satir_her_dilde_uyap_ile_ayni(dil):
    sozluk = json.loads((ARAYUZ / f"dil-{dil}.json").read_text(encoding="utf-8"))
    assert sozluk[TBB["tr"]] == TBB[dil]


def test_satir_yalniz_bilgi_verir_engellemez(satir):
    # Düğme, onay kutusu, bağlantı ya da kod kutusu yok: tıklanacak ya da yazılacak bir şey istemez.
    assert not set(satir.ic_etiketler) & {"button", "input", "a", "textarea", "select", "code", "dialog"}
    assert satir.oznitelik.get("role") == "note"
    js = (ARAYUZ / "uygulama.js").read_text(encoding="utf-8")
    # Satır arayüzde sabittir; betik onu gizlemez, Onayla isteğine TBB alanı eklemez, açılır pencere yok.
    assert "tbb" not in js.lower()
    onay = re.search(r"/onay`, \{(.*?)\}\);", js, re.S)
    assert onay, "Onayla isteği bulunamadı"
    alanlar = set(re.findall(r"^\s*(\w+):", onay.group(1), re.M))
    assert alanlar == {"maskelenecek", "birakilacak", "gerekce", "kategoriler"}


def test_yazim_kurallari():
    metinler = list(TBB.values())
    for metin in metinler:
        assert "rumuz" not in metin.lower()
        assert not re.search(r"Arthur\s+Mask", metin)
        assert not re.search(r"[‒-―]", metin)  # uzun ya da kısa tire yok
