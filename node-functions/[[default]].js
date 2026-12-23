// EdgeOne Pages Node Functions：Web 标准 onRequest(context) 导出。
// 兼容 context = Request 或 { request }；不依赖 Node (req,res)/Express，返回标准 Response。
// 复用 skland-kit@0.3.5 真实设备 dId、签名与扫码/凭证协议；按 X-Session-Id 隔离会话，IP+session 限流。
import { createClient, STORAGE_CREDENTIAL_KEY, STORAGE_OAUTH_TOKEN_KEY } from "skland-kit";

const ALLOWED_ORIGINS = new Set(["https://gggg2456.github.io"]);
const ALLOW_LOCAL_RE = /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/;
const TTL = 10 * 60 * 1000;
const sessions = new Map();
const scans = new Map();
const rateBuckets = new Map();
const rid = () => (globalThis.crypto?.randomUUID ? crypto.randomUUID().replace(/-/g, "") : Math.random().toString(36).slice(2) + Date.now().toString(36));

function corsHeaders(origin) {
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
function jsonResponse(status, obj, origin, extra) {
  const headers = { "Content-Type": "application/json; charset=utf-8", ...corsHeaders(origin), ...(extra || {}) };
  for (const k of Object.keys(headers)) if (!headers[k]) delete headers[k];
  return new Response(JSON.stringify(obj), { status, headers });
}
function originAllowed(origin) { return !origin || ALLOWED_ORIGINS.has(origin) || ALLOW_LOCAL_RE.test(origin); }
function purge() {
  const now = Date.now();
  for (const [k, v] of sessions) if (now - v.created > TTL) sessions.delete(k);
  for (const [k, v] of scans) if (now - v.created > TTL) scans.delete(k);
  for (const [k, v] of rateBuckets) if (now - v.start > 120000) rateBuckets.delete(k);
}
function getSid(headers) {
  const v = String(headers.get("x-session-id") || "").trim();
  return /^[A-Za-z0-9_-]{8,128}$/.test(v) ? v : "";
}
function getIp(headers) {
  return String(headers.get("x-forwarded-for") || headers.get("cf-connecting-ip") || "").split(",")[0].trim() || "unknown";
}
function allowRate(headers, sid, limit) {
  const key = getIp(headers) + "|" + sid;
  const now = Date.now();
  let b = rateBuckets.get(key);
  if (!b || now - b.start > 60000) { b = { start: now, count: 0 }; rateBuckets.set(key, b); }
  b.count++;
  return b.count <= limit;
}
async function readJson(request) {
  try {
    const text = await request.text();
    if (!text) return {};
    if (text.length > 65536) return null;
    return JSON.parse(text);
  } catch { return null; }
}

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
async function handleWeb(request) {
  purge();
  const origin = request.headers.get("origin") || "";
  const url = new URL(request.url || "/", "http://localhost");
  if (request.method === "OPTIONS") {
    if (!originAllowed(origin)) return jsonResponse(403, { error: "origin not allowed" }, origin);
    return new Response(null, { status: 204, headers: corsHeaders(origin) });
  }
  if (!originAllowed(origin)) return jsonResponse(403, { error: "origin not allowed" }, origin);
  if (request.method === "GET" && (url.pathname === "/health" || url.pathname === "/api/skland/health")) {
    return jsonResponse(200, { ok: true, service: "skland-proxy", runtime: "edgeone-node-functions", backend: "skland-kit", version: "0.3.5" }, origin);
  }
  const sid = getSid(request.headers);
  if (!sid) return jsonResponse(400, { error: "缺少 X-Session-Id 会话标识" }, origin);
  const path = url.pathname;
  const isQrCreate = request.method === "POST" && path === "/api/skland/qr/create";
  const isToken = request.method === "POST" && path === "/api/skland/token";
  if (!allowRate(request.headers, sid, (isQrCreate || isToken) ? 12 : 90)) {
    return jsonResponse(429, { error: "请求过于频繁，请稍后再试" }, origin, { "Retry-After": "60" });
  }
  if (request.method === "GET" && path === "/api/skland/qr/check") {
    const ticket = url.searchParams.get("ticket") || "";
    const key = sid + "|" + ticket;
    const scan = scans.get(key);
    if (!scan) return jsonResponse(404, { error: "会话不存在或已过期" }, origin);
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
      return jsonResponse(200, { status }, origin);
    } catch (e) { return jsonResponse(502, { error: "扫码状态查询失败，请刷新重试" }, origin); }
  }
  if (request.method !== "POST") return jsonResponse(404, { error: "not found" }, origin);
  const b = await readJson(request);
  if (b === null) return jsonResponse(400, { error: "请求体不是合法 JSON" }, origin);
  if (path === "/api/skland/qr/create") {
    try {
      const client = createClient({ timeout: 30000 });
      const data = await client.collections.hypergryph.generateScanLoginUrl();
      const ticket = data.scanId || data.scan_id || data.ticket;
      const qrUrl = data.scanUrl || data.scan_url || data.qrUrl || data.url;
      if (!ticket || !qrUrl) return jsonResponse(502, { error: "扫码接口返回异常" }, origin);
      for (const [k, v] of scans) if (k.startsWith(sid + "|") && Date.now() - v.created > 2 * 60 * 1000) scans.delete(k);
      scans.set(sid + "|" + ticket, { client, created: Date.now(), scanCode: "" });
      return jsonResponse(200, { ticket, qrUrl, device: "skland-kit" }, origin);
    } catch (e) { return jsonResponse(502, { error: "扫码上游不可用，请稍后重试" }, origin); }
  }
  if (path === "/api/skland/auth/exchange") {
    const ticket = String(b.ticket || "");
    if (!ticket) return jsonResponse(400, { error: "缺少扫码票据" }, origin);
    const key = sid + "|" + ticket;
    const scan = scans.get(key);
    if (!scan) return jsonResponse(404, { error: "会话不存在或已过期" }, origin);
    try {
      if (!scan.scanCode) {
        const st = await scan.client.collections.hypergryph.getScanStatus(ticket);
        scan.scanCode = st?.scanCode || st?.scan_code || "";
      }
      if (!scan.scanCode) return jsonResponse(400, { error: "扫码尚未确认" }, origin);
      const oauth = await scan.client.collections.hypergryph.getOAuthTokenByScanCode(scan.scanCode);
      const grant = await scan.client.collections.hypergryph.grantAuthorizeCode(oauth);
      const auth = await scan.client.signIn(grant.code);
      scans.delete(key);
      const sessionId = rid();
      sessions.set(sid + "|" + sessionId, { client: scan.client, created: Date.now() });
      return jsonResponse(200, { ok: true, sessionId }, origin);
    } catch (e) { return jsonResponse(502, { error: "登录凭证换取失败，请重新扫码" }, origin); }
  }
  if (path === "/api/skland/box/fetch") {
    const sessionId = String(b.sessionId || "");
    const s = sessions.get(sid + "|" + sessionId);
    if (!s) return jsonResponse(404, { error: "会话不存在或已过期" }, origin);
    try {
      const payload = await fetchPayload(s.client, b.role);
      if (!payload.characters.length) return jsonResponse(404, { error: "该账号终末地角色未返回干员列表" }, origin);
      return jsonResponse(200, { ...payload, sessionId }, origin);
    } catch (e) { return jsonResponse(502, { error: "角色卡查询失败，请稍后重试" }, origin); }
  }
  if (path === "/api/skland/token") {
    let raw = String(b.cred || "").trim();
    if (!raw) return jsonResponse(400, { error: "缺少凭证代码" }, origin);
    try {
      if (raw.startsWith("{")) { const j = JSON.parse(raw); raw = String(j?.data?.content || j?.content || "").trim(); }
    } catch (e) {}
    if (raw.length >= 2 && ((raw[0] === '"' && raw.endsWith('"')) || (raw[0] === "'" && raw.endsWith("'")))) raw = raw.slice(1, -1).trim();
    if (!raw) return jsonResponse(400, { error: "缺少凭证代码" }, origin);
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
      return jsonResponse(200, { ...payload, sessionId }, origin);
    } catch (e) { return jsonResponse(502, { error: "凭证无效或上游不可用" }, origin); }
  }
  if (path === "/api/skland/clear") {
    const sessionId = String(b.sessionId || "");
    if (sessionId) sessions.delete(sid + "|" + sessionId);
    for (const k of [...sessions.keys()]) if (sessionId === "" && k.startsWith(sid + "|")) sessions.delete(k);
    for (const k of [...scans.keys()]) if (k.startsWith(sid + "|")) scans.delete(k);
    return jsonResponse(200, { ok: true }, origin);
  }
  return jsonResponse(404, { error: "not found" }, origin);
}

export async function onRequest(context) {
  const request = context && typeof context === "object" && context.request ? context.request : context;
  if (!request || typeof request !== "object" || typeof request.headers?.get !== "function") {
    return new Response(JSON.stringify({ error: "无效的请求上下文" }), { status: 500, headers: { "Content-Type": "application/json; charset=utf-8" } });
  }
  const origin = request.headers.get("origin") || "";
  try {
    return await handleWeb(request);
  } catch (e) {
    return jsonResponse(502, { error: "代理暂时不可用" }, origin);
  }
}
export default onRequest;
