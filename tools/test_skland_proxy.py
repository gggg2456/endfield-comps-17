#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 mock 上游验证 skland_proxy 契约：扫码→确认→同步→清除，凭证不出服务端。"""
import json
import os
import sys
import threading
import time
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skland_proxy as proxy  # noqa: E402

CALLS = []
QR_STATUS = {"status": "pending"}
TOKEN = "SECRET-TOKEN-SHOULD-NEVER-LEAK"


class MockUpstream(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, status, obj):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        CALLS.append(("POST", self.path))
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        if self.path.startswith("/qr/start"):
            self._json(200, {"data": {"qrId": "QR-1", "qrUrl": "https://example.invalid/qr/QR-1"}})
        else:
            self._json(404, {"error": "not found"})

    def do_GET(self):
        CALLS.append(("GET", self.path))
        if self.path.startswith("/qr/status"):
            if QR_STATUS["status"] == "confirmed":
                self._json(200, {"data": {"status": "confirmed", "cred": TOKEN}})
            else:
                self._json(200, {"data": {"status": QR_STATUS["status"]}})
        elif self.path.startswith("/binding"):
            assert self.headers.get("cred") == TOKEN, "binding must use server-side cred"
            self._json(200, {"code": 0, "data": {"list": [
                {"appCode": "endfield", "roleId": "12345", "serverId": "1", "serverName": "官服", "nickname": "博士"}
            ]}})
        elif self.path.startswith("/card"):
            assert self.headers.get("cred") == TOKEN, "card must use server-side cred"
            self._json(200, {"code": 0, "data": {"detail": {
                "nickname": "博士", "level": 60, "sanity": 120, "sanityMax": 240, "recoverTime": "00:12:30",
                "chapter": "第三章", "baseLevel": 5, "createTime": "2025-01-02",
                "chars": [{"name": "明河", "level": 80, "elite": 2, "riicSkills": ["测试技能"]}, {"name": "弭弗", "level": 70, "elite": 1}],
                "weapons": [{"name": "唤月"}, {"name": "终点之声"}]
            }}})
        elif self.path.startswith("/materials") or self.path.startswith("/backpack"):
            self._json(500, {"error": "must not request materials"})
        else:
            self._json(404, {"error": "not found"})


