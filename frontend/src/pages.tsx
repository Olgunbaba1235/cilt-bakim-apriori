import { CategoryExplorer, FreshnessStrip } from "./category-explorer";
import { EngineStatus } from "./engine-status";
import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Activity, ChartNoAxesColumnIncreasing, Database, Layers3, PackageSearch, Tag } from "lucide-react";
import { downloadReport, downloadWeeklyReport, request, type Mode, type Overview, type Product, type Profile, type Source } from "./api";
import { Chart, DataTable, Empty, Heatmap, Metrics, Panel, Resource, display, points, record, rows, type Point, type Row } from "./components/analytics";
import { errorText, ProductTable, RegionChart } from "./components/workspace";
import { ProductCompare } from "./product-compare";
import { Button } from "./components/ui/button";
import { FileImport } from "./components/file-import";
import { Evidence, Forecast, IngredientTrends, LoadDetails, OpportunityFactors, UnitPrices } from "./components/analysis-evidence";

const integer = new Intl.NumberFormat("tr-TR");
const money = new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", maximumFractionDigits: 0 });
const categoryColumns = [["yaprak_kategori", "Alt kategori"], ["urun", "Ürün"], ["marka", "Marka"], ["medyan_fiyat", "Medyan fiyat (₺)"]] as const;
const brandColumns = [["marka", "Marka"], ["urun", "Ürün"], ["toplam_degerlendirme", "Değerlendirme"], ["medyan_fiyat", "Medyan fiyat (₺)"]] as const;
const trackingColumns = [["ad", "Ürün"], ["marka", "Marka"], ["onceki_fiyat", "Önceki fiyat (₺)"], ["fiyat", "Son fiyat (₺)"], ["fiyat_degisim_yuzde", "Değişim (%)"], ["kampanya_degisti", "Kampanya değişti"]] as const;
const scanColumns = [["id", "Tarama"], ["kaynak", "Kaynak"], ["durum", "Durum"], ["bitis", "Bitiş"], ["tekil_urun", "Ürün"], ["terfi", "Kabul edildi"]] as const;
const scopeScans = (data: Row[], mode: Mode) => data.filter((row) => row.karantina === (mode === "demo"));

type Workspace = { mode: Mode; profile: Profile };

function SourceCard({ source, mode }: { source: Source; mode: Mode }) {
  return <section className="panel source-panel"><div className="panel-heading"><div><h2>Veri kaynağı</h2><p>Bu görünümün kapsamı</p></div><span className="panel-icon"><Database size={18} /></span></div>
    <dl><div><dt>Veri modu</dt><dd>{mode === "demo" ? "Demo" : "Gerçek"}</dd></div><div><dt>Aktif kaynak</dt><dd>{source?.kaynak_adi || (source && mode === "demo" ? "Karantina arşivi" : source?.kaynak) || "—"}</dd></div><div><dt>Son güncelleme</dt><dd>{source?.tarih ?? "—"}</dd></div></dl>
  </section>;
}

export function OverviewPage({ mode, guest = false }: { mode: Mode; guest?: boolean }) {
  function view(data?: Overview) {
    const metrics = [
      { name: "Ürünler", icon: PackageSearch, value: data?.urun },
      { name: "Markalar", icon: Tag, value: data?.marka },
      { name: "Alt kategoriler", icon: Layers3, value: data?.alt_kategori },
      { name: "Medyan fiyat", icon: Activity, value: data?.medyan_fiyat, money: true },
    ];
    return <>
      {!guest && mode === "gercek" && <FreshnessStrip />}
      <div className="metric-grid">{metrics.map(({ name, icon: Icon, value, money: asMoney }) => <article className="panel metric" key={name}>
        <div><span>{name}</span><Icon size={18} /></div><strong>{value == null ? "—" : asMoney ? money.format(value) : integer.format(value)}</strong>
      </article>)}</div>
      <div className="overview-grid">
        <section className="panel chart-panel"><div className="panel-heading"><div><h2>Bölge dağılımı</h2><p>Bakım bölgesine göre ürün ve marka sayısı</p></div><span className="panel-icon"><ChartNoAxesColumnIncreasing size={19} /></span></div>
          {data?.bolge_ozeti.length ? <RegionChart rows={data.bolge_ozeti} /> : <div className="chart-empty"><span className="empty-icon"><ChartNoAxesColumnIncreasing size={24} /></span><strong>Grafik verisi yok</strong><p>{guest ? "Kuruluşunuzun pazar verisini görmek için giriş yapın." : "Bu ortamda etkin veri kaynağı yok."}</p></div>}
        </section>
        {guest ? <SourceCard source={null} mode={mode} /> : <Resource<Source> path="/veri/kaynak">{(source) => <SourceCard source={source} mode={mode} />}</Resource>}
      </div>
    </>;
  }
  return guest ? view() : <Resource<Overview | null> path="/analiz/genel" empty={view()}>
    {(data) => view(data ?? undefined)}
  </Resource>;
}

export function CategoriesPage() {
  return <Resource<Row> path="/analiz/kategori">{(data) => {
    const categories = rows(data.ozet);
    const top = [...categories].sort((a, b) => Number(b.urun) - Number(a.urun));
    const chart = points(top.slice(0, 7), "yaprak_kategori", "urun");
    if (top.length > 7) chart.push({ name: "Diğer", value: top.slice(7).reduce((sum, row) => sum + Number(row.urun), 0) });
    return <><CategoryExplorer /><Panel title="Kategori payı" note="Pay, kapsamdaki ürün sayısından hesaplanır."><Chart kind="donut" data={chart} label="Ürün sayısı" /></Panel>
      <Panel title="Kategori karşılaştırması"><DataTable data={categories} columns={categoryColumns} /><Evidence data={data} /></Panel>
      <details className="panel module-panel"><summary className="cursor-pointer font-semibold">Rekabet yoğunluğu</summary>
        <p className="muted mt-3">Yüksek yoğunluk, kapsamdaki değerlendirmelerin daha az markada toplandığını gösterir. Bir kategoriye girmeden önce yerleşik markaları incelemek için kullanın.</p>
        <DataTable data={categories.map((row) => ({ ...row, rekabet_kapsami: typeof row.rekabet_kapsami === "number" ? row.rekabet_kapsami * 100 : null }))}
          columns={[["yaprak_kategori", "Alt kategori"], ["lider_marka", "Değerlendirme lideri"], ["degerlendirme_yogunlasmasi_hhi", "Yoğunluk (0–10.000)"], ["rekabet_kapsami", "Bilinen ürün (%)"]]} />
      </details>
      <details className="panel module-panel"><summary className="cursor-pointer font-semibold">Ürün adlarında öne çıkan içerikler</summary>
        <p className="muted mt-3">Ürün adlarındaki ifadelerin görülme sıklığı. Tam içerik listesi için ürün etiketini kontrol edin.</p>
        <DataTable data={rows(data.icerik).map((row) => ({ ...row, oran: typeof row.oran === "number" ? row.oran * 100 : null }))}
          columns={[["bolge", "Bölge"], ["icerik", "İçerik ifadesi"], ["urun", "Ürün"], ["oran", "Görülme (%)"]]} />
        <h3 className="mt-4 font-semibold">Bölge × içerik ısı haritası</h3>
        <Heatmap label="Bölgelere göre içerik ifadesi görülme oranı" cells={rows(data.icerik).map((row) => ({ row: display(row.bolge), column: display(row.icerik), value: typeof row.oran === "number" ? row.oran * 100 : null }))} />
      </details><IngredientTrends /></>;
  }}</Resource>;
}

