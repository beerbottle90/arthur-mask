"""T044: kimseye sorulamayan yollarda (CLI, servis.maskele_belge, arthur-uyap) "Emin olunamayanlar" maskelenir.

Arayüz avukata sormaya devam eder (varsayılan "Maskele"); emin olunamayanlar listesine girmeyen yayımlanmış
içtihat atıfları okunur kalır. Bütün veriler uydurmadır.
"""

import base64
import secrets
from pathlib import Path

import pytest

from arthur_mask import belgeler, cli
from arthur_mask.depo import Depo
from arthur_mask.anahtar import ORTAM_DEGISKENI
from arthur_mask.islem import Islem
from arthur_mask.kasa import PAROLA_DEGISKENI, Kasa
from arthur_mask.servis import OTOMATIK_KAYNAK, maskele_belge

# Kendi dosya işareti ilk 1500 karakterin dışında: motor bu numarayı "Emin olunamayanlar"a koyar (test_motor.py).
_DOLGU = "Taraflar arasındaki uyuşmazlığın esasına ilişkin açıklamalar. " * 30
METIN = _DOLGU + (
    "\nYargıtay 3. HD'nin dosyamız 2023/4567 E. hakkındaki kararı beklenmektedir. "
    "Emsal olarak Yargıtay 3. HD, 2019/1234 E., 2020/5678 K. sayılı kararı da bu yöndedir.\n"
)


def _belge(tmp_path: Path, metin: str = METIN) -> belgeler.Belge:
    yol = tmp_path / "dilekce.txt"
    yol.write_text(metin, encoding="utf-8")
    return belgeler.ac(yol)


def test_motor_kendi_numarayi_emin_olunamayanlara_koyar(motor):
    kesin, supheli = motor.analiz(METIN)
    assert not any("2023/4567" in b.metin for b in kesin)
    assert any("2023/4567" in b.metin for b in supheli)


def test_servis_emin_olunamayanlari_maskeler(tmp_path, motor):
    sonuc = maskele_belge(_belge(tmp_path), motor, Kasa())
    assert "2023/4567" not in sonuc.maskeli_metin
    assert sonuc.supheli_maskelenen >= 1
    assert sonuc.supheli_maskelenen == len(sonuc.supheli)
    assert all(b.metin not in sonuc.maskeli_metin for b in sonuc.supheli)
    assert any(b.kaynak == OTOMATIK_KAYNAK for b in sonuc.bulgular)
    # Emin olunamayanlara girmeyen yayımlanmış atıf okunur kalır.
    assert "2019/1234 E., 2020/5678 K." in sonuc.maskeli_metin
    assert "Emin olunamayan adaylar (maskelendi)" in sonuc.rapor
    assert "(maskelenmedi)" not in sonuc.rapor


def test_servis_sayiyi_verir_degeri_vermez(tmp_path, motor):
    sonuc = maskele_belge(_belge(tmp_path), motor, Kasa())
    assert isinstance(sonuc.supheli_maskelenen, int)
    # Sayı alanı değer taşımaz; değer yalnız yerel raporda ve kasada durur.
    assert "2023/4567" not in str(sonuc.supheli_maskelenen)


def test_servis_sormak_isteyen_icin_eski_davranis(tmp_path, motor):
    sonuc = maskele_belge(_belge(tmp_path), motor, Kasa(), supheliyi_maskele=False)
    assert "2023/4567" in sonuc.maskeli_metin
    assert sonuc.supheli_maskelenen == 0
    assert any("2023/4567" in b.metin for b in sonuc.supheli)
    assert "(maskelenmedi)" in sonuc.rapor


def test_servis_aday_yoksa_degismez(tmp_path, motor):
    sonuc = maskele_belge(_belge(tmp_path, "Sözleşme bedeli ödenmiştir. Sayın Mahkeme'ye arz olunur.\n"), motor, Kasa())
    assert sonuc.supheli_maskelenen == 0
    assert sonuc.supheli == []


