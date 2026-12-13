# Mimari

## Katmanlar

```
          ┌─────────────┐       ┌──────────────┐
          │ Streamlit UI │       │ Landing page │ (statik HTML, POST /demo-talebi)
          └──────┬──────┘       └──────┬───────┘
     ui.client   │ (yerel ya da HTTP)  │
          ┌──────▼─────────────────────▼──┐
          │        FastAPI (api/)          │  JWT, plan limitleri, JSON
          └──────────────┬────────────────┘
          ┌──────────────▼────────────────┐
          │       services/                │  ingestion · dataset · analysis · collection
          │                                │  commercial · accounts · plans · security
          └──┬─────────┬─────────┬────────┘
   ┌─────────▼──┐ ┌────▼─────┐ ┌─▼────────────┐ ┌──────────────┐
   │ collectors │ │processing│ │ analytics/ml │ │ viz / reports │
   │ (ham veri) │ │(normalize│ │ (DataFrame → │ │ (Plotly, xlsx,│
   │            │ │ kalite)  │ │  sonuç)      │ │  PDF)         │
   └────────────┘ └──────────┘ └──────────────┘ └──────────────┘
          ┌───────────────────────────────┐
          │ db/ (SQLAlchemy 2.0, Alembic)  │  PostgreSQL / SQLite
          └───────────────────────────────┘
```

Kurallar:
- `collectors`, `processing`, `analytics`, `ml`, `viz` ve `reports` veritabanı bilmez. DataFrame ya da sözlük alır ve döner.
- `services` bu katmanları ve `db`'yi birleştiren tek yerdir.
- `api` ve `ui` yalnız `services`'i çağırır. Arayüz `ui/client.py` üzerinden ya aynı süreçte servisi (`YerelIstemci`) ya da `DERMAAI_API_URL` ile FastAPI'yi (`HttpIstemci`) kullanır. İkinci aşamadaki React arayüzü aynı API'yi kullanacaktır.

## Veri akışı ve tarama yaşam döngüsü

1. **Toplama:** `collectors.trendyol_public.topla()` önce robots.txt'yi indirir; alınamazsa `blocked` döner. Her URL istekten önce denetlenir. 403/429 gibi bir engelde durur. Ham kayıtlar `data/raw/*.jsonl` dosyasına SHA-256 özetiyle yazılır.
2. **İşleme:** `processing.normalize` her kartı `products` (ürün kimliği: Trendyol `contentId`) ve `product_snapshots` (tarama anındaki fiyat, puan vb.) satırlarına çevirir. Bilinmeyen değer `NULL` kalır. Birim fiyat ürün adındaki ölçüden hesaplanır; karma setlerde hesaplanmaz.
3. **Kalite ve terfi:** `processing.quality` eksik oranları, geçersiz değerleri ve aşırı uçları ölçer. `terfi_karari` şu koşullarda taramayı **aktif veri setine almaz**:
   - durum `success` ya da `partial` değil,
   - kapsama `SCAN_MIN_COVERAGE` değerinin altında,
   - tekil ürün `SCAN_MIN_PRODUCTS` değerinin altında,
   - eksik fiyat oranı `SCAN_MAX_MISSING_PRICE` değerinin üstünde,
   - tarama robots uyumsuz (yalnız açıkça etiketlenmiş eski aktarım bu kuralın dışındadır; o da uyumlu bir aktif tarama varsa terfi etmez).

   Terfi etmeyen tarama teşhis için saklanır.
4. **Aktif veri seti:** terfi etmiş en son tarama. Fiyat geçmişi ve zaman serisi, terfi etmiş tüm taramaları kullanır.
5. **Alarmlar:** yeni bir tarama terfi edince aktif fiyat alarmları değerlendirilir. Aynı alarm-tarama çifti için tek olay yazılır.

## Veri sağlayıcıları (`dermaai/providers`)

| Sağlayıcı | Kapsam | Ne gerekir |
|---|---|---|
| Trendyol Satıcı API | Organizasyon (yalnız sahibi görür) | `FERNET_KEY` + müşterinin Satıcı ID, API Key, API Secret değerleri |
| Lisanslı CSV | Platform (ortak pazar verisi) | `python -m dermaai.cli import-file dosya.csv --kaynak … --lisans … --veri-tarihi … --evet` |
| Trendyol kamu sayfaları | Platform | Varsayılan kapalı; yazılı izin sonrası `TRENDYOL_PUBLIC_COLLECTION_ENABLED=true` |
| Demo (karantina) | Yalnız Demo modu | `import-legacy` |

Durumlar `GET /veri/saglayicilar`, `python -m dermaai.cli providers` ve Hesap ayarları → Veri kaynakları ekranında görünür.

CSV kolonları: `urun_id` (Trendyol contentId), `ad`, `marka`, `kategori`, `fiyat`; isteğe bağlı `liste_fiyati`, `puan`, `puan_sayisi`, `url`.
Normal terfi kapıları uygulanır (varsayılan: en az 100 ürün, %80 geçerli satır).

## Satıcı verisi

`collectors.trendyol_seller` resmi Partner API'yi kullanır (sipariş akışı `orders/stream`, ürünler). Kimlik bilgileri `seller_connections` tablosunda Fernet ile şifreli saklanır. Sipariş satırları ayrı bir tabloya (`seller_order_lines`) yazılır ve kamu veri setinin yerine geçmez. Gerçek satış (adet, ciro) ve gerçek sepet analizi yalnız bu veriden ve yalnız o organizasyon için hesaplanır.

## Makine öğrenmesi

| Model | Girdi | Doğrulama |
|---|---|---|
| Ridge / Random Forest regresyon | log fiyat, puan, indirim, kampanya sayısı, resmi satıcı, kargo, bölge → log(1+değerlendirme) | `Pipeline(ColumnTransformer → model)`, 5 katlı CV; R², MAE, RMSE ve taban model karşılaştırması |
| K-Means | log fiyat, puan, log(1+değerlendirme) | `Pipeline(log → ölçek → KMeans)`, k=2..8 için siluet skoru |
| Apriori | ürün başına içerik + kart etiketi | support/confidence/lift; kaba kuvvet testi |
| Anomali | kategori içi birim fiyat (robust z, MAD); IsolationForest | eşik ve oran parametreli |
| Zaman serisi | terfi etmiş taramalar | en az 4 tarama; ortak ürünlerle zincirleme endeks |

## Güvenlik

- Parolalar PBKDF2-SHA256 (310.000 tur) ile saklanır; JWT HS256 ile imzalanır. Üretimde `SECRET_KEY` zorunludur.
- Satıcı API anahtarları Fernet (`FERNET_KEY`) ile şifrelenir. `SaticiKimligi.__repr__` gizli bilgiyi göstermez.
- Kimlik bilgileri ve `.env` dosyası repoya girmez (`.gitignore`).
