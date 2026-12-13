export type Mode = "gercek" | "demo";
export type Profile = {
  id: number;
  ekip_daveti?: boolean;
  haftalik_rapor?: boolean;
  satici_verisi_var?: boolean;
  platform_yonetimi?: boolean;
  mfa_etkin?: boolean;
  eposta: string;
  ad_soyad: string | null;
  rol: string;
  organizasyon: { id: number; ad: string; etkin_plan?: string | null; etkin_plan_adi: string | null; abonelik_durumu: string };
};
export type Product = {
  urun_id: number;
  ad: string;
  marka: string | null;
  yaprak_kategori: string | null;
  bolge: string | null;
  fiyat: number | null;
};
export type Overview = {
  urun: number;
  marka: number;
  alt_kategori: number;
  medyan_fiyat: number | null;
  bolge_ozeti: { bolge: string; urun: number; marka: number; medyan_fiyat: number | null }[];
};
export type Source = { kaynak: string; kaynak_adi: string | null; tarih: string | null } | null;
export type AlertEvent = { id: number; ad: string; zaman: string; yeni_fiyat: number; okundu: boolean };

export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly mfaRequired = false) {
    super(message);
  }
}

export function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : "API’ye bağlanılamadı. Biraz sonra yeniden deneyin.";
}

let refreshing: Promise<boolean> | undefined;
async function refreshSession() {
  const attempt = async () => {
    if ((await fetch("/api/ben", { cache: "no-store" })).ok) return true;
    return (await fetch("/api/session/yenile", { method: "POST", cache: "no-store" })).ok;
  };
  const serialized = async () => await (navigator.locks ? navigator.locks.request("dermaai-refresh", attempt) : attempt());
  refreshing ??= serialized()
    .catch(() => false).finally(() => { refreshing = undefined; });
  return refreshing;
}

async function responseFor(path: string, options: RequestInit = {}) {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const send = () => fetch(`/api${path}`, { ...options, headers, cache: "no-store" });
  let response = await send();
  if (response.status === 401 && path !== "/auth/giris" && path !== "/auth/kayit" && !options.signal?.aborted && await refreshSession()) {
    response = await send();
  }
  if (!response.ok) {
    if (response.status === 401 && path !== "/ben" && path !== "/auth/giris") {
      window.dispatchEvent(new Event("dermaai-session-expired"));
    }
    const body: { detail?: unknown; mfa_gerekli?: unknown } = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof body.detail === "string" ? body.detail : `API isteği başarısız (${response.status}).`, body.mfa_gerekli === true);
  }
  return response;
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  return (await responseFor(path, options)).json() as Promise<T>;
}

export async function downloadReport(format: "pdf" | "xlsx", weekly = false) {
  await download(`/rapor?bicim=${format}${weekly ? "&donem=haftalik" : ""}`, `dermaai_${weekly ? "haftalik_" : ""}rapor.${format}`);
}

export async function downloadWeeklyReport(week: string) {
  await download(`/rapor/haftalik/${encodeURIComponent(week)}`, `dermaai-${week}.xlsx`);
}

async function download(path: string, filename: string) {
  const response = await responseFor(path);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
