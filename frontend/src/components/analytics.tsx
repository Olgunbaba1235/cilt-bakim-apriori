import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
const DeferredChart = lazy(() => import("./charts"));
import { ApiError, errorText, request } from "../api";
import { Button } from "./ui/button";

export type Row = Record<string, unknown>;
export type Column = readonly [key: string, label: string];
const fmt = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 });


export const rows = (value: unknown): Row[] => Array.isArray(value) ? value : [];
export const record = (value: unknown): Row => value && typeof value === "object" && !Array.isArray(value) ? value as Row : {};
export function display(value: unknown): string {
  if (value == null) return "—";
  if (typeof value === "number") return fmt.format(value);
  if (typeof value === "boolean") return value ? "Evet" : "Hayır";
  if (Array.isArray(value)) return value.map(display).join(", ") || "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function Panel({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return <section className="panel module-panel"><div className="panel-heading"><div><h2>{title}</h2>{note && <p>{note}</p>}</div></div>{children}</section>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="table-empty" role="status">{children}</p>;
}

export function useData<T>(path: string | null) {
  const [attempt, retry] = useState(0);
  const [state, setState] = useState<{ path: string; attempt: number; data?: T; error?: string; empty?: string }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    request<T>(path, { signal: controller.signal }).then((data) => {
      if (!controller.signal.aborted) setState({ path, attempt, data });
    }).catch((error) => {
      if (controller.signal.aborted) return;
      if (error instanceof ApiError && error.status === 404) setState({ path, attempt, empty: error.message });
      else setState({ path, attempt, error: errorText(error) });
    });
    return () => controller.abort();
  }, [path, attempt]);
  const active = state?.path === path && state.attempt === attempt ? state : undefined;
  return { ...active, loading: !!path && !active, reload: () => retry((value) => value + 1) };
}

export function Resource<T>({ path, children, empty }: { path: string; children: (value: T, reload: () => void) => ReactNode; empty?: ReactNode }) {
  const result = useData<T>(path);
  if (result.loading) return <div className="panel" role="status"><span className="sr-only">Veri yükleniyor.</span><div className="skeleton chart-skeleton" /></div>;
  if (result.error) return <div className="error retry" role="alert"><span>{result.error}</span><Button variant="outline" onClick={result.reload}>Yeniden dene</Button></div>;
  if (result.empty) return empty ?? <Empty>{result.empty}</Empty>;
  return result.data === undefined ? null : children(result.data, result.reload);
}

/** CSV hücresi: tırnaklanır; formül enjeksiyonuna karşı = + - @ ile başlayan metnin başına ' eklenir (sayılar olduğu gibi kalır). */
function csvCell(value: unknown): string {
  const text = typeof value === "number" ? String(value) : display(value);
  const safe = typeof value !== "number" && /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
  return `"${safe.replace(/"/g, '""')}"`;
}

