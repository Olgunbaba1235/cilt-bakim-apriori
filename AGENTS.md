# DermaAI çalışma kuralları

Bu kurallar Claude Code ve Codex için ortaktır.

- [PRODUCT_VISION.md](PRODUCT_VISION.md) ürün, deneyim, mühendislik ve faz kabul standardıdır. Faz kabulünde kanıtı ve açık maddeleri kaydedin. Düşük kotada doğrulanabilir bir teslim dilimi seçin.
- Gerçek veri bağlantısı ertelenmiştir. Ücretli kullanım başlatmayın, ana veritabanına göç uygulamayın ve mevcut verileri silmeyin.

- Oturuma `HANDOFF.md`, `git status --short --branch` ve görevle ilgili diff ile başlayın. Mevcut düzenlemeleri koruyun ve kapsamı kullanıcının göreviyle sınırlayın.
- `main` dalına push veya merge yapmayın. Force-push, başka ajanın değişikliklerini geri alma ve yıkıcı Git işlemlerinden kaçının.
- AjanFlow’a, diğer projelerin servislerine ve Docker volume’larına dokunmayın. Ortak Docker cache’ini temizlemeyin.
- Çalışan DermaAI servislerini koruyun. Kullanıcı yeni bir talimat verene kadar tam Docker derlemesi ertelenmiştir. Kullanıcı yeniden yetki verdiğinde RAM’i kontrol edin ve kaynak uygunsa BuildKit cache’iyle tek imajı derleyin. Komutlar `HANDOFF.md` dosyasında yer alır.
- Yerel sağlık ve sayfa kontrollerinde mevcut servisleri kullanın. Son başarılı test sonuçlarını devir notundan okuyun ve yalnız güncel kapsam için gereken kontrolleri çalıştırın. Yazma yapan duman testlerini izole test ortamında yürütün.
- DermaAI 2.0 fazlarının kapsamı ve kabul kriterleri `IMPLEMENTATION_PLAN.md` dosyasındadır. React uygulaması `frontend/` altında bağımsızdır. Kullanıcı doğrulaması tamamlanana kadar Streamlit’i koruyun ve yalnız yetkilendirilen fazı uygulayın.
- Yetkili gerçek veriyi, arşiv demo verisini ve sentetik test verisini açıkça ayırın. Ücretli servislere kullanıcı onayıyla erişin. Gizli değerleri repoya ve devir notuna yazmayın.
- Oturum sonunda `HANDOFF.md` dosyasına değişen çalışma durumunu, doğrulama sonuçlarını ve açık kalan işleri ekleyin.

## Kalıcı geliştirme sistemi

Oturuma `HANDOFF.md`, `TASK_QUEUE.md`, `BLOCKERS.md` ve `MASTER_PLAN.md` ile başlayın. Sıradaki güvenli görevi bağımlılık sırasıyla seçin; kod, test, kabul, görev dosyalarını güncelleme; dış bağımlılığı `BLOCKERS.md`'ye yazıp sonrakine geçin. Tamamlanmamışı tamamlandı yazmayın. Yeni master prompt gerekmez. Bu ajan dosyalarının kuralları ortaktır ve güvenlik kuralları (tenant izolasyonu, ücretli servis/yetkisiz toplama/ana DB göçü/push-merge yok) her zaman geçerlidir.
