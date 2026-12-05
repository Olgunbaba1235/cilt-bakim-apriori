# Kurulum

## 1. Hızlı başlangıç (SQLite, tek süreç)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                    # en az SECRET_KEY ve FERNET_KEY doldurun
# .env içindeki DATABASE_URL satırını silerseniz proje kökünde dermaai.db (SQLite) kullanılır

python -m dermaai.cli init-db
python -m dermaai.cli import-legacy                     # 4 Aralık 2026 taramasını etiketli olarak yükler
streamlit run dermaai/ui/app.py                         # http://localhost:8501 → "Yeni hesap" ile kaydolun
```

API'yi ayrıca çalıştırmak için `uvicorn dermaai.api.main:app --reload` komutunu kullanın. Belgeler http://localhost:8000/docs adresindedir.

## 2. Docker Compose (PostgreSQL + API + UI + günlük iş + landing)

```bash
cp .env.example .env      # SECRET_KEY ve FERNET_KEY doldurun
docker compose up --build
docker compose run --rm api python -m dermaai.cli import-legacy
```

| Servis | Adres |
|---|---|
| Arayüz | http://localhost:8501 |
| API | http://localhost:8000/docs |
| Landing | http://localhost:8080 |

`migrate` servisi `alembic upgrade head` çalıştırır. `worker` her gün `DAILY_UPDATE_HOUR` (UTC) saatinde yetkili kaynakları günceller; yetkili kaynak yoksa hiçbir şey toplamaz.

## 3. Veri kaynaklarını yetkilendirme

**Trendyol satıcı API'si (önerilen):** Profesyonel ya da Kurumsal plandaki bir organizasyonun yöneticisi, Veri Toplama Merkezi sayfasında Satıcı ID, API Key ve API Secret bilgilerini girer. Bu bilgiler satıcı panelinde *Hesap Bilgilerim → Entegrasyon Bilgileri* altında bulunur. Ardından "Son 30 günü senkronize et" seçilir.

**Kamu kategori sayfaları:** Varsayılan olarak kapalıdır. Trendyol'un kullanım koşullarını inceleyip izinli olduğunuza karar verirseniz `.env` dosyasında `TRENDYOL_PUBLIC_COLLECTION_ENABLED=true` yapın. Toplayıcı yine de robots.txt'yi her taramada denetler ve yasak URL'leri istemez.

## 4. Testler

```bash
python -m pytest            # SQLite üzerinde tüm testler
```

CI (`.github/workflows/testler.yml`) aynı testleri tam bağımlılıklarla çalıştırır. Ek olarak PostgreSQL'e `alembic upgrade head` uygular, `alembic check` ile göçün modellerle uyumunu doğrular ve eski veriyi aktarıp duman testi yapar.

## 5. Landing page

`landing/index.html` statik bir dosyadır. Demo formunun API'ye gönderilmesi için `<form id="demoForm" data-api="">` özniteliğine API adresini yazın, ör. `data-api="https://api.ornek.com"`. API tarafında da `CORS_ORIGINS` değişkenine landing alan adını ekleyin.
