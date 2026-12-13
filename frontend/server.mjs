import { createServer as createHttpServer } from "node:http";
import { createServer } from "node:https";
import { readFile } from "node:fs/promises";
import { Readable } from "node:stream";
import { pipeline } from "node:stream/promises";
import { sessionGateway } from "./session-gateway.ts";

const publicOrigin = new URL(process.env.DERMAAI_PUBLIC_ORIGIN);
// Yerel geliştirme: yalnız açıkça istenirse ve yalnız döngü (loopback) adresinde düz HTTP. Üretim her zaman HTTPS ister.
const localHttp = process.env.DERMAAI_LOCAL_HTTP === "true" && publicOrigin.protocol === "http:" && ["localhost", "127.0.0.1"].includes(publicOrigin.hostname);
// Ortak ters vekil arkasında: TLS'i vekil sonlandırır, bu süreç yalnız vekille paylaşılan Docker ağında düz HTTP dinler (port yayımlanmaz).
const behindProxy = process.env.DERMAAI_BEHIND_PROXY === "true" && publicOrigin.protocol === "https:";
// Vekil arkasında soket adresi vekilindir; istemci, vekilin yazdığı X-Forwarded-For değerinin son girdisidir.
const clientIp = (req) => (behindProxy && req.headers["x-forwarded-for"]?.split(",").at(-1).trim()) || req.socket.remoteAddress;
if ((publicOrigin.protocol !== "https:" && !localHttp) || publicOrigin.href !== publicOrigin.origin + "/") {
  throw new Error("DERMAAI_PUBLIC_ORIGIN must be an HTTPS origin");
}
const mode = process.env.DERMAAI_FRONTEND_ENV;
if (!["demo", "gercek"].includes(mode)) throw new Error("Set DERMAAI_FRONTEND_ENV explicitly");
const target = new URL("http://api:8000");
const gateway = sessionGateway(mode, target, [publicOrigin.origin], clientIp);
const dist = new URL("./dist/", import.meta.url);

async function deliver(req, res) {
  if (req.url.startsWith("/api/")) {
    const headers = { "X-Forwarded-For": clientIp(req) };
    const auth = gateway.authorization(req);
    if (auth) headers.Authorization = auth;
    if (req.headers["content-type"]) headers["Content-Type"] = req.headers["content-type"];
    const chunks = [];
    let size = 0;
    const limit = req.url.split("?")[0] === "/api/veri/aktarim" ? 5 * 1024 * 1024 : 128 * 1024;
    for await (const part of req) {
      size += part.length;
      if (size > limit) { res.writeHead(413).end(); return; }
      chunks.push(part);
    }
    const upstream = await fetch(new URL(req.url.slice(4), target), {
      method: req.method, headers, body: size ? Buffer.concat(chunks) : undefined,
      redirect: "error", signal: AbortSignal.timeout(60000),
    });
    for (const key of ["content-type", "content-disposition", "retry-after", "x-request-id"]) {
      if (upstream.headers.has(key)) res.setHeader(key, upstream.headers.get(key));
    }
    res.writeHead(upstream.status);
    if (upstream.body) await pipeline(Readable.fromWeb(upstream.body), res);
    else res.end();
    return;
  }
  if (!["GET", "HEAD"].includes(req.method)) { res.writeHead(405).end(); return; }
  const path = new URL(req.url, publicOrigin).pathname;
  const asset = /^\/assets\/[\w.-]+\.(js|css)$/.exec(path);
  if (!asset && !/^\/[a-zA-Z0-9_/-]*$/.test(path)) { res.writeHead(404).end(); return; }
  let bytes;
  try { bytes = await readFile(new URL(asset ? path.slice(1) : "index.html", dist)); }
  catch (err) { if (err.code !== "ENOENT") throw err; res.writeHead(404).end(); return; }
  res.setHeader("Content-Type", asset ? (asset[1] === "js" ? "text/javascript" : "text/css") : "text/html; charset=utf-8");
  res.setHeader("Cache-Control", asset ? "public, max-age=31536000, immutable" : "no-cache");
  res.end(req.method === "HEAD" ? undefined : bytes);
}

const handler = (req, res) => {
  const failed = () => { if (!res.headersSent) res.writeHead(502); res.end(); };
  if (req.headers.host !== publicOrigin.host) { res.writeHead(421).end(); return; }
  if (!localHttp) res.setHeader("Strict-Transport-Security", "max-age=31536000");
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("Referrer-Policy", "no-referrer");
  res.setHeader("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'");
  try { gateway.handle(req, res, () => { void deliver(req, res).catch(failed); }); }
  catch { failed(); }
};
const limits = { requestTimeout: 30000, headersTimeout: 10000 };
const server = localHttp || behindProxy ? createHttpServer(limits, handler) : createServer({
  key: await readFile("/run/tls/key.pem"), cert: await readFile("/run/tls/cert.pem"), minVersion: "TLSv1.2", ...limits,
}, handler);
server.listen(8443, "0.0.0.0");
