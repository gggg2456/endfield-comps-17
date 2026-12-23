// EdgeOne 服务端检测占位入口：仅用于让平台识别存在 Node/Functions 后端。
// 真正的森空岛代理在 node-functions/[[default]].js；请将 EdgeOne 路由指向 node-functions。
function handler(req, res) {
  const payload = JSON.stringify({ error: "服务端入口未启用，请使用 node-functions/[[default]].js", code: "SERVER_HANDLER_PLACEHOLDER" });
  if (res && typeof res.writeHead === "function") {
    res.writeHead(503, { "Content-Type": "application/json; charset=utf-8", "Content-Length": Buffer.byteLength(payload), "Cache-Control": "no-store" });
    res.end(payload);
    return;
  }
  if (typeof Response !== "undefined") {
    return new Response(payload, { status: 503, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" } });
  }
  return { statusCode: 503, body: payload };
}
export default handler;
export const onRequest = handler;
