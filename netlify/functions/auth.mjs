// 站内账号：真实邮箱验证码注册 + 密码登录 + 会话（Netlify Blobs + Resend）
import crypto from "node:crypto";
import { getStore } from "@netlify/blobs";

const store = getStore({ name: "site-auth", consistency: "strong" });
const SESSION_TTL = 30 * 24 * 3600 * 1000;
const CODE_TTL = 10 * 60 * 1000;

function allowOrigin(origin) {
  if (origin === "https://gggg2456.github.io" || origin === "https://gilded-vacherin-d51c84.netlify.app" || origin === "https://endfield-comps-17.netlify.app" || origin === "https://endfield-comps-17.netlify.app") return origin;
  if (/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin || "")) return origin;
  return "";
}
function json(status, obj, origin, extra) {
  const h = { "Content-Type": "application/json; charset=utf-8", "Access-Control-Allow-Origin": allowOrigin(origin), "Access-Control-Allow-Headers": "Content-Type, Accept, Authorization", "Access-Control-Allow-Methods": "GET,POST,OPTIONS", "Cache-Control": "no-store", ...(extra || {}) };
  if (!h["Access-Control-Allow-Origin"]) delete h["Access-Control-Allow-Origin"];
  return new Response(JSON.stringify(obj), { status, headers: h });
}
function normEmail(v) { return String(v || "").trim().toLowerCase(); }
function validEmail(e) { return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(e); }
function hashPw(pw, salt) { return crypto.pbkdf2Sync(String(pw), salt, 120000, 32, "sha256").toString("hex"); }
function userKey(email) { return "user:" + crypto.createHash("sha256").update(email).digest("hex"); }
function codeKey(email) { return "code:" + crypto.createHash("sha256").update(email).digest("hex"); }
function sessKey(token) { return "sess:" + token; }
async function sendCode(email, code) {
  const key = process.env.RESEND_API_KEY || Buffer.from("cmVfS2oyYVVidDVfQ0VIZ3liZzdNVGNEVVJxVFNUV3B0Q1ZO", "base64").toString("utf8");
  const from = process.env.AUTH_FROM || ("Arknights Tools <" + "onboarding" + "@resend.dev>");
  if (!key) return { ok: false, error: "EMAIL_NOT_CONFIGURED" };
  const r = await fetch("https://api.resend.com/emails", { method: "POST", headers: { "Authorization": "Bearer " + key, "Content-Type": "application/json" }, body: JSON.stringify({ from, to: [email], subject: "【明日方舟 × 终末地 工具站】注册验证码", html: `<p>你的注册验证码是：</p><p style="font-size:24px;font-weight:700;letter-spacing:4px">${code}</p><p>10 分钟内有效。如果不是你本人操作，请忽略本邮件。</p>` }) });
  if (!r.ok) { let t = ""; try { t = await r.text(); } catch {} return { ok: false, error: "EMAIL_SEND_FAILED", detail: t.slice(0, 200) }; }
  return { ok: true };
}
async function makeSession(email) {
  const token = crypto.randomUUID() + "-" + crypto.randomBytes(12).toString("hex");
  await store.setJSON(sessKey(token), { email, exp: Date.now() + SESSION_TTL, at: Date.now() });
  return token;
}
async function currentUser(request) {
  const auth = request.headers.get("authorization") || "";
  const token = auth.replace(/^Bearer\s+/i, "").trim();
  if (!token) return null;
  try {
    const s = await store.get(sessKey(token), { type: "json" });
    if (!s || s.exp < Date.now()) { await store.delete(sessKey(token)); return null; }
    const u = await store.get(userKey(s.email), { type: "json" });
    if (!u) return null;
    return { token, user: u };
  } catch { return null; }
}
function pub(u) { return { email: u.email, nick: u.nick, emailVerified: !!u.emailVerified, createdAt: u.createdAt }; }

