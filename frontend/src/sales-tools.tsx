import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { request, type Mode, type Profile } from "./api";
import { Chart, DataTable, Empty, Metrics, Panel, display, record, rows, useData, type Row } from "./components/analytics";
import { errorText } from "./components/workspace";
import { Button } from "./components/ui/button";
import { DataImport } from "./data-import";
import { ProfitBreakdown } from "./profit-breakdown";
import { DecisionQuestions } from "./decision-questions";
import { ActionControls, DecisionHistory } from "./action-manager";

type Workspace = { mode: Mode; profile: Profile };
const tl = (value: unknown) => typeof value === "number" ? `${value.toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} TL` : "—";
const number = (data: FormData, key: string, divisor = 1) => {
  const text = String(data.get(key) ?? "").replace(",", ".").trim();
  return text === "" ? undefined : Number(text) / divisor;
};
const verdict: Record<string, string> = {
  marj_firsati: "Marj fırsatı", premium_firsati: "Premium fırsatı", dar_marj: "Dar marj", fiyat_savasi_riski: "Fiyat savaşı riski",
  rakipsiz: "Rakip verisi yetersiz", uygulanamaz: "Bu maliyet yapısıyla uygulanamaz",
};

export function ProfitPage({ mode }: Workspace) {
  const [result, setResult] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const f = new FormData(event.currentTarget);
    const competitors = String(f.get("rakipler") ?? "").split(/[\s;]+/).map((x) => Number(x.replace(",", "."))).filter((x) => x > 0);
    setBusy(true); setError("");
    try {
      const category = String(f.get("kategori") ?? "").trim();
      const price = number(f, "fiyat");
      const launch = !!category && price !== undefined;
      setResult(await request<Row>(`/analiz/${launch ? "lansman" : "karlilik"}?mod=${mode}`, { method: "POST", body: JSON.stringify({
        ...(category ? { kategori: category } : {}),
        maliyet: number(f, "maliyet"), fiyat: number(f, "fiyat"), kargo: number(f, "kargo") ?? 0, komisyon: number(f, "komisyon", 100) ?? 0.15,
        reklam: number(f, "reklam", 100) ?? 0, iade: number(f, "iade", 100) ?? 0, kdv: number(f, "kdv", 100) ?? 0.2,
        min_marj: number(f, "min_marj", 100) ?? 0.1, hedef_marj: number(f, "hedef_marj", 100) ?? 0.25, rakip_fiyatlari: competitors,
      }) }));
    } catch (failure) { setError(errorText(failure)); setResult(null); }
    finally { setBusy(false); }
  }
  const launch = result && "bilesenler" in result;
  const advice = record(launch ? result?.fiyat_onerisi : result?.oneri), market = record(advice.rakip);
  const current = record(launch ? { ...record(result?.birim_ekonomi) } : result?.mevcut);
  return <div className="stack">
    <Panel title="Fiyat ve kâr hesabı" note="Maliyetinizi girin; komisyon, kargo, reklam ve iade sonrası gerçek net kârı ve önerilen satış fiyatını görün. Veri kaydedilmez.">
      <form className="table-filters" onSubmit={submit}>
        <label>Ürün maliyeti (TL, KDV hariç)<input required name="maliyet" inputMode="decimal" /></label>
        <label>Satış fiyatı (TL, KDV dahil)<input name="fiyat" inputMode="decimal" /></label>
        <label>Kargo (TL)<input name="kargo" inputMode="decimal" defaultValue="0" /></label>
        <label>Komisyon (%)<input name="komisyon" inputMode="decimal" defaultValue="15" /></label>
        <label>Reklam (% ciro)<input name="reklam" inputMode="decimal" defaultValue="0" /></label>
        <label>İade oranı (%)<input name="iade" inputMode="decimal" defaultValue="0" /></label>
        <label>KDV (%)<input name="kdv" inputMode="decimal" defaultValue="20" /></label>
        <label>Taban marj (%)<input name="min_marj" inputMode="decimal" defaultValue="10" /></label>
        <label>Hedef marj (%)<input name="hedef_marj" inputMode="decimal" defaultValue="25" /></label>
        <label>Rakip fiyatları (en az 3, boşlukla ayırın)<input name="rakipler" inputMode="decimal" /></label>
        <label>Katalog kategorisi (isteğe bağlı: rakipleri katalogdan alır ve lansman puanı verir)<input name="kategori" /></label>
        <Button disabled={busy}>{busy ? "Hesaplanıyor…" : "Hesapla"}</Button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
    </Panel>
    {launch && <Panel title={`Lansman hazırlık puanı: ${result?.skor ?? "—"} / 100`} note={String(result?.not ?? "")}>
      <DataTable data={Object.entries(record(result?.bilesenler)).map(([ad, b]) => ({ ad: ({ marj: "Marj", rekabet: "Rekabet", fiyat_konumu: "Fiyat konumu", farklilasma: "Farklılaşma" } as Record<string, string>)[ad], puan: record(b).puan ?? "veri yok", aciklama: record(b).aciklama }))}
        columns={[["ad", "Bileşen"], ["puan", "Puan"], ["aciklama", "Dayanak"]]} />
      {!!rows(result?.kontrol_listesi).length && <ul aria-label="Lansman kontrol listesi">{rows(result?.kontrol_listesi).map((k, i) => <li key={i}><strong>{({ kritik: "Kritik", uyari: "Uyarı", firsat: "Fırsat" } as Record<string, string>)[String(k.seviye)]}:</strong> {String(k.madde)}</li>)}</ul>}
    </Panel>}
    {result && <Panel title={verdict[String(advice.durum)] ?? "Sonuç"} note={String(advice.mesaj ?? "")}>
      {advice.onerilen_fiyat !== undefined && <Metrics values={[["Önerilen fiyat", tl(advice.onerilen_fiyat)], ["Başabaş fiyatı", tl(advice.basabas_fiyati)],
        ["Taban marj fiyatı", tl(advice.taban_fiyat)], ["Hedef marj fiyatı", tl(advice.hedef_fiyat)],
        ...(market.medyan ? [["Rakip medyanı", tl(market.medyan)] as const] : [])]} />}
      {current.net_kar !== undefined && <Metrics values={[["Net kâr / adet", tl(current.net_kar)], ["Net marj", display(current.net_marj_yuzde) + " %"], ["Yatırım getirisi", display(current.yatirim_getirisi_yuzde) + " %"]]} />}
      {!!rows(result.duyarlilik).length && <DataTable data={rows(result.duyarlilik)} columns={[["senaryo", "Senaryo"], ["fiyat", "Fiyat"], ["net_kar", "Net kâr"], ["net_marj_yuzde", "Net marj %"]]} />}
      {!!rows(result.indirim).length && <details><summary>İndirim kârlı mı? Başabaş satış artışı</summary>
        <DataTable data={rows(result.indirim)} columns={[["indirim_yuzde", "İndirim %"], ["fiyat", "Fiyat"], ["birim_kar", "Birim kâr"], ["basabas_artis_yuzde", "Gereken satış artışı %"], ["not_", "Anlamı"]]} />
        <p className="muted">Gereken artış varsayımsızdır: toplam kârı korumak için gereken en az adet artışı. Talep tepkisi tahmin edilmedi.</p>
      </details>}
      <p className="muted">Varsayımlar: {Array.isArray(advice.varsayimlar) ? advice.varsayimlar.join(" ") : ""}</p>
    </Panel>}
    {mode === "gercek" && <ProfitBreakdown />}
  </div>;
}

