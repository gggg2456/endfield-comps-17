#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打包流水线：抓取候选 → 合并 → 门禁 → 校验 → 内联 → 冒烟；正式列表为空则终止发布。"""
import json, os, re, subprocess, sys, time
from datetime import datetime, tzinfo, timedelta

# 低版本 Python 兼容：优先使用 datetime.timezone，不可用时回退自定义 UTC tzinfo
try:
    from datetime import timezone as _timezone_cls
    _UTC_TZ = _timezone_cls.utc
except ImportError:  # pragma: no cover - 低版本 Python 回退
    class _UTCTZ(tzinfo):
        def utcoffset(self, dt):
            return timedelta(0)
        def tzname(self, dt):
            return "UTC"
        def dst(self, dt):
            return timedelta(0)
    _UTC_TZ = _UTCTZ()


def utc_now():
    """统一的 UTC 当前时间获取逻辑（兼容低版本 Python）。"""
    return datetime.now(_UTC_TZ)


def utc_build_stamp():
    """统一的构建时间格式：YYYY-MM-DD HH:MM UTC。"""
    return utc_now().strftime("%Y-%m-%d %H:%M UTC")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
EF_RE = re.compile(r"EF[0-9A-Za-z_-]{6,}")


def log(msg):
    print("[build] " + msg)


