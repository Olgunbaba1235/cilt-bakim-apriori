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
import math
from dataclasses import dataclass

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
    karar: str | None = None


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
            f"Bu kapsamda en yüksek göreli skor {r['firsat_skoru']:.2f}. Skora {_sayi(r['toplam_degerlendirme'])} değerlendirme, "
            "ürün puanları ve marka sayısı katkı sağlıyor.",
            {"firsat_skoru": float(r["firsat_skoru"]), "urun": int(r["urun"]), "marka": int(r["marka"]),
             "agirlikli_puan": round(float(r["agirlikli_puan"]), 3), "ilgi": float(r["bilesen_ilgi"]),
             "memnuniyet_acigi": float(r["bilesen_memnuniyet_acigi"]), "rekabet_azligi": float(r["bilesen_rekabet_azligi"])},
            kaynak, 1, "skor", "Kategoriye girmeden önce düşük puanlı ürünlerin hangi ihtiyacı karşılamadığını araştırın."))
    yogun = oz.dropna(subset=["degerlendirme_yogunlasmasi_hhi"])
    yogun = yogun[(yogun["urun"] >= 10) & (yogun["degerlendirme_yogunlasmasi_hhi"] > 2500)]
    for _, r in yogun.head(2).iterrows():
        sonuc.append(Icgoru(
            "Değerlendirmelerin birkaç markada toplandığı kategori",
            f"{r['yaprak_kategori']} kategorisinde değerlendirmelerin %{r['lider_marka_degerlendirme_payi']*100:.0f}'i "
            f"{r['lider_marka']} ürünlerinde. Yeni giriş için farklılaşma gerekir.",
            {"hhi": round(float(r["degerlendirme_yogunlasmasi_hhi"])), "lider_pay": round(float(r["lider_marka_degerlendirme_payi"]), 3)},
            kaynak, 2, "ilgi", "Marka konumlandırmasını ve değerlendirme kapsamını inceleyin."))
    ic = market.icerik_yayginligi(d, "bolge")
    if not ic.empty:
        r = ic.sort_values("oran", ascending=False).iloc[0]
        sonuc.append(Icgoru(
            "Ürün adlarında öne çıkan içerik",
            f"{r['bolge']} bölgesinde ürünlerin %{r['oran']*100:.0f}'inin adında '{r['icerik']}' geçiyor.",
            {"oran": round(float(r["oran"]), 3), "urun": int(r["urun"])}, kaynak,
            karar="Ürün adındaki ifadeyi tam içerik listesiyle doğrulayın."))
    uf = market.urun_firsat_skoru(d)
    if not uf.empty:
        r = uf.iloc[0]
        sonuc.append(Icgoru(
            "Fiyat/performans öne çıkan ürün",
            f"{r['marka']} – {str(r['ad'])[:70]}: {r['yaprak_kategori']} içinde puan, değerlendirme ve "
            f"{r['deger_olcusu']} bileşenleriyle öne çıkıyor.",
            {"urun_id": int(r["urun_id"]), "puan": float(r["puan"]), "degerlendirme": int(r["puan_sayisi"]),
             "fiyat": float(r["fiyat"]), "emsal_urun": int(r["emsal_urun"])}, kaynak, 2, "skor",
            "Fiyat konumlandırmasını aynı kategori ve ölçüdeki ürünlerle karşılaştırın."))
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