def test_cli_emin_olunamayanlari_maskeler_ve_soyler(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(PAROLA_DEGISKENI, "test")
    girdi = tmp_path / "dilekce.txt"
    girdi.write_text(METIN, encoding="utf-8")
    assert cli.main(["maskele", str(girdi), "--semantik", "kapali"]) == 0
    cikti = (tmp_path / "dilekce.maskeli.txt").read_text(encoding="utf-8")
    assert "2023/4567" not in cikti
    assert "2019/1234 E., 2020/5678 K." in cikti
    yazilan = capsys.readouterr().out
    assert "aday da maskelendi" in yazilan
    assert "maskelenmedi" not in yazilan
    assert "2023/4567" not in yazilan
    rapor = (tmp_path / "dilekce.maske-raporu.md").read_text(encoding="utf-8")
    assert "Emin olunamayan adaylar (maskelendi)" in rapor
    # Geri açma kasadaki gerçek değeri yerine koyar.
    assert cli.main(["geri-ac", str(tmp_path / "dilekce.maskeli.txt"), "--kasa", str(tmp_path / "dosya.kasa")]) == 0
    assert "2023/4567" in (tmp_path / "dilekce.acik.txt").read_text(encoding="utf-8")


@pytest.fixture
def islem(tmp_path, monkeypatch, motor):
    monkeypatch.setenv(ORTAM_DEGISKENI, base64.b64encode(secrets.token_bytes(32)).decode())
    islem = Islem(Depo(secrets.token_bytes(32), kok=tmp_path / "ArthurMask"), semantik=False)
    islem._motor = motor
    islem._motor_hazir.set()
    klasor = islem.depo.dosya_olustur("2026-099 deneme")
    islem.depo.aktif_dosya = klasor
    return islem


def test_arayuz_avukata_sormaya_devam_eder(islem):
    klasor = islem.depo.aktif_dosya
    kayit = islem.arayuz_belge_isle(klasor, "dilekce.txt", METIN.encode("utf-8"))
    assert kayit["durum"] != "hazir"
    assert any("2023/4567" in s["metin"] for s in kayit["supheli"])
    assert "2023/4567" in kayit["maskeli_metin"]  # avukat karar verene kadar
    sira = [s["sira"] for s in kayit["supheli"]]
    onayli = islem.arayuz_belge_onayla(klasor, kayit["id"], maskelenecek=sira, birakilacak=[])
    assert "2023/4567" not in onayli["maskeli_metin"]


class _BosMotor:
    """Hiçbir şey bulmayan motor: yalnız artık tarama adayları kalır."""

    profil = "standart"

    def __init__(self, sozluk):
        self.sozluk = sozluk

    def analiz(self, metin):
        return [], []


def test_artik_tarama_adayi_da_maskelenir(tmp_path):
    from arthur_mask.sozluk import Sozluk

    belge = _belge(tmp_path, "Sipariş referansı 4712345678 olarak kaydedildi.\n")
    sonuc = maskele_belge(belge, _BosMotor(Sozluk()), Kasa())
    assert sonuc.supheli_maskelenen == 1
    assert "4712345678" not in sonuc.maskeli_metin


def test_sozlukte_maskeleme_denilen_artik_aday_acik_kalir(tmp_path):
    from arthur_mask.sozluk import Sozluk

    belge = _belge(tmp_path, "Sipariş referansı 4712345678 olarak kaydedildi.\n")
    sonuc = maskele_belge(belge, _BosMotor(Sozluk(maskeleme=["4712345678"])), Kasa())
    assert sonuc.supheli_maskelenen == 0
    assert "4712345678" in sonuc.maskeli_metin


def test_sozlukte_maskeleme_denilen_kendi_numara_acik_kalir(tmp_path, motor):
    from arthur_mask.sozluk import Sozluk

    eski = motor.sozluk
    try:
        # Sözlük adayı ancak bütünüyle kapsarsa açık bırakır: raporda göründüğü biçimiyle yazılır.
        motor.sozluk = Sozluk(maskeleme=["2023/4567 E."])
        sonuc = maskele_belge(_belge(tmp_path), motor, Kasa())
    finally:
        motor.sozluk = eski
    assert "2023/4567" in sonuc.maskeli_metin
