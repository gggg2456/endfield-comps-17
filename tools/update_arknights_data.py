#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自动更新 arknights-data.js：PRTS 最新 gamedata + 一图流公开掉落统计/活动商店。
由 GitHub Actions 定时运行，也可手动运行：python tools/update_arknights_data.py
"""
import json, os, re, hashlib, urllib.parse, urllib.request, collections, sys, time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "arknights-data.js")
UA = {"User-Agent": "Mozilla/5.0 (compatible; endfield-comps-17/1.0)"}

def get_json(url, timeout=120):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def fetch_prts(name):
    return get_json("https://torappu.prts.wiki/gamedata/latest/excel/%s.json" % name)

def avatar_url(name):
    fn = "头像_" + name + ".png"
    h = hashlib.md5(fn.encode("utf-8")).hexdigest()
    return "https://media.prts.wiki/%s/%s/%s" % (h[0], h[:2], urllib.parse.quote(fn))

PROF = {"PIONEER": "先锋", "WARRIOR": "近卫", "SNIPER": "狙击", "TANK": "重装", "MEDIC": "医疗", "SUPPORT": "辅助", "CASTER": "术师", "SPECIAL": "特种"}
ROOM = {"CONTROL": "控制中枢", "TRADING": "贸易站", "MANUFACTURE": "制造站", "POWER": "发电站", "DORMITORY": "宿舍", "MEETING": "会客室", "HIRE": "办公室", "TRAINING": "训练室", "WORKSHOP": "加工站"}
PHASE_LABEL = {"PHASE_0": "初始", "PHASE_1": "E1", "PHASE_2": "E2", "PHASE_3": "E3", "PHASE_4": "E4"}

def strip_tags(s):
    s = re.sub(r"<@[^>]+>", "", s or "")
    return re.sub(r"\s+", " ", s.replace("</>", "")).strip()

def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stdout, "reconfigure") else None
    print("[update] fetching PRTS gamedata ...")
    char_table = fetch_prts("character_table")
    building = fetch_prts("building_data")
    item_table = fetch_prts("item_table")
    skill_table = fetch_prts("skill_table")
    gacha_table = fetch_prts("gacha_table")
    stage_table = fetch_prts("stage_table")
    print("[update] fetching yituliu matrix/activity ...")
    matrix = get_json("https://cos.yituliu.cn/arknights/stage-drop/matrix.json")["matrix"]
    try:
        act_store = get_json("https://backend.yituliu.cn/item/v5/store/activity").get("data", [])
    except Exception as exc:
        print("[update] activity store failed:", exc); act_store = []

    old = {}
    if os.path.exists(OUT):
        try:
            raw = open(OUT, encoding="utf-8").read()
            old = json.loads(raw.split("=", 1)[1].rstrip().rstrip(";"))
        except Exception:
            old = {}

    it_items = {str(v.get("itemId")): v for v in item_table["items"].values() if v.get("itemId")}
    buffs = building.get("buffs", {}); bchars = building.get("chars", {})
    operators, used_items = [], set()
    for cid, c in char_table.items():
        if not isinstance(c, dict) or not str(cid).startswith("char_"):
            continue
        name = c.get("name")
        if not name:
            continue
        prof_code = c.get("profession")
        if prof_code not in PROF:
            continue
        rar = str(c.get("rarity", "")).replace("TIER_", "")
        rarity = int(rar) if rar.isdigit() else 0
        # base skills
        base = []
        bc = bchars.get(cid, {})
        for group in bc.get("buffChar", []) or []:
            for bd in group.get("buffData", []) or []:
                buff = buffs.get(bd.get("buffId"))
                if not buff:
                    continue
                room = ROOM.get(buff.get("roomType"))
                if not room:
                    continue
                unlock = PHASE_LABEL.get(((bd.get("cond") or {}).get("phase") or "PHASE_0"), "初始")
                base.append({"name": buff.get("buffName") or "", "room": room, "desc": strip_tags(buff.get("description") or ""), "unlock": unlock})
        # promotion
        phases = c.get("phases") or []
        promo = []
        for ph in phases[1:3]:
            costs = ph.get("evolveCost") or []
            arr = [[str(x.get("id")), int(x.get("count") or 0)] for x in costs if x.get("id")]
            promo.append(arr)
            used_items.update(x[0] for x in arr)
        # skills + mastery
        skills = []
        for sk in c.get("skills") or []:
            sid = sk.get("skillId") or ""
            st = skill_table.get(sid, {})
            levels = st.get("levels") or []
            sname = (levels[0].get("name") if levels else None) or st.get("skillId") or sid
            mastery = []
            for cond in sk.get("levelUpCostCond") or []:
                cost = [[str(x.get("id")), int(x.get("count") or 0)] for x in (cond.get("levelUpCost") or []) if x.get("id")]
                used_items.update(x[0] for x in cost)
                mastery.append({"time": int(cond.get("lvlUpTime") or 0), "cost": cost})
            skills.append({"id": sid, "name": sname, "mastery": mastery})
        operators.append({"id": cid, "name": name, "rarity": rarity, "profession": PROF[prof_code], "base": base, "promo": promo, "skills": skills, "avatar": avatar_url(name)})
    # items = previous items + referenced items (keeps old ids, picks up new materials)
    item_ids = set(str(k) for k in (old.get("items") or {}).keys()) | used_items
    items = {}
    for iid in sorted(item_ids):
        it = it_items.get(iid)
        if it:
            items[iid] = it.get("name") or (old.get("items") or {}).get(iid) or iid
        else:
            items[iid] = (old.get("items") or {}).get(iid) or iid

    # public recruitment from latest gacha_table + character tags
    tag_names = [t.get("tagName") for t in (gacha_table.get("gachaTags") or []) if t.get("tagName")]
    tag_set = set(tag_names)
    ct_by_name = {c.get("name"): c for c in char_table.values() if isinstance(c, dict) and c.get("name")}
    detail = (gacha_table.get("recruitDetail") or "").replace("\\n", "\n")
    recruit = []
    for m in re.finditer(r"(★{5,6})\s*\n(.*?)(?=\n-{5,}|\Z)", detail, re.S):
        stars = len(m.group(1)); block = m.group(2)
        for raw_name in block.split("/"):
            nm = strip_tags(raw_name.replace("<@rc.eml>", "").replace("</>", ""))
            nm = nm.strip()
            if not nm:
                continue
            c = ct_by_name.get(nm)
            if not c:
                continue
            prof = PROF.get(c.get("profession"))
            if not prof:
                continue
            tags = [prof + "干员"]
            pos = c.get("position") or ""
            if pos == "MELEE": tags.append("近战位")
            elif pos == "RANGED": tags.append("远程位")
            for t in c.get("tagList") or []:
                if t in tag_set and t not in tags: tags.append(t)
            rtag = "高级资深干员" if stars >= 6 else "资深干员"
            if rtag in tag_set and rtag not in tags: tags.append(rtag)
            tags = [t for t in tags if t in tag_set]
            recruit.append({"name": nm, "rarity": stars, "tags": tags, "line": rtag})
    # de-dupe recruit by name
    seen_r = set(); rec2 = []
    for r in recruit:
        if r["name"] in seen_r: continue
        seen_r.add(r["name"]); rec2.append(r)
    recruit = rec2

    # stage recommendations (permanent stages, latest matrix record, min 100 samples)
    best = {}
    for r in matrix:
        sid = r.get("stageId"); iid = str(r.get("itemId"))
        ts = r.get("end") or r.get("start") or 0
        if not sid or iid not in items: continue
        k = (sid, iid)
        if k not in best or ts > best[k][0]: best[k] = (ts, r)
    per = collections.defaultdict(list)
    stages_all = stage_table.get("stages", {})
    for (sid, iid), (ts, r) in best.items():
        if not (sid.startswith("main_") or sid.startswith("tough_") or sid.startswith("sub_")): continue
        st = stages_all.get(sid)
        if not st: continue
        times = r.get("times") or 0; qty = r.get("quantity") or 0
        if times < 100 or qty <= 0: continue
        drop = qty / times; ap = st.get("apCost") or 0
        if drop <= 0 or ap <= 0: continue
        per[iid].append({"code": st.get("code") or "", "name": st.get("name") or "", "ap": ap, "rate": round(drop * 100, 2), "exp": round(ap / drop, 1), "samples": times, "sid": sid})
    recs = []
    for iid, name in items.items():
        arr = per.get(iid) or []
        if not arr: continue
        arr.sort(key=lambda x: x["exp"])
        seen = set(); sts = []
        for x in arr:
            if x["code"] in seen: continue
            seen.add(x["code"]); sts.append(x)
            if len(sts) >= 5: break
        it = it_items.get(iid) or {}
        tier = int(str(it.get("rarity", "0")).replace("TIER_", "")) if str(it.get("rarity", "")).startswith("TIER_") else 0
        recs.append({"itemId": iid, "name": name, "tier": tier, "stages": sts, "value": sts[0]["exp"]})
    recs.sort(key=lambda x: (x["tier"], x["name"]))

    professions = [v for k, v in PROF.items() if any(o["profession"] == v for o in operators)]
    data = {
        "source": "PRTS 最新 gamedata（character_table/building_data/item_table/skill_table/gacha_table/stage_table）+ 一图流公开掉落统计/活动商店；GitHub Actions 自动更新",
        "generated": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "professions": professions,
        "tags": tag_names,
        "items": items,
        "operators": operators,
        "recruit": recruit,
        "econ": {
            "generated": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
            "source": "一图流公开掉落统计 matrix.json + PRTS stage_table/item_table；期望理智 = 单次理智 ÷ 单件掉率，常驻关卡，仅供参考；活动商店实时数据来自公开接口",
            "stageRecs": recs,
            "activityStore": act_store,
        },
    }
    text = "window.__ARK_DATA__=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
    changed = True
    if os.path.exists(OUT):
        changed = open(OUT, encoding="utf-8").read() != text
    if changed:
        open(OUT, "w", encoding="utf-8").write(text)
    print("[update] operators=%d recruit=%d tags=%d items=%d stageRecs=%d activity=%d changed=%s" % (len(operators), len(recruit), len(tag_names), len(items), len(recs), len(act_store), changed))

if __name__ == "__main__":
    main()
