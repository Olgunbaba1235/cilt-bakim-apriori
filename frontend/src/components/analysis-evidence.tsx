import { useState, type ReactNode } from "react";
import { DataTable, Empty, Panel, Resource, display, record, rows, type Row } from "./analytics";
import { Button } from "./ui/button";

export function Evidence({ data }: { data: Row }) {
  const scope = record(data.kapsam);
  const source = record(scope.kaynak);
  const versions = Object.entries(record(data.yontem_surumleri));
  if (!versions.length && !Object.keys(scope).length) return null;
  return <details className="evidence">
    <summary>Kaynak, kapsam ve yöntem sürümü</summary>
    <dl className="provenance">
      <div><dt>Veri kaynağı</dt><dd>{scope.mod === "demo" ? "Karantina arşivi" : display(source.kaynak_adi ?? source.kaynak)}</dd></div>
      <div><dt>Son gözlem</dt><dd>{display(source.tarih)}</dd></div>
      <div><dt>Tarama kaydı</dt><dd>{display(source.tarama_id)}</dd></div>
      <div><dt>Analize giren ürün</dt><dd>{display(data.kapsamdaki_urun ?? scope.urun)}</dd></div>
      {versions.map(([key, value]) => <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{display(value)}</dd></div>)}
    </dl>
    {rows(data.gozlemler).length > 0 && <DataTable data={rows(data.gozlemler)} columns={[["tarama_id", "Tarama"], ["zaman", "Gözlem"], ["kaynak", "Kaynak"], ["kaynak_adi", "Tedarikçi"]]} />}
  </details>;
}

