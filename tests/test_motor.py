from arthur_mask.kasa import Kasa
from arthur_mask.motor import MaskeMotoru
from arthur_mask.maskeleyici import geri_ac, maskele
from arthur_mask.sozluk import Sozluk, SozlukGirdisi

from .conftest import DILEKCE, IBAN, TCKN, VKN


def _metinler(bulgular):
    return {b.metin for b in bulgular}


def test_dilekce_temel_tespitler(motor):
    bulgular, _ = motor.analiz(DILEKCE)
    bulunan = _metinler(bulgular)
    for beklenen in (
        "Ayşe KARA", "Mehmet Ali YILMAZ", "Fatma Demir", TCKN, VKN, IBAN,
        "0532 123 45 67", "m.yilmaz@ornekhukuk.av.tr", "2024/5678 E.", "34 ABC 123",
        "Vural İnşaat Taahhüt Anonim Şirketi", "Vural İnşaat Taahhüt",
        "Örnek Mahallesi, Gül Sokak, No:10, Beşiktaş, İstanbul",
        "Deneme Mah. Çiçek Sok. No:5 D:3 Sarıyer/İstanbul",
    ):
        assert beklenen in bulunan, beklenen


def test_ictihat_atfi_korunur(motor):
    bulgular, _ = motor.analiz(DILEKCE)
    bulunan = _metinler(bulgular)
    assert not any("2019/1234" in m or "2020/567" in m for m in bulunan)


def test_ictihat_korumasi_kapatilabilir():
    motor = MaskeMotoru(ictihat_koruma=False)
    bulgular, _ = motor.analiz("Yargıtay 3. HD, 2019/1234 E., 2020/567 K. sayılı kararı")
    assert {"2019/1234 E.", "2020/567 K."} <= _metinler(bulgular)


# Belgenin kendi esas/karar numarası, başlık mahkeme adıyla aynı satırda olsa da içtihat sayılmaz.
_DOLGU = "Taraflar arasındaki uyuşmazlığın esasına ilişkin açıklamalar. " * 30


def test_karar_basligi_tek_satirda_kendi_numaralari_maskelenir(motor):
    metin = (
        "T.C. YARGITAY 3. HUKUK DAİRESİ ESAS NO : 2023/4567 KARAR NO : 2024/1234 "
        "İNCELENEN KARARIN MAHKEMESİ : İstanbul Bölge Adliye Mahkemesi 12. Hukuk Dairesi "
        "NUMARASI : 2021/123 Esas DAVA TÜRÜ : Alacak\n"
    )
    bulunan = _metinler(motor.analiz(metin)[0])
    for numara in ("2023/4567", "2024/1234", "2021/123"):
        assert any(numara in m for m in bulunan), numara


def test_bam_basligi_ayni_satirda_kendi_numaralari_maskelenir(motor):
    metin = "İstanbul Bölge Adliye Mahkemesi 12. Hukuk Dairesi Esas No: 2023/4567 Karar No: 2024/1234\n"
    bulunan = _metinler(motor.analiz(metin)[0])
    assert {"2023/4567", "2024/1234"} <= bulunan


def test_kendi_numarasi_govdedeki_atifta_da_maskelenir_emsal_acik_kalir(motor):
    metin = (
        "T.C. YARGITAY 3. HUKUK DAİRESİ ESAS NO : 2023/4567 KARAR NO : 2024/1234\n"
        + _DOLGU
        + "\nYargıtay 3. HD'nin 2023/4567 E. sayılı dosyasında, Yargıtay 3. HD, 2019/1234 E., 2020/567 K. "
        "sayılı kararı gözetilmiştir.\n"
    )
    kesin, supheli = motor.analiz(metin)
    govde = metin.index("Yargıtay 3. HD'nin")
    assert any(b.bas >= govde and "2023/4567" in b.metin for b in kesin)
    assert not any("2019/1234" in b.metin or "2020/567" in b.metin for b in kesin + supheli)


def test_kendi_numarasinin_ciplak_gecisi_de_maskelenir(motor):
    metin = "ESAS NO : 2023/4567\n" + _DOLGU + "\nYargıtay 3. HD 2023/4567 sayılı ilamında da belirtildiği üzere.\n"
    kesin, _ = motor.analiz(metin)
    govde = metin.index("Yargıtay 3. HD")
    assert any(b.bas >= govde and b.metin == "2023/4567" for b in kesin)


