# Müşteri problemleri ve DermaAI eşleşmesi

**Tarih: 11 Aralık 2026.** Kaynak: inceleme özet sayfaları (G2, Capterra, Trustpilot, Shopify uygulama yorumları), Amazon satıcı forum başlıkları, Şikayetvar/forum başlıkları — **arama özetleri üzerinden**, kişisel veri toplanmadı, bireysel yorumlar pazarın görüşü sayılmadı. Reddit doğrudan bulunamadı (araştırılmadı). Her satır "gözlenen" ve **örnek sayısı küçüktür**; pazarlama iddiaları ayrı tutulmuştur.

| # | Problem (kaynak türü) | Güven | DermaAI'de çözüm / durum |
|---|---|---|---|
| 1 | Araçtaki kâr rakamı satış panelindeki rakamla **uyuşmuyor** (Sellerboard mağaza yorumu; Amazon SKU economics forumu) | Düşük-orta | Mutabakat modülü + açık varsayım listesi (`profit.VARSAYIMLAR`). **Gerçek veriyle doğrulanmadı.** Mutabakat sonucu ekranda "doğrulanmamıştır" der |
| 2 | **İade yansıtılmadığı** için satış/ROAS şişkin (Triple Whale G2 yorumu) | Düşük-orta | İade net adetten ve gelirden düşülür (`sku_actions`); testli |
| 3 | **Atribüsyon güvenilmez**, destek çözüm üretmiyor (Triple Whale) | Orta | ROAS tek başına başarı sayılmaz; kalibrasyon yoksa "Varsayım"; sipariş bazlı atribüsyon yok (B16) |
| 4 | Yeni kullanıcıya **rapor/ayar çokluğu** (Capterra Sellerboard özeti) | Düşük | Tek sayfa "Bugün ne yapmalı", ilk üç aksiyon, ayrıntı açılır bölümde |
| 5 | **Hakediş beklenenden az**, çift kargo ücreti, iade/iptal belirsizliği (Şikayetvar — bireysel, doğrulanmamış) | Düşük | Hakediş dosyası yükle → sipariş bazında beklenen/gerçekleşen fark; kalemler ayrı |
| 6 | Komisyonun KDV tabanı konusunda **kaynaklar çelişiyor** (ticari bloglar) | Orta (çelişki kendisi) | Taban seçilebilir, varsayım yazılı; gerçek hakediş gerekir (TASK 8h) |
| 7 | Pahalı abonelik, küçük işletme için ağır (Triple Whale G2 özeti) | Orta | Starter/Professional planı; CSV ile API'siz başlangıç |
| 8 | Kapalı kutu skorlar (Helium 10 Opportunity Score formülü yayımlı değil) | Orta | Açıklanabilir fırsat skoru; "nasıl hesaplandı" ayrıntısı |
| 9 | Hâlâ **Excel**: maliyet/hakediş mutabakatı elle (Türkiye blogları hesap makinesi + tablo öneriyor) | Orta | CSV/Excel şablon + önizleme + hata raporu + tekrar engeli |
| 10 | Hizmet bedeli, desi bazlı kargo gibi **kalemler** hesaplanıyor mu? (ticari bloglar kâr formülüne ekliyor) | Orta | Modelde "hizmet bedeli" ayrı kalem **yok**; `diger` alanıyla kullanıcı girebilir → TASK R2 |

**Bu araştırmada cevaplanamayanlar:** iptal nedenleri, ödeme istekliliği, ilk kullanım sorunları (kanıt bulunamadı). Uydurulmadı.
