# Pilot müşteri planı

Amaç: DermaAI'nın önerilerinin gerçek bir kozmetik satıcısında **doğru, anlaşılır ve eyleme dönüştürülebilir** olup olmadığını ölçmek. **Satış artışı veya kâr artışı vaat edilmez**; bunlar pilotun ölçeceği hipotezlerdir.

## Uygun pilot profili
Trendyol'da satış yapan, 20–500 aktif SKU'lu kozmetik/kişisel bakım markası; Trendyol API anahtarını üretebilen yetkili kişi; maliyet verisine erişen biri; (varsa) haftalık reklam harcama kaydı.

## Önkoşullar (BLOCKERS: B3, B11, B12, B13, B14)
Yazılı pilot sözleşmesi + KVKK aydınlatma, müşteri verisinin işlenmesine izin, pilot için üretim benzeri ortam (ana veritabanı göçü kullanıcı onayı gerektirir), tenant izolasyon doğrulaması.

## Müşteriden istenen veri
Trendyol API bağlantısı **zorunlu değildir**: aynı veriler CSV/Excel şablonlarıyla da alınır (Bugün ne yapmalı → Dosyadan veri aktar). İlk iki hafta bu yolla başlamak izin/yetki gecikmesini atlatır; ardından API'ye geçilip dosya verisiyle karşılaştırılır.

Hakediş (settlement) dosyası alınabilirse mutabakat çalıştırılır; **komisyon tabanı (KDV dahil/hariç) bu veriyle belirlenir** (PRODUCT_AUDIT açık nokta).
| Veri | Nasıl | Süre |
|---|---|---|
| Trendyol Satıcı ID/API Key/Secret | Hesap → Veri bağlantıları | 10 dk |
| Ürün maliyeti (+stok, komisyon, kargo, KDV) | "Bugün ne yapmalı" → Maliyet tablosu (yapıştır) | 1–2 saat |
| Haftalık reklam/kampanya harcaması (son 12–16 hafta) | Aynı sayfa, harcama formu | 1 saat |

## Takvim (öneri, 6 hafta)
1. Hf 0: kurulum, senkron, veri kalite karşılaştırması (sipariş sayısı panelle eşleşiyor mu).
2. Hf 1–2: önerileri yalnız gözlemle; müşteri her öneriyi "uygulandı / uygun değil / yanlış" işaretler (kâğıt veya tablo).
3. Hf 3–6: müşteri seçtiği önerileri uygular; haftalık rapor toplantısı.

## Başarı ölçütleri (önceden yazılı, sonradan değiştirilmez)
| Ölçüt | Nasıl ölçülür | Eşik (öneri) |
|---|---|---|
| Veri doğruluğu | DermaAI ciro/sipariş ↔ Trendyol paneli, 30 gün | Fark ≤ %2 |
| Maliyet kapsamı | Ciro payına göre maliyeti girilmiş ürün | ≥ %80 |
| Öneri isabeti | "Yanlış" işaretlenen öneri oranı | ≤ %20 |
| Tahmin hatası | Talep tahmini ↔ gerçekleşen, haftalık MAPE; reklam modeli geri test | Raporlanır; eşik pilotta belirlenir |
| Kullanım | Haftalık aktif gün, kapatılan aksiyon sayısı | ≥ 2 gün/hafta |
| Ticari etki (hipotez) | Uygulanan önerilerin öncesi/sonrası net katkı kârı, aynı SKU'lar ve **uygulanmayan kontrol SKU'larıyla** karşılaştırma | Yönü raporlanır; nedensellik iddiası yok |

## Durdurma koşulları
Veri farkı >%5, tenant sızıntısı şüphesi, müşteri geri çekme talebi → pilot durur, veri silinir.

## Raporlama
Hafta 6'da: ölçüt tablosu, yanlış öneri analizi, düzeltme listesi. Sonuçlar olduğu gibi yazılır; olumsuz sonuç da raporlanır.

## Güncelleme (11 Aralık 2026): satıcı hesabı olmadan başlama
- **Pazar araştırması satıcı hesabı gerektirmez:** pazar özeti, kategori/rakip analizi, ürün kataloğu, karşılaştırma, fırsat, fiyat takibi ve ML yalnız izinli gerçek katalogla çalışır (lisanslı dosya veya doğrulanmış pazar API'si; MaviAPI pilotu izin teyidini bekler).
- **Satış, kâr, reklam ve "Bugün ne yapmalı"** yalnız sipariş/maliyet/harcama verisi (CSV/Excel veya Trendyol satıcı API) geldiğinde açılır; yoksa rakam üretilmez. Hesap ayarları → Veri bağlantıları, hangi analizin neden kapalı olduğunu ve eksik veriyi gösterir.
- Aksiyon yönetimi (kabul/ertele/reddet/sonuç), kâr dökümü, ürün karşılaştırma ve iş soruları satıcı verisiyle birlikte kullanılır; haftalık rapor da karar durumunu dikkate alır.
- Demo (karantina) veri gerçek sayılmaz; gerçek pilot ortamı ayrıdır (`scripts/pilot_env.py`).
