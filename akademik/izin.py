"""Akademik kapsam. Yazılı belgeyi operatör inceler, yazılım kapsamı denetler."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dermaai import governance
from dermaai.scraping.izin import izin_durumu

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT.parent / "dermaai-trendyol-engine"
STATE = ROOT / "data" / "akademik_trendyol"
DB = STATE / "trendyol.sqlite3"
LIVE = ENGINE / "state" / "live"
REF = "DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI"
SOURCE = "trendyol_web"


def now():
    return datetime.now(timezone.utc).isoformat()


def gates(env=None):
    """Kullanıcı arayüzüne belge yolu, izin referansı veya gizli değer döndürme."""
    env = os.environ if env is None else env
    problems = izin_durumu("trendyol", env).eksikler.copy()
    if not (ENGINE / "source.py").is_file() or not (ENGINE / "parse_catalog.py").is_file():
        problems.append("Bağımsız Trendyol motoru bulunamadı.")
    for path in (STATE / "ACCESS_STOP", LIVE / "ACCESS_STOP", STATE / "STOP", LIVE / "STOP"):
        if path.exists():
            problems.append(f"Motor durdurulmuş ({path.name}).")
    external = env.get("ENGINE_EXTERNAL_STOP")
    if external and Path(external).exists():
        problems.append("Dış durdurma işareti etkin.")
    permit = env.get("CATALOG_PERMISSION")
    if not permit:
        return None, problems + ["İncelenmiş yazılı izin ve kapsam dosyası bulunamadı."]
    try:
        path = Path(permit).resolve(strict=True)
        if path.is_relative_to(ROOT) or path.is_relative_to(ENGINE):
            raise ValueError
        raw = path.read_bytes()
        cfg = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(cfg, dict) or not cfg.get("permission_reference"):
            raise ValueError
        if cfg["permission_reference"] != env.get(REF):
            problems.append("Motor ve uygulama izin referansları eşleşmiyor.")
        if cfg.get("academic_use") is not True or cfg.get("storage_allowed") is not True:
            problems.append("Akademik kullanım ve yerel saklama yetkisi doğrulanmadı.")
        if cfg.get("allow_discovered") or cfg.get("review_ratings") or cfg.get("approved_review_sha256"):
            problems.append("Akademik taramada sınırsız keşif ve tekil yorum toplama kapalı.")
        if datetime.fromisoformat(cfg["expires_at"]) <= datetime.now(timezone.utc):
            problems.append("İzin süresi sona erdi.")
        for key in ("seeds", "approved_urls"):
            if not isinstance(cfg[key], list) or not cfg[key] or not all(isinstance(x, str) for x in cfg[key]):
                raise ValueError
        if not set(cfg["seeds"]) <= set(cfg["approved_urls"]):
            raise ValueError
        limit = cfg.get("max_requests_per_day")
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError
        fields = sorted(governance.izinli_alanlar(SOURCE, env))
        cfg["fields"] = fields
        cfg["fingerprint"] = hashlib.sha256(raw + json.dumps(fields).encode()).hexdigest()
    except (ValueError, KeyError, TypeError, OSError, OverflowError):
        return None, problems + ["İzin belgesi, tarih veya URL kapsamı geçersiz."]
    return (None if problems else cfg), problems


def require(fingerprint=None):
    cfg, errors = gates()
    if errors:
        raise PermissionError(" ".join(errors))
    if fingerprint and cfg["fingerprint"] != fingerprint:
        raise PermissionError("İzin kapsamı değişti. Eski veri kullanılamaz.")
    return cfg
