"""Windows üzerinde aynı bulgulardan rapor ve slayt üretimi."""
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from docx import Document
from docx.shared import Inches as DI, Pt as DP, RGBColor as DC
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import simpleSplit,ImageReader
from akademik.bulgular import ROOT,read

out = ROOT/'belgeler'
out.mkdir(exist_ok=True)
a,cards,_,_=read()
author='Olgun Dağdelen'
uni='Aydın Adnan Menderes Üniversitesi'
program='Yapay Zeka Operatörlüğü'
navy='122D44'
teal='08766D'
font='C:/Windows/Fonts/arial.ttf'
bold='C:/Windows/Fonts/arialbd.ttf'
pdfmetrics.registerFont(TTFont('A',font))
pdfmetrics.registerFont(TTFont('B',bold))
refs=[
'Agrawal, R. ve Srikant, R. (1994). Fast Algorithms for Mining Association Rules. VLDB, 487–499. https://www.vldb.org/conf/1994/P487.PDF',
'Han, J., Pei, J. ve Yin, Y. (2000). Mining Frequent Patterns without Candidate Generation. SIGMOD. https://doi.org/10.1145/342009.335372',
'Breiman, L. (2001). Random Forests. Machine Learning 45, 5–32. https://doi.org/10.1023/A:1010933404324',
'Liu, F. T., Ting, K. M. ve Zhou, Z. H. (2008). Isolation Forest. ICDM. https://doi.org/10.1109/ICDM.2008.17',
'Pedregosa, F. ve diğerleri (2011). Scikit-learn: Machine Learning in Python. JMLR 12, 2825–2830. https://www.jmlr.org/papers/v12/pedregosa11a.html',
'Kruskal, W. H. ve Wallis, W. A. (1952). Use of Ranks in One-Criterion Variance Analysis. JASA 47, 583–621. https://doi.org/10.1080/01621459.1952.10483441',
'Open Beauty Facts. 13.12.2026 kesiti. https://world.openbeautyfacts.org • Türetilmiş veritabanı ODbL 1.0 https://opendatacommons.org/licenses/odbl/1-0/'
]
methods=[
'Ürün barkodu gözlem birimidir. Her metin öğesini ürün içinde bir kez saymak uzun listelerin ve tekrarlı beyanların ağırlığını sınırlar. Virgül, noktalı virgül ve madde işaretleri ayrıştırılır. Su, gliserin ve parfüm için sınırlı eş ad sözlüğü kullanılır.',
'Apriori [1] seyrek tekilleri eler ve kalan çiftleri sayar. FP-Growth [2] aynı işlemleri ortak önek ağacında sıkıştırır ve koşullu önekleri tarar. İki yöntem de ikili kümelerde durur. Destek P(A∩B), güven P(B|A), lift P(B|A)/P(B). Güven için ek alt sınır yok.',
'Yalnız kategori alanındaki çok dilli kökler sıralı kurallarla sekiz gruba atanır. Belirsiz etiketler karşılaştırmadan çıkarılır. Ürün adı ve marka sınıflandırma girdisine alınmaz. Bu seçim etiket bilgisinin doğrudan modele taşınmasını önler.',
'TF-IDF yaygın öğelerin ağırlığını azaltır. L2 ölçekli seyrek ürün vektörleri Öklid uzaklığında K-Means ile gruplanır [5]. Beş başlangıç ve sabit 42 tohumu kullanılır. Siluet, grup içi uzaklığı en yakın diğer grupla karşılaştırır.',
'Random Forest [3] doğrusal olmayan etkileşimleri 120 ağaçla öğrenir. Sınıf ağırlıkları her örneklemde dengelenir. StratifiedGroupKFold beş bölümünün ilki testtir. Özdeş öğe kümeleri ayrılmaz. Sözlük ve IDF yalnız eğitimde, en az üç belgede görülen öğelerden öğrenilir.',
'En az 30 ürünlü marka etiketleri için ürün vektörlerinin aritmetik ortalaması alınır. Kosinüs nokta çarpımını iki normun çarpımına böler. Bu ölçü marka başına kayıt sayısından çok içerik dağılımına odaklanır.',
'Isolation Forest [4] rastgele bölmelerle kısa yoldan ayrılan kayıtları bulur. En az 30 belgede görülen öğeler, 100 ağaç ve %1 kontaminasyon kullanıldı. Grafikte karar fonksiyonunun negatifi gösterilir. Pozitif değer inceleme eşiğini aşar.',
'Tekil içerik sayısı etiket uzunluğunun yaklaşık ölçüsüdür. Her kategori için ürün bazında ortadaki değer hesaplanır. Sıralama ve miktar dikkate alınmaz. Yazım hataları çeşitliliği yükseltebilir.',
'Tam matris kurmak yerine bir ürünün TF-IDF vektörü katalogla karşılaştırılır. Aynı barkod dışarıda kalır. Aynı sınıftaki en yüksek altı pozitif kosinüs puanı gösterilir. Ortak liste eşleşmenin yorumlanmasına yardımcı olur.',
'Kruskal–Wallis [6] çarpık sayım verilerini sıralar üzerinden karşılaştırır. Kategori için 7, marka için 73 serbestlik derecesi vardır. İki test için aile düzeyi 0,05 seçildi. Etki özeti (H−k+1)/(N−k) ile hesaplandı. İkili farklar ayrıca sınanmadı.'
]
(out/'Algoritmalar.md').write_text('\n\n'.join('## '+r[1]+'\n'+t for r,t in zip(cards,methods))+'\n\n'+'\n\n'.join(refs),'utf8')
pages=[
('Kozmetik ürünlerinde içerik örüntüleri',[author,uni,program,'DermaAI  •  Veri Madenciliği  /  27 Aralık 2026','Amaç, açık ürün beyanlarında birlikte görülen içerikleri bulmak ve ürün kategorisinin içerikten ne kadar iyi tahmin edildiğini ölçmektir.','Özet • 21.068 ürünün analizinde su en sık öğedir. Sınıflandırma doğruluğu %76,6 iken küme ayrışması zayıftır. Bu ayrım, bilinen kategorilerin öğrenilebilmesi ile doğal grupların keşfinin farklı sorular olduğunu gösterir.'],None),
('Kaynak ve kapsam',['Open Beauty Facts • 13 Aralık 2026 • ODbL 1.0 / DbCL 1.0','Topluluk beyanları farklı dillerde ve farklı ayrıntı düzeylerinde girilmiş. Örneklem Türkiye pazarını temsil etmiyor.','Trendyol için genel tarama ve dağıtım yetkisi doğrulanamadı. Karantinadaki 864 kayıt dışarıda. Fiyat, puan, satış ve yorum çıkarımı yapılmadı.','Veri kaynağı [7]. Yerel kayıtta toplama tarihi ve kaynak ürün bazında korunur. İzin matrisi LISANS.md dosyasındadır.'],None),
('Veri nasıl daraldı?',['82.896 ham satırdan 29.000 satır biçim, ad veya barkod denetiminde elendi. Kabul edilen barkodlar benzersiz.','30.378 üründe içerik, 11.105 üründe marka, 27.506 üründe kategori eksik. İletişim benzeri metin temizliğinde dört içerik alanı daha boşaldı.','En az üç farklı öğe şartı kısa ve belirsiz listeleri sınırlar. Gerçek tek bileşenli ürünler de dışarıda kalır. 1.302 tekrarlı formül farklı barkodlarla korundu.','Şekil • Kademeli örneklem büyüklükleri'],{'Ham satır':82896,'Katalog':53896,'Beyan':23518,'Analiz':21068,'Etiketli':7749})]
for i,(q,m,n,v,t,l,unit,ch) in enumerate(cards):
    pages.append((q,[m+f'   /   n = {n}',v,t,methods[i],l,'Şekil • '+unit],ch))
