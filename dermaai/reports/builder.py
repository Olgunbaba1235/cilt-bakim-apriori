"""Excel ve PDF rapor üretimi. Her rapor veri kaynağını, tarama tarihini ve terminoloji notunu içerir."""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd

from ..analytics import market

FONT_KLASORU = Path(__file__).parent / "fonts"
_TR = str.maketrans({",": ".", ".": ","})
TERIM_NOTU = ("Trendyol satış adedi yayımlamaz. Değerlendirme ve favori sayıları ilgi göstergesidir; satış değildir. "
              "Değerlendirme payı pazar payı değildir.")


def _tablolar(df: pd.DataFrame, kapsam: str) -> dict[str, pd.DataFrame]:
    bolge = market.kategori_ozeti(df, "bolge")
    kat = market.kategori_ozeti(df)
    return {
        "Bölge özeti": bolge,
        "Alt kategori özeti": kat,
        "Fırsat skoru": market.kategori_firsat_skoru(kat)[["yaprak_kategori", "firsat_skoru", "urun", "marka",
                                                          "toplam_degerlendirme", "agirlikli_puan", "lider_marka"]],
        "Marka özeti": market.marka_ozeti(df).head(50),
        "Ürünler": df[["urun_id", "ad", "marka", "bolge", "yaprak_kategori", "fiyat", "liste_fiyati", "birim_fiyat_100",
                       "birim", "puan", "puan_sayisi", "favori_sayisi", "url"]],
    }


def excel_raporu(df: pd.DataFrame, kaynak: dict, kapsam: str = "Tüm bölgeler") -> bytes:
    tablolar = _tablolar(df, kapsam)
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="xlsxwriter") as yaz:
        kitap = yaz.book
        baslik = kitap.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#0B1F3A", "border": 0})
        kapak = pd.DataFrame({"Alan": ["Rapor", "Kapsam", "Veri kaynağı", "Tarama no", "Tarama tarihi", "Robots uyumlu",
                                       "Ürün sayısı", "Not"],
                              "Değer": ["DermaAI Pazar Raporu", kapsam, kaynak.get("kaynak"), kaynak.get("tarama_id"),
                                        kaynak.get("tarih"), "Evet" if kaynak.get("robots_uyumlu") else "Hayır", len(df), TERIM_NOTU]})
        kapak.to_excel(yaz, sheet_name="Kapak", index=False)
        for ad, t in tablolar.items():
            t.to_excel(yaz, sheet_name=ad[:31], index=False)
        for ad in ["Kapak", *[a[:31] for a in tablolar]]:
            sayfa = yaz.sheets[ad]
            veri = kapak if ad == "Kapak" else tablolar[[a for a in tablolar if a[:31] == ad][0]]
            for i, kolon in enumerate(veri.columns):
                sayfa.write(0, i, kolon, baslik)
                genislik = min(60, max(10, int(veri[kolon].astype(str).str.len().quantile(0.9)) + 2 if len(veri) else 12, len(kolon) + 2))
                sayfa.set_column(i, i, genislik)
            sayfa.freeze_panes(1, 0)
    return tampon.getvalue()


