#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ENDFIELD 1.7 配队速查 · Windows 启动器

流程：无边框旧工业风开场动画（≈1.8s，可点击/按键跳过）→ 淡出 200ms →
      打开 Edge/Chrome 的 --app 无边框窗口指向线上站点；线上不可达则回退本地 index.html。

不引第三方 GUI 库（只用 tkinter + 标准库）。打包：
  pyinstaller --onefile --noconsole --icon=app.ico --name "ENDFIELD-1.7" launcher.py

站点地址来源优先级：
  --url 参数 > 环境变量 ENDFIELD_URL > 同目录 site.txt > 内置常量
内置常量为空时直接走本地，不会去探测一个不存在的地址。
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser

try:
    import tkinter as tk
except Exception:  # noqa: BLE001
    tk = None

APP_NAME = "ENDFIELD 1.7 配队速查"
TITLE = "ENDFIELD // 1.7"
SUBTITLE = "配队速查 · 穿越甚大蘑境与你相逢"
YELLOW = "#f3ff00"
BG = "#1a1c1e"
BORDER = "#33373b"
TEXT = "#e8eaed"
DIM = "#8b929c"
W, H = 720, 420
PROBE_TIMEOUT = 0.8
TOTAL_MS = 1800

# Pages 发布后填这里，例如 "https://<owner>.github.io/endfield-comps-17/"
SITE_URL = "https://gggg2456.github.io/endfield-comps-17/"

