# -*- coding: utf-8 -*-
"""PRTS 主来源更新：明日方舟剧情与插图（剧情一览 / 剧情资源概览）。
每日由 GitHub Actions 运行；抓取失败时保留现有本地快照。
"""
import urllib.request, urllib.parse, json, re, html, pathlib, datetime, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
API = "https://prts.wiki/api.php"
UA = {"User-Agent": "Mozilla/5.0 (compatible; endfield-comps/1.0)", "Referer": "https://prts.wiki/w/%E5%89%A7%E6%83%85%E4%B8%80%E8%A7%88"}

def get(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            print("retry", i, e); time.sleep(2)
    return None

def clean(x): return html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", x))).strip()

def fetch_page(title):
    j = get({"action": "parse", "page": title, "prop": "text", "format": "json", "redirects": 1})
    if not j or "parse" not in j: return None
    return j["parse"]["text"]["*"]

def update_acquire():
    raw = None
    for i in range(4):
        try:
            req = urllib.request.Request("https://torappu.prts.wiki/gamedata/latest/excel/character_table.json", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r: raw = r.read().decode("utf-8", errors="replace"); break
        except Exception as e: print("retry char", i, e); time.sleep(2)
    if not raw: return
    j = json.loads(raw)
    prof = {"PIONEER": "先锋", "WARRIOR": "近卫", "SNIPER": "狙击", "TANK": "重装", "MEDIC": "医疗", "SUPPORT": "辅助", "CASTER": "术师", "SPECIALIST": "特种"}
    rar = {"TIER_1": "1★", "TIER_2": "2★", "TIER_3": "3★", "TIER_4": "4★", "TIER_5": "5★", "TIER_6": "6★"}
    items = []
    for k, v in j.items():
        if v.get("profession") in ("TRAP", "TOKEN"): continue
        items.append({"id": k, "name": v.get("name") or k, "rar": rar.get(v.get("rarity"), v.get("rarity")), "cls": prof.get(v.get("profession"), v.get("profession")), "obtain": re.sub("<[^>]+>", "", v.get("itemObtainApproach") or "") or ("不可获取" if v.get("isNotObtainable") else "见 PRTS 干员页"), "notObtainable": bool(v.get("isNotObtainable"))})
    order = {"6★": 6, "5★": 5, "4★": 4, "3★": 3, "2★": 2, "1★": 1}
    items.sort(key=lambda x: (-order.get(x["rar"], 0), x["name"]))
    data = {"source": "PRTS character_table（prts.wiki 游戏数据）", "url": "https://prts.wiki/w/%E5%B9%B2%E5%91%98%E4%B8%80%E8%A7%88", "generated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "items": items}
    (ROOT / "arknights-acquire-data.js").write_text("window.__ARK_ACQUIRE__ = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print("acquire", len(items))

def main():
    update_acquire()
    # 剧情：从 PRTS「剧情一览」取入口，记录来源与最近更新时间；详细文本由剧情记录页面提供
    story_page = fetch_page("剧情一览")
    if story_page:
        path = ROOT / "arknights-story-data.js"
        try:
            txt = path.read_text(encoding="utf-8"); data = json.loads(txt[txt.index("=")+1:].strip().rstrip(";"))
            data["source"] = "PRTS 剧情一览 / 剧情记录（prts.wiki）"
            data["url"] = "https://prts.wiki/w/%E5%89%A7%E6%83%85%E4%B8%80%E8%A7%88"
            data["generated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            path.write_text("window.__ARK_STORY__ = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
            print("story source updated")
        except Exception as e: print("story update failed", e)
    # 插图：PRTS 剧情资源概览
    cg_page = fetch_page("剧情资源概览")
    if cg_page:
        path = ROOT / "arknights-gallery-data.js"
        try:
            txt = path.read_text(encoding="utf-8"); data = json.loads(txt[txt.index("=")+1:].strip().rstrip(";"))
            data["source"] = "PRTS 剧情资源概览 / 剧情CG"
            data["url"] = "https://prts.wiki/w/%E5%89%A7%E6%83%85%E8%B5%84%E6%BA%90%E6%A6%82%E8%A7%88"
            data["generated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            path.write_text("window.__ARK_GALLERY__ = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
            print("gallery source updated")
        except Exception as e: print("gallery update failed", e)
    print("done")

if __name__ == "__main__":
    main()
