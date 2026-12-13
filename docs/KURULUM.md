# Geliştirici kurulumu (SQLite, tek süreç)

Üretim ve Docker için: [DEPLOYMENT.md](DEPLOYMENT.md)

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
export DERMAAI_ENV=development SECRET_KEY=gelistirme-anahtari-en-az-32-karakter-uzunlugunda
export FERNET_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

python -m dermaai.cli init-db          # SQLite: dermaai.db
python -m dermaai.cli import-legacy    # isteğe bağlı: karantinadaki DEMO veri
streamlit run dermaai/ui/app.py        # http://localhost:8501 → "Ücretsiz deneme"
uvicorn dermaai.api.main:app --reload  # http://localhost:8000/docs
```

Arayüzde sol menüdeki **Veri** seçimi "Gerçek veri" ile açılır. Yetkili bir kaynak bağlanana kadar gerçek veri yoktur; boş durum gösterilir. Paneli tanımak için "Demo veri" seçilebilir.

## Testler

```bash
python -m pytest                       # tümü
python -m pytest -m birim              # saf Python
python -m pytest -m entegrasyon        # gerçek SQLAlchemy/FastAPI/Streamlit
python -m pytest -m guvenlik           # izolasyon, abonelik, webhook, hız sınırı, log maskeleme
python -m pytest -m sahte_dis_servis   # dış servisi (Trendyol/LLM/satıcı API) taklit eden testler
```

Gerekli paket kurulu değilse entegrasyon ve güvenlik testleri **atlanır** ("skipped" olarak raporlanır, başarılı sayılmaz). PostgreSQL, Docker Compose uçtan uca ve yedekleme/geri yükleme testleri CI'da çalışır (`.github/workflows/testler.yml`).

Testleri gerçek PostgreSQL ve Redis ile koşmak (veritabanı adı `_test` ile bitmeli, tüm tabloları silinir):

```bash
TEST_DATABASE_URL=postgresql+psycopg://kullanici:parola@127.0.0.1:5432/dermaai_test \
TEST_REDIS_URL=redis://127.0.0.1:6379/15 python -m pytest
```
