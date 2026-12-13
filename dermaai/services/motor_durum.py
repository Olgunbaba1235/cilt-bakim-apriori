"""Bağımsız Trendyol motorunun `status.json` dosyasını veri kaynakları kontrol merkezi için SALT OKUNUR ve süzülmüş olarak verir.

Veritabanı tablosu gerektirmez, istek atmaz. Dosya sistemi yolları arayüze çıkmaz; yalnız sözleşmede adı geçen alanlar taşınır.
Kayıt yoksa alan boş kalır (uydurulmaz)."""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from .motor_aktarim import ayarlar

DURUM_SURUMU = 1
AZAMI_BOYUT = 1_000_000
YANIT_SURESI = dt.timedelta(hours=2)            # motor turu en çok 60 dk sürer
# Geriye bakış: "https://" içindeki "s:/" ya da bir adresin "/var/..." parçası dosya yolu sayılmaz.
_YOL = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/][^'\"<>|\n]*|(?<![\w.])/(?:home|Users|tmp|var|etc|opt|srv)/[^\s'\"]*")


def _temiz(metin) -> str | None:
    return None if metin is None else _YOL.sub("<yol>", str(metin))[:250]


def _sec(kaynak, *alanlar) -> dict | None:
    return {a: kaynak.get(a) for a in alanlar} if isinstance(kaynak, dict) else None


def _kalp_gecmis(klasor: Path, simdi: dt.datetime | None) -> bool:
    """Motor döngüsü `heartbeat.json` yazar; Windows zamanlayıcısıyla (tek tur) dosya yoktur ve bu denetim atlanır."""
    try:
        son = dt.datetime.fromisoformat(json.loads((klasor / "heartbeat.json").read_text("utf-8"))["expires_at"])
        return son <= (simdi or dt.datetime.now(dt.timezone.utc))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def oku(env=None, simdi: dt.datetime | None = None) -> dict:
    a = ayarlar(env)
    sonuc = {"klasor_tanimli": bool(a["klasor"]), "mod": a["mod"], "veri_turu": "sentetik" if a["mod"] == "fixture" else "izinli_canli",
             "otomatik_aktarim": a["acik"]}
    if not a["klasor"]:
        return {**sonuc, "durum": "yapilandirilmamis"}
    klasor = Path(a["klasor"]) / "state" / a["mod"]
    yol = klasor / "status.json"
    if not yol.is_file():
        return {**sonuc, "durum": "henuz_calismadi"}
    try:
        if yol.stat().st_size > AZAMI_BOYUT:
            return {**sonuc, "durum": "okunamadi"}
        veri = json.loads(yol.read_text("utf-8"))
        uretim = dt.datetime.fromisoformat(veri["generated_at"])
        if veri.get("status_version") != DURUM_SURUMU or veri.get("data_mode") != ("synthetic" if a["mod"] == "fixture" else "authorized_live"):
            return {**sonuc, "durum": "uyumsuz"}
        yas = (simdi or dt.datetime.now(dt.timezone.utc)) - uretim
        # STOP / ACCESS_STOP son status.json yazımından sonra oluşmuş olabilir: dosyalar doğrudan denetlenir.
        engel = klasor / "ACCESS_STOP"
        engel_nedeni = _temiz(engel.read_text("utf-8")) if engel.is_file() else None
        if engel_nedeni is not None:
            durum = "erisim_engeli"
        elif (klasor / "STOP").is_file():
            durum = "durduruldu"
        elif _kalp_gecmis(klasor, simdi):
            durum = "calismiyor"                                      # sürekli döngü durmuş; eski durum dosyası canlı sanılmaz
        elif veri.get("breaker_open_until"):
            durum = "devre_kesici"
        elif veri.get("running"):
            durum = "calisiyor" if yas < YANIT_SURESI else "yanit_yok"
        else:
            durum = "hazir"
        rapor = _sec(veri.get("last_report"), "status", "coverage", "pages_processed", "categories_scanned", "unique_products", "new_products",
                     "updated_products", "price_changes", "failed_pages", "quarantined_records", "duration_seconds")
        return {**sonuc, "durum": durum, "guncelleme": veri["generated_at"], "erisim_engeli": engel_nedeni,
                "son_tarama": _sec(veri.get("last_job"), "started", "finished", "status", "pages", "records"),
                "son_basarili": _sec(veri.get("last_success"), "finished", "status", "records"),
                "sonraki_gorev": veri.get("next_task_at"),
                "urun_sayisi": (veri.get("catalog") or {}).get("products"), "varyant_sayisi": (veri.get("catalog") or {}).get("variants"),
                "kuyruk": _sec(veri.get("queue"), "total", "due", "retrying", "dead", "tracked"),
                "depolama": _sec(veri.get("storage"), "batches", "archives"), "son_rapor": rapor,
                "hatalar": [{"zaman": h.get("at"), "tur": h.get("kind"), "url": _temiz(h.get("url")), "neden": _temiz(h.get("message"))}
                            for h in (veri.get("recent_errors") or [])[:20] if isinstance(h, dict)]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {**sonuc, "durum": "okunamadi"}


def motoru_durdur(env=None) -> list[str]:
    """Kaynak durdurulunca bağımsız motorun da istek atmaması için canlı durum klasörüne STOP yazar (motor her istekten önce bakar).
    Yalnız durdurur: yeniden başlatma motorun kendi komutuyla (`run.ps1 -Action start`) ve elle yapılır. Motor yapılandırılmamışsa boş döner."""
    import os
    from pathlib import Path
    env = os.environ if env is None else env
    klasor = str(env.get("DERMAAI_MOTOR_KLASOR") or "").strip()
    hedefler = [Path(klasor) / "state" / "live" / "STOP"] if klasor and Path(klasor).is_dir() else []
    # Konteyner kurulumunda motor klasörü salt okunurdur; motor bu ortak işareti ENGINE_EXTERNAL_STOP ile okur (her modda durur).
    isaret = str(env.get("DERMAAI_MOTOR_STOP_DOSYASI") or "").strip()
    hedefler += [Path(isaret)] if isaret else []
    yazilan = []
    for hedef in hedefler:
        try:
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_text("DermaAI kaynak kaydından durduruldu", "utf-8")
            yazilan.append(str(hedef))
        except OSError:          # salt okunur bağlanmış klasör: çağıran, hiçbiri yazılamadıysa uyarır
            pass
    return yazilan


def motor_isaretini_kaldir(env=None) -> bool:
    """Yalnız konteyner durdurma işaretini kaldırır; motorun kendi STOP dosyasına dokunmaz."""
    import os
    from pathlib import Path
    env = os.environ if env is None else env
    isaret = str(env.get("DERMAAI_MOTOR_STOP_DOSYASI") or "").strip()
    if not isaret or not Path(isaret).is_file():
        return False
    Path(isaret).unlink()
    return True
