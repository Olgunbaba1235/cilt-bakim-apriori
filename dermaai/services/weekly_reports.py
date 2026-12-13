"""Generate idempotent, opt-in XLSX reports for the customer's in-app inbox."""
import datetime as dt

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..db.models import HaftalikRapor, HaftalikRaporAyari, Organizasyon, simdi
from ..db.session import oturum, tenant_bagla
from ..reports import builder
from . import analysis, dataset, plans, sales_actions


def hafta(kapanis: dt.datetime) -> dt.date:
    gun = kapanis.astimezone(dt.timezone.utc).date()
    return gun - dt.timedelta(days=gun.weekday())


def rapor_kilidi(s: Session, oid: int):
    if s.get_bind().dialect.name == "postgresql":
        s.execute(text("SELECT pg_advisory_xact_lock(74901, :oid)"), {"oid": oid})


def _aksiyon(s: Session, oid: int):
    """Plan satıcı API özelliğini içeriyorsa kuruluşun KENDİ verisinden aksiyon raporu; aksi halde None. Hata raporu engellemez."""
    try:
        from . import aksiyon_yonetimi
        r = sales_actions.haftalik_aksiyon(s, oid)
        return aksiyon_yonetimi.filtrele(r, aksiyon_yonetimi.kayitlar(s, oid)) if r else r   # ertelenen/reddedilen öneri raporda tekrarlanmaz
    except Exception:  # plan yetkisi yok (402) veya veri hatası
        return None


def aksiyon_sayfasi(s: Session, oid: int):
    r = _aksiyon(s, oid)
    return builder.aksiyon_tablosu(r) if r else None


def _guncel(r: dict, now: dt.datetime, gun: int = 10) -> bool:
    try:
        return (now.date() - dt.date.fromisoformat(r["donem"]["bitis"])).days <= gun
    except Exception:
        return False


def hazirla(s: Session, oid: int, *, mod: str = "gercek", now: dt.datetime | None = None) -> bool:
    """Katalog taraması varsa pazar raporu (+ aksiyon sayfası). Katalog yoksa/eskiyse ama güncel SATICI verisi varsa satıcı raporu üretilir:
    yalnız kendi satıcı hesabını bağlayan marka da haftalık raporunu alır. İkisi de yoksa rapor üretilmez."""
    now = now or simdi()
    donem = hafta(now)
    tenant_bagla(s, oid)
    rapor_kilidi(s, oid)
    org = s.get(Organizasyon, oid)
    ayar = s.get(HaftalikRaporAyari, oid)
    if not org or not ayar or not ayar.etkin or not plans.etkin_plan_kodu(org) or s.get(HaftalikRapor, (oid, donem)):
        return False
    aksiyon = _aksiyon(s, oid)
    govde = None
    tarama = dataset.aktif_tarama(s, mod)
    if tarama is not None and now - dt.timedelta(days=7) <= plans._tz(tarama.baslangic) <= now:
        df = analysis.veri(s, organizasyon_id=oid, mod=mod)
        if not df.empty and len(df) <= 20000:
            govde = analysis.rapor(s, df, "xlsx", f"Haftalık yönetici raporu · {donem}", oid, mod, aksiyonlar=builder.aksiyon_tablosu(aksiyon) if aksiyon else None)
    if govde is None and aksiyon is not None and aksiyon.get("yeterli") and _guncel(aksiyon, now):
        govde = builder.satici_raporu(org.ad, aksiyon)
    if govde is None or len(govde) > 8 * 1024 * 1024:
        return False
    s.add(HaftalikRapor(organizasyon_id=oid, hafta=donem, govde=govde))
    return True


def dagit() -> int:
    with oturum() as s:
        ids = list(s.scalars(select(Organizasyon.id).order_by(Organizasyon.id)))
    toplam = 0
    for oid in ids:
        with oturum() as s:
            toplam += hazirla(s, oid)
    return toplam