export function CompetitorsPage() {
  const [brands, setBrands] = useState<string[]>(["", ""]);
  const selected = brands.filter(Boolean);
  const params = new URLSearchParams(selected.map((brand) => ["rakip", brand]));
  return <Resource<Row> path="/analiz/marka">{(data) => {
    const list = rows(data.ozet);
    return <>
      <Panel title="Marka karşılaştırması" note="En az 2, en çok 6 marka seçerek fiyat, puan ve ortak kategorileri karşılaştırın. Değerlendirme sayısı ilgi göstergesidir.">
        <div className="table-filters">
          {brands.map((value, position) => <select key={position} aria-label={`Marka ${position + 1}`} value={value} onChange={(event) => {
            const values = [...brands]; values[position] = event.target.value; setBrands(values);
          }}>
            <option value="">Marka seçin</option>
            {list.filter((row) => row.marka === value || !brands.includes(display(row.marka))).map((row) => <option key={display(row.marka)}>{display(row.marka)}</option>)}
          </select>)}
          {brands.length < 6 && <Button type="button" variant="outline" onClick={() => setBrands([...brands, ""])}>Marka ekle</Button>}
        </div>
        <Chart kind="bar" label="Değerlendirme sayısı" data={points(list.slice(0, 8), "marka", "toplam_degerlendirme")} />
      </Panel>
      {selected.length >= 2 && <Resource<Row> path={`/analiz/marka?${params}`}>{(comparison) => {
        const rival = record(comparison.rakip);
        const rivalRows = rows(rival.ozet).map((row) => ({
          ...row,
          degerlendirme_payi: typeof row.degerlendirme_payi === "number" ? row.degerlendirme_payi * 100 : null,
          kampanyali_oran: typeof row.kampanyali_oran === "number" ? row.kampanyali_oran * 100 : null,
        }));
        return <><Panel title="Seçilen markalar">
          <Chart kind="bar" label="Medyan fiyat (₺)" data={points(rows(rival.ozet), "marka", "medyan_fiyat")} />
          <DataTable data={rivalRows} columns={[["marka", "Marka"], ["urun", "Ürün"], ["toplam_degerlendirme", "Değerlendirme"],
            ["degerlendirme_payi", "Değerlendirme payı (%)"], ["agirlikli_puan", "Ağırlıklı puan"], ["medyan_fiyat", "Medyan fiyat (₺)"], ["kampanyali_oran", "Kampanyalı (%)"]]} />
        </Panel>
          <Panel title="Ortak kategoriler"><DataTable data={rows(rival.ortak_kategoriler)} columns={[["yaprak_kategori", "Kategori"], ["marka", "Marka"], ["medyan_fiyat", "Medyan fiyat (₺)"]]} empty="Seçili markaların ortak alt kategorisi yok." /></Panel></>;
      }}</Resource>}
      <Panel title="Marka tablosu" note="Puan ve değerlendirme göstergeleri müşteri ilgisini karşılaştırmaya yardımcı olur.">
        <DataTable data={list.map((row) => ({ ...row, degerlendirme_payi: typeof row.degerlendirme_payi === "number" ? row.degerlendirme_payi * 100 : null }))}
          columns={[...brandColumns, ["degerlendirme_payi", "Değerlendirme payı (%)"]]} /><Evidence data={data} />
      </Panel>
    </>;
  }}</Resource>;
}

export function CatalogPage({ mode }: { mode?: Mode } = {}) {
  const [params] = useSearchParams();
  const initial = params.get("ara") ?? "";
  const [selected, setSelected] = useState<number[]>([]);
  const toggle = (id: number) => setSelected((now) => now.includes(id) ? now.filter((x) => x !== id) : now.length < 4 ? [...now, id] : now);
  return <>{mode === "gercek" && <FreshnessStrip />}<Panel title="Ürün listesi" note="Arama, kategori ve sıralama planınızın erişebildiği tüm ürünlere uygulanır. Karşılaştırmak için 2–4 ürün işaretleyin.">
    <ProductTable key={initial} initial={initial} selected={selected} onToggle={toggle} />
  </Panel>
  {selected.length >= 2 && <ProductCompare ids={selected} onClear={() => setSelected([])} />}
  {selected.length === 1 && <p className="muted" role="status">Karşılaştırma için bir ürün daha işaretleyin.</p>}<LoadDetails title="Birim fiyatları karşılaştır"><UnitPrices /></LoadDetails></>;
}

function PriceIndex({ data }: { data: Row }) {
  const [region, setRegion] = useState("");
  const history = rows(data.endeks);
  const regions = [...new Set(history.map((row) => display(row.bolge)))];
  const active = region || regions[0];
  const all = history.filter((row) => row.bolge === active);
  const series: Point[] = all.map((row) => ({ name: display(row.zaman).slice(0, 10), value: row.olculdu && typeof row.endeks === "number" ? row.endeks : null }));
  if (!data.yeterli) return <>
    <Empty>{typeof data.gerekce === "string" ? data.gerekce : <>Yeterli tarama yok · {display(data.mevcut_tarama)} mevcut, {display(data.gerekli_tarama)} gerekli.</>}</Empty>
    <Forecast data={data} /><Evidence data={data} />
  </>;
  return <>
    <div className="table-filters"><select aria-label="Endeks bölgesi" value={active ?? ""} onChange={(event) => setRegion(event.target.value)}>{regions.map((item) => <option key={item}>{item}</option>)}</select></div>
    {series.filter((entry) => entry.value !== null).length >= 2
      ? <Chart kind="line" label="Fiyat endeksi (başlangıç 100)" data={series} />
      : <Empty>Bu bölgede karşılaştırılabilir fiyat ölçümü yok.</Empty>}
    <DataTable data={all.map((row) => ({ ...row, endeks: row.olculdu ? row.endeks : null }))} columns={[["zaman", "Zaman"], ["endeks", "Endeks"], ["eslesen_urun", "Eşleşen ürün"], ["olculdu", "Ölçüldü"]]} />
    <Forecast data={data} region={active} /><Evidence data={data} />
  </>;
}

