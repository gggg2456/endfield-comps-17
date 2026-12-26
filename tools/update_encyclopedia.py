# -*- coding: utf-8 -*-
"""更新百科全书数据：明日方舟敌人（PRTS enemy_handbook_table）+ 终末地敌人/设备（BWIKI zmd 敌对图鉴/设备图鉴）。"""
import urllib.request, urllib.parse, json, re, html, pathlib, datetime, time
ROOT = pathlib.Path(__file__).resolve().parent.parent

def get(url, headers=None, timeout=40):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers=headers or {"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:
            print("retry", i, url[:60], e); time.sleep(2)
    return ""

def ark_enemies():
    raw = get("https://torappu.prts.wiki/gamedata/latest/excel/enemy_handbook_table.json")
    if not raw: return None
    j = json.loads(raw); data = j.get("enemyData") or {}
    seen = {}; out = []
    for k, v in data.items():
        if v.get("hideInHandbook") or not v.get("name"): continue
        nm = v["name"]
        if nm in seen: continue
        seen[nm] = 1
        ab = v.get("ability") or " / ".join([a.get("text", "") for a in (v.get("abilityList") or [])])
        out.append({"id": v.get("enemyId"), "name": nm, "index": v.get("enemyIndex") or "", "level": v.get("enemyLevel") or "", "desc": v.get("description") or "", "ability": ab, "damage": v.get("damageType") or []})
    out.sort(key=lambda x: x["index"] or "zzz")
    return {"source": "PRTS enemy_handbook_table（游戏数据）+ ArknightsGameResource 敌人图片", "url": "https://prts.wiki/", "generated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "items": out}

def strip(x): return html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", x))).strip()

def ef_page(title):
    u = "https://wiki.biligame.com/zmd/api.php?action=parse&page=" + urllib.parse.quote(title) + "&prop=text&format=json"
    raw = get(u, {"User-Agent": "Mozilla/5.0", "Referer": "https://wiki.biligame.com/zmd/"})
    if not raw: return []
    try:
        t = json.loads(raw)["parse"]["text"]["*"]
    except Exception:
        return []
    items = []; seen = set()
    for m in re.finditer(r"<img[^>]+>", t):
        tag = m.group(0); wm = re.search(r'width="(\d+)"', tag); w = int(wm.group(1)) if wm else 0
        alt = re.search(r'alt="([^"]*)"', tag); src = re.search(r'src="([^"]+)"', tag)
        if w < 40 or not alt or not src: continue
        nm = re.sub(r"^物品\s*", "", re.sub(r"\.png$", "", html.unescape(alt.group(1))))
        if nm in seen: continue
        seen.add(nm)
        img = re.sub(r"/\d+px-", "/150px-", html.unescape(src.group(1)))
        end = t.find("</tr>", m.end()); seg = t[m.end(): (end if end > 0 and end - m.end() < 1500 else m.end() + 900)]
        pre = t[max(0, m.start() - 500):m.start()]; lk = re.findall(r'href="([^"]+)"', pre); link = ""
        if lk:
            l = html.unescape(lk[-1]); link = "https://wiki.biligame.com" + l if l.startswith("/") else l
        items.append({"name": nm, "img": img, "desc": strip(seg)[:260], "link": link})
    return items

def main():
    ark = ark_enemies()
    if ark:
        (ROOT / "arknights-enemy-data.js").write_text("window.__ARK_ENEMY__ = " + json.dumps(ark, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
        print("ark enemies", len(ark["items"]))
    en = ef_page("敌对图鉴"); dv = ef_page("设备图鉴")
    if en or dv:
        out = {"source": "BWIKI 终末地 Wiki：敌对图鉴 / 设备图鉴", "url": "https://wiki.biligame.com/zmd/敌对图鉴", "generated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "enemies": en, "devices": dv}
        (ROOT / "endfield-encyclopedia-data.js").write_text("window.__EF_ENCYCLOPEDIA__ = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
        print("endfield enemies", len(en), "devices", len(dv))

if __name__ == "__main__":
    main()
