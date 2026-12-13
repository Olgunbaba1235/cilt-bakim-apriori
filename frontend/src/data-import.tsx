import { useState } from "react";
import { request } from "./api";
import { DataTable, Metrics, display, record, rows, type Row } from "./components/analytics";
import { errorText } from "./components/workspace";
import { Button } from "./components/ui/button";

const TYPES: Record<string, string> = {
  siparis: "Siparişler", maliyet: "Ürün maliyeti (+komisyon, kargo, KDV, stok)", stok: "Stok", harcama: "Reklam / kampanya harcaması", hakedis: "Hakediş (mutabakat; kaydedilmez)",
};
const STATUS: Record<string, string> = {
  uyumlu: "Uyumlu", fark: "Fark var", hakedis_yok: "Hakediş yok", siparis_yok: "Sipariş yok", iade_hakedis_yok: "İade, hakediş yok", iade_eslesmedi: "İade kesintisi yok", beklenen_hesaplanamadi: "Beklenen hesaplanamadı",
};

/** CSV/Excel ile veri aktarımı: önizleme → sütun eşleştirme → hatalı satır raporu → kaydet. Hakediş yalnız mutabakat hesaplar. */
export function DataImport({ onDone }: { onDone: () => void }) {
  const [type, setType] = useState("siparis");
  const [file, setFile] = useState<File | null>(null);
  const [map, setMap] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Row | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [base, setBase] = useState("kdv_haric");
  const [vat, setVat] = useState(false);

  async function send(action: "onizle" | "uygula", nextFile = file, nextMap = map, nextType = type) {
    if (!nextFile) return;
    setBusy(true); setError(""); if (action === "onizle") setNote("");
    try {
      const params = new URLSearchParams({ tur: nextType, dosya: nextFile.name, islem: action, eslesme: JSON.stringify(nextMap), komisyon_tabani: base, komisyona_kdv_ekle: String(vat) });
      const response = await request<Row>(`/satis/aktar?${params}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: nextFile });
      setResult(response);
      if (action === "uygula") {
        const done = record(response.sonuc);
        setNote(nextType === "hakedis" ? "Mutabakat hesaplandı (kaydedilmedi)." : `Aktarıldı: ${Object.entries(done).filter(([, v]) => typeof v === "number").map(([k, v]) => `${k.replaceAll("_", " ")} ${v}`).join(", ")}.`);
        if (nextType !== "hakedis") onDone();
      }
    } catch (failure) { setError(errorText(failure)); setResult(null); }
    finally { setBusy(false); }
  }
  const fields = record(result?.alanlar);
  const headers = Array.isArray(result?.basliklar) ? (result?.basliklar as string[]) : [];
  const matching = record(result?.eslesme);
  const missing = Array.isArray(result?.eksik_sutun) ? (result?.eksik_sutun as string[]) : [];
  const valid = Number(result?.gecerli_satir ?? 0);
  const written = result?.yazildi === true;
  const recon = record(result?.mutabakat);
  return <details className="panel"><summary>Dosyadan veri aktar (CSV / Excel)</summary>
    <p className="muted">Trendyol API bağlantısı olmadan da başlayabilirsiniz. Şablonu indirin, doldurun, yükleyin; kaydetmeden önce önizlersiniz. Hatalı satırlar atlanır ve listelenir, tekrar eden kayıtlar yinelenmez. Dosya en çok 5 MiB, UTF-8 CSV veya XLSX.</p>
    <div className="table-filters">{Object.entries(TYPES).map(([key, label]) =>
      <a key={key} className="inline-link" href={`/api/satis/sablon/${key}`} download>{label.split(" (")[0]} şablonu</a>)}</div>
    <div className="import-grid">
      <label>Veri türü<select value={type} onChange={(event) => { setType(event.target.value); setMap({}); setResult(null); setNote(""); if (file) void send("onizle", file, {}, event.target.value); }}>
        {Object.entries(TYPES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <label>CSV veya Excel dosyası<input type="file" accept=".csv,.xlsx" onChange={(event) => { const next = event.target.files?.[0] ?? null; setFile(next); setMap({}); setResult(null); setNote(""); if (next) void send("onizle", next, {}); }} /></label>
    </div>
    {busy && <p role="status" className="muted">Dosya işleniyor…</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {note && <p className="demo-note" role="status">{note}</p>}
    {result && <>
      <Metrics values={[["Toplam satır", result.toplam_satir], ["Geçerli satır", valid], ["Hatalı satır", result.hatali_satir], ["Dosyada tekrar", result.tekrar_dosyada]]} />
      {missing.length > 0 && <p className="error" role="alert">Zorunlu sütun eşleşmedi: {missing.join(", ")}. Aşağıdan dosyanızdaki sütunu seçin.</p>}
      <h3>Sütun eşleştirme</h3>
      <div className="import-grid">{Object.entries(fields).map(([field, info]) => <label key={field}>{display(record(info).ad)}{record(info).zorunlu ? " *" : ""}
        <select value={String(matching[field] ?? "")} disabled={busy} onChange={(event) => { const next = { ...map, [field]: event.target.value }; setMap(next); void send("onizle", file, next); }}>
          <option value="">— yok —</option>{headers.map((header) => <option key={header} value={header}>{header}</option>)}</select></label>)}</div>
      {rows(result.ornek).length > 0 && <><h3>Önizleme (ilk 5 geçerli satır)</h3>
        <DataTable data={rows(result.ornek)} columns={Object.keys(rows(result.ornek)[0]).map((key) => [key, key.replaceAll("_", " ")] as [string, string])} /></>}
      {rows(result.hatalar).length > 0 && <><h3>Hatalı satırlar (atlanır)</h3>
        <DataTable data={rows(result.hatalar)} columns={[["satir", "Dosya satırı"], ["mesaj", "Sorun"]]} /></>}
      {type === "hakedis" && <div className="import-grid">
        <label>Komisyon tabanı (hakedişe göre doğrulayın)<select value={base} onChange={(event) => setBase(event.target.value)}><option value="kdv_haric">KDV hariç tutar</option><option value="kdv_dahil">KDV dahil tutar</option></select></label>
        <label className="confirm-import"><input type="checkbox" checked={vat} onChange={(event) => setVat(event.target.checked)} /> Hakedişte komisyon üzerine KDV de kesiliyor</label>
      </div>}
      {type === "hakedis" && recon.yapildi === true && <>
        <h3>Mutabakat sonucu</h3>
        <p className="muted">{display(recon.varsayimlar)} Bu hesap yüklediğiniz dosyaya dayanır; Trendyol finans raporuyla doğrulanmamıştır.</p>
        <Metrics values={[["Hesaplanabilen toplam fark (TL)", recon.toplam_fark_hesaplanabilen], ["Eksik maliyetli ürün", Array.isArray(recon.maliyeti_eksik_barkod) ? recon.maliyeti_eksik_barkod.length : 0], ["Geçersiz hakediş satırı", recon.gecersiz_hakedis_satiri]]} />
        <DataTable data={Object.entries(record(recon.durumlar)).map(([k, v]) => ({ durum: STATUS[k] ?? k, adet: v }))} columns={[["durum", "Durum"], ["adet", "Sipariş"]]} />
        <DataTable data={rows(recon.satirlar).slice(0, 50).map((r) => ({ ...r, durum: STATUS[String(r.durum)] ?? r.durum }))}
          columns={[["siparis_no", "Sipariş"], ["durum", "Durum"], ["beklenen_net", "Beklenen net"], ["gerceklesen_net", "Gerçekleşen net"], ["fark", "Fark"], ["aciklama", "Açıklama"]]} />
      </>}
      {type === "hakedis" && recon.yapildi === false && <p className="muted">{display(recon.mesaj)}</p>}
      <div className="table-filters">
        <Button disabled={busy || valid === 0 || missing.length > 0 || (written && type !== "hakedis")} onClick={() => void send("uygula")}>
          {type === "hakedis" ? "Mutabakatı hesapla" : written ? "Kaydedildi" : `${valid} geçerli satırı kaydet`}</Button>
      </div>
    </>}
  </details>;
}
