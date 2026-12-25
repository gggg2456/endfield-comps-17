# -*- coding: utf-8 -*-
"""抓取一图流公开礼包库（最新礼包）+ 物品参考价值，写入 arknights-packs-data.js。
礼包接口：https://backend.yituliu.cn/item/v5/store/pack
物品价值：一图流前端公开脚本中的 itemValue 表（失败时保留已有值）。
"""
import json, re, time, urllib.request, pathlib, datetime, sys

PACK_API = "https://backend.yituliu.cn/item/v5/store/pack"
JS_URL = "https://ark.yituliu.cn/assets/main-BVi-YoWW.js"
OUT = pathlib.Path(__file__).resolve().parent.parent / "arknights-packs-data.js"

def fetch(url, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def main():
    old = {}
    if OUT.exists():
        try:
            s = OUT.read_text(encoding="utf-8"); old = json.loads(s[s.index("=")+1:].strip().rstrip(";"))
        except Exception: old = {}
    packs = None
    try:
        j = json.loads(fetch(PACK_API).decode("utf-8"))
        if j.get("code") == 200 and isinstance(j.get("data"), list): packs = j["data"]
    except Exception as e:
        print("pack api fail:", e)
    if packs is None:
        print("no packs fetched, keeping old file"); sys.exit(1)
    values = dict(old.get("values") or {})
    try:
        js = fetch(JS_URL, 60).decode("utf-8", errors="replace")
        pat = re.compile(r'\{itemId:"([^"]+)",itemName:"([^"]*)",itemValue:([0-9.eE+-]+),itemValueAp:([0-9.eE+-]+)[^}]*\}')
        newvals = {}
        for iid, name, v, vap in pat.findall(js):
            try: newvals[iid] = {"name": name, "value": float(v), "ap": float(vap)}
            except Exception: pass
        if newvals: values.update(newvals)
    except Exception as e:
        print("values fetch fail, keep old:", e)
    out = {
        "source": "一图流公开礼包库（backend.yituliu.cn/item/v5/store/pack）+ 一图流物品参考价值",
        "generated": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M UTC+8"),
        "packs": packs,
        "values": values,
    }
    OUT.write_text("window.__ARK_PACKS__ = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    active = sum(1 for p in packs if number_end(p) > time.time() * 1000)
    print("packs=%d active=%d values=%d size=%d" % (len(packs), active, len(values), OUT.stat().st_size))

def number_end(p):
    try: return float(p.get("end") or 0)
    except Exception: return 0

if __name__ == "__main__":
    main()
