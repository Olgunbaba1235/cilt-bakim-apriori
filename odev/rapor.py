from io import BytesIO
import os
from pathlib import Path
from textwrap import wrap
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from analiz import group, num, comments


def excel(df, rules, source):
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in [
        ("Bulgular", [[s] for s in [source,*comments(df,rules),"Fayda = 100 × puan / fiyat (TL)"]]),
        *[(title,[list(frame.columns),*frame.itertuples(index=False,name=None)]) for title,frame in
          [("Ürünler",df),("Markalar",group(df,"Marka")),("Kategoriler",group(df,"Kategori")),("Apriori",rules)]]]:
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(list(row))
        ws.freeze_panes="B2"
        ws.auto_filter.ref=ws.dimensions
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = 110 if name=="Bulgular" else min(
                70,max(17,max(len(str(c.value)) for c in col)+3))
            col[0].fill=PatternFill("solid",fgColor="126650")
            col[0].font=Font(color="FFFFFF",bold=True)
            for cell in col:
                if isinstance(cell.value,str):
                    cell.data_type="s"
                elif isinstance(cell.value,float):
                    cell.number_format="0.0000"
    buf=BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf(sections):
    directory=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
    for style,file in [("A","arial.ttf"),("B","arialbd.ttf")]:
        pdfmetrics.registerFont(TTFont(style,str(directory/file)))
    buf=BytesIO()
    c=Canvas(buf,pagesize=(595,842))
    c.setTitle("DermaAI • Trendyol arşiv analizi")
    for i,(title,lines,bars) in enumerate(sections,1):
        c.setFillColorRGB(.87,.96,.91)
        c.rect(0,736,595,106,fill=1,stroke=0)
        c.setFillColorRGB(.04,.32,.25)
        c.setFont("B",11)
        c.drawString(40,807,"DERMA AI     /     TRENDYOL     •     KOZMETİK VE CİLT BAKIMI")
        c.setFont("B",21)
        c.drawString(40,763,title)
        c.setFont("A",11)
        y=698
        for line in lines:
            for part in wrap(line,82):
                c.drawString(40,y,part)
                y-=17
            y-=13
        if bars:
            peak=max(bars.values()) or 1
            for label,value in bars.items():
                c.drawString(40,y,str(label)[:30])
                w=230*value/peak
                c.rect(235,y-2,w,11,fill=1,stroke=0)
                c.drawString(475,y,num(value))
                y-=26
        if y<25:
            raise ValueError("Sayfa sınırı aşıldı")
        c.drawString(40,24,f"DermaAI    /    Ürün araştırması                                             {i}  /  {len(sections)}")
        c.showPage()
    c.save()
    return buf.getvalue()


def summary(d,rules,source):
    return pdf([("Araştırma bulguları",[source,*comments(d,rules),
        "Her ürün bir işlemdir. Apriori özelliklerin birlikte görülmesini ölçer. Satış ve sepet bilgisi yoktur.",
        "Ürün sayısına göre ilk beş kategori"],d.Kategori.value_counts().head().to_dict()),
        ("Fiyat ve puan",[source,"Fayda = 100 × puan / fiyat. Aynı kategoride ve benzer hacimde yorumlayın.",
        "En çok değerlendirilen beş ürün"]+[
            f"{r.Marka[:32]} • {r.Ürün[:74]} • {num(r.Fiyat)} TL • {num(r.Puan)} puan • {r.Değerlendirme} değerlendirme"
            for r in d.nlargest(5,"Değerlendirme").itertuples()],{})])