function downloadCsv(name: string, columns: readonly Column[], data: Row[]) {
  const body = [columns.map(([, label]) => csvCell(label)).join(","), ...data.map((row) => columns.map(([key]) => csvCell(row[key])).join(","))].join("\r\n");
  const url = URL.createObjectURL(new Blob(["\ufeff", body], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url; link.download = name.endsWith(".csv") ? name : `${name}.csv`; link.click();
  URL.revokeObjectURL(url);
}

export function DataTable({ data, columns, empty = "Gösterilecek kayıt yok.", action, csvName }: { data: Row[]; columns: readonly Column[]; empty?: string; action?: (row: Row) => ReactNode; csvName?: string }) {
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<{ key: string; ascending: boolean }>();
  const [page, setPage] = useState(0);
  const query = search.trim().toLocaleLowerCase("tr");
  const filtered = data.filter((row) => columns.some(([key]) => display(row[key]).toLocaleLowerCase("tr").includes(query)));
  if (sort) filtered.sort((a, b) => {
    const left = a[sort.key], right = b[sort.key];
    const order = typeof left === "number" && typeof right === "number" ? left - right : display(left).localeCompare(display(right), "tr");
    return sort.ascending ? order : -order;
  });
  const pages = Math.max(1, Math.ceil(filtered.length / 10));
  const index = Math.min(page, pages - 1);
  if (!data.length) return <Empty>{empty}</Empty>;
  return <>
    <div className="table-filters"><input aria-label="Tabloda ara" placeholder="Tabloda ara" value={search} onChange={(e) => { setSearch(e.target.value); setPage(0); }} /></div>
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Veri tablosu">
      <table><thead><tr>{columns.map(([key, label]) => <th key={key} scope="col" aria-sort={sort?.key === key ? sort.ascending ? "ascending" : "descending" : "none"}>
        <button onClick={() => { setSort({ key, ascending: sort?.key !== key || !sort.ascending }); setPage(0); }}>{label}</button>
      </th>)}{action && <th scope="col">İşlem</th>}</tr></thead><tbody>
        {filtered.slice(index * 10, (index + 1) * 10).map((row, number) => <tr key={index * 10 + number}>{columns.map(([key]) => <td key={key}>{display(row[key])}</td>)}{action && <td>{action(row)}</td>}</tr>)}
      </tbody></table>
    </div>
    {!filtered.length && <Empty>Aramayla eşleşen kayıt yok.</Empty>}
    <footer className="table-footer"><span>{fmt.format(filtered.length)} kayıt · {index + 1}/{pages}</span><div>
      {csvName && <Button variant="outline" onClick={() => downloadCsv(csvName, columns, filtered)}>CSV indir</Button>}
      <Button variant="outline" disabled={index === 0} onClick={() => setPage(index - 1)}>Önceki</Button>
      <Button variant="outline" disabled={index + 1 >= pages} onClick={() => setPage(index + 1)}>Sonraki</Button>
    </div></footer>
  </>;
}

export function Metrics({ values }: { values: readonly (readonly [string, unknown])[] }) {
  return <div className="metric-grid">{values.map(([label, value]) => <article className="panel metric" key={label}><div>{label}</div><strong>{display(value)}</strong></article>)}</div>;
}

export type Point = { name: string; value: number | null; second?: number; label?: string };
export function points(data: Row[], name: string, value: string, secondary?: string): Point[] {
  return data.flatMap((row) => typeof row[value] === "number" && Number.isFinite(row[value]) ? [{
    name: display(row[name]), value: row[value], second: secondary && typeof row[secondary] === "number" ? row[secondary] : undefined,
  }] : []);
}

export function Chart(props: { kind: "bar" | "line" | "donut" | "scatter"; data: Point[]; label: string; secondary?: string }) {
  return <Suspense fallback={<div className="skeleton chart-skeleton" role="status"><span className="sr-only">Grafik yükleniyor.</span></div>}><DeferredChart {...props} /></Suspense>;
}

export type HeatCell = { row: string; column: string; value: number | null };
/** Erişilebilir ısı haritası: renk yalnız destekleyicidir, her hücre değeri metin olarak da yazar. */
export function Heatmap({ cells, label, unit = "%", signed = false, digits = 1 }: { cells: HeatCell[]; label: string; unit?: string; signed?: boolean; digits?: number }) {
  const valid = cells.filter((c) => c.value !== null && Number.isFinite(c.value));
  if (!valid.length) return <Empty>Isı haritası için yeterli veri yok.</Empty>;
  const rowNames = [...new Set(cells.map((c) => c.row))], columnNames = [...new Set(cells.map((c) => c.column))];
  const max = (signed ? Math.max(...valid.map((c) => Math.abs(Number(c.value)))) : Math.max(...valid.map((c) => Number(c.value)))) || 1;
  const lookup = new Map(cells.map((c) => [`${c.row}\u0000${c.column}`, c.value]));
  return <div className="heatmap-scroll" tabIndex={0} role="region" aria-label={`${label} (kaydırılabilir)`}><table className="heatmap" aria-label={label}>
    <thead><tr><th scope="col" /><>{columnNames.map((c) => <th key={c} scope="col">{c}</th>)}</></tr></thead>
    <tbody>{rowNames.map((r) => <tr key={r}><th scope="row">{r}</th>{columnNames.map((c) => {
      const v = lookup.get(`${r}\u0000${c}`) ?? null;
      return <td key={c} style={v === null ? undefined : { background: `color-mix(in srgb, var(--accent) ${Math.round((Math.abs(Number(v)) / max) * 70)}%, transparent)` }}>{v === null ? "–" : `${display(Math.round(Number(v) * 10 ** digits) / 10 ** digits)}${unit}`}</td>;
    })}</tr>)}</tbody></table></div>;
}
