import { useEffect, useState } from "react";
import { request } from "./api";
import { DataTable, Empty, Metrics, Panel, display, record, rows, type Row } from "./components/analytics";
import { errorText } from "./components/workspace";
import { Button } from "./components/ui/button";

const tl = (value: unknown) => typeof value === "number" ? `${value.toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} TL` : "—";
const signed = (value: unknown) => typeof value === "number" ? `${value > 0 ? "+" : ""}${tl(value)}` : "—";
const METHODS: Record<string, string> = { ciro: "Net ciro payına göre", adet: "Net satış adedine göre", esit: "Ürünler arasında eşit" };

/** Gerçek siparişlerden gelir-gider dökümü, önceki dönemle kâr köprüsü ve isteğe bağlı genel gider dağıtımı. */
export function ProfitBreakdown() {
  const [data, setData] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [overhead, setOverhead] = useState("");
  const [method, setMethod] = useState("ciro");
  async function load(value = overhead, how = method) {
    setBusy(true); setError("");
    const amount = Number(value.replace(",", "."));
    try { setData(await request<Row>(`/satis/kar-dokumu?pencere=28${value.trim() && amount >= 0 ? `&genel_gider=${amount}&dagitim=${how}` : ""}`)); }
    catch (failure) { setError(errorText(failure)); setData(null); }
    finally { setBusy(false); }
  }
  useEffect(() => { void load("", "ciro"); }, []);
  const t = record(data?.donem), prev = record(data?.onceki), bridge = record(data?.kopru), names = record(data?.kalem_adlari);
  const items = rows(bridge.kalemler), fall = record(data?.kar_dusuyor), alloc = record(data?.genel_gider);
  return <Panel title="Gerçek siparişlerde kâr dökümü" note="Son 28 gün, önceki 28 günle karşılaştırılır. Yalnız maliyeti girilmiş ürünler; maliyetsiz satış sıfır maliyet sayılmaz.">
    {error && <p className="error" role="alert">{error}</p>}
    {busy && !data && <p role="status">Döküm hesaplanıyor…</p>}
    {data?.yeterli === false && <Empty>{String(data.mesaj ?? "Döküm için yeterli veri yok.")}</Empty>}
    {data?.yeterli === true && <>
      <Metrics values={[["Net ciro (KDV hariç)", tl(t.net_ciro)], ["Katkı kârı", tl(t.katki_kari)], ["Katkı marjı", t.katki_marji_yuzde == null ? "—" : `${display(t.katki_marji_yuzde)} %`],
        ["Önceki dönem katkı", prev.katki_kari == null ? "—" : tl(prev.katki_kari)]]} />
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Gelir-gider dökümü tablosu"><table><caption>Gelir-gider dökümü (bu dönem)</caption>
        <thead><tr><th>Kalem</th><th>Tutar</th></tr></thead>
        <tbody>
          <tr><td>Ciro (KDV dahil)</td><td>{tl(t.ciro_kdv_dahil)}</td></tr>
          <tr><td>− KDV</td><td>{tl(t.kdv)}</td></tr>
          <tr><td>− İade düşümü</td><td>{tl(t.iade_dusumu)}</td></tr>
          <tr><th scope="row">Net ciro</th><th>{tl(t.net_ciro)}</th></tr>
          {["komisyon", "urun_maliyeti", "kargo", "reklam", "kampanya", "diger"].map((k) => <tr key={k}><td>− {String(names[k] ?? k)}</td><td>{tl(t[k])}</td></tr>)}
          <tr><th scope="row">Katkı kârı (doğrudan)</th><th>{tl(t.katki_kari)}</th></tr>
        </tbody></table></div>
      {!!data.maliyetsiz_ciro_kdv_dahil && Number(data.maliyetsiz_ciro_kdv_dahil) > 0 && <p className="muted">Maliyeti girilmemiş ürün cirosu ({tl(data.maliyetsiz_ciro_kdv_dahil)}) dökümün dışındadır.</p>}
      {data.onceki == null ? <p className="muted">{String(data.kopru_mesaji ?? "")}</p> : <>
        <h3>Kâr neden değişti?</h3>
        {!!fall.mesaj && <p role="status"><strong>{String(fall.mesaj)}</strong>{record(fall.en_cok_artan_kalem).kalem ? <> En çok ciro oranı artan gider: {String(record(fall.en_cok_artan_kalem).kalem)} (%{display(record(fall.en_cok_artan_kalem).oran_once)} → %{display(record(fall.en_cok_artan_kalem).oran_sonra)}).</> : null} <span className="muted">{String(fall.not)}</span></p>}
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Kâr değişimi tablosu"><table><caption>Önceki döneme göre katkı kârı değişimi: {signed(bridge.katki_degisimi_tl)}</caption>
          <thead><tr><th>Kalem</th><th>Etki</th></tr></thead>
          <tbody>{items.map((i) => <tr key={String(i.kalem)}><td>{String(i.ad)}</td><td>{signed(i.etki_tl)}</td></tr>)}</tbody></table></div>
        <p className="muted">Hacim etkisi {signed(record(bridge.hacim_birim).hacim_etkisi_tl)} · birim katkı etkisi {signed(record(bridge.hacim_birim).birim_katki_etkisi_tl)} · yeni ürün {signed(record(bridge.hacim_birim).yeni_urun_tl)} · bırakılan ürün {signed(record(bridge.hacim_birim).birakilan_urun_tl)}</p>
      </>}
      <h3>Dolaylı işletme gideri (isteğe bağlı)</h3>
      <form className="row" onSubmit={(e) => { e.preventDefault(); void load(); }}>
        <label>28 günlük genel gider (TL, KDV hariç)<input inputMode="decimal" value={overhead} onChange={(e) => setOverhead(e.target.value)} placeholder="örn. 15000" /></label>
        <label>Dağıtım yöntemi<select value={method} onChange={(e) => setMethod(e.target.value)}>{Object.entries(METHODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <Button type="submit" variant="outline" disabled={busy}>Dağıt</Button>
      </form>
      {alloc.tutar != null && <p><strong>Genel gider sonrası kâr: {tl(alloc.tam_maliyetli_kar)}</strong> <span className="muted">· {String(alloc.uyari)}</span></p>}
      <DataTable data={rows(data.urunler)} empty="Ürün yok." columns={alloc.tutar != null
        ? [["urun_adi", "Ürün"], ["net_ciro", "Net ciro"], ["katki_kari", "Doğrudan katkı"], ["genel_gider_payi", "Genel gider payı"], ["tam_maliyetli_kar", "Tam maliyetli kâr"]]
        : [["urun_adi", "Ürün"], ["net_ciro", "Net ciro"], ["komisyon", "Komisyon"], ["urun_maliyeti", "Ürün maliyeti"], ["reklam", "Reklam"], ["katki_kari", "Katkı kârı"]]} />
      <ul className="muted">{(Array.isArray(data.varsayimlar) ? data.varsayimlar : []).map((v) => <li key={String(v)}>{String(v)}</li>)}</ul>
    </>}
  </Panel>;
}
