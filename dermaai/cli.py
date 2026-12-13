"""Komut satırı: python -m dermaai.cli <komut>

  init-db                 Tabloları oluşturur (geliştirme). Üretimde: alembic upgrade head
  import-legacy [yol]     data/legacy altındaki eski taramayı etiketli olarak içe aktarır
  collect-public          Robots uyumlu kamu taraması (TRENDYOL_PUBLIC_COLLECTION_ENABLED=true gerekir)
  import-file YOL         Lisanslı CSV/XLSX aktarır (--kaynak --lisans --veri-tarihi --evet)
  providers               Ortak veri kaynaklarının durumunu gösterir
  sync-seller ORG_ID      Yetkili satıcı API senkronu
  daily                   Yetkili tüm kaynaklar için günlük güncelleme (bir kez)
  worker                  Her gün DAILY_UPDATE_HOUR saatinde `daily` çalıştıran süreç
  create-account          Organizasyon + sahip kullanıcı oluşturur (Starter denemesi)
  payment-requests        Bekleyen ödeme/plan taleplerini listeler
  confirm-payment REF     Ödeme GERÇEKTEN alındıktan sonra talebi onaylar ve planı etkinleştirir
  market-target KAYNAK ANAHTAR   Pazar API izleme hedefi ekler (yalnız hedef; çağrı yapmaz)
  market-sync KAYNAK      Pazar API senkron turu (anahtar, etkinleştirme, kredi sınırı, hak ve şema doğrulaması yoksa reddeder)
  market-quality KAYNAK   Kalıcı gözlemlerin veri kalitesi ve kredi özeti
  scrape-import KOD DOSYA  Kayıtlı HTML sayfasını (canlı istek YOK) ilgili adaptörle ayrıştırıp yazar (--url zorunlu; --liste ile liste sayfası özeti)
  scrape-match            Platformlar arası ürün eşleştirmesini çalıştırır
  scrape-status           Kaynak durumu, izin kapısı, veri kalitesi ve son başarılı güncelleme
  scrape-category KOD YOL AD   Toplanacak kategori ekler (örn. trendyol /gunes-urunu-x-c143835 "Güneş Ürünü")
  motor-import DOSYA      Bağımsız Trendyol motoru çıktısını (products.json) doğrular ve aktarır; --sentetik yalnız izole test DB'si içindir
  motor-aktar             Motor durum klasöründeki tamamlanmış turları aktarır (DERMAAI_MOTOR_AUTOSYNC açıkken)
  scrape-resume KOD       Durdurulan kaynağı elle yeniden açar (engel nedeni giderildikten ve izin doğrulandıktan sonra)
  scrape-decide ID --onayla|--reddet   Eşleşme önerisini onaylar/reddeder
  demo-requests           Landing page demo taleplerini listeler (e-postalar maskelenmeden, yalnız terminale)
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import os
import time
from pathlib import Path

from .config import PROJE_KOKU
from .db.session import oturum, tablolari_olustur
from .db.runtime_roles import require_runtime
from .services import accounts, collection, ingestion

ESKI_VERI = PROJE_KOKU / "data" / "legacy" / "2026-12-04T20-10_trendyol_sst_bestseller.jsonl"


def _saglayici(kaynak: str, butce):
    from .providers import market_data
    return market_data.saglayici_olustur(kaynak, butce)


def _scrape_komutu(a):
    """Çok platformlu pazar komutları. Hiçbiri ağ isteği atmaz; canlı toplama yalnız worker'da, izin kapısıyla ve varsayılan KAPALI."""
    from .scraping import ADAPTORLER
    from .services import pazar_teklif as pt
    if a.komut == "scrape-import":
        html = Path(a.dosya).read_text(encoding="utf-8")
        ad = ADAPTORLER[a.kod]
        if a.liste:
            for k in ad.liste_ayikla(html):
                print(k.platform_urun_id, k.url)
            return
        g = ad.urun_ayikla(html, a.url, dt.datetime.now(dt.timezone.utc).isoformat())
        with oturum() as s:
            print(f"{g.platform}/{g.platform_urun_id}: fiyat={g.fiyat} kalite={g.kalite:.0f} uyarı={g.uyarilar} → {pt.kaydet(s, [g])}")
    elif a.komut == "scrape-match":
        with oturum() as s:
            print(pt.eslestir(s))
    elif a.komut == "scrape-status":
        with oturum() as s:
            for o in pt.platform_ozeti(s):
                print(f"{o['ad']}: {o['teklif_sayisi']} teklif, kalite {o['ortalama_kalite']}, son güncelleme {o['son_basarili_guncelleme']}, "
                      f"durduruldu={o['durduruldu']}, canlı izin={o['canli_izinli']} {o['izin_eksikleri'] or ''}")
    elif a.komut == "scrape-category":
        with oturum() as s:
            pt.kategori_ekle(s, a.kod, a.yol, a.ad, a.grup)
            print("Kategori eklendi.")
    elif a.komut == "motor-import":
        from .services import motor_aktarim as ma
        yol = Path(a.dosya)
        with oturum() as s:
            r = ma.dosyadan_aktar(s, yol, kaynak="synthetic" if a.sentetik else "authorized_live", tur_id=a.tur or yol.parent.name,
                                  sentetik_izinli=a.sentetik, izin_referansi=os.environ.get("DERMAAI_SCRAPE_TRENDYOL_IZIN_REFERANSI") or None)
            print(r)
    elif a.komut == "motor-aktar":
        from .services import motor_aktarim as ma
        with oturum() as s:
            print(ma.klasorden_aktar(s))
    elif a.komut == "scrape-resume":
        with oturum() as s:
            pt.kaynagi_yeniden_ac(s, a.kod)
            print(f"{a.kod} yeniden açıldı (izin kapısı ayrıca denetlenir).")
    elif a.komut == "scrape-decide":
        with oturum() as s:
            t = pt.karar_ver(s, a.teklif_id, a.onayla)
            print(f"Teklif #{t.id}: {t.eslesme_durumu}")
    elif a.komut == "scrape-discover":
        html = Path(a.dosya).read_text(encoding="utf-8")
        adaylar = ADAPTORLER[a.kod].kategorileri_kesfet(html)
        for k in adaylar:
            print(f"{k.yol} | {k.ad} | grup={k.grup} | ust={k.ust_yol}")
        if a.kaydet and adaylar:
            with oturum() as s:
                print("Kaydedildi:", pt.kategorileri_kaydet(s, a.kod, adaylar))
    elif a.komut == "scrape-promote":
        if not a.evet:
            raise SystemExit("Verinin gerçek ve izinli olduğunu --evet ile onaylayın.")
        with oturum() as s:
            t = pt.kataloga_aktar(s, a.kod, kaynak_adi=a.kaynak, lisans=a.lisans)
            print(f"Tarama #{t.id}: {t.tekil_urun} ürün, durum={t.durum}, terfi={t.terfi} {t.terfi_gerekceleri or ''}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dermaai")
    alt = ap.add_subparsers(dest="komut", required=True)
    alt.add_parser("init-db")
    alt.add_parser("kaynak-durum", help="Kaynak kaydı ve güncel kararlar")
    p = alt.add_parser("kaynak-durdur", help="Kaynağın veri akışını ve ticari gösterimini hemen durdurur")
    p.add_argument("kod")
    p.add_argument("neden")
    p = alt.add_parser("kaynak-ac", help="Elle yapılan durdurmayı kaldırır")
    p.add_argument("kod")
    p = alt.add_parser("acik-veri-aktar", help="Open Beauty Facts CSV dışa aktarımını ayrı kütüphaneye yükler")
    p.add_argument("dosya")
    alt.add_parser("motor-durdurma-kaldir", help="Konteyner motor durdurma işaretini kaldırır (kaynak açmak bunu yapmaz)")
    p = alt.add_parser("import-legacy")
    p.add_argument("yol", nargs="?", default=str(ESKI_VERI))
    p = alt.add_parser("collect-public")
    p.add_argument("--sayfa", type=int, default=None)
    p = alt.add_parser("sync-seller")
    p.add_argument("org_id", type=int)
    p.add_argument("--gun", type=int, default=30)
    p.add_argument("--artimli", action="store_true", help="Son başarılı senkron imlecini kullan")
    p = alt.add_parser("import-file")
    p.add_argument("yol")
    p.add_argument("--kaynak", required=True, help="Veri tedarikçisinin adı")
    p.add_argument("--lisans", required=True, help="Lisans / sözleşme referansı")
    p.add_argument("--veri-tarihi", required=True, help="Verinin toplandığı tarih (ISO, ör. 2026-12-01T06:00:00+03:00)")
    p.add_argument("--evet", action="store_true", help="Veri gerçek ve kullanım hakkım var")
    p = alt.add_parser("market-target")
    p.add_argument("kaynak", choices=["roketfy", "maviapi"])
    p.add_argument("anahtar")
    p.add_argument("--url")
    p.add_argument("--oncelik", type=float, default=1.0)
    p = alt.add_parser("market-sync")
    p.add_argument("kaynak", choices=["roketfy", "maviapi"])
    p = alt.add_parser("market-quality")
    p.add_argument("kaynak", choices=["roketfy", "maviapi"])
    p = alt.add_parser("mavi-katalog", help="MaviAPI ile kontrollü katalog örneği (5 kredi/sayfa). Önce --kuru ile maliyeti görün.")
    p.add_argument("--sorgu", action="append", required=True, help="Arama ifadesi (tekrarlanabilir, en çok 12)")
    p.add_argument("--sayfa", type=int, default=3, help="Sorgu başına sayfa (1–10; sayfa ≈ 36 ürün)")
    p.add_argument("--hedef", type=int, default=300)
    p.add_argument("--kuru", action="store_true", help="Yalnız maliyeti hesapla; hiçbir istek atılmaz")
    p.add_argument("--evet", action="store_true", help="MaviAPI koşullarını ve kaynak site izinlerini kendim doğruladım; veri gerçektir")
    p = alt.add_parser("scrape-import")
    p.add_argument("kod", choices=["trendyol", "amazon_tr", "hepsiburada"])
    p.add_argument("dosya")
    p.add_argument("--url", required=True, help="Sayfanın özgün adresi (ürün kimliği buradan çıkarılır)")
    p.add_argument("--liste", action="store_true", help="Liste sayfası: yalnız bulunan ürün kimliklerini yazdırır, kaydetmez")
    alt.add_parser("scrape-match")
    alt.add_parser("scrape-status")
    p = alt.add_parser("scrape-category")
    p.add_argument("kod", choices=["trendyol", "amazon_tr", "hepsiburada"])
    p.add_argument("yol")
    p.add_argument("ad")
    p.add_argument("--grup")
    p = alt.add_parser("motor-import")
    p.add_argument("dosya")
    p.add_argument("--tur")
    p.add_argument("--sentetik", action="store_true")
    alt.add_parser("motor-aktar")
    p = alt.add_parser("scrape-resume")
    p.add_argument("kod", choices=["trendyol", "amazon_tr", "hepsiburada"])
    p = alt.add_parser("scrape-decide")
    p.add_argument("teklif_id", type=int)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--onayla", action="store_true")
    g.add_argument("--reddet", action="store_true")
    p = alt.add_parser("scrape-discover", help="Kayıtlı HTML sayfasından kategori ve alt kategorileri keşfeder (canlı istek yok)")
    p.add_argument("kod", choices=["trendyol", "amazon_tr", "hepsiburada"])
    p.add_argument("dosya")
    p.add_argument("--kaydet", action="store_true")
    p = alt.add_parser("scrape-promote", help="Toplanmış Trendyol gözlemlerini analiz kataloğuna aktarır (kalite kapısıyla)")
    p.add_argument("kod", choices=["trendyol"])
    p.add_argument("--kaynak", default="Trendyol Web Toplayıcı")
    p.add_argument("--lisans", required=True)
    p.add_argument("--evet", action="store_true")
    alt.add_parser("providers")
    alt.add_parser("daily")
    alt.add_parser("weekly-reports", help="Uygulama içi haftalık raporları hazırla")
    alt.add_parser("worker")
    p = alt.add_parser("create-account")
    p.add_argument("--organizasyon", required=True)
    p.add_argument("--eposta", required=True)
    alt.add_parser("payment-requests")
    p = alt.add_parser("confirm-payment")
    p.add_argument("referans")
    p.add_argument("--evet", action="store_true", help="Ödemenin alındığını doğruladım")
    alt.add_parser("demo-requests")
    p = alt.add_parser("privacy-erase-organization")
    p.add_argument("talep_id", type=int)
    p.add_argument("organizasyon_id", type=int)
    p.add_argument("--inceleme-onayli", action="store_true")
    p = alt.add_parser("privacy-retention")
    p.add_argument("denetim_esigi", help="ISO 8601 tarih ve saat dilimi")
    p.add_argument("--politika-onayli", action="store_true")
    a = ap.parse_args(argv)
    if a.komut in {"daily", "worker", "weekly-reports"}:
        require_runtime("dermaai_worker")

    if a.komut in ("kaynak-durum", "kaynak-durdur", "kaynak-ac", "acik-veri-aktar"):      # veritabanı gerektirmez
        from . import governance
        if a.komut == "kaynak-durdur":
            governance.durdur(a.kod, a.neden)
            if (governance.kayit(a.kod) or {}).get("platform") == "trendyol":
                from .services import motor_durum
                yazilan = motor_durum.motoru_durdur()
                print(f"Bağımsız motora STOP yazıldı: {', '.join(yazilan)}" if yazilan else
                      "UYARI: motora STOP yazılamadı (klasör tanımsız veya salt okunur); bağımsız motoru ayrıca durdurun.")
        elif a.komut == "kaynak-ac":
            governance.ac(a.kod)
        elif a.komut == "acik-veri-aktar":
            from .acik_veri import obf
            print(obf.ice_aktar(Path(a.dosya)))
            return
        durdurulan = governance.durdurulanlar()
        for r in governance.kayitlar():
            gosterim = "gösterilebilir" if governance.karar(r["kod"], "ticari_gosterim")[0] else "ticari gösterim kapalı"
            print(f"{r['kod']:<22} {r['durum']:<12} {gosterim}" + (f" · DURDURULDU: {durdurulan[r['kod']]}" if r["kod"] in durdurulan else ""))
    elif a.komut == "motor-durdurma-kaldir":
        from .services import motor_durum
        print("Durdurma işareti kaldırıldı." if motor_durum.motor_isaretini_kaldir() else "Kaldırılacak durdurma işareti yok.")
    elif a.komut == "init-db":
        tablolari_olustur()
        print("Tablolar hazır.")
    elif a.komut == "import-legacy":
        if not Path(a.yol).is_file():
            raise SystemExit("Karantina arşivi bu kurulumda yok: dağıtım imajına ve sürüm paketine bilerek alınmaz. Yalnız izole demo ortamında dosya yolunu verin.")
        with oturum() as s:
            t = ingestion.eski_veriyi_aktar(s, Path(a.yol))
            print(f"Tarama #{t.id}: {t.tekil_urun} ürün, terfi={t.terfi} {t.terfi_gerekceleri or ''}")
    elif a.komut == "collect-public":
        with oturum() as s:
            collection.kamu_taramasi(s, sayfa=a.sayfa)
    elif a.komut == "sync-seller":
        with oturum() as s:
            t = collection.satici_senkron(s, a.org_id, a.gun, artimli=a.artimli)
            print(f"Tarama #{t.id}: {t.durum}, {t.kayit_sayisi} satır")
    elif a.komut == "import-file":
        if not a.evet:
            raise SystemExit("Verinin gerçek (sentetik değil) ve kullanım hakkınız olduğunu --evet ile onaylayın.")
        with oturum() as s:
            t = ingestion.lisansli_dosya_aktar(s, Path(a.yol), a.kaynak, a.lisans, a.veri_tarihi)
            print(f"Tarama #{t.id}: {t.tekil_urun} ürün, durum={t.durum}, terfi={t.terfi} {t.terfi_gerekceleri or ''}")
    elif a.komut == "providers":
        from . import providers
        with oturum() as s:
            for d in providers.durumlar(s):
                if d.kapsam == "platform":
                    print(f"{'HAZIR ' if d.hazir else 'EKSIK '} {d.ad} [{d.veri_turu}] {'; '.join(d.eksikler)}")
            print("Trendyol Satıcı API organizasyon bazlıdır: Hesap ayarları → Veri kaynakları.")
    elif a.komut == "market-target":
        from .services import market_store
        with oturum() as s:
            h = market_store.hedef_ekle(s, a.kaynak, a.anahtar, a.url, a.oncelik)
            print(f"Hedef kaydedildi: {h.kaynak} {h.urun_anahtari}. Çağrı yapılmadı.")
    elif a.komut == "market-sync":
        from .providers import market_data
        from .services import market_store
        pre = a.kaynak.upper()
        gunluk, aylik = int(os.getenv(f"{pre}_DAILY_CREDITS", "0") or 0), int(os.getenv(f"{pre}_MONTHLY_CREDITS", "0") or 0)
        sag = _saglayici(a.kaynak, market_data.KrediBudcesi(gunluk, aylik))
        try:
            with oturum() as s:
                r = market_store.senkronize_et(s, sag, gunluk, aylik)
                print(f"İstenen {r.istenen}, çekilen {r.cekilen}, yazılan {len(r.yazilan)}, kredi {r.kullanilan_kredi}, hata {len(r.hatalar)}.")
        except market_data.SaglayiciHazirDegil as e:
            print(f"Sağlayıcı hazır değil, çağrı yapılmadı: {e}")
            raise SystemExit(2)
    elif a.komut == "mavi-katalog":
        from .providers import licensed_file, market_data, maviapi_katalog
        from .services import market_store
        maliyet = len(a.sorgu) * a.sayfa * market_data.MaviApiSaglayici.kredi_basina
        print(f"Plan: {len(a.sorgu)} sorgu × {a.sayfa} sayfa × {market_data.MaviApiSaglayici.kredi_basina} kredi = en çok {maliyet} kredi (≈ {len(a.sorgu) * a.sayfa * 36} ürün kartı).")
        if a.kuru:
            return
        if not a.evet:
            raise SystemExit("MaviAPI koşullarını ve kaynak site izinlerini doğruladığınızı, verinin gerçek olduğunu --evet ile onaylayın.")
        gunluk, aylik = int(os.getenv("MAVIAPI_DAILY_CREDITS", "0") or 0), int(os.getenv("MAVIAPI_MONTHLY_CREDITS", "0") or 0)
        simdi = dt.datetime.now(dt.timezone.utc)
        with oturum() as s:
            sag = _saglayici("maviapi", market_store.DefterliButce(s, "maviapi", gunluk, aylik, simdi))
            try:
                r, tarama = maviapi_katalog.katalog_aktar(s, sag, a.sorgu, a.sayfa, simdi, a.hedef)
            except market_data.SaglayiciHazirDegil as e:
                print(f"Sağlayıcı hazır değil, çağrı yapılmadı: {e}")
                raise SystemExit(2)
            print(f"Çağrı {r.cagri}, kredi {r.kredi}, benzersiz ürün {len(r.satirlar)}, atlanan kart {r.atlanan}, varyant tekrarı {r.varyant_tekrari}, hata {r.hatalar}, şema uyarısı {r.sema_uyarilari}")
            if tarama is None:
                s.commit()
                raise SystemExit("Doğrulanabilir ürün kartı alınamadı; katalog yazılmadı.")
            print(f"Tarama #{tarama.id}: {tarama.tekil_urun} ürün, durum={tarama.durum}, terfi={tarama.terfi} {tarama.terfi_gerekceleri or ''}")
    elif a.komut == "market-quality":
        import json
        from .services import market_store
        with oturum() as s:
            print(json.dumps(market_store.kalite_olcumu(s, a.kaynak), ensure_ascii=False, indent=1))
    elif a.komut == "daily":
        collection.zamanlanmis_guncelleme()
    elif a.komut == "weekly-reports":
        from .services import weekly_reports
        print(f"Hazırlanan haftalık rapor: {weekly_reports.dagit()}")
    elif a.komut == "worker":
        saat = int(os.getenv("DAILY_UPDATE_HOUR", "6"))
        pazar_acik = os.getenv("DERMAAI_MARKET_AUTOSYNC", "false").lower() in {"1", "true", "evet"}
        scrape_acik = os.getenv("DERMAAI_SCRAPE_AUTOSYNC", "false").lower() in {"1", "true", "evet"}
        motor_acik = os.getenv("DERMAAI_MOTOR_AUTOSYNC", "false").lower() in {"1", "true", "yes", "on", "evet"}
        pazar_acik = pazar_acik or scrape_acik or motor_acik   # hepsi varsayılan KAPALI; döngü yalnız biri açıksa sık uyanır
        tik = max(5, int(os.getenv("DERMAAI_MARKET_TICK_MINUTES", "60") or 60))
        print(f"Günlük güncelleme her gün {saat:02d}:00 (UTC) çalışacak. Pazar API otomatik güncellemesi: {'AÇIK, her ' + str(tik) + ' dk kontrol' if pazar_acik else 'KAPALI'}.")

        def sonraki_gunluk():
            simdi = dt.datetime.now(dt.timezone.utc)
            hedef = simdi.replace(hour=saat, minute=0, second=0, microsecond=0)
            return hedef if hedef > simdi else hedef + dt.timedelta(days=1)
        hedef = sonraki_gunluk()
        while True:
            uyku = (hedef - dt.datetime.now(dt.timezone.utc)).total_seconds()
            time.sleep(max(1.0, min(uyku, tik * 60) if pazar_acik else uyku))
            if dt.datetime.now(dt.timezone.utc) >= hedef:
                hedef = sonraki_gunluk()
                try:
                    collection.zamanlanmis_guncelleme()
                except Exception as e:  # süreç düşmesin, bir sonraki gün tekrar denesin
                    print(f"Günlük güncelleme hatası: {type(e).__name__}")
                if os.getenv("DERMAAI_WEEKLY_REPORTS_ENABLED", "false").lower() == "true":
                    from .services import weekly_reports
                    try:
                        print(f"Hazırlanan haftalık rapor: {weekly_reports.dagit()}")
                    except Exception as e:
                        print(f"Haftalık rapor hatası: {type(e).__name__}")
            if pazar_acik:                             # VARSAYILAN KAPALI; sağlayıcı hazır değilse tur hiçbir istek atmaz
                try:
                    from .services import market_scheduler
                    with oturum() as ms:
                        print(f"Pazar güncelleme turu: {market_scheduler.tur(ms)}")
                except Exception as e:
                    print(f"Pazar güncelleme hatası: {type(e).__name__}")
                try:                                   # çok platformlu toplama: kendi anahtarı + kaynak başına izin kapısı
                    from .scraping import zamanlayici
                    with oturum() as ms:
                        print(f"Çok platformlu güncelleme turu: {zamanlayici.tur(ms)}")
                except Exception as e:
                    print(f"Çok platformlu güncelleme hatası: {type(e).__name__}")
                if motor_acik:                         # bağımsız motorun tamamlanan paketleri: manifest + defter denetimli, istek atmaz
                    try:
                        from .services import motor_aktarim
                        with oturum() as ms:
                            r = motor_aktarim.klasorden_aktar(ms)
                        sayim = {d: sum(1 for t in r["turlar"] if t["durum"] == d) for d in ("aktarildi", "atlandi_tekrar", "reddedildi")}
                        print(f"Motor paket aktarımı: {r['durum']} {sayim}")
                    except Exception as e:
                        print(f"Motor aktarım hatası: {type(e).__name__}")
    elif a.komut.startswith(("scrape-", "motor-")):
        _scrape_komutu(a)
    elif a.komut == "create-account":
        sifre = os.getenv("DERMAAI_INITIAL_PASSWORD") or getpass.getpass("Parola (en az 10 karakter): ")
        with oturum() as s:
            k = accounts.kayit(s, a.organizasyon, a.eposta, sifre)
            print(f"Kullanıcı #{k.id} (sahip) ve organizasyon #{k.organizasyon_id} oluşturuldu (Starter denemesi).")
    elif a.komut == "payment-requests":
        from sqlalchemy import select
        from .db.models import OdemeTalebi
        with oturum() as s:
            for t in s.scalars(select(OdemeTalebi).order_by(OdemeTalebi.id.desc())):
                print(f"#{t.id} org={t.organizasyon_id} plan={t.plan_kodu} durum={t.durum} ref={t.dis_referans} tutar={t.tutar}")
    elif a.komut == "confirm-payment":
        if not a.evet:
            raise SystemExit("Ödemenin banka/sağlayıcı kaydında GERÇEKTEN alındığını doğruladıysanız --evet ekleyin.")
        from .services import billing
        with oturum() as s:
            t = billing.odeme_onayla(s, a.referans)
            print(f"Talep #{t.id} onaylandı; organizasyon #{t.organizasyon_id} planı: {t.plan_kodu}")
    elif a.komut == "demo-requests":
        from sqlalchemy import select
        from .db.models import DemoTalebi
        with oturum() as s:
            for t in s.scalars(select(DemoTalebi).order_by(DemoTalebi.id.desc())):
                print(f"#{t.id} {t.olusturma:%Y-%m-%d} {t.ad_soyad} <{t.eposta}> {t.sirket or ''}")
    elif a.komut in {"privacy-erase-organization", "privacy-retention"}:
        from .services import privacy

        with oturum() as s:
            if a.komut == "privacy-erase-organization":
                if not a.inceleme_onayli:
                    ap.error("İncelenmiş ve yetkili onaylı talep gerekli.")
                privacy.kurulus_sil(s, a.talep_id, a.organizasyon_id)
            else:
                if not a.politika_onayli:
                    ap.error("Onaylı saklama politikası gerekli.")
                sonuc = privacy.saklama_uygula(s, dt.datetime.fromisoformat(a.denetim_esigi))
                print(sonuc)


if __name__ == "__main__":
    main()
