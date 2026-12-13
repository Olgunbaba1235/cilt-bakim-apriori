"""Müşteri yorumlarından şikâyet teması çıkarma (DermaAI 3.0).

Sözlük tabanlı, açıklanabilir ve çevrimdışıdır; dış servis çağırmaz, yorum saklamaz.
Girdi kullanıcının yetkili olduğu yorumlardır (kendi mağazası, lisanslı dosya vb.).
"""
from __future__ import annotations

import re
from collections import Counter

MAKS_YORUM = 2000
MAKS_UZUNLUK = 2000

# tema -> (etiket, taraf, ağırlık, ifadeler). Taraf: urun | lojistik | satici | guvenlik
TEMALAR: dict[str, tuple[str, str, int, tuple[str, ...]]] = {
    "tahris": ("Tahriş / alerji", "guvenlik", 5,
               ("tahriş", "alerji", "alerjik", "kızarıklık", "kızardı", "yaktı", "yanma", "kaşıntı", "sivilce", "kurdeşen", "döküntü", "egzama")),
    "orijinallik": ("Sahte / orijinal şüphesi", "guvenlik", 5,
                    ("sahte", "orijinal değil", "orjinal değil", "taklit", "kopya", "şüpheli")),
    "skt": ("Son kullanma / bozulma", "guvenlik", 4,
            ("skt", "son kullanma", "tarihi geçmiş", "bozuk", "bozulmuş", "küflü", "kokmuş", "ekşi")),
    "etki": ("Etki beklentiyi karşılamıyor", "urun", 4,
             ("işe yaramadı", "işe yaramıyor", "etkisiz", "fark görmedim", "etki yok", "hiçbir etkisi", "sonuç alamadım", "faydasını görmedim")),
    "doku": ("Doku / yapışkanlık", "urun", 3,
             ("yapış", "yağlı", "ağır his", "beyazlık", "topaklan", "akışkan", "çok sulu", "kurutuyor", "ele geçmiyor")),
    "koku": ("Koku", "urun", 2, ("kötü koku", "kokusu rahatsız", "ağır koku", "kokusu çok", "kokusu kötü", "kokuyor")),
    "ambalaj": ("Ambalaj / hasar", "lojistik", 4,
                ("ezik", "kırık", "kırılmış", "sızdır", "dökül", "akmış", "açılmış", "mühür", "kapağı", "pompa", "paketleme kötü", "hasarlı")),
    "kargo": ("Kargo / teslimat", "lojistik", 3,
              ("kargo", "geç geldi", "geç teslim", "gecikti", "teslimat", "ulaşmadı", "kayıp", "haftada geldi")),
    "fiyat": ("Fiyat / değer algısı", "satici", 2,
              ("pahalı", "fiyatına değmez", "fiyat performans", "değmez", "çok pahalı", "kazık")),
    "miktar": ("Miktar / hacim", "urun", 2, ("çabuk bitti", "az geldi", "çok az", "miktarı az", "hacmi küçük", "kısa sürede bitti", "az çıkıyor")),
    "hizmet": ("Satıcı / iade sorunu", "satici", 3,
               ("iade", "ilgisiz", "cevap vermedi", "yanlış ürün", "eksik ürün", "farklı ürün", "yanlış gönder")),
}
OLUMSUZ_IPUCLARI = ("kötü", "memnun değilim", "memnun kalmadım", "tavsiye etmem", "almayın", "berbat", "rezalet", "hayal kırıklığı",
                    "pişman", "asla", "beğenmedim", "olumsuz")
OLUMLU_IPUCLARI = ("harika", "mükemmel", "çok beğendim", "memnunum", "memnun kaldım", "tavsiye ederim", "süper", "başarılı",
                   "severek kullanıyorum", "çok iyi", "bayıldım", "etkili", "vazgeçilmez", "güzel", "kaliteli")
