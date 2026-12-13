import { sessionGateway } from "./session-gateway";
import tailwindcss from "@tailwindcss/vite";
import { readFileSync } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import { defineConfig, type Plugin } from "vite";

const mode = process.env.DERMAAI_FRONTEND_ENV === "demo" ? "demo" : "gercek";
const certFile = process.env.DERMAAI_LOCAL_TLS_CERT;
const keyFile = process.env.DERMAAI_LOCAL_TLS_KEY;
if (Boolean(certFile) !== Boolean(keyFile) || (certFile && mode !== "demo")) throw new Error("Local TLS requires demo and both PEM files.");
const https = certFile && keyFile ? { cert: readFileSync(certFile), key: readFileSync(keyFile) } : undefined;
const port = Number(process.env.DERMAAI_FRONTEND_PORT ?? (https ? 5184 : mode === "demo" ? 5174 : 5173));
if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("Invalid local frontend port.");
const target = new URL(process.env.DERMAAI_FRONTEND_API ?? (mode === "demo" ? "http://127.0.0.1:18002" : "http://127.0.0.1:8000"));
if (target.protocol !== "http:" || target.hostname !== "127.0.0.1" || target.pathname !== "/" || target.search || target.hash || target.username || target.password ||
    (mode === "demo" && target.port === "8000") || (mode === "gercek" && target.port === "18002")) {
  throw new Error("DermaAI frontend API hedefi doğru ortamdaki ayrı bir loopback adresi olmalı.");
}

const scheme = https ? "https" : "http";
const gateway = sessionGateway(mode, target, ["localhost", "127.0.0.1"].map(host => `${scheme}://${host}:${port}`));
const sessionPlugin: Plugin = {
  name: "dermaai-local-session",
  configureServer(server) { server.middlewares.use(gateway.handle); },
  configurePreviewServer(server) { server.middlewares.use(gateway.handle); },
};

const local = {
  host: "127.0.0.1",
  port,
  strictPort: true,
  https,
  proxy: {
    "^/api(?:/|\\?|$)": {
      target: target.origin,
      rewrite: (path: string) => path.replace(/^\/api(?=\/|\?|$)/, ""),
      configure: (proxy: { on: (event: "proxyReq", listener: (outgoing: import("node:http").ClientRequest, incoming: IncomingMessage) => void) => void }) => {
        proxy.on("proxyReq", (outgoing, incoming) => {
          const auth = gateway.authorization(incoming);
          outgoing.removeHeader("cookie");
          outgoing.removeHeader("authorization");
          for (const header of ["forwarded", "x-forwarded-for", "x-real-ip"]) outgoing.removeHeader(header);
          if (auth) outgoing.setHeader("Authorization", auth);
        });
      },
    },
  },
};

export default defineConfig({
  plugins: [sessionPlugin, tailwindcss()],
  server: local,
  preview: local,
  esbuild: { jsx: "automatic" },
});