def aksiyon_icgoruleri(rapor: dict | None, kaynak: str, limit: int = 5) -> list[Icgoru]:
    """AI danışmanı, satış aksiyon motorunun (`sku_actions.hesapla`) ÇIKTISINI okur; hiçbir TL/oran kendisi üretilmez.
    Her içgörü motorun kanıt alanlarını (tür, kaynak, veri tarihi, belirsizlik) aynen taşır. Veri yoksa eksik veri içgörüsü döner."""
    if not rapor or not rapor.get("yeterli"):
        mesaj = (rapor or {}).get("mesaj") or "Gerçek satış verisi yok."
        return [Icgoru("Satış verisi eksik", f"{mesaj} Satıcı hesabını bağlayın veya sipariş dosyasını yükleyin; hesaplama yapılmadı.",
                       {"veri_eksik": True}, kaynak, 1, "veri_eksik", "Önce veriyi tamamlayın.")]
    oz, sonuc = rapor.get("ozet", {}), []
    kap = oz.get("maliyet_kapsami_yuzde")
    if kap is not None and kap < 80:
        sonuc.append(Icgoru("Maliyet girişi eksik", f"Ürünlerin yalnız %{kap:.0f}'i için maliyet var; kâr sonuçları bu bölümle sınırlı. Eksik maliyet sıfır sayılmadı.",
                            {"maliyet_kapsami_yuzde": kap, "maliyeti_eksik_sku": len(rapor.get("maliyeti_eksik") or [])}, kaynak, 1, "veri_eksik", "Maliyetleri girin."))
    if oz.get("katki_kari") is not None:
        sonuc.append(Icgoru("Dönem katkı kârı", f"Maliyeti girilmiş ürünlerde dönem katkı kârı {oz['katki_kari']:,.0f} TL; {oz.get('zarar_eden_sku', 0)} ürün zarar ediyor.",
                            {"katki_kari": oz["katki_kari"], "zarar_eden_sku": oz.get("zarar_eden_sku", 0), "maliyet_kapsami_yuzde": kap}, kaynak, 1, "satis"))
    for a in (rapor.get("aksiyonlar") or [])[:limit]:
        etki = a.get("haftalik_etki_tl")
        sonuc.append(Icgoru(a.get("baslik", "Aksiyon"), a.get("detay", ""),
                            {"aksiyon": a.get("tur"), "haftalik_etki_tl": etki, "kanit_turu": a.get("kanit_turu"), "etki_turu": a.get("etki_turu"),
                             "belirsizlik": a.get("belirsizlik"), "veri_tarihi": a.get("veri_tarihi")},
                            a.get("kaynak") or kaynak, 1 if a.get("oncelik") in ("kritik", "yuksek") else 2, "aksiyon",
                            f"Haftalık etki (motor hesabı): {etki:,.0f} TL" if isinstance(etki, (int, float)) and etki else None))
    opt = rapor.get("reklam_optimizasyonu") or {}
    if opt.get("yeterli"):
        ko = opt.get("kalibrasyon_ozeti") or {}
        sonuc.append(Icgoru("Reklam bütçesi", f"{ko.get('kalibre', 0)} üründe model gerçek veriyle kalibre, {ko.get('varsayim', 0)} üründe varsayım. "
                            + ("Senaryoların bir kısmı zarar gösteriyor; öneriler riskli." if opt.get("riskli") else "Öneri aralığı sınır içinde."),
                            {"kalibre_sku": ko.get("kalibre", 0), "varsayim_sku": ko.get("varsayim", 0), "riskli": bool(opt.get("riskli"))}, kaynak, 2, "aksiyon",
                            "Geçmiş ROAS gelecek getirinin garantisi değildir."))
    elif oz.get("reklam_harcama", 0) == 0:
        sonuc.append(Icgoru("Reklam harcaması girilmemiş", "Reklam bütçesi önerisi için haftalık reklam harcamasını girin; yoksa öneri üretilmez.",
                            {"veri_eksik": True}, kaynak, 2, "veri_eksik"))
    pu = rapor.get("piyasa_uyarilari")
    if not any(a.get("tur") in ("fiyat_firsati", "fiyat_riski") for a in rapor.get("aksiyonlar") or []):
        sonuc.append(Icgoru("Rakip fiyat verisi yok", "Onaylı eşleşmeli, taze pazar gözlemi bulunmuyor; rakip karşılaştırması yapılmadı." + (" " + str(pu) if pu else ""),
                            {"veri_eksik": True}, kaynak, 3, "veri_eksik"))
    return sonuc


