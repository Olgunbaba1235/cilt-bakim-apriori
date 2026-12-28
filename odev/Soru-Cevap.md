# DermaAI • Sunum için 20 soru ve cevap

1. **Araştırma sorusu nedir?** Arşivde daha yüksek fiyatla daha yüksek kullanıcı puanının birlikte görülüp görülmediği ve hangi ürün özelliklerinin birlikte sıklaştığı araştırıldı.

2. **Veri nereden geldi?** 4 Aralık 2026 saat 20.10 tarihli yerel Trendyol ürün arşivinden. Güncel mağaza fiyatı iddiası yoktur.

3. **Örneklem kaç üründen oluşuyor?** 864 ürün kimliği, 290 marka ve 45 alt kategori var. Seçki pazarın tamamını temsil etmeyebilir.

4. **Mükerrer kayıt nasıl tanımlandı?** Anahtar ürün kimliğidir. Tekrarlanırsa son geçerli satır tutulur. Aynı adlı iki Bioderma kaydının kimlikleri farklıdır.

5. **Veri doğrulaması nasıl yapılıyor?** Zorunlu metinler, tarih, kimlik, pozitif fiyat, 0–5 puan ve negatif olmayan tam sayı değerlendirme adedi kontrol edilir.

6. **Neden medyan kullanıldı?** Sıralı fiyatların ortasındaki iki değerin ortalaması 389,90 TL’dir. Uç değerler aritmetik ortalamayı daha çok etkiler.

7. **Ortalama fiyat nasıl bulundu?** Fiyatlar toplamı 864’e bölündü. Yuvarlanmış sonuç 621,80 TL.

8. **Marka puanı nasıl hesaplanır?** Puanı bulunan ürünlerin ortalamasıdır. Her ürünün ağırlığı eşittir. Değerlendirme sayısıyla ağırlıklandırma farklı bir soruya yanıt verir.

9. **En çok değerlendirilen en çok satılan mıdır?** Satış sayıları bilinmiyor. Her satın alan değerlendirme bırakmayabilir.

10. **Beş puan güvenilirlik garantisi mi?** Hayır. Vichy güneş kremi 10 değerlendirmede 5 puan almış. Alt sınırı yükselterek daha çok değerlendirilenleri karşılaştırabiliriz.

11. **Fiyat-performans neyi ölçer?** 100 × puan / TL, 100 TL başına düşen puandır. Küçük ambalaj avantajı doğabilir. Klinik etki ölçülmez.

12. **Pearson katsayısı ne anlama geliyor?** −0,026 civarındaki değer zayıf doğrusal ilişki gösterir. Doğrusal olmayan ilişkiler yine de mümkün.

13. **Neden nedensellik kurulamıyor?** Fiyat deneysel olarak değiştirilmedi. Marka, içerik ve ürün hacmi iki ölçümü birden etkileyebilir.

14. **Apriori işlemi nedir?** Her ürünün marka, alt kategori, fiyat grubu ve varsa puan grubundan oluşan özellik kümesidir. Müşteri sepeti yoktur.

15. **Apriori nasıl hız kazanır?** Bir küme seyrekse onu içeren her daha büyük küme de seyrektir. Sık tekillerden ikililer üretip burada duruyoruz.

16. **Destek nedir?** Hem bakım seti hem medyanın üzerinde fiyatlı 98 ürünün tüm 864 ürüne oranı yaklaşık %11,34’tür.

17. **Güven nedir?** Bakım seti olan 108 üründen 98’i medyanı aşıyor. Bu yön için güven %90,74’tür. Ters yönde payda 429 olur.

18. **Lift ne anlatır?** %90,74’ü tüm ürünlerdeki 429/864 oranına böleriz. 1,83 değeri setlerde medyanı aşma oranının genel oranın 1,83 katı olduğunu gösterir.

19. **Eşikler neden %5 ve %60?** İlk eşik tek tük örnekleri eler. İkincisi koşul grubunun çoğunda görülen sonuçları seçer. Bunlar araştırma tercihleridir, istatistiksel anlamlılık testi değildir.

20. **Fiyat eğilimi nasıl ölçülebilir?** Aynı ürün kimliğinin farklı tarihlerde karşılaştırılabilir fiyatları gerekir. Tek günlük görüntü değişimi ölçemez.
