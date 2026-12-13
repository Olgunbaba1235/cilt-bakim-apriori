import { useState } from "react";
import { request } from "./api";
import { DataTable, Metrics, Resource, display, record, rows, type Row } from "./components/analytics";
import { errorText } from "./components/workspace";
import { Button } from "./components/ui/button";

/** Gerçek veri durumu: katalog kapsamı, satıcı verisi, kredi sayaçları, kullanılabilir analizler ve eksik gereksinimler. */
export function DataStatus() {
  return <Resource<Row> path="/veri/baglanti-merkezi">{(data) => {
    const catalog = record(data.katalog), seller = record(data.satici), analyses = rows(data.analizler), sources = rows(data.kaynaklar).filter((s) => s.kod === "maviapi" || s.kod === "roketfy");
    return <>
      <h3>Veri durumu</h3>
      <Metrics values={[
        ["Gerçek katalog", catalog.var ? `${display(catalog.urun)} ürün` : "Yok"],
        ["Katalog tarihi", catalog.veri_tarihi ? String(catalog.veri_tarihi).slice(0, 10) : "—"],
        ["Satıcı API", seller.bagli ? "Bağlı" : "Bağlı değil"],
        ["Sipariş satırı", display(seller.siparis_satiri)],
      ]} />
      {!!seller.bagli && <SellerSync seller={seller} />}
      {!!catalog.var && <p className="muted">Kaynak: {display(catalog.kaynak)} · hatalı kayıt: {display(catalog.hatali_kayit)}. Demo ve karantina verisi gerçek sayılmaz.</p>}
      <DataTable data={analyses.map((a) => ({ ...a, durum: a.kullanilabilir ? "Kullanılabilir" : "Eksik veri", eksik: a.eksik ?? "—" }))}
        columns={[["ad", "Analiz"], ["durum", "Durum"], ["eksik", "Eksik gereksinim"]]} />
      {sources.length > 0 && <DataTable data={sources.map((s) => { const c = record(s.kredi); return { ad: s.ad, durum: s.hazir ? "Hazır" : "Kapalı", kullanilan: `${display(c.bu_ay_kullanilan)} / ${display(c.aylik_sinir)}`, son: display(c.son_basarili_cekim) }; })}
        columns={[["ad", "Pazar veri API"], ["durum", "Durum"], ["kullanilan", "Bu ay kredi (kullanılan / sınır)"], ["son", "Son başarılı çekim"]]} />}
      <p className="muted">Kredi sayacı yalnız DermaAI'nin kendi defteridir; sağlayıcının kalan kredisi API'den okunamaz.</p>
    </>;
  }}</Resource>;
}

/** Salt okunur hakediş mutabakatı (Trendyol cari hesap ekstresi). Sonuç "doğrulanmamış" etiketiyle gösterilir; hiçbir şey saklanmaz veya değiştirilmez. */
export function SettlementCheck() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Row | null>(null);
  async function run() {
    setBusy(true); setError(""); setResult(null);
    try { setResult(await request<Row>("/satici/hakedis-mutabakat?gun=14", { method: "POST" })); }
    catch (failure) { setError(errorText(failure)); }
    finally { setBusy(false); }
  }
  const counts = record(result?.durumlar);
  return <div className="stack">
    <Button variant="outline" disabled={busy} onClick={run}>{busy ? "Hakediş okunuyor…" : "Hakediş mutabakatı (son 14 gün, salt okunur)"}</Button>
    {error && <p className="error" role="alert">{error}</p>}
    {result && <div role="status">
      {result.yapildi === false ? <p>{String(result.mesaj)}</p> : <p>Uyumlu: {display(counts.uyumlu)} · Fark var: {display(counts.fark)} · Hakediş yok: {display(counts.hakedis_yok)} · Toplam fark: {display(result.toplam_fark_hesaplanabilen)} TL</p>}
      {!!result.dogrulama && <p className="muted">{String(result.dogrulama)}</p>}
    </div>}
  </div>;
}

function SellerSync({ seller }: { seller: Row }) {
  const last = record(seller.son_senkron_ozet), store = record(last.magaza);
  return <div role="status" className="stack">
    <h3>Satıcı hesabı</h3>
    {!last.durum ? <p>Bağlantı kayıtlı. Henüz senkron yapılmadı; Bağlantıyı test edin ve son 30 günü senkronlayın.</p>
      : <p>Son senkron: {String(last.tarih ?? "").slice(0, 16).replace("T", " ")} · durum {display(last.durum)} · {display(last.siparis_satiri)} sipariş satırı · {display(last.urun)} satıştaki ürün{Number(last.hata_sayisi) > 0 ? ` · ${display(last.hata_sayisi)} hata` : ""}</p>}
    {"onayli" in store && <p className="muted">Mağaza: {display(store.onayli)} onaylı · {display(store.onay_bekleyen)} onay bekleyen · {display(store.reddedilen)} reddedilen ürün.</p>}
    {!!seller.teshis && <p className="demo-note">{String(seller.teshis)}</p>}
    <p className="muted">Satıcı ürünleriniz genel pazar kataloğundan ayrıdır; pazar özeti ve kategori analizi yalnız genel pazar verisinden hesaplanır.</p>
  </div>;
}
