# Fiyatlandırma

Fiyatlar kodda sabit değildir. `PLAN_FIYAT_BASLANGIC`, `PLAN_FIYAT_PROFESYONEL` ve `PLAN_FIYAT_KURUMSAL` ortam değişkenlerinden okunur. Boş bırakılan plan için arayüzde ve landing page'de "Teklif alın" gösterilir. Değerler aylık, KDV hariç TL'dir.

## Önerilen başlangıç liste fiyatları (`.env.example`)

| Plan | Önerilen | Kapsam | Gerekçe |
|---|---|---|---|
| Starter | **₺1.490 / ay** | 1 kullanıcı, 3 bölge, 25 takip, 10 alarm, Excel | Tek kişilik satıcı ya da küçük marka için giriş fiyatı. Türkiye'deki e-ticaret altyapı yazılımlarının aylık sabit ücretlerinin altında tutuldu; ana sistemin yanında bir "ek araç" olarak konumlanır. |
| Professional | **₺4.990 / ay** | 5 kullanıcı, 11 bölge, 250 takip, 100 alarm, PDF, satıcı API ile satış analitiği, ayda 300 AI yorumu | Ekip kullanımı ve gerçek satış verisi entegrasyonu ana değer önerisidir. AI yorumlarının değişken maliyeti aylık kota ile sınırlandırıldı. |
| Enterprise | **Teklif** | Sınırsız kullanıcı ve takip, REST API, özel kategori kapsamı | Kapsam ve destek ihtiyacı müşteriye göre değişir. |

Referans noktası: Türkiye'de yaygın bir e-ticaret altyapı sağlayıcısının (ideasoft) Pro paketinin sabit aylık ücreti yaklaşık ₺2.492'dir (Aralık 2026, ideasoft.com.tr).

## Doğrulanması gerekenler

Bu fiyatlar **varsayımdır**; müşteri görüşmeleriyle doğrulanmalıdır.

- **Ödeme isteği testi:** İlk 10 demo görüşmesinde Professional fiyatına verilen tepki not edilir.
- **LLM birim maliyeti:** `LLM_GIRIS_USD_MTOK` ve `LLM_CIKIS_USD_MTOK` girildikten sonra Hesap ayarları → AI kullanımı ekranından gerçek çağrı başı maliyet izlenir. Kota (300/ay) buna göre ayarlanır.
- **Yıllık ödeme indirimi** ve **KDV dahil gösterim** kararları ürün sahibine aittir.

## Ödeme akışı

Ödeme entegrasyonu sağlayıcıdan bağımsızdır (`dermaai/services/billing.py`):

1. Hesap sahibi plan talep eder. Bir `OdemeTalebi` oluşur; plan **değişmez**.
2. `ODEME_SAGLAYICI=manuel` ise ödeme fatura/havale ile alınır. Platform yöneticisi ödemeyi banka kaydında gördükten sonra şu komutu çalıştırır:
   ```bash
   python -m dermaai.cli confirm-payment <referans> --evet
   ```
3. Bir ödeme sağlayıcısı (iyzico, PayTR, Stripe…) eklenecekse `OdemeSaglayici` arayüzünü uygulayan bir adaptör yazılır. İmzalı webhook `POST /odeme/webhook/<sağlayıcı>` ucuna gelir ve plan yalnız imza doğrulanınca etkinleşir.
