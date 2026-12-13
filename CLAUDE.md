@AGENTS.md

# Claude Code oturum devri

Ortak çalışma kuralları `AGENTS.md` dosyasındadır. Ürün kabul standardını `PRODUCT_VISION.md`, faz kapsamını `IMPLEMENTATION_PLAN.md` dosyalarından alın. Güncel servis adresleri, doğrulama sonuçları ve açık işler için `HANDOFF.md` dosyasını okuyun ve oturum sonunda güncelleyin.

## Kalıcı geliştirme sistemi

Oturuma `HANDOFF.md`, `TASK_QUEUE.md`, `BLOCKERS.md` ve `MASTER_PLAN.md` ile başlayın. Sıradaki güvenli görevi bağımlılık sırasıyla seçin; kod, test, kabul, görev dosyalarını güncelleme; dış bağımlılığı `BLOCKERS.md`'ye yazıp sonrakine geçin. Tamamlanmamışı tamamlandı yazmayın. Yeni master prompt gerekmez. Bu ajan dosyalarının kuralları ortaktır ve güvenlik kuralları (tenant izolasyonu, ücretli servis/yetkisiz toplama/ana DB göçü/push-merge yok) her zaman geçerlidir.
