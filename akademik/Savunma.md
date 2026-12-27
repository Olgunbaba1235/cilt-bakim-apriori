# DermaAI • Savunma için 30 teknik soru ve yanıt

1. Gözlem birimi nedir? Her geçerli barkod bir üründür. İki barkod aynı formülü taşıyabilir.
2. Neden 82.896 satırın tümünü kullanmadın? Biçim, barkod ve ürün adı denetimlerinde 29.000 satır elendi.
3. İçerik doluluk oranı nedir? 23.518 / 53.896, yaklaşık %43,6. Eksikler sonuçların temsil gücünü azaltır.
4. Neden üç içerik? Tek sözcüklü ve belirsiz listeleri azaltmak için seçilen keşif eşiğidir. Tek bileşenli yağları da dışarıda bırakır.
5. Yazım farklarını nasıl ele aldın? Unicode, küçük harf, boşluk ve sınırlı eş ad kuralları uyguladım. Örneğin water ve aqua birleşti.
6. Neden aynı formüller silinmedi? Analiz birimi ürün. Model değerlendirmesinde özdeş listeler aynı bölüme alındı.
7. Apriori hangi özelliği kullanır? Bir kümenin desteği herhangi bir alt kümesinin desteğinden yüksek olamaz.
8. FP-Growth nasıl çalışır? Sıklık sırasındaki ortak önekleri sıkıştırır, her son öğenin koşullu öncül sayılarını toplar.
9. Sonuçları nasıl karşılaştırdın? Yönsüz çiftlerin tamamında tam sayı desteklerinin eşitliğini denetledim.
10. %3 destek ne anlama gelir? 21.068 üründe en az 633 ürün gerekir.
11. Güven simetrik mi? Hayır. Birlikte görülme sayısı sabitken payda öncülün sıklığıdır.
12. Lift neden gerekli? Çok yaygın bir sonuç yüksek güven üretebilir. Lift genel sıklığa göre düzeltir.
13. Neden üçlü kural yok? Çiftler iki algoritmayı aynı kapsamda karşılaştırır ve aday sayısını düşük tutar.
14. TF-IDF hangi sorunu çözer? Hemen her üründe yer alan öğelerin benzerliği baskılamasını azaltır.
15. Kosinüs nasıl hesaplanır? İç çarpım vektör normlarının çarpımına bölünür. L2 normalize vektörlerde doğrudan iç çarpımdır.
16. Neden K-Means? Seyrek sayısal vektörler için hızlı bir keşif tabanı sunar. Küresel küme varsayımı sınırlayıcıdır.
17. Altı küme en iyisi mi? Böyle bir sonuç çıkarmadım. Altı keşif için sabitlenmiş bir parametredir.
18. Siluet 0,0132 ne anlatır? Tipik ürünün kendi grubu ve komşu gruba uzaklıkları birbirine yakın.
19. Kategori etiketi nasıl üretildi? Kaynak kategori dizisinde çok dilli kökler arandı. İlk eşleşme seçildi, belirsizler sınıflandırmadan çıkarıldı.
20. Neden Random Forest? Birden fazla karar ağacı doğrusal olmayan içerik etkileşimlerini öğrenebilir.
21. Veri sızıntısını nasıl önledin? Aynı öğe kümesi tek grupta kaldı. TF-IDF eğitimde öğrenildi. Ürün adı, kategori ve marka modele verilmedi.
22. Makro F1 neden gerekli? Sınıfların F1 değerlerini eşit ağırlıkla ortalar, küçük sınıfları görünür kılar.
23. Kesinlik ile duyarlılık nasıl ayrılır? Kesinlik pozitif tahminlerin, duyarlılık gerçek pozitif örneklerin ne kadarının doğru yakalandığını gösterir.
24. Hangi iki kategori karıştı? Saçtan yıkanmaya 59, yıkanmadan saça 43 hata var.
25. Isolation Forest neden kullanıldı? Etiketli hata örneği yok. Rastgele kesmelerle erken ayrılan kayıtları incelemeye taşır.
26. %1 aykırılık gerçek hata oranı mı? Hayır. İnceleme kapasitesi için seçilen eşiktir.
27. Kruskal–Wallis neden uygun? İkiden fazla grup ve çarpık sayımlar için sıra temelli karşılaştırma sağlar. Bağımsızlık varsayımı yine gereklidir.
28. Anlamlılık hangi markaların farklı olduğunu kanıtlar mı? Hayır. Düzeltilmiş ikili testlere ve kategori bileşimini denetlemeye ihtiyaç var.
29. RAM nasıl sınırlandı? Seyrek TF-IDF, float32, iki orman işçisi, örneklem silueti ve tek sorguluk kosinüs kullanıldı.
30. Neden Trendyol eklenmedi? Genel otomatik toplama ve dağıtım izni doğrulanmadı. Satıcı servisleri kendi mağazasıyla sınırlı.