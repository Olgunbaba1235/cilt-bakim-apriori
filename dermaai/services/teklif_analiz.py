"""Pazar teklifi (`market_offers`) katmanı için salt okunur analiz: ürün–varyant–satıcı gruplama, kategori/marka/rakip özeti,
fiyat değişimleri, içgörü kartları. Motor (ve toplayıcı) çıktısı burada ürün kataloğundan AYRI görünür.

Kurallar: satış/ciro/pazar payı uydurulmaz; sayılar yalnız gözlenen tekliflerdir. `mod`: gercek → sentetik olmayan, demo → yalnız sentetik (test) teklifler.
Varyantlar ayrı satırdır, birleştirilmez; çok satıcılı tekliflerde ürün düzeyi fiyat seçilmez (en düşük/yüksek satıcı fiyatı ayrı gösterilir).
`yorum_sayisi` (reviewCount) ile `degerlendirme_sayisi` (ratingCount) ayrı alanlardır ve karıştırılmaz."""
from __future__ import annotations

import datetime as dt
import statistics
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import governance
from ..db.models import PazarFiyatGecmisi, PazarTeklifi
from . import pazar_teklif as pt


def _kaynak(t: PazarTeklifi) -> str:
    return ((t.ozellikler or {}).get("__motor") or {}).get("kaynak") or "toplayici"


def _modda(t: PazarTeklifi, mod: str) -> bool:
    sentetik = _kaynak(t) == "synthetic"
    if mod == "demo":
        return sentetik
    return not sentetik and governance.karar("trendyol_web", "ticari_gosterim")[0]   # durdurulan kaynağın teklifleri gösterilmez


def _teklifler(s: Session, mod: str, platform: str = "trendyol") -> list[PazarTeklifi]:
    return [t for t in s.scalars(select(PazarTeklifi).where(PazarTeklifi.platform == platform, PazarTeklifi.aktif.is_(True)).order_by(PazarTeklifi.id))
            if _modda(t, mod)]


def _urun_id(t: PazarTeklifi) -> str:
    return str(t.platform_urun_id).split(":")[0]


def _satir(t: PazarTeklifi, f: PazarFiyatGecmisi | None) -> dict:
    d = pt._teklif_sozlugu(t, f)
    satici = [o for o in d["satici_teklifleri"] if o.get("fiyat") is not None]
    fiyatlar = [o["fiyat"] for o in satici]
    d.update({"urun_id": _urun_id(t), "anahtar": t.platform_urun_id,
              "satici_sayisi": len(d["satici_teklifleri"]),
              "satici_en_dusuk": min(fiyatlar) if fiyatlar else None, "satici_en_yuksek": max(fiyatlar) if fiyatlar else None,
              "kategori": (t.kategori_yolu or [None])[-1]})
    return d


def teklif_listesi(s: Session, mod: str = "gercek", arama: str | None = None, kategori: str | None = None, marka: str | None = None,
                   limit: int = 50, offset: int = 0) -> dict:
    """Ürün başına gruplanmış liste: her ürünün varyantları ve satıcı teklifleri ayrı satırlarda."""
    ts = _teklifler(s, mod)
    if arama:
        a = arama.lower()
        ts = [t for t in ts if a in (t.ad or "").lower() or a in (t.marka or "").lower()]
    if kategori:
        ts = [t for t in ts if kategori in (t.kategori_yolu or [])]
    if marka:
        ts = [t for t in ts if (t.marka or "") == marka]
    fiy = pt._son_fiyatlar(s, [t.id for t in ts])
    gruplar: dict[str, list[dict]] = defaultdict(list)
    for t in ts:
        gruplar[_urun_id(t)].append(_satir(t, fiy.get(t.id)))
    urunler = []
    for pid, v in gruplar.items():
        fiyatli = [x["fiyat"] for x in v if x["fiyat"] is not None]
        urunler.append({"urun_id": pid, "ad": v[0]["ad"], "marka": v[0]["marka"], "kategori": v[0]["kategori"], "varyant_sayisi": len(v),
                        "fiyat_araligi": [min(fiyatli), max(fiyatli)] if fiyatli else None, "varyantlar": v,
                        "veri_kaynagi": v[0]["veri_kaynagi"]})
    urunler.sort(key=lambda u: (u["ad"] or "", u["urun_id"]))
    sayfa = urunler[max(0, offset):max(0, offset) + max(1, min(limit, 200))]
    return {"toplam_urun": len(urunler), "toplam_teklif": len(ts), "urunler": sayfa, "mod": mod,
            "not": "Varyantlar ayrı teklif satırlarıdır. Çok satıcılı tekliflerde ürün düzeyi fiyat seçilmez; satıcı fiyatları ayrı listelenir."}


