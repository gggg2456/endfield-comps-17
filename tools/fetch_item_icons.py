#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 endfield.wiki.gg 抓装备 / 武器图标，写回 comps.json 的 icon / iconLocal。

思路（每一步都实测过可用）：
  1. 用中文名在 wiki 搜（action=query&list=search），因为站点是英文标题、但 Infobox 里带
     "In Other Languages"，所以搜中文能命中英文页（例：唤月 → Lunar Calling）。
  2. 命中判定：把搜索摘要去标签后，必须真的包含中文名（防止同义误配）。
  3. 取图：action=query&prop=pageimages&piprop=original 拿页面主图；没有就退回 prop=images
     里第一张 png（优先带 icon 的）。
  4. 下载到 images/items/<hash>.png 做本地镜像，comps.json 里同时写远端 icon 与本地 iconLocal。

用法:
    python tools/fetch_item_icons.py            # 抓缺的（已有本地文件且可解码则跳过）
    python tools/fetch_item_icons.py --only 唤月,脉冲式轻甲
    python tools/fetch_item_icons.py --dry      # 只查不下载

退出码: 0 全部解析成功；1 有未解析项（不写坏数据）
"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "comps.json")
OUTDIR = os.path.join(ROOT, "images", "items")
CACHE = os.path.join(ROOT, "verify-out", "wiki-icons.json")
API = "https://endfield.wiki.gg/api.php"
UA = "endfield-comps-icon-fetch/1.0 (personal static page)"
TAG = re.compile(r"<[^>]+>")


def api(params, timeout=25):
    params = dict(params)
    params["format"] = "json"
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def wiki_search(zh):
    """返回 (英文标题, 摘要) 或 None"""
    try:
        res = api({"action": "query", "list": "search", "srsearch": zh, "srlimit": "5"})
    except Exception as exc:  # noqa: BLE001
        return None, "search failed: %s" % exc
    hits = (res.get("query") or {}).get("search") or []
    for hit in hits:
        plain = TAG.sub("", hit.get("snippet") or "")
        if zh in plain:
            return hit["title"], "ok"
    # 标点在搜索摘要里会被吃掉（J.E.T. -> JET），退一步按去标点后的标题匹配
    def norm(x):
        return re.sub(r"[.\s'\u2019\-,]", "", x).lower()
    for hit in hits:
        if norm(hit["title"]) == norm(zh):
            return hit["title"], "ok(normalized)"
    return None, "no page matched %r (hits=%d)" % (zh, len(hits))


GENERIC = ("artifice_", "gear-", "/def.", "/atk.", "/hp.", "_icon_category", "question_mark")


def page_image(title, kind):
    """解析页面正文，取信息框里的物品图（而不是导航栏里的全家福）。

    武器：优先 *\_icon.png（站点给武器做了小图标）；装备：取第一张非通用图（Gear-*/Artifice_* 是类别图标）。
    """
    try:
        res = api({"action": "parse", "page": title, "prop": "text", "redirects": "1"})
        html = ((res.get("parse") or {}).get("text") or {}).get("*") or ""
    except Exception:  # noqa: BLE001
        return None
    urls = []
    for m in re.finditer(r'src="(/images/[^"?]+?\.(?:png|webp|jpg))', html):
        u = m.group(1)
        if u.startswith("/images/thumb/"):
            continue
        if u.lower() in urls:
            continue
        urls.append(u)
    def generic(u):
        low = u.lower()
        return any(g in low for g in GENERIC)
    plain = [u for u in urls if not generic(u)]
    if kind == "weapon":
        icons = [u for u in plain if "_icon." in u.lower()]
        if icons:
            return "https://endfield.wiki.gg" + icons[0]
    if plain:
        return "https://endfield.wiki.gg" + plain[0]
    return None


