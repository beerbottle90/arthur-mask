"""Yerel HTTP sunucusu: arayüz dosyaları + JSON API. Yalnız 127.0.0.1.

Güvenlik:
- Host başlığı yalnız 127.0.0.1/localhost olabilir (DNS rebinding'e karşı).
- API isteklerinde `X-Arthur-Mask` belirteci zorunlu. Belirteç sayfaya gömülmez: sayfa kimliksiz sunulur ve aynı
  bilgisayardaki başka bir hesap da onu açabilir. Masaüstü kısayolu (baslat.py) tarayıcıyı belirteçle açar,
  arayüz onu o tarayıcıda hatırlar.
- Origin yalnız aynı köken veya tanımlı eklenti kimliği olabilir.
"""

import json
import logging
import mimetypes
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import __version__, guncelleme, serit
from .anahtar import ozel_yaz, uygulama_klasoru
from .dil import cevN
from .islem import Islem, IslemHatasi

gunluk = logging.getLogger("arthur_mask.sunucu")

VARSAYILAN_PORT = 47831
AZAMI_YUKLEME = 60 * 2**20
BELIRTEC_BASLIGI = "X-Arthur-Mask"
DOCX_TURU = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class _TekSunucu(ThreadingHTTPServer):
    """Portu yalnız bu süreç tutar. Python, sunucu soketinde SO_REUSEADDR'ı açar; Windows'ta bu, aynı bilgisayardaki
    başka bir hesabın aynı porta bağlanıp istekleri ve bırakılan belgeleri almasına izin verir."""

    allow_reuse_address = sys.platform != "win32"

    def server_bind(self):
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def belirtec_al() -> str:
    yol = uygulama_klasoru() / "yerel-belirtec"
    if not yol.exists():
        ozel_yaz(yol, secrets.token_urlsafe(32))
    elif os.name == "posix":
        os.chmod(yol, 0o600)  # önceki sürümün yazdığı dosya
    return yol.read_text(encoding="utf-8").strip()


def _arayuz_dosyasi(ad: str) -> Optional[bytes]:
    if not ad or "/" in ad or "\\" in ad or ad.startswith("."):
        return None
    kaynak = resources.files("arthur_mask") / "arayuz" / ad
    return kaynak.read_bytes() if kaynak.is_file() else None