const sides: Record<string, string> = { guvenlik: "Güvenlik", urun: "Ürün", lojistik: "Lojistik", satici: "Satıcı" };

export function ReviewsPage(_: Workspace) {
  const [result, setResult] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const lines = String(new FormData(event.currentTarget).get("yorumlar") ?? "").split("\n").map((l) => l.trim()).filter(Boolean);
    // Satır biçimi: "puan | yorum" ya da yalnız yorum.
    const comments = lines.map((line) => {
      const match = /^([1-5])\s*[|;]\s*(.+)$/.exec(line);
      return match ? { puan: Number(match[1]), metin: match[2] } : { metin: line };
    });
    setBusy(true); setError("");
    try { setResult(await request<Row>("/analiz/yorum-sikayet", { method: "POST", body: JSON.stringify({ yorumlar: comments }) })); }
    catch (failure) { setError(errorText(failure)); setResult(null); }
    finally { setBusy(false); }
  }
  const themes = rows(result?.temalar).map((t) => ({ ...t, taraf: sides[String(t.taraf)] ?? t.taraf, ornekler: rows(t.ornekler).length ? t.ornekler : (t.ornekler as string[] | undefined)?.join(" · ") }));
  const positiveThemes = rows(result?.olumlu_temalar);
  const opportunities = record(result?.ihtiyac_firsatlari);
  const sentiment = record(result?.duygu_dagilimi);
  return <div className="stack">
    <Panel title="Yorum ve duygu analizi" note="Yetkili olduğunuz yorumları yapıştırın (her satır bir yorum; isteğe bağlı “puan | yorum”). Yorumlar saklanmaz ve dışarı gönderilmez.">
      <form onSubmit={submit} className="stack">
        <label>Yorumlar<textarea required name="yorumlar" rows={8} placeholder={"1 | Cildimi tahriş etti, kargo da geç geldi\n5 | Çok memnun kaldım, hızlı emiliyor"} /></label>
        <Button disabled={busy}>{busy ? "Analiz ediliyor…" : "Analiz et"}</Button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
    </Panel>
    {result && (Number(result.yorum ?? 0) === 0 ? <Empty>{String(result.mesaj ?? result.uyari ?? "Tema bulunamadı.")}</Empty> : <>
      <Panel title="Duygu dağılımı" note={String(result.yontem ?? "")}>
        <Metrics values={[["Yorum", result.yorum], ["Olumlu oran", `${display(result.olumlu_oran_yuzde)} %`], ["Nötr oran", `${display(result.notr_oran_yuzde)} %`],
          ["Olumsuz oran", `${display(result.olumsuz_oran_yuzde)} %`], ["Ortalama puan", result.ortalama_puan ?? "—"]]} />
        <Chart kind="bar" label="Yorum sayısı" data={[
          { name: "Olumlu", value: Number(sentiment.olumlu ?? 0) },
          { name: "Nötr", value: Number(sentiment.notr ?? 0) },
          { name: "Olumsuz", value: Number(sentiment.olumsuz ?? 0) },
        ]} />
      </Panel>
      <Panel title="Öncelikli sorunlar" note={String(result.uyari ?? "")}>
        {!!(result.kritik as string[] | undefined)?.length && <p className="error" role="alert">Kritik güvenlik sinyali: {(result.kritik as string[]).join(", ")}</p>}
        <DataTable data={themes} columns={[["etiket", "Sorun"], ["taraf", "Alan"], ["adet", "Yorum"], ["oran_yuzde", "Oran %"], ["aksiyon", "Önerilen aksiyon"]]} empty="Şikâyet teması bulunamadı." />
      </Panel>
      {positiveThemes.length > 0 && <Panel title="Öne çıkan olumlu yönler">
        <DataTable data={positiveThemes} columns={[["etiket", "Olumlu yön"], ["adet", "Yorum"], ["oran_yuzde", "Oran %"]]} />
      </Panel>}
      {rows(opportunities.firsatlar).length > 0 && <Panel title="Ürün geliştirme fırsatları" note={String(opportunities.not ?? "")}>
        <DataTable data={rows(opportunities.firsatlar)} columns={[["ihtiyac", "Karşılanmayan ihtiyaç"], ["kanit_yorum", "Kanıt yorum"], ["kanit_oran_yuzde", "Oran %"]]} />
      </Panel>}
    </>)}
  </div>;
}

