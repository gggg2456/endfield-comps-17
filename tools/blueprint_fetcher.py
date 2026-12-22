#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终末地基建蓝图候选抓取器（B站公开接口，低频、不绕登录/验证码/反爬）。

输出 blueprint_candidates.json：
  { generatedAt, keywords, candidates:[{id,title,author,platform,url,pubdate,play,like,favorite,
    cover,summary,shareCodes,category,verifyStatus:"pending",state:"candidate",hot}] }

规则：
- 所有抓到的条目 verifyStatus 一律 pending、state candidate，只能进入页面“候选区”。
- 只使用公开接口；失败/被限流时如实报错并保留旧文件（0 条时不写入假数据）。
- 不登录、不绕验证码/反爬；每次搜索与视频详情之间低频 sleep。
- 简介里的 EF 蓝图码必须完整录入；需要打开原视频才能抄全时，人工补全，不自动猜测。
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "blueprint_candidates.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
KEYWORDS = [
    "终末地 1.7 毕业基建",
    "终末地 1.7 武陵 完整体 蓝图",
    "终末地 1.7 四号谷地 毕业蓝图",
    "终末地 重建禁区 蓝图",
    "终末地 新手 开荒 基建",
    "终末地 萧然Q 基建",
    "终末地 魔法Zc目录 蓝图",
    "终末地 MR流星飞 基建",
    "终末地 曳光UwU 梦轩dada 蓝图",
    "终末地 Bio-Hazard 重建禁区",
    "终末地 金乌 基建蓝图",
]
EF_RE = re.compile(r"EF[0-9A-Za-z_-]{6,}")
TAG_RE = re.compile(r"<[^>]+>")


def get_json(url, params=None, timeout=25):
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.bilibili.com/"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def extract_codes(text):
    out = []
    for m in EF_RE.findall(text or ""):
        if m not in out:
            out.append(m)
    return out


def classify(title, summary=""):
    t = (title or "") + " " + (summary or "")
    low = t.lower()
    if re.search(r"优化|补丁|衍生", t):
        return "优化衍生"
    if "重建禁区" in t:
        return "重建禁区"
    if "武陵" in t and re.search(r"完整体|毕业基建|终盘", t):
        return "武陵完整体"
    if re.search(r"四号谷地|谷地", t) and re.search(r"完整体|毕业基建|终盘", t):
        return "四号谷地完整体"
    if re.search(r"新手|开荒|前期|入门", t):
        return "新手开荒"
    if re.search(r"单品|模块", t):
        return "模块单品"
    if re.search(r"历史|旧版|1\.6", t):
        return "历史版本"
    return "模块单品"


def attribution(author, title, summary):
    t = (title or "") + " " + (summary or "")
    if "二律背反" in t and re.search(r"Zc|魔法", author or ""):
        return "设计：二律背反 s，委托：Zc"
    if re.search(r"SSnighter", t, re.I) or re.search(r"SSnighter", author or "", re.I):
        return "蓝图制作：SSnighter（优化/补丁二创，非 MR 流星飞本人原版）"
    return ""


def fetch_video(bvid):
    """公开视频详情：标题、作者、发布时间、播放/点赞/收藏、简介、封面。失败返回 None。"""
    try:
        j = get_json("https://api.bilibili.com/x/web-interface/view", {"bvid": bvid})
        if j.get("code") != 0:
            return None
        d = j.get("data") or {}
        stat = d.get("stat") or {}
        return {
            "title": d.get("title") or "",
            "author": (d.get("owner") or {}).get("name") or "",
            "pubdate": datetime.fromtimestamp(int(d.get("pubdate") or 0)).strftime("%Y-%m-%d") if d.get("pubdate") else "",
            "play": stat.get("view"),
            "like": stat.get("like"),
            "favorite": stat.get("favorite"),
            "cover": d.get("pic") or "",
            "summary": d.get("desc") or "",
            "bvid": bvid,
        }
    except Exception as exc:  # noqa: BLE001
        print("  视频详情失败", bvid, type(exc).__name__, str(exc)[:80], file=sys.stderr)
        return None