class _Isleyici(BaseHTTPRequestHandler):
    server_version = "ArthurMask"
    sys_version = ""

    # -- yardımcılar ---------------------------------------------------------------------
    @property
    def uygulama(self) -> "YerelSunucu":
        return self.server.uygulama  # type: ignore[attr-defined]

    def log_message(self, format, *args):  # noqa: A002 - http.server imzası
        # İstek satırı yazılmaz: yolda dosya (çoğu kez müvekkil) adı geçer.
        gunluk.debug("%s isteği", self.command)

    def _gonder(self, durum: int, govde: bytes, tur: str = "application/json; charset=utf-8", ek=None) -> None:
        self.send_response(durum)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'",
        )
        for anahtar, deger in (ek or {}).items():
            self.send_header(anahtar, deger)
        self.end_headers()
        self.wfile.write(govde)

    def _json(self, durum: int, veri) -> None:
        self._gonder(durum, json.dumps(veri, ensure_ascii=False).encode("utf-8"))

    def _host_gecerli(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in {"127.0.0.1", "localhost"}

    def _origin_gecerli(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        port = self.server.server_address[1]
        izinli = {f"http://127.0.0.1:{port}", f"http://localhost:{port}", *self.uygulama.eklenti_kokenleri}
        return origin in izinli

    def _yetkili(self) -> bool:
        return secrets.compare_digest(self.headers.get(BELIRTEC_BASLIGI, ""), self.uygulama.belirtec)

    def _govde_json(self) -> dict:
        uzunluk = int(self.headers.get("Content-Length") or 0)
        if uzunluk > AZAMI_YUKLEME:
            raise IslemHatasi(cevN("İstek çok büyük."))
        return json.loads(self.rfile.read(uzunluk) or b"{}")

    # -- yönlendirme ---------------------------------------------------------------------
    def do_GET(self):
        self._yonlendir("GET")

    def do_POST(self):
        self._yonlendir("POST")

    def do_DELETE(self):
        self._yonlendir("DELETE")

    def _yonlendir(self, yontem: str) -> None:
        if not self._host_gecerli():
            return self._json(HTTPStatus.MISDIRECTED_REQUEST, {"hata": cevN("Geçersiz Host")})
        adres = urlparse(self.path)
        yol = adres.path

        if yontem == "GET" and not yol.startswith("/api/"):
            return self._statik(yol)
        if not self._origin_gecerli():
            return self._json(HTTPStatus.FORBIDDEN, {"hata": cevN("Köken reddedildi")})
        if not self._yetkili():
            return self._json(HTTPStatus.UNAUTHORIZED, {"hata": cevN("Belirteç eksik ya da yanlış")})
        if yontem == "POST" and yol == "/api/devret":
            devredildi = self.uygulama.devret()
            return self._json(200 if devredildi else HTTPStatus.CONFLICT, {"devredildi": devredildi})
        if not self.uygulama.istek_basladi():
            return self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"hata": cevN("Beklenmeyen hata; günlüğe bakın.")})
        try:
            self._api(yontem, adres, yol)
        finally:
            self.uygulama.istek_bitti()

    def _api(self, yontem: str, adres, yol: str) -> None:
        islem = self.uygulama.islem
        parcalar = [unquote(p) for p in yol.split("/")[2:] if p]
        try:
            if yontem == "GET" and parcalar == ["durum"]:
                return self._json(200, self.uygulama.durum())
            if yontem == "POST" and parcalar == ["temizlik", "rapor"]:
                return self._json(200, islem.arayuz_temizlik_raporu(*self._tek_belge()))
            if yontem == "POST" and parcalar == ["temizlik", "kopya"]:
                cikti, ad = islem.arayuz_temiz_kopya(*self._tek_belge(), self.headers.get("X-Izli-Birak") == "1")
                return self._gonder(200, cikti, DOCX_TURU, {"Content-Disposition": self._ek_adi(ad)})
            if parcalar[:1] == ["serit"]:
                return self._serit(yontem, parcalar[1:])
            if yontem == "GET" and parcalar == ["dosyalar"]:
                return self._json(200, {"dosyalar": islem.depo.dosyalar(), "aktif": islem.depo.aktif_dosya})
            if yontem == "POST" and parcalar == ["dosyalar"]:
                govde = self._govde_json()
                ad = govde.get("ad", "").strip() or "Adsız dosya"
                klasor = islem.depo.dosya_olustur(islem.depo.benzersiz_ad(ad) if govde.get("benzersiz") else ad)
                islem.depo.aktif_dosya = klasor
                return self._json(201, {"klasor": klasor})
            if yontem == "POST" and parcalar == ["aktif"]:
                islem.depo.aktif_dosya = self._govde_json()["klasor"]
                return self._json(200, {"aktif": islem.depo.aktif_dosya})

            if len(parcalar) >= 3 and parcalar[0] == "dosyalar":
                klasor = parcalar[1]
                kaynak = parcalar[2]
                if kaynak == "belgeler" and len(parcalar) == 3 and yontem == "GET":
                    return self._json(200, {"belgeler": islem.arayuz_belgeler(klasor)})
                if kaynak == "belgeler" and len(parcalar) == 3 and yontem == "POST":
                    uzunluk = int(self.headers.get("Content-Length") or 0)
                    if not 0 < uzunluk <= AZAMI_YUKLEME:
                        raise IslemHatasi(cevN("Belge boş ya da 60 MB'tan büyük."))
                    dosya_adi = unquote(self.headers.get("X-Dosya-Adi", "belge"))
                    return self._json(201, islem.arayuz_belge_isle(klasor, dosya_adi, self.rfile.read(uzunluk)))
                if kaynak == "belgeler" and len(parcalar) == 5 and parcalar[4] == "onay" and yontem == "POST":
                    govde = self._govde_json()
                    return self._json(200, islem.arayuz_belge_onayla(
                        klasor, parcalar[3], govde.get("maskelenecek", []), govde.get("birakilacak", []),
                        govde.get("gerekce", ""), govde.get("kategoriler", []),
                    ))
                if kaynak == "belgeler" and len(parcalar) == 5 and parcalar[4] == "tutarlilik" and yontem == "GET":
                    return self._json(200, islem.arayuz_tutarlilik(klasor, parcalar[3]))
                if kaynak == "karsilastir" and len(parcalar) == 3 and yontem == "POST":
                    return self._json(201, self._karsilastir(klasor))
                if kaynak == "belgeler" and len(parcalar) == 4 and yontem == "DELETE":
                    islem.arayuz_belge_sil(klasor, parcalar[3])
                    return self._json(200, {"silindi": parcalar[3]})
                if kaynak == "gidenler" and yontem == "GET":
                    return self._json(200, islem.arayuz_gidenler(klasor))
                if kaynak == "denetim" and yontem == "POST":
                    return self._json(200, islem.arayuz_denetle(klasor))
                if kaynak == "cevaplar" and yontem == "GET":
                    return self._json(200, {"cevaplar": islem.arayuz_cevaplar(klasor)})
                if kaynak == "maskeli-dosyasi" and yontem == "GET":
                    return self._maskeli_dosyasi(klasor, parse_qs(adres.query).get("id", [""])[0])
                if kaynak == "cevap-dosyasi" and yontem == "GET":
                    return self._cevap_dosyasi(klasor, parse_qs(adres.query).get("ad", [""])[0])
            if yontem == "GET" and parcalar == ["kurtarma"]:
                return self._json(200, self.uygulama.kurtarma_durumu(goster=True))
            if yontem == "POST" and parcalar == ["kurtarma", "onay"]:
                self.uygulama.kurtarma_onayla()
                return self._json(200, self.uygulama.kurtarma_durumu(goster=False))
            if yontem == "POST" and len(parcalar) == 3 and parcalar[0] == "dosyalar" and parcalar[2] == "cevap-ac":
                govde = self._govde_json()
                return self._json(200, self._cevap_ac(parcalar[1], govde.get("dosya", ""), bool(govde.get("klasorde"))))
            if yontem == "POST" and parcalar == ["coz"]:
                govde = self._govde_json()
                return self._json(200, islem.arayuz_coz(govde.get("metin", ""), govde.get("klasor")))
            return self._json(HTTPStatus.NOT_FOUND, {"hata": cevN("Bulunamadı")})
        except IslemHatasi as hata:
            return self._json(HTTPStatus.UNPROCESSABLE_ENTITY, {"hata": str(hata)})
        except (FileNotFoundError, KeyError) as hata:
            return self._json(HTTPStatus.NOT_FOUND, {"hata": cevN("Bulunamadı: {0}").format(hata)})
        except Exception as hata:  # noqa: BLE001 - istemciye iç ayrıntı sızdırma
            # Günlüğe yalnız yolun kalıbı ve hatanın türü: dosya adı ve istisna metni belge içeriği taşıyabilir.
            kalip = ["<dosya>" if i == 1 and parcalar[0] == "dosyalar" else p for i, p in enumerate(parcalar)]
            gunluk.error("API hatası: %s /api/%s (%s)", yontem, "/".join(kalip), type(hata).__name__)
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"hata": cevN("Beklenmeyen hata; günlüğe bakın.")})

    def _serit(self, yontem: str, parcalar: list) -> None:
        """Ortak üst şerit: GET bilgi, POST denetle, POST guncelle, GET tani, GET yenilikler, POST tercih."""
        if yontem == "GET" and not parcalar:
            return self._json(200, serit.bilgi())
        if yontem == "POST" and parcalar == ["denetle"]:
            return self._json(200, serit.denetle(zorla=self._govde_json().get("zorla") is True))
        if yontem == "POST" and parcalar == ["guncelle"]:
            return self._json(200, serit.guncellemeyi_baslat())
        if yontem == "GET" and parcalar == ["tani"]:
            return self._json(200, serit.tani())
        if yontem == "GET" and parcalar == ["yenilikler"]:
            return self._json(200, serit.yenilikler())
        if yontem == "POST" and parcalar == ["tercih"]:
            govde = self._govde_json()
            if not isinstance(govde, dict):
                raise IslemHatasi(cevN("Geçersiz tercih."))
            try:
                return self._json(200, serit.tercih_yaz(govde))
            except ValueError:
                raise IslemHatasi(cevN("Geçersiz tercih.")) from None
        return self._json(HTTPStatus.NOT_FOUND, {"hata": cevN("Bulunamadı")})

    def _tek_belge(self) -> tuple:
        """Gövde: tek belgenin baytları; adı X-Dosya-Adi başlığında. Belge diske yazılmaz."""
        uzunluk = int(self.headers.get("Content-Length") or 0)
        if not 0 < uzunluk <= AZAMI_YUKLEME:
            raise IslemHatasi(cevN("Belge boş ya da 60 MB'tan büyük."))
        return unquote(self.headers.get("X-Dosya-Adi", "belge.docx")), self.rfile.read(uzunluk)

    @staticmethod
    def _ek_adi(ad: str) -> str:
        guvenli = ad.encode("ascii", "ignore").decode().replace('"', "") or "belge-temiz.docx"
        return f"attachment; filename=\"{guvenli}\"; filename*=UTF-8''{quote(ad)}"

    def _karsilastir(self, klasor: str) -> dict:
        """Gövde: özgün belgenin baytları ardından yeni sürümün baytları; ilkinin boyu X-Boyut-1 başlığında."""
        uzunluk = int(self.headers.get("Content-Length") or 0)
        try:
            ilk = int(self.headers.get("X-Boyut-1") or -1)
        except ValueError:
            ilk = -1
        if not 0 < uzunluk <= 2 * AZAMI_YUKLEME or not 0 < ilk < uzunluk:
            raise IslemHatasi(cevN("Belgeler boş ya da toplamı 120 MB'tan büyük."))
        veri = self.rfile.read(uzunluk)
        ad1 = unquote(self.headers.get("X-Dosya-Adi-1", "ozgun.docx"))
        ad2 = unquote(self.headers.get("X-Dosya-Adi-2", "yeni.docx"))
        return self.uygulama.islem.arayuz_karsilastir(klasor, ad1, veri[:ilk], ad2, veri[ilk:])

    def _statik(self, yol: str) -> None:
        ad = "index.html" if yol in ("", "/") else yol.lstrip("/")
        veri = _arayuz_dosyasi(ad)
        if veri is None:
            return self._json(HTTPStatus.NOT_FOUND, {"hata": cevN("Bulunamadı")})
        if ad == "index.html":
            veri = veri.replace(b"{{SURUM}}", __version__.encode())
        tur = mimetypes.guess_type(ad)[0] or "application/octet-stream"
        if tur.startswith("text/") or tur in ("application/javascript", "application/json"):
            tur += "; charset=utf-8"
        self._gonder(200, veri, tur)

    def _maskeli_dosyasi(self, klasor: str, belge_id: str) -> None:
        depo = self.uygulama.islem.depo
        kayit = depo.belge_oku(klasor, belge_id)
        yol = depo.dosya_yolu(klasor) / "maskeli" / kayit.get("maskeli_kopya", "")
        if not kayit.get("maskeli_kopya") or not yol.is_file():
            return self._json(HTTPStatus.NOT_FOUND, {"hata": cevN("Maskeli kopya yok ya da süresi doldu")})
        tur = "application/pdf" if yol.suffix == ".pdf" else "application/octet-stream"
        self._gonder(200, yol.read_bytes(), tur, {"Content-Disposition": f'inline; filename="{yol.name}"'})

    def _cevap_ac(self, klasor: str, ad: str, klasorde: bool) -> dict:
        """Çözülmüş taslağı varsayılan uygulamada (Word) açar ya da Explorer'da seçili gösterir."""
        klasor_yolu = (self.uygulama.islem.depo.dosya_yolu(klasor) / "cevaplar").resolve()
        yol = (klasor_yolu / ad).resolve()
        if yol.parent != klasor_yolu or not yol.is_file() or yol.suffix == ".json":
            raise IslemHatasi(cevN("Cevap dosyası bulunamadı."))
        if sys.platform == "win32":
            if klasorde:
                subprocess.Popen(["explorer", "/select,", str(yol)])
            else:
                os.startfile(str(yol))  # noqa: S606 - yalnız cevaplar klasöründeki doğrulanmış dosya
        elif sys.platform == "darwin":
            subprocess.Popen(["/usr/bin/open", *(["-R"] if klasorde else []), str(yol)])
        return {"acildi": yol.name}

    def _cevap_dosyasi(self, klasor: str, ad: str) -> None:
        klasor_yolu = self.uygulama.islem.depo.dosya_yolu(klasor) / "cevaplar"
        yol = (klasor_yolu / ad).resolve()
        if yol.parent != klasor_yolu.resolve() or not yol.is_file() or yol.suffix == ".json":
            return self._json(HTTPStatus.NOT_FOUND, {"hata": cevN("Bulunamadı")})
        guvenli_ad = yol.name.encode("ascii", "ignore").decode() or "cevap"
        self._gonder(200, yol.read_bytes(), "application/octet-stream", {
            "Content-Disposition": f"attachment; filename=\"{guvenli_ad}\"; filename*=UTF-8''{__import__('urllib.parse').parse.quote(yol.name)}",
        })


