"""Arşive özgü teslim belgelerini yeniden üretir."""
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from analiz import ROOT, ARCHIVE, read, apriori, group
from rapor import pdf

d,date,bad,dup=read(ARCHIVE.read_bytes())
rules=apriori(d)
assert (len(d),date,bad,dup,len(rules))==(864,"04.12.2026",0,0,7)
cats=group(d,"Kategori").head()
brands=d.Marka.value_counts().head().to_dict()
prices=dict(zip(cats.Kategori,cats.Medyan))
counts=dict(zip(cats.Kategori,cats.Adet))
slides=[
("DermaAI • Trendyol incelemesi",
 ["Kozmetik ve cilt bakımı ürünlerinde daha yüksek fiyat, daha yüksek kullanıcı puanıyla birlikte mi görülüyor?",
 "04.12.2026 tarihli arşivde 864 ürün, 290 marka ve 45 alt kategori incelendi."],{}),
("Kaynak ve kapsam",
 ["Trendyol arşivindeki her satır bir ürün kaydıdır. En geniş beş alt kategorinin ürün sayıları aşağıda yer alıyor.",
 "Bu seçki tüm Trendyol kataloğunu temsil etmeyebilir."],counts),
("Veri temizleme",
 ["Kimlik, ürün adı, marka, kategori, pozitif fiyat, puan aralığı ve değerlendirme sayısı denetlendi.",
 "864 farklı kimlik bulundu. Geçersiz satır yok. Aynı adlı iki Bioderma kaydı farklı kimlik ve değerlendirmeler taşıdığı için korundu."],{}),
("Analiz nasıl çalışıyor?",
 ["Python ve pandas kayıtları grupluyor. Streamlit filtreleri değiştirince Plotly grafikleri ve hesaplar yenileniyor.",
 "Her ürün ortalamaya bir kez giriyor. En az değerlendirme filtresi küçük örneklemleri ayırmaya yardımcı oluyor."],{}),
("Ortalama mı, medyan mı?",
 ["Ortalama 621,80 TL. Medyan 389,90 TL. 8.900 TL’ye kadar çıkan fiyatlar ortalamayı yukarı çekiyor.",
 "En geniş beş kategoride medyan fiyatlar (TL)"],prices),
("Markalar nasıl dağılıyor?",
 ["The Purest Solutions 37 ürünle ilk sırada. NIVEA 31 ürünle onu izliyor.",
 "Grafik arşivdeki ürün sayısını gösterir. Pazar payı veya satış hacmi bu veriden çıkarılamaz."],brands),
("Puanı yorumlarken",
 ["Cream Co. nemlendirici 86.421 değerlendirme aldı. Vichy’nin 5 puanlı güneş kreminde yalnız 10 değerlendirme var.",
 "Fiyat-performans için 100 × puan / fiyat kullanıldı. Düşük fiyat bu oranı yükseltir. Hacim ve ürün türü benzer olmalı."],{}),
("Fiyat ile puan ilişkisi",
 ["Pearson katsayısı yaklaşık −0,03. Bu örneklemde fiyat ve puan arasında belirgin doğrusal ilişki görülmüyor.",
 "Kategoriler farklı ihtiyaçlara hitap eder. Kategori filtresiyle sonucu tekrar incelemek gerekir. Korelasyon nedensellik göstermez."],{}),
("Apriori • 108 setin 98’i",
 ["İşlem bir üründür. Cilt bakım seti ise fiyatın medyanı aşması kuralında destek 98/864 (%11,34), güven 98/108 (%90,74).",
 "Tüm ürünlerde 429/864 medyanın üzerindedir. Güven bu orana bölündüğünde lift 1,83 çıkar. Bu bir sepet ilişkisi değildir."],{}),
("Sonuç ve sınırlılıklar",
 ["Fiyat karşılaştırmasına aynı kategorinin medyanıyla başlayın. Puanı değerlendirme sayısıyla birlikte okuyun.",
 "Tek günlük arşiv fiyat değişimini ölçemez. Eğilim analizi için izinli, tekrarlı tarih kayıtları ve eşleşen ürün kimlikleri gerekir."],{})]
