import { Link, useParams } from "react-router-dom";
import { Chart, DataTable, Empty, Metrics, Panel, Resource, display, points, record, rows, type Row } from "./components/analytics";

/** Tek ürün analizi: güncel değerler, fiyat geçmişi, kategori içi konum, yakın fiyatlı ürünler ve eksik alanlar. Satıcı hesabı gerekmez. */
export function ProductDetailPage() {
  const { id } = useParams();
  if (!id || !/^\d+$/.test(id)) return <Empty>Geçersiz ürün.</Empty>;
  return <Resource<Row> path={`/urunler/${id}/detay`} empty={<Empty>Ürün aktif gerçek veri setinde bulunamadı.</Empty>}>{(data) => {
    const p = record(data.urun), pos = record(data.konum), history = rows(data.fiyat_gecmisi), similar = rows(data.yakin_fiyatli_urunler);
    const similarModel = record(data.benzer_urunler), similarRanked = rows(similarModel.benzerler);
    const offers = record(data.teklifler), reviewSummary = record(data.yorum_ozeti), path = Array.isArray(data.kategori_yolu) ? (data.kategori_yolu as string[]).join(" > ") : "";
    const priceSummary = record(data.fiyat_ozeti), attributes = record(p.ozellikler), modelGaps = Array.isArray(data.veri_modeli_eksikleri) ? (data.veri_modeli_eksikleri as string[]) : [];
    const missing = Array.isArray(data.eksik_alanlar) ? (data.eksik_alanlar as string[]) : [];
    return <>
      <Panel title={String(p.ad ?? "Ürün")} note={`${display(p.marka)} · ${path || display(p.kategori)} · son güncelleme ${String(data.veri_tarihi ?? "—").slice(0, 16).replace("T", " ")} · kaynak ${display(data.kaynak)} · kalite ${data.kalite_skoru == null ? "—" : `${display(data.kalite_skoru)}/100`}`}>
        <Metrics values={[["Fiyat", p.fiyat == null ? "—" : `${display(p.fiyat)} ₺`], ["Liste fiyatı", p.liste_fiyati == null ? "—" : `${display(p.liste_fiyati)} ₺`],
          ["Puan", display(p.puan)], ["Değerlendirme", display(p.puan_sayisi)], ["100 birim fiyatı", p.birim_fiyat_100 == null ? "—" : `${display(p.birim_fiyat_100)} ₺`]]} />
        {typeof p.url === "string" && <p><a className="inline-link" href={p.url} target="_blank" rel="noopener noreferrer">Trendyol'da aç</a></p>}
      </Panel>
      <Panel title="Fiyat geçmişi" note={`${display(data.gozlem_sayisi)} gözlem`}>
        {data.gecmis_yeterli ? <Chart kind="line" label="Fiyat (₺)" data={points(history, "zaman", "fiyat").map((x) => ({ ...x, name: String(x.name).slice(0, 10) }))} />
          : <Empty>Fiyat geçmişi için en az iki farklı tarihte gözlem gerekir. Şu an {display(data.gozlem_sayisi)} gözlem var.</Empty>}
      </Panel>
      <Panel title="Gözlenen fiyat aralığı ve değişim" note="Yalnız bu sistemin gözlemlerinden; geçmiş fiyat oluşturulmaz. Kampanya, kupon ve satıcı farkı ayrıştırılmaz.">
        {Number(priceSummary.gozlem) > 0 ? <>
          <Metrics values={[["En düşük gözlem", priceSummary.en_dusuk == null ? "—" : `${display(priceSummary.en_dusuk)} ₺`], ["En yüksek gözlem", priceSummary.en_yuksek == null ? "—" : `${display(priceSummary.en_yuksek)} ₺`],
            ...(["gunluk", "haftalik", "aylik"] as const).map((key) => [{ gunluk: "Günlük değişim", haftalik: "Haftalık değişim", aylik: "Aylık değişim" }[key], record(priceSummary.degisim)[key] == null ? "Yeterli geçmiş yok" : `%${display(record(record(priceSummary.degisim)[key]).yuzde)} (${display(record(record(priceSummary.degisim)[key]).tl)} ₺)`] as const)]} />
        </> : <Empty>Fiyat gözlemi yok.</Empty>}
      </Panel>
      <Panel title="Ürün özellikleri ve içerik" note="Kaynağın bildirdiği alanlar. Doğrulanmış INCI yoksa içerik listesi gösterilmez.">
        {Object.keys(attributes).length ? <DataTable data={Object.entries(attributes).map(([name, value]) => ({ ozellik: name, deger: Array.isArray(value) ? value.join(", ") : value }))} columns={[["ozellik", "Özellik"], ["deger", "Değer"]]} />
          : <Empty>Kaynak ürün özelliği bildirmedi.</Empty>}
        {Array.isArray(p.dogrulanmis_inci) && p.dogrulanmis_inci.length ? <p className="mt-3"><strong>Doğrulanmış INCI:</strong> {(p.dogrulanmis_inci as string[]).join(", ")}</p>
          : <p className="muted mt-3">Doğrulanmış INCI içeriği yok; uydurulmaz.</p>}
        {Array.isArray(p.kampanyalar) && p.kampanyalar.length > 0 && <p className="mt-3"><strong>Kampanya:</strong> {(p.kampanyalar as string[]).join(", ")}</p>}
      </Panel>
      <Panel title="Satıcı teklifleri" note="Aynı ürünün satıcı fiyatları; tek ürün olarak sayılır.">
        {offers.var ? <><Metrics values={[["Satıcı", display(offers.satici_sayisi)], ["En düşük", `${display(offers.en_ucuz)} ₺`], ["En yüksek", `${display(offers.en_pahali)} ₺`], ["Fark", `%${display(offers.fark_yuzde)}`]]} />
          <DataTable data={rows(offers.teklifler)} columns={[["satici", "Satıcı"], ["fiyat", "Fiyat (₺)"], ["stokta", "Stok"], ["fark_yuzde", "Fark (%)"]]} /></> : <Empty>{display(offers.gerekce)}</Empty>}
      </Panel>
      <Panel title="Müşteri yorumları" note="Yalnız tema ve duygu özeti saklanır; yorum metni ve yazar saklanmaz.">
        {reviewSummary.yorum ? <><p>{display(reviewSummary.yorum)} yorum{reviewSummary.olumlu_yorum != null ? ` · olumlu ${display(reviewSummary.olumlu_yorum)}` : ""}{reviewSummary.notr_yorum != null ? ` · nötr ${display(reviewSummary.notr_yorum)}` : ""} · olumsuz {display(reviewSummary.olumsuz_yorum)} · ortalama puan {display(reviewSummary.ortalama_puan)}</p>
          <DataTable data={rows(reviewSummary.temalar)} columns={[["etiket", "Tema"], ["adet", "Şikâyet"]]} /></> : <Empty>Bu ürün için yorum özeti çekilmedi.</Empty>}
      </Panel>
      <Panel title="Kategori içindeki konum">
        {pos.not ? <Empty>{String(pos.not)}</Empty> : <Metrics values={[["Kategorideki ürün", display(pos.kategori_urun_sayisi)], ["Marka sayısı", display(pos.kategori_marka_sayisi)],
          ["Fiyat yüzdeliği", pos.fiyat_yuzdelik == null ? "—" : `%${display(pos.fiyat_yuzdelik)}`], ["Kategori medyanı", pos.kategori_medyan_fiyat == null ? "—" : `${display(pos.kategori_medyan_fiyat)} ₺`],
          ["Fiyat segmenti", display(pos.fiyat_segmenti)]]} />}
      </Panel>
      <Panel title="Benzer ürünler" note={String(similarModel.uyari ?? "Kategori, içerik/özellik ve fiyat yakınlığına göre hesaplanır; birebir eşdeğerlik garantisi değildir.")}>
        <DataTable data={similarRanked.map((item) => ({ ...item, nedenler: Array.isArray(item.nedenler) ? (item.nedenler as string[]).join(", ") : "—" }))}
          columns={[["ad", "Ürün"], ["marka", "Marka"], ["fiyat", "Fiyat (₺)"], ["benzerlik_skoru", "Benzerlik (%)"], ["nedenler", "Dayanak"]]}
          empty="Yeterli benzerlik eşiğinde ürün bulunamadı."
          action={(row) => <Link className="inline-link" to={`/urun/${String(row.urun_id)}`}>Aç</Link>} />
      </Panel>
      {rows(data.kardes_varyantlar).length > 0 && <Panel title="Aynı ürünün diğer varyantları" note={`Aynı ürün ailesi (grup kimliği). Her varyant kendi fiyat ve puanıyla listelenir; birleştirilmez.${data.varyant ? ` Bu sayfa: varyant ${String(data.varyant)}.` : ""}`}>
        <DataTable data={rows(data.kardes_varyantlar)} columns={[["varyant", "Varyant"], ["ad", "Ürün"], ["fiyat", "Fiyat (₺)"], ["puan", "Puan"], ["puan_sayisi", "Değerlendirme sayısı"]]}
          action={(row) => <Link className="inline-link" to={`/urun/${String(row.urun_id)}`}>Aç</Link>} />
      </Panel>}
      <Panel title="Aynı kategoride yakın fiyatlı ürünler" note="Eşdeğer ürün değildir; içerik ve miktar farklı olabilir.">
        <DataTable data={similar} columns={[["ad", "Ürün"], ["marka", "Marka"], ["fiyat", "Fiyat (₺)"], ["puan", "Puan"]]} empty="Yakın fiyatlı ürün bulunamadı."
          action={(row) => <Link className="inline-link" to={`/urun/${String(row.urun_id)}`}>Aç</Link>} />
      </Panel>
      {!!missing.length && <p className="muted">Eksik veri: {missing.join(", ")}. {String(data.uyari ?? "")}</p>}
      {!!modelGaps.length && <p className="muted">Veri modelinde henüz yok: {modelGaps.join(", ")}.</p>}
    </>;
  }}</Resource>;
}