const kinds: Record<string, string> = {
  zarar: "Zarar", dusuk_marj: "Düşük marj", kar_dusuyor: "Kâr düşüyor", buyut: "Büyüt", stok_riski: "Stok riski",
  atil_stok: "Yavaş stok", maliyet_gir: "Maliyet eksik", verimsiz_reklam: "Verimsiz reklam", zarar_kampanya: "Zararlı kampanya",
  fiyat_firsati: "Fiyat fırsatı", fiyat_riski: "Fiyat riski", eslesme_onayla: "Onay bekliyor", reklam_durdur: "Reklamı durdur", reklam_butcesi: "Reklam bütçesi",
};
const levels: Record<string, string> = { kritik: "Kritik", yuksek: "Yüksek", orta: "Orta" };

/** CSV/boşluklu metin: barkod;maliyet;stok;komisyon%;kargo;kdv% (ilk ikisi zorunlu). Ondalık ayırıcı virgül olabilir. */
function parseCosts(text: string) {
  const out: Record<string, unknown>[] = [];
  const bad: number[] = [];
  text.split("\n").map((l) => l.trim()).filter(Boolean).forEach((line, index) => {
    const cells = line.split(/[;\t]/).map((c) => c.trim());
    const num = (i: number) => cells[i] ? Number(cells[i].replace(",", ".")) : undefined;
    const cost = num(1);
    if (/^[\w-]{3,}$/.test(cells[0] ?? "") && !/^barkod$/i.test(cells[0]) && !cells[1]) return;               // yalnız barkod yazılmış: henüz doldurulmamış, atlanır
    if (!cells[0] || cost === undefined || !(cost > 0) || (index === 0 && Number.isNaN(cost))) { if (!/barkod/i.test(cells[0])) bad.push(index + 1); return; }
    const row: Record<string, unknown> = { barkod: cells[0], maliyet: cost };
    const stock = num(2), commission = num(3), shipping = num(4), vat = num(5);
    if (stock !== undefined) row.stok = Math.round(stock);
    if (commission !== undefined) row.komisyon = commission / 100;
    if (shipping !== undefined) row.kargo = shipping;
    if (vat !== undefined) row.kdv = vat / 100;
    out.push(row);
  });
  return { rows: out, bad };
}

