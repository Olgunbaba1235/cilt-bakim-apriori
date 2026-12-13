"""Bağımsız denetçi için salt-okunur anlık görüntü: izlenen dosyaların farkı + izlenmeyen (yeni) dosyalar. Git indeksini DEĞİŞTİRMEZ, commit/push yapmaz.

Kullanım: python -m scripts.audit_snapshot  → backups/audit-snapshot/<UTC zaman>/ (backups/ Git dışıdır)
Çıktı: STATUS.txt, tracked.patch (git diff --binary), untracked-files.txt, untracked.zip, SHA256SUMS.txt. Gizli değer taraması yapılır; bulgu varsa durur."""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import subprocess
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
SIR = re.compile(rb"(sk-ant-[A-Za-z0-9_-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|xox[bp]-[0-9A-Za-z-]{10,})")


def git(*a: str) -> bytes:
    return subprocess.run(["git", "-c", "core.quotepath=off", *a], cwd=KOK, check=True, capture_output=True).stdout


def main() -> Path:
    hedef = KOK / "backups" / "audit-snapshot" / dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    hedef.mkdir(parents=True)
    yeni = [f for f in git("ls-files", "--others", "--exclude-standard", "-z").decode("utf-8").split("\0") if f]
    sirlar = [f for f in yeni if (KOK / f).is_file() and SIR.search((KOK / f).read_bytes()[:2_000_000])]
    if sirlar:
        raise SystemExit(f"Gizli değer şüphesi, anlık görüntü yazılmadı: {sirlar}")
    (hedef / "STATUS.txt").write_bytes(b"branch: " + git("branch", "--show-current") + b"HEAD: " + git("log", "-1", "--format=%H %s") + b"\n" + git("status", "--short", "--branch"))
    (hedef / "tracked.patch").write_bytes(git("diff", "--binary", "HEAD"))
    (hedef / "untracked-files.txt").write_text("\n".join(yeni) + "\n", encoding="utf-8")
    with zipfile.ZipFile(hedef / "untracked.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in yeni:
            if (KOK / f).is_file():
                z.write(KOK / f, f)
    (hedef / "SHA256SUMS.txt").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(hedef.iterdir()) if p.name != "SHA256SUMS.txt"), encoding="utf-8")
    return hedef


if __name__ == "__main__":
    h = main()
    print(h, "·", len(list(h.glob("*"))), "dosya")
