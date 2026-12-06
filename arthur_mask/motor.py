"""Tespit hattı: Presidio analizi + sözlük + içtihat atıf koruması + yayılım + çakışma çözümü."""

import re
from dataclasses import dataclass, replace
from typing import Iterable, List, Optional, Tuple

from .sozluk import Sozluk
from . import semantik as semantik_modulu
from .tanimlayicilar import (
    ADLAR, BELIRSIZ_ADLAR, KAMU_KURUMU_IZI, KISI_OLMAYAN, SEKTOR_SOZCUKLERI, SOYAD_OLMAYAN, TUZEL_KISI_IZI,
    UNVANLAR, _ASCII_ADLAR, rol_ismi_mi, turk_tanimlayicilari,
)
from .turkce import anahtar, ascii_kucuk, kelime_desenine_cevir, tr_kucuk
from .uluslararasi import uluslararasi_tanimlayicilar

STANDART = {
    "PERSON", "TR_TUZEL_KISI", "TR_NATIONAL_ID", "TR_VKN", "IBAN_CODE", "TR_TELEFON",
    "EMAIL_ADDRESS", "TR_ADRES", "TR_DOSYA_NO", "TR_LICENSE_PLATE", "TR_MERSIS",
    "TR_SICIL_NO", "TR_DOGUM_TARIHI", "CREDIT_CARD", "IP_ADDRESS", "TR_PASAPORT",
}
PROFILLER = {
    "standart": STANDART,
    "siki": STANDART | {"TR_MAHKEME", "LOCATION"},
}

TUR_ADLARI = {
    "PERSON": "KİŞİ",
    "TR_TUZEL_KISI": "ŞİRKET",
    "TR_NATIONAL_ID": "TCKN",
    "TR_VKN": "VKN",
    "IBAN_CODE": "IBAN",
    "TR_TELEFON": "TELEFON",
    "EMAIL_ADDRESS": "EPOSTA",
    "TR_ADRES": "ADRES",
    "TR_DOSYA_NO": "DOSYA_NO",
    "TR_LICENSE_PLATE": "PLAKA",
    "TR_MERSIS": "MERSİS",
    "TR_SICIL_NO": "SİCİL_NO",
    "TR_DOGUM_TARIHI": "DOĞUM_TARİHİ",
    "TR_PASAPORT": "PASAPORT",
    "CREDIT_CARD": "KART",
    "IP_ADDRESS": "IP",
    "TR_MAHKEME": "MAHKEME",
    "LOCATION": "YER",
}

SAYISAL = {"TR_PASAPORT", "TR_NATIONAL_ID", "TR_VKN", "IBAN_CODE", "TR_TELEFON", "TR_MERSIS", "CREDIT_CARD", "TR_LICENSE_PLATE"}

# Yüksek mahkeme ve kurum kararlarına yapılan atıflar maskelenmez: bunlar kamuya açık
# içtihattır ve maskelenirse hukuki analiz ile atıf doğrulaması imkânsızlaşır.
ICTIHAT_ATIF_IZI = re.compile(
    r"Yargıtay|YARGITAY|Danıştay|DANIŞTAY|Anayasa\s+Mahkemesi|ANAYASA\s+MAHKEMESİ|\bAYM\b"
    r"|\bH\.?D\.?(?!\w)|\bHGK\b|\bCGK\b|\bİBK\b|\bİBGK\b|\bİDDK\b|\bVDDK\b|\bD\.\s*$"
    r"|Hukuk\s+Dairesi|Ceza\s+Dairesi|Hukuk\s+Genel\s+Kurulu|Ceza\s+Genel\s+Kurulu"
    r"|İdari\s+Dava\s+Daireleri|Vergi\s+Dava\s+Daireleri|Bölge\s+(?:Adliye|İdare)\s+Mahkemesi"
    r"|\bBAM\b|\bBİM\b|\bB\.\s*No\b|Bireysel\s+Başvuru|Uyuşmazlık\s+Mahkemesi|AİHM|Sayıştay"
)
ATIF_PENCERESI = 90