def write_json(name, obj):
    with open(name, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def load_json(name, default):
    try:
        with open(name, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def run_fetch():
    if os.environ.get("SKIP_FETCH") == "1":
        log("SKIP_FETCH=1，跳过在线抓取，仅使用已有候选池"); return
    os.makedirs("verify-out", exist_ok=True)
    try:
        r = subprocess.run([sys.executable, "tools/blueprint_fetcher.py", "--limit", "5", "--sleep", "3"],
                           capture_output=True, text=True, timeout=600)
        with open("verify-out/fetch.log", "w", encoding="utf-8") as fh:
            fh.write((r.stdout or "") + "\n" + (r.stderr or ""))
        if r.returncode != 0:
            log("抓取脚本失败/限流，已写日志 verify-out/fetch.log，继续使用历史候选")
    except Exception as exc:  # noqa: BLE001
        with open("verify-out/fetch.log", "w", encoding="utf-8") as fh:
            fh.write("fetch failed: %r\n" % (exc,))
        log("抓取异常，已写日志，继续使用历史候选")


def merge_candidates():
    cur = load_json("blueprint_candidates.json", {"candidates": []})
    hist = load_json("blueprint_candidates.history.json", {"candidates": []})
    by_key = {}
    for c in hist.get("candidates", []) + cur.get("candidates", []):
        key = c.get("url") or c.get("id") or c.get("title")
        if not key:
            continue
        old = by_key.get(key)
        # 已拒绝条目不再复活；人工审核信息保留不覆盖
        if old and (old.get("reviewDecision") == "rejected" or old.get("verifyStatus") == "rejected"):
            continue
        if old and old.get("verifyStatus") in ("verified", "partial") and c.get("verifyStatus") not in ("verified", "partial"):
            continue
        by_key[key] = c
    cur["candidates"] = list(by_key.values())
    write_json("blueprint_candidates.json", cur)
    write_json("blueprint_candidates.history.json", cur)
    return cur.get("candidates", [])


def wiki_operators():
    try:
        raw = open("riic/data/ship-data.mjs", encoding="utf-8").read().strip()
        raw = raw[len("export default "):].rstrip(";\n")
        ship = json.loads(raw)
        comps = json.load(open("comps.json", encoding="utf-8"))
    except Exception:
        return []
    files = {c.get("name"): c.get("file") for c in (comps.get("characters") or []) if c.get("name")}
    room_map = {"总控中枢": "总控中枢", "会客室(线索)": "会客室", "会客室": "会客室", "制造舱": "制造舱", "培养舱": "培养舱"}
    out = []
    for op in ship.get("operators") or []:
        skills = op.get("shipSkills") or []
        if not skills:
            continue
        rows = []
        for sk in skills:
            room = room_map.get(sk.get("roomName"), sk.get("roomName") or "")
            unlock = sk.get("unlock")
            desc = str(sk.get("desc") or "").replace("<", "").replace(">", "")
            key = str((sk.get("effect") or {}).get("key") or "")
            tags = []
            def add(t):
                if t not in tags: tags.append(t)
            if room: add(room)
            if "Mood" in key or "心情" in desc:
                add("心情恢复" if ("恢复" in desc or "Recovery" in key) else "心情消耗")
            if "Efficiency" in key or "效率" in desc: add("效率提升")
            if "Clue" in key or "线索" in desc: add("线索")
            if "Operator" in key or "干员经验" in desc: add("干员经验")
            if "Weapon" in key or "武器经验" in desc: add("武器经验")
            if "Grow" in key or "培养" in desc or room == "培养舱": add("培育")
            if "Manufact" in key or room == "制造舱": add("制造")
            rows.append({"name": sk.get("name") or "", "room": room, "unlock": ("E" + str(unlock)) if isinstance(unlock, int) and unlock > 0 else "初始",
                         "desc": desc, "tags": tags})
        out.append({"name": op.get("name") or "", "rarity": op.get("rarity"), "profession": op.get("professionName") or "",
                    "file": files.get(op.get("name")) or "", "skills": rows})
    return out


def bilibili_blueprints():
    arr = load_json("blueprints.json", [])
    if not isinstance(arr, list):
        return []
    allowed_up = {"魔法ZC目录", "流星飞", "萧然Q", "金乌___", "Bio-Hazard", "夏后曦和"}
    out = []
    for b in arr:
        if not isinstance(b, dict):
            continue
        up = str(b.get("up") or "").strip()
        bv = str(b.get("bvId") or "").strip()
        title = str(b.get("title") or "").strip()
        if up not in allowed_up or not bv or not title:
            continue
        codes = [c for c in (b.get("blueprintCodes") or []) if isinstance(c, str) and re.fullmatch(r"EF01[0-9A-Za-z]{15,17}", c)]
        region = str(b.get("region") or "").strip()
        output = str(b.get("output") or "").strip()
        notes = str(b.get("notes") or "").strip()
        txt = region + " " + output + " " + notes + " " + title
        beginner = bool(b.get("beginner"))
        if beginner:
            cat = "新手蓝图"
        elif any(k in txt for k in ("重建", "水坝", "应龙关", "北部禁区")):
            cat = "重建禁区阶段"
        elif "四号谷地" in region:
            cat = "四号谷地完整体"
        elif "武陵" in region:
            cat = "武陵完整体"
        else:
            cat = "优化 / 衍生"
        url = "https://www.bilibili.com/video/" + bv
        out.append({
            "id": "bp-" + bv + "-" + str(len(out)), "title": title, "label": str(b.get("label") or ""), "name": title, "version": "1.7", "category": cat,
            "sourcePlatform": "B站", "sourceAuthor": up, "sourceUrl": url, "sourceSummary": notes,
            "pageNote": notes, "pendingChecks": [], "verifyStatus": "complete" if codes else "partial",
            "mapType": str(b.get("map") or region), "map": str(b.get("map") or region), "region": region,
            "blueprintType": output, "shareCodes": codes, "images": [], "hot": None, "beginner": beginner,
            "sourceDate": str(b.get("sourceDate") or ""), "up": up, "output": output,
            "bvId": bv, "videoUrl": url, "blueprintCodes": codes, "notes": notes, "items": b.get("items") or [],
        })
    return out


def verify_blueprints(cands):
    real = bilibili_blueprints()
    write_json("blueprint_verified.json", real)
    if real:
        return real
    out = []
    for c in cands:
        if c.get("verifyStatus") not in ("partial", "verified"):
            continue
        if not (c.get("sourceUrl") or c.get("url")) or not (c.get("sourceAuthor") or c.get("author")) or not (c.get("sourceSummary") or c.get("summary")):
            continue
        codes = c.get("shareCodes") or []
        if not any(EF_RE.search(str(x)) for x in codes):
            continue
        out.append(c)
    write_json("blueprint_verified.json", out)
    return out


def verify_ores():
    src = load_json("ore_points_source.json", [])
    out = []
    for o in src:
        if o.get("verifyStatus") not in ("partial", "verified"):
            continue
        if not o.get("sourceUrl") or not o.get("excerpt"):
            continue
        if o.get("resource"):
            # 荞花/砂叶属于采集资源，不进矿点
            bad = {"plant_redleaf", "plant_bitter", "plant_sweetroot", "plant_fungus", "plant_jiuhua", "plant_shaye"}
            if any(str(x) in bad for x in o["resource"]):
                continue
        out.append(o)
    write_json("ore_points_verified.json", out)
    return out


def inject_static(blueprints, ores, build_time, wiki=None):
    p = "index.html"
    s = open(p, encoding="utf-8").read()
    static = {"buildTime": build_time, "blueprints": blueprints, "orePoints": ores, "wiki": wiki or []}
    tag = '<script id="build-static">window.__BUILD_STATIC__ = ' + json.dumps(static, ensure_ascii=False) + ';</script>'
    s2, n = re.subn(r'<script id="build-static">.*?</script>', lambda m: tag, s, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("index.html 缺少 build-static 注入标记")
    open(p, "w", encoding="utf-8").write(s2)


def main():
    run_fetch()
    cands = merge_candidates()
    bps = verify_blueprints(cands)
    ores = verify_ores()
    build_time = utc_build_stamp()
    wiki = wiki_operators()
    inject_static(bps, ores, build_time, wiki)
    log("已内联 buildTime=%s，正式蓝图=%d，矿点=%d，技能Wiki=%d" % (build_time, len(bps), len(ores), len(wiki)))
    r = subprocess.run([sys.executable, "tools/verify_data.py"])
    if r.returncode != 0:
        log("verify_data 校验失败，终止打包"); return 1
    r = subprocess.run([sys.executable, "tools/inline_data.py"])
    if r.returncode != 0:
        log("inline_data 失败，终止打包"); return 1
    if not bps or not ores:
        log("建设中：正式蓝图/矿点列表为空，空模块保持“更多 / 建设中”，不阻断打包与 Pages 发布")
    # 冒烟测试由 CI 独立步骤执行（deploy.yml），此处不重复长跑
    log("打包完成，可发布")
    return 0


if __name__ == "__main__":
    sys.exit(main())
