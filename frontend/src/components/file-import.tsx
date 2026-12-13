import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { request } from "../api";
import { DataTable, Empty, Metrics, Panel, Resource, display, rows, type Row } from "./analytics";
import { Button } from "./ui/button";
import { errorText } from "./workspace";

type Access = { inceleme: boolean; aktarim: boolean; azami_bayt: number };
type Result = { durum: string; terfi: boolean; tekil_urun: number; tarama_id?: number; gerekceler?: string[]; kalite?: Row; hatalar?: Row[] };

export function FileImport({ imported }: { imported: () => void }) {
  return <Panel title="CSV ve Excel aktarımı" note="Dosya önizlemesi veri yazmadan satırları, kaliteyi ve kabul eşiklerini değerlendirir.">
    <Resource<Access> path="/veri/aktarim" empty={<Empty>Dosya aktarımı için API şema sürümü 0004 gerekir.</Empty>}>
      {(access) => access.inceleme ? <ImportForm access={access} imported={imported} /> :
        <Empty>Dosya aktarımı bu ortamda kapalı veya platform yöneticisi yetkisi gerektiriyor.</Empty>}
    </Resource>
  </Panel>;
}

function ImportForm({ access, imported }: { access: Access; imported: () => void }) {
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const write = button?.value === "aktar";
    const file = fields.get("dosya");
    const date = new Date(String(fields.get("tarih")));
    if (!(file instanceof File) || !file.size || file.size > access.azami_bayt || !Number.isFinite(date.getTime())) {
      setError("Geçerli veri tarihi ve 5 MiB sınırı içinde CSV veya XLSX dosyası seçin."); return;
    }
    if (write && (!access.aktarim || !confirmed || !result?.terfi || result.tarama_id)) return;
    setError(""); setPending(true);
    try {
      const params = new URLSearchParams({ dosya: file.name, kaynak: String(fields.get("kaynak")), lisans: String(fields.get("lisans")),
        veri_tarihi: date.toISOString(), islem: write ? "aktar" : "incele", hak_onayi: String(write && confirmed) });
      const response = await request<Result>(`/veri/aktarim?${params}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file });
      setResult(response);
      if (response.tarama_id) imported();
    } catch (failure) { setError(errorText(failure)); }
    finally { setPending(false); }
  }
  return <>
    <form className="stack mt-4" onSubmit={submit}>
      <fieldset disabled={pending} onChange={() => { setResult(undefined); setConfirmed(false); }}>
        <div className="import-grid">
          <label>CSV veya Excel dosyası<input name="dosya" type="file" accept=".csv,.xlsx" required /></label>
          <label>Veri tedarikçisi<input name="kaynak" required maxLength={200} /></label>
          <label>{access.aktarim ? "Lisans referansı" : "İnceleme referansı"}<input name="lisans" required maxLength={200} /></label>
          <label>Veri gözlem zamanı<input name="tarih" type="datetime-local" required /></label>
        </div>
      </fieldset>
      <p className="muted">UTF-8 CSV veya XLSX, en çok 5 MiB. Zorunlu kolonlar urun_id, ad, marka, kategori ve fiyat. Tam içerik listesi varsa inci kolonunda noktalı virgülle ayırın.</p>
      {access.aktarim && <label className="confirm-import"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /> Verinin lisanslı olduğunu ve kullanım hakkım bulunduğunu onaylıyorum.</label>}
      <div className="table-filters">
        <Button type="submit" value="incele" disabled={pending}>{pending ? "Dosya işleniyor…" : "Dosyayı doğrula"}</Button>
        {access.aktarim && result?.terfi && !result.tarama_id && <Button type="submit" value="aktar" variant="outline" disabled={pending || !confirmed}>Aktarımı kaydet</Button>}
      </div>
    </form>
    {error && <p className="error" role="alert">{error}</p>}
    {result && <div className="stack" aria-live="polite">
      <p className="demo-note">{result.tarama_id ? "İşlem kaydedildi." : "Önizleme tamamlandı. Veritabanına kayıt yazılmadı."}</p>
      <Metrics values={[["Kalite skoru", result.kalite?.skor], ["Tekil ürün", result.tekil_urun], ["Geçersiz satır", result.kalite?.gecersiz_satir], ["Kabul eşiği", result.terfi ? "Geçti" : "Geçemedi"]]} />
      {!!result.gerekceler?.length && <p className="muted">{display(result.gerekceler)}</p>}
      {!!rows(result.hatalar).length && <DataTable data={rows(result.hatalar)} columns={[["satir", "Konum"], ["asama", "Aşama"], ["mesaj", "Mesaj"]]} />}
      {result.tarama_id && <Link className="inline-link" to={`/veri-isleme?tarama=${result.tarama_id}`}>İşlem kaydını aç</Link>}
    </div>}
  </>;
}