/** Harcama satırları: barkod;tür(reklam|kampanya);başlangıç(YYYY-AA-GG);bitiş;tutar(TL, KDV hariç). */
function parseSpend(text: string) {
  const out: Record<string, unknown>[] = [];
  const bad: number[] = [];
  text.split("\n").map((l) => l.trim()).filter(Boolean).forEach((line, index) => {
    const c = line.split(/[;\t]/).map((x) => x.trim());
    if (/barkod/i.test(c[0])) return;
    const kind = c[1]?.toLocaleLowerCase("tr").replace("ı", "i");
    const amount = Number((c[4] ?? "").replace(",", "."));
    const ok = c[0] && (kind === "reklam" || kind === "kampanya") && /^\d{4}-\d{2}-\d{2}$/.test(c[2] ?? "") && /^\d{4}-\d{2}-\d{2}$/.test(c[3] ?? "")
      && c[3] >= c[2] && c[4] && amount >= 0 && Number.isFinite(amount);
    if (!ok) { bad.push(index + 1); return; }
    out.push({ barkod: c[0], tur: kind, bas: c[2], bit: c[3], harcama: amount });
  });
  return { rows: out, bad };
}

const groups: { title: string; kinds: string[]; empty: string }[] = [
  { title: "Satış fırsatları", kinds: ["buyut", "fiyat_firsati", "reklam_butcesi"], empty: "Bu dönemde belirgin büyüyen, yüksek marjlı ürün yok." },
  { title: "Kârlılık riskleri", kinds: ["zarar", "dusuk_marj", "kar_dusuyor", "verimsiz_reklam", "reklam_durdur", "zarar_kampanya", "fiyat_riski"], empty: "Zarar eden veya marjı düşen ürün yok." },
  { title: "Stok", kinds: ["stok_riski", "atil_stok"], empty: "Stok riski görünmüyor." },
  { title: "Eksik veri", kinds: ["maliyet_gir", "eslesme_onayla"], empty: "" },
];

function ActionItem({ a, canWrite, onChange }: { a: Row; canWrite: boolean; onChange: () => void }) {
  return <li>
    <strong>{String(a.baslik)}</strong>
    <span className="muted"> · {levels[String(a.oncelik)]}{Number(a.haftalik_etki_tl) > 0 && <> · haftalık ≈ {tl(a.haftalik_etki_tl)} <em>({String(a.etki_turu) === "tahmin" ? "tahmin" : "varsayımsal"})</em></>}</span>
    <br />{String(a.gerekce)}
    <details><summary>{String(a.kanit_etiketi)} · kaynak ve belirsizlik</summary>
      <dl><dt>Kaynak</dt><dd>{String(a.kaynak)}</dd><dt>Veri tarihi</dt><dd>{display(a.veri_tarihi)} (son {display(a.donem_gun)} gün)</dd>
        <dt>Belirsizlik</dt><dd>{String(a.belirsizlik)}</dd></dl>
    </details>
    <ActionControls a={a} canWrite={canWrite} onChange={onChange} /></li>;
}

