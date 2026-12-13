import { useState } from "react";
import { Link } from "react-router-dom";
import { Chart, DataTable, Empty, Metrics, Panel, Resource, display, record, rows, type Point, type Row } from "./components/analytics";
import { Button } from "./components/ui/button";
import type { Mode, Profile } from "./api";

const stamp = (value: unknown) => (value ? String(value).slice(0, 16).replace("T", " ") : "—");
const price = (value: unknown) => (typeof value === "number" ? value.toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—");
const SOURCE: Record<string, string> = { synthetic: "Sentetik (test)", authorized_live: "İzinli canlı", toplayici: "Toplayıcı" };

function Detail({ id, mode, close }: { id: string; mode: Mode; close: () => void }) {
  return <Resource<Row> path={`/pazar/teklifler/${id}?mod=${mode}`}>{(data) => {
    const variants = rows(data.varyantlar);
    return <Panel title={`Ürün ${id}: ${display(data.ad)}`} note="Her varyant ayrı teklif kaydıdır; birleştirilmez. Satıcı fiyatları ürün fiyatı olarak seçilmez.">
      <Button variant="outline" onClick={close}>Ayrıntıyı kapat</Button>
      {variants.map((variant) => {
        const history = rows(variant.fiyat_gecmisi);
        const points: Point[] = history.filter((row) => typeof row.fiyat === "number").map((row) => ({ name: stamp(row.zaman).slice(0, 10), value: row.fiyat as number }));
        return <section key={String(variant.anahtar)} aria-label={`Varyant ${display(variant.varyant_id)}`}>
          <h3 className="mt-4 font-semibold">Varyant {display(variant.varyant_id)}</h3>
          <Metrics values={[["Fiyat (₺)", price(variant.fiyat)], ["Önceki fiyat (₺)", price(variant.onceki_fiyat)], ["Stok", display(variant.stok)],
            ["Puan", display(variant.puan)], ["Yorum sayısı (reviewCount)", display(variant.yorum_sayisi)], ["Değerlendirme sayısı (ratingCount)", display(variant.degerlendirme_sayisi)]]} />
          {variant.katalog_urun_id ? <p><Link className="inline-link" to={`/urun/${variant.katalog_urun_id}`}>Ürün kataloğunda aç (varyant bazlı fiyat alarmı kurulabilir)</Link></p>
            : <p className="muted">Katalog kaydı yok: {mode === "demo" ? "sentetik veri kataloğa aktarılmaz." : "ürün düzeyi fiyat olmayan varyant kataloğa alınmaz."}</p>}
          <p className="muted">Veri kaynağı: {SOURCE[String(variant.veri_kaynagi)] ?? display(variant.veri_kaynagi)} · son güncelleme {stamp(variant.son_guncelleme)}</p>
          <h4 className="mt-2 font-semibold">Satıcı teklifleri</h4>
          <DataTable data={rows(variant.satici_teklifleri).map((offer) => ({ ...offer, fiyat: price(offer.fiyat), stokta: offer.stokta === true ? "Evet" : offer.stokta === false ? "Hayır" : "Bilinmiyor" }))}
            columns={[["satici", "Satıcı"], ["fiyat", "Fiyat (₺)"], ["stokta", "Stokta"]]} empty="Satıcı teklifi kaydı yok." />
          <h4 className="mt-2 font-semibold">Fiyat geçmişi</h4>
          {points.length > 1 ? <Chart kind="line" data={points} label="Fiyat (₺)" /> : <p className="muted">Fiyat değişimi için en az iki gözlem gerekir; geçmiş uydurulmaz ({history.length} gözlem var).</p>}
        </section>;
      })}
    </Panel>;
  }}</Resource>;
}

export function OffersPage({ mode }: { mode: Mode; profile: Profile }) {
  const [selected, setSelected] = useState<string>();
  const [search, setSearch] = useState("");
  const query = new URLSearchParams({ mod: mode, limit: "200", ...(search.length >= 2 ? { arama: search } : {}) });
  return <>
    <Panel title="Trendyol teklifleri" note={mode === "demo" ? "Demo görünümü: yalnız sentetik (test) motor çıktısı. Gerçek ticari veri değildir." : "Gerçek görünüm: yalnız izinli canlı toplama kaynaklı teklifler. Sentetik veri burada görünmez."}>
      <label className="field"><span>Ürün veya marka ara</span><input value={search} onChange={(event) => setSearch(event.target.value)} /></label>
    </Panel>
    <Resource<Row> path={`/pazar/teklif-analizi?mod=${mode}`}>{(analysis) => analysis.teklif_sayisi === 0
      ? <Empty>{mode === "demo" ? "Henüz sentetik motor çıktısı aktarılmadı." : "Henüz izinli canlı toplama verisi yok. Yazılı izin olmadan canlı toplama kapalıdır."}</Empty>
      : <>
        <Panel title="Teklif içgörüleri" note="Yalnız gözlenen tekliflerden hesaplanır; satış, ciro veya pazar payı değildir.">
          <Metrics values={[["Gözlenen teklif", analysis.teklif_sayisi as number], ["Kategori düğümü", rows(analysis.kategoriler).length], ["Marka", rows(analysis.markalar).length],
            ["Fiyatı değişen", display(record(analysis.fiyat_degisimleri).degisim_sayisi)]]} />
          <ul>{rows(analysis.icgoruler).map((card) => <li key={String(card.anahtar)}><strong>{display(card.baslik)}:</strong> {display(card.sonuc)} <span className="muted">Belirsizlik: {display(card.belirsizlik)} · Kaynak: {display(card.kaynak)}</span></li>)}</ul>
        </Panel>
        <Panel title="Kategori ve alt kategori" note={display(analysis.not)}>
          <DataTable data={rows(analysis.kategoriler).map((row) => ({ ...row, medyan_fiyat: price(row.medyan_fiyat) }))}
            columns={[["yol", "Kategori yolu"], ["seviye", "Seviye"], ["urun", "Ürün"], ["teklif", "Teklif"], ["medyan_fiyat", "Medyan fiyat (₺)"]]} />
        </Panel>
        <Panel title="Marka ve rakipler" note="Teklif payı yalnız gözlenen tekliflerin dağılımıdır.">
          <DataTable data={rows(analysis.markalar).map((row) => ({ ...row, medyan_fiyat: price(row.medyan_fiyat), kategoriler: (row.kategoriler as string[]).join(", ") }))}
            columns={[["marka", "Marka"], ["urun", "Ürün"], ["teklif", "Teklif"], ["teklif_payi_yuzde", "Teklif payı (%)"], ["medyan_fiyat", "Medyan fiyat (₺)"], ["kategoriler", "Başlıca kategoriler"]]} />
        </Panel>
        <Panel title="Fiyat değişimleri" note={display(record(analysis.fiyat_degisimleri).not)}>
          <DataTable data={rows(record(analysis.fiyat_degisimleri).degisimler).map((row) => ({ ...row, zaman: stamp(row.zaman), yon: row.yon === "dusus" ? "Düşüş" : "Artış" }))}
            columns={[["ad", "Ürün"], ["varyant_id", "Varyant"], ["onceki", "Önceki (₺)"], ["yeni", "Yeni (₺)"], ["fark_yuzde", "Değişim (%)"], ["yon", "Yön"], ["zaman", "Zaman"]]}
            empty="Kayıtlı fiyat değişimi yok (en az iki farklı fiyat gözlemi gerekir)." />
        </Panel>
        <Panel title="Ürünler ve varyantlar" note="Ürün başına varyant ve satıcı teklifleri ayrı gösterilir.">
          <Resource<Row> path={`/pazar/teklifler?${query}`}>{(list) => <DataTable
            data={rows(list.urunler).flatMap((product) => rows(product.varyantlar).map((variant) => ({ urun_id: product.urun_id, ad: variant.ad, varyant: display(variant.varyant_id), marka: variant.marka,
              fiyat: price(variant.fiyat), satici_sayisi: variant.satici_sayisi, satici_araligi: variant.satici_en_dusuk == null ? "—" : `${price(variant.satici_en_dusuk)} – ${price(variant.satici_en_yuksek)}`,
              yorum_sayisi: variant.yorum_sayisi ?? "—", stok: display(variant.stok) })))}
            columns={[["ad", "Ürün"], ["varyant", "Varyant"], ["marka", "Marka"], ["fiyat", "Fiyat (₺)"], ["satici_sayisi", "Satıcı"], ["satici_araligi", "Satıcı fiyat aralığı (₺)"], ["yorum_sayisi", "Yorum sayısı"], ["stok", "Stok"]]}
            action={(row) => <Button variant="outline" aria-label={`Ayrıntı: ${display(row.ad)} ${display(row.varyant)}`} onClick={() => setSelected(String(row.urun_id))}>Ayrıntı</Button>} />}</Resource>
        </Panel>
        {selected && <Detail id={selected} mode={mode} close={() => setSelected(undefined)} />}
      </>}</Resource>
  </>;
}
