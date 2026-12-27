# DermaAI • Yalnız Trendyol

Aktif uygulama bu depodaki `akademik/BASLAT.bat` ile açılır. Önceki teslim klasörü ve ZIP eski kapsamdadır. Eski belgeler ve veritabanları yerinde korunur. Önceki yürütülebilir kaynaklar `onceki_kapsam` altındadır. Bu sürüm rapor, sunum veya paket üretmez.

## Çalıştırma

Kök dizindeki proje Python ortamı ve kardeş dizindeki bağımsız motor kullanılır. Terminali cilt-bakim-apriori kökünde açın.

    .\.venv\Scripts\python.exe -B -m akademik.aktar
    .\.venv\Scripts\python.exe -B -m unittest akademik.test_merkez -v
    node akademik/tara.cjs

İlk komut yerel izin durumunu kontrol eder. Son iki komut izinsiz durumdaki güvenlik sınırlarını ve akademik arayüzü sınar. Tarayıcı testi mevcut frontend Playwright kurulumunu ve Chromium'u kullanır. Port 18746 bu test içindir. Uygulama 18745 üzerinden yerel çalışır.

## Yazılı izin geldikten sonra

`TARAMA_NOTU.md` içinde hangi kapsamların eksik olduğu ve doğrulama sonuçları yer alır. `CATALOG_PERMISSION` yalnızca incelenmiş yazılı izinle eşleştirilmiş, her iki proje dışında tutulan kapsam dosyasını gösterir. Önceden var olan motor sözleşmesindeki permission_reference, expires_at, approved_urls, seeds, minimum_delay_seconds ve varsa max_requests_per_day kullanılır. Akademik çalışmaya ek olarak academic_use ve storage_allowed açıkça belgelenmelidir. Açıklama için description_allowed ve özellik alanı, SKU için varyant alanı gerekir. allow_discovered ve review_ratings kapalı kalır. Erişim durduğunda önce neden incelenir.

Kaynak koşulu sürümü ve izinli alanlar DermaAI'nin merkezi kaydından denetlenir. Uygulama ile motor aynı referansı kullanmalıdır. Alanlara ve yetki kapsamına ilişkin beyanlar belgenin yerini tutmaz. Yetki belgesi olmadan canlı anahtarları açmayın.

    .\.venv\Scripts\python.exe -B -m akademik.aktar --tara
    .\.venv\Scripts\python.exe -B -m akademik.analiz

İzinli turda ilerleme ve satır sayaçları `data/akademik_trendyol/durum.json` içine yazılır. Terminalden turu başlattıktan sonra uygulamada Durumu yenile seçeneğine basın. Çalışan tur boyunca ekran beş saniyede bir güncellenir. Yalnız doğrulanan kesit `data/akademik_trendyol/trendyol.sqlite3` olarak yayımlanır. İzin süresi sona erdiğinde erişim kapanır. Saklama süresi ve varsa imha koşulları ayrıca izlenmelidir.
