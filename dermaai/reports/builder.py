"""Excel ve PDF rapor üretimi. Her rapor veri kaynağını, tarama tarihini ve terminoloji notunu içerir."""
from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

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
        "Fırsat skoru": market.kategori_firsat_skoru(kat).reindex(columns=[
            "yaprak_kategori", "firsat_skoru", "urun", "marka", "toplam_degerlendirme", "agirlikli_puan", "lider_marka"]),
        "Marka özeti": market.marka_ozeti(df).head(50),
        "Ürünler": df[["urun_id", "ad", "marka", "bolge", "yaprak_kategori", "fiyat", "liste_fiyati", "birim_fiyat_100",
                       "birim", "puan", "puan_sayisi", "favori_sayisi", "url"]],
    }


def aksiyon_tablosu(rapor: dict | None, limit: int = 10) -> pd.DataFrame | None:
    """"Bugün ne yapmalı" çıktısını rapor sayfasına çevirir. Satıcı verisi yoksa dürüst tek satır döner; rapor None ise sayfa eklenmez."""
    if rapor is None:
        return None
    kolonlar = ["Sıra", "Öncelik", "Aksiyon", "Gerekçe", "Haftalık etki (TL)", "Etki türü", "Kanıt", "Kaynak", "Veri tarihi", "Belirsizlik"]
    if not rapor.get("yeterli") or not rapor.get("aksiyonlar"):
        mesaj = rapor.get("mesaj") or "Bu dönemde acil aksiyon yok."
        return pd.DataFrame([[None, None, mesaj, None, None, None, None, None, None, None]], columns=kolonlar)
    etiket = {"kritik": "Kritik", "yuksek": "Yüksek", "orta": "Orta"}
    satir = [[i, etiket.get(a["oncelik"], a["oncelik"]), a["baslik"], a.get("gerekce") or a.get("detay"),
              a["haftalik_etki_tl"] if a.get("haftalik_etki_tl") else None, a.get("etki_turu"), a.get("kanit_etiketi"), a.get("kaynak"),
              str(a.get("veri_tarihi") or "")[:10], a.get("belirsizlik")] for i, a in enumerate(rapor["aksiyonlar"][:limit], 1)]
    return pd.DataFrame(satir, columns=kolonlar)


def satici_raporu(kurulus: str | None, rapor: dict, limit: int = 10) -> bytes:
    """Yalnız kuruluşun KENDİ satıcı verisinden (sipariş + girdiği maliyet/stok/reklam) yönetici raporu. Katalog taraması gerekmez.
    Sayfalar: Kapak, Bugün ne yapmalı, Ürünler, Reklam bütçesi. Veri yoksa üretilmez (çağıran yeterli=True doğrulamalıdır)."""
    ozet, donem = rapor.get("ozet", {}), rapor.get("donem", {})
    kapak = pd.DataFrame({"Alan": ["Rapor", "Kuruluş", "Dönem", "Veri kaynağı", "Maliyet kapsamı", "Not"],
                          "Değer": ["DermaAI Haftalık Satış Raporu", kurulus, f"{donem.get('bas')} – {donem.get('bitis')} ({donem.get('gun')} gün)",
                                    "Satıcı siparişleri + girdiğiniz maliyet, stok ve reklam harcaması (gerçek satış verisi)",
                                    f"%{ozet.get('maliyet_kapsami_yuzde')}", "TL etkileri varsayımsal veya tahmindir; her aksiyonun kaynağı, tarihi ve belirsizliği ilgili sütundadır. " + (rapor.get("uyari") or "")]})
    urunler = pd.DataFrame(rapor.get("urunler", []))
    kolon = {"urun_adi": "Ürün", "adet": "Adet", "iade_orani_yuzde": "İade %", "ciro": "Ciro (TL)", "katki_kari": "Katkı kârı (TL)", "katki_marji_yuzde": "Net marj %",
             "stok_kapsama_gun": "Stok (gün)", "reklam_harcama": "Reklam (TL)", "roas": "ROAS"}
    urunler = urunler[[c for c in kolon if c in urunler.columns]].rename(columns=kolon) if not urunler.empty else pd.DataFrame(columns=list(kolon.values()))
    opt = rapor.get("reklam_optimizasyonu") or {}
    ok = pd.DataFrame(opt.get("oneriler", []))
    kol2 = {"urun_adi": "Ürün", "mevcut_harcama": "Mevcut (TL)", "onerilen_harcama": "Önerilen (TL)", "eylem": "Eylem", "marjinal_getiri": "Marjinal getiri", "kaynak": "Model", "neden": "Neden"}
    reklam = ok[[c for c in kol2 if c in ok.columns]].rename(columns=kol2) if not ok.empty else pd.DataFrame([{"Ürün": opt.get("mesaj") or "Reklam harcaması girilmemiş; bütçe önerisi üretilmedi."}])
    tablolar = {"Kapak": kapak, "Bugün ne yapmalı": aksiyon_tablosu(rapor, limit), "Ürünler": urunler, "Reklam bütçesi": reklam}
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="xlsxwriter", engine_kwargs={"options": {"strings_to_formulas": False, "strings_to_urls": False}}) as yaz:
        baslik = yaz.book.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#0B1F3A", "border": 0})
        for ad, tablo in tablolar.items():
            tablo.to_excel(yaz, sheet_name=ad[:31], index=False)
            sayfa = yaz.sheets[ad[:31]]
            for i, k in enumerate(tablo.columns):
                sayfa.write(0, i, k, baslik)
                uz = tablo[k].astype("string").fillna("").str.len().quantile(0.9)
                sayfa.set_column(i, i, min(60, max(10, int(uz) + 2 if pd.notna(uz) else 12, len(str(k)) + 2)))
            sayfa.freeze_panes(1, 0)
    return tampon.getvalue()


