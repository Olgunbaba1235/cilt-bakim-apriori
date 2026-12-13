"""SQLAlchemy 2.0 modelleri. PostgreSQL (üretim) ve SQLite (geliştirme/test) ile uyumludur."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (JSON, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Text,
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
class EkipDaveti(Base):
    __tablename__ = "team_invites"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    eposta: Mapped[str] = mapped_column(String(254))
    rol: Mapped[str] = mapped_column(String(16))
    bitis: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    kullanildi: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class DestekKaydi(Base):
    __tablename__ = "support_tickets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    konu: Mapped[str] = mapped_column(String(120))
    mesaj: Mapped[str] = mapped_column(Text)
    durum: Mapped[str] = mapped_column(String(20), default="acik")
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class HaftalikRaporAyari(Base):
    __tablename__ = "weekly_report_settings"
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    etkin: Mapped[bool] = mapped_column(Boolean, default=False)


class HaftalikRapor(Base):
    __tablename__ = "weekly_reports"
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True)
    hafta: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    govde: Mapped[bytes] = mapped_column(LargeBinary)


class KimlikOturumu(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    kullanici_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    bitis: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    iptal: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    nesil: Mapped[int] = mapped_column(Integer, default=0)


class TotpFaktoru(Base):
    __tablename__ = "auth_totp"
    kullanici_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    sifreli_anahtar: Mapped[str] = mapped_column(Text)
    bekleme_bitis: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    etkin: Mapped[bool] = mapped_column(Boolean, default=False)
    son_adim: Mapped[int | None] = mapped_column(BigInteger)


class KurtarmaKodu(Base):
    __tablename__ = "auth_recovery_codes"
    kullanici_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    ozet: Mapped[str] = mapped_column(String(64), primary_key=True)


class GuvenlikOlayi(Base):
    __tablename__ = "security_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(Integer, index=True)
    kullanici_id: Mapped[int] = mapped_column(Integer)
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    olay: Mapped[str] = mapped_column(String(45))
    istek: Mapped[str | None] = mapped_column(String(64))


class VeriTalebi(Base):
    __tablename__ = "privacy_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    kullanici_id: Mapped[int] = mapped_column(Integer)
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    durum: Mapped[str] = mapped_column(String(20), default="incelemede")


# Kuruluşa özel (kiracı) tarama kayıtları: başka kuruluşlara ASLA listelenmez/gösterilmez/silme dışı bırakılmaz
SATICI_TARAMA_KAYNAKLARI = ("trendyol_seller_api", "seller_file")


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
    aktarim_anahtari: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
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
    urun_bilgisi: Mapped[dict | None] = mapped_column(JSON, nullable=True)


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
    indirim: Mapped[float | None] = mapped_column(Float)


class SaticiUrunAnlik(Base):
    """Satıcının KENDİ onaylı ürün kataloğunun senkron anındaki fiyatı (tarihsel fiyat analizi için)."""
    __tablename__ = "seller_product_snapshots"
    __table_args__ = (UniqueConstraint("tarama_id", "barkod", name="uq_seller_product_scan"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    tarama_id: Mapped[int] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"))
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    barkod: Mapped[str] = mapped_column(String(64))
    urun_icerik_id: Mapped[int | None] = mapped_column(BigInteger)
    stok_kodu: Mapped[str | None] = mapped_column(String(100))
    urun_adi: Mapped[str | None] = mapped_column(String(600))
    marka: Mapped[str | None] = mapped_column(String(200))
    kategori: Mapped[str | None] = mapped_column(String(200))
    satis_fiyati: Mapped[float | None] = mapped_column(Float)
    liste_fiyati: Mapped[float | None] = mapped_column(Float)
    satista: Mapped[bool | None] = mapped_column(Boolean)


class SaticiMaliyeti(Base):
    """Satıcının KENDİ girdiği SKU maliyeti ve stoğu (kârlılık hesabı için). Tahmin/varsayım saklanmaz."""
    __tablename__ = "seller_costs"
    __table_args__ = (UniqueConstraint("organizasyon_id", "barkod", name="uq_seller_cost"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    barkod: Mapped[str] = mapped_column(String(64))
    maliyet: Mapped[float] = mapped_column(Float)
    komisyon: Mapped[float | None] = mapped_column(Float)
    kargo: Mapped[float | None] = mapped_column(Float)
    kdv: Mapped[float | None] = mapped_column(Float)
    stok: Mapped[int | None] = mapped_column(Integer)
    guncelleme: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi, onupdate=simdi)


class SaticiHarcamasi(Base):
    """Satıcının KENDİ girdiği SKU reklam/kampanya harcaması (TL, KDV hariç) ve tarih aralığı."""
    __tablename__ = "seller_ad_spend"
    __table_args__ = (UniqueConstraint("organizasyon_id", "barkod", "tur", "bas", "bit", name="uq_seller_spend"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    barkod: Mapped[str] = mapped_column(String(64))
    tur: Mapped[str] = mapped_column(String(12))      # reklam | kampanya
    bas: Mapped[dt.date] = mapped_column(Date)
    bit: Mapped[dt.date] = mapped_column(Date)
    harcama: Mapped[float] = mapped_column(Float)
    guncelleme: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi, onupdate=simdi)


class AksiyonKaydi(Base):
    """Satıcının bir aksiyon önerisi üzerindeki kararı (tenant verisi). Öneri anahtarı `tur:barkod`; kuruluş başına tek kayıt (idempotent)."""
    __tablename__ = "seller_actions"
    __table_args__ = (UniqueConstraint("organizasyon_id", "anahtar", name="uq_seller_action"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    anahtar: Mapped[str] = mapped_column(String(120))
    tur: Mapped[str] = mapped_column(String(24))
    barkod: Mapped[str] = mapped_column(String(64))
    baslik: Mapped[str] = mapped_column(String(200))
    durum: Mapped[str] = mapped_column(String(14))      # inceleniyor | tamamlandi | ertelendi | reddedildi (acik = kayıt yok)
    oncelik: Mapped[str | None] = mapped_column(String(8))
    not_metni: Mapped[str | None] = mapped_column(Text)
    ertele_bitis: Mapped[dt.date | None] = mapped_column(Date)
    uygulama_tarihi: Mapped[dt.date | None] = mapped_column(Date)
    tahmini_etki_tl: Mapped[float | None] = mapped_column(Float)     # karar anındaki HAFTALIK tahmin/varsayım (motor üretir)
    etki_turu: Mapped[str | None] = mapped_column(String(16))
    sonuc: Mapped[dict | None] = mapped_column(JSON)                 # önce/sonra gözlemi (nedensel iddia değil)
    versiyon: Mapped[int] = mapped_column(Integer, default=1)
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    guncelleme: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi, onupdate=simdi)


class AksiyonOlayi(Base):
    """Aksiyon kararlarının eklemeli geçmişi (güncellenmez/silinmez; kuruluş silinince düşer)."""
    __tablename__ = "seller_action_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    kayit_id: Mapped[int] = mapped_column(ForeignKey("seller_actions.id", ondelete="CASCADE"), index=True)
    kullanici_id: Mapped[int | None] = mapped_column(Integer)
    olay: Mapped[str] = mapped_column(String(16))       # durum | not | oncelik | sonuc
    ayrinti: Mapped[dict | None] = mapped_column(JSON)
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class PazarApiEslesmesi(Base):
    """Kuruluşun SKU'su ile pazar API ürünü eşleşmesi (tenant verisi). Olası eşleşme onaylanmadan öneride kullanılmaz."""
    __tablename__ = "market_api_matches"
    __table_args__ = (UniqueConstraint("organizasyon_id", "barkod", "kaynak", "urun_anahtari", name="uq_market_match"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizasyon_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    barkod: Mapped[str] = mapped_column(String(64))
    kaynak: Mapped[str] = mapped_column(String(32))
    urun_anahtari: Mapped[str] = mapped_column(String(80))
    guven: Mapped[float] = mapped_column(Float)
    tur: Mapped[str] = mapped_column(String(8))       # kesin | olasi | elle
    onayli: Mapped[bool] = mapped_column(Boolean, default=False)
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class PazarApiHedefi(Base):
    """Ücretli/üçüncü taraf pazar API'sinden izlenen ürün (platform düzeyi, tenant verisi değildir)."""
    __tablename__ = "market_api_targets"
    __table_args__ = (UniqueConstraint("kaynak", "urun_anahtari", name="uq_market_target"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kaynak: Mapped[str] = mapped_column(String(32))
    urun_anahtari: Mapped[str] = mapped_column(String(80))
    url: Mapped[str | None] = mapped_column(String(600))
    oncelik: Mapped[float] = mapped_column(Float, default=1.0)
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)
    son_cekim: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    son_degisim: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    degisim_sayisi_30g: Mapped[int] = mapped_column(Integer, default=0)
    ardisik_degismeyen: Mapped[int] = mapped_column(Integer, default=0)
    hata_sayisi: Mapped[int] = mapped_column(Integer, default=0)
    sonraki_deneme: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class PazarApiGozlemi(Base):
    """Sağlayıcıdan alınmış tarihsel gözlem. Ham yanıt saklanmaz; yalnız SHA-256 özeti ve kaynak izi tutulur."""
    __tablename__ = "market_api_observations"
    __table_args__ = (Index("ix_market_obs_key_time", "kaynak", "urun_anahtari", "zaman"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kaynak: Mapped[str] = mapped_column(String(32))
    urun_anahtari: Mapped[str] = mapped_column(String(80))
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    fiyat: Mapped[float] = mapped_column(Float)
    ad: Mapped[str | None] = mapped_column(String(600))
    marka: Mapped[str | None] = mapped_column(String(200))
    kategori: Mapped[str | None] = mapped_column(String(300))
    satici: Mapped[str | None] = mapped_column(String(200))
    stokta: Mapped[bool | None] = mapped_column(Boolean)
    puan: Mapped[float | None] = mapped_column(Float)
    degerlendirme_sayisi: Mapped[int | None] = mapped_column(Integer)
    kampanyalar: Mapped[list | None] = mapped_column(JSON)
    istek_kimligi: Mapped[str] = mapped_column(String(80))
    ham_ozet: Mapped[str | None] = mapped_column(String(64))
    kalite: Mapped[str] = mapped_column(String(12), default="ok")   # ok | supheli


class PazarApiKrediDefteri(Base):
    """Her API isteğinin kredi harcaması. İstek yapılmadan ÖNCE yazılır; başarısız istek de harcama sayılır."""
    __tablename__ = "market_api_credit_ledger"
    __table_args__ = (Index("ix_market_ledger_time", "kaynak", "zaman"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kaynak: Mapped[str] = mapped_column(String(32))
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    kredi: Mapped[int] = mapped_column(Integer)
    urun_anahtari: Mapped[str | None] = mapped_column(String(80))
    durum: Mapped[str] = mapped_column(String(12), default="beklemede")   # beklemede | ok | hata


class PazarUrunu(Base):
    """Platformlardan bağımsız kanonik ürün (eşleştirme sonucu). Platform düzeyi; tenant verisi değildir."""
    __tablename__ = "market_products"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ad: Mapped[str] = mapped_column(String(600))
    marka: Mapped[str | None] = mapped_column(String(200))
    barkod: Mapped[str | None] = mapped_column(String(14), index=True)
    miktar_metni: Mapped[str | None] = mapped_column(String(60))
    kategori_yolu: Mapped[list | None] = mapped_column(JSON)
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class PazarTeklifi(Base):
    """Bir platformdaki ürün sayfası/teklifi (ürün tablosundan AYRI). Eşleşme alanları kanonik ürüne bağlar; onaylı/reddedilmiş karar korunur."""
    __tablename__ = "market_offers"
    __table_args__ = (UniqueConstraint("platform", "platform_urun_id", name="uq_market_offer"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(24), index=True)
    platform_urun_id: Mapped[str] = mapped_column(String(80))
    url: Mapped[str] = mapped_column(String(600))
    urun_id: Mapped[int | None] = mapped_column(ForeignKey("market_products.id", ondelete="SET NULL"), index=True)
    eslesme_guveni: Mapped[float | None] = mapped_column(Float)
    eslesme_yontemi: Mapped[str | None] = mapped_column(String(12))
    eslesme_durumu: Mapped[str] = mapped_column(String(14), default="yok")      # yok | otomatik | onay_bekler | onaylandi | reddedildi
    eslesme_gerekce: Mapped[list | None] = mapped_column(JSON)
    ad: Mapped[str | None] = mapped_column(String(600))
    marka: Mapped[str | None] = mapped_column(String(200))
    barkod: Mapped[str | None] = mapped_column(String(14))
    miktar_metni: Mapped[str | None] = mapped_column(String(60))
    kategori_yolu: Mapped[list | None] = mapped_column(JSON)
    ozellikler: Mapped[dict | None] = mapped_column(JSON)
    inci: Mapped[str | None] = mapped_column(Text)
    satici_adi: Mapped[str | None] = mapped_column(String(200))
    satici_puani: Mapped[float | None] = mapped_column(Float)
    kalite: Mapped[float] = mapped_column(Float, default=0.0)
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)
    ilk_gorulme: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    son_gorulme: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    son_basarili_guncelleme: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))


class PazarFiyatGecmisi(Base):
    """Tarihsel fiyat/stok/puan kaydı. Yalnız değer DEĞİŞTİĞİNDE yeni satır yazılır (tekrar kayıt önlenir); son görülme teklifte tutulur."""
    __tablename__ = "market_offer_prices"
    __table_args__ = (Index("ix_market_offer_prices", "teklif_id", "zaman"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teklif_id: Mapped[int] = mapped_column(ForeignKey("market_offers.id", ondelete="CASCADE"))
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    fiyat: Mapped[float | None] = mapped_column(Float)
    onceki_fiyat: Mapped[float | None] = mapped_column(Float)
    indirim_orani: Mapped[float | None] = mapped_column(Float)
    stok_durumu: Mapped[str | None] = mapped_column(String(10))
    puan: Mapped[float | None] = mapped_column(Float)
    degerlendirme_sayisi: Mapped[int | None] = mapped_column(Integer)
    kalite: Mapped[float] = mapped_column(Float, default=0.0)
    kaynak_ozet: Mapped[str | None] = mapped_column(String(64))


class PazarKaynakDurumu(Base):
    """Kaynak bazlı durdurma anahtarı ve son başarılı güncelleme. Durdurulan kaynak elle açılana kadar istek atmaz."""
    __tablename__ = "market_source_state"
    kaynak: Mapped[str] = mapped_column(String(24), primary_key=True)
    durduruldu: Mapped[bool] = mapped_column(Boolean, default=False)
    neden: Mapped[str | None] = mapped_column(String(300))
    ardisik_hata: Mapped[int] = mapped_column(Integer, default=0)
    son_basarili: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    guncelleme: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class PazarKategorisi(Base):
    """Toplanacak kategori (elle eklenir ya da keşfedilir). Yeni kategori = yeni satır; kod değişmez. Platform düzeyi."""
    __tablename__ = "market_scrape_categories"
    __table_args__ = (UniqueConstraint("platform", "yol", name="uq_market_scrape_category"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(24))
    yol: Mapped[str] = mapped_column(String(300))
    ad: Mapped[str] = mapped_column(String(200))
    grup: Mapped[str | None] = mapped_column(String(40))
    kaynak: Mapped[str] = mapped_column(String(8), default="elle")      # elle | kesif
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)
    son_tarama: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    olusturma: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class PazarTurKaydi(Base):
    """Toplama turu kaydı (platform düzeyi, kişisel veri yok). Yalnız fiilen çalışan veya engelle durmuş turlar yazılır; izin yoksa tur yazılmaz."""
    __tablename__ = "market_scrape_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(24), index=True)
    baslangic: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)
    bitis: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    durum: Mapped[str] = mapped_column(String(12))                      # tamamlandi | durduruldu
    yeni_urun: Mapped[int] = mapped_column(Integer, default=0)
    guncellenen: Mapped[int] = mapped_column(Integer, default=0)
    hata_sayisi: Mapped[int] = mapped_column(Integer, default=0)
    istek: Mapped[int] = mapped_column(Integer, default=0)
    onbellek_isabeti: Mapped[int] = mapped_column(Integer, default=0)
    kalite_ortalama: Mapped[float | None] = mapped_column(Float)
    neden: Mapped[str | None] = mapped_column(String(300))
    hatalar: Mapped[list | None] = mapped_column(JSON)                  # [{url, neden}] en çok 20


class PazarAktarimKaydi(Base):
    """Bağımsız Trendyol motoru çıktısının içe aktarım defteri (platform düzeyi, kişisel veri yok). Aynı (kaynak, tur, dosya özeti) iki kez işlenmez."""
    __tablename__ = "market_import_batches"
    __table_args__ = (UniqueConstraint("platform", "kaynak_etiketi", "tur_id", "dosya_ozeti", name="uq_market_import_batch"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(24), index=True)
    kaynak_etiketi: Mapped[str] = mapped_column(String(24))              # synthetic | authorized_live
    tur_id: Mapped[str] = mapped_column(String(64))
    dosya_ozeti: Mapped[str] = mapped_column(String(64))
    sema_surumu: Mapped[int] = mapped_column(Integer)
    izin_referansi: Mapped[str | None] = mapped_column(String(120))
    zaman: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)
    satir: Mapped[int] = mapped_column(Integer, default=0)
    yeni_teklif: Mapped[int] = mapped_column(Integer, default=0)
    guncellenen: Mapped[int] = mapped_column(Integer, default=0)
    yeni_fiyat_satiri: Mapped[int] = mapped_column(Integer, default=0)
    degismeyen: Mapped[int] = mapped_column(Integer, default=0)
    eski_atlanan: Mapped[int] = mapped_column(Integer, default=0)
    kalite_ortalama: Mapped[float | None] = mapped_column(Float)
    inceleme: Mapped[list | None] = mapped_column(JSON)                 # [{anahtar, neden}] en çok 50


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