def download(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        body = r.read()
    with open(dest + ".part", "wb") as fh:
        fh.write(body)
    os.replace(dest + ".part", dest)
    return len(body)


def png_ok(path):
    if not os.path.exists(path) or os.path.getsize(path) < 1200:
        return False
    with open(path, "rb") as fh:
        head = fh.read(24)
    return head[:8] == b"\x89PNG\r\n\x1a\n"


def collect(data):
    """返回 [(中文名, kind, 容器 dict)]，kind ∈ {gear, weapon}；新 schema：characters + weapons{}"""
    items = []
    wm = data.get("weapons") or {}
    for ch in data.get("characters") or []:
        seen_p = set()
        for var in ch.get("equipmentVariants") or []:
            for piece in var.get("items") or []:
                if piece.get("name") and id(piece) not in seen_p:
                    seen_p.add(id(piece)); items.append((piece["name"], "gear", piece))
        for piece in ch.get("equipment") or []:
            if piece.get("name") and piece.get("kind") != "set" and id(piece) not in seen_p:
                items.append((piece["name"], "gear", piece))
        for bucket in ("signature", "battlepass", "transition", "other"):
            for nm in (ch.get("weapons") or {}).get(bucket) or []:
                w = wm.get(nm)
                if isinstance(w, dict):
                    items.append((nm, "weapon", w))
    # 去重 holder（同一武器定义只处理一次）
    seen, out = set(), []
    for name, kind, holder in items:
        key = (name, kind, id(holder))
        if key in seen:
            continue
        seen.add(key)
        out.append((name, kind, holder))
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    os.makedirs(OUTDIR, exist_ok=True)
    with open(DATA, encoding="utf-8") as fh:
        data = json.load(fh)

    items = collect(data)
    # 同名去重（多个配队共用同一件装备/武器）
    uniq = {}
    for name, kind, holder in items:
        uniq.setdefault((name, kind), []).append(holder)

    print("待处理 %d 个条目（%d 个不重复）" % (len(items), len(uniq)))

    cache = {}
    if os.path.exists(CACHE):
        try:
            with open(CACHE, encoding="utf-8") as fh:
                cache = json.load(fh)
        except Exception:  # noqa: BLE001
            cache = {}

    tasks = []
    for (name, kind), holders in sorted(uniq.items()):
        if only and name not in only:
            continue
        slug = "item_" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:10] + ".png"
        tasks.append((name, kind, holders, slug, os.path.join(OUTDIR, slug)))

    def work(task):
        name, kind, holders, slug, local = task
        rel = "images/items/" + slug
        hit = cache.get(name)
        if hit and png_ok(local) and hit.get("url"):
            return name, kind, hit.get("title", ""), hit["url"], rel, "CACHE", 0
        title, why = wiki_search(name)
        if not title:
            return name, kind, "", "", rel, "MISS:" + why, 0
        url = page_image(title, kind)
        if not url:
            return name, kind, title, "", rel, "MISS:no image on page %r" % title, 0
        if args.dry:
            return name, kind, title, url, rel, "DRY", 0
        if png_ok(local):
            return name, kind, title, url, rel, "OK(reuse)", 0
        try:
            size = download(url, local)
        except Exception as exc:  # noqa: BLE001
            return name, kind, title, "", rel, "MISS:download %s" % exc, 0
        return name, kind, title, url, rel, "OK", size

    ok = miss = 0
    missing = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, kind, title, url, rel, status, size in pool.map(work, tasks):
            if status.startswith("MISS"):
                miss += 1
                missing.append((name, kind, status[5:]))
                print("MISS  %-18s %-6s %s" % (name, kind, status[5:]))
                continue
            ok += 1
            if status in ("OK", "OK(reuse)", "CACHE", "DRY"):
                cache[name] = {"title": title, "url": url}
                if not args.dry and url:
                    for h in uniq[(name, kind)]:
                        h["icon"] = url
                        h["iconLocal"] = rel
            print("%-11s %-18s %-6s %-26s %6d" % (status, name, kind, (title or "")[:26], size))

    if not args.dry:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(CACHE, "w", encoding="utf-8") as fh:
            json.dump(cache, fh, ensure_ascii=False, indent=2)

    if not args.dry:
        with open(DATA, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")

    print("\nSUMMARY ok=%d miss=%d total=%d" % (ok, miss, len(uniq)))
    for name, kind, why in missing:
        print("  MISS %s (%s): %s" % (name, kind, why))
    return 0 if miss == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
