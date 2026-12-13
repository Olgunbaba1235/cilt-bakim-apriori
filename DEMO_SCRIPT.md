# Demo senaryosu (15 dakika)

**Veri:** yalnız sentetik/izole demo. Ürün adları "Sentetik …" ile başlar; müşteriye bunun gerçek veri olmadığı baştan söylenir. Hazırlık: `python -m scripts.sales_preview <geçici-db> 18010` (sentetik satıcı + SENT-* ürünler + 14 haftalık kalibrasyon serisi). Vaat yok.

1. **(2 dk) Sorun:** "Hangi ürünün reklamı kâr getiriyor, hangisi zarar ediyor, stok ne zaman bitiyor?" Cevap için kendi sipariş ve maliyetiniz gerekir.
2. **(3 dk) Bugün ne yapmalı:** "Önce bu üçü". Bir aksiyonu aç: kaynak, veri tarihi, belirsizlik, TL etkisi (tahmin/varsayım etiketi).
3. **(3 dk) Fiyat ve kâr:** barkod için maliyet/komisyon/kargo → net marj, başabaş fiyat, indirim senaryosu ("başabaş için satış artışı %X gerekir").
4. **(3 dk) Reklam bütçesi:** Model sütunu: "Kalibre (gerçek veri)" vs "Varsayım"; geri test tablosu (gerçekleşen / model / harcamasız tahmin); "riskli" uyarısı.
5. **(2 dk) Veri bağlantıları:** Trendyol anahtarının nereye girildiği; anahtar bir daha görünmez. Canlı bağlantı **yapılmaz** (izin ve anahtar gerekir).
6. **(2 dk) Haftalık rapor ve güvenlik:** XLSX, kuruluş izolasyonu, plan yetkileri.

**Söylenmeyecekler:** "satışlarınız artar", "%X kâr", rakip verisinin canlı olduğu (kapalı), model doğruluğunun gerçek veride kanıtlandığı.
**Dürüst cevaplar:** Rakip verisi? Hak teyidi bekliyor. Doğruluk? Sentetikte test edildi; pilotla ölçülecek.

## Not (11 Aralık 2026)
Demo, arşiv/sentetik veriyle çalışır ve gerçek değildir. Gerçek pazar verisi pilotu (MaviAPI) izin teyidi gelene kadar başlatılmadı; sunumda "gerçek veri hazırlığı: Hesap → Veri bağlantıları" ekranı gösterilebilir (kaynak durumu, kredi sınırı, eksik gereksinimler).
