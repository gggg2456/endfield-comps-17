// Cloudflare Worker 薄转发：真正的扫码/签名/设备 dId 在 server/skland-proxy.mjs（复用 skland-kit 真实设备方案）。
// 配置环境变量 SKLAND_BACKEND_URL 指向已部署的 Node 后端；未配置时返回中性 503，不做随机 dId 或假签名。
export default {
  async fetch(request, env, ctx) {
    const origin = request.headers.get("Origin") || "";
    const allow = origin === "https://gggg2456.github.io" || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin) ? origin : "";
    const cors = { "Access-Control-Allow-Origin": allow, "Access-Control-Allow-Headers": "Content-Type, Accept", "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Cache-Control": "no-store" };
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    const base = (env.SKLAND_BACKEND_URL || "").replace(/\/$/, "");
    if (!base) return Response.json({ error: "未配置森空岛后端代理" }, { status: 503, headers: cors });
    const url = new URL(request.url);
    const target = base + url.pathname + url.search;
    const resp = await fetch(target, { method: request.method, headers: request.headers, body: request.method === "GET" ? undefined : request.body });
    const headers = new Headers(resp.headers); Object.entries(cors).forEach(([k, v]) => headers.set(k, v));
    return new Response(resp.body, { status: resp.status, headers });
  }
};
