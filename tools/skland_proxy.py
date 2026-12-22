#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""森空岛扫码同步后端代理（Python 标准库）。

前端只访问 /api/skland/*，不接触 skland 域名与凭证；凭证仅保存在服务端内存 session。

环境变量：
  SKLAND_QR_START_URL     二维码创建上游 URL（必填；公开登录接口）
  SKLAND_QR_STATUS_URL    二维码状态查询上游 URL，支持 {id} 占位（必填）
  SKLAND_BINDING_URL      绑定列表上游 URL（默认 zonai 公共接口）
  SKLAND_CARD_URL         终末地角色卡上游 URL（默认 zonai 公共接口）
  SKLAND_HOST / SKLAND_PORT 服务监听地址（默认 127.0.0.1:8787）
  SKLAND_ALLOW_ORIGIN     CORS 允许来源（默认 *；不携带 Cookie，仅 JSON 会话 id）
  SKLAND_SESSION_TTL      服务端 session 存活秒数（默认 600）

接口：
  POST /api/skland/qr/start                -> {sessionId, qrUrl|qrDataUrl}
  GET  /api/skland/qr/status?sessionId=... -> {status: pending|scanned|confirmed|expired|failed}
  POST /api/skland/sync   {sessionId}      -> {account, characters, weapons}
  POST /api/skland/clear  {sessionId}      -> {ok:true}
"""
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_BINDING = "https://zonai.skland.com/api/v1/game/player/binding"
DEFAULT_CARD = "https://zonai.skland.com/api/v1/game/endfield/card/detail"
TTL = int(os.environ.get("SKLAND_SESSION_TTL", "600") or "600")
SESSIONS = {}
CALL_LOG = []


def _cfg(name, default=""):
    return os.environ.get(name, default)


def _http_json(url, method="GET", headers=None, body=None, timeout=20):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    h = {"User-Agent": "EndfieldCompsSklandProxy/1.0", "Accept": "application/json"}
    h.update(headers or {})
    if data is not None:
        h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(raw)
            except ValueError:
                return r.status, {"raw": raw}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"raw": raw}


def _purge():
    now = time.time()
    for sid in list(SESSIONS):
        if now - SESSIONS[sid].get("created", now) > TTL:
            SESSIONS.pop(sid, None)


def _find(obj, keys):
    """深度优先查找第一个非空字段值。"""
    if isinstance(obj, dict):
        for k in keys:
            if obj.get(k) not in (None, ""):
                return obj[k]
        for v in obj.values():
            r = _find(v, keys)
            if r not in (None, ""):
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, keys)
            if r not in (None, ""):
                return r
    return None


def _list_details(obj):
    out = []
    def walk(x):
        if isinstance(x, dict):
            for k in ("chars", "characters", "charList", "operators", "roles"):
                v = x.get(k)
                if isinstance(v, list):
                    for it in v:
                        if isinstance(it, dict):
                            d = {}
                            for f in ("name", "charName", "displayName", "cnName", "file", "level", "elite", "eliteStage", "promotion", "riicSkills", "moodBase", "facilityLevel"):
                                if f in it and it[f] is not None and not isinstance(it[f], (dict,)):
                                    d[f] = it[f]
                            if d.get("name") or d.get("charName") or d.get("cnName"):
                                d["name"] = d.get("name") or d.get("charName") or d.get("cnName")
                                out.append(d)
                elif isinstance(v, dict):
                    walk(v)
            for v in x.values():
                if isinstance(v, dict):
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(obj)
    seen = set(); uniq = []
    for d in out:
        if d["name"] not in seen:
            seen.add(d["name"]); uniq.append(d)
    return uniq


def _list_names(obj, keys):
    out = []

    def walk(x):
        if isinstance(x, dict):
            for k in keys:
                v = x.get(k)
                if isinstance(v, list):
                    for it in v:
                        name = it if isinstance(it, str) else _find(it, ("name", "charName", "displayName", "cnName", "weaponName", "file", "id"))
                        if name and str(name) not in out:
                            out.append(str(name))
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(obj)
    return out


def _session(sid):
    _purge()
    return SESSIONS.get(sid)


def _qr_headers():
    h = {}
    cred = _cfg("SKLAND_QR_CRED")
    if cred:
        h["cred"] = cred
    return h


def start_qr():
    url = _cfg("SKLAND_QR_START_URL")
    if not url:
        return 503, {"error": "后端未配置森空岛扫码上游（SKLAND_QR_START_URL）"}
    method = _cfg("SKLAND_QR_START_METHOD", "POST")
    status, j = _http_json(url, method=method, headers=_qr_headers(), body={} if method != "GET" else None)
    if status >= 400 or not isinstance(j, dict):
        return 502, {"error": "扫码上游异常（HTTP %s）" % status}
    qr = _find(j, ("qrUrl", "qr_url", "qrDataUrl", "qr_data_url", "qrImage", "qr_image", "url"))
    up_id = _find(j, ("qrId", "qr_id", "sessionId", "session_id", "id", "token"))
    if not qr:
        return 502, {"error": "扫码上游未返回二维码"}
    sid = secrets.token_urlsafe(18)
    SESSIONS[sid] = {"created": time.time(), "qr_id": str(up_id or qr), "status": "pending", "token": None}
    out = {"sessionId": sid}
    if str(qr).startswith("data:image"):
        out["qrDataUrl"] = qr
    else:
        out["qrUrl"] = qr
    if _cfg("SKLAND_QR_START_URL").startswith("http"):
        # 保留上游返回的二维码图片字段（若有）
        if isinstance(j.get("data"), dict):
            for k in ("qrDataUrl", "qr_data_url", "qrImage", "qr_image"):
                if j["data"].get(k):
                    out["qrDataUrl" if "data" in k.lower() else "qrImage"] = j["data"][k]
    return 200, out


def poll_qr(sid):
    s = _session(sid)
    if not s:
        return 404, {"error": "会话不存在或已过期"}
    url_tpl = _cfg("SKLAND_QR_STATUS_URL")
    if not url_tpl:
        return 503, {"error": "后端未配置扫码状态上游（SKLAND_QR_STATUS_URL）"}
    url = url_tpl.replace("{id}", urllib.parse.quote(str(s.get("qr_id") or ""), safe=""))
    if "{id}" not in url_tpl:
        url += ("&" if "?" in url else "?") + "id=" + urllib.parse.quote(str(s.get("qr_id") or ""), safe="")
    status, j = _http_json(url, headers=_qr_headers())
    if status >= 400 or not isinstance(j, dict):
        s["status"] = "failed"
        return 502, {"error": "扫码状态上游异常（HTTP %s）" % status, "status": "failed"}
    raw = str(_find(j, ("status", "state", "scanStatus", "scan_status")) or "").lower()
    confirmed = raw in ("confirmed", "confirm", "success", "done", "authorized", "2") or bool(
        _find(j, ("cred", "token", "credential")))
    scanned = raw in ("scanned", "scan", "wait_confirm", "waitconfirm", "1") or bool(_find(j, ("scanned",)))
    expired = raw in ("expired", "expire", "timeout", "3")
    failed = raw in ("failed", "error", "cancel", "cancelled", "4")
    if confirmed:
        token = _find(j, ("cred", "token", "credential"))
        if not token:
            return 502, {"error": "上游已确认但未返回凭证", "status": "failed"}
        s["token"] = str(token)
        s["status"] = "confirmed"
    elif scanned:
        s["status"] = "scanned"
    elif expired:
        s["status"] = "expired"
    elif failed:
        s["status"] = "failed"
    else:
        s["status"] = "pending"
    return 200, {"status": s["status"], "message": "" if s["status"] in ("pending", "scanned") else s["status"]}


SENSITIVE_KEYS = ("cred", "token", "secret", "cookie", "authorization", "password", "session")


def _is_sensitive(k):
    kl = str(k).lower()
    return any(x in kl for x in SENSITIVE_KEYS)


def _flatten_fields(obj, out, depth=0):
    """按接口原字段名收集标量字段，跳过凭证/数组/对象；不猜测、不补默认值。"""
    if depth > 5 or not isinstance(obj, dict):
        return
    for k, v in obj.items():
        if _is_sensitive(k):
            continue
        if isinstance(v, dict):
            _flatten_fields(v, out, depth + 1)
        elif isinstance(v, list):
            continue
        elif v is not None and isinstance(v, (str, int, float, bool)):
            if k not in out and len(str(v)) <= 500:
                out[k] = v


def sync_account(sid):
    s = _session(sid)
    if not s:
        return 404, {"error": "会话不存在或已过期"}
    token = s.get("token")
    if not token:
        return 401, {"error": "尚未完成扫码授权"}
    headers = {"cred": token, "platform": _cfg("SKLAND_PLATFORM", "3"), "vName": _cfg("SKLAND_VNAME", "1.0.0")}
    binding_url = _cfg("SKLAND_BINDING_URL", DEFAULT_BINDING)
    status, bj = _http_json(binding_url, headers=headers)
    if status >= 400 or not isinstance(bj, dict):
        return 502, {"error": "森空岛账号接口异常（HTTP %s）" % status}
    code = bj.get("code")
    if code not in (None, 0):
        return 502, {"error": "森空岛账号接口返回错误（code=%s）" % code}
    # 绑定信息
    ef = None
    binding_root = bj.get("data") if isinstance(bj.get("data"), dict) else bj
    cands = []
    for key in ("list", "bindingList", "items"):
        v = binding_root.get(key) if isinstance(binding_root, dict) else None
        if isinstance(v, list):
            cands.extend(v)
    for it in cands:
        if isinstance(it, dict) and "endfield" in json.dumps(it, ensure_ascii=False).lower():
            ef = it
            break
    if ef is None and cands:
        ef = cands[0] if isinstance(cands[0], dict) else None
    ef = ef or {}
    role_id = ef.get("roleId") or ef.get("uid") or ef.get("defaultRoleId") or ""
    server_id = ef.get("serverId") or ef.get("channelMasterId") or ""
    account = {
        "nickname": _find(ef, ("nickname", "nickName", "roleName", "name")) or _find(bj, ("nickname", "nickName", "roleName")) or "",
        "uid": str(role_id or _find(bj, ("uid", "roleId", "hgUid")) or ""),
        "server": str(ef.get("serverName") or ef.get("server") or server_id or ""),
    }
    card_url = _cfg("SKLAND_CARD_URL", DEFAULT_CARD)
    sep = "&" if "?" in card_url else "?"
    card_url = card_url + sep + urllib.parse.urlencode({"roleId": role_id, "serverId": server_id})
    cstatus, cj = _http_json(card_url, headers=headers)
    if cstatus >= 400 or not isinstance(cj, dict):
        return 502, {"error": "终末地角色卡接口异常（HTTP %s）" % cstatus}
    if cj.get("code") not in (None, 0):
        return 502, {"error": "终末地角色卡接口返回错误（code=%s）" % cj.get("code")}
    data = cj.get("data") if isinstance(cj.get("data"), dict) else cj
    detail = data.get("detail") if isinstance(data.get("detail"), dict) else data
    if not account["nickname"]:
        account["nickname"] = str(_find(detail, ("nickname", "roleName", "name")) or "")
    chars = _list_names(detail, ("chars", "characters", "charList", "operators", "roles"))
    weapons = _list_names(detail, ("weapons", "weaponList", "weapon_list", "equipments", "equipment", "arms"))
    # 原样透传接口返回的标量字段（不含凭证/材料/背包），字段名不猜测；界面按存在与否渲染
    fields = {}
    for src in (bj, binding_root, ef, data, detail):
        _flatten_fields(src, fields)
    # 账号基础字段仅取接口已返回值；缺失保持缺失（前端显示 未知）
    for low_keys, name in ((("nickname", "nickName", "roleName"), "nickname"),
                           (("uid", "roleId", "hgUid"), "uid"),
                           (("serverName", "server"), "server"),
                           (("level", "accountLevel", "roleLevel", "lv"), "level")):
        v = _find(fields, low_keys)
        if v not in (None, "") and name not in account:
            account[name] = v
        if v not in (None, "") and name == "level":
            account["level"] = v
    account = {k: v for k, v in account.items() if v not in (None, "")}
    op_details = _list_details(detail)
    fac_levels = {}
    fl = _find(detail, ("facilityLevels", "facility_levels", "facilityLevel"))
    if isinstance(fl, dict):
        for k, v in fl.items():
            if isinstance(v, (int, float, str)):
                fac_levels[k] = v
    # 明确不请求材料/基质/背包接口
    out = {"account": account, "fields": fields, "characters": chars, "weapons": weapons}
    if op_details:
        out["operatorDetails"] = op_details
    if fac_levels:
        out["facilityLevels"] = fac_levels
    return 200, out


def clear_session(sid):
    _purge()
    SESSIONS.pop(sid, None)
    return 200, {"ok": True}


class Handler(BaseHTTPRequestHandler):
    server_version = "SklandProxy/1.0"

    def log_message(self, fmt, *args):  # 不打印请求体/凭证
        sys.stderr.write("[skland-proxy] " + (fmt % args) + "\n")

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", _cfg("SKLAND_ALLOW_ORIGIN", "*"))
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Cache-Control", "no-store")

    def _send(self, status, obj):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self._cors()
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(min(n, 65536)).decode("utf-8", "replace") or "{}")
        except ValueError:
            return None

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/api/skland/qr/status":
            sid = (q.get("sessionId") or [""])[0]
            code, obj = poll_qr(sid)
            self._send(code, obj); return
        if u.path == "/api/skland/health":
            self._send(200, {"ok": True}); return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        body = self._body()
        if body is None:
            self._send(400, {"error": "请求体不是合法 JSON"}); return
        if u.path == "/api/skland/qr/start":
            code, obj = start_qr(); self._send(code, obj); return
        if u.path == "/api/skland/sync":
            code, obj = sync_account(str(body.get("sessionId") or "")); self._send(code, obj); return
        if u.path == "/api/skland/token":
            cred = str(body.get("cred") or "").strip()
            if not cred:
                self._send(400, {"error": "缺少凭证"}); return
            sid = secrets.token_urlsafe(18)
            SESSIONS[sid] = {"created": time.time(), "qr_id": "", "status": "confirmed", "token": cred}
            code, obj = sync_account(sid)
            if code != 200:
                SESSIONS.pop(sid, None); self._send(code, obj); return
            obj = dict(obj); obj["sessionId"] = sid
            self._send(200, obj); return
        if u.path == "/api/skland/clear":
            code, obj = clear_session(str(body.get("sessionId") or "")); self._send(code, obj); return
        self._send(404, {"error": "not found"})


def make_server(host=None, port=None):
    host = host or _cfg("SKLAND_HOST", "127.0.0.1")
    port = int(port if port is not None else _cfg("SKLAND_PORT", "8787"))
    return ThreadingHTTPServer((host, port), Handler)


def main():
    srv = make_server()
    print("skland proxy listening on http://%s:%s" % srv.server_address)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
