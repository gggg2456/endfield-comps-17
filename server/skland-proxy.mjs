#!/usr/bin/env node
// 森空岛扫码/凭证同步后端（Node 入口）：复用 server/skland-core.mjs（skland-kit@0.3.5 真实设备 dId/签名）。
// 启动：npm install && npm run skland-proxy / node server/skland-proxy.mjs（默认 0.0.0.0:PORT||8787）
// Render / 本地 / Vercel 兼容；EdgeOne 入口见 node-functions/[[default]].js。
import http from "node:http";
import { createSklandCore } from "./skland-core.mjs";

const PORT = Number(process.env.PORT || 8787);
const HOST = process.env.HOST || "0.0.0.0";
const core = createSklandCore({ rejectQrOnVercel: !!process.env.VERCEL });
const MAX_BODY = 65536;

function readBody(req) {
  return new Promise((resolve) => {
    let n = 0; const chunks = [];
    req.on("data", (c) => { n += c.length; if (n > MAX_BODY) { req.destroy(); resolve(null); } else chunks.push(c); });
    req.on("end", () => { resolve(Buffer.concat(chunks).toString("utf8")); });
    req.on("error", () => resolve(""));
  });
}
async function toRequest(req) {
  const headers = new Headers();
  for (const [k, v] of Object.entries(req.headers || {})) {
    if (v === undefined) continue;
    if (Array.isArray(v)) v.forEach((x) => headers.append(k, x)); else headers.set(k, String(v));
  }
  // 本地直连时无反向代理头，用 socket 地址参与 IP 限流（不写日志）
  if (!headers.get("x-forwarded-for")) {
    const ip = req.socket?.remoteAddress || "";
    if (ip) headers.set("x-forwarded-for", ip);
  }
  const method = req.method || "GET";
  let body;
  if (method !== "GET" && method !== "HEAD") {
    const text = await readBody(req);
    if (text === null) return null;
    body = text;
  }
  return new Request(new URL(req.url || "/", "http://localhost").toString(), { method, headers, body });
}
async function writeResponse(res, response) {
  const headers = {};
  response.headers.forEach((v, k) => { headers[k] = v; });
  res.writeHead(response.status, headers);
  res.end(Buffer.from(await response.arrayBuffer()));
}
function createNodeHandler() {
  return async (req, res) => {
    try {
      const request = await toRequest(req);
      const response = request
        ? await core.handleWeb(request)
        : new Response(JSON.stringify({ error: "请求体过大或格式错误" }), { status: 400, headers: { "Content-Type": "application/json; charset=utf-8" } });
      await writeResponse(res, response);
    } catch (e) {
      if (!res.headersSent) { res.writeHead(502, { "Content-Type": "application/json; charset=utf-8" }); res.end(JSON.stringify({ error: "代理暂时不可用" })); }
    }
  };
}
export default async function vercelHandler(req, res) {
  const h = createNodeHandler();
  await h(req, res);
}
if (!process.env.VERCEL) {
  const server = http.createServer(createNodeHandler());
  server.listen(PORT, HOST, () => console.log("[skland-proxy] listening http://" + HOST + ":" + PORT));
}
