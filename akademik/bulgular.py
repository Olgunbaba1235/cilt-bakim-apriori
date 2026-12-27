from pathlib import Path
from contextlib import closing
import sqlite3
import json

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'merkez.db'


def read():
    with closing(sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)) as c:
        a = json.loads(c.execute('select json from sonuc').fetchone()[0])
        rules = c.execute('select * from kurallar order by lift desc, oncul').fetchall()
        top = c.execute('select ad,adet,Aykırılık,inci from urun order by Aykırılık desc limit 10').fetchall()
        def name(i):
            return c.execute('select ad from urun where adet>=3 order by barkod limit 1 offset ?', (i,)).fetchone()[0]
        near = {name(i):v for i,v in a['near']}
        seed = name(a['seed'])
    n = a['n']
    m = a['metrics']
    avg = m['macro avg']
    p = a['profiles']
    lab = a['train']+a['test']
    x,y,b,s,f,l = rules[0]
    pair,u,v = a['pairs'][0]
    cat,brand = a['cat_test'],a['brand_test']
    cards = [
        ('En sık hangi içerikler kullanılıyor?', 'Ürün başına tekil sayım', n,
         ', '.join(f'{k} {z} (%{100*z/n:.1f})' for k,z in list(a['freq'].items())[:3]),
         'Su ve gliserin bu örneklemde yaygın. Her bileşen ürün başına en çok bir oy alır.',
         'Beyan sıklığı konsantrasyonu göstermez. Dil ve yazım farklılıkları kalabilir.',
         'Ürün sayısı',dict(list(a['freq'].items())[:10])),
        ('Hangi içerikler birlikte görülüyor?', 'Apriori ve FP-Growth', n,
         f'{x} → {y} için {b} ürün, destek {s}, güven {f}, lift {l}. İki yöntem {a["fp"]} çiftte aynı sayıyı verdi.',
         'Lift, öncül varken sonuç bileşeninin genel sıklığına göre kaç kat sık görüldüğünü gösterir.',
         'Yalnız en az %3 destekli çiftler. Birliktelik nedensellik veya güvenlik kanıtı sağlamaz.',
         'Lift',{r[0]+' → '+r[1]:r[5] for r in rules[:8]}),
        ('İçerikler kategoriye göre nasıl değişiyor?', 'Kategori içi oranlar', lab,
         f'Ağız bakımında sodium saccharin {p["Ağız bakımı"][2]["sodium saccharin"]}/{p["Ağız bakımı"][0]}, deodorantta parfum {p["Deodorant"][2]["parfum"]}/{p["Deodorant"][0]}.',
         'Ağız bakımında tatlandırıcı öne çıkıyor. Grafik her sınıfta en sık beyan edilen bileşeni gösterir.',
         'Etiketler kaynak kategori metninden türetildi. Birden çok eşleşmede ilk sınıf kullanıldı.',
         'Sınıf içinde yüzde',{k+' · '+next(iter(t)):round(100*max(t.values())/z,1) for k,(z,_,t) in p.items()}),
        ('Ürünler nasıl kümeleniyor?', 'TF-IDF ve K-Means', n,
         f'6 küme, 2.000 ürünlük örnekte siluet {a["sil"]:.4f}. En büyük küme {max(t[0] for t in a["clusters"].values())} ürün.',
         'Küme merkezleri farklı içerikleri öne çıkarıyor. Sıfıra yakın siluet, kümelerin büyük ölçüde örtüştüğünü gösteriyor.',
         'Altı grup keşif için seçildi. Doğal segmentlerin varlığı doğrulanmadı.',
         'Kümedeki ürünler',{k+' · '+t[1][0]:t[0] for k,t in a['clusters'].items()}),
        ('İçeriklerden kategori tahmin edilebilir mi?', 'Random Forest · grup ayrımlı test',lab,
         f'{a["train"]} eğitim ve {a["test"]} test. Doğruluk {m["accuracy"]:.3f}, makro kesinlik {avg["precision"]:.3f}, duyarlılık {avg["recall"]:.3f}, F1 {avg["f1-score"]:.3f}.',
         f'En yaygın sınıfı seçen referansın doğruluğu {a["base"]:.3f}. İçerikler tahmine katkı sağlıyor.',
         'Tek test bölümü kullanıldı. Yakın formüller ve aynı markalar iki bölümde de bulunabilir.',
         'Sınıf F1',{k:round(m[k]['f1-score'],3) for k in a['classes']}),
        ('Hangi markaların profilleri benziyor?', 'Ortalama TF-IDF ve kosinüs',a['bn'],
         f'{a["brands"]} marka etiketi içinde en yakın çift {u} ve {v} ({pair:.3f}).',
         'Ürün vektörlerinin marka ortalamaları karşılaştırıldı. Ortak içerik örüntüsü yönleri yakınlaştırıyor.',
         'En az 30 ürün şartı küçük markaları dışarıda bırakır. Ürün gamı ve çoklu marka etiketleri sonucu etkiler.',
         'Kosinüs',{i+' / '+j:round(z,3) for z,i,j in a['pairs'][:7]}),
        ('Hangi kombinasyonlar alışılmadık?', 'Isolation Forest', n,
         f'{a["atypical"]} aday. İlk sırada {top[0][0]} ({top[0][1]} öğe). Örnek birliktelik: '+', '.join(json.loads(top[0][3])[:4])+'.',
         'Uzun listeler ve birden çok ürünü birleştiren setler aykırı görünebilir. Önce etiket doğrulanmalı.',
         'Üst %1 inceleme için seçildi. Skor tehlike, sahtecilik veya hata olasılığı vermez.',
         'Karar eşiğinin üzerindeki skor',{str(i+1)+' · '+r[0][:22]:round(r[2],5) for i,r in enumerate(top[:7])}),
        ('Çeşitlilik kategorilere göre değişiyor mu?', 'Tekil içerik sayısı ve medyan',lab,
         f'Güneş ürünlerinde medyan {p["Güneş"][1]:g}, ağız bakımında {p["Ağız bakımı"][1]:g} öğe.',
         'Güneş grubunda tipik beyan listesi daha uzun. Medyan çok uzun listelerin etkisini sınırlar.',
         'Çeşitlilik ölçüsü tekil metin öğesi sayısıdır. Eksik etiketler ve setler fark yaratabilir.',
         'Medyan öğe sayısı',{k:t[1] for k,t in p.items()}),
        ('Benzer içerikli alternatif bulunabilir mi?', 'TF-IDF ve kosinüs benzerliği',n,
         f'{seed} için ilk eşleşme {next(iter(near))} ({max(near.values()):.3f}).',
         'Aynı kategori içinde ortak ve ayırt edici içerikler puanı yükseltir. Düşük skorlar zayıf eşleşmelerdir.',
         'Miktar, tolerans ve performans bilinmiyor. Liste yalnızca içerik karşılaştırması sağlar.',
         'Kosinüs',near),
        ('Marka ve kategori çeşitlilikle ilişkili mi?', 'İki Kruskal–Wallis testi',lab,
         f'Kategori H={cat["H"]:.1f}, p={cat["p"]:.2g}. Marka (n={a["bn"]}) H={brand["H"]:.1f}, p={brand["p"]:.2g}.',
         'İki test de Bonferroni sınırı 0,025 altında. Grupların içerik sayısı dağılımları farklılaşıyor.',
         'Ayrı testler bağımsız marka etkisini belirlemez. Tekrarlanan formüller bağımsızlık varsayımını zayıflatabilir.',
         'Sıra temelli etki (H−k+1)/(N−k)',{'Kategori':round(cat['epsilon'],4),'Marka':round(brand['epsilon'],4)})]
    return a,cards,rules,top