def test_kendi_dosya_isareti_olan_atif_avukata_sorulur(motor):
    metin = _DOLGU + (
        "\nYargıtay 3. HD'nin dosyamız 2023/4567 E. hakkındaki kararı ile Yargıtay 3. Hukuk Dairesi'nin "
        "Dairenizin 2022/88 E. sayılı ilamı incelenmelidir.\n"
    )
    kesin, supheli = motor.analiz(metin)
    for numara in ("2023/4567", "2022/88"):
        assert not any(numara in b.metin for b in kesin), numara
        assert any(numara in b.metin for b in supheli), numara


def test_kendi_dosya_sozcugu_emsal_atfi_avukata_tasimaz(motor):
    metin = _DOLGU + (
        "\nDairenizin 2023/4567 E. sayılı dosyası ile Yargıtay 3. HD, 2019/1234 E., 2020/567 K. "
        "sayılı kararı aynı yöndedir.\n"
    )
    kesin, supheli = motor.analiz(metin)
    assert any("2023/4567" in b.metin for b in kesin)
    assert not any("2019/1234" in b.metin or "2020/567" in b.metin for b in kesin + supheli)


def test_noktali_iki_noktali_etiketteki_kendi_numaralar_maskelenir(motor):
    metin = "T.C. YARGITAY 3. HUKUK DAİRESİ ESAS NO.: 2023/4567 KARAR NO.: 2024/1234\n"
    assert {"2023/4567", "2024/1234"} <= _metinler(motor.analiz(metin)[0])
    govde = _DOLGU + "\nİcra dosyası Dosya No.: 2025/321 olarak kayıtlıdır.\n"
    assert "2025/321" in _metinler(motor.analiz(govde)[0])


def test_uyap_kisa_etiketli_kendi_numaralar_maskelenir_etiket_korunur(motor):
    for metin in (
        "İstanbul Bölge Adliye Mahkemesi 12. Hukuk Dairesi E: 2023/4567 K: 2024/1\n",
        "İstanbul Bölge Adliye Mahkemesi 12. Hukuk Dairesi Esas: 2023/4567 Karar: 2024/1\n",
    ):
        kesin, _ = motor.analiz(metin)
        assert {"2023/4567", "2024/1"} <= _metinler(kesin), metin
        maskeli, _ = maskele(metin, kesin, Kasa())
        assert ": {{DOSYA_NO-01}} K" in maskeli, maskeli


def test_uyap_kisa_etiketli_numara_govdede_de_bulunur_emsal_acik_kalir(motor):
    metin = _DOLGU + (
        "\nİstanbul 3. Asliye Hukuk Mahkemesi'nin E: 2023/4567 K: 2024/1 sayılı kararı kesinleşmiştir. "
        "Yargıtay 3. HD E: 2019/1234 K: 2020/567 sayılı kararı da bu yöndedir.\n"
    )
    kesin, supheli = motor.analiz(metin)
    assert {"2023/4567", "2024/1"} <= _metinler(kesin)
    assert not any("2019/1234" in b.metin or "2020/567" in b.metin for b in kesin + supheli)


def test_isaretsiz_kendi_dosya_atiflari_avukata_sorulur(motor):
    for cumle in (
        "Yargıtay 3. HD'nin yukarıda numarası yazılı 2023/4567 E. sayılı kararı bozulmuştur.",
        "Yargıtay 3. HD 2023/4567 E. işbu dava dosyasında verilen karar kesinleşmemiştir.",
        "İstanbul BAM 12. HD 2023/4567 E. sayılı kararıyla dosyamızda karar verilmiştir.",
    ):
        kesin, supheli = motor.analiz(_DOLGU + "\n" + cumle + "\n")
        assert not any("2023/4567" in b.metin for b in kesin), cumle
        assert any("2023/4567" in b.metin for b in supheli), cumle


def test_emsalin_dosyamizla_karsilastirilmasi_avukata_tasinmaz(motor):
    metin = _DOLGU + "\nYargıtay 3. HD, 2019/1234 E., 2020/567 K. sayılı kararı dosyamıza da uygulanmalıdır.\n"
    kesin, supheli = motor.analiz(metin)
    assert not any("2019/1234" in b.metin or "2020/567" in b.metin for b in kesin + supheli)