def search_keyword(keyword, limit=10):
    """公开搜索接口；412/风险控制时抛出异常，由上层如实报告。"""
    j = get_json("https://api.bilibili.com/x/web-interface/search/type", {
        "search_type": "video", "keyword": keyword, "page": 1, "page_size": limit,
    })
    if j.get("code") != 0:
        raise RuntimeError("bilibili search code=%s message=%s" % (j.get("code"), j.get("message")))
    return ((j.get("data") or {}).get("result") or [])[:limit]


def main():
    ap = argparse.ArgumentParser(description="抓取终末地基建蓝图候选（B站公开接口，低频）")
    ap.add_argument("--limit", type=int, default=8, help="每个关键词最多取几条（默认 8）")
    ap.add_argument("--sleep", type=float, default=3.0, help="请求间隔秒数（默认 3，低频）")
    ap.add_argument("--out", default=OUT, help="输出文件（默认 blueprint_candidates.json）")
    args = ap.parse_args()

    seen, candidates, errors = set(), [], []
    for kw in KEYWORDS:
        print("搜索:", kw)
        try:
            hits = search_keyword(kw, args.limit)
        except Exception as exc:  # noqa: BLE001
            msg = "%s: %s" % (kw, exc)
            print("  搜索失败/被限流:", exc, file=sys.stderr)
            errors.append(msg)
            time.sleep(args.sleep)
            continue
        for hit in hits:
            bvid = hit.get("bvid") or ""
            if not bvid or bvid in seen:
                continue
            seen.add(bvid)
            time.sleep(args.sleep)
            detail = fetch_video(bvid)
            if not detail:
                continue
            title = detail["title"] or TAG_RE.sub("", hit.get("title") or "")
            summary = detail["summary"] or ""
            codes = extract_codes((title or "") + "\n" + summary)
            url = "https://www.bilibili.com/video/" + bvid
            candidates.append({
                "id": "bv-" + bvid,
                "title": title.strip(),
                "author": detail["author"] or hit.get("author") or "",
                "platform": "B站",
                "url": url,
                "pubdate": detail["pubdate"] or "",
                "play": detail["play"],
                "like": detail["like"],
                "favorite": detail["favorite"],
                "cover": detail["cover"] or ("https:" + hit.get("pic", "") if hit.get("pic") else ""),
                "summary": summary,
                "shareCodes": codes,
                "category": classify(title, summary),
                "verifyStatus": "pending",
                "state": "candidate",
                "hot": {"play": detail["play"], "like": detail["like"], "favorite": detail["favorite"]},
                "sourceNote": "公开搜索关键词：" + kw + "；蓝图码需打开原视频核对是否完整",
                "attribution": attribution(detail["author"] or hit.get("author") or "", title, summary),
            })
        time.sleep(args.sleep)

    if not candidates:
        print("未抓到任何候选；不写入假数据。错误 %d 条。" % len(errors), file=sys.stderr)
        for e in errors[:5]:
            print("  -", e, file=sys.stderr)
        return 1
    payload = {
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "keywords": KEYWORDS,
        "candidates": candidates,
        "errors": errors,
    }
    old = {}
    if os.path.exists(args.out):
        try:
            old = json.load(open(args.out, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            old = {}
    # 合并旧候选（按 url/id 去重），新抓到的优先；全部保持 pending/candidate
    old_list = old.get("candidates") or []
    by_key = {}
    for c in list(old_list) + candidates:
        k = c.get("url") or c.get("id") or c.get("title")
        by_key[k] = c
    payload["candidates"] = list(by_key.values())
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    print("写入 %s：%d 条候选（全部 pending）" % (args.out, len(payload["candidates"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
