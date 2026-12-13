import { DataTable, Metrics, Panel, display, record, rows, type Row } from "./components/analytics";

const STATES: Record<string, string> = {
  yapilandirilmamis: "Bağlı değil", henuz_calismadi: "Henüz çalışmadı", okunamadi: "Durum okunamadı", uyumsuz: "Uyumsuz durum dosyası",
  hazir: "Beklemede", calisiyor: "Çalışıyor", yanit_yok: "Yanıt yok", calismiyor: "Motor çalışmıyor", durduruldu: "Durduruldu", erisim_engeli: "Erişim engeli", devre_kesici: "Devre kesici açık",
};
const JOB_STATES: Record<string, string> = {
  completed: "Tamamlandı", limited: "Kısmi", empty: "Ürün yok", running: "Sürüyor", failed: "Başarısız", interrupted: "Yarıda kaldı",
};
const when = (value: unknown) => typeof value === "string" ? new Date(value).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }) : "—";

/** Bağımsız Trendyol motorunun status.json özeti. Salt okunur: buradan tarama başlatılmaz, canlı mod açılmaz. */
export function EngineStatus({ status }: { status: Row }) {
  const state = String(status.durum ?? "yapilandirilmamis");
  const synthetic = status.veri_turu === "sentetik";
  const scan = record(status.son_tarama), queue = record(status.kuyruk), report = record(status.son_rapor), storage = record(status.depolama);
  return <Panel title="Bağımsız Trendyol motoru durumu" note="Motorun son durum dosyasından salt okunur özet. Bu ekrandan tarama başlatılmaz.">
    {state === "yapilandirilmamis" ? <p className="muted">Motor klasörü tanımlı değil (DERMAAI_MOTOR_KLASOR).</p> : <>
      <p className="muted"><strong>Veri türü: {synthetic ? "Sentetik test verisi (gerçek Trendyol verisi değil)" : "Canlı mod (toplama yalnız yazılı izinle)"}</strong>
        {" · "}Otomatik aktarım {status.otomatik_aktarim ? "açık" : "kapalı"}{status.guncelleme ? ` · Durum zamanı ${when(status.guncelleme)}` : ""}</p>
      {state === "erisim_engeli" && <p className="error" role="alert">Erişim engeli nedeniyle canlı tarama durduruldu: {display(status.erisim_engeli)}. Engel aşılmaz; operatör incelemesi gerekir.</p>}
      {state === "calismiyor" && <p className="error" role="alert">Motor döngüsü çalışmıyor; aşağıdaki değerler son turdan kalmadır.</p>}
      {state === "yanit_yok" && <p className="error" role="alert">Motor “çalışıyor” durumunda kalmış ve iki saati aşkın süredir güncellenmemiş.</p>}
      <Metrics values={[
        ["Çalışma durumu", STATES[state] ?? state],
        ["Son tarama", scan.started ? `${when(scan.finished ?? scan.started)} · ${JOB_STATES[String(scan.status)] ?? scan.status}` : "—"],
        ["Sonraki görev", when(status.sonraki_gorev)],
        ["Ürün sayısı", status.urun_sayisi ?? "—"],
        ["Varyant sayısı", status.varyant_sayisi ?? "—"],
        ["Vadesi gelen görev", queue.due ?? "—"],
        ["Başarısız görev", queue.dead ?? "—"],
        ["Paket / arşiv", storage.batches == null ? "—" : `${storage.batches} / ${storage.archives}`],
      ]} />
      {report.status ? <p className="muted">Son tur: {display(report.pages_processed)} sayfa · {display(report.new_products)} yeni ürün · {display(report.updated_products)} güncellenen ·
        {" "}{display(report.price_changes)} fiyat değişimi · {display(report.failed_pages)} başarısız sayfa · {display(report.quarantined_records)} karantina</p> : null}
      <h3 className="mt-4 font-semibold">Motor hata kayıtları</h3>
      <DataTable data={rows(status.hatalar).map((row) => ({ ...row, zaman: when(row.zaman) }))}
        columns={[["zaman", "Zaman"], ["tur", "Tür"], ["url", "Adres"], ["neden", "Hata"]]} empty="Motorda kayıtlı hata yok." />
    </>}
  </Panel>;
}
