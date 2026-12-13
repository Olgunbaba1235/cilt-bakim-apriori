import type { IncomingMessage, ServerResponse } from "node:http";

export function sessionGateway(mode: "demo" | "gercek", target: URL, origins: string[],
                               clientIp: (req: IncomingMessage) => string = (req) => req.socket.remoteAddress ?? "") {
  const cookieName = `dermaai_${mode}_session`;
  const refreshName = `dermaai_${mode}_refresh`;
  const cookieFlags = "Path=/api; HttpOnly; Secure; SameSite=Strict";
  const refreshFlags = cookieFlags.replace("Path=/api", "Path=/api/session");
  const cookie = (req: IncomingMessage, name: string) => req.headers.cookie?.split(/;\s*/).find((item) => item.startsWith(`${name}=`))?.slice(name.length + 1);
  const validToken = (value: unknown): value is string => typeof value === "string" && /^[\w.-]{1,2048}$/.test(value);
  const allowedWrites = new Set(["/auth/giris", "/auth/kayit", "/session/cikis", "/session/yenile", "/abonelik/talep", "/abonelik/iptal", "/takip", "/alarmlar",
    "/veri/aktarim", "/auth/mfa/kurulum", "/auth/mfa/etkinlestir", "/auth/mfa/kurtarma-kodlari", "/hesap/silme-talebi",
    "/auth/davet-kabul", "/kullanicilar/davet", "/destek", "/rapor/haftalik", "/satis/maliyet", "/satis/harcama", "/satis/aktar", "/satis/aksiyon-karar", "/satis/aksiyon-sonuc", "/satici/baglanti", "/satici/test", "/satici/senkron", "/satici/hakedis-mutabakat", "/satis/eslesme-guncelle", "/analiz/karlilik", "/analiz/yorum-sikayet", "/analiz/lansman"]);
  const scoped = /^\/(?:analiz\/|fiyat\/|urunler(?:\/(?:kategoriler|karsilastir|\d+\/detay))?$|veri\/kaynak$|veri-durumu$|pazar\/(?:kategori-agaci|kategori-detay|veri-kalitesi)$|rapor$|taramalar(?:\/\d+)?$)/;

  function json(res: ServerResponse, status: number, body: unknown) {
    res.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
    res.end(JSON.stringify(body));
  }

  async function login(req: IncomingMessage, res: ServerResponse) {
    const chunks: Buffer[] = [];
    let size = 0;
    for await (const chunk of req) {
      const bytes = Buffer.from(chunk);
      size += bytes.length;
      if (size > 8192) { json(res, 413, { detail: "Giriş isteği çok büyük." }); return; }
      chunks.push(bytes);
    }
    const upstream = await authPost(req, "/auth/giris", Buffer.concat(chunks));
    const body = await upstream.json();
    if (!upstream.ok) { json(res, upstream.status, body); return; }
    tokenCookies(res, body);
  }

  function authPost(req: IncomingMessage, path: string, body?: BodyInit, access?: string) {
    return fetch(new URL(path, target), { method: "POST", body, redirect: "error", signal: AbortSignal.timeout(12_000),
      headers: { "X-Forwarded-For": clientIp(req), ...(body ? { "Content-Type": "application/json" } : {}), ...(access ? { Authorization: `Bearer ${access}` } : {}) } });
  }

  function tokenCookies(res: ServerResponse, body: { access_token?: unknown; refresh_token?: unknown; rol?: unknown }) {
    if (!validToken(body.access_token)) {
      json(res, 502, { detail: "API geçerli bir oturum oluşturamadı." }); return;
    }
    res.setHeader("Set-Cookie", [`${cookieName}=${body.access_token}; ${cookieFlags}`,
      validToken(body.refresh_token) ? `${refreshName}=${body.refresh_token}; ${refreshFlags}` : `${refreshName}=; ${refreshFlags}; Max-Age=0`]);
    json(res, 200, { rol: body.rol });
  }

  async function sessionAction(req: IncomingMessage, res: ServerResponse, action: "yenile" | "cikis") {
    const refresh = cookie(req, refreshName);
    const access = cookie(req, cookieName);
    if (action === "yenile") {
      if (!validToken(refresh)) { json(res, 401, { detail: "Oturum yenilenemedi." }); return; }
      const response = await authPost(req, "/auth/yenile", JSON.stringify({ refresh_token: refresh }));
      if (!response.ok) { json(res, response.status, { detail: "Oturum yenilenemedi." }); return; }
      tokenCookies(res, await response.json());
      return;
    }
    let response = validToken(access) ? await authPost(req, "/auth/cikis", undefined, access) : undefined;
    if ((!response || response.status === 401) && validToken(refresh)) {
      const renewed = await authPost(req, "/auth/yenile", JSON.stringify({ refresh_token: refresh }));
      if (renewed.ok) {
        const body = await renewed.json();
        if (!validToken(body.access_token)) throw new Error("Geçersiz oturum yanıtı");
        response = await authPost(req, "/auth/cikis", undefined, body.access_token);
      } else if (![401, 404].includes(renewed.status)) {
        json(res, renewed.status, { detail: "Oturum iptal edilemedi." }); return;
      }
    }
    if (response && !response.ok && ![401, 404].includes(response.status)) {
      json(res, response.status, { detail: "Oturum iptal edilemedi." }); return;
    }
    res.setHeader("Set-Cookie", [`${cookieName}=; ${cookieFlags}; Max-Age=0`, `${refreshName}=; ${refreshFlags}; Max-Age=0`]);
    json(res, 200, { ok: true });
  }

  function handle(req: IncomingMessage, res: ServerResponse, next: () => void) {
    if (!/^\/api(?:\/|\?|$)/.test(req.url ?? "")) { next(); return; }
    const url = new URL(req.url!, "http://127.0.0.1");
    if (!/^\/api(?:\/[a-zA-Z0-9_-]+)+$/.test(url.pathname)) {
      json(res, 404, { detail: "API yolu bulunamadı." }); return;
    }
    const path = url.pathname.slice(4);
    res.setHeader("Cache-Control", "no-store");
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("X-Frame-Options", "DENY");
    const readOnly = req.method === "GET" || req.method === "HEAD";
    if (!readOnly) {
      const authority = req.headers.host ?? req.headers[":authority"];
      const origin = req.headers.origin;
      const sameOrigin = !!origin && origins.includes(origin) && new URL(origin).host === authority;
      const allowedMethod = (req.method === "POST" && (allowedWrites.has(path) || /^\/yonetim\/kuruluslar\/\d+\/destek\/\d+\/kapat$/.test(path))) ||
        (req.method === "POST" && /^\/satis\/eslesme\/\d+$/.test(path)) ||
        (req.method === "DELETE" && (path === "/satici/baglanti" || /^\/(takip|alarmlar)\/\d+$/.test(path) || /^\/auth\/oturumlar\/[0-9a-f]{32}$/.test(path)));
      if (!sameOrigin || !allowedMethod) {
        json(res, 403, { detail: "Bu işlem bu arayüzden izinli değil." }); return;
      }
    }
    if (path === "/session/ortam" && readOnly) { json(res, 200, { mode }); return; }
    if (path === "/auth/giris" && req.method === "POST") {
      void login(req, res).catch(() => json(res, 502, { detail: "Kimlik doğrulama API’sine ulaşılamadı." }));
      return;
    }
    if ((path === "/session/cikis" || path === "/session/yenile") && req.method === "POST") {
      void sessionAction(req, res, path === "/session/cikis" ? "cikis" : "yenile")
        .catch(() => json(res, 502, { detail: "Oturum servisine ulaşılamadı." }));
      return;
    }
    if (mode === "demo" && (/^\/(?:satis|satici)(?:\/|$)/.test(path) || path === "/abonelik/talep")) {
      json(res, 403, { detail: "Bu işlem gerçek veri ortamında kullanılabilir." }); return;
    }
    if (mode === "demo" && path === "/veri/aktarim" && req.method === "POST" &&
        url.searchParams.getAll("islem").some((value) => value !== "incele")) {
      json(res, 403, { detail: "Demo ortamında yalnız dosya önizlemesi yapılabilir." }); return;
    }
    if (path === "/analiz/danisman" && url.searchParams.getAll("llm").some((value) => !["false", "0"].includes(value))) {
      json(res, 403, { detail: "Bu arayüzde yalnız kural tabanlı danışman kullanılabilir." }); return;
    }
    if (scoped.test(path)) {
      if (url.searchParams.getAll("mod").some((value) => value !== mode)) {
        json(res, 403, { detail: "Veri modu bu ortamla eşleşmiyor." }); return;
      }
      url.searchParams.set("mod", mode);
    }
    req.url = url.pathname + url.search;
    next();

  }
  function authorization(req: IncomingMessage) {
    const jwt = cookie(req, cookieName);
    return validToken(jwt) ? `Bearer ${jwt}` : undefined;
  }
  return { handle, authorization };
}
