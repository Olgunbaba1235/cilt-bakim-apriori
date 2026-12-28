"""Depo kökünde tarayıcı kontrolünden sonra çalıştırılır."""
import json
import re
from math import isclose
from statistics import mean, median, correlation
from openpyxl import load_workbook
from pypdf import PdfReader
from pptx import Presentation
from analiz import ROOT, ARCHIVE, read, apriori, group

data=ARCHIVE.read_bytes()
d,date,bad,dup=read(data)
assert (len(d), d.Marka.nunique(), d.Kategori.nunique(),bad,dup)==(864,290,45,0,0)
records=[json.loads(x)["urun"] for x in data.splitlines()]
prices=[p["price"]["current"] for p in records]
scores=[p["ratingScore"]["averageRating"] for p in records]
assert isclose(mean(prices),d.Fiyat.mean()) and median(prices)==389.9
assert isclose(correlation(prices,scores),d.Fiyat.corr(d.Puan))
assert max(scores)==d.Puan.max()==5 and d.Değerlendirme.max()==86421
assert all(isclose(100*s/p,v) for p,s,v in zip(prices,scores,d.Fayda))
for key in ["Marka","Kategori"]:
    for r in group(d,key).itertuples():
        f=d[d[key]==getattr(r,key)]
        assert len(f)==r.Adet and isclose(mean(f.Fiyat),r.Ortalama)
        assert median(f.Fiyat)==r.Medyan and isclose(mean(f.Puan),r.Puan)
        assert sum(f.Değerlendirme)==r.Değerlendirme
print("864 ürün ve 335 grup doğrulandı")
rules=apriori(d)
assert len(rules)==7 and rules.iloc[0].Birlikte==98
def match(field):
    if " · " in field:
        name,val=field.split(" · ",1)
        return d[name]==val
    return {"Fiyat ≤ medyan":d.Fiyat<=389.9,"Fiyat > medyan":d.Fiyat>389.9,
            "Puan ≥ 4,5":d.Puan>=4.5,"Puan < 4,5":d.Puan<4.5}[field]
for row in rules.itertuples():
    x,y=match(row.Koşul),match(row.Sonuç)
    assert (x&y).sum()==row.Birlikte and isclose((x&y).mean(),row.Destek)
    assert isclose(y[x].mean(),row.Güven) and isclose(y[x].mean()/y.mean(),row.Lift)
assert apriori(d,1,1).empty
assert read(data.rstrip()+b"\n"+data.splitlines()[0]+b"\n{}")[2:]==(1,1)
print("7 kural, yüksek eşik, eksik ve mükerrer satır doğrulandı")
base=ROOT.parent/"backups"/"odev2812"
wb=load_workbook(base/"DermaAI.xlsx")
assert [s.max_row for s in wb]==[7,865,291,46,8]
assert wb["Ürünler"]["B2"].value==d.iloc[0].Ürün
assert isclose(wb["Apriori"]["F2"].value,rules.iloc[0].Lift)
for path,count in [(base/"DermaAI.pdf",2),(ROOT/"Proje-Raporu.pdf",6)]:
    doc=PdfReader(path)
    assert len(doc.pages)==count
    content="".join(p.extract_text() for p in doc.pages)
    assert all(t in content for t in ["ürün","değerlendirme","389,90","864"])
deck=Presentation(ROOT/"Sunum.pptx")
assert len(deck.slides)==10
for slide in deck.slides:
    assert all(s.left+s.width<=deck.slide_width and s.top+s.height<=deck.slide_height for s in slide.shapes)
assert len(re.findall(r"^\d+\. ",(ROOT/"Soru-Cevap.md").read_text("utf8"),re.M))==20
print("Excel, PDF, rapor, slayt ve sorular doğrulandı")