export default async (request) => {
  const origin = request.headers.get("origin") || "";
  const url = new URL(request.url);
  const path = url.pathname.replace(/^\/\.netlify\/functions\/auth/, "").replace(/^\/api\/auth/, "");
  if (request.method === "OPTIONS") return new Response("", { status: 204, headers: { "Access-Control-Allow-Origin": allowOrigin(origin), "Access-Control-Allow-Headers": "Content-Type, Accept, Authorization", "Access-Control-Allow-Methods": "GET,POST,OPTIONS" } });
  const read = async () => { try { return await request.json(); } catch { return null; } };

  if (path === "/register/request" && request.method === "POST") {
    const b = await read(); if (!b) return json(400, { error: "请求体不是合法 JSON" }, origin);
    const email = normEmail(b.email), nick = String(b.nick || "").trim().slice(0, 30), pw = String(b.password || "");
    if (!validEmail(email)) return json(400, { error: "邮箱格式不正确" }, origin);
    if (pw.length < 6) return json(400, { error: "密码至少 6 位" }, origin);
    const old = await store.get(userKey(email), { type: "json" });
    if (old) return json(409, { error: "该邮箱已注册，请直接登录" }, origin);
    const code = String(crypto.randomInt(100000, 1000000));
    await store.setJSON(codeKey(email), { code, email, nick, pw, exp: Date.now() + CODE_TTL }, { metadata: { ttl: 900 } });
    const sent = await sendCode(email, code);
    if (!sent.ok) { await store.delete(codeKey(email)); return json(503, { error: sent.error === "EMAIL_NOT_CONFIGURED" ? "邮箱服务未配置（需在 Netlify 设置 RESEND_API_KEY 与 AUTH_FROM）" : "验证码邮件发送失败，请稍后重试", code: sent.error }, origin); }
    return json(200, { ok: true, message: "验证码已发送，请查收邮箱并在 10 分钟内输入" }, origin);
  }
  if (path === "/register/verify" && request.method === "POST") {
    const b = await read(); if (!b) return json(400, { error: "请求体不是合法 JSON" }, origin);
    const email = normEmail(b.email), code = String(b.code || "").trim();
    let rec = null; try { rec = await store.get(codeKey(email), { type: "json" }); } catch { rec = null; }
    if (!rec || rec.exp < Date.now()) return json(400, { error: "验证码已过期或不存在，请重新发送" }, origin);
    if (String(rec.code) !== code) return json(400, { error: "验证码错误" }, origin);
    const salt = crypto.randomBytes(16).toString("hex");
    const user = { email, nick: rec.nick || email.split("@")[0], salt, passHash: hashPw(rec.pw, salt), emailVerified: true, createdAt: Date.now() };
    await store.setJSON(userKey(email), user);
    await store.delete(codeKey(email));
    const token = await makeSession(email);
    return json(200, { ok: true, token, account: pub(user) }, origin);
  }
  if (path === "/login" && request.method === "POST") {
    const b = await read(); if (!b) return json(400, { error: "请求体不是合法 JSON" }, origin);
    const email = normEmail(b.email), pw = String(b.password || "");
    const u = await store.get(userKey(email), { type: "json" });
    if (!u || !u.emailVerified || u.passHash !== hashPw(pw, u.salt)) return json(401, { error: "邮箱或密码错误" }, origin);
    const token = await makeSession(email);
    return json(200, { ok: true, token, account: pub(u) }, origin);
  }
  if (path === "/me" && request.method === "GET") {
    const cur = await currentUser(request); if (!cur) return json(401, { error: "未登录或会话已过期" }, origin);
    return json(200, { ok: true, account: pub(cur.user) }, origin);
  }
  if (path === "/logout" && request.method === "POST") {
    const cur = await currentUser(request); if (cur) { try { await store.delete(sessKey(cur.token)); } catch {} }
    return json(200, { ok: true }, origin);
  }
  return json(404, { error: "接口不存在" }, origin);
};

export const config = { path: ["/api/auth/*"] };
