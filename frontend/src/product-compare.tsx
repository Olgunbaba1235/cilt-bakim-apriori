import { useEffect, useState } from "react";
import { request } from "./api";
import { Panel, display, record, rows, type Row } from "./components/analytics";
import { errorText } from "./components/workspace";
import { Button } from "./components/ui/button";

const tl = (value: unknown) => typeof value === "number" ? `${value.toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} TL` : "—";

/** 2–4 ürün yan yana: fiyat, birim fiyat (yalnız aynı ölçüde), puan güveni, içerik farkı; uyarılar açıkça gösterilir. */
export function ProductCompare({ ids, onClear }: { ids: number[]; onClear: () => void }) {
  const [data, setData] = useState<Row | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    setError("");
    request<Row>(`/urunler/karsilastir?${ids.map((id) => `ids=${id}`).join("&")}`)
      .then((r) => { if (live) setData(r); }).catch((failure) => { if (live) { setError(errorText(failure)); setData(null); } });
    return () => { live = false; };
  }, [ids.join(",")]);
  const products = rows(data?.urunler), unit = record(data?.birim_fiyat), diff = record(unit.fark_yuzde), content = record(data?.icerik), distinct = record(content.ayirt_edici);
  return <Panel title="Ürün karşılaştırma" note="Eşdeğerlik varsayılmaz: ölçü birimi veya kategori farklıysa uyarı verilir. Satış adedi ve ciro katalogda yoktur, gösterilmez.">
    {error && <p className="error" role="alert">{error}</p>}
    {!!data && <>
      {!!Array.isArray(data.uyarilar) && data.uyarilar.length > 0 && <ul aria-label="Karşılaştırma uyarıları">{data.uyarilar.map((u) => <li key={String(u)}>{String(u)}</li>)}</ul>}
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Karşılaştırma tablosu"><table>
        <caption>Seçilen ürünler (veri tarihi: {display(data.veri_tarihi)})</caption>
        <thead><tr><th scope="col">Özellik</th>{products.map((p) => <th scope="col" key={String(p.urun_id)}>{String(p.ad)}</th>)}</tr></thead>
        <tbody>
          <tr><th scope="row">Marka</th>{products.map((p) => <td key={String(p.urun_id)}>{String(p.marka ?? "—")}</td>)}</tr>
          <tr><th scope="row">Kategori</th>{products.map((p) => <td key={String(p.urun_id)}>{String(p.kategori ?? "—")}</td>)}</tr>
          <tr><th scope="row">Fiyat</th>{products.map((p) => <td key={String(p.urun_id)}>{tl(p.fiyat)}</td>)}</tr>
          <tr><th scope="row">İndirim</th>{products.map((p) => <td key={String(p.urun_id)}>{typeof p.indirim_orani === "number" ? `%${display(p.indirim_orani)}` : "—"}</td>)}</tr>
          <tr><th scope="row">Birim fiyat (100 {String(unit.birim ?? "ml/g")})</th>{products.map((p) => <td key={String(p.urun_id)}>{data.birim_fiyat_karsilastirilabilir
            ? <>{tl(p.birim_fiyat_100)}{typeof diff[String(p.urun_id)] === "number" && Number(diff[String(p.urun_id)]) > 0 ? ` (+%${display(diff[String(p.urun_id)])})` : unit.en_ucuz_urun_id === p.urun_id ? " (en düşük)" : ""}</>
            : "karşılaştırılamaz"}</td>)}</tr>
          <tr><th scope="row">Puan</th>{products.map((p) => <td key={String(p.urun_id)}>{display(p.puan)} ({display(p.puan_sayisi)} değerlendirme · güven {String(p.yorum_guveni)})</td>)}</tr>
          <tr><th scope="row">Favori</th>{products.map((p) => <td key={String(p.urun_id)}>{display(p.favori_sayisi)}</td>)}</tr>
          <tr><th scope="row">Ayırt edici içerik</th>{products.map((p) => <td key={String(p.urun_id)}>{(Array.isArray(distinct[String(p.urun_id)]) ? (distinct[String(p.urun_id)] as string[]) : []).join(", ") || "—"}</td>)}</tr>
        </tbody></table></div>
      {Array.isArray(content.ortak) && content.ortak.length > 0 && <p>Ortak içerik: {(content.ortak as string[]).join(", ")}</p>}
      <ul className="muted">{(Array.isArray(data.notlar) ? data.notlar : []).map((n) => <li key={String(n)}>{String(n)}</li>)}</ul>
    </>}
    <Button variant="outline" onClick={onClear}>Seçimi temizle</Button>
  </Panel>;
}
