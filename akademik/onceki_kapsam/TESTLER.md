# 27.12.2026 • Doğrulama kaydı

- Python 3.13.7, Windows. DermaAI yerel başlangıcı 0fdd6ef. Çalışma dalı codex/dermaai-akademik-final.
- Yerel arşivin SHA-256 değeri meta ile aynı. Ayrı aktarım 82.896 satırdan 53.896 barkod ve 23.518 ham içerik beyanı üretti.
- Apriori ve ikili FP-Growth 422 çiftin tümünde aynı sayıları verdi. Kümeler toplamı 21.068, test matrisi toplamı 1.550. Özdeş formül grupları eğitim ve testte kesişmedi.
- Paket klasöründen ham dosyasız analiz tekrarlandı. Kaynak çalışmanın sonuç JSON'u ile farklı alan sayısı sıfır.
- tests/test_seller_import.py, test_collectors.py, test_yonetisim.py, test_trendyol_finans.py ve test_maviapi.py kapsamında 61 test geçti. İlk çalışmada Starlette uyumluluk ve pytest önbellek yazma uyarısı görüldü.
- akademik/test_merkez.py kapsamında 6 test geçti. SQLite bütünlüğü, kaynak ve tarih, normalizasyon, kategori, çift sayımı, metrik tutarlılığı, kesintide dosya korunması ve kategori içi öneri denetlendi.
- Playwright Chromium 10 akademik ekranı, 10 soruyu, katalog arama etkileşimini, öneri sonucunu ve paket üzerinden PDF indirmesini kontrol etti. Çıkış kodu 0. Tarayıcı kapanırken Windows asyncio soketinde WinError 10054 görüldü. Sunucu bağlantı noktası serbest kaldı.
- PDF 16 sayfa, son sayfa matris eki. PPTX 15 slayt. Word 11 şekil. Dosyalar ilgili okuyucularla tekrar açıldı.
- Kapsam sınırı olarak canlı satıcı ve Buybox, ticari React ekranları ve temiz Windows kurulumunda internet üzerinden paket kurulumu sınanmadı. Ticari ana veritabanına göç uygulanmadı.

Son birleşik koşu 67 geçti, 1 Starlette kullanımdan kaldırma uyarısı, 142,71 saniye.
