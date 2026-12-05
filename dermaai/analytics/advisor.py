"""Veri kaynaklarına dayanan AI danışman.

Her içgörünün bir `tur` alanı vardır ve bunlar asla karıştırılmaz:
  * "ilgi"   : değerlendirme/favori gibi ilgi göstergeleri (satış DEĞİL)
  * "satis"  : yalnız bağlı satıcı hesabının kendi sipariş verisi (gerçek satış)
  * "skor"   : sezgisel skor ya da model çıktısı (tahmin/öneri, kesin bilgi değil)
  * "pazar"  : fiyat, kampanya, içerik gibi gözlenen pazar bilgisi

1) Kural tabanlı içgörü üretici: Her içgörü hesaplanmış bir sayıya ve kaynağına (tarama no, tarih,
   kaç ürün) dayanır. Sayı yoksa içgörü üretilmez.
2) İsteğe bağlı LLM metinleştirme: ANTHROPIC_API_KEY tanımlıysa içgörüler ve kanıtlar bir dil modeline
   verilir ve yalnız bu kanıtları kullanarak Türkçe özet yazması istenir. Model çıktısı kanıt
   listesiyle birlikte gösterilir. Anahtar yoksa yalnız kural tabanlı içgörüler döner.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import pandas as pd

from . import market


@dataclass
class Icgoru:
    baslik: str
    metin: str
    kanit: dict
    kaynak: str
    oncelik: int = 2  # 1 yüksek
    tur: str = "pazar"


def _sayi(x) -> str:
    return f"{int(x):,}".replace(",", ".")


def icgoruler(df: pd.DataFrame, kaynak: str, bolge: str | None = None) -> list[Icgoru]:
    d = df if bolge is None else df[df["bolge"] == bolge]
    sonuc: list[Icgoru] = []
    if d.empty:
        return sonuc
    oz = market.kategori_ozeti(d)
    f = market.kategori_firsat_skoru(oz)
    if not f.empty:
        r = f.iloc[0]
        sonuc.append(Icgoru(
            "En yüksek fırsat skorlu alt kategori",
            f"{r['yaprak_kategori']}: {int(r['urun'])} ürün, {int(r['marka'])} marka, ağırlıklı puan {r['agirlikli_puan']:.2f}. "
            f"İlgi yüksek ({_sayi(r['toplam_degerlendirme'])} değerlendirme) ama memnuniyet ve rekabet görece zayıf.",
            {"firsat_skoru": float(r["firsat_skoru"]), "urun": int(r["urun"]), "marka": int(r["marka"]),
             "agirlikli_puan": round(float(r["agirlikli_puan"]), 3)}, kaynak, 1, "skor"))
    yogun = oz.dropna(subset=["degerlendirme_yogunlasmasi_hhi"])
    yogun = yogun[(yogun["urun"] >= 10) & (yogun["degerlendirme_yogunlasmasi_hhi"] > 2500)]
    for _, r in yogun.head(2).iterrows():
        sonuc.append(Icgoru(
            "Tek markanın baskın olduğu kategori",
            f"{r['yaprak_kategori']} kategorisinde değerlendirmelerin %{r['lider_marka_degerlendirme_payi']*100:.0f}'i "
            f"{r['lider_marka']} ürünlerinde. Yeni giriş için farklılaşma gerekir.",
            {"hhi": round(float(r["degerlendirme_yogunlasmasi_hhi"])), "lider_pay": round(float(r["lider_marka_degerlendirme_payi"]), 3)},
            kaynak, 2, "ilgi"))
    ic = market.icerik_yayginligi(d, "bolge")
    if not ic.empty:
        r = ic.sort_values("oran", ascending=False).iloc[0]
        sonuc.append(Icgoru(
            "En yaygın aktif içerik",
            f"{r['bolge']} bölgesinde ürünlerin %{r['oran']*100:.0f}'inin adında '{r['icerik']}' geçiyor.",
            {"oran": round(float(r["oran"]), 3), "urun": int(r["urun"])}, kaynak))
    uf = market.urun_firsat_skoru(d)
    if not uf.empty:
        r = uf.iloc[0]
        sonuc.append(Icgoru(
            "Fiyat/performans öne çıkan ürün",
            f"{r['marka']} – {str(r['ad'])[:70]}: {r['yaprak_kategori']} içinde puanı ve ilgisi yüksek, {r['deger_olcusu']}ı düşük.",
            {"urun_id": int(r["urun_id"]), "puan": float(r["puan"]), "degerlendirme": int(r["puan_sayisi"]),
             "fiyat": float(r["fiyat"])}, kaynak, 2, "skor"))
    kamp = d["kampanyalar"].map(bool).mean()
    sonuc.append(Icgoru("Kampanya yoğunluğu", f"Ürünlerin %{kamp*100:.0f}'inde en az bir kampanya etiketi var.",
                        {"kampanyali_oran": round(float(kamp), 3), "urun": len(d)}, kaynak, 3))
    return sonuc


def satis_icgoruleri(satis_ozeti: pd.DataFrame, kaynak: str) -> list[Icgoru]:
    """Yalnız çağıran organizasyonun KENDİ satıcı sipariş özetinden (iptal/iade hariç) içgörü üretir."""
    if satis_ozeti is None or satis_ozeti.empty or satis_ozeti["ciro"].fillna(0).sum() <= 0:
        return []
    toplam = float(satis_ozeti["ciro"].sum())
    ilk = satis_ozeti.sort_values("ciro", ascending=False).iloc[0]
    pay = float(ilk["ciro"]) / toplam
    sonuc = [Icgoru("Cironuzun en büyük kaynağı",
                    f"{ilk['urun_adi']} bağlı mağazanızın cirosunun %{pay*100:.0f}'ini oluşturuyor "
                    f"({int(ilk['adet'])} adet, {int(ilk['siparis'])} sipariş).",
                    {"ciro_payi": round(pay, 3), "adet": int(ilk["adet"]), "siparis": int(ilk["siparis"])}, kaynak, 1, "satis")]
    if pay > 0.5:
        sonuc.append(Icgoru("Ciro tek ürüne bağımlı", "Cironun yarıdan fazlası tek üründen geliyor; ürün çeşitlendirmesi riski azaltır.",
                            {"ciro_payi": round(pay, 3)}, kaynak, 1, "satis"))
    return sonuc


def llm_ozeti(icgoru_listesi: list[Icgoru], api_anahtari: str, model: str, oturum=None, soru: str | None = None) -> tuple[str, dict]:
    """Kanıtları LLM'e verip yalnız bu kanıtlara dayanan bir özet ister. (metin, kullanım) döner; hata olursa istisna fırlatır."""
    import requests
    oturum = oturum or requests
    kanitlar = json.dumps([asdict(i) for i in icgoru_listesi], ensure_ascii=False)
    sistem = ("Sen bir e-ticaret pazar analistisin. YALNIZ verilen JSON kanıtlarını kullan. Kanıtta olmayan sayı, "
              "marka, oran ya da satış rakamı uydurma. Her kanıtın 'tur' alanına uy: 'ilgi' = değerlendirme/favori, satış "
              "DEĞİLDİR; 'satis' = kullanıcının kendi gerçek satışı; 'skor' = sezgisel skor/tahmin, kesin bilgi değildir; "
              "'pazar' = gözlenen pazar bilgisi. Bu kavramları karıştırma. Kanıt soruyu yanıtlamaya yetmiyorsa bunu açıkça söyle. "
              "Türkçe, kısa ve uygulanabilir öneriler yaz; her öneride dayandığın kanıtı parantez içinde belirt.")
    yanit = oturum.post(
        "https://api.anthropic.com/v1/messages", timeout=60,
        headers={"x-api-key": api_anahtari, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={"model": model, "max_tokens": 900, "system": sistem,
              "messages": [{"role": "user", "content": f"Kanıtlar:\n{kanitlar}\n\nSoru: {soru or 'Bu verilere göre öncelikli 3 aksiyon nedir?'}"}]},
    )
    yanit.raise_for_status()
    govde = yanit.json()
    kullanim = govde.get("usage") or {}
    return ("".join(p.get("text", "") for p in govde.get("content", [])),
            {"giris": kullanim.get("input_tokens"), "cikis": kullanim.get("output_tokens")})