OLUMLU_TEMALAR: dict[str, tuple[str, tuple[str, ...]]] = {
    "nemlendirme": ("Nemlendirme / yumuşaklık", ("nemlendir", "yumuşacık", "yumuşat", "parlaklık", "canlı", "pürüzsüz")),
    "emilim_doku": ("Hafif doku / hızlı emilim", ("hızlı emil", "çabuk emil", "hafif", "yapışmıyor", "yağlandırmıyor", "beyazlık bırakmıyor")),
    "etki": ("Gözlenen etki", ("işe yarıyor", "etkili", "fark gördüm", "düzeldi", "azaldı", "iyi geldi", "sonuç aldım")),
    "fiyat_performans": ("Fiyat / performans", ("fiyatına göre", "fiyat performans", "uygun fiyat", "değer", "ekonomik")),
    "paketleme_kargo": ("Özenli paketleme / hızlı kargo", ("hızlı kargo", "özenli paket", "sağlam geldi", "patpata sarılı", "sorunsuz geldi")),
}
EYLEMLER = {
    "tahris": "Kritik: ürün sayfasına yama testi uyarısı ve içerik listesi ekleyin; şikâyet eden partilerin üretim numaralarını tedarikçiyle doğrulayın.",
    "orijinallik": "Kritik: tedarik zincirini belgeleyin (fatura, distribütör yazısı) ve sayfada yetkili satıcı kanıtını gösterin.",
    "skt": "Kritik: stok devir hızını ve SKT kontrolünü gözden geçirin; yaşlanan partileri indirimle eritin.",
    "etki": "Ürün sayfasında gerçekçi kullanım süresi ve beklenen sonucu açıklayın; yorumları 'ilk 4 hafta' bilgisiyle yanıtlayın.",
    "doku": "Kullanım önerisi (miktar, katman sırası) ekleyin; doku şikâyeti yoğunsa alternatif varyantı değerlendirin.",
    "koku": "Koku tarifini ürün açıklamasına yazın; parfümsüz alternatif sunmayı değerlendirin.",
    "ambalaj": "Paketleme standardını sıkılaştırın (darbe koruması, sızdırmazlık bandı); hasar fotoğrafı gelen siparişleri kargoyla takip edin.",
    "kargo": "Kargo firması performansını karşılaştırın, çıkış süresini kısaltın ve teslim süresini sayfada net gösterin.",
    "fiyat": "Değer algısını güçlendirin: birim fiyat avantajı, set/hacim seçeneği ve içerik farkını öne çıkarın; indirimden önce bunu deneyin.",
    "miktar": "Gram/ml bilgisini görsel ve başlıkta öne alın; kullanım süresi (kaç hafta yeter) bilgisini ekleyin.",
    "hizmet": "Soru ve iade yanıt süresini kısaltın, sipariş doğrulama (yanlış/eksik ürün) kontrolü ekleyin.",
}


def _kucuk(metin: str) -> str:
    return re.sub(r"\s+", " ", metin.replace("İ", "i").replace("I", "ı").lower()).strip()


def _olumsuz(metin: str, puan: float | None) -> bool:
    if puan is not None:
        return puan <= 2
    return any(i in metin for i in OLUMSUZ_IPUCLARI)


def _duygu(metin: str, puan: float | None) -> str:
    """Açıklanabilir duygu sınıflandırması: puan öncelikli (≥4 olumlu, 3 nötr, ≤2 olumsuz); puansızsa sözlük."""
    if puan is not None:
        if puan >= 4:
            return "olumlu"
        return "olumsuz" if puan <= 2 else "notr"
    neg = any(i in metin for i in OLUMSUZ_IPUCLARI)
    poz = any(i in metin for i in OLUMLU_IPUCLARI)
    if neg and not poz:
        return "olumsuz"
    if poz and not neg:
        return "olumlu"
    return "olumsuz" if neg else "notr"