def excel_raporu(df: pd.DataFrame, kaynak: dict, kapsam: str = "Tüm bölgeler", *, kurulus: str | None = None,
                 aksiyonlar: pd.DataFrame | None = None) -> bytes:
    tablolar = _tablolar(df, kapsam)
    if aksiyonlar is not None:
        tablolar = {"Bugün ne yapmalı": aksiyonlar, **tablolar}
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="xlsxwriter",
                        engine_kwargs={"options": {"strings_to_formulas": False, "strings_to_urls": False}}) as yaz:
        kitap = yaz.book
        baslik = kitap.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#0B1F3A", "border": 0})
        kapak = pd.DataFrame({"Alan": ["Rapor", "Kuruluş", "Kapsam", "Veri kaynağı", "Tarama no", "Tarama tarihi", "Robots uyumlu",
                                       "Ürün sayısı", "Not"],
                              "Değer": ["DermaAI Pazar Raporu", kurulus, kapsam, kaynak.get("kaynak"), kaynak.get("tarama_id"),
                                        kaynak.get("tarih"), "Evet" if kaynak.get("robots_uyumlu") else "Hayır", len(df), TERIM_NOTU]})
        kapak.to_excel(yaz, sheet_name="Kapak", index=False)
        for ad, t in tablolar.items():
            t.to_excel(yaz, sheet_name=ad[:31], index=False)
        for ad in ["Kapak", *[a[:31] for a in tablolar]]:
            sayfa = yaz.sheets[ad]
            veri = kapak if ad == "Kapak" else tablolar[[a for a in tablolar if a[:31] == ad][0]]
            for i, kolon in enumerate(veri.columns):
                sayfa.write(0, i, kolon, baslik)
                uzunluk = veri[kolon].astype("string").fillna("").str.len().quantile(0.9)
                genislik = min(60, max(10, int(uzunluk) + 2 if pd.notna(uzunluk) else 12, len(kolon) + 2))
                sayfa.set_column(i, i, genislik)
            sayfa.freeze_panes(1, 0)
    return tampon.getvalue()


def pdf_raporu(df: pd.DataFrame, kaynak: dict, kapsam: str = "Tüm bölgeler", icgoruler: list | None = None,
              *, kurulus: str | None = None) -> bytes:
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
        Paragraph(escape(f"Kapsam: {kapsam} · Kaynak: {kaynak.get('kaynak')} · Tarama #{kaynak.get('tarama_id')} "
                         f"({kaynak.get('tarih')}) · {len(df)} ürün"), p),
        Paragraph(TERIM_NOTU, kucuk),
    ]
    if kurulus:
        akis.insert(1, Paragraph(escape(kurulus), p))
    if not kaynak.get("robots_uyumlu"):
        akis.append(Paragraph("Uyarı: Bu tarama robots.txt uyumlu olmayan bir yöntemle toplanmıştır.", kucuk))
    if icgoruler:
        akis.append(Paragraph("Öne çıkan bulgular", h2))
        for i in icgoruler:
            akis.append(Paragraph(f"<b>{escape(i.baslik)}.</b> {escape(i.metin)}", p))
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
