#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成站点图标（深色工业终端风）：只用 Pillow 画，不下载任何外部图片。

设计（与页面同一套视觉语言）：
  - 底色 #1a1c1e，外圈 #33373b 细描边，24px 圆角（1024 画布上）
  - 主图形：两根粗柠檬黄斜杠 //（#f3ff00），居中偏上
  - 右下角一个小柠檬黄实心方块（光标 / 终端块）
  - 256+ 加极淡横向扫描线；16/24/32 单独按像素栅格重画，保证不糊成一团

产物：
  app.png         1024×1024 RGBA
  app.ico         16/24/32/48/64/128/256 多尺寸
  images/app-32.png   页面 favicon 用的 32px（另可 base64 内联）

用法：
  python tools/make_icon.py             # 生成
  python tools/make_icon.py --verify    # 只测量现有产物（ICO 尺寸、16px 斜杠间隙/方块）
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZE = 1024
BG = (26, 28, 30, 255)       # #1a1c1e
BORDER = (51, 55, 59, 255)   # #33373b
YELLOW = (243, 255, 0, 255)  # #f3ff00
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def draw_large():
    """1024 画布：斜杠 + 方块 + 扫描线"""
    im = Image.new("RGBA", (SIZE, SIZE), BG)
    d = ImageDraw.Draw(im)

    # 极淡横向扫描线（大图才加，缩小后不可见、不影响识别）
    for y in range(0, SIZE, 24):
        d.line([(0, y), (SIZE, y)], fill=(255, 255, 255, 8), width=2)

    d.rounded_rectangle([10, 10, SIZE - 10, SIZE - 10], radius=24, outline=BORDER, width=12)

    def slash(x_top, width=92):
        top_y, bot_y = 250, 700
        dx = 196
        d.polygon([(x_top, top_y), (x_top + width, top_y),
                   (x_top + dx + width, bot_y), (x_top + dx, bot_y)], fill=YELLOW)

    slash(318)
    slash(516)
    d.rectangle([688, 718, 792, 822], fill=YELLOW)
    return im


def draw_small(size):
    """16/24/32：按像素栅格重画，强制最小笔画与间隙，避免缩成色块"""
    im = Image.new("RGBA", (size, size), BG)
    d = ImageDraw.Draw(im)
    inset = 0 if size <= 24 else 1
    if inset:
        d.rounded_rectangle([0, 0, size - 1, size - 1], radius=3, outline=BORDER, width=1)

    bar = max(2, round(size * 0.135))
    gap = max(2, round(size * 0.105))
    top = round(size * 0.24)
    bottom = round(size * 0.70)
    skew = max(2, round(size * 0.16))
    x1 = round(size * 0.30)
    x2 = x1 + bar + gap

    def slash(x):
        d.polygon([(x, top), (x + bar, top),
                   (x + bar + skew, bottom), (x + skew, bottom)], fill=YELLOW)

    slash(x1)
    slash(x2)
    blk = max(3, round(size * 0.155))
    bx, by = round(size * 0.67), round(size * 0.70)
    d.rectangle([bx, by, min(size - 1, bx + blk), min(size - 1, by + blk)], fill=YELLOW)
    return im


def write_ico(frames, path):
    """自己写 ICO 容器：每帧独立绘制后按 PNG 内嵌，保证 16/24/32 不被重采样糊掉。"""
    import io, struct
    blobs = []
    for im in frames:
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        blobs.append(buf.getvalue())
    n = len(frames)
    header = struct.pack("<HHH", 0, 1, n)
    offset = 6 + 16 * n
    entries, data = b"", b""
    for im, blob in zip(frames, blobs):
        w, h = im.size
        entries += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
        data += blob
    with open(path, "wb") as fh:
        fh.write(header + entries + data)


def build():
    large = draw_large()
    large.save(os.path.join(ROOT, "app.png"))
    frames = []
    for size, _ in ICO_SIZES:
        frames.append(draw_small(size) if size <= 32 else large.resize((size, size), Image.LANCZOS))
    write_ico(frames, os.path.join(ROOT, "app.ico"))
    outdir = os.path.join(ROOT, "images")
    os.makedirs(outdir, exist_ok=True)
    large.resize((32, 32), Image.LANCZOS).save(os.path.join(outdir, "app-32.png"))
    return large


