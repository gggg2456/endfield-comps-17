// Cloudflare Worker: 森空岛扫码同步代理（仅与前端通信；凭证只存 Worker 内存）
// 部署：wrangler deploy；前端配置 window.__SKLAND_PROXY_BASE__ = "https://<worker>"
const ALLOW_ORIGINS = ["https://gggg2456.github.io"];
const sessions = new Map();
const TTL = 10 * 60 * 1000;
const enc = new TextEncoder();

function cors(origin) {
  let allow = "";
  if (ALLOW_ORIGINS.includes(origin) || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin || "")) allow = origin;
  return {
    "Access-Control-Allow-Origin": allow,
    "Access-Control-Allow-Headers": "Content-Type, Accept",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Cache-Control": "no-store",
    "Vary": "Origin",
  };
}
function json(obj, status = 200, origin = "") {
  return new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json; charset=utf-8", ...cors(origin) } });
}
function purge() { const now = Date.now(); for (const [k, v] of sessions) if (now - v.created > TTL) sessions.delete(k); }
function rid() { return crypto.randomUUID().replace(/-/g, ""); }
function pick(obj, keys) {
  if (!obj || typeof obj !== "object") return undefined;
  for (const k of keys) if (obj[k] !== undefined && obj[k] !== null && obj[k] !== "") return obj[k];
  for (const v of Object.values(obj)) if (v && typeof v === "object") { const r = pick(v, keys); if (r !== undefined) return r; }
  return undefined;
}
function flatten(obj, out = {}, depth = 0) {
  if (depth > 5 || !obj || typeof obj !== "object") return out;
  for (const [k, v] of Object.entries(obj)) {
    if (/cred|token|secret|cookie|authorization|password|session|scanCode/i.test(k)) continue;
    if (v && typeof v === "object" && !Array.isArray(v)) flatten(v, out, depth + 1);
    else if (!Array.isArray(v) && v !== null && v !== undefined && typeof v !== "function" && String(v).length <= 500) { if (!(k in out)) out[k] = v; }
  }
  return out;
}
function names(obj, keys) {
  const out = [];
  const walk = (x) => {
    if (!x || typeof x !== "object") return;
    if (Array.isArray(x)) { x.forEach(walk); return; }
    for (const k of keys) if (Array.isArray(x[k])) for (const it of x[k]) {
      const n = typeof it === "string" ? it : pick(it, ["name", "charName", "displayName", "cnName", "weaponName", "file", "id"]);
      if (n && !out.includes(String(n))) out.push(String(n));
    }
    for (const v of Object.values(x)) if (v && typeof v === "object") walk(v);
  };
  walk(obj); return out;
}
function details(obj) {
  const out = [];
  const walk = (x) => {
    if (!x || typeof x !== "object") return;
    if (Array.isArray(x)) { x.forEach(walk); return; }
    for (const k of ["chars", "characters", "charList", "operators", "roles"]) if (Array.isArray(x[k])) for (const it of x[k]) {
      if (!it || typeof it !== "object") continue;
      const d = {};
      for (const f of ["name", "charName", "displayName", "cnName", "level", "elite", "eliteStage", "promotion", "riicSkills", "moodBase", "facilityLevel"]) if (it[f] !== undefined && it[f] !== null) d[f] = it[f];
      d.name = d.name || d.charName || d.displayName || d.cnName;
      if (d.name && !out.some(o => o.name === d.name)) out.push(d);
    }
    for (const v of Object.values(x)) if (v && typeof v === "object") walk(v);
  };
  walk(obj); return out;
}