function TrackingList({ kind, writable }: { kind: "takip" | "alarmlar"; writable: boolean }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const isAlarm = kind === "alarmlar";
  async function change(method: "POST" | "DELETE", reload: () => void, body?: unknown, id?: number) {
    setPending(true); setError("");
    try {
      await request(`/${kind}${id === undefined ? "" : `/${id}`}`, { method, ...(body ? { body: JSON.stringify(body) } : {}) });
      reload();
    } catch (failure) { setError(errorText(failure)); }
    finally { setPending(false); }
  }
  function submit(event: FormEvent<HTMLFormElement>, reload: () => void, products: Product[]) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const product = products.find((entry) => String(entry.urun_id) === fields.get("urun"));
    if (!product) return;
    const tur = String(fields.get("tur") || "urun");
    const referans = tur === "marka" ? product.marka : tur === "kategori" ? product.yaprak_kategori : String(product.urun_id);
    if (!isAlarm && !referans) { setError("Bu ürün için seçilen marka veya kategori bilgisi bulunmuyor."); return; }
    const body = isAlarm ? { urun_id: product.urun_id, kural: fields.get("kural"), esik: Number(fields.get("esik")) } :
      { tur, referans, etiket: String(fields.get("etiket") || "").trim() || (tur === "urun" ? product.ad : referans) };
    void change("POST", reload, body);
  }
  return <Panel title={isAlarm ? "Fiyat alarmlarınız" : "Takip listeniz"} note={isAlarm ? "Alarmlar yeni uygun taramalar geldiğinde değerlendirilir." : "Kuruluşunuzun kaydettiği ürün ve markalar"}>
    <Resource<Row[]> path={`/${kind}`}>{(data, reload) => <>
      {writable && <Resource<Product[]> path="/urunler">{(products) => products.length > 0 &&
        <form className="table-filters" onSubmit={(event) => submit(event, reload, products)}>
          <select name="urun" aria-label={isAlarm ? "Alarm ürünü" : "Takip ürünü"} required defaultValue="">
            <option value="" disabled>Ürün seçin</option>{products.map((product) => <option key={product.urun_id} value={product.urun_id}>{product.ad}</option>)}
          </select>
          {isAlarm && <><select name="kural" aria-label="Alarm kuralı">
            <option value="altina_duserse">Fiyat eşik altına düşerse (₺)</option><option value="yuzde_dusus">Fiyat düşerse (%)</option><option value="yuzde_artis">Fiyat artarsa (%)</option>
          </select><input name="esik" aria-label="Alarm eşiği" placeholder="Eşik" type="number" min="0.01" step="0.01" required /></>}
          {!isAlarm && <><select name="tur" aria-label="Takip kapsamı"><option value="urun">Seçilen ürün</option><option value="marka">Ürünün markası</option><option value="kategori">Ürünün kategorisi</option></select>
            <input name="etiket" aria-label="Takip etiketi" placeholder="Etiket (isteğe bağlı)" maxLength={200} /></>}
          <Button type="submit" disabled={pending}>{isAlarm ? "Alarm oluştur" : "Takibe ekle"}</Button>
        </form>
      }</Resource>}
      {error && <p className="error" role="alert">{error}</p>}
      <DataTable data={data} columns={isAlarm ? [["ad", "Ürün"], ["kural", "Kural"], ["esik", "Eşik"], ["aktif", "Aktif"]] :
        [["tur", "Tür"], ["etiket", "Etiket"], ["referans", "Referans"]]} action={writable ? (row) => <Button variant="outline" disabled={pending} onClick={() => void change("DELETE", reload, undefined, Number(row.id))}>
          {isAlarm ? "Alarmı kapat" : "Takipten çıkar"}
        </Button> : undefined} />
    </>}</Resource>
  </Panel>;
}

export function TrackingPage({ profile }: Workspace) {
  const writable = ["sahip", "yonetici", "analist"].includes(profile.rol);
  return <>
    <Panel title="Fiyat değişimleri" note="Güncel ve önceki geçerli taramadaki eşleşen ürünler">
      <Resource<Row> path="/fiyat/takip">{(data) => <>
        <p className="muted">Geçerli tarama: {display(data.tarama_sayisi)}</p>
        <DataTable data={rows(data.degisim)} columns={trackingColumns} empty={typeof data.gerekce === "string" ? data.gerekce : "Fiyat değişimi için iki karşılaştırılabilir tarama gerekir."} />
        <details className="evidence"><summary>Olağan dışı fiyat değişimleri</summary>
          <p className="muted mt-2">Aynı dönemdeki diğer fiyat değişimlerinden belirgin ayrılan ürünleri gösterir. Kampanya veya veri hatası olasılığını kontrol edin.</p>
          <DataTable data={rows(data.degisim_anomalisi)} columns={[...trackingColumns, ["grup_medyan", "Dönem medyanı (%)"], ["emsal_urun", "Emsal ürün"], ["yontem", "Yöntem"]]} />
        </details><Evidence data={data} />
      </>}</Resource>
    </Panel>
    <Panel title="Fiyat endeksi" note="Ölçülemeyen adımlar grafikte boş bırakılır."><Resource<Row> path="/fiyat/endeks">{(data) => <PriceIndex data={data} />}</Resource></Panel>
    <Panel title="Gözlenen kampanyalar"><Resource<Row> path="/analiz/kategori">{(data) => <DataTable data={rows(data.kampanya)} columns={[["bolge", "Bölge"], ["kampanya", "Kampanya"], ["urun", "Ürün"]]} />}</Resource></Panel>
    <TrackingList kind="takip" writable={writable} /><TrackingList kind="alarmlar" writable={writable} />
  </>;
}

