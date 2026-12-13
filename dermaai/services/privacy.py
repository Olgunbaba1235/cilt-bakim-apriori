"""Privileged privacy operations for a reviewed request and a separate maintenance connection."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..db.models import GuvenlikOlayi, KimlikOturumu, Organizasyon, SATICI_TARAMA_KAYNAKLARI, Tarama, VeriTalebi, simdi


def kurulus_sil(s: Session, talep_id: int, organizasyon_id: int):
    org = s.scalar(select(Organizasyon).where(Organizasyon.id == organizasyon_id).with_for_update())
    talep = s.scalar(select(VeriTalebi).where(VeriTalebi.id == talep_id,
                     VeriTalebi.organizasyon_id == organizasyon_id, VeriTalebi.durum == "incelemede").with_for_update())
    if org is None or talep is None:
        raise ValueError("İnceleme bekleyen kuruluş talebi bulunamadı.")
    s.execute(delete(Organizasyon.__table__).where(Organizasyon.id == org.id))
    s.execute(delete(Tarama).where(Tarama.kaynak.in_(SATICI_TARAMA_KAYNAKLARI),
                                   Tarama.parametreler["organizasyon_id"].as_integer() == organizasyon_id))
    # Retain a minimal marker under the same bounded retention policy as other security events.
    s.add(GuvenlikOlayi(organizasyon_id=organizasyon_id, kullanici_id=0, olay="kurulus_silindi"))


def saklama_uygula(s: Session, denetim_esigi):
    if denetim_esigi.tzinfo is None or denetim_esigi >= simdi():
        raise ValueError("Denetim eşiği geçmişte ve saat dilimli olmalı.")
    oturum = s.execute(delete(KimlikOturumu).where(KimlikOturumu.bitis <= simdi())).rowcount
    olay = s.execute(delete(GuvenlikOlayi).where(GuvenlikOlayi.zaman < denetim_esigi)).rowcount
    return {"oturum": oturum, "olay": olay}