export function ActionsPage({ profile }: Workspace) {
  const [report, setReport] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [budget, setBudget] = useState("");
  const [costText, setCostText] = useState("");
  const canWrite = profile.rol !== "izleyici";
  const radar = useData<Row>("/analiz/radar?limit=3");
  const matchData = useData<Row>("/satis/eslesme");
  const matches = rows(matchData.data?.eslesmeler);
  const pending = matches.filter((m) => !m.onayli).length;
  async function load() {
    setBusy(true); setError("");
    try { setReport(await request<Row>("/satis/aksiyon" + (Number(budget) > 0 ? `?butce=${Number(budget)}` : ""))); }
    catch (failure) { setError(errorText(failure)); setReport(null); }
    finally { setBusy(false); }
  }
  useEffect(() => { void load(); }, []);
  async function saveCosts(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const { rows: costs, bad } = parseCosts(String(new FormData(event.currentTarget).get("maliyet") ?? ""));
    if (!costs.length) { setError("Geçerli satır yok. Biçim: barkod;maliyet;stok;komisyon%;kargo;kdv%"); return; }
    if (bad.length) { setError(`Şu satırlar okunamadı: ${bad.slice(0, 10).join(", ")}. Hiçbir şey kaydedilmedi.`); return; }
    setBusy(true); setError(""); setNote("");
    try {
      const result = await request<{ eklenen: number; guncellenen: number }>("/satis/maliyet", { method: "POST", body: JSON.stringify({ satirlar: costs }) });
      setNote(`${result.eklenen} yeni, ${result.guncellenen} güncellenen maliyet kaydedildi.`);
      setCostText("");
      await load();
    } catch (failure) { setError(errorText(failure)); setBusy(false); }
  }
  async function saveSpend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const { rows: spend, bad } = parseSpend(String(new FormData(event.currentTarget).get("harcama") ?? ""));
    if (!spend.length) { setError("Geçerli satır yok. Biçim: barkod;tür;başlangıç;bitiş;tutar (tarih YYYY-AA-GG)"); return; }
    if (bad.length) { setError(`Şu satırlar okunamadı: ${bad.slice(0, 10).join(", ")}. Hiçbir şey kaydedilmedi.`); return; }
    setBusy(true); setError(""); setNote("");
    try {
      const result = await request<{ eklenen: number; guncellenen: number }>("/satis/harcama", { method: "POST", body: JSON.stringify({ satirlar: spend }) });
      setNote(`${result.eklenen} yeni, ${result.guncellenen} güncellenen harcama kaydedildi.`);
      await load();
    } catch (failure) { setError(errorText(failure)); setBusy(false); }
  }
  async function decide(id: number, approve: boolean) {
    setBusy(true); setError(""); setNote("");
    try {
      await request(`/satis/eslesme/${id}?onay=${approve}`, { method: "POST" });
      setNote(approve ? "Eşleşme onaylandı." : "Eşleşme reddedildi.");
      matchData.reload(); await load();
    } catch (failure) { setError(errorText(failure)); setBusy(false); }
  }
  const opt = record(report?.reklam_optimizasyonu), folio = record(report?.portfoy);
  const actions = rows(report?.aksiyonlar), summary = record(report?.ozet), period = record(report?.donem);
  const radarItems = rows(radar.data?.bildirimler);
  const top = actions.filter((a) => a.tur !== "maliyet_gir" && a.tur !== "eslesme_onayla").slice(0, 3);
  return <div className="stack">
    <Panel title="Bugün ne yapmalıyım?" note="Önce bu üç aksiyon. Gerçek siparişleriniz ve girdiğiniz maliyetlerle hesaplanır. Veri yoksa tahmin üretilmez. Her önerinin etiketi gerçek satış, tahmin veya varsayımı ayırır.">
      {error && <p className="error" role="alert">{error}</p>}
      {note && <p role="status">{note}</p>}
      {busy && !report && <p role="status">Aksiyonlar hesaplanıyor…</p>}
      {report?.yeterli === false && <><Empty>{String(report.mesaj)}</Empty><p><Link className="inline-link" to="/hesap">Satıcı hesabını bağla ve senkronla</Link></p></>}
      {report?.yeterli === true && <>
        <Metrics values={[["Ciro (gerçek satış)", tl(summary.ciro)], ["Katkı kârı", summary.katki_kari == null ? "Maliyet girin" : tl(summary.katki_kari)],
          ["Zarar eden ürün", summary.zarar_eden_sku], ["Maliyet kapsamı", `${display(summary.maliyet_kapsami_yuzde)} %`]]} />
        <p className="muted">{display(period.bas)} – {display(period.bitis)} · {display(period.gun)} gün{report.uyari ? " · " + report.uyari : ""}</p>
        {!actions.length && <Empty>Bu dönemde acil aksiyon yok.</Empty>}
        {!!top.length && <ol className="stack" aria-label="Önce bu üçü">{top.map((a, i) => <ActionItem key={`top-${a.tur}-${a.barkod}-${i}`} a={a} canWrite={canWrite} onChange={() => void load()} />)}</ol>}
      </>}
      <Button variant="outline" disabled={busy} onClick={load}>{busy ? "Hesaplanıyor…" : "Yeniden hesapla"}</Button>
    </Panel>
    {report?.yeterli === true && groups.map((g) => {
      const items = actions.filter((a) => g.kinds.includes(String(a.tur)));
      if (!items.length && !g.empty) return null;
      return <Panel key={g.title} title={g.title}>
        {items.length ? <ol className="stack" aria-label={g.title}>{items.slice(0, 5).map((a, i) => <ActionItem key={`${a.tur}-${a.barkod}-${i}`} a={a} canWrite={canWrite} onChange={() => void load()} />)}</ol> : <Empty>{g.empty}</Empty>}
        {items.length > 5 && <p className="muted">+{items.length - 5} öneri daha, önem sırasıyla.</p>}
      </Panel>;
    })}
    {report?.yeterli === true && <DecisionHistory items={rows(report.yonetilenler)} hidden={record(report.gizlenen)} canWrite={canWrite} onChange={() => void load()} />}
    {report?.yeterli === true && <DecisionQuestions />}
    <Panel title="Rakip hareketleri" note="Son iki gözlem arasındaki en önemli değişimler.">
      {radar.loading && <p role="status">Rakip değişimleri okunuyor…</p>}
      {radar.error && <p className="muted">{radar.error}</p>}
      {radar.data?.yeterli === false && <Empty>{String(radar.data.mesaj)}</Empty>}
      {radar.data?.yeterli === true && (radarItems.length ?
        <ul aria-label="Rakip hareketleri">{radarItems.map((b, i) => <li key={i}><strong>{String(b.baslik)}</strong> <span className="muted">· {radarKinds[String(b.tur)] ?? String(b.tur)}{b.izlenen_marka ? " · izlenen marka" : ""}{b.kaynak_etiketi ? ` · ${String(b.kaynak_etiketi)}` : ""}</span><br />{String(b.detay)}</li>)}</ul> :
        <Empty>Son iki gözlem arasında önemli değişim yok.</Empty>)}
    </Panel>
    {report?.yeterli === true && <details className="panel"><summary>Ürün kırılımı ve çapraz satış</summary>
      <DataTable data={rows(report.urunler)} columns={[["urun_adi", "Ürün"], ["adet", "Adet"], ["iade_orani_yuzde", "İade %"], ["ciro", "Ciro"],
        ["katki_kari", "Katkı kârı"], ["katki_marji_yuzde", "Net marj %"], ["stok_kapsama_gun", "Stok (gün)"], ["stok_devir_orani", "Devir"], ["onerilen_fiyat", "Önerilen fiyat"]]} />
      {!!rows(report.capraz_satis).length && <DataTable data={rows(report.capraz_satis)} columns={[["urun_a", "Ürün A"], ["urun_b", "Ürün B"], ["birlikte", "Birlikte"], ["lift", "Lift"]]} />}
      <p className="muted">Varsayılan komisyon %{(Number(record(report.varsayilanlar).komisyon) * 100).toFixed(0)}, KDV %{(Number(record(report.varsayilanlar).kdv) * 100).toFixed(0)}; ürün satırında girilen değer önceliklidir. Kampanya indirimi bilgi amaçlıdır, kârdan ayrıca düşülmez. Önerilen fiyat varsayımsaldır, talep etkisi hesaba katılmaz.</p>
    </details>}
    {report?.yeterli === true && <details className="panel"><summary>Reklam bütçesi ve portföy</summary>
      {opt.yeterli === false && <Empty>{String(opt.mesaj)}</Empty>}
      {opt.yeterli === true && <>
        <Metrics values={[["Mevcut harcama", tl(opt.mevcut_toplam)], ["Önerilen toplam", tl(opt.onerilen_toplam)], ["Tahmini katkı farkı", `${display(opt.fark_orta)} TL`],
          ["Varsayım aralığı", `${display((opt.fark_aralik as number[] | undefined)?.[0])} / ${display((opt.fark_aralik as number[] | undefined)?.[1])} TL`]]} />
        {opt.riskli === true && <p className="error" role="alert">Bazı varsayımlarda sonuç kötüleşebilir; büyük kaydırmalar yerine küçük adımlarla deneyin.</p>}
        {Number(opt.harcanmasi_onerilmeyen) > 0 && <p className="muted">{tl(opt.harcanmasi_onerilmeyen)} bütçe, marjinal getiri sıfırın altına düştüğü için harcanmamalı.</p>}
        <DataTable data={rows(opt.oneriler).map((o) => ({ ...o, model: o.kaynak === "kalibre" ? "Kalibre (gerçek veri)" : "Varsayım" }))}
          columns={[["urun_adi", "Ürün"], ["mevcut_harcama", "Mevcut TL"], ["onerilen_harcama", "Önerilen TL"], ["eylem", "Eylem"], ["roas", "ROAS"], ["marjinal_getiri", "Marjinal getiri"], ["model", "Model"], ["neden", "Neden"]]} />
        {opt.kalibrasyon_ozeti && <p className="muted">{display(record(opt.kalibrasyon_ozeti).kalibre)} ürün gerçek geçmiş veriden kalibre edildi, {display(record(opt.kalibrasyon_ozeti).varsayim)} ürün varsayımla hesaplandı. {String(record(opt.kalibrasyon_ozeti).not ?? "")}</p>}
        {rows(opt.oneriler).filter((o) => o.kaynak === "kalibre").slice(0, 3).map((o) => { const k = record(o.kalibrasyon), d = record(k.dogrulama); return <details key={String(o.barkod)}>
          <summary>Kalibrasyon: {String(o.urun_adi)} · 1 TL reklam ≈ {display(k.mu)} TL gelir</summary>
          <p className="muted">%95 aralık {display((k.mu_aralik as number[] | undefined)?.[0])} – {display((k.mu_aralik as number[] | undefined)?.[1])} TL/TL, {display(k.hafta)} hafta, {display(k.aykiri)} aykırı hafta çıkarıldı. Zaman sıralı doğrulamada hata harcamayı yok sayan tahminden %{Math.round(Number(d.iyilesme) * 100)} düşük. {String(k.neden ?? "")}</p>
          <DataTable data={rows(d.satirlar)} columns={[["hafta", "Hafta"], ["gerceklesen", "Gerçekleşen gelir"], ["tahmin", "Model tahmini"], ["naif", "Harcamasız tahmin"]]} />
        </details>; })}
        {rows(opt.oneriler).some((o) => o.kaynak !== "kalibre") && <p className="muted">Kalibrasyon için bir ürünün en az 10 tam haftalık, değişken harcama kaydı gerekir; haftalık harcama girdikçe model gerçek veriye geçer.</p>}
        <h3>Alternatif bütçe senaryoları</h3>
        <DataTable data={rows(opt.senaryolar)} columns={[["butce", "Bütçe TL"], ["harcanan", "Harcanan TL"], ["fark_orta", "Katkı farkı (orta)"], ["fark_min", "En kötü varsayım"], ["fark_max", "En iyi varsayım"]]} />
        <form className="stack" onSubmit={(e) => { e.preventDefault(); void load(); }}>
          <label>Kendi bütçenizi deneyin (TL)<input inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="örn. 5000" /></label>
          <Button variant="outline" disabled={busy}>Bu bütçeyle hesapla</Button>
        </form>
        <p className="muted">Model varsayımlıdır: reklama atfedilen gelir payı %{Math.round(Number(record(opt.varsayimlar).reklam_payi) * 100)} ve azalan getiri üssü {display(record(opt.varsayimlar).beta)} kabul edildi, 9 varsayımlı ızgarada denendi.
          Geçmiş ROAS gelecekteki getirinin garantisi değildir. {(opt.disarida as unknown[] | undefined)?.length ? `${(opt.disarida as unknown[]).length} ürün yetersiz veri nedeniyle dışarıda.` : ""}</p>
      </>}
      {folio.yeterli === true && <>
        <h3>Ürün portföyü</h3>
        <p className="muted">{String(record(folio.kar_yogunlasmasi).not ?? "")} Zarar eden ürünlerin toplamı {tl(folio.zarar_toplam)}.</p>
        <DataTable data={rows(folio.siniflar)} columns={[["sinif", "Sınıf"], ["urun", "Ürün"], ["katki", "Katkı TL"], ["ciro_payi_yuzde", "Ciro payı %"]]} />
      </>}
    </details>}
    {canWrite && <DataImport onDone={() => void load()} />}
    <details className="panel" open={report?.yeterli === true && Number(summary.maliyet_kapsami_yuzde) < 100}><summary>Maliyet ve stok tablosu</summary>
      <form className="stack" onSubmit={saveCosts}>
        <label>Satırlar (her satır: barkod;maliyet;stok;komisyon%;kargo;kdv%)<textarea name="maliyet" rows={6} value={costText} onChange={(e) => setCostText(e.target.value)} placeholder={"8691234567890;72,5;40;15;18;20\n8699876543210;110;12"} disabled={!canWrite} /></label>
        {!!rows(report?.maliyeti_eksik).length && canWrite && <div className="table-filters">
          <Button type="button" variant="outline" disabled={busy} onClick={() => setCostText(rows(report?.maliyeti_eksik).map((e) => `${String(e.barkod)};`).join("\n"))}>Maliyeti eksik {rows(report?.maliyeti_eksik).length} ürünü forma ekle</Button>
          <span className="muted">{rows(report?.maliyeti_eksik).slice(0, 3).map((e) => `${String(e.urun_adi)} (${String(e.barkod)})`).join(", ")}{rows(report?.maliyeti_eksik).length > 3 ? "…" : ""}. Barkodun yanına maliyeti yazın; boş bırakılan satırlar atlanır.</span>
        </div>}
        <p className="muted">Maliyet KDV hariç birim maliyettir. Yalnız barkod ve maliyet zorunludur. Aynı barkodu yeniden göndermek günceller.</p>
        <Button disabled={busy || !canWrite}>Kaydet</Button>
      </form>
    </details>
    <details className="panel"><summary>Reklam ve kampanya harcaması</summary>
      <form className="stack" onSubmit={saveSpend}>
        <label>Satırlar (her satır: barkod;tür;başlangıç;bitiş;tutar)<textarea name="harcama" rows={5} placeholder={"8691234567890;reklam;2026-11-01;2026-11-30;1500\n8691234567890;kampanya;2026-11-10;2026-11-14;400"} disabled={!canWrite} /></label>
        <p className="muted">Tür “reklam” veya “kampanya”; tutar KDV hariç TL. Harcama, tarih aralığıyla kesişen günlere orantılı paylaştırılır. Harcama girmediğiniz ürünlerde reklam sıfır varsayılmaz, “varsayım” olarak işaretlenir.</p>
        <Button disabled={busy || !canWrite}>Kaydet</Button>
      </form>
    </details>
    {matches.length > 0 && <details className="panel" open={pending > 0}><summary>Pazar eşleşmeleri{pending ? ` · ${pending} onay bekliyor` : ""}</summary>
      <p className="muted">Onaylanmayan eşleşmeler fiyat önerisinde kullanılmaz. Yalnız aynı ürün ve aynı paket boyutunu onaylayın.</p>
      <ul aria-label="Pazar eşleşmeleri">{matches.map((m) => <li key={String(m.id)}>
        <strong>{String(m.barkod)}</strong> ↔ {String(m.urun_anahtari)} <span className="muted">· {String(m.kaynak)} · güven %{Math.round(Number(m.guven) * 100)} · {m.onayli ? "onaylı" : "onay bekliyor"}</span>
        {canWrite && !m.onayli && <> <Button variant="outline" disabled={busy} onClick={() => decide(Number(m.id), true)}>Onayla</Button> <Button variant="outline" disabled={busy} onClick={() => decide(Number(m.id), false)}>Reddet</Button></>}
      </li>)}</ul>
    </details>}
  </div>;
}

const radarKinds: Record<string, string> = {
  buyuk_fiyat_dususu: "Büyük fiyat düşüşü", fiyat_dususu: "Fiyat düşüşü", fiyat_artisi: "Fiyat artışı", yeni_urun: "Yeni ürün",
  kampanya_basladi: "Kampanya başladı", kampanya_bitti: "Kampanya bitti", urun_kalkti: "Listeden çıktı",
};