// ---- MD5（用于森空岛 sign = md5(hmac_sha256(token, path+params+ts+headers))）----
function md5(input) {
  const s = unescape(encodeURIComponent(input)); const bytes = [];
  for (let i = 0; i < s.length; i++) bytes.push(s.charCodeAt(i));
  const len = bytes.length * 8;
  bytes.push(0x80); while (bytes.length % 64 !== 56) bytes.push(0);
  for (let i = 0; i < 8; i++) bytes.push((len / Math.pow(2, 8 * i)) & 0xff);
  const K = [], S = [7,12,17,22,7,12,17,22,7,12,17,22,7,12,17,22,5,9,14,20,5,9,14,20,5,9,14,20,5,9,14,20,4,11,16,23,4,11,16,23,4,11,16,23,4,11,16,23,6,10,15,21,6,10,15,21,6,10,15,21,6,10,15,21];
  for (let i = 0; i < 64; i++) K[i] = Math.floor(Math.abs(Math.sin(i + 1)) * 4294967296) >>> 0;
  let a0 = 0x67452301, b0 = 0xefcdab89, c0 = 0x98badcfe, d0 = 0x10325476;
  const add = (x, y) => (x + y) >>> 0;
  const rot = (x, c) => ((x << c) | (x >>> (32 - c))) >>> 0;
  for (let off = 0; off < bytes.length; off += 64) {
    const M = [];
    for (let i = 0; i < 16; i++) M[i] = bytes[off + i * 4] | (bytes[off + i * 4 + 1] << 8) | (bytes[off + i * 4 + 2] << 16) | (bytes[off + i * 4 + 3] << 24);
    let A = a0, B = b0, C = c0, D = d0;
    for (let i = 0; i < 64; i++) {
      let F, g;
      if (i < 16) { F = (B & C) | (~B & D); g = i; }
      else if (i < 32) { F = (D & B) | (~D & C); g = (5 * i + 1) % 16; }
      else if (i < 48) { F = B ^ C ^ D; g = (3 * i + 5) % 16; }
      else { F = C ^ (B | ~D); g = (7 * i) % 16; }
      F = add(add(add(F, A), K[i]), M[g]); A = D; D = C; C = B; B = add(B, rot(F, S[i]));
    }
    a0 = add(a0, A); b0 = add(b0, B); c0 = add(c0, C); d0 = add(d0, D);
  }
  const hex = (n) => [0, 8, 16, 24].map(sh => ((n >>> sh) & 0xff).toString(16).padStart(2, "0")).join("");
  return hex(a0) + hex(b0) + hex(c0) + hex(d0);
}
async function hmacHex(key, msg) {
  const k = await crypto.subtle.importKey("raw", enc.encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(msg)));
  return [...sig].map(b => b.toString(16).padStart(2, "0")).join("");
}
async function signHeaders(token, path, query, extra = {}) {
  const platform = "3", timestamp = String(Math.floor(Date.now() / 1000)), dId = rid().slice(0, 32), vName = "1.0.0";
  const headers = { platform, timestamp, dId, vName, ...extra };
  const keyHeaders = Object.keys(headers).filter(k => k !== "cred" && k !== "token").sort().map(k => k + "=" + headers[k]).join("&");
  const msg = path + "?" + (query || "") + "&" + timestamp + "&" + keyHeaders;
  const mac = await hmacHex(token, msg);
  headers.sign = md5(mac);
  return headers;
}
async function upstreamJson(url, opts = {}) {
  const r = await fetch(url, opts);
  const text = await r.text();
  let data = null; try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  return { status: r.status, data };
}
async function fetchSklandAccount(cred) {
  const bindingPath = "/api/v1/game/player/binding";
  const h1 = await signHeaders(cred, bindingPath, "", { cred });
  const b = await upstreamJson("https://zonai.skland.com" + bindingPath, { headers: h1 });
  if (b.status >= 400 || !b.data) throw new Error("账号接口异常");
  const list = pick(b.data, ["list", "bindingList", "items"]);
  let ef = null;
  const arr = Array.isArray(list) ? list : (Array.isArray(b.data?.data?.list) ? b.data.data.list : b.data?.data?.list || []);
  for (const it of (arr || [])) if (JSON.stringify(it).toLowerCase().includes("endfield")) { ef = it; break; }
  ef = ef || (arr && arr[0]) || {};
  const roleId = ef.roleId || ef.uid || ef.defaultRoleId || "";
  const serverId = ef.serverId || ef.channelMasterId || "";
  const cardPath = "/api/v1/game/endfield/card/detail";
  const query = `roleId=${encodeURIComponent(roleId)}&serverId=${encodeURIComponent(serverId)}`;
  const h2 = await signHeaders(cred, cardPath, query, { cred });
  const c = await upstreamJson("https://zonai.skland.com" + cardPath + "?" + query, { headers: h2 });
  if (c.status >= 400 || !c.data) throw new Error("角色卡接口异常");
  const data = c.data.data || c.data;
  const detail = data.detail || data;
  const chars = names(detail, ["chars", "characters", "charList", "operators", "roles"]);
  const weapons = names(detail, ["weapons", "weaponList", "weapon_list", "equipments", "equipment", "arms"]);
  const fields = flatten({ binding: b.data, card: c.data });
  const account = {
    nickname: pick(fields, ["nickname", "nickName", "roleName", "name"]) || undefined,
    uid: String(pick(fields, ["uid", "roleId", "hgUid"]) || roleId || "") || undefined,
    server: pick(fields, ["serverName", "server"]) || (serverId || undefined),
    level: pick(fields, ["level", "accountLevel", "roleLevel", "lv"]) || undefined,
  };
  for (const k of Object.keys(account)) if (account[k] === undefined || account[k] === "") delete account[k];
  const out = { account, fields, characters: chars, weapons };
  const od = details(detail); if (od.length) out.operatorDetails = od;
  const fl = pick({ card: c.data }, ["facilityLevels", "facility_levels"]);
  if (fl && typeof fl === "object") out.facilityLevels = fl;
  return out;
}