def sikayet_analizi(yorumlar: list[dict], ornek_sayisi: int = 2) -> dict:
    """Yorum listesinden (her biri `{"metin": str, "puan": 1-5 | None}`) duygu dağılımı ve şikâyet temalarını çıkarır.

    Tema şikâyet sayılması için yorum olumsuz olmalıdır (puan ≤ 2 ya da olumsuz ifade); yüksek puanlı
    yorumdaki "kargo" gibi sözcükler şikâyet sayılmaz.
    """
    if len(yorumlar) > MAKS_YORUM:
        raise ValueError(f"En fazla {MAKS_YORUM} yorum analiz edilir.")
    sayac: Counter = Counter()
    olumlu_sayac: Counter = Counter()
    ornekler: dict[str, list[str]] = {t: [] for t in TEMALAR}
    olumlu = notr = olumsuz = gecerli = 0
    puanlar = []
    for y in yorumlar:
        metin = _kucuk(str(y.get("metin") or "")[:MAKS_UZUNLUK])
        if len(metin) < 3:
            continue
        gecerli += 1
        puan = y.get("puan")
        puan = float(puan) if isinstance(puan, (int, float)) and 1 <= puan <= 5 else None
        if puan is not None:
            puanlar.append(puan)
        # Güvenlik temaları puandan bağımsız sayılır: 5 yıldızlı "alerji yaptı" da bir risk sinyalidir.
        sinif = _duygu(metin, puan)
        negatif = _olumsuz(metin, puan)
        if sinif == "olumlu":
            olumlu += 1
            for tema, (_, ifadeler) in OLUMLU_TEMALAR.items():
                if any(i in metin for i in ifadeler):
                    olumlu_sayac[tema] += 1
        elif sinif == "notr":
            notr += 1
        if negatif:
            olumsuz += 1
        for tema, (_, taraf, _, ifadeler) in TEMALAR.items():
            if (negatif or taraf == "guvenlik") and any(i in metin for i in ifadeler):
                sayac[tema] += 1
                if len(ornekler[tema]) < ornek_sayisi:
                    ornekler[tema].append(str(y.get("metin"))[:160])
    if gecerli == 0:
        return {"yeterli": False, "mesaj": "Analiz için okunabilir yorum bulunamadı.", "yorum": 0}
    temalar = []
    for tema, adet in sayac.items():
        etiket, taraf, agirlik, _ = TEMALAR[tema]
        oran = adet / gecerli
        temalar.append({"tema": tema, "etiket": etiket, "taraf": taraf, "adet": adet, "oran_yuzde": round(oran * 100, 1),
                        "oncelik_puani": round(oran * agirlik * 100, 1), "ornekler": ornekler[tema], "aksiyon": EYLEMLER[tema]})
    temalar.sort(key=lambda t: (-t["oncelik_puani"], t["tema"]))
    olumlu_temalar = sorted(
        [{"tema": t, "etiket": OLUMLU_TEMALAR[t][0], "adet": adet, "oran_yuzde": round(adet / gecerli * 100, 1)}
         for t, adet in olumlu_sayac.items()],
        key=lambda x: (-x["adet"], x["tema"]),
    )
    yeterli = gecerli >= 30
    return {
        "yeterli": yeterli,
        "yorum": gecerli,
        "olumlu_yorum": olumlu,
        "notr_yorum": notr,
        "olumsuz_yorum": olumsuz,
        "olumlu_oran_yuzde": round(olumlu / gecerli * 100, 1),
        "notr_oran_yuzde": round(notr / gecerli * 100, 1),
        "olumsuz_oran_yuzde": round(olumsuz / gecerli * 100, 1),
        "duygu_dagilimi": {"olumlu": olumlu, "notr": notr, "olumsuz": olumsuz},
        "ortalama_puan": round(sum(puanlar) / len(puanlar), 2) if puanlar else None,
        "temalar": temalar,
        "olumlu_temalar": olumlu_temalar,
        "taraf_ozeti": dict(Counter(t["taraf"] for t in temalar for _ in range(t["adet"]))),
        "kritik": [t["etiket"] for t in temalar if t["taraf"] == "guvenlik" and t["adet"] >= 2],
        "uyari": None if yeterli else "30'dan az yorum var; temalar ve duygu oranları yön gösterir, istatistiksel çıkarım için yetersizdir.",
        "yontem": "Sözlük + puan tabanlı duygu ve tema analizi; olumlu = puan ≥ 4, nötr = 3, olumsuz = puan ≤ 2 (puansız ise sözlük). Güvenlik temaları puandan bağımsız sayılır.",
    }


FIRSATLAR = {
    "tahris": "Hassas ciltler için parfümsüz, düşük irritasyonlu ve yama testli formül",
    "etki": "Net, zaman çizelgeli sonuç vaadi; etkin madde oranını ve kullanım süresini açıkça belirten ürün",
    "doku": "Hafif, çabuk çekilen, yapışkan/yağlı his bırakmayan doku",
    "koku": "Parfümsüz ya da hafif kokulu seçenek",
    "miktar": "Daha büyük hacim, ekonomik boy ya da yenileme (refill) paketi",
    "ambalaj": "Sızdırmaz, darbeye dayanıklı pompalı ambalaj",
    "fiyat": "Giriş fiyatlı mini boy veya deneme seti",
}


def ihtiyac_firsatlari(analiz: dict, min_oran: float = 5.0, min_adet: int = 3) -> dict:
    """Şikâyet temalarından KARŞILANMAMIŞ müşteri ihtiyacı ve ürün farklılaştırma fırsatı çıkarır.

    Yalnız yeterli örneklemde (≥30 yorum) ve tema oranı/adedi eşiği geçtiğinde üretir; satış potansiyeli iddia etmez."""
    if not analiz.get("yeterli"):
        return {"yeterli": False, "gerekce": analiz.get("uyari") or analiz.get("mesaj") or "Yeterli yorum yok.", "firsatlar": []}
    satirlar = [{"tema": t["tema"], "ihtiyac": FIRSATLAR[t["tema"]], "kanit_yorum": t["adet"], "kanit_oran_yuzde": t["oran_yuzde"]}
                for t in analiz["temalar"] if t["tema"] in FIRSATLAR and t["oran_yuzde"] >= min_oran and t["adet"] >= min_adet]
    return {"yeterli": True, "firsatlar": satirlar, "yorum": analiz["yorum"],
            "not": "Fırsatlar yorumlardaki şikâyet sıklığına dayanır; pazar büyüklüğü veya satış potansiyeli göstermez."}
