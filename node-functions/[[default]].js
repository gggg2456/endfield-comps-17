// EdgeOne Pages Node Functions：Web 标准 onRequest(context) 入口（唯一服务端入口）。
// 复用 server/skland-core.mjs；不依赖 Express / Node (req,res)，返回标准 Response。
import { createSklandCore } from "../server/skland-core.mjs";

const core = createSklandCore();

export async function onRequest(context) {
  const request = context && typeof context === "object" && context.request ? context.request : context;
  if (!request || typeof request !== "object" || typeof request.headers?.get !== "function") {
    return new Response(JSON.stringify({ error: "无效的请求上下文" }), { status: 500, headers: { "Content-Type": "application/json; charset=utf-8" } });
  }
  return core.handleWeb(request);
}
export default onRequest;
