import { useState } from "react";
import { DataTable, Empty, Panel, Resource, display, rows, useData, type Row } from "./components/analytics";
import { Button } from "./components/ui/button";
import type { Mode, Profile } from "./api";

type Status = {
  veri_var: boolean; kaynak?: string; lisans?: string; kaynak_durumu?: string; son_guncelleme?: string; urun?: number;
  eksik_alanlar?: { alan: string; doluluk_yuzde: number }[]; durdurulan: string[];
};

/** Katalog analizi ekranlarının üst satırı: kaynak, güncellik, kapsam, eksikler. */
export function DataStatus({ mode }: { mode: Mode }) {
  const { data, error } = useData<Status>(`/veri-durumu?mod=${mode}`);
  if (error) return <p className="muted" role="status">Veri kaynağı bilgisi alınamadı.</p>;
  if (!data) return null;
  return <section className="data-status muted" aria-label="Veri durumu">
    {data.veri_var ? <p><strong>Kaynak:</strong> {data.kaynak} · <strong>Son güncelleme:</strong> {data.son_guncelleme ?? "bilinmiyor"} · <strong>Kapsam:</strong> {data.urun} ürün
      {" · "}<strong>Eksik veri:</strong> {data.eksik_alanlar?.length ? data.eksik_alanlar.map((item) => `${item.alan} (%${item.doluluk_yuzde} dolu)`).join(", ") : "temel alanlar dolu"}</p>
      : <p>Bu ortamda gösterilebilir katalog verisi yok.</p>}
    {data.durdurulan.length > 0 && <p role="status"><strong>Durdurulan kaynak:</strong> {data.durdurulan.join("; ")}</p>}
  </section>;
}

const STATE: Record<string, string> = { onayli: "Onaylı", kosullu: "Koşullu", incelenmedi: "İncelenmedi (kapalı)", engelli: "Engelli" };
const EVIDENCE: Record<string, string> = { dogrulandi: "Resmî metin okundu", kismen: "Kısmen okundu", dogrulanamadi: "Doğrulanamadı" };

export function SourcesPage(_: { mode: Mode; profile: Profile }) {
  return <Resource<Row> path="/kaynaklar">{(data) => <Panel title="Kaynak kaydı ve kullanım hakları" note={display(data.not)}>
    <DataTable data={rows(data.kaynaklar).map((row) => ({
      ad: row.ad, durum: STATE[String(row.durum)] ?? row.durum, kanit: EVIDENCE[String(row.dogrulama)] ?? row.dogrulama,
      gosterim: row.durduruldu ? `Durduruldu: ${row.durduruldu}` : row.ticari_gosterim ? "Açık" : "Kapalı",
      toplama: row.canli_toplama ? "Açık" : "Kapalı", lisans: row.lisans, saklama: row.saklama, son: row.son_inceleme,
    }))} columns={[["ad", "Kaynak"], ["durum", "Durum"], ["gosterim", "Ticari gösterim"], ["toplama", "Canlı toplama"], ["kanit", "Kanıt"], ["lisans", "Lisans / koşul"], ["saklama", "Saklama"], ["son", "Son inceleme"]]} />
  </Panel>}</Resource>;
}

function ProductCard({ barcode, open }: { barcode: string; open: (code: string) => void }) {
  return <Resource<Row> path={`/acik-veri/urun/${barcode}`}>{(data) => {
    const product = data.urun as Row;
    const inci = (product.inci as string[]) ?? [];
    return <Panel title={display(product.ad)} note={`${display(product.marka)} · barkod ${display(product.barkod)}`}>
      <h3 className="font-semibold">Beyan edilen içerik (INCI)</h3>
      {inci.length ? <p>{inci.join(", ")}</p> : <p className="muted">Bu kayıtta içerik listesi yok.</p>}
      {typeof product.url === "string" && <p><a className="inline-link" href={product.url} rel="noreferrer" target="_blank">Open Beauty Facts kaydı</a></p>}
      <p className="muted">Gönüllü katkı verisidir; tıbbi amaçla kullanılmamalıdır.</p>
      <h3 className="mt-4 font-semibold">İçeriği benzeyen ürünler</h3>
      <p className="muted">{display(data.not)}</p>
      <ul className="search-results">{rows(data.benzerler).map((row) => <li key={String(row.barkod)}>
        <Button variant="outline" onClick={() => open(String(row.barkod))}>{display(row.ad)} · {display(row.marka)} · benzerlik %{Math.round(Number(row.benzerlik) * 100)}</Button></li>)}</ul>
      {!rows(data.benzerler).length && <Empty>Yeterince benzer içerikli ürün bulunamadı.</Empty>}
    </Panel>;
  }}</Resource>;
}

export function LibraryPage(_: { mode: Mode; profile: Profile }) {
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<string>();
  const query = search.trim();
  return <Resource<Row> path="/acik-veri/durum">{(status) => !status.yuklu
    ? <Empty>İçerik kütüphanesi henüz yüklenmedi. Yönetici, Open Beauty Facts dışa aktarımını “acik-veri-aktar” komutuyla yükler.</Empty>
    : <>
      <Panel title="Ürün ve içerik arama" note="Mağaza bağlantısı gerekmez. Veriler gönüllü katkıdır; eksik veya hatalı olabilir ve Türkiye pazarının tamamını temsil etmez.">
        <label className="field"><span>Ürün, marka veya barkod</span><input value={search} maxLength={80} onChange={(event) => { setSearch(event.target.value); setSelected(undefined); }} /></label>
        {query.length >= 2 && <Resource<Row> path={`/acik-veri/ara?${new URLSearchParams({ q: query })}`}>{(data) => rows(data.sonuclar).length
          ? <ul className="search-results">{rows(data.sonuclar).map((row) => <li key={String(row.barkod)}>
            <Button variant="outline" onClick={() => setSelected(String(row.barkod))}>{display(row.ad)} · {display(row.marka)}{row.icerik_var ? "" : " · içerik yok"}</Button></li>)}</ul>
          : <Empty>Eşleşen ürün yok.</Empty>}</Resource>}
      </Panel>
      {selected && <ProductCard barcode={selected} open={setSelected} />}
      <p className="muted">{display(status.atif)} · {display(status.urun)} ürün ({display(status.icerikli)} içerik listeli) · indirme tarihi {display(status.indirme_tarihi)}</p>
      <p className="muted"><a className="inline-link" href={String(status.lisans_url)} rel="noreferrer" target="_blank">ODbL 1.0</a>
        {" · "}<a className="inline-link" href={String(status.icerik_lisans_url)} rel="noreferrer" target="_blank">DbCL 1.0 (kayıt içerikleri)</a>
        {" · "}<a className="inline-link" href="/api/acik-veri/dagitim" download>Bu veritabanının kopyasını indir</a>
        {" · "}Bu veri için lisansın ötesinde ek kullanım kısıtı uygulanmaz.</p>
    </>}</Resource>;
}