# Belgenin kendi numaraları içtihat sayılmaz. Başlıkta mahkeme adıyla aynı satırda yazılsa da
# ("T.C. YARGITAY 3. HUKUK DAİRESİ ESAS NO : 2023/4567 KARAR NO : 2024/1234") belgenin başındaki
# etiketli numara bu dosyanındır; belgenin geri kalanında geçtiği her yerde maskelenir.
KENDI_NO_BOLGESI = 1500
# "ESAS NO : ", "Esas No.: ", "Esas No..: ", "Sayı: ", UYAP'ın kısa etiketleri "E: 2023/4567 K: 2024/1",
# "Esas: 2023/4567" ve çizgili yazım "E - 2023/4567", "Esas – 2023/4567".
KENDI_NO_ETIKETI = re.compile(
    r"(?i)(?:(?:\b(?:esas|karar|dosya)[ \t]*(?:no|numaras[ıi])|\bsay[ıi]|\bnumaras[ıi])(?:[ \t]*[:.\-–—]){0,4}"
    r"|\b(?:e|k|esas|karar)[ \t]*[:\-–—])[ \t]*$"
)
_YIL_SIRA_PARCA = re.compile(r"((?:19|20)\d{2})[ \t]*/[ \t]*(\d{1,7})")
_KENDI_NO_ADAYI = re.compile(r"(?<![\d/])((?:19|20)\d{2})[ \t]*/[ \t]*(\d{1,7})(?![\d/])")
# PDF ve tablo çıkarımında etiket ile numara ayrı satıra düşer ("ESAS NO :" ⏎ "2023/4567"; sütunlu
# tabloda "ESAS NO" ⏎ ":" ⏎ "2023/4567"). Numaranın satırı yalnız numarayla başlıyorsa üstteki satırlara
# bakılır: boş satır ve tek başına iki nokta ya da çizgi atlanmadan birleştirilir, sütunda alt alta
# yazılmış öteki numaralar atlanır.
_ARA_ISARET_SATIRI = re.compile(r"[:.\-–—]+")
_YALIN_NUMARA_SATIRI = re.compile(r"(?:19|20)\d{2}[ \t]*/[ \t]*\d{1,7}")
_YALNIZ_NUMARALAR = re.compile(r"[ \t]*(?:(?:19|20)\d{2}[ \t]*/[ \t]*\d{1,7}[ \t]*)*")
# Bir satırdaki etiket sayısı: "ESAS NO : KARAR NO :" iki etikettir.
_ETIKET_SAYACI = re.compile(
    r"(?i)(?:\b(?:esas|karar|dosya)[ \t]*(?:no|numaras[ıi])\b|\bsay[ıi]\b|\b(?:e|k|esas|karar)\b[ \t]*[:\-–—])"
)
# Ayrı satırdaki noktalı kısa etiket: "E." ⏎ "2023/4567" (büyük ya da küçük harf).
_KISA_NOKTALI_SATIR = re.compile(r"(?:^|[ \t])[EeKk]\.$")
AYRI_SATIR_GERI = 4  # en çok bu kadar üst satıra bakılır
# Bölünmez boşluk (U+00A0), dar bölünmez boşluk (U+202F) ve tipografik boşluklar (U+2000 ile U+200A):
# desenler yalnız boşluk ve sekme tanır; tespitten önce düz boşluğa çevrilir (bkz. `MaskeMotoru.analiz`).
_BOSLUK_ESLEME = {k: " " for k in (0x00A0, 0x202F, 0x205F, *range(0x2000, 0x200B))}
# Noktalı kısa etiket ("E. 2023/4567 K. 2024/1") belgenin başında hem kendi başlığı hem emsal atfı
# ("(Yargıtay 4. HD, E. 2021/1234, K. 2022/567)") olabilir: ayırt edilemez, avukata sorulur.
# "2019/1234 E. 2020/567 K." gibi numaradan sonra gelen "E." etiket sayılmaz. Küçük harfli başlık
# ("e. 2023/4567 k. 2024/1") da aynı biçimde sorulur.
_YS = r"(?:19|20)\d{2}[ \t]*/[ \t]*\d{1,7}"
KISA_NOKTALI_ETIKET = re.compile(
    rf"(?<![\w.])(?<!\d[ \t])[EeKk]\.[ \t]*({_YS})(?![\d/])(?:[ \t]*,?[ \t]*[Kk]\.[ \t]*({_YS})(?![\d/]))?"
)

# İçtihat bağlamında olsa da kendi dosyayı işaret eden ifadenin yanındaki numara açık bırakılmaz,
# avukata sorulur ("Yargıtay 3. HD'nin dosyamız 2023/4567 E.", "… Hukuk Dairesi'ne … Dairenizin 2022/88 E.").
KENDI_DOSYA_IZI = re.compile(
    r"(?i)\bdaireniz|\bmahkemeniz|dosyam[ıi]z|davam[ıi]z|işbu[ \t]+(?:dosya|dava)"
    r"|(?:istinaf|temyiz)[ \t]+(?:incelemesine[ \t]+)?konu|incelemeye[ \t]+konu"
    r"|(?:istinaf|temyiz|itiraz)[ \t]+edilen|incelenen[ \t]+karar"
    r"|yukar[ıi]da[ \t]+(?:(?:esas|dosya|karar)[ \t]+)?numaras[ıi][ \t]+(?:yaz[ıi]l[ıi]|belirtilen)"
)
# Numaradan sonra gelen işaret: "2023/4567 E. sayılı dosyamız", "… işbu dava dosyasında",
# "… sayılı kararıyla dosyamızda".
KENDI_DOSYA_SAG = re.compile(
    r"(?i)[ \t.,]*(?:sayılı[ \t]+)?(?:(?:karar|ilam)(?:ıyla|iyle|[ıi][ \t]+ile)[ \t]+)?"
    r"(?:dosyam[ıi]z|dosyan[ıi]z|davam[ıi]z|işbu[ \t]+(?:dava[ \t]+)?dosya)"
)
KENDI_DOSYA_SKORU = 0.45  # ALT_ESIK ile varsayılan eşik arasında: "Emin olunamayanlar" listesine düşer.

