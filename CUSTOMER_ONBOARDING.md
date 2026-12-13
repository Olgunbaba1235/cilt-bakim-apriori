# Müşteri onboarding (satıcı)

Süre: ilk gün ~2 saat. Her adımın "bitti" ölçütü vardır.

| # | Adım | Nerede | Bitti ölçütü |
|---|---|---|---|
| 1 | Kayıt, e-posta ve güçlü parola; isteğe bağlı MFA | Giriş yap → Deneme hesabı | Profil menüsü görünür |
| 2 | Plan: satıcı API için Professional | Hesap → Abonelik | Etkin plan "Professional" (test ödemesi para tahsil etmez; canlı ödeme B10) |
| 3a | **Alternatif (API'siz):** CSV/Excel şablonlarını indir, doldur, yükle | Bugün ne yapmalı → Dosyadan veri aktar | Önizlemede hatalı satır yok/azalmış, "geçerli satırı kaydet" |
| 3 | Trendyol anahtarlarını gir | Hesap → Veri bağlantıları | Sağlayıcı tablosunda "Hazır" |
| 4 | Bağlantıyı test et, son 30 günü senkronla | Aynı ekran | "Senkron success: N sipariş satırı" |
| 5 | Veriyi doğrula | Veri işleme | Satır sayısı Trendyol panel sayısıyla uyumlu |
| 6 | Maliyet gir | Bugün ne yapmalı → Maliyet ve stok tablosu | Maliyet kapsamı ≥ %80 |
| 7 | Reklam harcaması gir (varsa, haftalık) | Aynı sayfa | Reklam bütçesi bölümünde SKU'lar görünür; ≥10 hafta ise "Kalibre" |
| 8 | İlk üç aksiyonu oku | Bugün ne yapmalı | Kaynak/tarih/belirsizlik açılır detayını incele |
| 9 | Haftalık raporu aç | Raporlar | Haftalık rapor tercihi açık; rapor "Bugün ne yapmalı" sayfası içerir (zamanlayıcı kuruluysa) |

## Sık sorular
- *Maliyetim yok.* Maliyeti olmayan ürün için kâr gösterilmez; önce çok satanlardan başlayın.
- *"Varsayım" ne demek?* Reklam önerisi gerçek veriyle kalibre edilemedi; senaryo varsayımdır, tahmin garantisi değildir.
- *Veri yanlış görünüyor.* Veri işleme → tarama kaydı; destek talebi açın.

## Güncelleme (11 Aralık 2026): satıcı hesabı olmadan başlama
- **Pazar araştırması satıcı hesabı gerektirmez:** pazar özeti, kategori/rakip analizi, ürün kataloğu, karşılaştırma, fırsat, fiyat takibi ve ML yalnız izinli gerçek katalogla çalışır (lisanslı dosya veya doğrulanmış pazar API'si; MaviAPI pilotu izin teyidini bekler).
- **Satış, kâr, reklam ve "Bugün ne yapmalı"** yalnız sipariş/maliyet/harcama verisi (CSV/Excel veya Trendyol satıcı API) geldiğinde açılır; yoksa rakam üretilmez. Hesap ayarları → Veri bağlantıları, hangi analizin neden kapalı olduğunu ve eksik veriyi gösterir.
- Aksiyon yönetimi (kabul/ertele/reddet/sonuç), kâr dökümü, ürün karşılaştırma ve iş soruları satıcı verisiyle birlikte kullanılır; haftalık rapor da karar durumunu dikkate alır.
- Demo (karantina) veri gerçek sayılmaz; gerçek pilot ortamı ayrıdır (`scripts/pilot_env.py`).
