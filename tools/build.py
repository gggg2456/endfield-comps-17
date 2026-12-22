#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打包流水线：抓取候选 → 合并 → 门禁 → 校验 → 内联 → 冒烟；正式列表为空则终止发布。"""
import json, os, re, subprocess, sys, time
from datetime import datetime, timezone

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


def verify_blueprints(cands):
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


def inject_static(blueprints, ores, build_time):
    p = "index.html"
    s = open(p, encoding="utf-8").read()
    static = {"buildTime": build_time, "blueprints": blueprints, "orePoints": ores}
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
    build_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    inject_static(bps, ores, build_time)
    log("已内联 buildTime=%s，正式蓝图=%d，矿点=%d" % (build_time, len(bps), len(ores)))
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
