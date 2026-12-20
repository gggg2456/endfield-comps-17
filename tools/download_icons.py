#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终末地干员图标抓取（Moonholder/JASM-GameAssets）

本机实测：raw.githubusercontent.com 不可达（curl 000），api.github.com 可用（200/1s），
ghproxy.net 可用但慢（~15s/张）。因此抓取顺序为 api → ghproxy，并带缓存（已存在且校验
通过则跳过），避免重复消耗 GitHub 匿名额度（60/h）。

用法:
    python tools/download_icons.py            # 抓缺的
    python tools/download_icons.py --verify   # 只校验本地
    python tools/download_icons.py --force    # 重抓全部

退出码: 0 = 全部就绪, 1 = 有失败
"""
import argparse
import os
import struct
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON_DIR = os.path.join(ROOT, "images", "characters")
RAW = "https://raw.githubusercontent.com/Moonholder/JASM-GameAssets/main/Endfield/Images/Characters/"
API = "https://api.github.com/repos/Moonholder/JASM-GameAssets/contents/Endfield/Images/Characters/"
MIRROR = "https://ghproxy.net/" + RAW
UA = "endfield-comps-icon-fetch/1.0"
PNG_W, PNG_H = 228, 282
MIN_BYTES = 10240

FILES = [
    "ArgentFlow", "Mimino", "Arcane", "Wulfgard", "Laevatain", "Camille",
    "Tangtang", "EndministratorFemale", "ChenQianyu", "Typhoeus", "Kay", "Liino",
    "Yvonne", "Gilberta", "LastRite", "Si", "ZhuangFangyi", "Perlica",
    "Akekuri", "Antal", "Rossi", "Snowshine", "Purrchena", "Fluorite",
]


def png_ok(path):
    """返回 (ok, 说明)"""
    if not os.path.exists(path):
        return False, "缺失"
    size = os.path.getsize(path)
    if size < MIN_BYTES:
        return False, "过小 %dB" % size
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return False, "非 PNG"
    dim = struct.unpack(">II", head[16:24])
    if dim != (PNG_W, PNG_H):
        return False, "尺寸 %r" % (dim,)
    return True, "%dx%d %dB" % (dim[0], dim[1], size)


def fetch(url, tolerate_404=False):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/vnd.github.raw",
    })
    with urllib.request.urlopen(req, timeout=45) as resp:
        body = resp.read()
        if resp.status != 200:
            raise urllib.error.HTTPError(url, resp.status, "bad status", resp.headers, None)
        return body


def download(stem, use_mirror):
    dest = os.path.join(ICON_DIR, stem + ".png")
    sources = ([MIRROR + stem + ".png"] if use_mirror else
               [API + stem + ".png", MIRROR + stem + ".png"])
    last = ""
    for url in sources:
        for attempt in (1, 2):
            try:
                body = fetch(url)
                if body[:8] != b"\x89PNG\r\n\x1a\n":
                    last = "返回非 PNG (%d B)" % len(body)
                    continue
                tmp = dest + ".part"
                with open(tmp, "wb") as fh:
                    fh.write(body)
                os.replace(tmp, dest)
                ok, info = png_ok(dest)
                return ok, ("api" if "api.github" in url else "mirror") + " " + info
            except urllib.error.HTTPError as exc:
                last = "HTTP %s" % exc.code
                if exc.code in (403, 429):
                    return False, "RATE_LIMIT"
                time.sleep(1.0 * attempt)
            except Exception as exc:  # noqa: BLE001
                last = "%s: %s" % (type(exc).__name__, exc)
                time.sleep(1.0 * attempt)
    return False, last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    os.makedirs(ICON_DIR, exist_ok=True)
    ok_n = skip_n = fail_n = 0
    failures = []
    use_mirror = False

    for i, stem in enumerate(FILES, 1):
        dest = os.path.join(ICON_DIR, stem + ".png")
        good, info = png_ok(dest)
        if good and not args.force:
            skip_n += 1
            print("[%2d/%d] SKIP  %-22s %s" % (i, len(FILES), stem, info))
            continue
        if args.verify:
            fail_n += 1
            failures.append((stem, info))
            print("[%2d/%d] FAIL  %-22s %s" % (i, len(FILES), stem, info))
            continue

        t0 = time.time()
        good, info = download(stem, use_mirror)
        if info == "RATE_LIMIT":
            use_mirror = True
            print("[%2d/%d] API 额度用尽 → 切镜像" % (i, len(FILES)))
            good, info = download(stem, True)
        if good:
            ok_n += 1
            print("[%2d/%d] OK    %-22s %s (%.1fs)" % (i, len(FILES), stem, info, time.time() - t0))
        else:
            fail_n += 1
            failures.append((stem, info))
            print("[%2d/%d] FAIL  %-22s %s" % (i, len(FILES), stem, info))

    print("\nSUMMARY ok=%d skip=%d fail=%d total=%d dir=%s" % (
        ok_n, skip_n, fail_n, len(FILES), os.path.relpath(ICON_DIR, ROOT)))
    if failures:
        for stem, why in failures:
            print("  FAIL %s: %s" % (stem, why))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