export default {
  async fetch(request) {
    const origin = request.headers.get("Origin") || "";
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors(origin) });
    try {
      if (request.method === "POST" && url.pathname === "/api/skland/qr/create") {
        const r = await upstreamJson("https://as.hypergryph.com/general/v1/gen_scan/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({}) });
        const d = r.data?.data || r.data || {};
        const ticket = d.ticket || pick(d, ["ticket"]);
        const qrUrl = d.qr_url || d.qrUrl || pick(d, ["qr_url", "qrUrl"]);
        const device = d.device || pick(d, ["device"]);
        if (!ticket || !qrUrl) return json({ error: "扫码接口不支持或返回异常" }, 502, origin);
        return json({ ticket, qrUrl, device: device || "" }, 200, origin);
      }
      if (request.method === "GET" && url.pathname === "/api/skland/qr/check") {
        const ticket = url.searchParams.get("ticket") || "";
        const device = url.searchParams.get("device") || "";
        const r = await upstreamJson("https://as.hypergryph.com/general/v1/scan_status?ticket=" + encodeURIComponent(ticket) + "&device=" + encodeURIComponent(device));
        const d = r.data?.data || r.data || {};
        const rawStatus = String(d.status || d.scan_status || d.state || "").toLowerCase();
        let status = "pending";
        if (rawStatus.includes("confirm")) status = "confirmed";
        else if (rawStatus.includes("scan")) status = "scanned";
        else if (rawStatus.includes("expire")) status = "expired";
        else if (rawStatus.includes("cancel")) status = "canceled";
        else if (rawStatus.includes("fail") || rawStatus.includes("error")) status = "failed";
        const out = { status };
        if (status === "confirmed") out.scanCode = d.scanCode || d.scan_code || pick(d, ["scanCode", "scan_code"]) || "";
        return json(out, 200, origin);
      }
      if (request.method === "POST" && url.pathname === "/api/skland/auth/exchange") {
        const body = await request.json().catch(() => ({}));
        const scanCode = body.scanCode || "";
        if (!scanCode) return json({ error: "缺少扫码确认码" }, 400, origin);
        const r1 = await upstreamJson("https://as.hypergryph.com/user/auth/v1/token_by_scan_code", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ scanCode }) });
        const d1 = r1.data?.data || r1.data || {};
        const token = d1.token || pick(d1, ["token"]);
        if (!token) return json({ error: "扫码凭证换取失败" }, 502, origin);
        const r2 = await upstreamJson("https://zonai.skland.com/web/v1/user/auth/generate_cred_by_code", { method: "POST", headers: { "Content-Type": "application/json", token }, body: JSON.stringify({ code: token }) });
        const d2 = r2.data?.data || r2.data || {};
        const cred = d2.cred || pick(d2, ["cred"]);
        if (!cred) return json({ error: "森空岛凭证生成失败" }, 502, origin);
        purge(); const sid = rid();
        sessions.set(sid, { created: Date.now(), token, cred });
        return json({ ok: true, sessionId: sid }, 200, origin);
      }
      if (request.method === "POST" && url.pathname === "/api/skland/box/fetch") {
        const body = await request.json().catch(() => ({}));
        purge(); const s = sessions.get(String(body.sessionId || ""));
        if (!s) return json({ error: "会话不存在或已过期" }, 404, origin);
        try {
          const out = await fetchSklandAccount(s.cred);
          return json(out, 200, origin);
        } finally { sessions.delete(String(body.sessionId || "")); }
      }
      if (request.method === "POST" && url.pathname === "/api/skland/clear") {
        const body = await request.json().catch(() => ({}));
        sessions.delete(String(body.sessionId || ""));
        return json({ ok: true }, 200, origin);
      }
      if (request.method === "POST" && url.pathname === "/api/skland/token") {
        const body = await request.json().catch(() => ({}));
        const cred = String(body.cred || "").trim();
        if (!cred) return json({ error: "缺少凭证" }, 400, origin);
        try {
          purge(); const sid = rid();
          sessions.set(sid, { created: Date.now(), token: "", cred });
          const out = await fetchSklandAccount(cred);
          sessions.delete(sid);
          return json({ ...out, sessionId: sid }, 200, origin);
        } catch (e) { return json({ error: "凭证无效或接口不可用" }, 502, origin); }
      }
      return json({ error: "not found" }, 404, origin);
    } catch (e) {
      return json({ error: "代理暂时不可用，请使用手动勾选 / 文件导入" }, 502, origin);
    }
  }
};