pages += [('Sonuç ve tartışma',['Etiketli örneklemde model, çoğunluk sınıfı referansını yaklaşık 53 yüzde puan geçti. Saç grubunda 59 ürün yıkanma grubuna, ters yönde 43 ürün saç grubuna atandı. Benzer temizleme bileşenleri olası bir açıklamadır.','Siluetin düşüklüğü, gözlenen kümeleri bağımsız pazar segmentleri olarak yorumlamayı desteklemiyor. Ürün setleri ve yazım farklılıkları aykırılıkları etkiliyor.','Sonraki çalışmada bağımsız uzman etiketleri, marka bazında ayrılmış doğrulama ve yinelenen formüllere duyarlılık analizi önerilir.'],None),
('Kaynakça ve veri atfı',refs,None)]
assert len(pages)==15

def graph(values):
    img=Image.new('RGB',(1500,650),'#F2F7F7')
    pen=ImageDraw.Draw(img)
    ft=ImageFont.truetype(font,29)
    for i,(label,z) in enumerate(values.items()):
        y=int(605*(i+.5)/len(values))+18
        while pen.textlength(label,font=ft)>527:
            label=label[:-2]+'…'
        pen.text((24,y),label,font=ft,fill='#'+navy,anchor='lm')
        w=int(735*z/max(values.values()))
        pen.rounded_rectangle((563,y-15,564+w,y+15),6,fill='#'+teal)
        pen.text((1318,y),str(z),font=ft,fill='#'+navy,anchor='lm')
    b=BytesIO()
    img.save(b,'PNG')
    return b.getvalue()

