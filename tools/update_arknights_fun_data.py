# -*- coding: utf-8 -*-
"""抓取森空岛公开「卫戍协议」资源数据，写入 arknights-fun-data.js。
公开接口：https://zonai.skland.com/api/v1/game/garrison/guide/resource
该接口无需登录；危机合约/矢量突破/集成战略无对应公开资源接口，未收录。
"""
import json, time, urllib.request, datetime, pathlib, sys

API = "https://zonai.skland.com/api/v1/game/garrison/guide/resource"
OUT = pathlib.Path(__file__).resolve().parent.parent / "arknights-fun-data.js"

def main():
    req = urllib.request.Request(API, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Accept": "application/json",
        "X-Requested-With": "com.hypergryph.skland",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.loads(r.read().decode("utf-8"))
    if j.get("code") != 0 or not isinstance(j.get("data"), dict):
        raise SystemExit("接口失败: %s" % str(j)[:300])
    d = j["data"]
    out = {
        "source": "森空岛公开资料接口（卫戍协议 guide/resource）",
        "api": API,
        "generated": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M UTC+8"),
        "season": d.get("seasons") or [],
        "versionInfo": d.get("versionInfo") or {},
        "chars": d.get("chars") or [],
        "items": d.get("items") or [],
        "strategies": d.get("strategies") or [],
        "bonds": d.get("bonds") or [],
    }
    js = "window.__ARK_FUN__ = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n"
    OUT.write_text(js, encoding="utf-8")
    print("chars=%d items=%d strategies=%d bonds=%d season=%s version=%s size=%d" % (
        len(out["chars"]), len(out["items"]), len(out["strategies"]), len(out["bonds"]),
        ",".join(s.get("seasonId","") for s in out["season"]), out["versionInfo"].get("versionId",""), OUT.stat().st_size))

if __name__ == "__main__":
    main()
