#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一物品/武器图标：去白底 → 透明 → 裁边 → 居中 → 128×128 透明 PNG。
用法: python tools/process_icons.py [--only images/items/x.png]
"""
import glob, os, sys
from collections import deque
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = 128
FILL = 96  # 内容最长边占 128 的 96px，统一视觉占框


def is_bg(px):
    r, g, b, a = px
    if a < 12: return True
    if min(r, g, b) > 218 and (max(r, g, b) - min(r, g, b)) < 28: return True
    return False


def process(path):
    im = Image.open(path).convert("RGBA")
    w, h = im.size
    px = im.load()
    # 从四边泛洪去背景（白底/近白底）
    seen = [[False] * w for _ in range(h)]
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if not seen[y][x] and is_bg(px[x, y]):
                seen[y][x] = True; q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if not seen[y][x] and is_bg(px[x, y]):
                seen[y][x] = True; q.append((x, y))
    while q:
        x, y = q.popleft()
        px[x, y] = (px[x, y][0], px[x, y][1], px[x, y][2], 0)
        for nx, ny in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
            if 0 <= nx < w and 0 <= ny < h and not seen[ny][nx] and is_bg(px[nx, ny]):
                seen[ny][nx] = True; q.append((nx, ny))
    bbox = im.getbbox()
    if not bbox:
        return False
    im = im.crop(bbox)
    cw, ch = im.size
    scale = FILL / max(cw, ch)
    nw, nh = max(1, round(cw * scale)), max(1, round(ch * scale))
    im = im.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", (OUT, OUT), (0, 0, 0, 0))
    canvas.paste(im, ((OUT - nw) // 2, (OUT - nh) // 2), im)
    canvas.save(path, "PNG", optimize=True)
    return True


def main():
    args = sys.argv[1:]
    files = args[1:] if args[:1] == ["--only"] else sorted(glob.glob(os.path.join(ROOT, "images", "items", "*.png")))
    files = [f if os.path.isabs(f) else os.path.join(ROOT, f) for f in files]
    ok = 0
    for f in files:
        if os.path.basename(f) == "item_placeholder.png":
            continue
        try:
            if process(f): ok += 1
        except Exception as e:
            print("ERR", f, e)
    print("processed", ok, "/", len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