def pdf_raporu(df: pd.DataFrame, kaynak: dict, kapsam: str = "Tüm bölgeler", icgoruler: list | None = None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    pdfmetrics.registerFont(TTFont("DejaVu", str(FONT_KLASORU / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(FONT_KLASORU / "DejaVuSans-Bold.ttf")))
    LAC, ZUM = colors.HexColor("#0B1F3A"), colors.HexColor("#10B981")
    h1 = ParagraphStyle("h1", fontName="DejaVu-Bold", fontSize=18, textColor=LAC, spaceAfter=6)
    h2 = ParagraphStyle("h2", fontName="DejaVu-Bold", fontSize=12.5, textColor=LAC, spaceBefore=10, spaceAfter=4)
    p = ParagraphStyle("p", fontName="DejaVu", fontSize=9.5, leading=13)
    kucuk = ParagraphStyle("k", fontName="DejaVu", fontSize=8, leading=10.5, textColor=colors.HexColor("#64748B"))

    def tablo(t: pd.DataFrame, kolonlar: dict[str, str], bicim: dict[str, str] | None = None, n: int = 15):
        bicim = bicim or {}
        satirlar = [list(kolonlar.values())]
        for _, r in t.head(n).iterrows():
            satir = []
            for k in kolonlar:
                v = r[k]
                if pd.isna(v):
                    satir.append("—")
                elif k in bicim:
                    satir.append(bicim[k].format(v).translate(_TR))
                else:
                    satir.append(str(v)[:48])
            satirlar.append(satir)
        tb = Table(satirlar, repeatRows=1)
        tb.setStyle(TableStyle([
            ("FONT", (0, 0), (-1, -1), "DejaVu", 8), ("FONT", (0, 0), (-1, 0), "DejaVu-Bold", 8),
            ("BACKGROUND", (0, 0), (-1, 0), LAC), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
            ("LINEBELOW", (0, 0), (-1, 0), 1, ZUM), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        return tb

    tampon = io.BytesIO()
    doc = SimpleDocTemplate(tampon, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.3 * cm, bottomMargin=1.3 * cm, title="DermaAI Pazar Raporu")
    t = _tablolar(df, kapsam)
    akis = [
        Paragraph("DermaAI Pazar Raporu", h1),
        Paragraph(f"Kapsam: {kapsam} · Kaynak: {kaynak.get('kaynak')} · Tarama #{kaynak.get('tarama_id')} "
                  f"({kaynak.get('tarih')}) · {len(df)} ürün", p),
        Paragraph(TERIM_NOTU, kucuk),
    ]
    if not kaynak.get("robots_uyumlu"):
        akis.append(Paragraph("Uyarı: Bu tarama robots.txt uyumlu olmayan bir yöntemle toplanmıştır.", kucuk))
    if icgoruler:
        akis.append(Paragraph("Öne çıkan bulgular", h2))
        for i in icgoruler:
            akis.append(Paragraph(f"<b>{i.baslik}.</b> {i.metin}", p))
    sayi = "{:,.0f}"
    akis += [
        Paragraph("Bölge özeti", h2),
        tablo(t["Bölge özeti"], {"bolge": "Bölge", "urun": "Ürün", "marka": "Marka", "medyan_fiyat": "Medyan fiyat",
                                 "agirlikli_puan": "Puan", "toplam_degerlendirme": "Değerlendirme", "lider_marka": "Lider marka"},
              {"medyan_fiyat": "₺{:,.0f}", "agirlikli_puan": "{:.2f}", "toplam_degerlendirme": sayi}),
        Spacer(1, 6),
        Paragraph("Fırsat skoru en yüksek alt kategoriler (sezgisel)", h2),
        tablo(t["Fırsat skoru"], {"yaprak_kategori": "Alt kategori", "firsat_skoru": "Skor", "urun": "Ürün", "marka": "Marka",
                                  "toplam_degerlendirme": "Değerlendirme", "agirlikli_puan": "Puan", "lider_marka": "Lider marka"},
              {"firsat_skoru": "{:.2f}", "toplam_degerlendirme": sayi, "agirlikli_puan": "{:.2f}"}, n=10),
        Paragraph("Değerlendirme payına göre ilk markalar", h2),
        tablo(t["Marka özeti"], {"marka": "Marka", "urun": "Ürün", "toplam_degerlendirme": "Değerlendirme",
                                 "degerlendirme_payi": "Değ. payı", "agirlikli_puan": "Puan", "medyan_fiyat": "Medyan fiyat"},
              {"toplam_degerlendirme": sayi, "degerlendirme_payi": "{:.1%}", "agirlikli_puan": "{:.2f}", "medyan_fiyat": "₺{:,.0f}"}),
    ]
    doc.build(akis)
    return tampon.getvalue()
