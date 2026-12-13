import { Link } from "react-router-dom";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, X } from "lucide-react";
import { ApiError, errorText, request, type AlertEvent, type Overview, type Product } from "../api";
import { Button } from "./ui/button";
import { Resource } from "./analytics";
type SortKey = "ad" | "marka" | "fiyat";
const integers = new Intl.NumberFormat("tr-TR");
const currency = new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", maximumFractionDigits: 0 });
const pageSize = 10;

export { errorText } from "../api";

export function Dialog({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = ref.current;
    const opener = document.activeElement;
    dialog?.showModal();
    return () => {
      dialog?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);
  return (
    <dialog ref={ref} aria-labelledby="dialog-title" onCancel={(event) => { event.preventDefault(); close(); }}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return;
        const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
          "a[href],button:enabled,input:enabled,select:enabled,textarea:enabled,[tabindex='0']"
        )).filter(el => el.tabIndex >= 0 && el.getClientRects().length);
        const edge = event.shiftKey ? items[0] : items.at(-1);
        if (document.activeElement === edge) {
          event.preventDefault();
          (event.shiftKey ? items.at(-1) : items[0])?.focus();
        }
      }} className="dialog">
      <header className="dialog-heading">
        <h2 id="dialog-title">{title}</h2>
        <Button variant="ghost" size="icon" aria-label="Pencereyi kapat" onClick={close}><X /></Button>
      </header>
      {children}
    </dialog>
  );
}

export function RegionChart({ rows }: { rows: Overview["bolge_ozeti"] }) {
  const [metric, setMetric] = useState<"urun" | "marka">("urun");
  const [region, setRegion] = useState<string | null>(null);
  const max = Math.max(1, ...rows.map((row) => row[metric]));
  const selected = rows.find((row) => row.bolge === region);
  return (
    <>
      <div className="segmented" aria-label="Grafik ölçüsü">
        <button type="button" aria-pressed={metric === "urun"} onClick={() => setMetric("urun")}>Ürün</button>
        <button type="button" aria-pressed={metric === "marka"} onClick={() => setMetric("marka")}>Marka</button>
      </div>
      <ul className="bars" aria-label="Bölgelere göre dağılım">
        {rows.map((row) => <li key={row.bolge}>
          <button type="button" aria-pressed={row.bolge === region} onClick={() => setRegion(row.bolge)}>
            <span>{row.bolge}</span>
            <span className="bar-track"><span style={{ width: `${100 * row[metric] / max}%` }} /></span>
            <strong>{integers.format(row[metric])}</strong>
          </button>
        </li>)}
      </ul>
      {selected && <p className="chart-detail" aria-live="polite">{selected.bolge} · {integers.format(selected.urun)} ürün · {integers.format(selected.marka)} marka · {selected.medyan_fiyat == null ? "Fiyat bilgisi yok" : currency.format(selected.medyan_fiyat)}</p>}
    </>
  );
}

export function ProductTable({ initial, selected, onToggle }: { initial: string; selected?: number[]; onToggle?: (id: number) => void }) {
  const [query, setQuery] = useState(initial);
  const [search, setSearch] = useState(initial);
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; ascending: boolean }>({ key: "ad", ascending: true });
  const [page, setPage] = useState(0);
  const params = new URLSearchParams({ limit: String(pageSize + 1), offset: String(page * pageSize), sirala: sort.key, azalan: String(!sort.ascending) });
  if (search.trim()) params.set("arama", search.trim());
  if (category) params.set("kategori", category);
  const columns = [{ key: "ad", label: "Ürün" }, { key: "marka", label: "Marka" }, { key: "fiyat", label: "Fiyat" }] as const;
  return (
    <>
      <form className="table-filters" onSubmit={(event) => { event.preventDefault(); setSearch(query); setPage(0); }}>
        <input aria-label="Katalogda ara" placeholder="Ürün veya marka ara" maxLength={100} value={query} onChange={(e) => setQuery(e.target.value)} />
        <Button variant="outline" type="submit">Ara</Button>
        <Resource<string[]> path="/urunler/kategoriler">{(categories) => <select aria-label="Kategori filtresi" value={category} onChange={(e) => { setCategory(e.target.value); setPage(0); }}>
          <option value="">Tüm kategoriler</option>
          {categories.map((item) => <option key={item}>{item}</option>)}
        </select>}</Resource>
      </form>
      <Resource<Product[]> path={`/urunler?${params}`}>{(products) => <>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Ürün sonuçları">
        <table>
          <thead><tr>
            {onToggle && <th scope="col">Seç</th>}
            {columns.map(({ key, label }) => <th key={key} scope="col" aria-sort={sort.key === key ? (sort.ascending ? "ascending" : "descending") : "none"}>
              <button onClick={() => { setSort({ key, ascending: sort.key !== key || !sort.ascending }); setPage(0); }}>
                {label}{sort.key === key && (sort.ascending ? <ArrowUp size={13} /> : <ArrowDown size={13} />)}
              </button>
            </th>)}
            <th scope="col">Kategori</th>
          </tr></thead>
          <tbody>{products.slice(0, pageSize).map((product) => (
            <tr key={product.urun_id}>{onToggle && <td><input type="checkbox" aria-label={`Karşılaştırmaya ekle: ${product.ad}`} checked={!!selected?.includes(product.urun_id)}
              disabled={!selected?.includes(product.urun_id) && (selected?.length ?? 0) >= 4} onChange={() => onToggle(product.urun_id)} /></td>}<td><Link className="inline-link" to={`/urun/${product.urun_id}`}>{product.ad}</Link></td><td>{product.marka ?? "—"}</td><td>{product.fiyat == null ? "—" : currency.format(product.fiyat)}</td><td>{product.yaprak_kategori ?? "—"}</td></tr>
          ))}</tbody>
        </table>
      </div>
      {!products.length && <p className="table-empty" role="status">Filtrelerle eşleşen ürün yok.</p>}
      <footer className="table-footer">
        <span>Sayfa {page + 1}</span>
        <div><Button variant="outline" disabled={page === 0} onClick={() => setPage(page - 1)}>Önceki</Button>
          <Button variant="outline" disabled={products.length <= pageSize} onClick={() => setPage(page + 1)}>Sonraki</Button></div>
      </footer>
      </>}</Resource>
    </>
  );
}

export function Notifications({ signOut }: { signOut: () => void }) {
  const [result, setResult] = useState<{ items: AlertEvent[]; error: string } | null>(null);
  const [attempt, retry] = useState(0);
  const signOutRef = useRef(signOut);
  signOutRef.current = signOut;
  useEffect(() => {
    const controller = new AbortController();
    request<AlertEvent[]>("/alarmlar/olaylar", { signal: controller.signal })
      .then((items) => setResult({ items, error: "" }))
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) signOutRef.current();
        else setResult({ items: [], error: errorText(error) });
      });
    return () => controller.abort();
  }, [attempt]);
  if (!result) return <p role="status">Bildirimler yükleniyor…</p>;
  if (result.error) return <div className="stack"><p className="error" role="alert">{result.error}</p><Button variant="outline" onClick={() => { setResult(null); retry(attempt + 1); }}>Yeniden dene</Button></div>;
  if (!result.items.length) return <p className="muted">Fiyat alarmı bildirimi yok.</p>;
  return <ul className="notifications">{result.items.map((item) => <li key={item.id}>
    <strong>{item.ad}</strong><span>{currency.format(item.yeni_fiyat)} · {new Date(item.zaman).toLocaleString("tr-TR")}</span>
    {!item.okundu && <small>Okunmadı</small>}
  </li>)}</ul>;
}