export function LoadDetails({ title, children }: { title: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return <details className="panel module-panel" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary className="cursor-pointer font-semibold">{title}</summary>
    {open && children}
  </details>;
}

export function OpportunityFactors({ data, product = false }: { data: Row; product?: boolean }) {
  const values = rows(data.firsat);
  const [index, setIndex] = useState(0);
  const selected = values[index] ?? values[0];
  if (!selected) return <Empty>Skor hesaplamak için yeterli karşılaştırılabilir ürün ve değerlendirme yok.</Empty>;
  const specs = product
    ? [["puan", "Ürün puanı"], ["ilgi", "Değerlendirme ilgisi"], ["deger", "Fiyat avantajı"]]
    : [["ilgi", "Değerlendirme ilgisi"], ["memnuniyet_acigi", "Memnuniyet açığı"], ["rekabet_azligi", "Daha az rakip"]];
  const weights = record(data.firsat_agirliklari);
  return <details className="evidence">
    <summary>Bir skorun nasıl hesaplandığını incele</summary>
    <div className="table-filters"><select aria-label="Skoru açıklanacak kayıt" value={index} onChange={(e) => setIndex(Number(e.target.value))}>
      {values.map((row, i) => <option key={i} value={i}>{display(row[product ? "ad" : "yaprak_kategori"])}</option>)}
    </select></div>
    <p className="muted">{product ? "Karşılaştırma: " + display(selected.emsal_urun) + " ürün · " + display(selected.deger_olcusu) :
      "Bileşenler bu kapsamdaki uygun alt kategorilerin göreli sıralamasından hesaplanır."}</p>
    <dl>{specs.map(([key, label]) => <div key={key}><dt>{label}</dt><dd>
      {typeof weights[key] === "number" ? "%" + display(weights[key] * 100) + " ağırlık" : "Ağırlık —"} · {display(selected["bilesen_" + key])}/1
    </dd></div>)}</dl>
  </details>;
}

export function IngredientTrends() {
  const [kind, setKind] = useState<"baslik" | "formulasyon">("baslik");
  return <LoadDetails title="İçerik ifadelerinin değişimi">
    <div className="table-filters"><select aria-label="İçerik veri türü" value={kind} onChange={(event) => setKind(event.target.value === "formulasyon" ? "formulasyon" : "baslik")}>
      <option value="baslik">Ürün adındaki ifadeler</option><option value="formulasyon">Tedarikçi beyanlı formülasyon (INCI)</option>
    </select></div>
    <Resource<Row> path={"/analiz/icerik-trendi?tur=" + kind}>{(data) => <>
      <p className="muted mt-3">{kind === "baslik" ? "Aynı ürünlerin adındaki içerik ifadelerini iki gözlemde karşılaştırın. Formülasyon değişimini doğrulamak için tam içerik listesi (INCI) gerekir." :
        "Aynı ürünler için tedarikçinin bildirdiği tam listeler karşılaştırılır. Sonuç, içerik oranı veya ürün etkinliği göstermez."}</p>
      {data.yeterli ? <>
        <p className="muted mt-3">{display(data.eslesen_urun)} eşleşen ürün · değişim yüzde puan olarak gösterilir.</p>
        <DataTable data={rows(data.satirlar)} columns={[["icerik", "İçerik ifadesi"], ["once_pay", "Önceki pay (%)"], ["son_pay", "Son pay (%)"], ["fark_puan", "Fark (puan)"]]} />
      </> : <Empty>{display(data.gerekce)}</Empty>}
      <Evidence data={data} />
    </>}</Resource>
  </LoadDetails>;
}

export function UnitPrices() {
  const [category, setCategory] = useState("");
  const [unit, setUnit] = useState("");
  const [page, setPage] = useState(0);
  const params = new URLSearchParams({ limit: "200", offset: String(page * 200) });
  if (category) params.set("kategori_secimi", category);
  if (unit) params.set("birim", unit);
  return <Panel title="Birim fiyat kıyaslaması" note="Aynı alt kategori ve ölçüdeki en az üç benzer ürüne göre fiyatınızı konumlandırın.">
    <div className="table-filters">
      <Resource<Row> path="/analiz/birim-fiyat?limit=1">{(data) => <select aria-label="Birim fiyat kategorisi" value={category} onChange={(event) => { setCategory(event.target.value); setPage(0); }}>
        <option value="">Tüm alt kategoriler</option>
        {Array.isArray(data.kategoriler) && data.kategoriler.map((item) => <option key={String(item)}>{String(item)}</option>)}
      </select>}</Resource>
      <select aria-label="Ölçü birimi" value={unit} onChange={(event) => { setUnit(event.target.value); setPage(0); }}>
        <option value="">Tüm ölçüler</option><option value="ml">100 ml</option><option value="g">100 g</option>
      </select>
    </div>
    <Resource<Row> path={"/analiz/birim-fiyat?" + params}>{(data) => <>
      <DataTable key={params.toString()} data={rows(data.satirlar)} columns={[["ad", "Ürün"], ["yaprak_kategori", "Alt kategori"],
        ["birim", "Birim"], ["birim_fiyat_100", "100 birim fiyatı (₺)"], ["emsal_medyan", "Emsal medyan (₺)"],
        ["emsal_urun", "Emsal ürün"], ["emsal_fark_yuzde", "Fark (%)"]]} empty="Bu kapsamda yeterli ölçülmüş emsal yok." />
      {Number(data.toplam) > 200 && <div className="table-footer">
        <span>{display(data.toplam)} eşleşme</span><div>
          <Button variant="outline" disabled={!page} onClick={() => setPage(page - 1)}>Önceki 200</Button>
          <Button variant="outline" disabled={(page + 1) * 200 >= Number(data.toplam)} onClick={() => setPage(page + 1)}>Sonraki 200</Button>
        </div>
      </div>}
      <Evidence data={data} />
    </>}</Resource>
  </Panel>;
}

export function Forecast({ data, region }: { data: Row; region?: string }) {
  const forecast = record(data.tahmin);
  if (!Object.keys(forecast).length) return null;
  const reports = rows(forecast.gruplar);
  const current = reports.find((item) => item.bolge === region);
  const predictions = current ? [current].filter((r) => r.yeterli) : reports.filter((r) => r.yeterli);
  return <Panel title="Bir sonraki fiyat endeksi tahmini" note="Tahmin, geçmişteki öngörü hatasıyla sınanır. Gözlenen fiyat veya satış miktarı değildir.">
    {predictions.length ? <>
      <DataTable data={predictions} columns={[["bolge", "Bölge"], ["zaman", "Tahmin edilen gözlem"], ["tahmin", "Tahmini endeks"]]} />
      <details className="evidence"><summary>Geçmiş tahmin hatasını incele</summary>
        <p className="muted mt-2">Model yalnız önceki ölçümleri kullanır. Hatalar endeks puanıdır.</p>
        <DataTable data={predictions} columns={[["bolge", "Bölge"], ["deneme", "Sınama"], ["mae", "Model hatası"], ["taban_mae", "Taban hata"]]} />
      </details>
    </> : <Empty>{display(current?.gerekce ?? forecast.gerekce ?? "Tahmin için yeterli ölçüm yok.")}</Empty>}
  </Panel>;
}