# Noktalı kısa etiket ("E. 2023/4567") belgenin başında hem kendi başlığı hem emsal olabilir: avukata sorulur.
def test_noktali_kisa_etiketli_baslik_avukata_sorulur_etiket_korunur(motor):
    metin = (
        "İstanbul Bölge Adliye Mahkemesi 12. Hukuk Dairesi E. 2023/4567 K. 2024/1\n"
        + _DOLGU + "\nYargıtay 3. HD 2023/4567 sayılı ilamı.\n"
    )
    kesin, supheli = motor.analiz(metin)
    assert not any("2023/4567" in b.metin or "2024/1" in b.metin for b in kesin)
    govde = metin.index("Yargıtay 3. HD")
    assert {"2023/4567", "2024/1"} <= _metinler(supheli)
    assert any(b.bas >= govde and b.metin == "2023/4567" for b in supheli)
    maskeli, _ = maskele(metin, kesin + supheli, Kasa())
    assert maskeli.startswith("İstanbul Bölge Adliye Mahkemesi 12. Hukuk Dairesi E. {{DOSYA_NO-01}} K. {{DOSYA_NO-02}}")


def test_noktali_kisa_etiketli_emsal_basta_sorulur_sonra_acik_kalir(motor):
    atif = "(Yargıtay 4. HD, E. 2021/1234, K. 2022/567) kararı bu yöndedir.\n"
    _, supheli = motor.analiz("Dilekçe. " + atif)
    assert {"2021/1234", "2022/567"} <= _metinler(supheli)
    kesin, supheli = motor.analiz(_DOLGU + "\n" + atif + "Yargıtay 3. HD, 2019/1234 E. 2020/567 K. sayılı kararı.\n")
    assert not any(n in b.metin for b in kesin + supheli for n in ("2021/1234", "2022/567", "2019/1234", "2020/567"))


# PDF ve tablo çıkarımında etiket ile numara ayrı satıra düşer (T083).
def test_ayri_satirdaki_etiketli_kendi_numaralar_maskelenir(motor):
    for baslik in (
        "ESAS NO :\n2023/4567\nKARAR NO :\n2024/1234\n",
        "ESAS NO\n:\n2023/4567\nKARAR NO\n:\n2024/1234\n",
        "ESAS NO\t:\t\n  2023/4567\nKARAR NO\t:\t\n  2024/1234\n",
        "ESAS NO :\n\n2023/4567\n\nKARAR NO :\n\n2024/1234\n",
        "Esas No\n2023/4567\nKarar No\n2024/1234\n",
        "ESAS NO :\nKARAR NO :\n2023/4567\n2024/1234\n",
    ):
        metin = "T.C.\nİSTANBUL 5. ASLİYE HUKUK MAHKEMESİ\n" + baslik + "\nDAVACI : Örnek Kişi\n"
        metin += _DOLGU + "\nDava 2023/4567 sayılı dosyada görülmüştür.\n"
        kesin, _ = motor.analiz(metin)
        assert {"2023/4567", "2024/1234"} <= _metinler(kesin), baslik
        govde = metin.index("Dava 2023/4567")
        assert any(b.bas >= govde and "2023/4567" in b.metin for b in kesin), baslik


def test_ayri_satirdaki_etiket_ilk_bolum_disinda_emsal_kalir(motor):
    metin = (
        "T.C.\nANKARA 3. İŞ MAHKEMESİ\nESAS NO : 2023/4567\n" + _DOLGU
        + "\nEmsal karar künyesi:\nYargıtay 3. HD\nEsas No :\n2019/1234\n"
        + "\nTARİH :\n2019/04\n"
    )
    kesin, supheli = motor.analiz(metin)
    assert "2023/4567" in _metinler(kesin)
    assert not any("2019/1234" in b.metin for b in kesin + supheli)


def test_kucuk_harfli_noktali_baslik_avukata_sorulur(motor):
    for metin in ("t.c. yargıtay 3. hukuk dairesi\ne. 2023/4567 k. 2024/1\n", "e. 2023/4567\n"):
        kesin, supheli = motor.analiz(metin + "DAVACI : Örnek Kişi\n")
        assert "2023/4567" in _metinler(kesin) | _metinler(supheli), metin


def test_cok_isaretli_ve_cizgili_kendi_etiketleri_maskelenir(motor):
    for baslik in (
        "Esas No..: 2023/4567\nKarar No..: 2024/1\n",
        "Esas No...: 2023/4567\nKarar No . : 2024/1\n",
        "E - 2023/4567\nK - 2024/1\n",
        "E-2023/4567 K-2024/1\n",
        "Esas - 2023/4567\nKarar - 2024/1\n",
        "E \u2013 2023/4567\nK \u2014 2024/1\n",
    ):
        kesin, _ = motor.analiz("T.C.\nANKARA 3. İŞ MAHKEMESİ\n" + baslik + "\nDAVACI : Örnek Kişi\n")
        assert {"2023/4567", "2024/1"} <= {
            n for b in kesin for n in ("2023/4567", "2024/1") if n in b.metin
        }, baslik
    govde = _DOLGU + "\nİcra dosyası Dosya No..: 2025/321 olarak kayıtlıdır.\n"
    assert "2025/321" in _metinler(motor.analiz(govde)[0])