def read_ico_frames(path):
    """读回自写的 ICO：返回 [(size, PIL.Image)]"""
    import io, struct
    raw = open(path, "rb").read()
    _, typ, n = struct.unpack("<HHH", raw[:6])
    assert typ == 1, "not an ICO"
    out = []
    for i in range(n):
        w, h, _, _, _, _, size, off = struct.unpack("<BBBBHHII", raw[6 + 16 * i:22 + 16 * i])
        w = w or 256
        out.append((w, Image.open(io.BytesIO(raw[off:off + size])).convert("RGBA")))
    return out


def measure_frame(im):
    """返回：黄像素数、中间行黄色段数、斜杠间隙、右下角是否有方块"""
    w, h = im.size
    px = im.convert("RGB").load()
    yellow = 0
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r > 150 and g > 150 and b < 120:
                yellow += 1
    row = int(h * 0.47)
    runs, prev = 0, False
    widths = []
    cur = 0
    for x in range(w):
        r, g, b = px[x, row]
        isy = r > 150 and g > 150 and b < 120
        if isy:
            cur += 1
            if not prev:
                runs += 1
        else:
            if prev and cur:
                widths.append(cur)
            cur = 0
        prev = isy
    if prev and cur:
        widths.append(cur)
    gap = (widths[0] + 1) if widths else 0
    if runs >= 2:
        # 两段之间的空隙
        first_end = widths[0]
        second_start = first_end
        cnt = 0
        x = 0
        seen = 0
        for x in range(w):
            r, g, b = px[x, row]
            isy = r > 150 and g > 150 and b < 120
            if isy:
                seen += 1
                if seen == widths[0] + 1:
                    second_start = x
                    break
        gap = second_start - first_end
    quadrant = 0
    for y in range(int(h * 0.6), h):
        for x in range(int(w * 0.6), w):
            r, g, b = px[x, y]
            if r > 150 and g > 150 and b < 120:
                quadrant += 1
    return {"yellow": yellow, "runs": runs, "width": widths, "gap": gap, "block_px": quadrant}


def verify():
    ok = True
    ico = os.path.join(ROOT, "app.ico")
    png = os.path.join(ROOT, "app.png")
    if not os.path.exists(ico) or not os.path.exists(png):
        print("FAIL 缺少 app.ico / app.png")
        return 1
    frames = dict(read_ico_frames(ico))
    print("app.ico 内嵌尺寸:", sorted(frames))
    want = {s for s, _ in ICO_SIZES}
    if not want.issubset(set(frames)):
        print("FAIL 缺少尺寸:", want - set(frames))
        ok = False
    big = Image.open(png)
    print("app.png:", big.size, big.mode)
    if big.size != (SIZE, SIZE):
        ok = False
    for size in (16, 24, 32, 48, 256):
        frame = frames.get(size)
        if frame is None:
            ok = False
            print("%3dpx 缺失" % size)
            continue
        m = measure_frame(frame)
        verdict = "OK"
        if m["yellow"] < 10:
            verdict = "太淡"
        elif m["runs"] < 2:
            verdict = "两根斜杠粘连（runs=%d）" % m["runs"]
        elif size <= 48 and m["gap"] < 1:
            verdict = "间隙 < 1px"
        elif m["block_px"] < 3:
            verdict = "右下方块看不清"
        if verdict != "OK":
            ok = False
        print("%3dpx  runs=%d  笔画=%s  间隙=%dpx  方块=%dpx  黄像素=%d  -> %s" % (
            size, m["runs"], m["width"], m["gap"], m["block_px"], m["yellow"], verdict))
    print("RESULT", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.verify:
        return verify()
    build()
    print("已生成 app.png（1024）、app.ico（%s）、images/app-32.png" % " / ".join(
        str(s) for s, _ in ICO_SIZES))
    return verify()


if __name__ == "__main__":
    sys.exit(main())