EDGE_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"D:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def base_dir():
    """exe 所在目录（PyInstaller onefile 解包时用 _MEIPASS 找内嵌资源）"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def resource(name):
    """先找 exe 同目录，再找打包内嵌目录"""
    for root in (base_dir(), getattr(sys, "_MEIPASS", "")):
        if root:
            p = os.path.join(root, name)
            if os.path.exists(p):
                return p
    return ""


def resolve_site(cli_url):
    if cli_url:
        return cli_url.strip()
    env = os.environ.get("ENDFIELD_URL", "").strip()
    if env:
        return env
    site_file = resource("site.txt")
    if site_file:
        try:
            with open(site_file, encoding="utf-8") as fh:
                line = fh.readline().strip()
            if line:
                return line
        except OSError:
            pass
    return SITE_URL.strip()


def probe(url, timeout=PROBE_TIMEOUT):
    if not url:
        return False
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "endfield-launcher/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 0) < 400
    except Exception:  # noqa: BLE001
        return False


def find_browser():
    for path in EDGE_PATHS:
        if os.path.exists(path):
            return path
    for name in ("msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    for path in CHROME_PATHS:
        if os.path.exists(path):
            return path
    return ""


def local_page():
    return resource("index.html")


def decide(site_url):
    """返回 (目标, 说明)：优先线上，不可达回退本地 index.html"""
    if site_url:
        if probe(site_url):
            return site_url, "线上可达 → 打开 %s" % site_url
        fb = local_page()
        if fb:
            return "file:///" + fb.replace("\\", "/"), "线上不可达（%.1fs 超时）→ 回退本地 %s" % (
                PROBE_TIMEOUT, os.path.basename(fb))
        return site_url, "线上不可达且找不到本地 index.html → 仍尝试线上"
    fb = local_page()
    if fb:
        return "file:///" + fb.replace("\\", "/"), "未配置线上地址 → 打开本地 %s" % os.path.basename(fb)
    return "", "既无线上地址也无本地 index.html"


def launch(target):
    if not target:
        return ""
    browser = find_browser()
    if browser:
        subprocess.Popen([browser, "--app=" + target, "--window-size=1280,860"],
                         close_fds=True)
        return browser
    webbrowser.open(target)
    return "default-browser"


def emit(text):
    """noconsole 打包后 sys.stdout 是 None，print 会抛异常并弹错误框 —— 统一走这里。"""
    try:
        if sys.stdout is not None:
            print(text, flush=True)
    except Exception:  # noqa: BLE001
        pass
    write_log(text)


def log_path():
    """优先 exe/脚本同目录（noconsole 下用户能找到），不可写再退回临时目录。"""
    for d in (base_dir(), tempfile.gettempdir()):
        try:
            probe = os.path.join(d, ".dssh-write-probe")
            with open(probe, "w") as fh:
                fh.write("x")
            os.remove(probe)
            return os.path.join(d, "endfield-launcher.log")
        except OSError:
            continue
    return os.path.join(tempfile.gettempdir(), "endfield-launcher.log")


def write_log(text):
    try:
        with open(log_path(), "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


def run_splash(target, opener):
    """无边框开场动画；点击/按键跳过；结束后 open"""
    if tk is None:
        opener()
        return

    root = tk.Tk()
    root.title(APP_NAME)
    root.overrideredirect(True)
    root.configure(bg=BG)
    ico = resource("app.ico")
    if ico:
        try:
            root.iconbitmap(ico)
        except Exception:  # noqa: BLE001
            pass
    x = (root.winfo_screenwidth() - W) // 2
    y = (root.winfo_screenheight() - H) // 2
    root.geometry("%dx%d+%d+%d" % (W, H, x, y))
    root.attributes("-topmost", True)
    try:
        root.attributes("-alpha", 1.0)
    except Exception:  # noqa: BLE001
        pass

    cv = tk.Canvas(root, width=W, height=H, bg=BG, highlightthickness=1,
                   highlightbackground=BORDER)
    cv.pack(fill="both", expand=True)

    # 细网格 + 扫描线（淡入）
    grid = []
    for gx in range(0, W, 24):
        grid.append(cv.create_line(gx, 0, gx, H, fill="#202326"))
    for gy in range(0, H, 24):
        grid.append(cv.create_line(0, gy, W, gy, fill="#202326"))

    title_item = cv.create_text(72, 150, anchor="w", text="", fill=TEXT,
                                font=("Consolas", 34, "bold"))
    sub_item = cv.create_text(72, 200, anchor="w", text="", fill=BG,
                              font=("Microsoft YaHei UI", 12))
    bar_bg = cv.create_rectangle(72, 330, W - 72, 336, fill="#26292d", width=0)
    bar = cv.create_rectangle(72, 330, 72, 336, fill=YELLOW, width=0)
    hint = cv.create_text(W - 72, 380, anchor="e", text="点击或按任意键跳过",
                          fill=DIM, font=("Microsoft YaHei UI", 9))
    status = cv.create_text(72, 380, anchor="w", text="", fill=DIM,
                            font=("Consolas", 9))

    state = {"done": False, "t0": time.time()}

    def finish():
        if state["done"]:
            return
        state["done"] = True
        fade(6)

    def fade(step):
        if step <= 0:
            root.destroy()
            opener()
            return
        try:
            root.attributes("-alpha", step / 6.0)
        except Exception:  # noqa: BLE001
            pass
        root.after(33, lambda: fade(step - 1))

    def skip(_evt=None):
        finish()

    root.bind("<Button-1>", skip)
    root.bind("<Key>", skip)

    full = TITLE
    revealed = {"n": 0}

    def tick():
        if state["done"]:
            return
        elapsed = (time.time() - state["t0"]) * 1000

        # 网格淡入（前 300ms）
        a = min(1.0, elapsed / 300.0)
        shade = int(0x14 + (0x20 - 0x14) * a)
        for item in grid:
            cv.itemconfigure(item, fill="#%02x%02x%02x" % (shade, shade + 3, shade + 5))

        # 打字机（0–700ms）
        want = max(0, min(len(full), int(elapsed / 700.0 * len(full)) + 1))
        if want != revealed["n"]:
            revealed["n"] = want
            cv.itemconfigure(title_item, text=full[:want])

        # 副标题淡入（600ms 起）
        if elapsed > 600:
            f = min(1.0, (elapsed - 600) / 400.0)
            r = int(0x8b + (0xe8 - 0x8b) * f)
            g = int(0x92 + (0xea - 0x92) * f)
            cv.itemconfigure(sub_item, text=SUBTITLE, fill="#%02x%02x%02x" % (r, g, 0x9c + int(0x0d * f)))

        # 进度条（总时长内线性）
        p = min(1.0, elapsed / TOTAL_MS)
        cv.coords(bar, 72, 330, 72 + (W - 144) * p, 336)
        if p >= 1.0:
            finish()
            return
        root.after(30, tick)

    def set_status(text):
        try:
            cv.itemconfigure(status, text=text)
        except Exception:  # noqa: BLE001
            pass

    # 后台探测线上地址（动画期间完成）
    def bg():
        url = resolve_site(cli_url)
        if url:
            ok = probe(url)
            set_status("线上探测 %.2fs → %s" % (PROBE_TIMEOUT, "在线" if ok else "不可达"))
        else:
            set_status("未配置线上地址 → 本地")

    cli_url = getattr(run_splash, "_cli_url", "")
    threading.Thread(target=bg, daemon=True).start()
    root.after(30, tick)
    root.mainloop()


def main():
    # --dry-run 必须在最顶部短路：不建窗口、不碰 tkinter、不启动浏览器，
    # 结果只落文件（noconsole 下没有 stdout），然后立刻退出。
    if "--dry-run" in sys.argv[1:]:
        try:
            cli = ""
            argv = sys.argv[1:]
            if "--url" in argv:
                i = argv.index("--url")
                cli = argv[i + 1] if i + 1 < len(argv) else ""
            site_url = resolve_site(cli)
            target, why = decide(site_url)
            browser = find_browser()
            line = "DRY-RUN site=%r target=%r why=%s browser=%r" % (
                site_url, target, why, browser or "default")
        except Exception as exc:  # noqa: BLE001
            line = "DRY-RUN-ERROR %r" % (exc,)
        emit(line)
        os._exit(0)

    ap = argparse.ArgumentParser(description=APP_NAME)
    ap.add_argument("--url", default="", help="线上站点地址（覆盖 site.txt / 常量）")
    ap.add_argument("--dry-run", action="store_true", help="只打印决策，不开窗口、不启动浏览器")
    ap.add_argument("--no-splash", action="store_true", help="跳过开场动画")
    args = ap.parse_args()

    site_url = resolve_site(args.url)
    target, why = decide(site_url)
    browser = find_browser()
    info = "site=%r target=%r why=%s browser=%r" % (site_url, target, why, browser or "default")

    run_splash._cli_url = site_url
    write_log("START " + info)

    def opener():
        used = launch(target)
        write_log("OPEN target=%r via=%r" % (target, used))

    if args.no_splash:
        opener()
    else:
        run_splash(target, opener)
    return 0


if __name__ == "__main__":
    sys.exit(main())
