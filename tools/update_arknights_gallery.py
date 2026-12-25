# -*- coding: utf-8 -*-
"""从 BWIKI 回忆画集抓取明日方舟活动插图；排除集成战略，区分主线/支线。"""
import urllib.request, urllib.parse, json, re, html, pathlib, datetime, time, sys
API = "https://wiki.biligame.com/arknights/api.php?action=parse&page=%E5%9B%9E%E5%BF%86%E7%94%BB%E9%9B%86&prop=text&format=json"
OUT = pathlib.Path(__file__).resolve().parent.parent / "arknights-gallery-data.js"
ROGUE = ["傀影与猩红孤钻", "水月与深蓝之树", "沙中之火", "探索者的银凇止境", "萨卡兹的无终奇语", "岁的界园志异", "沉沦者的黑流树海", "集成战略"]
def fetch():
    req = urllib.request.Request(API, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://wiki.biligame.com/arknights/"})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            print("retry", i, e); time.sleep(3)
    raise SystemExit("fetch failed")
def clean(x): return html.unescape(re.sub("<[^>]+>", "", x)).strip().replace("[编辑]", "")
def fullurl(thumb):
    m = re.match(r"(https://patchwiki\.biligame\.com/images/arknights)/thumb/(.+?)/\d+px-[^/]+$", thumb)
    return (m.group(1) + "/" + m.group(2)) if m else thumb
def main():
    j = fetch(); t = j["parse"]["text"]["*"]
    parts = re.split(r"(<h[1-5][^>]*>.*?</h[1-5]>)", t, flags=re.S)
    groups = []; cur = None
    for part in parts:
        if re.match(r"<h[1-5]", part):
            name = clean(part)
            if name in ("目录",) or name in ("插曲CG", "别传CG", "特别行动CG", "其他行动CG"):
                cur = None; continue
            if any(k in name for k in ROGUE):
                cur = None; continue
            typ = "main" if re.search(r"第.*章|主线|主题曲", name) else "side"
            cur = {"name": name, "type": typ, "items": []}; groups.append(cur)
        elif cur is not None:
            for m in re.finditer(r'<img[^>]+alt="([^"]*)"[^>]+src="([^"]+)"', part):
                alt, src = html.unescape(m.group(1)), html.unescape(m.group(2))
                if "patchwiki.biligame.com" not in src: continue
                cur["items"].append({"a": alt, "t": src, "f": fullurl(src)})
    out = []
    for g in groups:
        seen = set(); items = []
        for it in g["items"]:
            k = it["a"] or it["t"]
            if k in seen: continue
            seen.add(k); items.append(it)
        if items: out.append({"name": g["name"], "type": g["type"], "items": items})
    data = {"source": "BWIKI 明日方舟 回忆画集（活动插图）", "url": "https://wiki.biligame.com/arknights/回忆画集",
            "generated": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M UTC+8"), "groups": out}
    OUT.write_text("window.__ARK_GALLERY__ = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print("groups=%d images=%d main=%d side=%d size=%d" % (len(out), sum(len(g["items"]) for g in out), sum(1 for g in out if g["type"] == "main"), sum(1 for g in out if g["type"] == "side"), OUT.stat().st_size))
if __name__ == "__main__":
    main()