# Yayımlanmış İngiliz/ABD/AB içtihat atıfları: "Smith v Jones [2019] EWHC 1234 (Comm)",
# "Hadley v. Baxendale (1854) 9 Exch 341", "Doe v. Roe, 410 U.S. 113 (1973)". Taraf adları maskelenmez.
_TARAF = r"[A-Z][\w&.'’-]*(?:\s+(?:[A-Z][\w&.'’-]*|of|and|&|the|plc|Ltd\.?|Inc\.?|LLC)){0,6}"
YABANCI_ATIF_DESENI = re.compile(
    rf"(?<![\w]){_TARAF}\s+v\.?\s+{_TARAF},?\s*"
    r"(?:\[\d{4}\]\s*(?:\d+\s+)?[A-Z][A-Za-z]{1,6}(?:\s+(?:Civ|Crim|Admin|Comm|Ch|QB|KB|Fam|Pat|TCC))?\s+\d+"
    r"|\(\d{4}\)\s*\d+\s+[A-Z][\w.]*(?:\s+[A-Z][\w.]*)?\s+\d+"
    r"|\d+\s+(?:U\.S\.|S\.\s?Ct\.|F\.(?:\s?\d?d|\s?Supp\.(?:\s?\d?d)?)|A\.C\.|W\.L\.R\.|All\s+ER|E\.C\.R\.)\s+\d+"
    r"|C-\d+/\d{2}|ECLI:[A-Z]{2}:[^\s]+)"
)

ALT_ESIK = 0.3
SEMANTIK_ESIK = 0.4

# Sözleşme tanımları: '"Person" means…', '"Şəxs" … deməkdir', '"Kişi" … anlamına gelir'.
_TIRNAK = r"[\"“”«»„]"
_KAVRAM_TANIMI = re.compile(
    rf"{_TIRNAK}([^\"“”«»„\n]{{2,60}}){_TIRNAK}\s*(?:\([^)\n]{{0,40}}\)\s*)?"
    r"(?:means|shall\s+mean|has\s+the\s+meaning|includes|deməkdir|dedikdə|anlamına\s+gel|ifade\s+eder|:)",
    re.IGNORECASE,
)
# Taraf kısa adları: '(the "Seller")', '(bundan sonra "Alıcı")'. Yalnız genel sözcüklerden oluşanlar korunur;
# '("ABC")' gibi özel kısa adlar maskelenmeye devam eder.
_TARAF_TANIMI = re.compile(
    r"(?:\(|,)\s*(?:the|hereinafter(?:\s+referred\s+to\s+as)?|herein|bundan\s+sonra|bundan\s+böyle|"
    rf"aşağıda|kısaca|qısaca|each\s+a|together\s+the)?\s*{_TIRNAK}([^\"“”«»„\n]{{2,60}}){_TIRNAK}",
    re.IGNORECASE,
)


def _genel_sozcuk_mu(sozcuk: str) -> bool:
    k = tr_kucuk(sozcuk).strip(".,:;'’()")
    return not k or k in KISI_OLMAYAN or k in SOYAD_OLMAYAN or rol_ismi_mi(k)


def tanim_terimleri(metin: str) -> set:
    """Belgede tanımlanan kavram terimleri (küçük harf). Gerçek kişi adı gibi görünenler dahil edilmez."""
    terimler = set()
    for desen, yalniz_genel in ((_KAVRAM_TANIMI, False), (_TARAF_TANIMI, True)):
        for m in desen.finditer(metin):
            terim = m.group(1).strip()
            sozcukler = terim.split()
            if not sozcukler or (len(sozcukler) >= 2 and tr_kucuk(sozcukler[0]) in ADLAR):
                continue
            # Taraf tanımı: tamamı genel sözcük ya da son sözcüğü rol ismi ("Receiving Party", "Açıqlayan Tərəf").
            if yalniz_genel and not (all(_genel_sozcuk_mu(s) for s in sozcukler) or rol_ismi_mi(tr_kucuk(sozcukler[-1]))):
                continue
            terimler.add(tr_kucuk(terim))
    return terimler


def _tanim_terimi_mi(b: "Bulgu", terimler: set) -> bool:
    if b.varlik not in ("PERSON", "TR_TUZEL_KISI") or b.kaynak == "sözlük":
        return False
    parca = tr_kucuk(b.metin).strip(".,:;'’\"“”")
    for terim in terimler:
        # Çekimli ya da çoğul biçim: "Şəxsə", "Persons", "Representatives'"
        if parca == terim or (parca.startswith(terim) and len(parca) - len(terim) <= 4):
            return True
        # Terimin baş parçası: "Receiving" ← "Receiving Party"
        if terim.split()[:len(parca.split())] == parca.split():
            return True
    # "Authorised Person": terim + genel sözcüklerden oluşan bulgu
    sozcukler = b.metin.split()
    return any(tr_kucuk(s).strip(".,'’") in terimler for s in sozcukler) and all(
        tr_kucuk(s).strip(".,'’") in terimler or _genel_sozcuk_mu(s) for s in sozcukler
    )


@dataclass(frozen=True)
class Bulgu:
    bas: int
    son: int
    varlik: str
    tur: str
    skor: float
    metin: str
    kanonik: str
    kaynak: str

    @property
    def uzunluk(self) -> int:
        return self.son - self.bas


def kanonik_deger(varlik: str, metin: str) -> str:
    if varlik in SAYISAL:
        return "".join(ch for ch in metin.upper() if ch.isalnum())
    if varlik == "TR_TUZEL_KISI":
        # Tür eki kanonik anahtara girmez: "X İnşaat A.Ş." ile "X İnşaat Anonim Şirketi" aynı şirkettir.
        iz = TUZEL_KISI_IZI.search(metin)
        govde = metin[:iz.start()] if iz and iz.start() > 0 else metin
        return anahtar(govde.strip(" ,.;:-&")) or anahtar(metin)
    return anahtar(metin)