doc=Document()
doc.core_properties.author=author
doc.styles['Normal'].font.name='Arial'
doc.styles['Normal'].font.size=DP(11)
section=doc.sections[0]
section.top_margin=section.bottom_margin=DI(.72)
section.left_margin=section.right_margin=DI(.8)
section.footer.paragraphs[0].text='DermaAI    /    Olgun Dağdelen     •     Open Beauty Facts    /    ODbL 1.0'
pdf=canvas.Canvas(str(out/'Rapor.pdf'),pagesize=(595,842))
pdf.setAuthor(author)
pdf.setTitle('DermaAI • Kozmetik ürünlerinde içerik örüntüleri')
deck=Presentation()
deck.slide_width,deck.slide_height=Inches(13.333),Inches(7.5)
deck.core_properties.author=author
speech=[]
def box(x,y,w,h,text,size,color=navy,heavy=False):
    tf=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h)).text_frame
    tf.word_wrap=True
    tf.text=text
    for p in tf.paragraphs:
        p.font.name='Arial'
        p.font.size=Pt(size)
        p.font.bold=heavy
        p.font.color.rgb=RGBColor.from_string(color)
        p.space_after=Pt(9)

for j,(title,lines,ch) in enumerate(pages):
    pic=graph(ch) if ch else None
    if j: doc.add_page_break()
    doc.add_paragraph(f'DERMAAI     /     ARAŞTIRMA     •     {j+1:02}')
    doc.add_heading(title,1)
    pdf.setFillColor('#'+teal)
    pdf.setFont('B',11)
    pdf.drawString(45,787,f'DERMAAI     /     VERİ MADENCİLİĞİ                                      {j+1:02}   /   15')
    pdf.setFillColor('#'+navy)
    y=739
    for ix,line in enumerate([title]+lines):
        if ix:doc.add_paragraph(line)
        face,size=('B',21) if ix==0 else ('A',11)
        pdf.setFont(face,size)
        for s in simpleSplit(line,face,size,502):
            pdf.drawString(45,y,s)
            y-=size+5
        y-=12
    if pic:
        doc.add_picture(BytesIO(pic),width=DI(6.35))
        pdf.drawImage(ImageReader(BytesIO(pic)),45,y-211,width=490,height=212)
        y-=211
    assert y>36,(j,y)
    pdf.setFont('A',9)
    pdf.drawString(45,30,'Olgun Dağdelen     •     Open Beauty Facts     /     ODbL 1.0')
    pdf.showPage()
    slide=deck.slides.add_slide(deck.slide_layouts[6])
    box(.64,.33,11.8,.5,f'DERMAAI    /    VERİ MADENCİLİĞİ                                       {j+1:02}   /   15',14,teal,True)
    box(.64,1,12,1.2,title,30 if len(title)<48 else 26,navy,True)
    if pic:
        slide.shapes.add_picture(BytesIO(pic),Inches(5.8),Inches(2.45),width=Inches(7))
        box(5.8,5.65,6.9,.7,lines[-1],15,teal,True)
        box(.64,2.12,5,4.6,'\n'.join(lines[:3]),17 if j!=2 else 15)
    else:
        body=lines[:4] if j==0 else lines
        if j==14:body=[v.split('https')[0] for v in lines]
        box(.65,2.2,11.95,4.4,'\n'.join(body),15 if j==14 else 19)
    box(.65,6.88,12,.4,'Olgun Dağdelen    /    Aydın Adnan Menderes Üniversitesi                         Open Beauty Facts  •  ODbL 1.0',12,teal)
    talk=('Merhaba, ben Olgun Dağdelen. '+lines[4] if j==0 else
          'Çalışmamı Open Beauty Facts verisi ve burada listelenen yöntem yayınlarıyla hazırladım. Teşekkür ederim, sorularınızı alabilirim.' if j==14 else
          ' '.join(lines[1:-1]) if 3<=j<=12 else ' '.join(lines[:3]))
    slide.notes_slide.notes_text_frame.text=talk
    speech.append(f'## {j+1}. {title}\n\n'+talk)
doc.add_page_break()
doc.add_heading('Ek • Karışıklık matrisi',1)
doc.add_paragraph('Satırlar gerçek, sütunlar tahmin edilen sınıftır. Sıra aşağıdaki numaraları izler.')
table=doc.add_table(rows=9,cols=9)
table.style='Table Grid'
for i,label in enumerate(a['classes']):
    doc.add_paragraph(f'{i+1}   {label}')
    table.cell(0,i+1).text=table.cell(i+1,0).text=str(i+1)
    for k,z in enumerate(a['matrix'][i]):
        table.cell(i+1,k+1).text=str(z)
pdf.setFont('B',18)
pdf.drawString(45,760,'Ek • Karışıklık matrisi')
pdf.setFont('A',11)
pdf.drawString(45,725,'Satırlar gerçek sınıfı, sütunlar tahmini gösterir. Sütunlar satır sırasını izler.')
for i,label in enumerate(a['classes']):
    pdf.drawString(45,660-i*32,str(i+1)+'   '+label)
    for k,z in enumerate(a['matrix'][i]):
        pdf.drawString(185+k*45,660-i*32,str(z))
        if not i:pdf.drawString(185+k*45,690,str(k+1))
pdf.showPage()
pdf.save()
doc.save(out/'Rapor.docx')
deck.save(out/'Sunum.pptx')
(out/'Konusma.md').write_text('\n\n'.join(speech),'utf8')
