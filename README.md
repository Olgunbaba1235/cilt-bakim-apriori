# ◆ DermaAI: Beauty & Skincare Market Intelligence Platform

Kozmetik markaları, distribütörler ve e-ticaret satıcıları için Trendyol güzellik ve kişisel bakım pazarı istihbaratı. Platform; fiyat, rakip, kategori ve ürün fırsatlarını, ayrıca bağlı satıcı hesabının **gerçek satış** verisini yüz, göz çevresi, dudak, vücut, güneş, el, ayak, banyo, duş, bakım yağları ve bakım setleri bölgelerinde analiz eder.

> **Veri ilkeleri**
> - Kaynaklar: Trendyol satıcı API'si (müşterinin kendi yetkili verisi), lisanslı CSV dosyaları ve izin verilmiş Trendyol kamu sayfaları. Sentetik, rastgele ya da sahte "canlı" veri kullanılmaz.
> - Kamu toplayıcı **varsayılan olarak kapalıdır**. Açıldığında robots.txt'yi her taramada denetler; erişim engellenirse durur.
> - **İlgi göstergesi ≠ satış ≠ tahmin.** Değerlendirme ve favori sayıları ilgi göstergesidir. Gerçek satış yalnız bağlı satıcı hesabından gelir. Skorlar ve model çıktıları sezgisel ya da tahmindir.
> - Apriori sonuçları kamu verisinde **ürün özelliği birlikteliğidir**, müşteri sepeti değildir.
> - Eski 864 ürünlük tarama **karantinadadır**: silinmedi, ticari analizlerde kullanılmaz, yalnız "Demo veri" modunda etiketli gösterilir.

## Ürün

| Bölüm | İçerik |
|---|---|
| Pazar özeti | Bölge özeti, fırsat skoru en yüksek alt kategoriler |
| Rakip analizi | Değerlendirme payı, rakip karşılaştırma, ortak kategorilerde fiyat konumu |
| Ürün ve fiyat takibi | Arama, takip listesi, fiyat alarmı, fiyat değişimleri, fiyat anomalileri |
| Satış analitiği | Bağlı Trendyol satıcı hesabının gerçek ciro, adet ve sipariş verisi |
| AI danışmanı | Kanıtlı içgörüler (ilgi / satış / skor ayrımıyla), isteğe bağlı dil modeli yorumu, model ayrıntıları |
| Raporlar | Excel ve PDF rapor, takip listesi |
| Hesap ayarları | Abonelik, kullanıcılar ve roller, veri kaynakları ile tarama kalitesi, AI kullanımı (token ve maliyet) |

Paketler: **Starter**, **Professional** ve **Enterprise**. Limitler backend'de uygulanır. Ücretli plan yalnız onaylanmış ödemeyle etkinleşir (bkz. [FIYATLANDIRMA.md](docs/FIYATLANDIRMA.md)).

## Mimari

```
providers / collectors → processing → db (SQLAlchemy + Alembic) → ml / analytics → viz / reports → services → api (FastAPI) / ui (Streamlit)
```

Ayrıntılar: [MIMARI.md](docs/MIMARI.md) · Geliştirme: [KURULUM.md](docs/KURULUM.md) · Üretim: [DEPLOYMENT.md](docs/DEPLOYMENT.md) · Denetim ve riskler: [DENETIM.md](docs/DENETIM.md) · Git geçmişi temizlik planı: [GIT_GECMISI_TEMIZLIK.md](docs/GIT_GECMISI_TEMIZLIK.md)

## Hızlı başlangıç

```bash
cp .env.example .env        # Gizli anahtarları ve iki ayrı PostgreSQL servis adresini doldurun
docker compose up -d --wait db
# İlk kurulumda docs/DEPLOYMENT.md adımlarına göre dermaai_api ve dermaai_worker rollerini hazırlayın
docker compose up -d --build
# Arayüz :8501 · API :8000/docs · Landing :8080 (LANDING_PORT ile değişir); yalnız 127.0.0.1'de dinler
```

## Güvenlik özeti

JWT ve rol tabanlı yetkilendirme · organizasyon bazında veri izolasyonu (otomatik testlerle) · ücretli plan yalnız ödeme onayıyla · imzalı ödeme webhook'u · hız sınırı · maskelenmiş JSON loglar (parola, jeton, API anahtarı, e-posta, telefon yazılmaz) · Fernet ile şifrelenmiş satıcı API anahtarları · istek kimliği.

DermaAI, Trendyol'un resmî bir ürünü değildir ve Trendyol ile bağlantılı değildir.
