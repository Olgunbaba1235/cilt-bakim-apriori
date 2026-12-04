"""Taranacak Trendyol kategorileri.

ID'ler Trendyol'un "Cilt Bakımı" (c85) kategori ağacından alınmıştır. URL'deki yazı kısmı
önemsizdir, Trendyol kategoriyi sondaki `-x-c<ID>` ile tanır.
"""

KATEGORILER = [
    # (id, ad, bölge, url yolu)
    (143992, "Yüz Bakım", "Yüz", "/yuz-bakim-x-c143992"),
    (101380, "Göz Bakımı", "Göz Çevresi", "/goz-bakimi-x-c101380"),
    (143835, "Güneş Ürünü", "Güneş Koruma", "/gunes-urunu-x-c143835"),
    (1204, "Vücut Bakım", "Vücut", "/vucut-bakimi-x-c1204"),
    (104064, "El & Ayak Bakımı", "El & Ayak", "/el-ve-ayak-bakimi-x-c104064"),
    (103107, "Banyo & Duş Ürünleri", "Banyo & Duş", "/banyo-dus-urunleri-x-c103107"),
    (143755, "Cilt Bakım Yağları", "Bakım Yağları", "/cilt-bakim-yaglari-x-c143755"),
    (101383, "Cilt Bakım Seti", "Bakım Setleri", "/cilt-bakim-seti-x-c101383"),
]

# Ürünün kendi (yaprak) kategorisine göre bölge düzeltmesi: ör. dudak ürünleri "Yüz Bakım" altında listelenir
YAPRAK_BOLGE_ANAHTARLARI = [
    ("dudak", "Dudak"),
    ("göz", "Göz Çevresi"),
    ("kirpik", "Göz Çevresi"),
    ("güneş", "Güneş Koruma"),
    ("bronzlaştırıcı", "Güneş Koruma"),
    ("el kremi", "El & Ayak"),
    ("ayak", "El & Ayak"),
    ("tırnak", "El & Ayak"),
    ("vücut", "Vücut"),
    ("selülit", "Vücut"),
    ("çatlak", "Vücut"),
    ("duş", "Banyo & Duş"),
    ("sabun", "Banyo & Duş"),
]


def bolge_bul(kategori_bolgesi: str, yaprak_kategori: str | None) -> str:
    ad = (yaprak_kategori or "").lower()
    for anahtar, bolge in YAPRAK_BOLGE_ANAHTARLARI:
        if anahtar in ad:
            return bolge
    return kategori_bolgesi
