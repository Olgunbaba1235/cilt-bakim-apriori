# DermaAI & Cilt Bakım Apriori - Proje Talimatları (GEMINI.md)

## Mimari ve Kurallar
- **Teknoloji Stack:** Python 3.11+, FastAPI, SQLAlchemy, Streamlit, Pytest, Docker, PostgreSQL, Redis.
- **Test Kuralı:** Kod değişiklikleri ve yeni özellikler testlerle (`pytest -m birim`, vb.) doğrulanmalıdır.
- **Ekipçe Çalışma Kuralı:** `'ekipçe yap: <görev>'` komutu veya kuralı tetiklendiğinde:
  1. Otomatik olarak izole bir Git Worktree oluşturulur.
  2. Görev adımları ajanlar/betikler tarafından sırayla (sequential) yürütülür.
  3. Testler ve doğrulama adımları çalıştırılarak sonuç raporlanır.

## Otomasyon
- `ajan_calistir.ps1`: Git worktree yönetimi ve ajan/grev otomasyonu için PowerShell betiği.

## Kalıcı geliştirme sistemi

Oturuma `HANDOFF.md`, `TASK_QUEUE.md`, `BLOCKERS.md` ve `MASTER_PLAN.md` ile başlayın. Sıradaki güvenli görevi bağımlılık sırasıyla seçin; kod, test, kabul, görev dosyalarını güncelleme; dış bağımlılığı `BLOCKERS.md`'ye yazıp sonrakine geçin. Tamamlanmamışı tamamlandı yazmayın. Yeni master prompt gerekmez. Bu ajan dosyalarının kuralları ortaktır ve güvenlik kuralları (tenant izolasyonu, ücretli servis/yetkisiz toplama/ana DB göçü/push-merge yok) her zaman geçerlidir.
