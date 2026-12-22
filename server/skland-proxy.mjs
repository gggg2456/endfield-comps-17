#!/usr/bin/env node
// 森空岛扫码/凭证同步后端（直接使用 RIIC-Web 同款 skland-kit@0.3.5：真实数美设备 dId、HMAC-SHA256+MD5 签名、扫码三步）
// 启动：npm install && npm run skland-proxy   （默认 http://127.0.0.1:8787）
// 前端配置 window.__SKLAND_PROXY_BASE__ = "https://<你的后端>" 后启用；token/cred 仅保存在本进程内存。
import http from "node:http";
import { createClient, STORAGE_CREDENTIAL_KEY, STORAGE_OAUTH_TOKEN_KEY, STORAGE_DID_KEY } from "skland-kit";

const PORT = Number(process.env.PORT || 8787);
const HOST = process.env.HOST || "0.0.0.0";
const ALLOW = new Set(["https://gggg2456.github.io"]);
const sessions = new Map();
const scans = new Map();
const TTL = 10 * 60 * 1000;
const log = (...a) => console.log("[skland-proxy]", ...a);
const rid = () => crypto.randomUUID().replace(/-/g, "");

function cors(origin) {
  let allow = "";
  if (ALLOW.has(origin) || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin || "")) allow = origin;
  return { "Access-Control-Allow-Origin": allow, "Access-Control-Allow-Headers": "Content-Type, Accept", "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Cache-Control": "no-store", Vary: "Origin" };
}
function send(res, status, obj, origin) {
  const raw = JSON.stringify(obj);
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8", "Content-Length": Buffer.byteLength(raw), ...cors(origin) });
  res.end(raw);
}
function body(req) {
  return new Promise((resolve) => {
    let n = 0; const chunks = [];
    req.on("data", c => { n += c.length; if (n > 65536) req.destroy(); else chunks.push(c); });
    req.on("end", () => { try { resolve(JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}")); } catch { resolve(null); } });
  });
}
function purge() { const now = Date.now(); for (const [k, v] of sessions) if (now - v.created > TTL) sessions.delete(k); for (const [k, v] of scans) if (now - v.created > TTL) scans.delete(k); }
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
  if (req.method === "OPTIONS") { res.writeHead(204, cors(origin)); res.end(); return; }
  if (process.env.VERCEL && url.pathname.startsWith("/api/skland/qr")) {
    return send(res, 501, { error: "Vercel Serverless 无法稳定保存扫码轮询会话，请使用 Render/常驻 Node 部署", code: "VERCEL_QR_UNSUPPORTED" }, origin);
  }
  if (req.method === "GET" && (url.pathname === "/health" || url.pathname === "/api/skland/health")) return send(res, 200, { ok: true, service: "skland-proxy", backend: "skland-kit", version: "0.3.5" }, origin);
  if (req.method === "GET" && url.pathname === "/api/skland/qr/check") {
    const ticket = url.searchParams.get("ticket") || "";
    const scan = scans.get(ticket);
    if (!scan) return send(res, 404, { error: "会话不存在或已过期" }, origin);
    try {
      const st = await scan.client.collections.hypergryph.getScanStatus(ticket);
      const raw = String(st?.scanStatus ?? st?.status ?? "").toLowerCase();
      const scanCode = st?.scanCode || st?.scan_code || "";
      let status = "pending";
      if (scanCode) status = "confirmed";
      else if (raw.includes("scan")) status = "scanned";
      else if (raw.includes("expire")) status = "expired";
      else if (raw.includes("cancel")) status = "canceled";
      else if (raw.includes("fail") || raw.includes("error")) status = "failed";
      const out = { status };
      if (status === "confirmed") out.scanCode = scanCode;
      return send(res, 200, out, origin);
    } catch (e) { return send(res, 502, { error: "扫码状态查询失败，请刷新重试" }, origin); }
  }
  if (req.method !== "POST") return send(res, 404, { error: "not found" }, origin);
  const b = await body(req);
  if (b === null) return send(res, 400, { error: "请求体不是合法 JSON" }, origin);
  if (url.pathname === "/api/skland/qr/create") {
    try {
      const client = createClient({ timeout: 30000 });
      const data = await client.collections.hypergryph.generateScanLoginUrl();
      // skland-kit 返回 {scanId, scanUrl}；设备 dId 由 skland-kit 真实方案生成（非随机字符串）
      const ticket = data.scanId || data.scan_id || data.ticket;
      const qrUrl = data.scanUrl || data.scan_url || data.qrUrl || data.url;
      if (!ticket || !qrUrl) return send(res, 502, { error: "扫码接口返回异常" }, origin);
      scans.set(ticket, { client, created: Date.now() });
      return send(res, 200, { ticket, qrUrl, device: "skland-kit" }, origin);
    } catch (e) { return send(res, 502, { error: "扫码上游不可用，请稍后重试" }, origin); }
  }
  if (url.pathname === "/api/skland/auth/exchange") {
    const scanCode = String(b.scanCode || "");
    if (!scanCode) return send(res, 400, { error: "缺少扫码确认码" }, origin);
    try {
      const client = createClient({ timeout: 30000 });
      const oauth = await client.collections.hypergryph.getOAuthTokenByScanCode(scanCode);
      const grant = await client.collections.hypergryph.grantAuthorizeCode(oauth);
      const auth = await client.signIn(grant.code);
      const sid = rid();
      sessions.set(sid, { client, created: Date.now(), cred: auth.cred, token: auth.token });
      return send(res, 200, { ok: true, sessionId: sid }, origin);
    } catch (e) { return send(res, 502, { error: "登录凭证换取失败，请重新扫码" }, origin); }
  }
  if (url.pathname === "/api/skland/box/fetch") {
    const sid = String(b.sessionId || "");
    const s = sessions.get(sid);
    if (!s) return send(res, 404, { error: "会话不存在或已过期" }, origin);
    try {
      const payload = await fetchPayload(s.client, b.role);
      if (!payload.characters.length) return send(res, 404, { error: "该账号终末地角色未返回干员列表" }, origin);
      return send(res, 200, { ...payload, sessionId: sid }, origin);
    } catch (e) { return send(res, 502, { error: e.message || "角色卡查询失败" }, origin); }
  }
  if (url.pathname === "/api/skland/token") {
    let raw = String(b.cred || "").trim();
    if (!raw) return send(res, 400, { error: "缺少凭证代码" }, origin);
    // 支持 JSON 包裹的 data.content、完整 cred,token，或单独 OAuth 代码
    try {
      if (raw.startsWith("{")) { const j = JSON.parse(raw); raw = String(j?.data?.content || j?.content || "").trim(); }
    } catch (e) {}
    if (raw.length >= 2 && ((raw[0] === '"' && raw.endsWith('"')) || (raw[0] === "'" && raw.endsWith("'")))) raw = raw.slice(1, -1).trim();
    if (!raw) return send(res, 400, { error: "缺少凭证代码" }, origin);
    const parts = raw.split(",");
    try {
      let client, cred = "", token = "";
      if (parts.length === 2 && parts[0].trim() && parts[1].trim()) {
        cred = parts[0].trim(); token = parts[1].trim();
        client = createClient({ timeout: 30000 });
        await client.storage.setItems([{ key: STORAGE_CREDENTIAL_KEY, value: cred }, { key: STORAGE_OAUTH_TOKEN_KEY, value: token }]);
      } else {
        // data.content / 单独 OAuth 代码：校务码换取 cred/token（与扫码登录相同的 skland-kit 流程）
        token = raw;
        client = createClient({ timeout: 30000 });
        const grant = await client.collections.hypergryph.grantAuthorizeCode(token);
        const auth = await client.signIn(grant.code);
        cred = auth.cred; token = auth.token;
      }
      const payload = await fetchPayload(client, b.role);
      const sid = rid();
      sessions.set(sid, { client, created: Date.now(), cred, token });
      return send(res, 200, { ...payload, sessionId: sid }, origin);
    } catch (e) { return send(res, 502, { error: "凭证无效或上游不可用" }, origin); }
  }
  if (url.pathname === "/api/skland/clear") {
    sessions.delete(String(b.sessionId || ""));
    return send(res, 200, { ok: true }, origin);
  }
  return send(res, 404, { error: "not found" }, origin);
}
function createHttpServer() {
  return http.createServer((req, res) => {
    const origin = req.headers.origin || "";
    const url = new URL(req.url, "http://localhost");
    handle(req, res, url, origin).catch(() => { if (!res.headersSent) send(res, 502, { error: "代理暂时不可用" }, origin); });
  });
}
export default async function vercelHandler(req, res) {
  const origin = req.headers.origin || "";
  const url = new URL(req.url, "http://localhost");
  await handle(req, res, url, origin);
}
if (!process.env.VERCEL) {
  const server = createHttpServer();
  server.listen(PORT, HOST, () => log("listening http://" + HOST + ":" + PORT + " (skland-kit real dId)"));
}
