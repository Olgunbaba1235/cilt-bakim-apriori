"""Standart kütüphane tabanlı küçük HTML ağacı (ek bağımlılık yok): JSON-LD, meta, id/sınıf ile metin çıkarma.

Amaç tam bir tarayıcı DOM'u değil; kayıtlı sayfalardan yapılandırılmış veri ve birkaç belirgin öğe okumaktır.
Bozuk HTML'de çökmez: kapanmayan etiketler üst öğe kapanırken kapatılır.
"""
from __future__ import annotations

import json
import re
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
METIN_DISI = {"script", "style", "noscript", "template"}


class Dugum:
    __slots__ = ("etiket", "ozellik", "cocuklar", "ust")

    def __init__(self, etiket: str, ozellik: dict[str, str] | None = None, ust: "Dugum | None" = None):
        self.etiket, self.ozellik, self.cocuklar, self.ust = etiket, ozellik or {}, [], ust

    def gez(self):
        for c in self.cocuklar:
            if isinstance(c, Dugum):
                yield c
                yield from c.gez()

    def bul_hepsi(self, etiket: str | None = None, id: str | None = None, sinif: str | None = None,
                  ozellik: str | None = None, deger: str | None = None) -> list["Dugum"]:
        sonuc = []
        for d in self.gez():
            if etiket and d.etiket != etiket:
                continue
            if id is not None and d.ozellik.get("id") != id:
                continue
            if sinif is not None and sinif not in d.ozellik.get("class", "").split():
                continue
            if ozellik is not None and (ozellik not in d.ozellik or (deger is not None and d.ozellik[ozellik] != deger)):
                continue
            sonuc.append(d)
        return sonuc

    def bul(self, **kosul) -> "Dugum | None":
        r = self.bul_hepsi(**kosul)
        return r[0] if r else None

    def metin(self) -> str:
        parca: list[str] = []

        def yuru(d: "Dugum"):
            if d.etiket in METIN_DISI:
                return
            for c in d.cocuklar:
                if isinstance(c, str):
                    parca.append(c)
                else:
                    yuru(c)
        yuru(self)
        return re.sub(r"\s+", " ", " ".join(parca)).strip()

    def ham_metin(self) -> str:
        return "".join(c for c in self.cocuklar if isinstance(c, str))


class _Ayristirici(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.kok = Dugum("#kok")
        self.mevcut = self.kok

    def handle_starttag(self, tag, attrs):
        d = Dugum(tag, {k: (v or "") for k, v in attrs}, self.mevcut)
        self.mevcut.cocuklar.append(d)
        if tag not in VOID:
            self.mevcut = d

    def handle_startendtag(self, tag, attrs):
        self.mevcut.cocuklar.append(Dugum(tag, {k: (v or "") for k, v in attrs}, self.mevcut))

    def handle_endtag(self, tag):
        d = self.mevcut
        while d is not self.kok and d.etiket != tag:
            d = d.ust
        if d is not self.kok:
            self.mevcut = d.ust

    def handle_data(self, veri):
        if veri:
            self.mevcut.cocuklar.append(veri)


def ayristir(html: str) -> Dugum:
    a = _Ayristirici()
    a.feed(html or "")
    a.close()
    return a.kok


def json_ld(kok: Dugum) -> list[dict]:
    """Sayfadaki tüm JSON-LD nesneleri (@graph ve liste düzleştirilir). Bozuk bloklar atlanır."""
    sonuc: list[dict] = []

    def ekle(x):
        if isinstance(x, list):
            for i in x:
                ekle(i)
        elif isinstance(x, dict):
            if "@graph" in x:
                ekle(x["@graph"])
            sonuc.append(x)
    for s in kok.bul_hepsi("script", ozellik="type", deger="application/ld+json"):
        try:
            ekle(json.loads(s.ham_metin()))
        except (ValueError, TypeError):
            continue
    return sonuc


def tur_mu(nesne: dict, ad: str) -> bool:
    t = nesne.get("@type")
    return ad in t if isinstance(t, list) else t == ad


def meta(kok: Dugum, ad: str) -> str | None:
    for m in kok.bul_hepsi("meta"):
        if m.ozellik.get("property") == ad or m.ozellik.get("name") == ad:
            return m.ozellik.get("content") or None
    return None
