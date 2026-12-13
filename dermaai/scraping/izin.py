"""Kaynak bazlı izin kapısı. Canlı istek için HEPSİ gerekir (fail-closed):
  1. `DERMAAI_SCRAPE_LIVE=true` (genel anahtar),
  2. `DERMAAI_SCRAPE_<KOD>_ETKIN=true` (kaynak anahtarı),
  3. `DERMAAI_SCRAPE_<KOD>_IZIN_REFERANSI=<yazılı izin / sözleşme referansı>` (boş olamaz; içeriği repoya yazılmaz),
  4. istek anında robots.txt okunabilir ve URL'ye izin veriyor (`motor.py`).
Aşağıdaki denetim notları 11 Aralık 2026'da `robots.txt` isteğiyle elde edilen GERÇEK bulgulardır; kullanım koşulları metni
makine tarafından doğrulanamadığından yazılı izin yoksa kaynak kapalı kalır."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from .. import governance

DENETIM = {
    "trendyol": {"robots": "Erişilebilir (HTTP 200). Kategori sayfaları izinli; `sst`, `q`, `pr` vb. sorgu parametreleri yasak.",
                 "kosullar": "Yazılı toplama izni YOK (BLOCKERS B-MI). Doğrudan toplama kapalı."},
    "amazon_tr": {"robots": "Erişilebilir (HTTP 200). `Scrapy` kullanıcı ajanı ve birçok yapay zekâ botu tümden yasak; `/gp/offer-listing` kapalı.",
                  "kosullar": "Yazılı izin YOK. Amazon koşulları otomatik veri çıkarmayı kısıtlar; metin bu oturumda makineyle doğrulanamadı."},
    "hepsiburada": {"robots": "OKUNAMADI: `robots.txt` isteği bot doğrulama sayfasıyla (HTTP 403, \"Güvenlik\") karşılandı; aşılmadı.",
                    "kosullar": "Yazılı izin YOK. Robots kuralları doğrulanamadığı için erişim fail-closed kapalı."},
}


def _acik(deger) -> bool:
    return str(deger or "").strip().lower() in {"1", "true", "evet"}


@dataclass
class KaynakIzni:
    kod: str
    canli_izinli: bool
    eksikler: list[str] = field(default_factory=list)
    robots_notu: str = ""
    kosullar_notu: str = ""

    def sozluk(self) -> dict:
        return {"kod": self.kod, "canli_izinli": self.canli_izinli, "eksikler": self.eksikler,
                "robots": self.robots_notu, "kosullar": self.kosullar_notu}


def izin_durumu(kod: str, env=None) -> KaynakIzni:
    env = os.environ if env is None else env
    k = kod.upper()
    eksik = []
    if not _acik(env.get("DERMAAI_SCRAPE_LIVE")):
        eksik.append("Genel canlı toplama anahtarı kapalı (DERMAAI_SCRAPE_LIVE).")
    if not _acik(env.get(f"DERMAAI_SCRAPE_{k}_ETKIN")):
        eksik.append(f"Kaynak anahtarı kapalı (DERMAAI_SCRAPE_{k}_ETKIN).")
    if not str(env.get(f"DERMAAI_SCRAPE_{k}_IZIN_REFERANSI", "")).strip():
        eksik.append(f"Yazılı izin referansı yok (DERMAAI_SCRAPE_{k}_IZIN_REFERANSI).")
    eksik += governance.canli_eksikler(kod, env)          # merkezi kaynak kaydı: durum, durdurma, güncel koşul onayı, alan kapsamı
    d = DENETIM.get(kod, {})
    return KaynakIzni(kod, not eksik, eksik, d.get("robots", "Denetlenmedi."), d.get("kosullar", "Denetlenmedi."))
