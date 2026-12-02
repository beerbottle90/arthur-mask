"""CLI, yerel arayüz ve MCP köprüsünün ortak kullandığı maskeleme / geri açma işlemleri."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, List, Tuple

from . import kirmizi_hat, rapor
from .belgeler import Belge
from .kasa import Kasa
from .maskeleyici import Degisiklik, degisiklikleri_uygula, geri_acma_degisiklikleri, maskele

if TYPE_CHECKING:  # motor modülü presidio ve spaCy'yi yükler (~11 sn); çalışma anında geç içe aktarılır
    from .motor import Bulgu, MaskeMotoru


@dataclass
class MaskelemeSonucu:
    belge: Belge
    bulgular: List[Bulgu]
    supheli: List[Bulgu]
    degisiklikler: List[Degisiklik]
    maskeli_metin: str
    kirmizi: List[kirmizi_hat.KirmiziHatUyarisi]
    artik: List[Tuple[int, str]]
    rapor: str
    # Kimseye sorulamayan yolda (CLI, arthur-uyap) maskelenen "Emin olunamayanlar" adayı sayısı; arayüzde 0.
    supheli_maskelenen: int = 0

    @property
    def etiket_sayisi(self) -> int:
        return len({d[2] for d in self.degisiklikler})


OTOMATIK_KAYNAK = "otomatik: emin olunamayan"


def maskele_belge(belge: Belge, motor: MaskeMotoru, kasa: Kasa, supheliyi_maskele: bool = True) -> MaskelemeSonucu:
    """Belgeyi maskeler.

    ``supheliyi_maskele`` kimseye sorulamayan yollar içindir (CLI ``arthur-mask maskele``, arthur-uyap): arayüzün
    avukata "Emin olunamayanlar" diye sorduğu adayların hepsi (motorun eşik altı adayları ve artık tarama adayları)
    maskelenir. Gereksiz gizlenen bir numara, sızan bir esas numarasından ucuzdur. Arayüz ``False`` verir ve avukata
    sormaya devam eder (varsayılan cevap "Maskele"). Adaylar dışındaki yayımlanmış içtihat atıfları okunur kalır.
    """
    from .motor import artik_adaylari, artik_tarama

    bulgular, supheli = motor.analiz(belge.metin)
    maskelenen = 0
    if supheliyi_maskele:
        # Artık tarama adayları motordan geçmez: avukatın sözlükte "maskeleme:" dediği ifade burada da açık kalır.
        sozluk = getattr(motor, "sozluk", None)
        izinli = list(sozluk.izinli_araliklar(belge.metin)) if sozluk is not None else []
        artiklar = [b for b in artik_adaylari(belge.metin, list(bulgular) + list(supheli))
                    if not any(a <= b.bas and b.son <= z for a, z in izinli)]
        adaylar = list(supheli) + artiklar
        if adaylar:
            ek = [replace(b, skor=1.0, kaynak=OTOMATIK_KAYNAK) for b in adaylar]
            bulgular = sorted(list(bulgular) + ek, key=lambda b: b.bas)
            supheli = adaylar
            maskelenen = len(adaylar)
    maskeli, degisiklikler = maskele(belge.metin, bulgular, kasa)
    kirmizi = kirmizi_hat.tara(belge.metin)
    artik = artik_tarama(maskeli)
    rapor_metni = rapor.olustur(
        belge.yol.name, motor.profil, belge.metin, bulgular, degisiklikler,
        supheli, kirmizi, artik, belge.uyarilar, supheli_maskelendi=bool(maskelenen),
    )
    return MaskelemeSonucu(belge, bulgular, supheli, degisiklikler, maskeli, kirmizi, artik, rapor_metni,
                           supheli_maskelenen=maskelenen)


def geri_ac_metin(metin: str, kasa: Kasa) -> Tuple[str, List[Degisiklik], List[str]]:
    degisiklikler, bilinmeyen = geri_acma_degisiklikleri(metin, kasa)
    return degisiklikleri_uygula(metin, degisiklikler), degisiklikler, bilinmeyen


def varsayilan_cikti(girdi: Path, ek: str, uzanti: str) -> Path:
    ad = girdi.stem.replace(".maskeli", "").replace(".acik", "")
    return girdi.with_name(f"{ad}.{ek}{uzanti}")