assert (d.Fiyat>d.Fiyat.median()).sum()==429
report=[
 ("1   Araştırma amacı ve veri kaynağı",slides[0][1]+slides[1][1]+[
 "Kaynak dosyası 2026-12-04T20-10_trendyol_sst_bestseller.jsonl. Kayıt zamanı 20.10. Fiyat, ürün kartının o andaki current alanıdır. Listeye girme süreci seçilim yanlılığına yol açabilir.",
 "Şekil 1. Ürün sayısı bakımından en geniş alt kategoriler"],counts),
 ("2   Teknolojiler ve veri temizleme",slides[2][1]+slides[3][1]+[
 "Veri sözlüğü. Kimlik liste kaydını ayırır. Marka ve alt kategori gruplama alanlarıdır. Fiyat TL, puan beş üzerinden ortalama, değerlendirme ise kayıt sayısıdır.",
 "Aynı adlı kayıtların kimlikleri 288416323 ve 85152. Her ikisi de 1.499 TL. Liste sayısı benzersiz formül sayısından yüksek olabilir.",
 "Eksik zorunlu alanlar reddedilir. Yinelenen kimlikte son geçerli satır tutulur. Puanı ve değerlendirme sayısı sıfır olan kayıt puan analizine girmez.",
 "ReportLab PDF üretir. Openpyxl, ham değerlerle grup özetlerini Excel sayfalarına yazar."],{}),
 ("3   Fiyat dağılımı ve ürün sıralaması",slides[4][1][:1]+slides[6][1]+[
 "Ortalama fiyatlar, cilt bakım setlerinde 1.430,05 TL ve bakım yağlarında 416,20 TL. Setlerin çoklu içeriği birim fiyat karşılaştırmasını güçleştirir.",
 "Şekil 2. En geniş beş kategoride medyan fiyat (TL)"],prices),
 ("4   Marka karşılaştırması ve korelasyon",slides[5][1]+slides[7][1]+[
 "Pearson r, fiyat ve puanın birlikte değişimini iki standart sapmanın çarpımına göre ölçekler. Sabit bir değişken varsa hesaplanamaz. Puanların üst sınırı ve uç fiyatlar yorumu sınırlar.",
 "Şekil 3. Arşivde en fazla kaydı bulunan beş marka"],brands),
 ("5   Apriori yöntemi ve bulgular",[
 "Her üründe marka, kategori, medyana göre fiyat ve 4,5 eşiğine göre puan etiketleri kullanıldı. Destek eşiği %5 ve güven eşiği %60 olarak seçildi. Böylece en az 44 üründe birlikte görülen, koşul grubunda çoğunluğa ulaşan özellikler raporlandı.",
 "Sık olmayan tekiller elendi. Bir ikilinin desteği bileşenlerinin desteğini aşamayacağından yalnız sık tekillerden ikililer üretildi. Her iki yön sınandı. Her üründe bulunan sonuçlar elendi. Yedi yönlü kural kaldı.",
 *slides[8][1],
 "Destek (support) ortak kayıt oranıdır. Güven (confidence) koşullu orandır. Lift 1 olduğunda sonuç, koşul grubunda genel oranıyla aynı sıklıkta görülür. En yüksek lift seçili eşiklere bağlıdır.",
 "Kontrol örneği. Bakım yağlarının 62/90 kadarı medyan veya altında kaldı. Bu kuralın güveni %68,89 ve lift değeri 1,37 oldu."],{}),
 ("6   Sonuç ve sınırlılıklar",slides[9][1]+[
 "Arşivde medyanı aşan fiyatlar özellikle bakım setlerinde sık. Tüm kategorileri birlikte ele alan korelasyon çok zayıf. Bunlar farklı sorulara yanıt verir.",
 "Değerlendirme sayısı satış değildir. Ürün bileşimi, hacim ve kampanyalar kontrol edilmedi. Bulgular ürün etkinliği hakkında kanıt sunmaz.",
 "Yeniden üretim. Filtreleri boş bırakın, fiyat üst sınırını 8.900 TL ve alt değerlendirme sınırını sıfır seçin. Varsayılan eşiklerle Raporlar sayfasından hesapları indirin.",
 "Yöntem kaynağı. Agrawal, R. ve Srikant, R. (1994). Fast Algorithms for Mining Association Rules. VLDB, 487–499."],{})]
(ROOT/"Proje-Raporu.pdf").write_bytes(pdf(report))
deck=Presentation()
deck.slide_width=Inches(13.33)
deck.slide_height=Inches(7.5)

def box(x,y,w,h,text,size,color="173B35",bold=False):
    shape=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h))
    tf=shape.text_frame
    tf.word_wrap=True
    p=tf.paragraphs[0]
    p.text=text
    p.font.name="Arial"
    p.font.size=Pt(size)
    p.font.bold=bold
    p.font.color.rgb=RGBColor.from_string(color)

for i,(title,lines,bars) in enumerate(slides,1):
    slide=deck.slides.add_slide(deck.slide_layouts[6])
    fill=slide.background.fill
    fill.solid()
    fill.fore_color.rgb=RGBColor.from_string("F1F9F4")
    box(.75,.42,11,.45,f"DERMA AI     /     TRENDYOL                                      04.12.2026     •     {i:02} / 10",15,"147158",True)
    box(.75,1.05,12,.9,title,37,bold=True)
    for j,line in enumerate(lines):
        box(.75,2.15+j*(1.1 if bars else 2.05),11.8,1.95,line,20 if bars else 25)
    for j,(label,v) in enumerate(bars.items()):
        y=4.45+j*.48
        box(.75,y,3.4,.48,label,15)
        w=6*v/max(bars.values())
        shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(4.35), Inches(y+.09), Inches(w), Inches(.25))
        shape.fill.solid()
        shape.fill.fore_color.rgb=RGBColor.from_string("308970")
        shape.line.fill.background()
        box(10.6,y,2,.5,str(v).replace(".",","),16,bold=True)
deck.save(ROOT/"Sunum.pptx")
