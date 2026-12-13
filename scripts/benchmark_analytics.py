"""Faz 4 için çevrimdışı 1.000 satırlık model performans ölçümü."""

import json
import statistics
import time

import pandas as pd
from sqlalchemy.orm import Session

from dermaai.cli import ESKI_VERI
from dermaai.db.models import Base
from dermaai.db.session import motor_olustur
from dermaai.processing.normalize import cerceve, kayitlari_normalize
from dermaai.services.analysis import yz_analizi


def main():
    with ESKI_VERI.open(encoding="utf-8") as dosya:
        ornek = cerceve(*kayitlari_normalize([json.loads(satir) for satir in dosya if satir.strip()])[:2])
    ek = ornek.head(1000 - len(ornek)).assign(urun_id=lambda d: range(-len(d), 0))
    veri = pd.concat([ornek, ek], ignore_index=True).head(1000)
    assert len(veri) == 1000
    motor = motor_olustur("sqlite://")
    Base.metadata.create_all(motor)
    sureler = []
    with Session(motor) as oturum:
        for _ in range(3):
            bas = time.perf_counter()
            sonuc = yz_analizi(oturum, veri, mod="demo")
            sureler.append(round(time.perf_counter() - bas, 3))
            assert sonuc["regresyon"]["yeterli"] and sonuc["segment_meta"]["yeterli"]
    print(json.dumps({"rows": len(veri), "archive_rows": len(ornek), "fixture_rows": len(ek),
                      "seconds": sureler, "median_seconds": statistics.median(sureler)}))


if __name__ == "__main__":
    main()