def test_cizgili_ve_kucuk_harfli_emsal_govdede_okunur(motor):
    metin = (
        "T.C.\nANKARA 3. İŞ MAHKEMESİ\nESAS NO : 2023/4567\n" + _DOLGU
        + "\nYargıtay 9. HD E - 2018/7777 K - 2019/8888 ile yargıtay 9. hd e. 2017/1212 k. 2018/3434 "
        "kararları ve Yargıtay 3. HD, 2019/1234 E., 2020/5678 K. sayılı kararı bu yöndedir.\n"
    )
    kesin, supheli = motor.analiz(metin)
    emsal = ("2018/7777", "2019/8888", "2017/1212", "2018/3434", "2019/1234", "2020/5678")
    assert not any(n in b.metin for b in kesin + supheli for n in emsal)


def test_bolunmez_bosluklu_etiket_maskelenir_bulgu_ozgun_metni_tasir(motor):
    for bosluk in (" ", " ", " "):
        metin = (
            f"T.C.\nANKARA 3. İŞ MAHKEMESİ\nESAS{bosluk}NO{bosluk}:{bosluk}2023/4567\n"
            f"KARAR{bosluk}NO{bosluk}:\n2024/1234\nE:{bosluk}2023/9999\n\nDAVACI : Örnek Kişi\n"
            + _DOLGU + f"\nDava 2023/4567{bosluk}E. dosyasında; Yargıtay 3. HD, 2019/1234{bosluk}E., 2020/5678 K.\n"
        )
        kesin, supheli = motor.analiz(metin)
        bulunan = _metinler(kesin)
        assert {"2023/4567", "2024/1234", "2023/9999"} <= {
            n for m in bulunan for n in ("2023/4567", "2024/1234", "2023/9999") if n in m
        }, repr(bosluk)
        assert all(metin[b.bas:b.son] == b.metin for b in kesin + supheli)
        assert not any("2019/1234" in b.metin or "2020/5678" in b.metin for b in kesin + supheli)


def test_iki_etiket_bir_satirda_iki_numara_altta(motor):
    metin = "T.C.\nANKARA 3. İŞ MAHKEMESİ\nESAS NO :      KARAR NO :\n2023/4567      2024/1234\n\nDAVACI : Örnek Kişi\n"
    assert {"2023/4567", "2024/1234"} <= _metinler(motor.analiz(metin)[0])
    tek = "T.C.\nANKARA 3. İŞ MAHKEMESİ\nESAS NO :\n2023/4567      2024/1234\n"
    assert "2024/1234" not in _metinler(motor.analiz(tek)[0])  # tek etiket ikinci numarayı kapsamaz


def test_ayri_satirdaki_noktali_kisa_etiket_avukata_sorulur(motor):
    for baslik in ("E.\n2023/4567\nK.\n2024/1\n", "e.\n  2023/4567\n"):
        kesin, supheli = motor.analiz("T.C.\nYARGITAY 3. HUKUK DAİRESİ\n" + baslik + "\nDAVACI : Örnek Kişi\n")
        assert "2023/4567" in _metinler(supheli), baslik
        assert "2023/4567" not in _metinler(kesin), baslik


def test_govdede_alintilanan_karar_basligi_emsal_sayilir(motor):
    metin = _DOLGU + "\nAlıntılanan karar: YARGITAY 9. HUKUK DAİRESİ ESAS NO : 2019/1234 KARAR NO : 2020/567\n"
    kesin, supheli = motor.analiz(metin)
    assert not any("2019/1234" in b.metin or "2020/567" in b.metin for b in kesin + supheli)


def test_hukuk_ifadeleri_kisi_sanilmaz(motor):
    metin = "Sayın Mahkeme'ye arz olunur. Yargıtay HGK ve İstanbul BAM kararları, TBK m. 125 ile Türk Borçlar KANUNU."
    bulgular, _ = motor.analiz(metin)
    assert not [b for b in bulgular if b.varlik == "PERSON"]


def test_tutar_ve_tarih_maskelenmez(motor):
    bulunan = _metinler(motor.analiz(DILEKCE)[0])
    assert "1.250.000,00 TL" not in bulunan