def _ortusur(a: Tuple[int, int], b: Tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def _yil_sira(metin: str) -> Optional[str]:
    """'2023 / 04567 E.' → '2023/4567'; yıl/sıra yoksa None."""
    m = _YIL_SIRA_PARCA.search(metin)
    return f"{m.group(1)}/{int(m.group(2))}" if m else None


class MaskeMotoru:
    def __init__(
        self,
        profil: str = "standart",
        sozluk: Optional[Sozluk] = None,
        esik: float = 0.5,
        semantik: Optional[bool] = None,
        ictihat_koruma: bool = True,
    ):
        """semantik: None = kuruluysa GLiNER katmanını aç; True = zorunlu; False = yalnız kurallar."""
        # Presidio ve spaCy burada, motor gerçekten kurulurken içe aktarılır. Modül başında olduğunda
        # bedeli (bu makinede ~11 sn) arthur_mask'i içe aktaran herkes öderdi: Claude Desktop köprüyü
        # başlatırken initialize yanıtı gecikir ve eşzamanlı başlatmalarda zaman aşımına uğrardı.
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.predefined_recognizers import (
            CreditCardRecognizer,
            EmailRecognizer,
            IbanRecognizer,
            IpRecognizer,
            TrLicensePlateRecognizer,
            TrNationalIdRecognizer,
        )

        from .nlp import TurkceNlpMotoru

        if profil not in PROFILLER:
            raise ValueError(f"Bilinmeyen profil: {profil} (seçenekler: {', '.join(PROFILLER)})")
        self.profil = profil
        self.varliklar = sorted(PROFILLER[profil])
        self.sozluk = sozluk or Sozluk()
        self.esik = esik
        self.ictihat_koruma = ictihat_koruma

        kayit = RecognizerRegistry(supported_languages=["tr"])
        for tanimlayici in (
            TrNationalIdRecognizer(),
            TrLicensePlateRecognizer(),
            EmailRecognizer(supported_language="tr"),
            IbanRecognizer(supported_language="tr"),
            CreditCardRecognizer(supported_language="tr"),
            IpRecognizer(supported_language="tr"),
            *turk_tanimlayicilari(),
            *uluslararasi_tanimlayicilar(),
        ):
            kayit.add_recognizer(tanimlayici)
        if semantik is None:
            semantik = semantik_modulu.kullanilabilir_mi()
        if semantik:
            if not semantik_modulu.kullanilabilir_mi():
                raise RuntimeError('Semantik katman kurulu değil: pip install "arthur-mask[semantik]"')
            kayit.add_recognizer(semantik_modulu.tanimlayici_olustur(filtre=self._semantik_filtre))
        self.semantik = bool(semantik)
        self.analizci = AnalyzerEngine(
            registry=kayit,
            nlp_engine=TurkceNlpMotoru(),
            supported_languages=["tr"],
        )

    # -- ana giriş ---------------------------------------------------------------
    def analiz(self, metin: str) -> Tuple[List[Bulgu], List[Bulgu]]:
        """(maskelenecek bulgular, eşik altında kalan şüpheli adaylar).

        Bölünmez ve dar boşluklar ("ESAS NO : 2023/4567" Word'de Ctrl+Shift+Boşluk, PDF ve UDF
        dönüşümleri) tespitten önce düz boşluğa çevrilir. Çeviri karakter başına olduğu için konumlar
        değişmez; bulgunun metni özgün belgeden alınır, böylece maskeleme ve kasa özgün değeri görür.
        """
        duz = metin.translate(_BOSLUK_ESLEME)
        if duz == metin:
            return self._analiz(metin)
        kesin, supheli = self._analiz(duz)
        def ozgun(b: Bulgu) -> Bulgu:
            return replace(b, metin=metin[b.bas:b.son])
        return [ozgun(b) for b in kesin], [ozgun(b) for b in supheli]

    def _analiz(self, metin: str) -> Tuple[List[Bulgu], List[Bulgu]]:
        adaylar = self._presidio(metin) + self._sozluk_bulgulari(metin)
        adaylar = self._izin_listesi_uygula(metin, adaylar)
        terimler = tanim_terimleri(metin)
        if terimler:
            adaylar = [b for b in adaylar if not _tanim_terimi_mi(b, terimler)]
        if self.ictihat_koruma:
            kendi = self._kendi_numaralari(metin)
            belirsiz = self._kisa_etiketli_numaralar(metin) - kendi
            atiflar = [m.span() for m in YABANCI_ATIF_DESENI.finditer(metin)]
            kalan = []
            for b in adaylar:
                if b.kaynak != "sözlük" and any(a <= b.bas and b.son <= z for a, z in atiflar):
                    continue
                if self._ictihat_atfi_mi(metin, b) and _yil_sira(b.metin) not in kendi:
                    if _yil_sira(b.metin) in belirsiz:
                        continue  # aşağıda yalın numara olarak avukata sorulur; "K." etiketi metinde kalır
                    if self._kendi_dosya_isareti_mi(metin, b):
                        kalan.append(replace(b, skor=min(b.skor, KENDI_DOSYA_SKORU), kaynak="kendi dosya işareti"))
                    continue
                kalan.append(b)
            adaylar = kalan + self._kendi_numara_yayilimi(metin, kendi, kalan)
            adaylar += self._kendi_numara_yayilimi(
                metin, belirsiz, adaylar, skor=KENDI_DOSYA_SKORU, kaynak="kısa etiket (E./K.)"
            )

        # Sızıntıya öncelik: semantik katmanın bulguları daha düşük eşikle maskelenir.
        kesin = [b for b in adaylar if b.skor >= self.esik or (b.kaynak == "GLiNER" and b.skor >= SEMANTIK_ESIK)]
        kesin = self._cakisma_coz(kesin + self._yayilim(metin, kesin))
        kesin = self._izin_listesi_uygula(metin, kesin)

        supheli = [
            b for b in adaylar
            if ALT_ESIK <= b.skor < self.esik
            and not any(_ortusur((b.bas, b.son), (k.bas, k.son)) for k in kesin)
        ]
        return kesin, self._cakisma_coz(supheli)

    # -- adımlar -------------------------------------------------------------------
    def _presidio(self, metin: str) -> List[Bulgu]:
        sonuclar = self.analizci.analyze(
            text=metin, language="tr", entities=self.varliklar, score_threshold=ALT_ESIK
        )
        bulgular = []
        for s in sonuclar:
            bas, son = s.start, s.end
            kaynak = s.recognition_metadata.get("recognizer_name", "") if s.recognition_metadata else ""
            # Presidio desenleri harf duyarsız çalışır; plakada harfler büyük olmalı ("11 ve 13" plaka değil).
            if s.entity_type == "TR_LICENSE_PLATE" and not re.search(r"[A-Z]", metin[bas:son]):
                # Küçük harfli OCR plakası ancak yakınında plaka bağlamı varsa kabul edilir.
                if not re.search(r"(?i)plaka|araç|arac[ıi]", metin[max(0, bas - 40):son + 20]):
                    continue
            parca = metin[bas:son]
            bulgular.append(
                Bulgu(bas, son, s.entity_type, TUR_ADLARI.get(s.entity_type, s.entity_type),
                      round(s.score, 2), parca, kanonik_deger(s.entity_type, parca), kaynak)
            )
        return bulgular

    @staticmethod
    def _semantik_filtre(metin: str, varlik: str, bas: int, son: int) -> Optional[Tuple[int, int]]:
        """Model bulgusunu hukuk metnine göre daraltır ya da eler."""
        # Baştaki noktalama/unvan ve sondaki noktalama modele aittir, ada değil ("Av. Kaan Er," → "Kaan Er").
        while bas < son and metin[bas] in " \t.,;:('‘’\"":
            bas += 1
        m = re.match(rf"(?:(?:{UNVANLAR})\s*)+", metin[bas:son])
        if m and varlik == "PERSON":
            bas += m.end()
        while son > bas and metin[son - 1] in " \t.,;:)'’\"":
            # Kısaltma noktası değerin parçasıdır: "A.Ş.", "Ltd.", "Inc.", "J." kırpılmaz.
            if metin[son - 1] == "." and re.search(r"(?:\b[A-ZÇĞİÖŞÜ]|Ltd|Şti|Sti|Inc|Co|Corp|Plc|Jr|Sr|Cad|Sok|Mah|Blv)\.$", metin[bas:son]):
                break
            son -= 1
        parca = metin[bas:son]
        if not parca.strip():
            return None
        kelimeler = [tr_kucuk(k).strip(".,:;'’") for k in parca.split()]
        genel = [k for k in kelimeler if k in KISI_OLMAYAN or k in SOYAD_OLMAYAN or rol_ismi_mi(k)]

        if varlik == "PERSON":
            if KAMU_KURUMU_IZI.search(parca) or TUZEL_KISI_IZI.search(parca):
                return None
            # Sızıntıya öncelik: yalnız kesin yanlışlar elenir. Rol ismiyle başlayan dizide rol kırpılır
            # ("Tanık Rojhat Demirtaşoğlu" → "Rojhat Demirtaşoğlu"); tamamı genel sözcükse elenir.
            if len(genel) == len(kelimeler):
                return None
            parcalar = list(re.finditer(r"\S+", parca))
            genel_mi = lambda p: rol_ismi_mi(tr_kucuk(p.group())) or tr_kucuk(p.group()).strip(".,:;") in KISI_OLMAYAN
            while parcalar and genel_mi(parcalar[0]):
                parcalar.pop(0)
            # Sondaki unvan/rol de ada ait değildir ("Zeynep Hanım" → "Zeynep").
            while len(parcalar) > 1 and genel_mi(parcalar[-1]):
                parcalar.pop()
            if not parcalar:
                return None
            bas, son = bas + parcalar[0].start(), bas + parcalar[-1].end()
        elif varlik == "TR_TUZEL_KISI":
            if KAMU_KURUMU_IZI.search(parca) or ICTIHAT_ATIF_IZI.search(parca):
                return None
            # "Davalı şirketin", "Ltd. Şti": özel ad taşımayan genel ifade (büyük harf şartı yok: OCR).
            ozel = [
                k for k, ham in zip(kelimeler, parca.split())
                if k not in genel and not TUZEL_KISI_IZI.fullmatch(ham.strip(".,"))
                and k.strip(".") not in {"a.ş", "aş", "ltd", "şti", "sti", "ltd.şti", "ve"}
            ]
            if not ozel:
                return None
        elif varlik == "TR_ADRES":
            # Kapı numarası ya da en az iki yer birimi yoksa (yalnız "Özlem Sokak") adres sayılmaz.
            birimler = len(re.findall(r"(?i)mahalle|mah\.|mh\.|sokak|sokağı|sk\.|cadde|cad\.|cd\.|bulvar|blv\.|sitesi|apt|blok", parca))
            if not any(ch.isdigit() for ch in parca) and birimler < 2:
                return None
        elif varlik == "EMAIL_ADDRESS":
            if "@" not in parca:
                return None
        elif varlik == "TR_DOGUM_TARIHI":
            # Tarihler açık bırakılır; model bir tarihi doğum tarihi sanırsa bağlam aranır.
            pencere = tr_kucuk(metin[max(0, bas - 40):min(len(metin), son + 20)])
            if not re.search(r"doğum|doğumlu|d\.\s?t\.|yaşında|birth|born|d\.?o\.?b", pencere):
                return None
        elif varlik in ("TR_NATIONAL_ID", "IBAN_CODE", "TR_TELEFON"):
            # Model tarihleri ve tutarları kimlik/hesap numarası sanabilir: yeterli rakam aranır.
            if sum(ch.isdigit() for ch in parca) < 9 or re.fullmatch(r"[\d\s./-]*(?:19|20)\d{2}[\d\s./-]*", parca) and len(re.sub(r"\D", "", parca)) <= 8:
                return None
        return bas, son

    def _sozluk_bulgulari(self, metin: str) -> List[Bulgu]:
        return [
            Bulgu(bas, son, "SOZLUK", girdi.tur, 1.0, metin[bas:son], anahtar(girdi.deger), "sözlük")
            for bas, son, girdi in self.sozluk.eslesmeler(metin)
        ]

    def _izin_listesi_uygula(self, metin: str, bulgular: List[Bulgu]) -> List[Bulgu]:
        izinli = list(self.sozluk.izinli_araliklar(metin))
        if not izinli:
            return bulgular
        return [
            b for b in bulgular
            if b.kaynak == "sözlük" or not any(a <= b.bas and b.son <= z for a, z in izinli)
        ]

    def _ictihat_atfi_mi(self, metin: str, bulgu: Bulgu) -> bool:
        if bulgu.varlik != "TR_DOSYA_NO":
            return False
        sol = metin[max(0, bulgu.bas - ATIF_PENCERESI):bulgu.bas]
        sol = sol.rsplit("\n", 1)[-1]
        return bool(ICTIHAT_ATIF_IZI.search(sol))

    @staticmethod
    def _kendi_numaralari(metin: str) -> set:
        """Belgenin başında etiketle yazılmış dosya numaraları ("ESAS NO : 2023/4567", "E: 2023/4567").

        Metinden okunur: "ESAS NO.: 2023/4567" ya da satır sonundaki "K: 2024/1" gibi aday olarak
        yakalanmayan numaralar da kendi numarasıdır; geçişleri `_kendi_numara_yayilimi` ile maskelenir.
        """
        kendi = set()
        for m in _KENDI_NO_ADAYI.finditer(metin):
            if m.start() >= KENDI_NO_BOLGESI:
                break
            sol = metin[max(0, m.start() - 30):m.start()].rsplit("\n", 1)[-1]
            if KENDI_NO_ETIKETI.search(sol):
                kendi.add(f"{m.group(1)}/{int(m.group(2))}")
                continue
            # Satırda bu numaradan önce yalnız başka numaralar varsa etiket üst satırdadır; iki etiket bir
            # satırda, iki numara altta ise ikinci numara ikinci etikete düşer ("ESAS NO : KARAR NO :").
            satir_solu = metin[metin.rfind("\n", 0, m.start()) + 1:m.start()]
            if not _YALNIZ_NUMARALAR.fullmatch(satir_solu):
                continue
            etiket = MaskeMotoru._ust_satir_etiketi(metin, m.start())
            sira = len(_KENDI_NO_ADAYI.findall(satir_solu))
            if etiket and KENDI_NO_ETIKETI.search(etiket[-40:]) and (
                sira == 0 or len(_ETIKET_SAYACI.findall(etiket)) > sira
            ):
                kendi.add(f"{m.group(1)}/{int(m.group(2))}")
        return kendi

    @staticmethod
    def _ust_satir_etiketi(metin: str, bas: int) -> Optional[str]:
        """Satırın başındaki numaranın üst satırdaki etiketi ("ESAS NO :" ⏎ "2023/4567"), yoksa None.

        En çok `AYRI_SATIR_GERI` üst satıra bakılır; boş satır ve sütunda alt alta yazılmış öteki
        numaralar atlanır, tek başına iki nokta ya da çizgi satırı etikete eklenir.
        """
        parcalar: List[str] = []
        son = metin.rfind("\n", 0, bas)
        for _ in range(AYRI_SATIR_GERI):
            if son < 0:
                return None
            satir_basi = metin.rfind("\n", 0, son) + 1
            satir = metin[satir_basi:son].strip()
            son = satir_basi - 1
            if not satir or _YALIN_NUMARA_SATIRI.fullmatch(satir):
                continue
            parcalar.insert(0, satir)
            if not _ARA_ISARET_SATIRI.fullmatch(satir):
                return " ".join(parcalar)
        return None

    @staticmethod
    def _kisa_etiketli_numaralar(metin: str) -> set:
        """Belgenin başında noktalı kısa etiketle yazılmış numaralar ("E. 2023/4567 K. 2024/1").

        Etiket ayrı satırda olsa da ("E." ⏎ "2023/4567") aynı biçimde avukata sorulur.
        """
        sonuc = set()
        for m in KISA_NOKTALI_ETIKET.finditer(metin):
            if m.start() >= KENDI_NO_BOLGESI:
                break
            sonuc.update(_yil_sira(g) for g in m.groups() if g)
        for m in _KENDI_NO_ADAYI.finditer(metin):
            if m.start() >= KENDI_NO_BOLGESI:
                break
            if metin[metin.rfind("\n", 0, m.start()) + 1:m.start()].strip():
                continue
            etiket = MaskeMotoru._ust_satir_etiketi(metin, m.start())
            if etiket and _KISA_NOKTALI_SATIR.search(etiket):
                sonuc.add(f"{m.group(1)}/{int(m.group(2))}")
        return sonuc

    @staticmethod
    def _kendi_dosya_isareti_mi(metin: str, bulgu: Bulgu) -> bool:
        if bulgu.varlik != "TR_DOSYA_NO":
            return False
        sol = metin[max(0, bulgu.bas - ATIF_PENCERESI):bulgu.bas].rsplit("\n", 1)[-1]
        # Yalnız son mahkeme adından sonrası: önceki cümledeki "Dairenizin" sonraki emsale taşınmaz.
        izler = list(ICTIHAT_ATIF_IZI.finditer(sol))
        if izler:
            sol = sol[izler[-1].end():]
        return bool(KENDI_DOSYA_IZI.search(sol) or KENDI_DOSYA_SAG.match(metin, bulgu.son))

    @staticmethod
    def _kendi_numara_yayilimi(
        metin: str, kendi: set, adaylar: List[Bulgu], skor: float = 0.85, kaynak: str = "kendi dosya numarası"
    ) -> List[Bulgu]:
        """Kendi numaranın aday olarak yakalanmayan geçişleri ("… 2023/4567 sayılı ilamı")."""
        ek: List[Bulgu] = []
        kapsanan = [(b.bas, b.son) for b in adaylar if b.varlik == "TR_DOSYA_NO"]
        for numara in kendi:
            yil, sira = numara.split("/")
            for m in re.finditer(rf"(?<![\d/]){yil}[ \t]*/[ \t]*0*{sira}(?![\d/])", metin):
                if any(_ortusur(m.span(), k) for k in kapsanan):
                    continue
                kapsanan.append(m.span())
                ek.append(Bulgu(m.start(), m.end(), "TR_DOSYA_NO", TUR_ADLARI["TR_DOSYA_NO"], skor, m.group(),
                                kanonik_deger("TR_DOSYA_NO", m.group()), kaynak))
        return ek

    def _yayilim(self, metin: str, kesin: List[Bulgu]) -> List[Bulgu]:
        """Tespit edilen ad ve unvanları belgenin geri kalanında da yakalar (eş-gönderim)."""
        ek: List[Bulgu] = []

        def yayilabilir(b: Bulgu) -> bool:
            # Genel isim yayılırsa belge boyunca yanlış maskeleme çoğalır; yalnız özel ad niteliği taşıyanlar.
            if b.kaynak == "sözlük":
                return True
            kelimeler = b.metin.split()
            if len(b.metin) < 3 or not any(k[:1].isupper() for k in kelimeler):
                return False
            if b.varlik == "PERSON":
                return not any(rol_ismi_mi(tr_kucuk(k).strip(".,'’")) for k in kelimeler)
            # Şirkette tür eki ("Anonim Şirketi") doğaldır; ilk sözcük rol ismiyse ("Davalı şirketin") yayılmaz.
            return not rol_ismi_mi(tr_kucuk(kelimeler[0]))

        def tek_sozcuk_ad_mi(b: Bulgu) -> bool:
            # Tek sözcüklük kişi bulgusu ancak sözlükte kayıtlı bir ad ya da büyük harfli bir soyadıysa yayılır
            # ("Şəxs", "Person" gibi model yanlışı bir sözcük belgenin her yerine taşınmasın).
            kelimeler = b.metin.split()
            if len(kelimeler) != 1 or b.kaynak == "sözlük":
                return True
            k = kelimeler[0].strip(".,'’")
            return tr_kucuk(k) in ADLAR or ascii_kucuk(k) in _ASCII_ADLAR or (k.isupper() and len(k) >= 3)

        kisiler = {b.kanonik: b for b in kesin if b.varlik == "PERSON" and yayilabilir(b) and tek_sozcuk_ad_mi(b)}
        sirketler = {b.kanonik: b for b in kesin if b.varlik in ("TR_TUZEL_KISI", "SOZLUK") and yayilabilir(b)}

        for ornek in list(kisiler.values()) + list(sirketler.values()):
            for m in kelime_desenine_cevir(ornek.metin).finditer(metin):
                ek.append(replace(ornek, bas=m.start(), son=m.end(), metin=m.group(), kaynak="yayılım"))

        # Tek başına geçen büyük harfli soyadı: yalnız o soyadı tek bir kişiye aitse.
        soyad_sahipleri = {}
        for b in kisiler.values():
            if len(b.metin.split()) < 2:
                continue
            soyad = b.metin.split()[-1]
            if soyad.isupper() and len(soyad) >= 3 and tr_kucuk(soyad) not in SOYAD_OLMAYAN:
                soyad_sahipleri.setdefault(tr_kucuk(soyad), set()).add(b.kanonik)
        # Tek başına geçen ilk ad ("Mehmet Kaya ... Mehmet"): yalnız o ilk ad tek bir kişiye aitse.
        ad_sahipleri = {}
        for b in kisiler.values():
            parcalar = b.metin.split()
            # Yalnız sözlükte kayıtlı gerçek bir ilk ad: "Affiliated Person"daki "Affiliated" gibi sözcükler yayılmaz.
            if len(parcalar) >= 2 and len(parcalar[0]) >= 3 and "." not in parcalar[0] and (
                tr_kucuk(parcalar[0]) in ADLAR or ascii_kucuk(parcalar[0]) in _ASCII_ADLAR
            ):
                ad_sahipleri.setdefault(parcalar[0], set()).add(b.kanonik)
        for ilk_ad, sahipler in ad_sahipleri.items():
            if len(sahipler) != 1:
                continue
            ornek = kisiler[next(iter(sahipler))]
            for m in re.finditer(rf"(?<![\w.]){re.escape(ilk_ad)}(?![\w])", metin):
                ek.append(replace(ornek, bas=m.start(), son=m.end(), metin=m.group(),
                                  skor=max(min(ornek.skor, 0.7), self.esik), kaynak="yayılım (ilk ad)"))

        for soyad, sahipler in soyad_sahipleri.items():
            if len(sahipler) != 1:
                continue
            ornek = kisiler[next(iter(sahipler))]
            for m in re.finditer(rf"(?<!\w){re.escape(ornek.metin.split()[-1])}(?!\w)", metin):
                ek.append(replace(ornek, bas=m.start(), son=m.end(), metin=m.group(),
                                  skor=max(min(ornek.skor, 0.7), self.esik), kaynak="yayılım (soyadı)"))

        # Şirket unvanının tür eki olmadan geçen kısa hâli ("ABC Enerji").
        for b in sirketler.values():
            if b.varlik != "TR_TUZEL_KISI":
                continue
            iz = TUZEL_KISI_IZI.search(b.metin)
            govde = (b.metin[:iz.start()] if iz else b.metin).split()
            kisalar = []
            if iz and len(govde) >= 2:
                kisalar.append(" ".join(govde))
            # "Poyraz Enerji Üretim ve Ticaret A.Ş." → "Poyraz Enerji": sektör sözcüğüyle biten önekler.
            for i in range(2, len(govde)):
                if tr_kucuk(govde[i - 1]) in SEKTOR_SOZCUKLERI:
                    kisalar.append(" ".join(govde[:i]))
            for kisa in kisalar:
                for m in kelime_desenine_cevir(kisa).finditer(metin):
                    ek.append(replace(b, bas=m.start(), son=m.end(), metin=m.group(), kaynak="yayılım (kısa unvan)"))
        return ek

    @staticmethod
    def _cakisma_coz(bulgular: Iterable[Bulgu]) -> List[Bulgu]:
        secilen: List[Bulgu] = []
        # Aynı skor ve uzunlukta yayılım kazanır: tek başına soyadı, tam adın etiketine bağlansın.
        oncelik = sorted(
            bulgular,
            key=lambda b: (b.kaynak == "sözlük", b.skor, b.uzunluk, b.kaynak.startswith("yayılım")),
            reverse=True,
        )
        for b in oncelik:
            if not any(_ortusur((b.bas, b.son), (s.bas, s.son)) for s in secilen):
                secilen.append(b)
        return sorted(secilen, key=lambda b: b.bas)


def artik_tarama(metin: str) -> List[Tuple[int, str]]:
    """Maskeleme sonrası kaba güvenlik ağı: etiket dışında kalan numara/e-posta izleri."""
    temiz = re.sub(r"\{\{[^{}\n]{1,48}\}\}", " ", metin)
    izler = [
        (r"(?<!\d)[1-9]\d{10}(?!\d)", "11 haneli sayı (TCKN?)"),
        (r"(?<![\d/.,])\d{10}(?![\d/.,]\d)", "10 haneli sayı (VKN/telefon?)"),
        (r"\bTR\s?\d{2}(?:\s?\d{4}){2,}", "TR IBAN izi"),
        (r"[\w.+-]+@[\w-]+\.[\w.]+", "e-posta izi"),
        (r"(?:\+90|\b0)\s?5\d{2}", "cep telefonu izi"),
    ]
    bulunan = []
    for desen, aciklama in izler:
        for m in re.finditer(desen, temiz):
            satir = temiz.count("\n", 0, m.start()) + 1
            bulunan.append((satir, aciklama))
    return bulunan



_ARTIK_DESENLERI = [
    (r"(?<![\d/.,])[1-9]\d{9,10}(?![\d/.,]\d)", "NUMARA"),
    (r"\bTR\s?\d{2}(?:\s?\d{4}){2,5}(?:\s?\d{1,2})?", "IBAN"),
    (r"[\w.+-]+@[\w-]+\.[\w.]+[A-Za-z]", "EPOSTA"),
    (r"(?:\+90\s?|\b0)\(?5\d{2}\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}\b", "TELEFON"),
]


def artik_adaylari(metin: str, bulgular: Iterable[Bulgu]) -> List[Bulgu]:
    """Artık tarama izlerini avukatın karar verebileceği adaylara çevirir (özgün metinde, maskelenmemiş)."""
    kapsanan = [(b.bas, b.son) for b in bulgular]
    adaylar = []
    for desen, tur in _ARTIK_DESENLERI:
        for m in re.finditer(desen, metin):
            if any(_ortusur(m.span(), k) for k in kapsanan):
                continue
            kapsanan.append(m.span())
            adaylar.append(Bulgu(m.start(), m.end(), "ARTIK_" + tur, tur, 0.45, m.group(),
                                 kanonik_deger("TR_NATIONAL_ID", m.group()), "artık tarama"))
    return sorted(adaylar, key=lambda b: b.bas)