export function OpportunitiesPage() {
  return <Resource<Row> path="/analiz/kategori">{(data) => {
    const opportunities = rows(data.firsat);
    const noRating = record(data.alan_kapsami).rating_count_var === false;
    return <>{noRating && <div className="error" role="status"><strong>Fırsat skoru hesaplanamadı: değerlendirme sayısı (ratingCount) bu kaynakta yok.</strong> İlgi bileşeni ratingCount'a dayanır; yorum sayısı (reviewCount) onun yerine kullanılmaz ve skor tahmin edilmez. Fiyat, kategori ve marka dağılımı için Kategori analizi ve Rakip analizi sayfalarını kullanın.</div>}<Panel title="Kategori fırsat haritası" note="İlgi, puan ve marka sayısı birlikte değerlendirilir. Yüksek skor, daha yakından incelenebilecek bir kategoriyi işaret eder.">
      <Chart kind="scatter" label="Fırsat skoru" secondary="Marka sayısı" data={points(opportunities, "yaprak_kategori", "firsat_skoru", "marka")} />
    </Panel><Panel title="Alt kategori fırsatları">
      <DataTable data={opportunities} columns={[...categoryColumns, ["firsat_skoru", "Fırsat skoru"]]} />
      <OpportunityFactors data={data} /><Evidence data={data} />
    </Panel><LoadDetails title="Ürün fırsatları"><Resource<Row> path="/analiz/urun">{(result) => <>
      <DataTable data={rows(result.firsat)} columns={[["ad", "Ürün"], ["marka", "Marka"], ["yaprak_kategori", "Alt kategori"], ["urun_firsat_skoru", "Fırsat skoru"]]} />
      <OpportunityFactors data={result} product /><Evidence data={result} />
    </>}</Resource></LoadDetails></>;
  }}</Resource>;
}

export function SalesPage({ mode }: Workspace) {
  if (mode === "demo") return <Empty>Demo arşivinde satış verisi yok. Bu modül yetkili satıcı hesabındaki gerçek siparişleri gösterir.</Empty>;
  return <Resource<Row> path="/satis/ozet">{(data) => <>
    <Panel title="Günlük gerçek ciro"><Chart kind="line" label="Ciro (₺)" data={points(rows(data.gunluk), "gun", "ciro")} /></Panel>
    <Panel title="Satılan ürünler"><DataTable data={rows(data.urunler)} columns={[["urun_adi", "Ürün"], ["siparis", "Sipariş"], ["adet", "Adet"], ["ciro", "Ciro (₺)"]]} empty="Bu dönemde sipariş verisi yok. Satıcı hesabınız bağlıysa nedeni Hesap → Veri bağlantıları → Veri durumu bölümünde yazar." /></Panel>
  </>}</Resource>;
}

const REGIONS = ["Yüz", "Göz Çevresi", "Dudak", "Vücut", "Güneş Koruma", "El", "Ayak", "Banyo", "Duş", "Bakım Yağları", "Bakım Setleri"] as const;

export function MLPage() {
  const [started, setStarted] = useState(false);
  const [region, setRegion] = useState("");
  const [minConfidence, setMinConfidence] = useState("0.2");
  const [favorite, setFavorite] = useState(false);
  if (!started) return <Panel title="Model değerlendirmesi" note="Apriori, K-Means segmentasyon, regresyon ve anomali sonuçlarını mevcut veriyle hesaplar.">
    <div className="table-filters">
      <select aria-label="Model bölgesi" value={region} onChange={(e) => setRegion(e.target.value)}>
        <option value="">Tüm bakım bölgeleri</option>{REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
      </select>
      <select aria-label="Apriori asgari güven" value={minConfidence} onChange={(e) => setMinConfidence(e.target.value)}>
        <option value="0.2">Asgari güven %20</option><option value="0.35">Asgari güven %35</option><option value="0.5">Asgari güven %50</option>
      </select>
        <label className="muted"><input type="checkbox" checked={favorite} onChange={(e) => setFavorite(e.target.checked)} /> Favori sayısını modele kat (ilgi göstergesi; satış değildir)</label>
    </div>
    <Button className="mt-4" onClick={() => setStarted(true)}>Modelleri çalıştır</Button>
  </Panel>;
  const q = new URLSearchParams({ min_confidence: minConfidence });
  if (favorite) q.append("favori_dahil", "true");
  if (region) q.append("bolge", region);
  return <Resource<Row> path={`/analiz/yz?${q}`}>{(data) => {
    const segment = record(data.segment_meta), regression = record(data.regresyon);
    const scope = record(data.kapsam), source = record(scope.kaynak);
    const association = record(data.apriori_meta);
    const coeffs = rows(regression.katsayilar).slice(0, 10);
    const segRows = rows(data.segment);
    const basket = rows(data.sepet);
    const nameRules = rows(data.apriori).filter((row) => display(row.sonuc).startsWith("İçerik: ") &&
      display(row.oncul).split(" + ").every((item) => item.startsWith("İçerik: ")));
    return <>
      <Panel title="Analiz kapsamı" note="Sonuçların hangi ürün ve gözlemlerden hesaplandığını kontrol edin.">
        <div className="table-filters">
          <select aria-label="Model bölgesi" value={region} onChange={(e) => setRegion(e.target.value)}>
            <option value="">Tüm bakım bölgeleri</option>{REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
          <select aria-label="Apriori asgari güven" value={minConfidence} onChange={(e) => setMinConfidence(e.target.value)}>
            <option value="0.2">Asgari güven %20</option><option value="0.35">Asgari güven %35</option><option value="0.5">Asgari güven %50</option>
          </select>
        <label className="muted"><input type="checkbox" checked={favorite} onChange={(e) => setFavorite(e.target.checked)} /> Favori sayısını modele kat (ilgi göstergesi; satış değildir)</label>
        </div>
        <dl className="provenance">
          <div><dt>Kaynak</dt><dd>{display(source.kaynak_adi ?? (scope.mod === "demo" ? "Karantina arşivi" : source.kaynak))}</dd></div>
          <div><dt>Gözlem zamanı</dt><dd>{display(source.tarih)}</dd></div>
          <div><dt>Kapsamdaki ürün</dt><dd>{display(scope.urun)}</dd></div>
          <div><dt>Model değerlendirmesine giren ürün</dt><dd>{display(regression.n)}</dd></div>
        </dl>
        {record(data.alan_kapsami).rating_count_var === false && <div className="error" role="status"><strong>Eksik alan: değerlendirme sayısı (ratingCount).</strong> {display(record(data.alan_kapsami).uyari)}
          <ul>{Object.values(record(record(data.alan_kapsami).analizler)).map((item) => { const a = record(item); const eksik = (a.eksik_alanlar as string[]) ?? []; const ilgisiz = ((a.istege_bagli_eksik as string[]) ?? []).length > 0;
            return <li key={display(a.ad)}>{display(a.ad)}: {a.calisir ? (ilgisiz ? "çalışır (ilgi boyutu olmadan)" : "çalışır") : `sınırlı — eksik: ${eksik.join(", ")}`}</li>; })}</ul></div>}
        <Evidence data={data} />
      </Panel>
      <Panel title="Model doğrulaması" note="Modeller, ürün özelliklerinin değerlendirme sayısıyla ilişkisini ölçer. Bu metrikler satış hacmini veya gelecek talebi ölçmez.">
        {regression.yeterli ? <>
          <p className="muted mt-3">{display(regression.dogrulama)} · {display(regression.kat)} kat · {display(regression.disarida)} ürün değerlendirme dışında.</p>
          <details className="panel mt-4" open><summary className="cursor-pointer font-semibold">Metrikler, taban model ve değişken etkileri (Regresyon)</summary>
            <p className="muted mt-2">R² açıklanan değişimi gösterir. MAE ve RMSE için düşük değerler daha küçük hataya işaret eder. Hatalar logaritmik değerlendirme ölçeğindedir.</p>
            <DataTable data={rows(regression.performans)} columns={[["model", "Model"], ["r2_ort", "R²"], ["mae_ort", "MAE"], ["rmse_ort", "RMSE"]]} />
            {coeffs.length > 0 && <>
              <h3 className="mt-4 font-semibold">Değerlendirme sayısıyla ilişkili değişkenler (Ridge standart etki)</h3>
              <Chart kind="bar" label="Standart etki" data={points(coeffs, "degisken", "standart_etki")} />
              <DataTable data={coeffs} columns={[["degisken", "Değişken"], ["standart_etki", "Standart etki"]]} />
            </>}
            {rows(regression.korelasyon).length > 0 && <>
              <h3 className="mt-4 font-semibold">Hedefle Spearman korelasyonu</h3>
              <p className="muted mt-2">Her değişkenin log(1 + değerlendirme sayısı) ile sıralama korelasyonu. İlişkiyi gösterir, nedensellik kanıtlamaz.</p>
              <Chart kind="bar" label="Korelasyon" data={points(rows(regression.korelasyon), "degisken", "korelasyon")} />
              <DataTable data={rows(regression.korelasyon)} columns={[["degisken", "Değişken"], ["korelasyon", "Korelasyon"]]} />
              {rows(regression.korelasyon_matrisi).length > 0 && <><h3 className="mt-4 font-semibold">Korelasyon matrisi</h3>
                <Heatmap label="Spearman korelasyon matrisi" unit="" signed digits={2}
                  cells={rows(regression.korelasyon_matrisi).map((row) => ({ row: display(row.satir), column: display(row.sutun), value: typeof row.deger === "number" ? row.deger : null }))} /></>}
            </>}
          </details>
        </> : <Empty>{typeof regression.gerekce === "string" ? regression.gerekce : "Model değerlendirmesi için yeterli veri yok."}</Empty>}
      </Panel>
      {record(data.hedonik_fiyat).tur === "hedonik_fiyat" && <Panel title="Alternatif analiz: fiyat yapısı (hedonik model)" note={`${display(record(data.hedonik_fiyat).not)} Hedef: ${display(record(data.hedonik_fiyat).hedef)}. Mevcut ilgi regresyonunun yerine geçmez.`}>
        {record(data.hedonik_fiyat).yeterli ? <DataTable data={rows(record(data.hedonik_fiyat).performans)} columns={[["model", "Model"], ["r2_ort", "R²"], ["mae_ort", "MAE"], ["rmse_ort", "RMSE"]]} />
          : <Empty>{display(record(data.hedonik_fiyat).gerekce)}</Empty>}
      </Panel>}
      <details className="panel module-panel" open><summary className="cursor-pointer font-semibold">Ürün özellikleri (Apriori), K-Means segmentler ve fiyat sapmaları</summary>
        <Panel title="Birlikte görülen ürün özellikleri" note="Ürün adları ve kart etiketlerinde birlikte görülen ifadeleri keşfedin. Her gözlem bir üründür; müşteri sepeti değildir.">
          <p className="muted mt-2">{display(association.islem)} özellikli ürün · {display(association.ozelliksiz_urun)} ürün kapsam dışında.</p>
          <DataTable data={rows(data.apriori).map((row) => ({ ...row,
            support: typeof row.support === "number" ? row.support * 100 : null,
            confidence: typeof row.confidence === "number" ? row.confidence * 100 : null }))}
            columns={[["oncul", "Özellik"], ["sonuc", "Birlikte görülen"], ["birlikte", "Ürün"], ["support", "Görülme (%)"], ["confidence", "İlk özellik varsa (%)"], ["lift", "Lift"]]} csvName="apriori_kurallari.csv" />
          {basket.length > 0 && <details className="evidence"><summary>Sepet analizi (bağlı satıcı siparişleri)</summary>
            <DataTable data={basket} columns={[["oncul", "Ürün A"], ["sonuc", "Birlikte alınan"], ["birlikte", "Sipariş"], ["lift", "Lift"]]} />
          </details>}
          <details className="evidence"><summary>Yalnız içerik ifadeleri ve yöntem ayrıntısı</summary>
            <p className="muted mt-2">Kural en az {display(association.asgari_ortak_gozlem)} üründe birlikte görülür. Lift 1’in üstündeyse birliktelik beklenenden sık görülmüştür. Formülasyon doğrulaması için INCI gerekir.</p>
            <DataTable data={nameRules} columns={[["oncul", "İçerik ifadesi"], ["sonuc", "Birlikte geçen ifade"], ["birlikte", "Ürün"], ["lift", "Lift"]]} />
          </details>
        </Panel>
        <Panel title="Benzer ürün grupları (K-Means)" note="Benzer fiyat ve ilgi düzeyindeki ürünleri konumlandırma araştırması için karşılaştırın.">
          {segment.yeterli ? <>
            <p className="muted mt-2">{display(segment.k)} grup · Siluet {display(segment.siluet)} · Ayrışma {display(segment.ayrisma)}. Zayıf ayrışmada grupları keşif amaçlı kullanın.</p>
            <Chart kind="scatter" label="Değerlendirme sayısı" secondary="Fiyat (₺)" data={points(segRows.slice(0, 250), "ad", "puan_sayisi", "fiyat")} />
            <DataTable data={segRows} columns={[["ad", "Ürün"], ["marka", "Marka"], ["segment", "Segment"], ["fiyat", "Fiyat (₺)"], ["puan_sayisi", "Değerlendirme"]]} />
            <details className="evidence"><summary>Küme kalitesi</summary>
              <p className="muted mt-2">Siluette büyük değer daha iyi ayrışmaya, Davies–Bouldin ölçüsünde küçük değer daha iyi ayrışmaya işaret eder.</p>
              <DataTable data={rows(segment.k_secimi)} columns={[["k", "Küme"], ["siluet", "Siluet"], ["davies_bouldin", "Davies–Bouldin"],
                ["en_kucuk_kume", "En küçük küme"], ["siluet_ornek", "Ölçülen örnek"]]} />
            </details>
          </> : <Empty>{typeof segment.gerekce === "string" ? segment.gerekce : "Segmentasyon için yeterli ürün yok."}</Empty>}
        </Panel>
        <Panel title="Fiyat sapmaları" note="Kendi alt kategorisi ve ölçüsü içinde uçta kalan fiyatları inceleyin."><DataTable data={rows(data.anomali)}
          columns={[["ad", "Ürün"], ["olcu_turu", "Ölçü"], ["olcu", "Fiyat (₺)"], ["grup_medyan", "Grup medyanı (₺)"], ["emsal_urun", "Emsal"], ["yon", "Sapma"]]} /></Panel>
      </details>
    </>;
  }}</Resource>;
}

const MARKET_PROMPTS = [
  "Hangi alt kategoride fırsat var?",
  "Marka rekabeti nerede en yoğun?",
  "Pazarda fiyat ve kampanya durumu nasıl?",
  "Ürün adlarında hangi içerikler öne çıkıyor?",
] as const;

export function AdvisorPage() {
  const [region, setRegion] = useState("");
  const [draft, setDraft] = useState("");
  const [question, setQuestion] = useState("");
  const q = new URLSearchParams({ llm: "false" });
  if (region) q.set("bolge_odak", region);
  if (question) q.set("soru", question);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuestion(draft.trim());
  }
  return <div className="stack">
    <Panel title="Pazar danışmanına odak verin" note="Satıcı hesabı gerekmez. Her yanıt yalnız katalogda hesaplanan sayılara dayanır; harici dil modeli kapalıdır.">
      <form className="table-filters" onSubmit={submit}>
        <select aria-label="Odak bölgesi" value={region} onChange={(e) => setRegion(e.target.value)}>
          <option value="">Tüm bakım bölgeleri</option>{REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
        <input aria-label="Pazar sorunuz" maxLength={500} placeholder="ör. Güneş koruma kategorisinde rekabet ve fiyat nasıl?" value={draft} onChange={(e) => setDraft(e.target.value)} />
        <Button type="submit">Analiz et</Button>
      </form>
      <div className="table-filters">{MARKET_PROMPTS.map((prompt) => <Button key={prompt} type="button" variant="outline" onClick={() => { setDraft(prompt); setQuestion(prompt); }}>{prompt}</Button>)}</div>
    </Panel>
    <Resource<Row> path={`/analiz/danisman?${q}`}>{(data) => {
      const insights = rows(data.icgoruler);
      const answers = rows(data.pazar_sorulari);
      return <>
        {answers.length > 0 && <Panel title="Pazar karar soruları" note={question ? `“${question}” sorusuna göre sıralanmış kanıtlı özetler.` : "Katalog verisinden hesaplanmış doğrudan yanıtlar."}>
          <div className="insights">{answers.map((item) => <article key={String(item.anahtar)}>
            <small>Pazar analizi</small>
            <h3>{display(item.soru)}</h3>
            <p><strong>{display(item.sonuc)}</strong></p>
            <p>{display(item.gerekce)}</p>
            <p className="mt-2 font-semibold">{display(item.aksiyon)}</p>
            <p className="muted mt-2">Belirsizlik: {display(item.belirsizlik)} · Kaynak: {display(item.kaynak)}</p>
          </article>)}</div>
        </Panel>}
        <Panel title="Kanıta dayalı içgörüler" note="Kural tabanlı analiz. Harici dil modeli bu arayüzde kapalı.">
          {insights.length ? <div className="insights">{insights.map((insight, index) => <article key={index}>
            <small>{({ ilgi: "İlgi göstergesi", satis: "Gerçek satış", aksiyon: "Aksiyon motoru (hesaplanmış)", veri_eksik: "Eksik veri", skor: "Skor / tahmin", pazar: "Pazar gözlemi" } as Record<string, string>)[display(insight.tur)] ?? "Pazar gözlemi"}</small>
            <h3>{display(insight.baslik)}</h3><p>{display(insight.metin)}</p>
            {typeof insight.karar === "string" && <p className="mt-2 font-semibold">{insight.karar}</p>}
            <p className="muted mt-2">Kaynak {display(insight.kaynak)}</p>
            <details className="evidence"><summary>Hesaplanan kanıt</summary><dl>
              {Object.entries(record(insight.kanit)).map(([key, value]) => <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{display(value)}</dd></div>)}
            </dl></details>
          </article>)}</div> : <Empty>İçgörü üretmek için yeterli veri yok.</Empty>}
          <Evidence data={data} />
        </Panel>
      </>;
    }}</Resource>
  </div>;
}

export function CollectionPage({ mode }: Workspace) {
  const [revision, setRevision] = useState(0);
  return <>
    <Resource<Source> path="/veri/kaynak">{(data) => <SourceCard source={data} mode={mode} />}</Resource>
    <Panel title="Trendyol web toplayıcı durumu" note="Salt okunur durum özeti. Canlı tarama yazılı izin doğrulanana kadar kapalıdır; robots.txt ve erişim engelleri aşılmaz.">
      <Resource<Row> path="/pazar/toplayici-durumu">{(status) => {
        const ty = record(status.trendyol), control = record(status.kontrol);
        return <>
          <Metrics values={[
            ["Canlı izin", ty.canli_izinli ? "Açık" : "Kapalı (izin bekliyor)"],
            ["Kayıtlı kategori", ty.kategori_sayisi ?? 0],
            ["Toplanan teklif", ty.teklif_sayisi ?? 0],
            ["Ortalama kalite", ty.ortalama_kalite == null ? "—" : `${display(ty.ortalama_kalite)}/100`],
          ]} />
          <p className="muted">Robots: {display(ty.robots)} · Koşullar: {display(ty.kosullar)}</p>
          <p className="muted">Son güncelleme: {display(ty.son_basarili_guncelleme)} · {display(status.not)}</p>
          {ty.durduruldu ? <p className="error" role="alert">Kaynak durduruldu: {display(ty.durdurma_nedeni)}. Erişim engeli aşılmaya çalışılmaz; elle yeniden açılana kadar istek atılmaz.</p> : null}
          {Array.isArray(ty.izin_eksikleri) && ty.izin_eksikleri.length > 0 && <details><summary className="cursor-pointer">Canlı toplama için eksik izinler ({ty.izin_eksikleri.length})</summary>
            <ul>{(ty.izin_eksikleri as string[]).map((item) => <li key={item}>{item}</li>)}</ul></details>}
          {control.zamanlayici ? <>
            <h3 className="mt-4 font-semibold">Toplama kontrolü</h3>
            <Metrics values={[
              ["Zamanlayıcı", record(control.zamanlayici).acik ? "Açık" : "Kapalı"],
              ["Toplam teklif", control.toplam_teklif ?? 0], ["Yeni (24 sa)", control.yeni_24s ?? 0], ["Yeni (7 gün)", control.yeni_7g ?? 0],
              ["Güncellenen (24 sa)", control.guncellenen_24s ?? 0], ["İstek (24 sa)", control.istek_24s ?? 0],
              ["Aktif kategori", control.aktif_kategori ?? 0], ["Henüz taranmamış kategori", control.taranmamis_kategori ?? 0],
            ]} />
            <p className="muted">Yenileme hedefi {display(record(control.zamanlayici).yenileme_saat)} sa · kategori {display(record(control.zamanlayici).kategori_saat)} sa · tur limiti {display(record(control.zamanlayici).tur_limiti)} ürün. {display(record(control.zamanlayici).not)}</p>
            <h3 className="mt-4 font-semibold">Kategori kapsamı</h3>
            <DataTable data={rows(control.kategoriler).map((row) => ({ ...row, aktif: row.aktif ? "Evet" : "Hayır", son_tarama: row.son_tarama ? String(row.son_tarama).slice(0, 16).replace("T", " ") : "Hiç taranmadı" }))}
              columns={[["ad", "Kategori"], ["grup", "Grup"], ["aktif", "Aktif"], ["kaynak", "Ekleyen"], ["son_tarama", "Son tarama"]]} empty="Kayıtlı toplama kategorisi yok." />
            <h3 className="mt-4 font-semibold">Görev geçmişi</h3>
            <DataTable data={rows(control.turlar).map((row) => ({ ...row, baslangic: String(row.baslangic).slice(0, 16).replace("T", " ") }))}
              columns={[["baslangic", "Başlangıç"], ["durum", "Durum"], ["yeni_urun", "Yeni"], ["guncellenen", "Güncellenen"], ["hata_sayisi", "Hata"], ["istek", "İstek"], ["onbellek_isabeti", "Önbellek"], ["kalite_ortalama", "Kalite"], ["neden", "Neden"]]}
              empty="Henüz toplama görevi çalışmadı (izin yoksa görev başlatılmaz)." />
            {control.motor ? (() => {
              const motor = record(control.motor);
              const ayar = record(motor.ayar);
              return <>
                <h3 className="mt-4 font-semibold">Bağımsız Trendyol motoru aktarımı</h3>
                <Metrics values={[
                  ["Otomatik aktarım", ayar.otomatik_acik ? "Açık" : "Kapalı"], ["Motor klasörü", ayar.klasor_tanimli ? "Tanımlı" : "Tanımsız"],
                  ["Motor modu", display(ayar.mod)], ["Canlı izin", motor.canli_izinli ? "Var" : "Yok"], ["Aktarılan parti", motor.toplam_parti ?? 0],
                ]} />
                <p className="muted">{display(motor.not)}</p>
                <DataTable data={rows(motor.partiler).map((row) => ({ ...row, zaman: String(row.zaman).slice(0, 16).replace("T", " "), tur_id: String(row.tur_id).slice(0, 8),
                    kaynak: row.kaynak === "synthetic" ? "Sentetik (test)" : "İzinli canlı", inceleme: rows(row.inceleme).length }))}
                  columns={[["zaman", "Zaman"], ["kaynak", "Kaynak"], ["tur_id", "Tur"], ["satir", "Satır"], ["yeni_teklif", "Yeni"], ["guncellenen", "Güncellenen"],
                    ["yeni_fiyat_satiri", "Yeni fiyat"], ["degismeyen", "Değişmeyen"], ["eski_atlanan", "Eski/aynı atlanan"], ["kalite_ortalama", "Kalite"], ["inceleme", "İnceleme"]]}
                  empty="Henüz motor çıktısı aktarılmadı." />
              </>;
            })() : null}
            <h3 className="mt-4 font-semibold">Hata geçmişi</h3>
            <DataTable data={rows(control.hata_gecmisi).map((row) => ({ ...row, zaman: String(row.zaman).slice(0, 16).replace("T", " ") }))}
              columns={[["zaman", "Zaman"], ["url", "Adres"], ["neden", "Hata"]]} empty="Kayıtlı hata yok." />
          </> : <p className="muted">Toplama kayıt tabloları bu ortamda henüz yok (migration 0015 uygulanmamış); kontrol sayıları gösterilemiyor.</p>}
        </>;
      }}</Resource>
    </Panel>
    <Resource<Row> path="/pazar/toplayici-durumu">{(status) => <EngineStatus status={record(status.motor_dosya)} />}</Resource>
    <Panel title="Veri sağlayıcıları" note="Kaynak durumları görüntülenebilir. Bu arayüzden toplama başlatılmaz.">
      <Resource<Row[]> path="/veri/saglayicilar">{(data) => <DataTable data={data} columns={[["kod", "Sağlayıcı"], ["hazir", "Hazır"], ["eksikler", "Eksikler"]]} />}</Resource>
    </Panel>
    <FileImport imported={() => setRevision((value) => value + 1)} />
    <Panel title="Tarama geçmişi" note="Son 200 tarama"><Resource<Row[]> key={revision} path="/taramalar?limit=200">{(data) => <DataTable data={scopeScans(data, mode)} columns={scanColumns} />}</Resource></Panel>
  </>;
}

export function ProcessingPage({ mode }: Workspace) {
  const [params, setParams] = useSearchParams();
  const scan = params.get("tarama") ?? "";
  return <Panel title="Veri kalite incelemesi" note="Tarama sonuçlarını, kabul gerekçelerini ve hatalı kayıtları inceleyin.">
    <Resource<Row[]> path="/taramalar?limit=200">{(data) => {
      const scans = scopeScans(data, mode);
      const selected = scans.find((row) => String(row.id) === scan);
      return scans.length ? <>
        <div className="table-filters"><select aria-label="İncelenecek tarama" value={selected ? scan : ""} onChange={(event) => setParams(event.target.value ? { tarama: event.target.value } : {})}>
          <option value="">Tarama seçin</option>{scans.map((row) => <option key={String(row.id)} value={String(row.id)}>#{display(row.id)} · {display(row.kaynak)}</option>)}
        </select></div>
        {selected && <Resource<Row> path={`/taramalar/${encodeURIComponent(scan)}`}>{(detail) => {
          const quality = record(detail.kalite);
          const trace = record(detail.iz);
          return <><Metrics values={[["Kabul edildi", detail.terfi], ["Kapsama (%)", typeof detail.kapsama === "number" ? detail.kapsama * 100 : null], ["Kalite skoru", quality.skor], ["Karantina", detail.karantina]]} />
            <h3 className="mt-4 font-semibold">Kaynak izi</h3><dl className="provenance">
              {[["kaynak_adi", "Tedarikçi"], ["bicim", "Dosya biçimi"], ["veri_zamani", "Gözlem zamanı"], ["tamamlanma", "İşlem bitişi"], ["icerik_sha256", "SHA-256"], ["lisans", "Lisans"]].map(([key, label]) =>
                trace[key] != null && <div key={key}><dt>{label}</dt><dd>{display(trace[key])}</dd></div>)}
            </dl>
            <p className="table-empty">{display(detail.notlar)} {display(detail.terfi_gerekceleri)}</p>
            <DataTable data={Object.entries(quality).map(([key, value]) => ({ key, value }))} columns={[["key", "Kalite ölçütü"], ["value", "Değer"]]} />
            <h3 className="mt-4 font-semibold">Tarama hataları</h3><DataTable data={rows(detail.hatalar)} columns={[["asama", "Aşama"], ["tur", "Tür"], ["mesaj", "Mesaj"]]} />
          </>;
        }}</Resource>}
      </> : <Empty>Bu ortamda incelenecek tarama yok.</Empty>;
    }}</Resource>
  </Panel>;
}

export function VisualizationPage() {
  return <>
    <Panel title="Fiyat dağılımı" note="Paketinizin erişebildiği kapsamdaki fiyatlı ürünler.">
      <Resource<{ kapsam: number; fiyatli: number; araliklar: { alt: number; ust: number; adet: number }[] }> path="/analiz/fiyat-dagilimi">{(data) => <>
        <p className="muted">{display(data.kapsam)} ürünün {display(data.fiyatli)} adedinde fiyat gözlemi var.</p>
        <Chart kind="bar" label="Aralıktaki ürün sayısı" data={data.araliklar.map((bin) => ({ name: `${bin.alt}–<${bin.ust} ₺`, value: bin.adet }))} />
      </>}</Resource>
    </Panel>
    <Panel title="Bölgelere göre ürün kapsamı"><Resource<Overview> path="/analiz/genel">{(data) => <RegionChart rows={data.bolge_ozeti} />}</Resource></Panel>
    <Panel title="Zaman serisi"><Resource<Row> path="/fiyat/endeks">{(data) => <PriceIndex data={data} />}</Resource></Panel>
  </>;
}

export function ReportsPage({ profile, mode }: Workspace) {
  const [active, setActive] = useState<"pdf" | "xlsx" | null>(null);
  const [error, setError] = useState("");
  async function run(format: "pdf" | "xlsx", weekly = false) {
    setActive(format); setError("");
    try { await downloadReport(format, weekly); } catch (failure) { setError(errorText(failure)); }
    finally { setActive(null); }
  }
  return <><Panel title="Pazar raporu" note="Raporlar kuruluş adınızı ve seçili veri kaynağını içerir. Biçim ve erişim izinlerini sunucu denetler.">
    <div className="table-filters">{(["xlsx", "pdf"] as const).map((format) => <Button key={format} variant={format === "pdf" ? "outline" : "default"} disabled={!!active} onClick={() => void run(format)}>
      {active === format ? "Hazırlanıyor…" : `${format === "xlsx" ? "Excel" : "PDF"} indir`}
    </Button>)}</div>
    {error && <p className="error" role="alert">{error}</p>}
  </Panel><LoadDetails title="Haftalık yönetici özeti"><Resource<Row> path="/analiz/haftalik-ozet">{(data) => <>
    <p className="muted">{display(record(data.kaynak).kaynak)} · {display(record(data.kaynak).tarih)}</p>
    {data.gerekce ? <Empty>{display(data.gerekce)}</Empty> : <>
      <p>Son 7 gündeki en güncel uygun gözlemde {display(data.urun)} ürün ve {display(data.marka)} marka incelendi.</p>
      <DataTable data={rows(data.firsatlar)} columns={[["yaprak_kategori", "Kategori"], ["firsat_skoru", "Fırsat skoru"], ["urun", "Ürün"], ["marka", "Marka"]]} />
      <div className="table-filters"><Link to="/firsatlar" className="inline-link">Skorların gerekçesini incele</Link>
        <Button variant="outline" disabled={!!active} onClick={() => void run("xlsx", true)}>Haftalık Excel indir</Button></div>
    </>}
  </>}</Resource></LoadDetails>{profile.haftalik_rapor && <WeeklyInbox owner={profile.rol === "sahip"} demo={mode === "demo"} />}</>;
}

function WeeklyInbox({ owner, demo }: { owner: boolean; demo: boolean }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function handle(action: () => Promise<unknown>, reload?: () => void) {
    setBusy(true); setError("");
    try { await action(); reload?.(); }
    catch (failure) { setError(errorText(failure)); }
    finally { setBusy(false); }
  }
  return <LoadDetails title="Planlı raporlar"><Resource<{ etkin: boolean; haftalar: string[] }> path="/rapor/haftalik">{(data, reload) => <>
    <p>{demo ? "Demo ortamında ayarı deneyebilirsiniz. Zamanlanmış iş bugün yalnız yetkili gerçek veriyle rapor hazırlar." : "Uygun güncel veri olduğunda haftalık raporlar burada hazırlanır."}</p>
    {owner && <Button variant="outline" disabled={busy} onClick={() => void handle(() => request("/rapor/haftalik", {
      method: "POST", body: JSON.stringify({ etkin: !data.etkin }),
    }), reload)}>{data.etkin ? "Haftalık hazırlamayı durdur" : "Haftalık hazırlamayı aç"}</Button>}
    {error && <p role="alert" className="error">{error}</p>}
    {data.haftalar.length ? <ul>{data.haftalar.map((week) => <li key={week}><Button disabled={busy} variant="ghost" onClick={() => void handle(() => downloadWeeklyReport(week))}>{week} haftası · Excel indir</Button></li>)}</ul>
      : <Empty>Henüz hazırlanmış haftalık rapor yok.</Empty>}
  </>}</Resource></LoadDetails>;
}