def urun_ayrintisi(s: Session, urun_id: str, mod: str = "gercek") -> dict:
    ts = [t for t in _teklifler(s, mod) if _urun_id(t) == str(urun_id)]
    if not ts:
        raise LookupError("Teklif bulunamadı.")
    fiy = pt._son_fiyatlar(s, [t.id for t in ts])
    varyantlar = []
    for t in ts:
        r = _satir(t, fiy.get(t.id))
        r["fiyat_gecmisi"] = pt.fiyat_gecmisi(s, t.id)
        varyantlar.append(r)
    return {"urun_id": str(urun_id), "ad": ts[0].ad, "marka": ts[0].marka, "kategori_yolu": list(ts[0].kategori_yolu or []), "varyantlar": varyantlar,
            "mod": mod}


def kategori_marka_ozeti(s: Session, mod: str = "gercek") -> dict:
    """Kategori (yaprak ve üst düzey) ve marka/rakip özetleri: yalnız gözlenen teklif sayısı, ürün sayısı, fiyat dağılımı."""
    ts = _teklifler(s, mod)
    fiy = pt._son_fiyatlar(s, [t.id for t in ts])
    kat: dict[str, list] = defaultdict(list)
    marka: dict[str, list] = defaultdict(list)
    marka_kat: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for t in ts:
        f = fiy.get(t.id)
        fiyat = f.fiyat if f else None
        yol = list(t.kategori_yolu or [])
        for seviye in range(1, len(yol) + 1):                # her üst kategori kendi alt kategorilerini kapsar
            kat[" > ".join(yol[:seviye])].append((t, fiyat))
        if t.marka:
            marka[t.marka].append((t, fiyat))
            if yol:
                marka_kat[t.marka][yol[-1]] += 1

    def ozet(satir):
        fiyatlar = [p for _, p in satir if p is not None]
        return {"teklif": len(satir), "urun": len({_urun_id(t) for t, _ in satir}), "fiyatli": len(fiyatlar),
                "medyan_fiyat": round(statistics.median(fiyatlar), 2) if fiyatlar else None,
                "en_dusuk": min(fiyatlar) if fiyatlar else None, "en_yuksek": max(fiyatlar) if fiyatlar else None}
    kategoriler = [{"yol": y, "seviye": y.count(">") + 1, **ozet(v)} for y, v in sorted(kat.items())]
    markalar = [{"marka": m, **ozet(v), "kategoriler": sorted(marka_kat[m], key=lambda c: -marka_kat[m][c])[:5]} for m, v in
                sorted(marka.items(), key=lambda kv: -len(kv[1]))]
    toplam = max(1, len(ts))
    for m in markalar:
        m["teklif_payi_yuzde"] = round(m["teklif"] / toplam * 100, 1)          # gözlenen tekliflerdeki pay; pazar/satış payı DEĞİL
    return {"teklif_sayisi": len(ts), "kategoriler": kategoriler, "markalar": markalar, "mod": mod,
            "not": "Paylar yalnız gözlenen tekliflerin dağılımıdır; satış, ciro veya pazar payı anlamına gelmez."}


