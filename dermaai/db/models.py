"""SQLAlchemy 2.0 modelleri. PostgreSQL (üretim) ve SQLite (geliştirme/test) ile uyumludur."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def simdi() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------- kullanıcı & abonelik
class Organizasyon(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ad: Mapped[str] = mapped_column(String(200))
    plan_kodu: Mapped[str] = mapped_column(String(32), default="baslangic")
    abonelik_durumu: Mapped[str] = mapped_column(String(16), default="deneme")  # deneme|aktif|iptal
    abonelik_bitis: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    kullanicilar: Mapped[list["Kullanici"]] = relationship(back_populates="organizasyon")


class Kullanici(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    eposta: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    sifre_ozeti: Mapped[str] = mapped_column(String(255))
    ad_soyad: Mapped[str | None] = mapped_column(String(200))
    rol: Mapped[str] = mapped_column(String(16), default="analist")  # sahip|yonetici|analist|izleyici
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    organizasyon: Mapped[Organizasyon] = relationship(back_populates="kullanicilar")


# ---------------------------------------------------------------- tarama & ham veri
class Tarama(Base):
    __tablename__ = "scans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kaynak: Mapped[str] = mapped_column(String(40), index=True)  # trendyol_public|trendyol_seller_api|legacy_browser_import
    baslangic: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    bitis: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    durum: Mapped[str] = mapped_column(String(16))  # running|success|partial|failed|blocked
    robots_uyumlu: Mapped[bool] = mapped_column(Boolean)
    planlanan_sayfa: Mapped[int] = mapped_column(Integer, default=0)
    basarili_sayfa: Mapped[int] = mapped_column(Integer, default=0)
    kapsama: Mapped[float] = mapped_column(Float, default=0.0)
    kayit_sayisi: Mapped[int] = mapped_column(Integer, default=0)
    tekil_urun: Mapped[int] = mapped_column(Integer, default=0)
    terfi: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    # Karantina: veri silinmez ama ticari analizlerde kullanılmaz; yalnız açıkça "Demo" modunda gösterilir.
    karantina: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", index=True)
    terfi_gerekceleri: Mapped[list | None] = mapped_column(JSON)
    kalite: Mapped[dict | None] = mapped_column(JSON)
    parametreler: Mapped[dict | None] = mapped_column(JSON)
    ham_dosya: Mapped[str | None] = mapped_column(String(500))
    ham_sha256: Mapped[str | None] = mapped_column(String(64))
    notlar: Mapped[str | None] = mapped_column(Text)
    hatalar: Mapped[list["TaramaHatasiKaydi"]] = relationship(back_populates="tarama", cascade="all, delete-orphan")


class TaramaHatasiKaydi(Base):
    __tablename__ = "scan_errors"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tarama_id: Mapped[int] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"), index=True)
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    url: Mapped[str | None] = mapped_column(String(1000))
    asama: Mapped[str] = mapped_column(String(32))
    tur: Mapped[str] = mapped_column(String(64))
    mesaj: Mapped[str | None] = mapped_column(Text)
    tarama: Mapped[Tarama] = relationship(back_populates="hatalar")


# ---------------------------------------------------------------- ürün & anlık görüntü
class Urun(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)  # Trendyol contentId
    grup_id: Mapped[int | None] = mapped_column(BigInteger)
    ad: Mapped[str | None] = mapped_column(String(600))
    marka: Mapped[str | None] = mapped_column(String(200), index=True)
    marka_id: Mapped[int | None] = mapped_column(BigInteger)
    yaprak_kategori_id: Mapped[int | None] = mapped_column(Integer)
    yaprak_kategori: Mapped[str | None] = mapped_column(String(200), index=True)
    bolge: Mapped[str | None] = mapped_column(String(40), index=True)
    url: Mapped[str | None] = mapped_column(String(1000))
    birim_miktar: Mapped[float | None] = mapped_column(Float)
    birim: Mapped[str | None] = mapped_column(String(4))
    paket_adedi: Mapped[int | None] = mapped_column(Integer)
    icerikler: Mapped[list | None] = mapped_column(JSON)
    ilk_tarama_id: Mapped[int | None] = mapped_column(ForeignKey("scans.id"))
    son_tarama_id: Mapped[int | None] = mapped_column(ForeignKey("scans.id"))


class UrunAnlik(Base):
    __tablename__ = "product_snapshots"
    __table_args__ = (UniqueConstraint("tarama_id", "urun_id", name="uq_snapshot_scan_product"),
                      Index("ix_snapshot_product", "urun_id"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tarama_id: Mapped[int] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"), index=True)
    urun_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    nav_kategori_id: Mapped[int | None] = mapped_column(Integer)
    liste_sirasi: Mapped[int | None] = mapped_column(Integer)
    siralama: Mapped[str | None] = mapped_column(String(64))
    fiyat: Mapped[float | None] = mapped_column(Float)
    liste_fiyati: Mapped[float | None] = mapped_column(Float)
    indirim_orani: Mapped[float | None] = mapped_column(Float)
    puan: Mapped[float | None] = mapped_column(Float)
    puan_sayisi: Mapped[int | None] = mapped_column(Integer)
    favori_sayisi: Mapped[int | None] = mapped_column(BigInteger)
    siparis_rozeti_min: Mapped[int | None] = mapped_column(Integer)
    siparis_rozeti_metin: Mapped[str | None] = mapped_column(String(32))
    reklam: Mapped[bool] = mapped_column(Boolean, default=False)
    kampanyalar: Mapped[list | None] = mapped_column(JSON)
    ozellikler: Mapped[dict | None] = mapped_column(JSON)
    resmi_satici: Mapped[bool | None] = mapped_column(Boolean)
    kargo_bedava: Mapped[bool | None] = mapped_column(Boolean)
    satici_id: Mapped[int | None] = mapped_column(BigInteger)
    birim_fiyat_100: Mapped[float | None] = mapped_column(Float)


# ---------------------------------------------------------------- ticari özellikler
class TakipOgesi(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (UniqueConstraint("organizasyon_id", "tur", "referans", name="uq_watch"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    tur: Mapped[str] = mapped_column(String(16))  # urun|marka|kategori
    referans: Mapped[str] = mapped_column(String(300))
    etiket: Mapped[str | None] = mapped_column(String(300))
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class FiyatAlarmi(Base):
    __tablename__ = "price_alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    urun_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    kural: Mapped[str] = mapped_column(String(16))  # altina_duserse|yuzde_dusus|yuzde_artis
    esik: Mapped[float] = mapped_column(Float)
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class AlarmOlayi(Base):
    __tablename__ = "alert_events"
    __table_args__ = (UniqueConstraint("alarm_id", "tarama_id", name="uq_alert_scan"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alarm_id: Mapped[int] = mapped_column(ForeignKey("price_alerts.id", ondelete="CASCADE"), index=True)
    tarama_id: Mapped[int] = mapped_column(ForeignKey("scans.id"))
    onceki_fiyat: Mapped[float | None] = mapped_column(Float)
    yeni_fiyat: Mapped[float | None] = mapped_column(Float)
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    okundu: Mapped[bool] = mapped_column(Boolean, default=False)


class SaticiBaglantisi(Base):
    """Trendyol satıcı API bağlantısı. API anahtarı ve sırrı Fernet ile şifreli saklanır."""
    __tablename__ = "seller_connections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), unique=True)
    satici_id: Mapped[str] = mapped_column(String(32))
    api_anahtari_sifreli: Mapped[str] = mapped_column(Text)
    api_sirri_sifreli: Mapped[str] = mapped_column(Text)
    son_senkron: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class SaticiSiparisSatiri(Base):
    __tablename__ = "seller_order_lines"
    __table_args__ = (UniqueConstraint("organizasyon_id", "paket_id", "barkod", name="uq_seller_line"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    tarama_id: Mapped[int | None] = mapped_column(ForeignKey("scans.id"))
    siparis_no: Mapped[str] = mapped_column(String(64), index=True)
    paket_id: Mapped[str | None] = mapped_column(String(64))
    siparis_tarihi: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    durum: Mapped[str | None] = mapped_column(String(32))
    urun_icerik_id: Mapped[int | None] = mapped_column(BigInteger)
    barkod: Mapped[str | None] = mapped_column(String(64))
    urun_adi: Mapped[str | None] = mapped_column(String(600))
    adet: Mapped[int | None] = mapped_column(Integer)
    birim_fiyat: Mapped[float | None] = mapped_column(Float)
    satir_tutari: Mapped[float | None] = mapped_column(Float)


class DemoTalebi(Base):
    __tablename__ = "demo_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ad_soyad: Mapped[str] = mapped_column(String(200))
    sirket: Mapped[str | None] = mapped_column(String(200))
    eposta: Mapped[str] = mapped_column(String(254))
    mesaj: Mapped[str | None] = mapped_column(Text)
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


# ---------------------------------------------------------------- faturalandırma & LLM kullanımı
class OdemeTalebi(Base):
    """Sağlayıcıdan bağımsız ödeme/abonelik talebi. Plan YALNIZ 'odendi' durumuna geçince etkinleşir."""
    __tablename__ = "payment_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    plan_kodu: Mapped[str] = mapped_column(String(32))
    saglayici: Mapped[str] = mapped_column(String(32))
    durum: Mapped[str] = mapped_column(String(16), default="bekliyor")  # bekliyor|odendi|iptal|basarisiz
    dis_referans: Mapped[str | None] = mapped_column(String(128), unique=True)
    tutar: Mapped[float | None] = mapped_column(Float)
    para_birimi: Mapped[str] = mapped_column(String(3), default="TRY")
    donem_gun: Mapped[int] = mapped_column(Integer, default=30)
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    guncelleme: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    talep_eden_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class LlmKullanim(Base):
    __tablename__ = "llm_usage"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    kullanici_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi, index=True)
    model: Mapped[str] = mapped_column(String(64))
    giris_token: Mapped[int | None] = mapped_column(Integer)
    cikis_token: Mapped[int | None] = mapped_column(Integer)
    maliyet_usd: Mapped[float | None] = mapped_column(Float)
    sure_ms: Mapped[int | None] = mapped_column(Integer)
    durum: Mapped[str] = mapped_column(String(16))  # basarili|hata|reddedildi
    hata: Mapped[str | None] = mapped_column(String(300))