class YerelSunucu:
    def __init__(self, islem: Islem, port: int = VARSAYILAN_PORT, belirtec: Optional[str] = None,
                 eklenti_kokenleri: tuple = (), kurtarma_kodu: Optional[str] = None, kopru: bool = False):
        self.islem = islem
        self.kurtarma_kodu = kurtarma_kodu
        self.kopru = kopru
        self.port = port
        self.belirtec = belirtec or belirtec_al()
        self.eklenti_kokenleri = set(eklenti_kokenleri)
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._claude_kaydi = (0.0, False)
        self._istek_kilidi = threading.Lock()
        self._suren_istek = 0
        self.devredildi = threading.Event()
        self._durduruldu = threading.Event()

    # -- arayüzün devri --------------------------------------------------------------------
    def istek_basladi(self) -> bool:
        with self._istek_kilidi:
            if self.devredildi.is_set():
                return False
            self._suren_istek += 1
            return True

    def istek_bitti(self) -> None:
        with self._istek_kilidi:
            self._suren_istek -= 1

    def devret(self) -> bool:
        """Claude'un başlattığı köprü arayüzü istiyor. Yalnız başına açılmış arayüz, süren işi yoksa bırakır
        (belgeler ve kararlar diskte olduğu için bir şey kaybolmaz); köprü hiçbir zaman bırakmaz."""
        with self._istek_kilidi:
            if self.kopru or self._suren_istek:
                return False
            self.devredildi.set()
            return True

    def _devir_iste(self) -> None:
        istek = urllib.request.Request(f"{self.adres}api/devret", data=b"{}", method="POST",
                                       headers={BELIRTEC_BASLIGI: self.belirtec})
        try:
            urllib.request.urlopen(istek, timeout=1.5).close()  # noqa: S310 - yerel adres
        except OSError:
            pass  # başka köprü (409), önceki sürüm (404) ya da kapanan süreç: sonraki turda yeniden denenir

    def baslat_ya_da_devral(self, aralik: float = 3.0) -> bool:
        """Köprü için: port doluysa arka planda bekler ve boşalınca arayüzü devralır. Yoksa portu tutan süreç
        kapandığında arayüzü hiçbir köprü sunmazdı."""
        if self.baslat():
            return True

        def _bekle():
            while not self._durduruldu.is_set():
                self._devir_iste()
                if self._durduruldu.wait(aralik) or self.baslat(sessiz=True):
                    return

        threading.Thread(target=_bekle, name="arayuz-devri", daemon=True).start()
        return False

    def _kurtarma_isareti(self):
        return uygulama_klasoru() / "kurtarma-saklandi"

    def kurtarma_durumu(self, goster: bool) -> dict:
        return {
            "var": bool(self.kurtarma_kodu),
            "saklandi": self._kurtarma_isareti().exists(),
            "kod": self.kurtarma_kodu if goster else None,
        }

    def kurtarma_onayla(self) -> None:
        self._kurtarma_isareti().write_text("1", encoding="utf-8")

    def claude_kayitli(self) -> bool:
        """Claude Desktop yapılandırmasında bu kurulumun kaydı var mı (30 sn önbellekli; şerit 5 sn'de bir sorar)."""
        zaman, deger = self._claude_kaydi
        if time.time() - zaman > 30:
            from .claude_ayari import kayitli_mi

            try:
                deger = kayitli_mi()
            except Exception:  # noqa: BLE001 - ölçülemeyen kayıt "kayıtlı" gösterilmez
                deger = False
            self._claude_kaydi = (time.time(), deger)
        return deger

    def durum(self) -> dict:
        from .goruntu import ocr_kullanilabilir_mi

        return {
            "kopru": self.kopru,
            "claude_kayitli": self.claude_kayitli(),
            "ocr": ocr_kullanilabilir_mi(),
            "kurtarma_saklandi": (not self.kurtarma_kodu) or self._kurtarma_isareti().exists(),
            "surum": __version__,
            "platform": sys.platform,
            "motor_hazir": self.islem.motor_hazir,
            "semantik": bool(self.islem._motor and self.islem._motor.semantik),
            "aktif_dosya": self.islem.depo.aktif_dosya,
            "kok": str(self.islem.depo.kok),
            "guncelleme": guncelleme.bekleyen(),
        }

    def baslat(self, sessiz: bool = False) -> bool:
        """Portu alabilirse arka planda sunar; port doluysa (başka köprü sunuyor) False döner."""
        try:
            self._httpd = _TekSunucu(("127.0.0.1", self.port), _Isleyici)
        except OSError:
            if not sessiz:
                gunluk.info("Port %s dolu; arayüzü başka bir ArthurMask süreci sunuyor.", self.port)
            return False
        self._httpd.daemon_threads = True
        self._httpd.uygulama = self  # type: ignore[attr-defined]
        self.port = self._httpd.server_address[1]
        threading.Thread(target=self._httpd.serve_forever, name="yerel-sunucu", daemon=True).start()
        gunluk.info("Arayüz: http://127.0.0.1:%s", self.port)
        return True

    def durdur(self) -> None:
        self._durduruldu.set()
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()

    @property
    def adres(self) -> str:
        return f"http://127.0.0.1:{self.port}/"
