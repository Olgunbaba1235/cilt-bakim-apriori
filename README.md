# ◆ DermaAI: Beauty Market Intelligence

Trendyol kişisel bakım pazarı için B2B pazar istihbaratı platformu. Fiyat, kategori, rakip marka ve ürün fırsatlarını; yüz, göz çevresi, dudak, vücut, güneş koruma, el, ayak, banyo, duş, bakım yağları ve bakım setleri olmak üzere 11 bakım bölgesinde analiz eder.

> **Veri ilkeleri**
> - Kaynaklar: Trendyol satıcı API'si (yetkili, satıcının kendi verisi) ve izin verilen Trendyol kamu kategori sayfaları. Sentetik ya da rastgele veri kullanılmaz.
> - Kamu toplayıcı robots.txt'yi her taramada denetler; izin yoksa ya da erişim engellenirse durur. Varsayılan olarak kapalıdır.
> - Değerlendirme ve favori sayıları **ilgi göstergesidir, satış değildir**. Gerçek satış yalnız bağlı satıcı hesabının siparişlerinden gelir.
> - Apriori sonuçları kamu verisinde **ürün özelliği birlikteliğidir**, müşteri sepeti değildir.

## Sayfalar

| # | Sayfa | İçerik |
|---|---|---|
| 1 | Genel bakış | Bölge bazında ürün, marka, fiyat, puan, değerlendirme |
| 2 | Ürün analizi | Arama, ürün fırsat skoru, fiyat anomalileri, takip ve alarm kurma |
| 3 | Kategori analizi | Alt kategori tablosu, fırsat skoru ve haritası, içerik yaygınlığı, kategori karşılaştırma |
| 4 | Rakip ve marka analizi | Değerlendirme payı, rakip karşılaştırma, ortak kategorilerde fiyat konumu |
| 5 | Yapay zeka analiz merkezi | AI danışman, Apriori, K-Means, regresyon (CV metrikleri), anomali, zaman serisi |
| 6 | Fiyat ve kampanya takibi | Taramalar arası fiyat değişimi, kampanya dağılımı, alarmlar |
| 7 | Veri toplama merkezi | Kaynaklar, tarama geçmişi, kamu taraması, satıcı API bağlantısı |
| 8 | Veri işleme ve kalite | Tarama bazında kalite raporu, eksik oranları, hata kayıtları, terfi kararı |
| 9 | Veri görselleştirme | Pazar haritası, fiyat-puan, fiyat dağılımı |
| 10 | Raporlama | Excel / PDF rapor, takip listesi |
| 11 | Kullanıcı ve abonelik | Plan, kullanıcılar, roller |

## Teknoloji

Python · FastAPI · PostgreSQL · SQLAlchemy 2.0 · Alembic · pandas · scikit-learn · Plotly · Streamlit · Docker · pytest

```
dermaai/
  collectors/   robots.py · trendyol_public.py · trendyol_seller.py   → ham veri
  processing/   normalize.py · units.py · ingredients.py · quality.py  → temizlik, kalite
  db/           models.py · session.py                               → SQLAlchemy
  ml/           apriori · segmentation · regression · anomaly · timeseries
  analytics/    market.py · pricing.py · advisor.py
  viz/          charts.py · theme.py
  reports/      builder.py (Excel, PDF)
  services/     ingestion · dataset · analysis · collection · commercial · accounts · plans · security
  api/          main.py (FastAPI)
  ui/           app.py · client.py · common.py · views/
alembic/  landing/  tests/  docs/  data/legacy/
```

Ayrıntılar: [docs/MIMARI.md](docs/MIMARI.md) · Kurulum: [docs/KURULUM.md](docs/KURULUM.md) · Kod denetimi: [docs/DENETIM.md](docs/DENETIM.md)

## Hızlı başlangıç

```bash
pip install -r requirements-dev.txt
cp .env.example .env
python -m dermaai.cli init-db && python -m dermaai.cli import-legacy
streamlit run dermaai/ui/app.py
```

Docker ile: `docker compose up --build` (PostgreSQL, API, arayüz, günlük iş ve landing page).

## Mevcut veri

`data/legacy/2026-12-04T20-10_trendyol_sst_bestseller.jsonl`, 4 Aralık 2026'da toplanmış 864 ürünlük gerçek bir Trendyol taramasıdır. Bu tarama robots.txt'de yasak olan `sst` parametresiyle alınmıştır. Bu nedenle `legacy_browser_import` kaynağı ve `robots_uyumlu=False` etiketiyle içe aktarılır ve arayüzde uyarıyla gösterilir. Robots uyumlu ilk geçerli tarama terfi edince aktif veri seti otomatik olarak ona geçer. Dosyanın tutulup tutulmayacağı proje sahibinin kararıdır.

## Testler

```bash
python -m pytest
```

Veritabanı, API ve arayüz testleri SQLAlchemy, FastAPI ve Streamlit kurulu değilse atlanır. CI bu testleri tam bağımlılıklarla ve PostgreSQL üzerinde çalıştırır.

## Ekip

Olgun Dağdelen · Ahmet Emek · İbrahim Taştekin · Emir Kıdrez. Danışman: Öğr. Gör. Ümit Bulut.

DermaAI, Trendyol'un resmî bir ürünü değildir ve Trendyol ile bağlantılı değildir.
