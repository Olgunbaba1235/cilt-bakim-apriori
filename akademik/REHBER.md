# DermaAI • Çalıştırma rehberi

ZIP'i bir klasöre çıkartın. Windows 64 bit, Python 3.13 ve Python Launcher ile BASLAT.bat dosyasını çift tıklayın. İlk kurulumda pip için internet gerekir. Bu bilgisayarda proje içindeki hazır ortam kullanılabilir. Tarayıcı açılmazsa http://localhost:18745 adresine gidin. Kapatmak için konsolda Ctrl+C kullanın. Uygulama yalnız yerel adrese bağlanır. Hesap ve API anahtarı gerekmez.

## Tekrar üretim

PowerShell'de paket kökünde aşağıdakileri çalıştırın. Hazır üst ortam kullanıldıysa .venv yerine ..\.venv yazın. Yeniden hesaplamadan önce arayüzü kapatın.

    .\.venv\Scripts\python.exe -m akademik.analiz
    .\.venv\Scripts\python.exe -m unittest akademik.test_merkez -v

Girdi akademik/merkez.db içindeki temizlenmiş salt okunur beş ürün alanıdır. 13.12.2026 kesiti sabittir. Kod model kurulumlarını sıfırdan çalıştırır, doğrulanmış geçici dosyayı atomik değiştirir. Ana ticari veritabanına erişmez. Analiz belleğini azaltmak için seyrek matrisler kullanılır. Windows ve kitaplık sürümlerine göre yuvarlama farklılıkları olabilir.

Kaynak depoda özgün obf.csv.gz varsa önce python -m akademik.aktar çalıştırın. Bu adım orijinal DermaAI aktarıcısını kullanır. Ham arşiv, özel yapılandırma ve karantina pakette bulunmaz. Ders paketinde bu adım gerekmez.

## Ek doğrulamalar

Belgeler akademik/belgeler altındadır. İsteğe bağlı yeniden üretim için Windows Arial ile python -m pip install python-docx==1.2.0 python-pptx==1.0.2 reportlab==5.1.3 pillow ve ardından python -m akademik.belge çalıştırın. Savunma dosyası ayrıca sağlanmıştır.

Tarayıcı testi için Node.js 24, npm install --no-save playwright-core@1.65.2 ve npx playwright-core install chromium gerekir. PYTHON ortam değişkenini hazır sanal ortamın python.exe yoluna ayarlayıp node akademik/tara.cjs çalıştırın. Test geçici olarak 127.0.0.1 port 18746 kullanır.

Veri atfı, kullanım sınırları, SHA-256 ve kaynak bağlantıları akademik/LISANS.md içindedir. Veritabanı paylaşılırken bu dosyayı beraberinde tutun.