"""MCP araç işaretleri (annotations): tools/list çıktısında her araç dört işareti açıkça taşır ve beklenen
tabloyla eşleşir. İstemci salt okur işaretli araca kalıcı izin verebildiği için yazan bir araç salt okur
görünmemeli.

Beklenen tablo burada ayrıca yazılıdır, kopru.py'den alınmaz: bir işaret ancak iki yerde birden bilinçli
olarak değiştirilirse test geçer. Yeni araç işaretsiz eklenirse test kırmızı olur."""

import asyncio
import secrets

import pytest

from arthur_mask.depo import Depo
from arthur_mask.islem import Islem
from arthur_mask.kopru import sunucu_olustur

ISARETLER = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")

# araç: (readOnlyHint, destructiveHint, idempotentHint, openWorldHint)
# "Claude'a gidenler" kaydı kayıt tutma yazımıdır, salt okumayı bozmaz; revize ve teslim yeni cevap dosyası
# yazdığı için salt okur değil; hiçbiri silmez; hiçbiri ağa çıkmaz.
BEKLENEN = {
    "arthur_mask_belgeler": (True, False, True, False),
    "arthur_mask_belge_getir": (True, False, True, False),
    "arthur_mask_belgeyi_revize_et": (False, False, False, False),
    "arthur_mask_teslim": (False, False, False, False),
    "arthur_mask_surumleri_karsilastir": (True, False, True, False),
    "arthur_mask_tutarlilik_denetimi": (True, False, True, False),
}


@pytest.fixture()
def araclar(tmp_path):
    from mcp import Client

    islem = Islem(Depo(secrets.token_bytes(32), kok=tmp_path / "ArthurMask"), semantik=False)

    async def listele():
        async with Client(sunucu_olustur(islem)) as istemci:
            return (await istemci.list_tools()).tools

    # Sunucu tools/list yanıtını tele by_alias=True ile döker (mcp/server/runner.py); aynı döküm istemcinin
    # gördüğü JSON'dur: annotations.readOnlyHint, destructiveHint, idempotentHint, openWorldHint.
    return {a.name: a.model_dump(by_alias=True, mode="json", exclude_none=True) for a in asyncio.run(listele())}


def test_arac_kumesi_tabloyla_ayni(araclar):
    assert set(araclar) == set(BEKLENEN), "yeni ya da kaldırılan araç: işaretini kopru.py ve bu tabloya yaz"


def test_her_aracin_dort_isareti_beklenen_tabloyla_ayni(araclar):
    farklar = {}
    for ad, arac in araclar.items():
        isaretler = arac.get("annotations")
        beklenen = dict(zip(ISARETLER, BEKLENEN.get(ad, ())))
        tam = isinstance(isaretler, dict) and all(isinstance(isaretler.get(alan), bool) for alan in ISARETLER)
        if not tam or isaretler != beklenen:
            farklar[ad] = {"gelen": isaretler, "beklenen": beklenen}
    assert not farklar, f"işaretsiz ya da beklenenden farklı araç: {farklar}"
