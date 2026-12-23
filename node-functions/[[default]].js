// 腾讯云 EdgeOne Pages Node Functions 入口（[[default]].js 捕获全部 /api/* 路径）
// 保留 server/skland-proxy.mjs 作为 Render/本地常驻 Node 入口；本文件在 EdgeOne 下提供同等协议 +
// 多用户会话隔离（X-Session-Id）、IP+Session 限流、严格 CORS；token/cred/scanCode 仅存服务端内存且不下发前端。
import express from "express";
import { createClient, STORAGE_CREDENTIAL_KEY, STORAGE_OAUTH_TOKEN_KEY } from "skland-kit";

const ALLOWED_ORIGINS = new Set(["https://gggg2456.github.io"]);
const ALLOW_LOCAL_RE = /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/;
const TTL = 10 * 60 * 1000;
const sessions = new Map(); // key: sid|sessionId -> { client, created }
const scans = new Map();    // key: sid|ticket -> { client, created, scanCode }
const rateBuckets = new Map();
const rid = () => (globalThis.crypto?.randomUUID ? crypto.randomUUID().replace(/-/g, "") : Math.random().toString(36).slice(2) + Date.now().toString(36));

function cors(origin) {
  const ok = !!origin && (ALLOWED_ORIGINS.has(origin) || ALLOW_LOCAL_RE.test(origin));
  return {
    "Access-Control-Allow-Origin": ok ? origin : "",
    "Access-Control-Allow-Headers": "Content-Type, Accept, X-Session-Id",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Max-Age": "600",
    "Cache-Control": "no-store",
    Vary: "Origin",
  };
}
function send(res, status, obj, origin, extra) {
  const raw = JSON.stringify(obj);
  const headers = { "Content-Type": "application/json; charset=utf-8", "Content-Length": Buffer.byteLength(raw), ...cors(origin), ...(extra || {}) };
  if (typeof res.writeHead === "function") { res.writeHead(status, headers); res.end(raw); return; }
  if (typeof res.status === "function") { res.status(status); for (const [k, v] of Object.entries(headers)) { if (v) res.setHeader?.(k, v); } res.end(raw); return; }
  if (typeof res.setHeader === "function") { for (const [k, v] of Object.entries(headers)) { if (v) res.setHeader(k, v); } }
  res.statusCode = status; res.end(raw);
}
async function readBody(req) {
  if (req && typeof req.body === "object" && req.body !== null) return req.body;
  if (typeof req.body === "string" && req.body.trim()) { try { return JSON.parse(req.body); } catch { return null; } }
  return new Promise((resolve) => {
    let n = 0; const chunks = [];
    if (!req || typeof req.on !== "function") { resolve({}); return; }
    req.on("data", (c) => { n += c.length; if (n > 65536) { req.destroy(); resolve(null); } else chunks.push(c); });
    req.on("end", () => { try { resolve(JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}")); } catch { resolve(null); } });
    req.on("error", () => resolve(null));
  });
}
function purge() {
  const now = Date.now();
  for (const [k, v] of sessions) if (now - v.created > TTL) sessions.delete(k);
  for (const [k, v] of scans) if (now - v.created > TTL) scans.delete(k);
  for (const [k, v] of rateBuckets) if (now - v.start > 120000) rateBuckets.delete(k);
}
function getSid(req) {
  const raw = req?.headers?.["x-session-id"] ?? req?.headers?.get?.("x-session-id") ?? "";
  const v = String(Array.isArray(raw) ? raw[0] : raw || "").trim();
  return /^[A-Za-z0-9_-]{8,128}$/.test(v) ? v : "";
}
function clientIp(req) {
  const xff = String(req?.headers?.["x-forwarded-for"] ?? req?.headers?.get?.("x-forwarded-for") ?? "").split(",")[0].trim();
  return xff || req?.socket?.remoteAddress || req?.connection?.remoteAddress || "unknown";
}
function allowRate(req, sid, limit) {
  const key = clientIp(req) + "|" + sid;
  const now = Date.now();
  let b = rateBuckets.get(key);
  if (!b || now - b.start > 60000) { b = { start: now, count: 0 }; rateBuckets.set(key, b); }
  b.count++;
  return b.count <= (limit || 90);
}
function originOk(origin) { return !origin || ALLOWED_ORIGINS.has(origin) || ALLOW_LOCAL_RE.test(origin); }

function pick(obj, keys) {
  if (!obj || typeof obj !== "object") return undefined;
  for (const k of keys) if (obj[k] !== undefined && obj[k] !== null && obj[k] !== "") return obj[k];
  for (const v of Object.values(obj)) if (v && typeof v === "object") { const r = pick(v, keys); if (r !== undefined) return r; }
  return undefined;
}
function endfieldRoles(binding) {
  // skland-kit player.getBinding() 返回 data；兼容 list/bindingList/roles 结构
  const list = pick(binding, ["list", "bindingList", "items"]);
  const arr = Array.isArray(list) ? list : (Array.isArray(binding?.list) ? binding.list : []);
  for (const it of arr) {
    if (!it || typeof it !== "object") continue;
    if (!JSON.stringify(it).toLowerCase().includes("endfield")) continue;
    const roles = it.roles || it.bindingList || it.list || it.items || [];
    if (Array.isArray(roles) && roles.length) {
      return roles.filter(r => r && r.roleId).map(r => ({ roleId: String(r.roleId), serverId: String(r.serverId || r.channelMasterId || ""), name: r.nickname || r.roleName || r.name || "", serverName: r.serverName || r.server || "", level: r.level }));
    }
    if (it.roleId) return [{ roleId: String(it.roleId), serverId: String(it.serverId || it.channelMasterId || ""), name: it.nickname || it.roleName || it.name || "", serverName: it.serverName || it.server || "", level: it.level }];
  }
  const found = [];
  const walk = (x) => {
    if (!x || typeof x !== "object") return;
    if (Array.isArray(x)) { x.forEach(walk); return; }
    if (x.roleId && (x.serverId || x.channelMasterId)) {
      const r = { roleId: String(x.roleId), serverId: String(x.serverId || x.channelMasterId), name: x.nickname || x.roleName || x.name || "", serverName: x.serverName || x.server || "", level: x.level };
      if (!found.some(f => f.roleId === r.roleId)) found.push(r);
    }
    Object.values(x).forEach(v => { if (v && typeof v === "object") walk(v); });
  };
  walk(binding); return found;
}
function normalizeDetail(details) {
  const envelope = details && typeof details === "object" ? details : {};
  const data = envelope.data && typeof envelope.data === "object" ? envelope.data : envelope;
  const detail = data.detail && typeof data.detail === "object" ? data.detail : data;
  const base = detail.base || {};
  const chars = Array.isArray(detail.chars) ? detail.chars : [];
  const characters = [];
  const operatorDetails = [];
  const weapons = [];
  for (const raw of chars) {
    const charData = raw.charData || {};
    const name = String(charData.name || raw.name || "").trim();
    if (!name) continue;
    characters.push(name);
    const nodes = Array.isArray(raw.talent?.latestSpaceshipSkillNodes) ? raw.talent.latestSpaceshipSkillNodes : [];
    operatorDetails.push({ name, level: raw.level, elite: raw.evolvePhase, latestSpaceshipSkillNodes: nodes });
  }
  // 武器：森空岛卡片可能包含武器列表，保留可识别名称；没有则空数组
  const wlist = pick(detail, ["weapons", "weaponList", "equipments"]) || [];
  if (Array.isArray(wlist)) for (const w of wlist) {
    const nm = typeof w === "string" ? w : (w && (w.name || w.weaponName || w.cnName));
    if (nm && !weapons.includes(String(nm))) weapons.push(String(nm));
  }
  const fields = {};
  for (const src of [base, detail]) for (const [k, v] of Object.entries(src || {})) {
    if (/cred|token|secret|cookie|auth/i.test(k)) continue;
    if (v !== null && typeof v !== "object") fields[k] = fields[k] ?? v;
  }
  const account = {
    nickname: base.name || base.nickname || undefined,
    uid: base.roleId ? String(base.roleId) : undefined,
    server: base.serverName || base.server || undefined,
    level: base.level !== undefined ? base.level : undefined,
  };
  for (const k of Object.keys(account)) if (account[k] === undefined || account[k] === "") delete account[k];
  // 设施等级（spaceShip.rooms: {type, level}）
  const roomType = { 1: "control", 2: "manufacture1", 3: "manufacture2", 4: "grow", 5: "guest" };
  const roomIdx = { 2: 0, 3: 0 };
  const facilityLevels = {};
  const rooms = detail.spaceShip?.rooms || detail.spaceShip?.spaceShip?.rooms || [];
  if (Array.isArray(rooms)) for (const r of rooms) {
    const type = Number(r.type); if (!type) continue;
    let key = roomType[type] || ("type" + type);
    if (type === 2 || type === 3) { const i = roomIdx[type]++; key = type === 2 ? "mfg" + (i + 1) : "manufacture" + (i + 1); }
    if (facilityLevels[key] === undefined && r.level !== undefined) facilityLevels[key] = r.level;
    if (type === 1) facilityLevels.control = r.level ?? facilityLevels.control;
    if (type === 2) facilityLevels["mfg" + (roomIdx[2])] = r.level;
  }
  return { account, fields, characters, weapons, operatorDetails, facilityLevels };
}
async function fetchPayload(client, role) {
  const binding = await client.collections.player.getBinding();
  const roles = endfieldRoles(binding);
  if (!roles.length) throw new Error("该森空岛账号没有可用的终末地角色");
  const chosen = role && role.roleId ? (roles.find(r => r.roleId === role.roleId && r.serverId === role.serverId) || roles[0]) : roles[0];
  const details = await client.collections.player.getEndfieldDetails({ roleId: chosen.roleId, serverId: chosen.serverId });
  const out = normalizeDetail(details);
  const acct = out.account || {};
  if (!acct.uid) acct.uid = chosen.roleId;
  if (!acct.server) acct.server = chosen.serverName || chosen.serverId;
  if (!acct.nickname) acct.nickname = chosen.name;
  return { ...out, account: acct, roles, selectedRole: chosen };
}
async function handle(req, res, url, origin) {
  purge();
  if (req.method === "OPTIONS") {
    if (origin && !originOk(origin)) return send(res, 403, { error: "origin not allowed" }, origin);
    return send(res, 204, {}, origin, { "Content-Length": "0" });
  }
  if (origin && !originOk(origin)) return send(res, 403, { error: "origin not allowed" }, origin);
  if (req.method === "GET" && (url.pathname === "/health" || url.pathname === "/api/skland/health")) {
    return send(res, 200, { ok: true, service: "skland-proxy", runtime: "edgeone-node-functions", backend: "skland-kit", version: "0.3.5" }, origin);
  }
  const sid = getSid(req);
  if (!sid) return send(res, 400, { error: "缺少 X-Session-Id 会话标识" }, origin);
  const path = url.pathname;
  const isQrCreate = req.method === "POST" && path === "/api/skland/qr/create";
  const isToken = req.method === "POST" && path === "/api/skland/token";
  const limit = (isQrCreate || isToken) ? 12 : 90;
  if (!allowRate(req, sid, limit)) {
    return send(res, 429, { error: "请求过于频繁，请稍后再试" }, origin, { "Retry-After": "60" });
  }
  if (req.method === "GET" && path === "/api/skland/qr/check") {
    const ticket = url.searchParams.get("ticket") || "";
    const key = sid + "|" + ticket;
    const scan = scans.get(key);
    if (!scan) return send(res, 404, { error: "会话不存在或已过期" }, origin);
    try {
      const st = await scan.client.collections.hypergryph.getScanStatus(ticket);
      const raw = String(st?.scanStatus ?? st?.status ?? "").toLowerCase();
      const scanCode = st?.scanCode || st?.scan_code || "";
      if (scanCode) scan.scanCode = scanCode;
      let status = "pending";
      if (scanCode) status = "confirmed";
      else if (raw.includes("scan")) status = "scanned";
      else if (raw.includes("expire")) status = "expired";
      else if (raw.includes("cancel")) status = "canceled";
      else if (raw.includes("fail") || raw.includes("error")) status = "failed";
      // 不向前端返回 scanCode（仅服务端内存保存，供交换接口使用）
      return send(res, 200, { status }, origin);
    } catch (e) { return send(res, 502, { error: "扫码状态查询失败，请刷新重试" }, origin); }
  }
  if (req.method !== "POST") return send(res, 404, { error: "not found" }, origin);
  const b = await readBody(req);
  if (b === null) return send(res, 400, { error: "请求体不是合法 JSON" }, origin);
  if (path === "/api/skland/qr/create") {
    try {
      const client = createClient({ timeout: 30000 });
      const data = await client.collections.hypergryph.generateScanLoginUrl();
      const ticket = data.scanId || data.scan_id || data.ticket;
      const qrUrl = data.scanUrl || data.scan_url || data.qrUrl || data.url;
      if (!ticket || !qrUrl) return send(res, 502, { error: "扫码接口返回异常" }, origin);
      for (const [k, v] of scans) if (k.startsWith(sid + "|") && Date.now() - v.created > 2 * 60 * 1000) scans.delete(k);
      scans.set(sid + "|" + ticket, { client, created: Date.now(), scanCode: "" });
      return send(res, 200, { ticket, qrUrl, device: "skland-kit" }, origin);
    } catch (e) { return send(res, 502, { error: "扫码上游不可用，请稍后重试" }, origin); }
  }
  if (path === "/api/skland/auth/exchange") {
    const ticket = String(b.ticket || "");
    if (!ticket) return send(res, 400, { error: "缺少扫码票据" }, origin);
    const key = sid + "|" + ticket;
    const scan = scans.get(key);
    if (!scan) return send(res, 404, { error: "会话不存在或已过期" }, origin);
    try {
      if (!scan.scanCode) {
        const st = await scan.client.collections.hypergryph.getScanStatus(ticket);
        scan.scanCode = st?.scanCode || st?.scan_code || "";
      }
      if (!scan.scanCode) return send(res, 400, { error: "扫码尚未确认" }, origin);
      const oauth = await scan.client.collections.hypergryph.getOAuthTokenByScanCode(scan.scanCode);
      const grant = await scan.client.collections.hypergryph.grantAuthorizeCode(oauth);
      const auth = await scan.client.signIn(grant.code);
      scans.delete(key);
      const sessionId = rid();
      sessions.set(sid + "|" + sessionId, { client: scan.client, created: Date.now() });
      return send(res, 200, { ok: true, sessionId }, origin);
    } catch (e) { return send(res, 502, { error: "登录凭证换取失败，请重新扫码" }, origin); }
  }
  if (path === "/api/skland/box/fetch") {
    const sessionId = String(b.sessionId || "");
    const s = sessions.get(sid + "|" + sessionId);
    if (!s) return send(res, 404, { error: "会话不存在或已过期" }, origin);
    try {
      const payload = await fetchPayload(s.client, b.role);
      if (!payload.characters.length) return send(res, 404, { error: "该账号终末地角色未返回干员列表" }, origin);
      return send(res, 200, { ...payload, sessionId }, origin);
    } catch (e) { return send(res, 502, { error: "角色卡查询失败，请稍后重试" }, origin); }
  }
  if (path === "/api/skland/token") {
    let raw = String(b.cred || "").trim();
    if (!raw) return send(res, 400, { error: "缺少凭证代码" }, origin);
    try {
      if (raw.startsWith("{")) { const j = JSON.parse(raw); raw = String(j?.data?.content || j?.content || "").trim(); }
    } catch (e) {}
    if (raw.length >= 2 && ((raw[0] === '"' && raw.endsWith('"')) || (raw[0] === "'" && raw.endsWith("'")))) raw = raw.slice(1, -1).trim();
    if (!raw) return send(res, 400, { error: "缺少凭证代码" }, origin);
    const parts = raw.split(",");
    try {
      let client;
      if (parts.length === 2 && parts[0].trim() && parts[1].trim()) {
        client = createClient({ timeout: 30000 });
        await client.storage.setItems([{ key: STORAGE_CREDENTIAL_KEY, value: parts[0].trim() }, { key: STORAGE_OAUTH_TOKEN_KEY, value: parts[1].trim() }]);
      } else {
        client = createClient({ timeout: 30000 });
        const grant = await client.collections.hypergryph.grantAuthorizeCode(raw);
        await client.signIn(grant.code);
      }
      const payload = await fetchPayload(client, b.role);
      const sessionId = rid();
      sessions.set(sid + "|" + sessionId, { client, created: Date.now() });
      return send(res, 200, { ...payload, sessionId }, origin);
    } catch (e) { return send(res, 502, { error: "凭证无效或上游不可用" }, origin); }
  }
  if (path === "/api/skland/clear") {
    const sessionId = String(b.sessionId || "");
    if (sessionId) sessions.delete(sid + "|" + sessionId);
    for (const k of [...sessions.keys()]) if (sessionId === "" && k.startsWith(sid + "|")) sessions.delete(k);
    for (const k of [...scans.keys()]) if (k.startsWith(sid + "|")) scans.delete(k);
    return send(res, 200, { ok: true }, origin);
  }
  return send(res, 404, { error: "not found" }, origin);
}

// EdgeOne Node Functions 规范：导出 Express 实例（由平台自动接管，不调用 app.listen）
const app = express();
app.disable("x-powered-by");
app.use(async (req, res) => {
  const origin = String(req?.headers?.origin || "");
  const url = new URL(String(req.originalUrl || req.url || "/"), "http://localhost");
  try {
    await handle(req, res, url, origin);
  } catch (e) {
    if (!res.headersSent) send(res, 502, { error: "代理暂时不可用" }, origin);
  }
});
export default app;