def llm_ozeti(icgoru_listesi: list[Icgoru], api_anahtari: str, model: str, oturum=None, soru: str | None = None) -> tuple[str | None, dict]:
    """Harici model yalnız anonim pazar sinyallerinin sırasını seçebilir."""
    import requests
    oturum = oturum or requests
    secilebilir = [i for i in icgoru_listesi if i.tur in {"ilgi", "skor", "pazar"}][:8]
    if not secilebilir:
        return None, {}
    izinli = {"firsat_skoru", "urun", "marka", "agirlikli_puan", "hhi", "lider_pay", "oran",
              "puan", "degerlendirme", "fiyat", "emsal_urun", "kampanyali_oran", "ilgi",
              "memnuniyet_acigi", "rekabet_azligi"}
    kanitlar = [{"id": n, "tur": i.tur, "sayilar": {k: v for k, v in i.kanit.items() if k in izinli
                 and type(v) in {int, float} and math.isfinite(v)}} for n, i in enumerate(secilebilir, 1)]
    konu = (soru or "").lower()
    odak = "fiyat" if "fiyat" in konu else "rekabet" if "rakip" in konu or "rekabet" in konu else "genel"
    sistem = ('Anonim pazar sinyalleri arasından en fazla üç kanıt ID’si seç. İlgi, satış DEĞİLDİR. '
              'Yalnız {"kanit":[1,2]} biçiminde JSON ver. Serbest metin üretme.')
    yanit = oturum.post(
        "https://api.anthropic.com/v1/messages", timeout=30, allow_redirects=False,
        headers={"x-api-key": api_anahtari, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={"model": model, "max_tokens": 80, "system": sistem,
              "messages": [{"role": "user", "content": json.dumps({"odak": odak, "kanitlar": kanitlar}, ensure_ascii=False)}]},
    )
    yanit.raise_for_status()
    govde = yanit.json()
    kullanim = govde.get("usage") or {}
    kullanim = {"giris": kullanim.get("input_tokens"), "cikis": kullanim.get("output_tokens")}
    try:
        cevap = json.loads("".join(p.get("text", "") for p in govde.get("content", [])))
        ids = cevap["kanit"]
        if set(cevap) != {"kanit"} or not isinstance(ids, list) or not 1 <= len(ids) <= 3 or any(
            type(n) is not int or not 1 <= n <= len(secilebilir) for n in ids
        ) or len(set(ids)) != len(ids):
            raise ValueError("Kanıt seçimi geçersiz.")
    except (ValueError, TypeError, KeyError, AttributeError):
        return None, kullanim
    return "\n".join(f"[{n}] {secilebilir[n-1].metin} ({secilebilir[n-1].kaynak})" for n in ids), kullanim


# ---------------------------------------------------------------- sabit iş soruları (yapılandırılmış, LLM'siz karar yanıtları)
SORULAR = [
    ("zarar", "Hangi ürünler zarar ettiriyor?", ("zarar", "zarar_kampanya", "dusuk_marj"), "Maliyet girilmiş siparişlerden katkı kârı"),
    ("reklam", "Hangi ürünün reklamı kısılmalı?", ("verimsiz_reklam", "reklam_durdur"), "Girilen reklam harcaması ve gerçek siparişler"),
    ("stok", "Hangi ürünlerde stok sorunu olacak?", ("stok_riski",), "Girilen stok ve haftalık talep tahmini"),
    ("fiyat", "Hangi ürünün fiyatı artırılabilir?", ("fiyat_firsati",), "Onaylı pazar eşleşmesi ve maliyet"),
    ("buyut", "Hangi ürünü büyütmeliyim?", ("buyut", "reklam_butcesi"), "Büyüme, marj ve reklam kalibrasyonu"),
    ("atil", "Hangi stok atıl kalıyor?", ("atil_stok",), "Girilen stok ve satış hızı"),
]


def karar_sorulari(rapor: dict, dokum: dict | None = None) -> list[dict]:
    """Aksiyon motoru çıktısını sabit iş sorularına yanıt olarak yapılandırır: sonuç, gerekçe, kaynak, aksiyon, belirsizlik, finansal etki.
    Sayıları motor üretir; burada hesap YOKTUR ve dış modele veri gitmez. Veri/eşik yoksa 'veri_yok' dürüstçe belirtilir."""
    if not rapor.get("yeterli"):
        return [{"anahtar": "veri", "soru": "Ticari durumum nedir?", "durum": "veri_yok", "sonuc": rapor.get("mesaj") or "Yeterli gerçek satış verisi yok.",
                 "gerekce": "Veri uydurulmaz.", "kaynak": "—", "aksiyon": "Satıcı hesabını bağlayın veya sipariş dosyası aktarın.", "belirsizlik": "—", "finansal_etki_tl": None}]
    out = []
    aks = rapor.get("aksiyonlar") or []
    for anahtar, soru, turler, kaynak in SORULAR:
        l = [a for a in aks if a.get("tur") in turler]
        if not l:
            out.append({"anahtar": anahtar, "soru": soru, "durum": "yok", "sonuc": "Bu dönemde belirgin bir bulgu yok.", "gerekce": "Eşikler aşılmadı veya ilgili veri girilmedi.",
                        "kaynak": kaynak, "aksiyon": None, "belirsizlik": "Girilmeyen maliyet/stok/reklam verisi bu soruyu cevapsız bırakabilir.", "finansal_etki_tl": None, "urunler": []})
            continue
        etki = [a for a in l if a.get("haftalik_etki_tl")]
        toplam = round(sum(float(a["haftalik_etki_tl"]) for a in etki), 2) if etki else None
        turu = {a.get("etki_turu") for a in etki}
        en = l[0]
        out.append({"anahtar": anahtar, "soru": soru, "durum": "bulgu", "sonuc": f"{len(l)} bulgu: " + "; ".join(str(a.get("urun_adi") or a.get("barkod")) for a in l[:3]) + (" …" if len(l) > 3 else ""),
                    "gerekce": en.get("gerekce") or en.get("detay"), "kaynak": en.get("kaynak") or kaynak, "aksiyon": en.get("baslik"),
                    "belirsizlik": en.get("belirsizlik"), "finansal_etki_tl": toplam, "finansal_etki_turu": ("karma" if len(turu) > 1 else (next(iter(turu)) if turu else None)),
                    "etiket": en.get("kanit_etiketi"), "urunler": [{"barkod": a.get("barkod"), "urun_adi": a.get("urun_adi"), "baslik": a.get("baslik"), "anahtar": f"{a.get('tur')}:{a.get('barkod') or ''}"} for a in l[:5]]})
    if dokum and dokum.get("yeterli") and dokum.get("onceki") is not None:
        kd = dokum.get("kar_dusuyor")
        k = (dokum.get("kopru") or {})
        if kd:
            en = kd.get("en_cok_artan_kalem")
            out.append({"anahtar": "kar_dususu", "soru": "Satış artarken kârım neden düştü?", "durum": "bulgu",
                        "sonuc": f"Net ciro %{k.get('net_ciro_degisimi_yuzde')} arttı, katkı kârı {k.get('katki_degisimi_tl'):+,.0f} TL değişti.",
                        "gerekce": (f"En çok ciro oranı artan gider: {en['kalem']} (%{en['oran_once']} → %{en['oran_sonra']})." if en else "Tek bir gider kalemi öne çıkmadı."),
                        "kaynak": "Gelir-gider dökümü (maliyeti girilmiş ürünler)", "aksiyon": "Kâr dökümü tablosunda kalem kalem inceleyin.",
                        "belirsizlik": kd.get("not"), "finansal_etki_tl": k.get("katki_degisimi_tl"), "finansal_etki_turu": "gerceklesen", "urunler": []})
        else:
            out.append({"anahtar": "kar_dususu", "soru": "Satış artarken kârım neden düştü?", "durum": "yok", "sonuc": "Satış artarken kâr düşmesi gözlenmedi.",
                        "gerekce": "Katkı kârı ciroyla uyumlu hareket etti.", "kaynak": "Gelir-gider dökümü", "aksiyon": None, "belirsizlik": "Maliyeti girilmemiş ürünler dışarıda.", "finansal_etki_tl": None, "urunler": []})
    return out


def pazar_sorulari(df: pd.DataFrame, kaynak: str, bolge: str | None = None, soru: str | None = None) -> list[dict]:
    """Satıcı hesabından BAĞIMSIZ pazar karar soruları. Sayıları yalnız gözlenen katalogdan hesaplar; LLM kullanmaz, satış uydurmaz."""
    d = df if bolge is None else df[df["bolge"] == bolge]
    if d.empty:
        return []
    kapsam = f"{bolge} bölgesi" if bolge else "Tüm katalog"
    oz = market.kategori_ozeti(d)
    f = market.kategori_firsat_skoru(oz)
    marka_oz = market.marka_ozeti(d)
    ic = market.icerik_yayginligi(d, "bolge")
    fiyat = d["fiyat"].dropna()
    kamp = float(d["kampanyalar"].map(bool).mean()) if "kampanyalar" in d else 0.0

    kartlar: list[dict] = []
    if not f.empty:
        r = f.iloc[0]
        kartlar.append({
            "anahtar": "firsat", "etiketler": ("fırsat", "firsat", "kategori", "giriş", "giris", "ürün", "urun"),
            "soru": "Hangi alt kategoride fırsat öne çıkıyor?",
            "sonuc": f"{r['yaprak_kategori']} (fırsat skoru {r['firsat_skoru']:.2f}; {int(r['urun'])} ürün, {int(r['marka'])} marka).",
            "gerekce": f"Ağırlıklı puan {r['agirlikli_puan']:.2f}, toplam {_sayi(r['toplam_degerlendirme'])} değerlendirme.",
            "aksiyon": "Kategori gezgininde fiyat dağılımını ve düşük puanlı ürünlerin şikâyet temalarını inceleyin.",
            "belirsizlik": "Sezgisel skordur; satış hacmi veya talep garantisi değildir.", "kaynak": kaynak,
        })
    yogun = oz.dropna(subset=["degerlendirme_yogunlasmasi_hhi"]).sort_values("degerlendirme_yogunlasmasi_hhi", ascending=False)
    if not yogun.empty:
        r = yogun.iloc[0]
        lider_marka = marka_oz.iloc[0]["marka"] if not marka_oz.empty else r["lider_marka"]
        kartlar.append({
            "anahtar": "rekabet", "etiketler": ("rakip", "rekabet", "marka", "lider", "yoğun", "yogun", "hhi"),
            "soru": "Marka rekabeti nerede en yoğun?",
            "sonuc": f"{r['yaprak_kategori']} (HHI {round(float(r['degerlendirme_yogunlasmasi_hhi']))}; lider {r['lider_marka']} %{r['lider_marka_degerlendirme_payi']*100:.0f} değerlendirme payı).",
            "gerekce": f"{kapsam} genelinde {int(d['marka'].nunique())} marka var; en çok değerlendirme alan marka {lider_marka}.",
            "aksiyon": "Yüksek yoğunluklu kategorilerde fiyat yerine içerik, hacim veya farklı hedef cilt tipiyle konumlanın.",
            "belirsizlik": "Değerlendirme payı ilgi göstergesidir, pazar payı veya satış payı değildir.", "kaynak": kaynak,
        })
    if not fiyat.empty:
        med, p25, p75 = float(fiyat.median()), float(fiyat.quantile(0.25)), float(fiyat.quantile(0.75))
        kartlar.append({
            "anahtar": "fiyat", "etiketler": ("fiyat", "kampanya", "indirim", "ucuz", "pahalı", "pahali", "segment"),
            "soru": "Pazarda fiyat ve kampanya durumu nasıl?",
            "sonuc": f"Medyan fiyat {med:,.0f} TL (orta %50 aralık: {p25:,.0f} – {p75:,.0f} TL); ürünlerin %{kamp*100:.0f}'inde kampanya etiketi var.".replace(",", "."),
            "gerekce": f"{kapsam} içinde fiyatı gözlenen {len(fiyat)} ürün üzerinden hesaplandı.",
            "aksiyon": "Birim fiyat (100 ml/g) tablosuyla hedef fiyatınızı aynı ölçüdeki emsallerle kıyaslayın.",
            "belirsizlik": "Anlık katalog fiyatlarıdır; kupon/sepet indirimleri ve satış hacmi gözlenmez.", "kaynak": kaynak,
        })
    if not ic.empty:
        top_ic = ic.sort_values("oran", ascending=False).head(3)
        liste_ic = ", ".join(f"{r['icerik']} (%{r['oran']*100:.0f})" for _, r in top_ic.iterrows())
        kartlar.append({
            "anahtar": "icerik", "etiketler": ("içerik", "icerik", "inci", "formül", "formul", "aktif", "madde", "bileşen"),
            "soru": "Ürün adlarında hangi içerikler öne çıkıyor?",
            "sonuc": f"Öne çıkan içerik ifadeleri: {liste_ic}.",
            "gerekce": f"{kapsam} ürün adlarındaki içerik eşleşmelerinden sayıldı.",
            "aksiyon": "Apriori birliktelik tablosunda sık birlikte geçen içerik ve cilt tipi kombinasyonlarını inceleyin.",
            "belirsizlik": "Yalnız ürün adındaki beyanlardır; tam INCI ve konsantrasyon bilgisi içermez.", "kaynak": kaynak,
        })
    if soru:
        q = soru.replace("İ", "i").lower()
        kartlar.sort(key=lambda k: (-sum(1 for e in k["etiketler"] if e in q), k["anahtar"]))
    return [{k: v for k, v in item.items() if k != "etiketler"} for item in kartlar]