def fiyat_degisimleri(s: Session, mod: str = "gercek", gun: int = 30, simdi: dt.datetime | None = None, limit: int = 100) -> dict:
    """Fiyat geçmişinden son iki farklı fiyat gözlemi arasındaki değişim (yeterli gözlem yoksa listelenmez; geçmiş uydurulmaz)."""
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    esik = simdi - dt.timedelta(days=gun)
    fiyat = PazarFiyatGecmisi
    onceki = func.lag(fiyat.fiyat).over(partition_by=fiyat.teklif_id, order_by=(fiyat.zaman, fiyat.id))
    gecmis = select(fiyat.teklif_id, fiyat.id, fiyat.zaman, fiyat.fiyat, onceki.label("onceki")).where(
        fiyat.fiyat > 0, fiyat.zaman <= simdi).subquery()
    sira = func.row_number().over(partition_by=gecmis.c.teklif_id, order_by=(gecmis.c.zaman.desc(), gecmis.c.id.desc()))
    degisen = select(gecmis, sira.label("sira")).where(gecmis.c.zaman >= esik, gecmis.c.fiyat != gecmis.c.onceki).subquery()
    sorgu = select(PazarTeklifi, degisen.c.zaman, degisen.c.onceki, degisen.c.fiyat).join(
        degisen, degisen.c.teklif_id == PazarTeklifi.id).where(
        degisen.c.sira == 1, PazarTeklifi.aktif.is_(True), PazarTeklifi.platform == "trendyol")
    sonuc = []
    for t, zaman, eski, yeni in s.execute(sorgu):
        if not _modda(t, mod):
            continue
        z = pt._utc(zaman)
        fark = round(yeni - eski, 2)
        sonuc.append({"teklif_id": t.id, "urun_id": _urun_id(t), "varyant_id": ((t.ozellikler or {}).get("__motor") or {}).get("varyant_id"), "ad": t.ad,
                      "marka": t.marka, "onceki": eski, "yeni": yeni, "fark_tl": fark, "fark_yuzde": round(fark / eski * 100, 1),
                      "yon": "artis" if fark > 0 else "dusus", "zaman": z.isoformat()})
    sonuc.sort(key=lambda r: -abs(r["fark_yuzde"]))
    return {"gun": gun, "degisim_sayisi": len(sonuc), "degisimler": sonuc[:limit], "mod": mod,
            "not": "Yalnız ardışık iki gözlem arasındaki fark; gözlem aralığı belirsizdir ve ara fiyatlar bilinmez."}


def icgoruler(s: Session, mod: str = "gercek", simdi: dt.datetime | None = None) -> list[dict]:
    """Deterministik içgörü kartları (LLM yok): yalnız gözlenen tekliflerden hesaplanır, her kartta kaynak ve belirsizlik notu bulunur."""
    ts = _teklifler(s, mod)
    if not ts:
        return []
    fiy = pt._son_fiyatlar(s, [t.id for t in ts])
    varyantli: dict[str, list[PazarTeklifi]] = defaultdict(list)
    for t in ts:
        varyantli[_urun_id(t)].append(t)
    kartlar = []
    cok_v = [(p, v) for p, v in varyantli.items() if len(v) > 1]
    if cok_v:
        kartlar.append({"anahtar": "varyant", "baslik": "Çok varyantlı ürünler", "sonuc": f"{len(cok_v)} üründe birden çok varyant gözlendi; varyantlar ayrı fiyatlanır ve birleştirilmedi.",
                        "belirsizlik": "Varyantlar arası fiyat farkı ambalaj/ölçü farkından kaynaklanabilir.", "kaynak": "market_offers"})
    farkli = []
    for t in ts:
        f = fiy.get(t.id)
        sat = [o["fiyat"] for o in pt._teklif_sozlugu(t, f)["satici_teklifleri"] if o.get("fiyat") is not None]
        if len(sat) > 1 and min(sat) > 0:
            farkli.append((round((max(sat) - min(sat)) / min(sat) * 100, 1), t))
    if farkli:
        yuzde, t = max(farkli, key=lambda x: x[0])
        kartlar.append({"anahtar": "satici", "baslik": "Satıcılar arası fiyat farkı", "sonuc": f"{len(farkli)} teklifte birden çok satıcı var; en büyük fark %{yuzde} ({t.ad}).",
                        "belirsizlik": "Satıcı puanı, kargo ve stok farkı hesaba katılmadı.", "kaynak": "satici_teklifleri"})
    d = fiyat_degisimleri(s, mod, gun=3650, simdi=simdi)
    if d["degisim_sayisi"]:
        e = d["degisimler"][0]
        kartlar.append({"anahtar": "degisim", "baslik": "Fiyat değişimleri", "sonuc": f"{d['degisim_sayisi']} teklifte fiyat değişti; en büyüğü %{e['fark_yuzde']} ({e['ad']}).",
                        "belirsizlik": "Gözlem aralığı belirsiz; ara fiyatlar bilinmiyor.", "kaynak": "market_offer_prices"})
    eksik = sum(1 for t in ts if (fiy.get(t.id) is None or fiy[t.id].fiyat is None))
    if eksik:
        kartlar.append({"anahtar": "kalite", "baslik": "Fiyatı bilinmeyen teklifler", "sonuc": f"{eksik}/{len(ts)} teklifte ürün düzeyi fiyat yok (çok satıcılı veya para birimi uyumsuz).",
                        "belirsizlik": "Satıcı fiyatları ayrı listede olabilir; eksik değer tahmin edilmedi.", "kaynak": "market_offer_prices"})
    return kartlar
