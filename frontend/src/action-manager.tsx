import { useState } from "react";
import { request } from "./api";
import { Empty, Panel, display, record, rows, type Row } from "./components/analytics";
import { errorText } from "./components/workspace";
import { Button } from "./components/ui/button";

const tl = (value: unknown) => typeof value === "number" ? `${value.toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} TL` : "—";
const STATES: Record<string, string> = { acik: "Açık", inceleniyor: "İnceleniyor", tamamlandi: "Tamamlandı", ertelendi: "Ertelendi", reddedildi: "Reddedildi" };
const LEVELS: Record<string, string> = { kritik: "Kritik", yuksek: "Yüksek", orta: "Orta", dusuk: "Düşük" };

async function decide(body: Row) {
  return request<Row>("/satis/aksiyon-karar", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

/** Önerinin karar paneli: durum, not, öncelik, uygulama tarihi ve (tamamlandıysa) önce/sonra gözlemi. */
export function ActionControls({ a, canWrite, onChange }: { a: Row; canWrite: boolean; onChange: () => void }) {
  const key = String(a.anahtar ?? "");
  const state = record(a.yonetim);
  const [note, setNote] = useState(String(state.not ?? ""));
  const [date, setDate] = useState(String(state.uygulama_tarihi ?? ""));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [outcome, setOutcome] = useState<Row | null>(state.sonuc ? (state.sonuc as Row) : null);
  const current = String(state.durum ?? "acik");
  if (!key) return null;
  const version = typeof state.versiyon === "number" ? state.versiyon : undefined;

  async function run(body: Row, done?: () => void) {
    setBusy(true); setError("");
    try { await decide({ anahtar: key, versiyon: version, ...body }); done?.(); onChange(); }
    catch (failure) { setError(errorText(failure)); }
    finally { setBusy(false); }
  }
  async function evaluate() {
    setBusy(true); setError("");
    try {
      const result = await request<Row>("/satis/aksiyon-sonuc", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ anahtar: key, gun: 14 }) });
      setOutcome(result);
    } catch (failure) { setError(errorText(failure)); }
    finally { setBusy(false); }
  }
  const before = record(outcome?.once), after = record(outcome?.sonra);
  return <details className="action-controls">
    <summary>Karar ve takip · {STATES[current]}{a.tamamlandi_ama_suruyor ? " · sorun sürüyor" : ""}</summary>
    {canWrite ? <div className="stack">
      <div className="row" role="group" aria-label="Aksiyon durumu">
        <Button variant="outline" disabled={busy} onClick={() => run({ durum: "inceleniyor" })}>İnceleniyor</Button>
        <Button variant="outline" disabled={busy} onClick={() => run({ durum: "tamamlandi", uygulama_tarihi: date || undefined })}>Tamamlandı</Button>
        <Button variant="outline" disabled={busy} onClick={() => run({ durum: "ertelendi", ertele_gun: 7 })}>7 gün ertele</Button>
        <Button variant="outline" disabled={busy} onClick={() => run({ durum: "reddedildi" })}>Reddet</Button>
        {current !== "acik" && <Button variant="outline" disabled={busy} onClick={() => run({ durum: "acik" })}>Yeniden aç</Button>}
      </div>
      <label>Uygulama tarihi (tamamlandıysa)<input type="date" value={date} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setDate(e.target.value)} /></label>
      <label>Öncelik
        <select value={String(state.oncelik ?? "")} disabled={busy} onChange={(e) => run({ oncelik: e.target.value })}>
          <option value="">Önerilen ({LEVELS[String(a.oncelik_orijinal ?? a.oncelik)] ?? "—"})</option>
          {Object.entries(LEVELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select></label>
      <label>Not<textarea rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></label>
      <Button variant="outline" disabled={busy || note === String(state.not ?? "")} onClick={() => run({ not: note })}>Notu kaydet</Button>
      {current === "tamamlandi" && <Button variant="outline" disabled={busy} onClick={evaluate}>Sonucu değerlendir (14 gün öncesi / sonrası)</Button>}
    </div> : <p className="muted">Karar vermek için yazma yetkisi gerekir.</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {!!outcome && (outcome.yeterli === false ? <p role="status">{String(outcome.mesaj)}</p> : <div role="status">
      <table><caption>Uygulama öncesi ve sonrası (gözlem)</caption>
        <thead><tr><th>Ölçü</th><th>Önce</th><th>Sonra</th></tr></thead>
        <tbody>
          <tr><td>Net adet</td><td>{display(before.net_adet)}</td><td>{display(after.net_adet)}</td></tr>
          <tr><td>Net ciro</td><td>{tl(before.net_ciro)}</td><td>{tl(after.net_ciro)}</td></tr>
          <tr><td>Katkı kârı</td><td>{tl(before.katki_kari)}</td><td>{tl(after.katki_kari)}</td></tr>
        </tbody></table>
      {typeof outcome.gozlenen_haftalik_katki_degisimi_tl === "number" && <p>Gözlenen haftalık katkı değişimi: <strong>{tl(outcome.gozlenen_haftalik_katki_degisimi_tl)}</strong>
        {typeof outcome.tahmini_haftalik_etki_tl === "number" && outcome.tahmini_haftalik_etki_tl > 0 && <> · öneri anındaki tahmin: {tl(outcome.tahmini_haftalik_etki_tl)} ({String(outcome.tahmin_turu ?? "varsayım")})</>}</p>}
      {!!outcome.katki_notu && <p className="muted">{String(outcome.katki_notu)}</p>}
      <p className="muted">{String(outcome.uyari)}</p>
    </div>)}
  </details>;
}

/** Verilen kararların özeti: ertelenen/reddedilen/tamamlanan öneriler tekrar listelenmez, burada kalır. */
export function DecisionHistory({ items, hidden, onChange, canWrite }: { items: Row[]; hidden: Row; onChange: () => void; canWrite: boolean }) {
  const [error, setError] = useState("");
  if (!items.length) return null;
  async function reopen(key: string) {
    setError("");
    try { await decide({ anahtar: key, durum: "acik" }); onChange(); } catch (failure) { setError(errorText(failure)); }
  }
  const hiddenTotal = Object.values(hidden).reduce<number>((n, v) => n + (typeof v === "number" ? v : 0), 0);
  return <Panel title="Verdiğiniz kararlar" note={hiddenTotal ? `${hiddenTotal} öneri karar nedeniyle listeden gizlendi; ertelenenler süre dolunca, tamamlananlar sorun sürerse geri gelir.` : undefined}>
    {error && <p className="error" role="alert">{error}</p>}
    <ul className="stack" aria-label="Karar geçmişi">
      {items.slice(0, 10).map((r) => <li key={String(r.anahtar)}>
        <strong>{String(r.baslik)}</strong> <span className="muted">· {STATES[String(r.durum)]}
          {r.ertele_bitis ? ` (${display(r.ertele_bitis)} tarihine kadar)` : ""}{r.uygulama_tarihi ? ` · uygulama ${display(r.uygulama_tarihi)}` : ""}</span>
        {!!r.not && <><br /><span>{String(r.not)}</span></>}
        {canWrite && String(r.durum) !== "inceleniyor" && <> <Button variant="outline" onClick={() => reopen(String(r.anahtar))}>Yeniden aç</Button></>}
      </li>)}
    </ul>
  </Panel>;
}

export { Empty, rows };