def test_ayni_kisi_ayni_etiket(motor):
    bulgular, _ = motor.analiz(DILEKCE)
    kasa = Kasa()
    maskeli, _ = maskele(DILEKCE, bulgular, kasa)
    assert "Ayşe" not in maskeli and "YILMAZ" not in maskeli and "KARA," not in maskeli
    assert maskeli.count("{{KİŞİ-02}}") == 2  # Av. Mehmet Ali YILMAZ iki kez
    assert "Müvekkil {{KİŞİ-01}}" in maskeli  # tek başına soyadı aynı kişiye bağlandı


def test_soyadi_iki_kisiye_aitse_yayilmaz(motor):
    metin = "DAVACI: Ayşe KARA\nDAVALI: Mehmet KARA\nKARA ailesi arasında uyuşmazlık."
    bulgular, _ = motor.analiz(metin)
    assert not [b for b in bulgular if b.metin == "KARA"]


def test_sozluk_ve_izin_listesi():
    sozluk = Sozluk(
        maskele=[SozlukGirdisi("Mavi Kuş", "PROJE", ["MAVİ KUŞ"]), SozlukGirdisi("Ayşe Kara", "MÜVEKKİL")],
        maskeleme=["Mehmet ŞİMŞEK"],
    )
    motor = MaskeMotoru(sozluk=sozluk)
    metin = "Mavi Kuş projesinde MAVİ KUŞ kod adı. ayşe kara ile görüşüldü. Bakan Mehmet ŞİMŞEK açıkladı."
    bulgular, _ = motor.analiz(metin)
    kasa = Kasa()
    maskeli, _ = maskele(metin, bulgular, kasa)
    assert maskeli.count("{{PROJE-01}}") == 2
    assert "{{MÜVEKKİL-01}}" in maskeli
    assert "Mehmet ŞİMŞEK" in maskeli


def test_geri_ac_ve_aksan_toleransi(motor):
    bulgular, _ = motor.analiz(DILEKCE)
    kasa = Kasa()
    maskeli, _ = maskele(DILEKCE, bulgular, kasa)
    acik, bilinmeyen = geri_ac(maskeli, kasa)
    assert "Ayşe KARA" in acik and TCKN in acik and not bilinmeyen
    # Kısa biçimler (tek soyadı, tür eksiz unvan) kanonik tam değere açılır.
    assert "Müvekkil Ayşe KARA" in acik
    assert "davalı Vural İnşaat Taahhüt Anonim Şirketi ile" in acik
    model_ciktisi = "{{KISI-01}} lehine karar verilmeli; {{KİŞİ-99}} belirsiz."
    acik, bilinmeyen = geri_ac(model_ciktisi, kasa)
    assert acik.startswith("Ayşe KARA") and bilinmeyen == ["{{KİŞİ-99}}"]


def test_supheli_adaylar_raporlanir(motor):
    # Bağlamsız 10 haneli ve VKN kontrolünü geçen sayı: eşik altında, maskelenmez ama raporlanır.
    bulgular, supheli = motor.analiz(f"Referans {VKN} ile kayıt açıldı.")
    assert VKN not in _metinler(bulgular)
    assert VKN in _metinler(supheli)


def test_soyadi_buyuk_harfli_olmayan_adlar(motor):
    metin = (
        "Müvekkil şirketin ortağı Deniz Aydın toplantıya katılmadı. "
        "Tanık Selin Yıldız ve Ahmet Can Kılıç dinlendi. Zeynep Hanım da hazırdı. "
        "Selin Yıldız İstanbul'da ikamet etmektedir."
    )
    bulunan = _metinler(motor.analiz(metin)[0])
    assert {"Deniz Aydın", "Selin Yıldız", "Ahmet Can Kılıç", "Zeynep"} <= bulunan
    assert "Selin Yıldız İstanbul" not in bulunan


def test_ad_gibi_gorunen_kavramlar_kisi_sayilmaz(motor):
    metin = (
        "Deniz Hukuku kapsamında, Aydın Adliyesi önünde, Bahar Dönemi boyunca "
        "Umut Vaat eden bir süreç. Gül Sokak No:3 ile Barış Manço Caddesi."
    )
    kisiler = {b.metin for b in motor.analiz(metin)[0] if b.varlik == "PERSON"}
    assert not kisiler & {"Deniz Hukuku", "Aydın Adliyesi", "Bahar Dönemi", "Deniz", "Aydın", "Bahar"}
