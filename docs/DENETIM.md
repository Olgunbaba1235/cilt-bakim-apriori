# Kod Denetimi: `duzeltme/satilabilir-surum` (commit 532616e)

Denetim tarihi: 4 Aralık 2026. Bulgular önem sırasına göre listelenmiştir. Her bulgunun yanında bu PR'daki durumu yazılıdır.

## 🔴 Kritik

| # | Bulgu | Kanıt | Durum |
|---|---|---|---|
| K1 | **Toplayıcı robots.txt'nin yasakladığı parametreyi kullanıyor.** `veri_toplama.py` istekleri `?sst=BEST_SELLER&pi=N` ile atıyordu. Trendyol robots.txt'de `User-agent: *` grubunda `Disallow: /*?sst=` ve `Disallow: /*&sst=` kuralları var (4 Aralık 2026'da doğrulandı). | `trendyol_cilt/veri_toplama.py:98` | ✅ Düzeltildi. Yeni toplayıcı yalnız sade kategori yolu ve `?pi=` kullanıyor. Her URL istekten önce canlı robots.txt'ye karşı joker karakter destekli bir ayrıştırıcıyla kontrol ediliyor. robots.txt alınamazsa ya da URL yasaksa tarama **durduruluyor** (fail-closed). |
| K2 | **Repodaki tek tarama robots uyumsuz yöntemle toplanmış.** `veri/ham/2026-12-04T20-10.jsonl` (864 ürün) `sst=BEST_SELLER` ile alındı. Python `requests` ile değil, tarayıcıdan aynı URL'lerle toplandı. | `veri/ham/` | ⚠️ Kullanıcının "mevcut gerçek verileri koru" talimatı nedeniyle silinmedi. `data/legacy/` altına taşındı. Veritabanına `kaynak=legacy_browser_import`, `robots_uyumlu=False` olarak işleniyor ve arayüzde uyarıyla gösteriliyor. Uyumlu ilk tarama başarıyla tamamlanınca aktif veri seti otomatik olarak ona geçiyor. Silinip silinmeyeceği kararı proje sahibinde. |
| K3 | **Başarısız ya da eksik tarama geçerli veriyi eziyordu.** Veri Toplama sayfası, `topla()` kaç sayfa çekerse çeksin `veri_isleme.kaydet()` ile `veri/islenmis/*` dosyalarının üzerine yazıyordu. Tarama kaydı, kapsama oranı ve hata günlüğü yoktu. | `pages/3_Veri_Toplama.py` | ✅ `scans` ve `scan_errors` tabloları eklendi. Kapsama eşiğini ve kalite kontrollerini geçmeyen tarama aktif veri setine **terfi ettirilmiyor**. |
| K4 | **Eksik değerler sıfıra çevriliyordu.** `degerlendirme = totalCount or 0` ve `indirim_orani = 0.0`, değerlendirmesi olmayan ürünle değerlendirme bilgisi gelmeyen ürünü aynı gösteriyordu. | `trendyol_cilt/veri_isleme.py` | ✅ Eksik alanlar `NULL` olarak saklanıyor. Analizler `NULL`'u açıkça dışarıda bırakıyor ve kaç kayıt dışarıda kaldığını raporluyor. |
| K5 | **Regresyonda veri sızıntısı vardı.** `StandardScaler` train/test ayrımından **önce** tüm veriye fit ediliyordu. | `trendyol_cilt/analiz.py:183` | ✅ `sklearn.pipeline.Pipeline` (ölçekleme + one-hot + model) ve K-katlı çapraz doğrulama kullanılıyor. R², MAE ve RMSE ortalama ± standart sapma olarak gösteriliyor. |

## 🟠 Yüksek

| # | Bulgu | Durum |
|---|---|---|
| Y1 | "Satış sırası", "talep" ve "pazar payı" ifadeleri satış verisi varmış izlenimi veriyordu. Değerlendirme payına dayanan HHI "pazar yoğunlaşması" diye sunuluyordu. | ✅ Ad değişikliği: "liste sırası", "ilgi göstergesi", "değerlendirme payı". Satış ve ciro yalnız yetkili satıcı API verisi varsa ve o satıcının kendi siparişleri için gösteriliyor. |
| Y2 | Apriori sonuçları sepet analizi gibi okunabiliyordu. | ✅ Kamu verisinde "ürün özelliği birlikteliği" olarak adlandırılıyor. Gerçek sepet analizi yalnız satıcı API'sinden gelen sipariş satırlarıyla, ayrı bir modda yapılıyor. |
| Y3 | Hiç otomatik test yoktu. | ✅ `tests/` altında pytest takımı eklendi (bkz. test raporu). |
| Y4 | Kalıcı veri katmanı yoktu; CSV dosyaları ve bellek kullanılıyordu. Kullanıcı, yetki ve abonelik de yoktu. | ✅ SQLAlchemy modelleri, Alembic göçü, PostgreSQL/SQLite desteği, JWT kimlik doğrulama ve plan limitleri eklendi. |
| Y5 | Katmanlar iç içeydi: Streamlit sayfaları analiz fonksiyonlarını ve dosya sistemini doğrudan çağırıyordu. | ✅ Katmanlar ayrıldı: `collectors → processing → db → ml/analytics → services → api → ui`. Arayüz yalnız istemci üzerinden servis katmanına erişiyor. |
| Y6 | Reklamlı (sponsorlu) kartlar ayıklanmıyordu. Önerilen sıralamada `cardType=ADS` kartlar listeye karışıyor. | ✅ Reklam kartları işaretlenip analizden çıkarılıyor. |
| Y7 | Kişisel iletişim bilgileri kodda sabitti (e-posta; daha önceki commit'lerde telefon numarası). | ✅ Koddan kaldırıldı, `.env` üzerinden yapılandırılıyor. ⚠️ Git geçmişindeki eski commit'lerde telefon numarası hâlâ duruyor. Geçmişi yeniden yazmak (force-push) proje sahibinin kararına bırakıldı. |

## 🟡 Orta

| # | Bulgu | Durum |
|---|---|---|
| O1 | Fırsat skoru ağırlıkları (%50/%30/%20) gerekçesiz sabitlerdi. | ✅ Ağırlıklar parametre yapıldı ve formül arayüzde açıkça gösteriliyor. Skor bir "sezgisel" olarak etiketlendi. |
| O2 | K-Means için küme sayısı ve kalite ölçütü yoktu. | ✅ Siluet skoru, k=2..8 için hesaplanıp gösteriliyor. |
| O3 | Fiyat bandı tüm veriye göre hesaplanıyordu; kategoriler arası karşılaştırmada yanıltıcıydı. | ✅ Bant, kategori içinde hesaplanıyor. |
| O4 | Hacim ayrıştırma çoklu paketleri ("2'li", "3 x 50 ml") dikkate almıyordu. Birim fiyat yanlış çıkabiliyordu. | ✅ Paket adedi ayrıştırılıyor; birim fiyat ml ve g için ayrı ayrı hesaplanıyor. |
| O5 | `streamlit<1.50` sabitlemesi `use_container_width` kullanımından kaynaklıydı. | ✅ `width="stretch"` kullanılıyor. Sürüm aralıkları güncellendi. |
| O6 | Bölge eşlemesi El & Ayak ile Banyo & Duş'u birleşik tutuyordu. | ✅ Yaprak kategoriye göre El, Ayak, Banyo ve Duş ayrı bölgeler. |

## 🔵 Düşük

- Türkçe karakterli dosya adları ve emoji sayfa adları bazı ortamlarda sorun çıkarabiliyordu. ✅ ASCII dosya adları kullanılıyor.
- `arsiv/cilt_bakim_kurallari.csv` (eski INCI kuralları) uygulamada kullanılmıyor. Repoda arşiv olarak bırakıldı.