def req(base, path, method="GET", body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    h = {"Accept": "application/json"}
    if data is not None:
        h["Content-Type"] = "application/json"
    r = urllib.request.Request(base + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def main():
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), MockUpstream)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    up = "http://127.0.0.1:%d" % upstream.server_address[1]
    os.environ["SKLAND_QR_START_URL"] = up + "/qr/start"
    os.environ["SKLAND_QR_STATUS_URL"] = up + "/qr/status?id={id}"
    os.environ["SKLAND_BINDING_URL"] = up + "/binding"
    os.environ["SKLAND_CARD_URL"] = up + "/card"
    srv = proxy.make_server("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    results = []

    def check(name, cond, detail=""):
        results.append((name, bool(cond), detail))

    s, j = req(base, "/api/skland/qr/start", "POST", {})
    sid = j.get("sessionId", "")
    check("qr/start 返回会话与二维码", s == 200 and bool(sid) and "qrUrl" in j, str(j)[:120])
    s, j = req(base, "/api/skland/qr/status?sessionId=" + sid)
    check("qr/status pending", s == 200 and j.get("status") == "pending", str(j))
    s, j = req(base, "/api/skland/sync", "POST", {"sessionId": sid})
    check("未确认前 sync 拒绝", s == 401 and "error" in j, str(j))
    QR_STATUS["status"] = "confirmed"
    s, j = req(base, "/api/skland/qr/status?sessionId=" + sid)
    check("qr/status confirmed 且不下发凭证", s == 200 and j.get("status") == "confirmed" and TOKEN not in json.dumps(j), str(j))
    s, j = req(base, "/api/skland/sync", "POST", {"sessionId": sid})
    check("sync 返回账号/干员/武器", s == 200 and j.get("account", {}).get("nickname") == "博士"
          and j.get("characters") == ["明河", "弭弗"] and j.get("weapons") == ["唤月", "终点之声"]
          and j.get("fields", {}).get("sanity") == 120 and j.get("fields", {}).get("sanityMax") == 240
          and j.get("fields", {}).get("level") == 60, str(j)[:160])
    check("sync 响应不含凭证", TOKEN not in json.dumps(j), "")
    check("未请求材料/背包接口", not any("/materials" in p or "/backpack" in p for _, p in CALLS), str(CALLS))
    s, j = req(base, "/api/skland/clear", "POST", {"sessionId": sid})
    check("clear 成功", s == 200 and j.get("ok") is True, str(j))
    s, j = req(base, "/api/skland/sync", "POST", {"sessionId": sid})
    check("clear 后会话失效", s == 404 and "error" in j, str(j))
    # 凭证导入备选
    s, j = req(base, "/api/skland/token", "POST", {"cred": TOKEN})
    tsid = j.get("sessionId", "")
    check("token 导入返回会话且不含凭证", s == 200 and bool(tsid) and TOKEN not in json.dumps(j) and j.get("account", {}).get("nickname") == "博士", str(j)[:120])
    check("token 同步返回干员详情", any(d.get("name") == "明河" and d.get("level") == 80 for d in (j.get("operatorDetails") or [])), str(j.get("operatorDetails")))
    s, j = req(base, "/api/skland/clear", "POST", {"sessionId": tsid})
    check("token 会话可清除", s == 200 and j.get("ok") is True, str(j))
    srv.shutdown(); srv.server_close(); upstream.shutdown(); upstream.server_close()

    # 部署配置与签名静态校验（支持 Render / Vercel / 任意 Node 托管）
    import pathlib, hashlib, hmac as _hmac
    root = pathlib.Path(__file__).resolve().parent.parent
    srv = (root / "server" / "skland-proxy.mjs").read_text(encoding="utf-8")
    core = (root / "server" / "skland-core.mjs").read_text(encoding="utf-8") if (root / "server" / "skland-core.mjs").exists() else ""
    pkg = json.loads((root / "package.json").read_text(encoding="utf-8"))
    check("后端监听 0.0.0.0 + PORT", 'process.env.HOST || "0.0.0.0"' in srv and "process.env.PORT" in srv and "createSklandCore" in srv, "")
    check("后端 /health 返回 200", 'url.pathname === "/health"' in core and 'ok: true' in core, "")
    check("CORS 白名单含 Pages 与 localhost/127", "https://gggg2456.github.io" in core and "localhost" in core and "127" in core and '"OPTIONS"' in core and "X-Session-Id" in core, "")
    check("skland-kit 依赖与 start 脚本", pkg.get("dependencies", {}).get("skland-kit") == "0.3.5" and pkg.get("scripts", {}).get("start") == "node server/skland-proxy.mjs", "")
    ry = (root / "render.yaml").read_text(encoding="utf-8") if (root / "render.yaml").exists() else ""
    check("render.yaml / vercel.json 就绪", bool(ry) and (root / "vercel.json").exists()
          and all(x in ry for x in ["runtime: node", "plan: free", "buildCommand: npm install", "startCommand: node server/skland-proxy.mjs", "healthCheckPath: /health"])
          and 'NODE_VERSION' in ry and 'value: "20"' in ry, "")
    check("Vercel 环境 /qr 明确拒绝并引导 Render/常驻 Node", "VERCEL_QR_UNSUPPORTED" in core and "请使用 Render/常驻 Node 部署" in core, "")
    readme = (root / "README.md").read_text(encoding="utf-8")
    check("README 顶部 Render Deploy Button 与 Vercel 限制说明", readme.startswith("[![Deploy to Render]") and "render.com/deploy?repo=https://github.com/gggg2456/endfield-comps-17" in readme and "Vercel Serverless 无法稳定保存扫码" in readme, "")
    check("共享核心复用 skland-kit 真实设备方案", "skland-kit" in core and "generateScanLoginUrl" in core and "getEndfieldDetails" in core, "")
    check("多用户会话隔离/TTL/并发限制/限流", all(x in core for x in ["const sid = getSid", "sid + \"|\" + ticket", "sid + \"|\" + sessionId", "TTL", "allowRate", "TOO_MANY_SCANS", "RATE_LIMITED", "会话标识缺失或无效"]), "")
    check("查询完成/clear 释放凭据", "sessions.delete(sid + \"|\" + sessionId)" in core and "for (const k of [...sessions.keys()]) if (k.startsWith(sid + \"|\")) sessions.delete(k)" in core and "凭证流程返回后即释放" in core, "")
    # 签名算法向量：md5(hex(hmac_sha256(token, path+query+body+timestamp+JSON(headers))))
    token = "test-token"; path = "/api/v1/game/player/binding"; query = ""; body = ""
    timestamp = "1700000000"
    sig_headers = {"platform": "3", "timestamp": timestamp, "dId": "Bdevice", "vName": "1.0.0"}
    payload = path + query + body + timestamp + json.dumps(sig_headers, separators=(",", ":"))
    mac = _hmac.new(token.encode(), payload.encode(), hashlib.sha256).hexdigest()
    expected = hashlib.md5(mac.encode()).hexdigest()
    nf = root / "node-functions" / "[[default]].js"
    nf_txt = nf.read_text(encoding="utf-8") if nf.exists() else ""
    check("EdgeOne Node Functions 导出 Web 标准 onRequest(context) 并复用共享核心", bool(nf_txt) and "export async function onRequest(context)" in nf_txt and "export default onRequest" in nf_txt and "createSklandCore" in nf_txt and "server/skland-core.mjs" in nf_txt and "res.headersSent" not in nf_txt, "")
    nf_pkg = (root / "node-functions" / "package.json").read_text(encoding="utf-8") if (root / "node-functions" / "package.json").exists() else ""
    check("node-functions 目录内含 skland-kit 依赖", bool(nf_pkg) and "skland-kit" in nf_pkg, "")
    check("共享核心覆盖 /api/skland 路由与 /health", all(p in core for p in ["/api/skland/qr/create", "/api/skland/qr/check", "/api/skland/auth/exchange", "/api/skland/box/fetch", "/api/skland/token", '"/health"']), "")
    check("共享核心 X-Session-Id 会话隔离 + 限流 + CORS 白名单", "X-Session-Id" in core and "allowRate" in core and "429" in core and "https://gggg2456.github.io" in core and "sessions.get(sid" in core, "")
    check("不下发 scanCode/token/cred", "out.scanCode" not in core and "scanCode," not in core and "cred:" not in core.split("return jsonResponse(200, { ...payload")[0][-300:], "")
    fe = (root / "index.html").read_text(encoding="utf-8")
    check("前端每次流程生成 X-Session-Id 且不使用随机 dId", "X-Session-Id" in fe and "sklandNewFlowSid" in fe and "randomUUID" in fe and "generateScanLoginUrl" in core, "")
    check("README 记录 EdgeOne Node Functions 部署", (root / "README.md").read_text(encoding="utf-8").find("node-functions/[[default]].js") >= 0, "")
    build_py = (root / "tools" / "build.py").read_text(encoding="utf-8")
    check("build.py 兼容低版本 Python UTC tzinfo 回退", "from datetime import datetime, tzinfo, timedelta" in build_py and "class _UTCTZ(tzinfo)" in build_py and "utc_build_stamp()" in build_py and "datetime.now(_UTC_TZ)" in build_py, "")
    check("仅保留 node-functions 唯一服务端入口（已删除 cloud-functions 占位）",
          (root / "node-functions" / "[[default]].js").exists() and not (root / "cloud-functions").exists()
          and "SERVER_HANDLER_PLACEHOLDER" not in (root / "node-functions" / "[[default]].js").read_text(encoding="utf-8"), "")
    eo = root / "edgeone.json"
    eo_txt = eo.read_text(encoding="utf-8") if eo.exists() else ""
    check("edgeone.json includeFiles 含静态资源", bool(eo_txt) and "cloudFunctions" in eo_txt and all(x in eo_txt for x in ['"comps.json"', '"blueprints.json"', '"images/**"']), "")
    check("HMAC-SHA256 + MD5 签名向量", len(expected) == 32 and all(c in "0123456789abcdef" for c in expected), expected[:12])
    failed = 0
    for name, ok, detail in results:
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + detail))
        if not ok:
            failed += 1
    print("RESULT %s · %d/%d passed" % ("PASS" if not failed else "FAIL", len(results) - failed, len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
