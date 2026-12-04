"""Windows kurulum betiği (paketleme/ArthurMask.iss): kısayollar sürüm taşır, güncelleme eski kısayol bırakmaz (T049).

Kural 10.11: kurulumun koyduğu her simge bitişik adla ve sürüm numarasıyla durur ("ArthurMask <sürüm>"). Betik
metin olarak okunur; Inno Setup gerekmez, macOS'ta da koşar. Silme kalıpları Inno'nun * ve ? jokerleriyle eşlenir.
"""

import fnmatch
import re
from pathlib import Path

ISS = Path(__file__).resolve().parents[1] / "paketleme" / "ArthurMask.iss"


def _bolum(ad: str) -> list:
    satirlar, icinde = [], False
    for satir in ISS.read_text(encoding="utf-8").splitlines():
        s = satir.strip()
        if s.startswith("[") and s.endswith("]"):
            icinde = s == f"[{ad}]"
            continue
        if icinde and s and not s.startswith(";"):
            satirlar.append(s)
    return satirlar


def _adlar(ad: str) -> list:
    return [re.search(r'Name: "([^"]+)"', s).group(1) for s in _bolum(ad)]


def _silinenler(adlar):
    """InstallDelete kalıplarının sildiği dosyalar (klasör sabitiyle birlikte)."""
    kaliplar = [k for k in _adlar("InstallDelete") if k.endswith(".lnk")]
    return {a for a in adlar if any(fnmatch.fnmatchcase(a, k) for k in kaliplar)}


def test_her_kisayol_surum_tasir():
    adlar = _adlar("Icons")
    assert len(adlar) == 3
    eksik = [a for a in adlar if not a.endswith(" {#Surum}")]
    assert not eksik, f"[Icons] adı {{#Surum}} taşımalı: {eksik}"
    assert all("Arthur Mask" not in a for a in adlar)


def test_guncelleme_eski_kisayol_birakmaz():
    eski = [
        "{userprograms}\\ArthurMask.lnk", "{userprograms}\\Arthur Mask.lnk",
        "{userprograms}\\ArthurMask 1.5.0.lnk", "{userprograms}\\ArthurMask 12.0.1.lnk",
        "{userprograms}\\ArthurMask Kullanım Notları.lnk", "{userprograms}\\Arthur Mask Kullanım Notları.lnk",
        "{userprograms}\\ArthurMask Kullanım Notları 1.5.1.lnk",
        "{userdesktop}\\ArthurMask.lnk", "{userdesktop}\\Arthur Mask.lnk", "{userdesktop}\\ArthurMask 1.4.1.lnk",
    ]
    assert _silinenler(eski) == set(eski)


def test_yazilan_kisayollar_sonraki_guncellemede_silinir():
    yeni = [a.replace("{#Surum}", "1.5.1") + ".lnk" for a in _adlar("Icons")]
    assert _silinenler(yeni) == set(yeni)


def test_baska_dosyaya_dokunulmaz():
    baska = ["{userdesktop}\\ArthurMask Belgelerim.lnk", "{userdesktop}\\ArthurLegal 3.5.7.lnk",
             "{userprograms}\\ArthurLegal\\ArthurLegal 3.5.7.lnk", "{userdesktop}\\ArthurMask notlar.txt"]
    assert _silinenler(baska) == set()
