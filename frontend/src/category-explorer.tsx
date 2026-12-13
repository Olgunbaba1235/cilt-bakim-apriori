import { useState } from "react";
import { Link } from "react-router-dom";
import { Chart, DataTable, Empty, Metrics, Panel, Resource, display, record, rows, type Row } from "./components/analytics";

/** Veri güncelliği, kaynak ve kalite şeridi: her pazar ekranında kapsamı ve eksikleri gösterir. */
export function FreshnessStrip() {
  return <Resource<Row> path="/pazar/veri-kalitesi" empty={<Empty>Gerçek pazar kataloğu yok; veri kaynağı bağlanınca güncellik ve kalite burada görünür.</Empty>}>{(q) => {
    const missing = Array.isArray(q.eksik_alanlar) ? (q.eksik_alanlar as string[]) : [];
    const fresh = record(q.yeni_urunler);
    return <p className="muted" role="status">
      Veri tarihi {String(q.veri_tarihi ?? "—").slice(0, 10)} ({display(q.guncellik_gun)} gün önce) · kalite skoru {display(q.skor)}/100 · {display(q.urun)} ürün
      {missing.length ? ` · eksik alanlar: ${missing.join(", ")}` : ""}{fresh.yeterli ? ` · son gözlemde ${rows(fresh.urunler).length} yeni ürün` : ""}.
      {" "}Gözlenen katalog pazarın tamamı değildir.</p>;
  }}</Resource>;
}

type Node = { yol: string; ad: string; duzey: number; urun: number };

export function CategoryExplorer() {
  const [selected, setSelected] = useState("");
  return <Panel title="Kategori gezgini" note="Trendyol kategori yolundan keşfedilen ağaç; üst kategori alt kategorileri kapsar.">
    <FreshnessStrip />
    <Resource<Row> path="/pazar/kategori-agaci" empty={<Empty>Kategori ağacı için gerçek katalog gerekir.</Empty>}>{(tree) => {
      const nodes = rows(tree.dugumler) as unknown as Node[];
      return <>
        <p className="muted">Ağaç kaynağı: {display(tree.kaynak)}</p>
        <div className="table-filters"><select aria-label="Kategori seç" value={selected} onChange={(event) => setSelected(event.target.value)}>
          <option value="">Bir kategori seçin</option>
          {nodes.map((n) => <option key={n.yol} value={n.yol}>{"— ".repeat(Math.max(0, n.duzey - 1))}{n.ad} ({n.urun})</option>)}
        </select></div>
        {selected ? <CategoryDetail path={selected} /> : <Empty>Ayrıntılı analiz için bir kategori seçin.</Empty>}
      </>;
    }}</Resource>
  </Panel>;
}

function CategoryDetail({ path }: { path: string }) {
  return <Resource<Row> path={`/pazar/kategori-detay?yol=${encodeURIComponent(path)}`}>{(d) => {
    const price = record(d.fiyat), complaints = record(d.sikayetler), change = record(d.fiyat_degisimi), fresh = record(d.yeni_urunler), opp = record(d.firsat), quality = record(d.kalite);
    const histogram = rows(price.dagilim).map((b) => ({ name: `${display(b.alt)}–${display(b.ust)}`, value: Number(b.adet) }));
    return <div className="stack">
      <Metrics values={[["Ürün", display(d.urun)], ["Marka", display(d.marka)], ["Satıcı", d.satici == null ? "—" : display(d.satici)], ["Medyan fiyat", price.medyan == null ? "—" : `${display(price.medyan)} ₺`],
        ["Ortalama fiyat", price.ortalama == null ? "—" : `${display(price.ortalama)} ₺`], ["Kalite skoru", quality.skor == null ? "—" : `${display(quality.skor)}/100`]]} />
      {histogram.length > 0 && <Chart kind="bar" label="Fiyat dağılımı (ürün sayısı)" data={histogram} />}
      {Object.keys(record(d.segmentler)).length > 0 && <p className="muted">Fiyat segmentleri: {Object.entries(record(d.segmentler)).map(([k, v]) => `${k}: ${display(v)}`).join(" · ")}</p>}
      <h3>Marka rekabeti</h3>
      <DataTable data={rows(d.marka_rekabeti)} columns={[["marka", "Marka"], ["urun", "Ürün"], ["pay_yuzde", "Pay (%)"], ["medyan_fiyat", "Medyan fiyat (₺)"], ["degerlendirme", "Değerlendirme"]]} />
      <h3>Popüler ürünler</h3>
      <DataTable data={rows(d.populer_urunler)} columns={[["ad", "Ürün"], ["marka", "Marka"], ["fiyat", "Fiyat (₺)"], ["puan", "Puan"], ["puan_sayisi", "Değerlendirme"]]} csvName="kategori_populer_urunler.csv"
        action={(row) => <Link className="inline-link" to={`/urun/${String(row.urun_id)}`}>Aç</Link>} />
      <h3>Fırsat</h3>
      {opp.firsat_skoru == null ? <p className="muted">Fırsat skoru için yeterli kategori ve değerlendirme verisi yok.</p>
        : <p>Fırsat skoru {display(opp.firsat_skoru)} (ilgi, memnuniyet açığı ve düşük rekabet bileşenlerinden; sezgiseldir, satış tahmini değildir).</p>}
      <h3>Fiyat değişimi ve yeni ürünler</h3>
      {change.yeterli ? <p>{display(change.degisen_urun)} üründe fiyat değişti; ortalama değişim %{display(change.ortalama_degisim_yuzde)}.</p> : <p className="muted">Fiyat değişimi için en az iki gözlem tarihi gerekir.</p>}
      {fresh.yeterli ? <p>Son gözlemde {rows(fresh.urunler).length} yeni ürün göründü.</p> : <p className="muted">{display(fresh.gerekce)}</p>}
      <h3>Müşteri şikâyetleri</h3>
      {complaints.kapsam_urun ? <><p className="muted">{display(complaints.kapsam_urun)} üründen {display(complaints.yorum)} yorum · olumsuz %{display(complaints.olumsuz_oran_yuzde)}{complaints.uyari ? ` · ${display(complaints.uyari)}` : ""}</p>
        <DataTable data={rows(complaints.temalar)} columns={[["etiket", "Tema"], ["adet", "Şikâyet"]]} /></> : <p className="muted">{display(complaints.gerekce)}</p>}
      <p className="muted">{display(d.uyari)}</p>
    </div>;
  }}</Resource>;
}
