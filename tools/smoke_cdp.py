#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终末地 1.7 配队手册 · 浏览器实测（Edge 无头 + CDP）

为什么不用 dump-dom：dump-dom 只能看首帧 DOM，无法验证点击展开、悬停、过渡时长、
reduced-motion、横向溢出。本机没有 playwright/selenium，但有 websocket-client，
所以直接走 CDP。

用法:
    python tools/smoke_cdp.py             # 全量 34 项
    python tools/smoke_cdp.py --only P0-05,P0-10
    python tools/smoke_cdp.py --keep      # 保留临时 profile 便于排查

退出码: 0 = 无 FAIL（允许 SKIP）, 2 = 有 FAIL
"""
import argparse
import json
import math
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket  # websocket-client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "verify-out")
EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]

results = []
MATRIX_NAMES = ["爆破单元", "作品：蚀迹", "悼亡诗", "骑士精神", "遗忘", "沧溟星梦", "使命必达", "O.B.J.术识", "布道自由", "迷失荒野", "莫奈何", "热熔切割器", "不知归", "显赫声名", "十二问", "点心时刻", "赫拉芬格", "典范", "古渠", "昔日精品", "大雷斑", "终点之声", "J.E.T.", "向心之引", "O.B.J.尖峰", "明日之星", "四二式·肃阵", "联结点"]


# ---------------------------------------------------------------- utilities
def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def edge_path():
    for p in EDGE_CANDIDATES:
        if os.path.exists(p):
            return p
    raise SystemExit("找不到 Edge/Chrome，可执行文件缺失")


def wait_http(url, timeout=15.0):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as r:
                if r.status == 200:
                    return True
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(0.2)
    raise RuntimeError("等待 %s 超时: %r" % (url, last))


def to_float(sec):
    """'0.18s' / '0.18s, 0.2s' -> 0.18"""
    if not sec:
        return -1.0
    first = str(sec).split(",")[0].strip()
    if first.endswith("ms"):
        return float(first[:-2]) / 1000.0
    if first.endswith("s"):
        return float(first[:-1])
    return float(first)


def lum(hexcolor):
    h = hexcolor.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    def f(c):
        return c / 12.92 if c <= 0.03928 else math.pow((c + 0.055) / 1.055, 2.4)
    r, g, b = [f(c) for c in rgb]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg, bg):
    a, b = lum(fg), lum(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------- CDP client
class CDP:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=20, max_size=None, suppress_origin=True)
        self.mid = 0
        self.events = []

    def send(self, method, params=None, timeout=25):
        self.mid += 1
        mid = self.mid
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while time.time() < end:
            self.ws.settimeout(max(0.05, end - time.time()))
            try:
                raw = self.ws.recv()
            except websocket.WebSocketTimeoutException:
                break
            if not raw:
                continue
            msg = json.loads(raw)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError("CDP %s -> %s" % (method, msg["error"]))
                return msg.get("result", {})
            if "method" in msg:
                self.events.append(msg)
        raise TimeoutError("CDP 超时: " + method)

    def pump(self, seconds=0.4):
        end = time.time() + seconds
        while time.time() < end:
            self.ws.settimeout(max(0.05, end - time.time()))
            try:
                raw = self.ws.recv()
            except websocket.WebSocketTimeoutException:
                break
            if not raw:
                continue
            msg = json.loads(raw)
            if "method" in msg:
                self.events.append(msg)

    def ev(self, expr, promise=False):
        res = self.send("Runtime.evaluate", {
            "expression": expr, "returnByValue": True,
            "awaitPromise": promise, "userGesture": True,
        })
        if res.get("exceptionDetails"):
            raise RuntimeError("JS 异常: " + json.dumps(res["exceptionDetails"], ensure_ascii=False)[:400])
        return res.get("result", {}).get("value")

    def js(self, expr):
        v = self.ev("(() => { " + expr + " })()")
        return v

    def jsjson(self, expr):
        return json.loads(self.ev("JSON.stringify((() => { " + expr + " })())"))

    def wait_for(self, expr, timeout=8.0):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.ev(expr):
                    return True
            except (RuntimeError, TimeoutError):
                pass
            time.sleep(0.1)
        return False

    def close(self):
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass


class Env:
    def __init__(self, keep=False):
        self.keep = keep
        self.edge = None
        self.proc = None
        self.server = None
        self.profile = None
        self.cdp = None
        self.browser = "unknown"
        self.port = None
        self.url = None

    def start_server(self, root, label="main"):
        port = free_port()
        proc = subprocess.Popen(
            [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
            cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        wait_http("http://127.0.0.1:%d/index.html" % port)
        return proc, "http://127.0.0.1:%d/" % port, port

    def start_browser(self):
        self.profile = tempfile.mkdtemp(prefix="ef-smoke-")
        dbg = free_port()
        self.proc = subprocess.Popen([
            edge_path(),
            "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions",
            "--disable-background-networking", "--mute-audio",
            "--disable-features=Translate,MediaRouter",
            "--user-data-dir=" + self.profile,
            "--remote-debugging-port=" + str(dbg), "--remote-allow-origins=*",
            "about:blank",
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_http("http://127.0.0.1:%d/json/version" % dbg, timeout=25)
        with urllib.request.urlopen("http://127.0.0.1:%d/json/version" % dbg, timeout=5) as r:
            self.browser = json.load(r).get("Browser", "unknown")
        with urllib.request.urlopen("http://127.0.0.1:%d/json/list" % dbg, timeout=5) as r:
            targets = json.load(r)
        page = next(t for t in targets if t.get("type") == "page")
        self.cdp = CDP(page["webSocketDebuggerUrl"])
        for domain in ("Page", "Runtime", "Log"):
            self.cdp.send(domain + ".enable")
        self.cdp.send("Emulation.setDeviceMetricsOverride", {
            "width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False,
        })

    def open(self, url):
        self.cdp.send("Page.navigate", {"url": url})
        ok = self.cdp.wait_for("document.readyState === 'complete' && document.body && document.body.dataset.ready === '1'", 15)
        if not ok:
            raise RuntimeError("页面未就绪: " + url)
        self.cdp.pump(0.3)

    def stop(self):
        if self.cdp:
            self.cdp.close()
        for proc in (self.proc, self.server):
            if proc and proc.poll() is None:
                try:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                except Exception:  # noqa: BLE001
                    proc.kill()
        if self.profile and not self.keep:
            time.sleep(0.4)
            shutil.rmtree(self.profile, ignore_errors=True)


def record(cid, name, ok, measured, skip=False):
    result = "SKIP" if skip else ("PASS" if ok else "FAIL")
    results.append({"id": cid, "name": name, "result": result, "measured": measured})
    print("%-6s %-4s %s | %s" % (cid, result, name, measured))


# ---------------------------------------------------------------- checks
def run_checks(env, only):
    cdp = env.cdp
    home = env.url

    def offered(cid):
        return not only or cid in only

    def do(cid, name, fn):
        if not offered(cid):
            return
        try:
            ok, measured = fn()
            record(cid, name, ok, measured)
        except Exception as exc:  # noqa: BLE001
            record(cid, name, False, "执行出错: %s" % str(exc)[:220])

    # ---- 静态 / 数据 ----
    def p0_01():
        need = ["index.html", "comps.json", "README.md",
                "tools/verify_data.py", "tools/download_icons.py", "tools/smoke_cdp.py", "tools/inline_data.py"]
        miss = [f for f in need if not os.path.exists(os.path.join(ROOT, f))]
        icons = [f for f in os.listdir(os.path.join(ROOT, "images", "characters")) if f.endswith(".png")]
        return (not miss and len(icons) == 36,
                "骨架 %d/%d，头像 %d 张%s" % (len(need) - len(miss), len(need), len(icons),
                                         "" if not miss else "，缺 " + ",".join(miss)))
    do("P0-01", "骨架文件与图标目录齐全", p0_01)

    def p0_02():
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "verify_data.py")],
                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        line = [l for l in (r.stdout or "").splitlines() if l.startswith("RESULT")]
        return (r.returncode == 0, (line[0] if line else "无 RESULT 行") + " (exit %d)" % r.returncode)
    do("P0-02", "comps.json schema/引用/计数校验", p0_02)

    def p0_03():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        names = sorted(f for f in os.listdir(os.path.join(ROOT, "images", "characters")) if f.lower().endswith(".png"))
        bad, miss = [], []
        want = set()
        for ch in data["characters"]:
            f = ch.get("file") + ".png"
            want.add(f)
            if f not in names:
                miss.append(ch.get("file"))
                continue
            pth = os.path.join(ROOT, "images", "characters", f)
            with open(pth, "rb") as fh:
                head = fh.read(24)
            if struct.unpack(">II", head[16:24]) != (228, 282) or os.path.getsize(pth) < 10240:
                bad.append(f)
        extra = sorted(set(names) - want)
        ok = not miss and not bad and not extra and len(want) == 36
        return ok, "36 名干员头像：存在 %d/36（大小写精确）、228×282 且 >10KB 的 %d；缺失 %s；多余 %d" % (
            36 - len(miss), 36 - len(bad) - len(miss), ",".join(miss) or "无", len(extra))
    do("P0-03", "36 张头像文件存在且大小写与 file 一致", p0_03)

    def p0_04():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        base, local = data["iconBase"], data["iconLocalBase"]
        chars = data["characters"]
        wm = data["weapons"]
        bad, item_files = [], set()
        for ch in chars:
            f = ch.get("file")
            if ch.get("avatar") != base + f + ".png" or ch.get("avatarLocal") != local + f + ".png":
                bad.append(ch["name"] + " 头像双链不一致")
            if ch.get("avatarLocal") and not os.path.exists(os.path.join(ROOT, ch["avatarLocal"])):
                bad.append(ch["name"] + " 本地头像缺失")
            for piece in ch.get("equipment") or []:
                if piece.get("iconLocal"):
                    item_files.add(piece["iconLocal"])
                    if not os.path.exists(os.path.join(ROOT, piece["iconLocal"])):
                        bad.append(ch["name"] + "/" + piece["name"] + " 本地图标缺失")
        for nm, w in wm.items():
            if w.get("iconLocal"):
                item_files.add(w["iconLocal"])
                if not os.path.exists(os.path.join(ROOT, w["iconLocal"])):
                    bad.append(nm + " 本地图标缺失")
            if w.get("icon") and not str(w.get("icon")).startswith("https://"):
                bad.append(nm + " icon 非 https")
        ok = not bad and len(chars) == 36
        return ok, "36 名干员 avatar/avatarLocal 与 file 一致、本地存在；物品/武器本地图标 %d 个齐全%s" % (
            len(item_files), "" if not bad else "；异常 " + ",".join(bad[:4]))
    do("P0-04", "头像/武器图标双链与本地文件一致", p0_04)

    # ---- 首页 ----
    def p0_05():
        d = cdp.jsjson("""
          const cards = [...document.querySelectorAll('#grid .card')];
          return { n: cards.length, names: [...document.querySelectorAll('#grid .card-name')].map(e => e.textContent),
                   source: document.body.dataset.source };
        """)
        ok = d["n"] == 6 and len(d["names"]) == 6 and d["source"] == "json"
        return ok, "%d 张 · %s（data-source=%s → http 下读的是 comps.json）" % (
            d["n"], "/".join(d["names"]), d["source"])
    do("P0-05", "首页渲染 6 张流派卡", p0_05)

    def p0_06():
        d = cdp.jsjson("""
          const g = getComputedStyle(document.getElementById('grid'));
          const xs = [...new Set([...document.querySelectorAll('#grid .card')]
            .map(c => Math.round(c.getBoundingClientRect().left)))];
          return { cols: xs.length, gap: g.gap, xs };
        """)
        return (d["cols"] == 3 and d["gap"] == "20px",
                "1440px 下 %d 列，gap=%s，列左缘=%s" % (d["cols"], d["gap"], d["xs"]))
    do("P0-06", "首页网格 3 列、gap 20px", p0_06)

    def p0_07():
        pad = cdp.js("return getComputedStyle(document.querySelector('#grid .card')).padding;")
        return pad == "20px", "卡片 padding=%s" % pad
    do("P0-07", "卡片内边距 20px", p0_07)

    def p0_16():
        delays = cdp.jsjson("return [...document.querySelectorAll('#grid .card')].map(c => getComputedStyle(c).animationDelay);")
        want = ["%ss" % (0 if i == 0 else round(i * 0.06, 2)) for i in range(6)]
        nums = [to_float(x) for x in delays]
        ok = len(nums) == 6 and all(abs(nums[i] - i * 0.06) < 0.001 for i in range(6))
        return ok, "animation-delay=%s（步进 60ms）" % ",".join(delays)
    do("P0-16", "入场动画逐张 +60ms 延迟", p0_16)

    def p0_18():
        dur = cdp.js("return getComputedStyle(document.getElementById('view-home')).transitionDuration;")
        return abs(to_float(dur) - 0.18) < 0.005, "view transition-duration=%s" % dur
    do("P0-18", "流派页切换淡入淡出 180ms", p0_18)

    def p0_17():
        box = cdp.jsjson("""
          const r = document.querySelector('#grid .card').getBoundingClientRect();
          return { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) };
        """)
        cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": box["x"], "y": box["y"], "button": "none"})
        time.sleep(0.35)
        d = cdp.jsjson("""
          const c = document.querySelector('#grid .card');
          const s = getComputedStyle(c);
          return { hover: !!document.querySelector('#grid .card:hover'),
                   border: s.borderTopColor, transform: s.transform, transition: s.transitionDuration };
        """)
        ok = d["hover"] and d["border"] == "rgb(232, 255, 89)" and "-2" in d["transform"].replace(" ", "")
        return ok, "hover=%s border=%s transform=%s transition=%s" % (
            d["hover"], d["border"], d["transform"], d["transition"])
    do("P0-17", "悬停：柠檬黄边框 + 上移 2px / 150ms", p0_17)

    def p0_15a():
        d = cdp.jsjson("""
          const de = document.documentElement;
          return { overflow: de.scrollWidth - de.clientWidth, inner: window.innerWidth };
        """)
        return d["overflow"] <= 1, "1440×900：scrollWidth-clientWidth=%d，innerWidth=%d" % (d["overflow"], d["inner"])
    do("P0-15", "桌面 1440 无横向溢出", p0_15a)

    # ---- 进入详情 ----
    def p0_08():
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        ok = cdp.wait_for("!document.getElementById('view-arch').hidden && getComputedStyle(document.getElementById('view-arch')).opacity === '1'", 6)
        d = cdp.jsjson("""
          const h = document.getElementById('view-arch');
          return { visible: !h.hidden, opacity: getComputedStyle(h).opacity,
                   title: (document.querySelector('#view-arch h2') || {}).textContent || '',
                   comp: (document.querySelector('#view-arch .comp-name') || {}).textContent || '',
                   title_tag: document.title };
        """)
        ok = ok and d["comp"] == "明河弭弗物理队"
        return ok, "进入「%s」→ 主方案「%s」，opacity=%s" % (d["title"], d["comp"], d["opacity"])
    do("P0-08", "点卡片进流派详情页", p0_08)

    def p0_09():
        d = cdp.jsjson("""
          const card = document.querySelector('#view-arch .panel .opcard');
          if (!card) return { found: false };
          const ava = card.querySelector('.ava').getBoundingClientRect();
          const slots = card.querySelectorAll('.gearslot').length;
          const groups = [...card.querySelectorAll('.wgroup .wlabel')].map(e => e.textContent.trim());
          const gi = [...card.querySelectorAll('.gicon')].map(e => {
            const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)];
          });
          return { found: true, ava: [Math.round(ava.width), Math.round(ava.height)],
                   slots, groups, gi: gi[0] || null };
        """)
        ok = (d.get("found") and d["ava"] == [64, 64] and d["slots"] == 4
              and len(d["groups"]) >= 2 and d["gi"] == [40, 40])
        return ok, "卡片头像 %s、装备格 %d、装备图标 %s、武器组 %s" % (
            d.get("ava"), d.get("slots", 0), d.get("gi"), "/".join(d.get("groups") or []))
    do("P0-09", "干员卡片三段式布局", p0_09)

    def p0_13():
        cdp.wait_for("[...document.images].every(i => i.complete && i.naturalWidth > 0)", 8)
        d = cdp.jsjson("""
          const imgs = [...document.images];
          const bad = imgs.filter(i => !(i.complete && i.naturalWidth > 0)).map(i => i.getAttribute('src'));
          return { total: imgs.length, ok: imgs.length - bad.length, bad: bad.slice(0, 5) };
        """)
        ok = not d["bad"] and d["total"] > 0
        return ok, "img %d/%d 已解码（naturalWidth>0）%s" % (d["ok"], d["total"],
                                                          "" if not d["bad"] else "，坏图 " + ",".join(d["bad"]))
    do("P0-13", "本地图标全部加载成功", p0_13)

    def p1_07():
        d = cdp.jsjson("""
          const heads = [...document.querySelectorAll('.sub-head')];
          const targets = heads.map(b => !!document.getElementById(b.getAttribute('aria-controls'))).filter(Boolean).length;
          const noalt = [...document.images].filter(i => !i.hasAttribute('alt')).length;
          return { heads: heads.length, targets, noalt, lang: document.documentElement.lang,
                   buttons: document.querySelectorAll('button').length };
        """)
        ok = d["heads"] >= 1 and d["targets"] == d["heads"] and d["noalt"] == 0 and d["lang"] == "zh-CN"
        return ok, "sub-head=%d targets=%d img缺alt=%d lang=%s" % (
            d["heads"], d["targets"], d["noalt"], d["lang"])
    do("P1-07", "aria-expanded/aria-controls/alt/lang 齐全", p1_07)

    def p1_10():
        d0 = cdp.jsjson("window.scrollTo(0, 0); const b = document.querySelector('.sub-head'); const r = b.getBoundingClientRect(); return {y: window.scrollY, top: Math.round(r.top)};")
        cdp.js("document.querySelector('.sub-head').click(); return 1;")
        time.sleep(0.45)
        d1 = cdp.jsjson("const b = document.querySelector('.sub-head'); return {y: window.scrollY, top: Math.round(b.getBoundingClientRect().top)};")
        ok = abs(d1["y"] - d0["y"]) <= 1 and abs(d1["top"] - d0["top"]) <= 1
        return ok, "展开前后 scrollY %d→%d，卡顶 %d→%d" % (d0["y"], d1["y"], d0["top"], d1["top"])
    do("P1-10", "展开时页面不跳动", p1_10)

    def p0_10():
        if cdp.ev("(() => { const b = document.querySelector('.sub-head'); return b && b.getAttribute('aria-expanded') !== 'true'; })()"):
            cdp.js("document.querySelector('.sub-head').click(); return 1;")
            time.sleep(0.4)
        d = cdp.jsjson("""
          const b = document.querySelector('.sub-head');
          const body = document.getElementById(b.getAttribute('aria-controls'));
          const cs = getComputedStyle(body);
          return { expanded: b.getAttribute('aria-expanded'),
                   maxH: body.style.maxHeight, computed: cs.maxHeight,
                   h: Math.round(body.getBoundingClientRect().height),
                   rows: body.querySelectorAll('.opcard').length,
                   open: document.querySelector('.sub').classList.contains('open'),
                   dur: cs.transitionDuration };
        """)
        ok = d["expanded"] == "true" and d["open"] and d["h"] > 40 and d["rows"] >= 3
        return ok, "aria-expanded=%s 高度=%dpx（max-height=%s）表格行=%d" % (
            d["expanded"], d["h"], d["maxH"], d["rows"])
    do("P0-10", "点副方案原地展开（含装备表）", p0_10)

    def p0_19():
        dur = cdp.js("const b = document.querySelector('.sub-head'); const body = document.getElementById(b.getAttribute('aria-controls')); return getComputedStyle(body).transitionDuration;")
        return abs(to_float(dur) - 0.2) < 0.005, "sub-body transition-duration=%s" % dur
    do("P0-19", "副方案展开过渡 200ms", p0_19)

    def p0_11():
        cdp.js("document.querySelector('.sub-head').click(); return 1;")
        time.sleep(0.4)
        d = cdp.jsjson("""
          const b = document.querySelector('.sub-head');
          const body = document.getElementById(b.getAttribute('aria-controls'));
          return { expanded: b.getAttribute('aria-expanded'),
                   h: Math.round(body.getBoundingClientRect().height),
                   maxH: getComputedStyle(body).maxHeight };
        """)
        ok = d["expanded"] == "false" and d["h"] <= 1
        return ok, "aria-expanded=%s 高度=%dpx max-height=%s" % (d["expanded"], d["h"], d["maxH"])
    do("P0-11", "再次点击收起", p0_11)

    def p1_08():
        tmp = tempfile.mkdtemp(prefix="ef-mutate-")
        try:
            shutil.copy(os.path.join(ROOT, "index.html"), tmp)
            shutil.copytree(os.path.join(ROOT, "images"), os.path.join(tmp, "images"))
            shutil.copytree(os.path.join(ROOT, "vendor"), os.path.join(tmp, "vendor"))
            with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
                data = json.load(fh)
            main = data["archetypes"][0]["mainComp"]
            main.pop("notes", None)
            first_ref = main["ops"][0].get("ref")
            for ch in data["characters"]:
                if ch.get("name") == first_ref:
                    ch.pop("equipment", None)
                    ch.pop("equipmentVariants", None)
                    ch.pop("equipmentSource", None)
                    ch["weapons"] = {}
            data["archetypes"][2].pop("subComps", None)
            data["archetypes"][4]["mainComp"]["ops"] = data["archetypes"][4]["mainComp"]["ops"][:3]
            with open(os.path.join(tmp, "comps.json"), "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
            proc, url, _ = env.start_server(tmp, "mutate")
            try:
                env.open(url)
                d = cdp.jsjson("""
                  const cards = document.querySelectorAll('#grid .card').length;
                  document.querySelectorAll('#grid .card')[0].click();
                  return { cards, ready: document.body.dataset.ready, err: !!document.querySelector('#boot-error:not([hidden])') };
                """)
                time.sleep(0.5)
                d2 = cdp.jsjson("""
                  const v = document.getElementById('view-arch');
                  return { panel: !!v.querySelector('.panel'),
                           comps: v.querySelectorAll('.sub').length,
                           emptySlots: [...v.querySelectorAll('.opcard')].filter(c => [...c.querySelectorAll('.gearslot .gname')].some(n => n.textContent.trim() === '装备待补')).length,
                           wempty: v.querySelectorAll('.opcard .wempty').length };
                """)
                ok = (d["cards"] == 6 and d["ready"] == "1" and not d["err"] and d2["panel"]
                      and d2["emptySlots"] >= 1)
                return ok, "缺字段副本：卡片=%d 装备待补槽=%d 武器待补=%d 面板=%s 崩溃=%s" % (
                    d["cards"], d2["emptySlots"], d2["wempty"], d2["panel"], d["err"])
            finally:
                proc.terminate()
                time.sleep(0.3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            env.open(home)
    do("P1-08", "数据缺字段时降级不崩（显示待补）", p1_08)

    def p0_12():
        env.open(home)  # 回到正常数据
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 6)
        cdp.js("document.querySelector('.back').click(); return 1;")
        ok = cdp.wait_for("!document.getElementById('view-home').hidden && document.querySelectorAll('#grid .card').length === 6", 6)
        d = cdp.jsjson("return { home: !document.getElementById('view-home').hidden, arch: document.getElementById('view-arch').hidden, cards: document.querySelectorAll('#grid .card').length };")
        ok = ok and d["home"] and d["arch"] and d["cards"] == 6
        return ok, "返回后 home 可见=%s，arch 隐藏=%s，卡片=%d" % (d["home"], d["arch"], d["cards"])
    do("P0-12", "返回流派总览", p0_12)

    def p0_24():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        want = set()
        for a in data["archetypes"]:
            for comp in [a["mainComp"]] + a.get("subComps", []):
                for op in comp["ops"]:
                    if op.get("kind") == "flex":
                        want.add(op.get("name") or "补位")
                        continue
                    want.add(op["ref"])
                    for alt in op.get("alternatives") or []:
                        want.add(alt)
        dom = set()
        for i in range(len(data["archetypes"])):
            cdp.js("document.querySelectorAll('#grid .card')[%d].click(); return 1;" % i)
            cdp.wait_for("!document.getElementById('view-arch').hidden", 6)
            names = cdp.jsjson("return [...new Set([...document.querySelectorAll('#view-arch .ava-name, #view-arch .op-name, #view-arch .alt-name')].map(e => e.textContent.trim()))];")
            dom |= set(names)
            cdp.js("document.querySelector('.back').click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        ok = dom == want
        return ok, "DOM %d 人 / 数据(ref+备选) %d 人%s" % (len(dom), len(want),
                                                    "" if ok else "，差集 " + ",".join(sorted(dom ^ want)))
    do("P0-24", "配队 DOM 干员集合 == comps.json 引用", p0_24)

    # ---- 控制台 ----
    def p0_21():
        cdp.pump(0.5)
        bad = []
        for e in cdp.events:
            m = e.get("method")
            if m == "Runtime.exceptionThrown":
                bad.append("exception")
            elif m == "Log.entryAdded":
                entry = e["params"]["entry"]
                blob = (entry.get("text") or "") + " " + (entry.get("url") or "")
                if entry.get("level") == "error" and "favicon" not in blob:
                    bad.append(entry.get("text", "")[:80])
            elif m == "Runtime.consoleAPICalled" and e["params"].get("type") == "error":
                bad.append("console.error")
        return (not bad, "%d 条 error 级事件%s" % (len(bad), "" if not bad else "：" + " | ".join(bad[:3])))
    do("P0-21", "主流程无 console/JS 错误", p0_21)

    # ---- 移动端 / reduced motion ----
    def p0_15b():
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 3, "mobile": True})
        time.sleep(0.4)
        d = cdp.jsjson("""
          const de = document.documentElement;
          const g = getComputedStyle(document.getElementById('grid'));
          const xs = [...new Set([...document.querySelectorAll('#grid .card')].map(c => Math.round(c.getBoundingClientRect().left)))];
          return { overflow: de.scrollWidth - de.clientWidth, inner: window.innerWidth, cols: xs.length, gap: g.gap };
        """)
        ok = d["overflow"] <= 1 and d["cols"] == 1
        return ok, "390×844：溢出=%dpx，列数=%d，innerWidth=%d" % (d["overflow"], d["cols"], d["inner"])
    do("P0-15b", "手机 390 单列且无横向溢出", p0_15b)

    def p1_01():
        cols = cdp.js("const xs = [...new Set([...document.querySelectorAll('#grid .card')].map(c => Math.round(c.getBoundingClientRect().left)))]; return xs.length;")
        return cols == 1, "390px 下卡片列数=%d（单列）" % cols
    do("P1-01", "移动端单列（3→2→1 断点生效）", p1_01)

    def p1_06():
        h = cdp.js("return Math.round(document.querySelector('#grid .card').getBoundingClientRect().height);")
        return h >= 44, "390px 卡片高 %dpx（≥44 触控目标）" % h
    do("P1-06", "移动端卡片触控高度 ≥44px", p1_06)

    def p1_09():
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 320, "height": 720, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.35)
        d = cdp.jsjson("const de = document.documentElement; return { overflow: de.scrollWidth - de.clientWidth, inner: window.innerWidth };")
        return d["overflow"] <= 1, "320×720：溢出=%dpx，innerWidth=%d" % (d["overflow"], d["inner"])
    do("P1-09", "320px 极窄仍不溢出", p1_09)

    def p0_20():
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
        time.sleep(0.3)
        d = cdp.jsjson("""
          const c = document.querySelector('#grid .card');
          const s = getComputedStyle(c);
          return { mq: window.matchMedia('(prefers-reduced-motion: reduce)').matches,
                   anim: s.animationDuration, delay: s.animationDelay,
                   view: getComputedStyle(document.getElementById('view-home')).transitionDuration };
        """)
        ok = d["mq"] and to_float(d["anim"]) <= 0.001 and to_float(d["view"]) <= 0.001
        return ok, "matchMedia=%s animation=%s delay=%s view=%s" % (
            d["mq"], d["anim"], d["delay"], d["view"])
    do("P0-20", "prefers-reduced-motion 全量降级", p0_20)

    def p1_04():
        cdp.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "no-preference"}]})
        cdp.send("Runtime.evaluate", {"expression": "document.activeElement && document.activeElement.blur();"})
        d = None
        for _ in range(32):
            for typ in ("rawKeyDown", "keyUp"):
                cdp.send("Input.dispatchKeyEvent", {
                    "type": typ, "key": "Tab", "code": "Tab",
                    "windowsVirtualKeyCode": 9, "nativeVirtualKeyCode": 9,
                })
            time.sleep(0.12)
            d = cdp.jsjson("""
              const a = document.activeElement;
              const s = a ? getComputedStyle(a) : null;
              return { tag: a ? a.tagName : '', cls: a ? a.className : '',
                       outline: s ? s.outlineWidth + ' ' + s.outlineStyle : '' };
            """)
            if d["tag"] == "BUTTON" and "card" in d["cls"]:
                break
        ok = d and d["tag"] == "BUTTON" and "card" in d["cls"] and d["outline"].startswith("2px")
        return ok, "Tab 后焦点=%s.%s，outline=%s" % (d["tag"], d["cls"], d["outline"])
    do("P1-04", "键盘 Tab 可达且焦点环可见", p1_04)

    def p1_02():
        d = cdp.jsjson("""
          const nav = performance.getEntriesByType('navigation')[0] || {};
          return { dcl: Math.round(nav.domContentLoadedEventEnd || 0), load: Math.round(nav.loadEventEnd || 0) };
        """)
        ok = 0 < d["dcl"] < 500
        return ok, "DCL=%dms loadEnd=%dms（预算 <500ms）" % (d["dcl"], d["load"])
    do("P1-02", "首屏 DCL < 500ms", p1_02)

    def p1_03():
        total, n = 0, 0
        for base in ("images/characters", "images/items", "vendor"):
            for r, _, fs in os.walk(os.path.join(ROOT, base)):
                for f in fs:
                    total += os.path.getsize(os.path.join(r, f))
                    n += 1
        for f in ("index.html", "comps.json"):
            total += os.path.getsize(os.path.join(ROOT, f))
            n += 1
        ok = total < 4_000_000
        return ok, "%d 个文件共 %.2f MB（含 36 头像 + 物品图标 + html2canvas，预算 4MB）" % (
            n, total / 1e6)
    do("P1-03", "静态资源总量 < 4MB", p1_03)

    def p1_05():
        bg = "#0C0D0F"
        pairs = {"正文 #E8EAED": "#E8EAED", "次要 #8B929C": "#8B929C", "正文说明 #C3CBD4": "#C3CBD4",
                 "强调 #E8FF59": "#E8FF59", "弱化 #7B838E": "#7B838E"}
        ratios = {k: round(contrast(v, bg), 2) for k, v in pairs.items()}
        ok = (ratios["正文 #E8EAED"] >= 7 and ratios["次要 #8B929C"] >= 4.5
              and ratios["正文说明 #C3CBD4"] >= 7 and ratios["弱化 #7B838E"] >= 4.5)
        return ok, "对比度 " + "、".join("%s=%.1f:1" % (k.split()[1], v) for k, v in ratios.items())
    do("P1-05", "文字对比度达标（正文≥7:1，次要≥4.5:1）", p1_05)

    def p0_14():
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 6)
        r = cdp.jsjson("""
          const img = document.querySelector('#view-arch .panel .ava img');
          if (!img) return { found: false };
          img.dataset.stage = '0';
          img.dataset.raw = 'images/characters/__missing_raw__.png';
          img.src = 'images/characters/__missing_local__.png';
          return { found: true, alt: img.alt };
        """)
        if not r.get("found"):
            return False, "没有可测的头像"
        ok = cdp.wait_for("""
          (() => { const h = document.querySelector('#view-arch .panel .ava'); return h && h.classList.contains('is-fallback'); })()
        """, 10)
        d = cdp.jsjson("""
          const h = document.querySelector('#view-arch .panel .ava');
          const fb = h.querySelector('.op-fb');
          const cs = getComputedStyle(fb);
          const hr = h.getBoundingClientRect(), fr = fb.getBoundingClientRect();
          const nm = document.querySelector('#view-arch .panel .oc-left .ava-name');
          return { text: fb.textContent.trim(), display: cs.display, pos: cs.position,
                   fontSize: parseFloat(cs.fontSize), avaW: Math.round(hr.width),
                   fbW: Math.round(fr.width), fbH: Math.round(fr.height),
                   overlapName: nm ? (fr.bottom > nm.getBoundingClientRect().top + 1) : false,
                   imgs: h.querySelectorAll('img').length };
        """)
        ok = (ok and d["text"] == "明" and d["display"] == "grid" and d["pos"] == "absolute"
              and d["fontSize"] <= d["avaW"] / 2 and d["fbW"] <= d["avaW"] + 1
              and not d["overlapName"] and d["imgs"] == 0)
        return ok, "本地→raw 两级失败：首字=%s display=%s position=%s 字号=%.0fpx 容器=%dpx 块=%d×%d 压到名字=%s" % (
            d["text"], d["display"], d["pos"], d["fontSize"], d["avaW"], d["fbW"], d["fbH"], d["overlapName"])
    do("P0-14", "头像加载失败回退：小尺寸色块首字、不盖名字", p0_14)

    # ---- 装备 / 过期提示 / 文档 ----
    def p0_25():
        def grab(name):
            return cdp.jsjson("""
              const card = [...document.querySelectorAll('#view-arch .opcard')]
                .find(c => c.dataset.op === %s);
              if (!card) return null;
              return {
                gears: [...card.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()),
                levels: [...card.querySelectorAll('.gearslot .lvl')].map(e => e.textContent.trim()),
                groups: [...card.querySelectorAll('.wlabel')].map(e => e.textContent.trim()),
                weapons: [...card.querySelectorAll('.wname')].map(e => e.textContent.trim()),
                warn: (card.querySelector('.oc-warn') || {}).textContent || ''
              };
            """ % json.dumps(name, ensure_ascii=False))

        phys = {"明河": grab("明河"), "米米诺": grab("米米诺")}
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        cdp.js("document.querySelectorAll('#grid .card')[1].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 6)
        kay = grab("小刻")
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)

        mh, mm = phys["明河"], phys["米米诺"]
        ok = bool(mh and mm and kay)
        detail = []
        if mh:
            ok = ok and len(mh["gears"]) == 4 and all(lv == "Lv.70" for lv in mh["levels"]) \
                 and "脉冲式轻甲" in mh["gears"] and "生物辅助护板" in mh["gears"] \
                 and mh["weapons"] == ["唤月", "聚合工业", "白夜新星"] \
                 and mh["groups"] == ["专武", "其他"]
            detail.append("明河 4 件/Lv.70/专武唤月+其他 2 把")
        if mm:
            ok = ok and len(mm["gears"]) == 4 \
                 and mm["weapons"] == ["明日之星"] and mm["groups"] == ["专武"]
            detail.append("米米诺 4 件 + 专武明日之星（无纯猜测红字）")
        if kay:
            ok = ok and len(kay["gears"]) == 4 and "拓荒增重钢甲" in kay["gears"] \
                 and kay["weapons"] == ["甜美交易", "灯火使命", "J.E.T.", "突击流星"] \
                 and kay["groups"] == ["专武", "过渡", "其他"]
            detail.append("小刻 4 件 + 专武/过渡/其他 4 把")
        return ok, "；".join(detail)
    do("P0-25", "明河/小刻/米米诺 三人卡片数据", p0_25)

    def p0_26():
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 6)
        d = cdp.jsjson("""
          const src = document.querySelector('#view-arch .panel .eq-src');
          const cards = document.querySelectorAll('#view-arch .panel .opcard').length;
          const srcLines = document.querySelectorAll('#view-arch .panel .oc-src').length;
          return { src: src ? src.textContent.trim() : '', cards, srcLines };
        """)
        ok = bool(d["src"]) and "装备数据随社区攻略更新补全" in d["src"] and d["srcLines"] >= 3
        return ok, "%d 张干员卡、%d 条卡内来源｜%s" % (
            d["cards"], d["srcLines"], (d["src"] or "")[:56])
    do("P0-26", "卡内装备来源 + 汇总说明", p0_26)

    def p0_27():
        results = []
        for shift, want in ((0, "ok"), (20, "warn"), (40, "stale")):
            src = ("(function(){var s=%d*86400000;var n=Date.now.bind(Date);"
                   "Date.now=function(){return n()+s;};})();" % shift)
            ident = cdp.send("Page.addScriptToEvaluateOnNewDocument",
                             {"source": src})["identifier"]
            try:
                cdp.send("Page.reload", {"ignoreCache": True})
                if not cdp.wait_for("document.body && document.body.dataset.ready === '1'", 15):
                    return False, "第 %d 天场景加载超时" % shift
                cdp.pump(0.2)
                d = cdp.jsjson("""
                  const bar = document.getElementById('stale-bar');
                  return { stale: document.body.dataset.stale,
                           days: document.body.dataset.staleDays,
                           hidden: bar.hidden,
                           cls: bar.className,
                           text: (document.getElementById('stale-text').textContent || '').slice(0, 44) };
                """)
            finally:
                cdp.send("Page.removeScriptToEvaluateOnNewDocument", {"identifier": ident})
            results.append((shift, want, d))
            ok = d["stale"] == want
            if want == "ok":
                ok = ok and d["hidden"]
            else:
                ok = ok and (not d["hidden"]) and ("is-" + want) in d["cls"]
            if not ok:
                return False, "第 %d 天期望 %s，实测 %s（hidden=%s）" % (shift, want, d["stale"], d["hidden"])
        # 收尾：恢复正常时钟，避免后续检查看到被推移的页面
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 15)
        return True, "0 天隐藏 / 20 天 is-warn / 40 天 is-stale（时钟用 CDP 偏移，未改产品代码）"
    do("P0-27", "过期提示 14/30 天两级生效", p0_27)

    def p0_28():
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fh:
            txt = fh.read()
        need = ["inline_data.py", "comps.json", "刷新", "三步"]
        miss = [w for w in need if w not in txt]
        seg = ""
        for line in txt.splitlines():
            if "python tools/inline_data.py" in line:
                seg = line.strip()
                break
        return (not miss, "README 命中 %d/%d 关键词%s" % (
            len(need) - len(miss), len(need),
            "" if not miss else "，缺 " + ",".join(miss)) + ("｜" + seg[:50] if seg else ""))
    do("P0-28", "README 写清「改 JSON → inline_data → 刷新」", p0_28)

    def p0_29():
        d = cdp.jsjson("""
          const home = document.getElementById('view-home');
          const m = document.getElementById('matrix-block');
          const entry = document.getElementById('open-chars');
          return { matrix: !!m, matrixRefs: (home.innerHTML.match(/matrix-block/g) || []).length,
                   entry: !!entry,
                   en: entry ? (entry.querySelector('.card-en') || {}).textContent || '' : '',
                   name: entry ? (entry.querySelector('.card-name') || {}).textContent || '' : '',
                   line: entry ? (entry.querySelector('.card-line') || {}).textContent || '' : '' };
        """)
        ok = (not d["matrix"] and d["matrixRefs"] == 0 and d["entry"]
              and d["name"] == "全部角色" and d["en"] == "ALL OPERATORS"
              and "1.7 全干员档案" in d["line"])
        return ok, "matrix-block=%s；入口=「%s / %s」" % (d["matrix"], d["en"], d["name"])
    do("P0-29", "首页删掉基质一图流、加「全部角色」入口", p0_29)

    def p0_30():
        d = cdp.jsjson("""
          const cards = [...document.querySelectorAll('#cc-block .cc-card')];
          return { n: cards.length, tags: cards.map(c => (c.querySelector('.cc-tag') || {}).textContent || ''),
                   anchors: cards.map(c => c.tagName), hrefs: cards.map(c => c.getAttribute('href') || ''),
                   targets: cards.map(c => c.getAttribute('target') || ''), rels: cards.map(c => c.getAttribute('rel') || '') };""")
        ok = (d["n"] == 2 and d["tags"] == ["查看 PV ›", "查看 PV ›"] and d["anchors"] == ["A", "A"]
              and all(h.startswith("https://") for h in d["hrefs"])
              and all(t == "_blank" for t in d["targets"]) and all("noopener" in r for r in d["rels"]))
        return ok, "危机合约 %d 张：标签=%s；外链 host=%s；target=%s" % (
            d["n"], "/".join(d["tags"]), "/".join(h.split("/")[2] for h in d["hrefs"]), "/".join(sorted(set(d["targets"]))))
    do("P0-30", "危机合约两张卡改外链「查看 PV ›」（新窗口，不留死链）", p0_30)

    def p0_31():
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 6)
        cdp.js("document.querySelector('#view-arch .panel [data-poster]').click(); return 1;")
        ok = cdp.wait_for("(() => { const i = document.getElementById('poster-img'); "
                          "return i && i.complete && i.naturalWidth > 0; })()", 30)
        if not ok:
            d = cdp.jsjson("""
              const fail = document.querySelector('#poster-modal .poster-fail');
              return { fail: fail ? fail.textContent.trim() : '' };
            """)
            return False, "未出图：%s" % (d.get("fail") or "既无图也无失败提示")
        d = cdp.jsjson("""
          const i = document.getElementById('poster-img');
          return { w: i.naturalWidth, h: i.naturalHeight, len: i.src.length,
                   cards: (document.querySelector('#poster-stage .poster') || {}).childElementCount || 0 };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        ok = d["w"] == 750 and 1000 <= d["h"] <= 2600 and d["len"] > 20000
        return ok, "PNG %d×%d，data URL %d KB（高度随干员数自适应）" % (
            d["w"], d["h"], d["len"] // 1024)
    do("P0-31", "一图流海报 750 宽、高度自适应", p0_31)

    def p0_32():
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const it = [...document.querySelectorAll('#view-arch .witem')]
            .find(e => (e.querySelector('.wname') || {}).textContent.trim() === '唤月');
          if (!it) return { found: false };
          it.click();
          const m = document.getElementById('weapon-modal');
          const links = [...m.querySelectorAll('a[href]')].map(a => ({ href: a.getAttribute('href'), t: a.getAttribute('target') }));
          return { found: true, open: !m.hidden,
                   text: m.textContent.replace(/\\s+/g, ' ').trim(),
                   tbd: m.querySelectorAll('.mx-tbd').length,
                   locs: m.querySelectorAll('.loc').length,
                   iframe: m.querySelectorAll('iframe, canvas').length,
                   links };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        hrefs = [x["href"] for x in d.get("links") or []]
        ok = (d.get("found") and d.get("open") and "该武器基质刷取地点待确认" in d["text"]
              and d.get("tbd") >= 3 and "刷取地点待确认" in d["text"] and d.get("locs") == 0
              and d.get("iframe") == 0
              and "https://opendfieldmap.cn/" in hrefs and "https://ef.yituliu.cn/" in hrefs
              and all(x["t"] == "_blank" for x in d.get("links") or []))
        return ok, "点「唤月」→ 属性待确认 %d 行、刷取地点待确认；外链=%s；嵌入地图/画布=%d" % (
            d.get("tbd"), " / ".join(hrefs), d.get("iframe"))
    do("P0-32", "无数据武器弹窗 → 待确认 + 两个第三方外链（不内嵌地图）", p0_32)

    def p0_33():
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        cdp.js("document.querySelectorAll('#grid .card')[4].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const it = [...document.querySelectorAll('#view-arch .witem')]
            .find(e => (e.querySelector('.wname') || {}).textContent.trim() === '十二问');
          if (!it) return { found: false };
          it.click();
          const m = document.getElementById('weapon-modal');
          const links = [...m.querySelectorAll('a[href]')].map(a => a.getAttribute('href'));
          return { found: true, open: !m.hidden,
                   text: m.textContent.replace(/\\s+/g, ' ').trim(),
                   locs: [...m.querySelectorAll('.loc')].map(e => e.textContent),
                   hint: (m.querySelector('.mx-note') || {}).textContent || '',
                   links, iframe: m.querySelectorAll('iframe, canvas').length,
                   foot: (m.querySelector('.mx-foot') || {}).textContent || '' };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        ok = (d.get("found") and d.get("open")
              and "敏捷提升" in d["text"] and "攻击提升" in d["text"] and "附术" in d["text"]
              and "供能高地" in "".join(d.get("locs") or [])
              and "使用谷地刻写券可定向锁定词条" in (d.get("hint") or "")
              and sorted(d.get("links") or []) == sorted(["https://opendfieldmap.cn/", "https://ef.yituliu.cn/"])
              and d.get("iframe") == 0 and "第三方工具" in (d.get("foot") or ""))
        return ok, "火队点「十二问」→ 敏捷提升/攻击提升/附术｜地点=%s｜提示=刻写券｜外链 2 个、iframe=%d" % (
            "/".join(d.get("locs") or []), d.get("iframe"))
    do("P0-33", "有数据武器弹窗：属性 + 地点文字 + 刻写券提示 + 外链", p0_33)

    def p0_34():
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        cdp.js("document.querySelectorAll('#grid .card')[1].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const card = [...document.querySelectorAll('#view-arch .opcard')]
            .find(c => c.dataset.op === '梨诺');
          if (!card) return { found: false };
          return { found: true, slots: card.querySelectorAll('.gearslot').length,
                   set: card.querySelectorAll('.gearset').length,
                   names: [...card.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()),
                   imgs: card.querySelectorAll('.gearslot .gicon img').length,
                   pending: card.querySelectorAll('.gear-pending').length };
        """)
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        ok = (d.get("found") and d["slots"] == 4 and d["set"] == 0 and d["imgs"] == 4
              and d["pending"] == 0 and d["names"] == ["长息装甲", "长息重手甲", "长息重护板", "长息加固板"])
        return ok, "梨诺装备=4 格图标槽（%s，img=%d）；套装块=%d" % (
            "/".join(d.get("names") or []), d.get("imgs", 0), d.get("set", 0))
    do("P0-34", "配队页装备固定 4 格图标槽（4 格真图）", p0_34)

    def p0_35():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        parts = [p for ch in data["characters"] for p in (ch.get("equipment") or []) if p.get("kind") == "part"]
        have = [p for p in parts if p.get("iconLocal") and os.path.exists(os.path.join(ROOT, p["iconLocal"]))]
        miss_parts = [p["name"] for p in parts if p not in have]
        wm = data["weapons"]
        names = set()
        for ch in data["characters"]:
            for b in ("signature", "battlepass", "transition", "other"):
                names |= set((ch.get("weapons") or {}).get(b, []))
        miss_w = []
        for nm in sorted(names):
            w = wm.get(nm) or {}
            if not (w.get("iconLocal") and os.path.exists(os.path.join(ROOT, w["iconLocal"]))):
                if not w.get("iconNote"):
                    miss_w.append(nm)
        ok = len(parts) > 0 and not miss_w and len(parts) - len(have) <= 8
        return ok, "装备部件 %d/%d 有本地图标（其余 %d 个走首字回退）；角色引用武器 %d 把，缺图未标注 %d（%s）" % (
            len(have), len(parts), len(parts) - len(have), len(names), len(miss_w), ",".join(miss_w[:4]) or "无")
    do("P0-35", "装备/武器图标落地本地（缺图走首字回退）", p0_35)

    def p0_36():
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        cdp.js("window.__h2c = window.html2canvas; window.html2canvas = undefined; return 1;")
        cdp.js("document.querySelector('#view-arch .panel [data-poster]').click(); return 1;")
        ok = cdp.wait_for("(() => !!document.querySelector('#poster-modal .poster-fail'))()", 10)
        d = cdp.jsjson("""
          const f = document.querySelector('#poster-modal .poster-fail');
          return { text: f ? f.textContent.replace(/\\s+/g, ' ').trim() : '' };
        """)
        cdp.js("window.html2canvas = window.__h2c; [...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        has = "截图生成失败，请直接截屏" in (d.get("text") or "")
        return (ok and has), "兜底文案=%s" % (d.get("text") or "")[:40]
    do("P0-36", "海报失败时显示「截图生成失败，请直接截屏」", p0_36)

    def p0_37():
        file_url = "file:///" + os.path.join(ROOT, "index.html").replace("\\", "/")
        cdp.send("Page.navigate", {"url": file_url})
        if not cdp.wait_for("document.body && document.body.dataset.ready === '1'", 15):
            return False, "file:// 页面未就绪"
        snap = cdp.js("return document.body.dataset.source || '';")
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        cdp.js("document.querySelector('#view-arch .panel [data-poster]').click(); return 1;")
        ok = cdp.wait_for(
            "(() => !!document.querySelector('#poster-img') || "
            "!!document.querySelector('#poster-modal .poster-fail'))()", 25)
        d = cdp.jsjson("""
          const img = document.getElementById('poster-img');
          const fail = document.querySelector('#poster-modal .poster-fail');
          return { img: img ? img.naturalWidth : 0, fail: fail ? fail.textContent.slice(0, 24) : '' };
        """)
        # 回到 http 现场，保证后续检查的环境与原意一致
        cdp.send("Page.navigate", {"url": home})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 15)
        mode = "出图 %dpx" % d["img"] if d.get("img") else ("兜底「%s」" % d.get("fail"))
        return (ok and (d.get("img") or d.get("fail"))), "file:// 直开：source=%s，海报→%s" % (snap, mode)
    do("P0-37", "file:// 直开时海报出图或明确兜底", p0_37)

    def p0_38():
        total = 0
        for i in range(6):
            cdp.js("document.querySelectorAll('#grid .card')[%d].click(); return 1;" % i)
            cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
            cdp.js("document.querySelectorAll('#view-arch .sub-head').forEach(function (b) {"
                   " if (b.getAttribute('aria-expanded') !== 'true') b.click(); }); return 1;")
            cdp.pump(0.35)
            total += cdp.js("return (document.body.textContent.match(/未收录/g) || []).length;")
            cdp.js("document.querySelector('.back').click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        return total == 0, "6 个流派（副方案全展开）「未收录」= %d 处" % total
    do("P0-38", "全页不再出现「未收录」", p0_38)

    def p0_39():
        cdp.js("document.querySelectorAll('#grid .card')[5].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const items = [...document.querySelectorAll('#view-arch .witem')];
          const tagNames = [...new Set(items.map(e => e.tagName))];
          const it = items.find(e => (e.querySelector('.wname') || {}).textContent.trim() === '显赫声名');
          if (!it) return { found: false };
          it.click();
          const m = document.getElementById('weapon-modal');
          return { found: true, tags: tagNames, open: !m.hidden,
                   text: m.textContent.replace(/\\s+/g, ' ').trim(),
                   locs: [...m.querySelectorAll('.loc')].map(e => e.textContent),
                   links: [...m.querySelectorAll('a[href]')].map(a => a.getAttribute('href')),
                   iframe: m.querySelectorAll('iframe, canvas').length };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        ok = (d.get("found") and d.get("tags") == ["BUTTON"] and d.get("open")
              and "敏捷提升" in d["text"] and "物理伤害提升" in d["text"] and "残暴" in d["text"]
              and "供能高地" in d.get("locs", [])
              and len(d.get("links") or []) == 2 and d.get("iframe") == 0)
        return ok, "武器整块按钮=%s；点「显赫声名」→ 敏捷提升/物理伤害提升/残暴｜地点=%s｜外链=%d、iframe=%d" % (
            "/".join(d.get("tags") or []), "/".join(d.get("locs") or []), len(d.get("links") or []), d.get("iframe"))
    do("P0-39", "配队页点武器整块弹出属性+地点（外链不内嵌地图）", p0_39)

    def p0_40():
        stats_ok = unknown_ok = total = 0
        bad = []
        for i in range(6):
            cdp.js("document.querySelectorAll('#grid .card')[%d].click(); return 1;" % i)
            cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
            cdp.js("document.querySelectorAll('#view-arch .sub-head').forEach(b => {"
                   " if (b.getAttribute('aria-expanded') !== 'true') b.click(); }); return 1;")
            cdp.pump(0.35)
            names = cdp.jsjson("return [...new Set([...document.querySelectorAll('#view-arch .witem')]"
                               ".map(e => e.getAttribute('data-weapon')))];")
            for nm in names:
                r = cdp.jsjson("""
                  const it = [...document.querySelectorAll('#view-arch .witem')]
                    .find(e => e.getAttribute('data-weapon') === %s);
                  if (!it) return { found: false };
                  it.click();
                  const m = document.getElementById('weapon-modal');
                  const txt = m.textContent.replace(/\\s+/g, ' ');
                  const res = { found: true, open: !m.hidden,
                    hasStats: txt.includes('基础属性') && !txt.includes('属性待确认'),
                    unknown: txt.includes('该武器基质刷取地点待确认'),
                    title: (m.querySelector('h3') || {}).textContent || '' };
                  [...document.querySelectorAll('[data-close]')].forEach(b => b.click());
                  return res;
                """ % json.dumps(nm, ensure_ascii=False))
                total += 1
                if not (r.get("found") and r.get("open") and r.get("hasStats") != r.get("unknown")):
                    bad.append(nm)
                elif r.get("hasStats"): stats_ok += 1
                else: unknown_ok += 1
            cdp.js("document.querySelector('.back').click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = not bad and total > 0
        return ok, "配队页武器 %d 把：有词条 %d、无数据明确提示 %d、异常 %d" % (
            total, stats_ok, unknown_ok, len(bad))
    do("P0-40", "配队页每把武器都能点开，数据/待确认二选一", p0_40)

    def p0_41():
        cdp.js("document.querySelectorAll('#grid .card')[1].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const v = document.getElementById('view-arch');
          const cards = [...v.querySelectorAll('.opcard')];
          return { cards: cards.length,
                   sets: v.querySelectorAll('.gearset').length,
                   four: cards.filter(c => c.querySelectorAll('.gearslot').length === 4).length,
                   empty: v.querySelectorAll('.gearslot.is-empty').length,
                   txt: (v.textContent.match(/套装指令|无单件图标/g) || []).length };
        """)
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = (d["sets"] == 0 and d["four"] == d["cards"] and d["cards"] >= 8 and d["empty"] == 0 and d["txt"] == 0)
        return ok, "自然队干员卡 %d 张全部 4 格（%d）、套装块 %d、空槽 %d、「套装指令/无单件图标」出现 %d 次" % (
            d["cards"], d["four"], d["sets"], d["empty"], d["txt"])
    do("P0-41", "无套装指令块：全部干员 4 格图标槽、无空槽", p0_41)

    def p0_42():
        """模拟 GitHub Pages 项目站：站点在 /<repo>/ 子路径下，验证相对路径全部可用。"""
        tmp = tempfile.mkdtemp(prefix="ef-subpath-")
        site = os.path.join(tmp, "endfield-comps-17")
        try:
            os.makedirs(site)
            shutil.copy(os.path.join(ROOT, "index.html"), site)
            shutil.copy(os.path.join(ROOT, "comps.json"), site)
            for name in ("images", "vendor"):
                shutil.copytree(os.path.join(ROOT, name), os.path.join(site, name))
            port = free_port()
            proc = subprocess.Popen(
                [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                cwd=tmp, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            url = "http://127.0.0.1:%d/" % port
            wait_http(url + "endfield-comps-17/index.html")
            try:
                page = url + "endfield-comps-17/"
                mark = len(cdp.events)
                cdp.send("Page.navigate", {"url": page})
                if not cdp.wait_for("document.body && document.body.dataset.ready === '1'", 15):
                    return False, "子路径页面未就绪: " + page
                cdp.pump(0.4)
                cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
                cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
                cdp.js("document.querySelectorAll('#view-arch .sub-head').forEach(function (b) {"
                       " if (b.getAttribute('aria-expanded') !== 'true') b.click(); }); return 1;")
                cdp.pump(0.6)
                d = cdp.jsjson("""
                  const imgs = [...document.images];
                  const bad = imgs.filter(i => !(i.complete && i.naturalWidth > 0)).map(i => i.getAttribute('src'));
                  return { source: document.body.dataset.source || '', total: imgs.length,
                           ok: imgs.length - bad.length, bad: bad.slice(0, 4),
                           cards: document.querySelectorAll('#grid .card').length };
                """)
                errs = [e for e in cdp.events[mark:]
                        if e.get("method") == "Log.entryAdded"
                        and e["params"]["entry"].get("level") == "error"
                        and "favicon" not in (e["params"]["entry"].get("text") or "")
                        + " " + (e["params"]["entry"].get("url") or "")]
                ok = (d["source"] == "json" and d["cards"] == 6
                      and not d["bad"] and d["total"] > 0 and not errs)
                return ok, "/endfield-comps-17/ 子路径：6 卡、source=%s、图标 %d/%d、error %d" % (
                    d["source"], d["ok"], d["total"], len(errs))
            finally:
                proc.terminate()
                time.sleep(0.3)
                cdp.send("Page.navigate", {"url": home})
                cdp.wait_for("document.body && document.body.dataset.ready === '1'", 15)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    do("P0-42", "模拟 /<repo>/ 子路径部署不做根路径假设", p0_42)

    def p0_43():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        by = {c["name"]: c for c in data["characters"]}
        refs = []
        for a in data["archetypes"]:
            for c in [a["mainComp"]] + a["subComps"]:
                for op in c["ops"]:
                    if op.get("kind") == "flex": continue
                    refs.append(op["ref"])
        empty = sorted({n for n in refs if not (by.get(n, {}).get("equipment") or [])})
        d = cdp.jsjson("return { unknown: (document.body.textContent.match(/未知|未收录/g) || []).length };")
        ok = (not empty and d["unknown"] == 0)
        return ok, "配队引用的 %d 名干员装备为空 %d 个（%s）；页面 未知/未收录 = %d" % (
            len(set(refs)), len(empty), ",".join(empty[:4]) or "无", d["unknown"])
    do("P0-43", "配队引用干员装备均已补全（无空装备）", p0_43)

    def p0_44():
        cdp.js("document.querySelectorAll('#grid .card')[5].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d1 = cdp.jsjson("""
          const btn = [...document.querySelectorAll('#view-arch .witem')]
            .find(e => (e.querySelector('.wname') || {}).textContent.trim() === '显赫声名');
          if (!btn) return { found: false };
          btn.click();
          const m = document.getElementById('weapon-modal');
          const rows = [...m.querySelectorAll('.mx-row')].map(r => r.textContent.replace(/\\s+/g, ' ').trim());
          return { found: true, open: !m.hidden, title: (m.querySelector('h3') || {}).textContent || '',
                   rows, locs: [...m.querySelectorAll('.loc')].map(e => e.textContent) };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        ok = (d1.get("found") and d1.get("open")
              and any("敏捷提升" in r for r in d1["rows"]) and any("物理伤害提升" in r for r in d1["rows"])
              and any("残暴" in r for r in d1["rows"]) and "供能高地" in d1.get("locs", []))
        return ok, "「%s」→ %s｜地点=%s" % (d1.get("title"), " / ".join(d1.get("rows") or []),
                                          "/".join(d1.get("locs") or []))
    do("P0-44", "武器弹窗：基础/附加/技能属性（有数据）", p0_44)

    def p0_45():
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const btn = [...document.querySelectorAll('#view-arch .witem')]
            .find(e => (e.querySelector('.wname') || {}).textContent.trim() === '唤月');
          if (!btn) return { found: false };
          btn.click();
          const m = document.getElementById('weapon-modal');
          return { found: true, open: !m.hidden,
                   text: m.textContent.replace(/\\s+/g, ' ').trim(),
                   hasLocs: m.querySelectorAll('.loc').length };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = (d.get("found") and d.get("open") and "该武器基质刷取地点待确认" in d["text"]
              and d.get("hasLocs") == 0)
        return ok, "点「唤月」→ %s" % d.get("text", "")[:52]
    do("P0-45", "无数据武器弹窗文案", p0_45)

    def p0_46():
        if cdp.ev("!document.getElementById('view-home').hidden") is not True:
            cdp.js("var b=document.querySelector('#view-arch .back') || document.querySelector('#view-chars .back'); if (b) b.click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden", 8)
        d = cdp.jsjson("""
          const v = document.getElementById('view-chars');
          const cols = getComputedStyle(v.querySelector('.chars-grid')).gridTemplateColumns.split(' ').filter(Boolean).length;
          return { n: v.querySelectorAll('.charcard').length, cols,
                   collapsed: [...v.querySelectorAll('.char-head')].every(h => h.getAttribute('aria-expanded') === 'false'),
                   anchors: [...v.querySelectorAll('.chip[data-filter]')].map(b => b.textContent),
                   star: [...v.querySelectorAll('.chip[data-star]')].map(b => b.textContent),
                   cls: [...v.querySelectorAll('.chip[data-class]')].map(b => b.textContent),
                   search: !!v.querySelector('#char-search') };""")
        ok = (d["n"] == 36 and d["cols"] == 4 and d["collapsed"]
              and d["anchors"] == ["全部", "物理", "自然", "冰", "电", "火", "混伤", "1.7NEW"]
              and d["star"] == ["全部星级", "6星", "5星", "4星"]
              and d["cls"] == ["全部职业", "近卫", "术师", "先锋", "重装", "辅助", "突击"]
              and d["search"])
        return ok, "36 卡、桌面 %d 列、默认折叠=%s；属性锚点 %d、星级 %d、职业 %d、搜索框=%s" % (
            d["cols"], d["collapsed"], len(d["anchors"]), len(d["star"]), len(d["cls"]), d["search"])
    do("P0-46", "全部角色页：入口/36 卡默认折叠/属性 8 锚点 + 星级/职业筛选 + 搜索", p0_46)

    def p0_47():
        if cdp.ev("!document.getElementById('view-home').hidden") is not True:
            cdp.js("var b=document.querySelector('#view-arch .back') || document.querySelector('#view-chars .back'); if (b) b.click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        d = cdp.jsjson("""
          const box = document.getElementById('roster-block');
          const rows = [...box.querySelectorAll('tbody tr')];
          const get = n => {
            const tr = rows.find(r => r.dataset.roster === n);
            if (!tr) return null;
            return { name: tr.children[0].textContent, eq: tr.children[1].textContent.trim(),
                     wn: tr.children[2].textContent.trim() };
          };
          const sc = box.querySelector('.roster-scroll');
          return { n: rows.length, heads: [...box.querySelectorAll('th')].map(e => e.textContent),
                   minghe: get('明河'), linuo: get('梨诺'), jie: get('诀'),
                   sw: sc ? sc.scrollWidth : 0, cw: sc ? sc.clientWidth : 0 };
        """)
        # 390 手机上不撑破
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 3, "mobile": True})
        time.sleep(0.4)
        m = cdp.jsjson("""
          const de = document.documentElement;
          const box = document.getElementById('roster-block');
          const sc = box.querySelector('.roster-scroll');
          return { overflow: de.scrollWidth - de.clientWidth, sw: sc.scrollWidth, cw: sc.clientWidth };
        """)
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        mh, ln = d["minghe"], d["linuo"]
        ok = (d["n"] == 36 and d["heads"] == ["角色", "装备", "武器"]
              and mh and "脉冲式轻甲" in mh["eq"] and "唤月" in mh["wn"]
              and ln and "长息" in ln["eq"]
              and m["sw"] > m["cw"] and m["overflow"] <= 1)
        return ok, "36 行/表头=%s；明河 装备含脉冲式轻甲 武器含唤月；梨诺装备=「%s」；390 溢出=%d、表内横滑 %d>%d" % (
            "/".join(d["heads"]), ln["eq"] if ln else "?", m["overflow"], m["sw"], m["cw"])
    do("P0-47", "首页全角色装备武器速查表", p0_47)

    def go_chars():
        if cdp.ev("!document.getElementById('view-chars').hidden") is True:
            return
        if cdp.ev("!document.getElementById('view-home').hidden") is not True:
            cdp.js("var b=document.querySelector('#view-arch .back') || document.querySelector('#view-chars .back'); if (b) b.click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden && getComputedStyle(document.getElementById('view-chars')).opacity === '1'", 8)

    def p0_48():
        go_chars()
        d = cdp.jsjson("""
          const card = [...document.querySelectorAll('#view-chars .charcard')]
            .find(c => c.dataset.name === '米米诺');
          if (!card) return { found: false };
          const head = card.querySelector('.char-head');
          head.click();
          const body = card.querySelector('.char-body');
          const txt = body.textContent.replace(/\\s+/g, ' ');
          return { found: true, expanded: head.getAttribute('aria-expanded'),
                   hidden: body.hidden,
                   fields: [...body.querySelectorAll('.char-field .ck')].map(e => e.textContent),
                   text: txt,
                   groups: [...card.querySelectorAll('.char-weapons .wlabel')].map(e => e.textContent),
                   weapons: [...card.querySelectorAll('.char-weapons .wname')].map(e => e.textContent),
                   comps: [...card.querySelectorAll('.comp-link')].map(e => e.textContent) };
        """)
        need = ["来自四号谷地", "主能力", "副能力", "核心机制", "技能专精优先级", "获取方式", "平替提示",
                "精英化关键材料", "力量", "意志", "战技 > 终结技 > 连携技", "活动赠送", "无米米诺可用黎风/骏卫过渡",
                "红矛叶×84"]
        miss = [k for k in need if k not in d.get("text", "")]
        ok = (d.get("found") and d.get("expanded") == "true" and not d.get("hidden")
              and not miss and "明日之星" in d.get("weapons", []) and "专武" in d.get("groups", [])
              and any(c.startswith("物理队·") for c in (d.get("comps") or [])))
        return ok, "米米诺展开：字段 %d 项、武器 %s、配队 %s；缺 %s" % (
            len(d.get("fields") or []), "/".join(d.get("weapons") or []),
            " / ".join(d.get("comps") or []), ",".join(miss) or "无")
    do("P0-48", "全角色卡展开：文案/主副能力/机制/优先级/获取/平替/材料/配队/武器", p0_48)

    def p0_49():
        go_chars()
        d = cdp.jsjson("""
          const cards = [...document.querySelectorAll('#view-chars .charcard')];
          const news = cards.filter(c => c.querySelector('.char-new')).map(c => c.dataset.name);
          const luo = cards.find(c => c.dataset.name === '洛茜');
          return { news, luoNew: luo ? !!luo.querySelector('.char-new') : null,
                   luoAttr: luo ? luo.dataset.new : '' };
        """)
        ok = (sorted(d["news"]) == sorted(["小刻", "米米诺"]) and d["luoNew"] is False and d["luoAttr"] == "0")
        return ok, "1.7 NEW 标在：%s；洛茜=%s" % ("/".join(d["news"]), d["luoNew"])
    do("P0-49", "1.7 NEW 只给小刻/米米诺，洛茜没有", p0_49)

    def p0_50():
        go_chars()
        d = cdp.jsjson("""
          const v = document.getElementById('view-chars');
          const txt = v.textContent;
          return { slots: v.querySelectorAll('.gearslot, .gearset, .gicon, .gearname, [data-poster]').length,
                   equipWord: (txt.match(/装备/g) || []).length,
                   potential: (txt.match(/潜能/g) || []).length,
                   imgs: v.querySelectorAll('img').length,
                   avaImgs: v.querySelectorAll('.char-ava img').length,
                   otherImgs: [...v.querySelectorAll('img')].filter(i => !i.closest('.char-ava')).length,
                   weaponImgs: v.querySelectorAll('.wicon img').length,
                   cards: v.querySelectorAll('.charcard').length };
        """)
        ok = (d["slots"] == 0 and d["equipWord"] == 0 and d["potential"] == 0
              and d["avaImgs"] == d["cards"] and d["otherImgs"] == d["weaponImgs"])
        return ok, "装备类节点=%d、装备字样=%d、潜能=%d；头像 %d=%d 卡、非头像图 %d 全是武器图标" % (
            d["slots"], d["equipWord"], d["potential"], d["avaImgs"], d["cards"], d["otherImgs"])
    do("P0-50", "全角色页不渲染装备/立绘/潜能", p0_50)

    def p0_51():
        go_chars()
        d = cdp.jsjson("""
          const vis = () => [...document.querySelectorAll('#view-chars .charcard')].filter(c => !c.hidden);
          const chip = f => document.querySelector('#view-chars .chip[data-filter="' + f + '"]');
          chip('new').click();
          const news = vis().map(c => c.dataset.name);
          chip('physical').click();
          const phy = vis().map(c => c.dataset.name);
          const phyOk = vis().every(c => (c.dataset.archs || '').split(',').includes('physical'));
          chip('all').click();
          const all = vis().length;
          chip('rossi-mix').click();
          const mix = vis().map(c => c.dataset.name);
          return { news, phy: phy.length, phyOk, all, mix: mix.length };
        """)
        ok = (sorted(d["news"]) == sorted(["小刻", "米米诺"]) and d["phy"] > 0 and d["phyOk"]
              and d["all"] == 36 and d["mix"] > 0)
        return ok, "1.7NEW=%d、物理=%d（全部含 physical=%s）、混伤=%d、全部=%d" % (
            len(d["news"]), d["phy"], d["phyOk"], d["mix"], d["all"])
    do("P0-51", "锚点筛选：全部/物理/混伤/1.7NEW", p0_51)

    def p0_52():
        go_chars()
        cdp.js("""
          const card = [...document.querySelectorAll('#view-chars .charcard')].find(c => c.dataset.name === '明河');
          const head = card.querySelector('.char-head');
          if (head.getAttribute('aria-expanded') !== 'true') head.click();
          const btn = [...card.querySelectorAll('.comp-link')].find(b => b.textContent.includes('物理队·明河弭弗物理队'));
          if (!btn) return 0;
          btn.click(); return 1;
        """)
        ok = cdp.wait_for("!document.getElementById('view-arch').hidden && getComputedStyle(document.getElementById('view-arch')).opacity === '1'", 8)
        d = cdp.jsjson("""
          const v = document.getElementById('view-arch');
          return { title: (v.querySelector('.arch-title h2') || {}).textContent || '',
                   comp: (v.querySelector('.comp-name') || {}).textContent || '',
                   ops: [...v.querySelectorAll('.panel .opcard[data-op]')].map(e => e.dataset.op) };
        """)
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = (ok and d["title"] == "物理队" and d["comp"] == "明河弭弗物理队"
              and d["ops"] == ["明河", "弭弗", "陈千语", "洁尔佩塔"])
        return ok, "点「物理队·主方案」→ 流派「%s」/ 主方案「%s」/ 干员 %s" % (
            d["title"], d["comp"], "/".join(d["ops"]))
    do("P0-52", "全角色页关联配队可跳转到对应流派（新物理主方案）", p0_52)

    def p0_53():
        go_chars()
        d = cdp.jsjson("""
          const card = [...document.querySelectorAll('#view-chars .charcard')].find(c => c.dataset.name === '米米诺');
          const head = card.querySelector('.char-head');
          if (head.getAttribute('aria-expanded') !== 'true') head.click();
          const it = [...card.querySelectorAll('.witem')].find(e => e.getAttribute('data-weapon') === '明日之星');
          if (!it) return { found: false };
          it.click();
          const m = document.getElementById('weapon-modal');
          return { found: true, open: !m.hidden,
                   rows: [...m.querySelectorAll('.mx-row')].map(r => r.textContent.replace(/\\s+/g, ' ').trim()),
                   locs: [...m.querySelectorAll('.loc')].map(e => e.textContent),
                   hint: (m.querySelector('.mx-note') || {}).textContent || '',
                   links: [...m.querySelectorAll('a[href]')].map(a => a.getAttribute('href')),
                   iframe: m.querySelectorAll('iframe, canvas').length };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        ok = (d.get("found") and d.get("open")
              and any("力量提升" in r for r in d["rows"]) and any("终结技充能效率提升" in r for r in d["rows"])
              and any("强攻" in r for r in d["rows"])
              and all(x in d["locs"] for x in ("枢纽区", "武陵城", "首墩", "雪松林"))
              and "使用谷地刻写券" in d["hint"] and len(d.get("links") or []) == 2 and d.get("iframe") == 0)
        return ok, "全角色页点「明日之星」→ %s｜地点=%s｜外链=%d" % (
            " / ".join(d["rows"]), "/".join(d["locs"]), len(d.get("links") or []))
    do("P0-53", "全角色页点武器整块也弹出属性+地点+外链", p0_53)

    def p0_54():
        go_chars()
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.45)
        d = cdp.jsjson("""
          const v = document.getElementById('view-chars');
          const cards = [...v.querySelectorAll('.charcard')].filter(c => !c.hidden);
          const xs = [...new Set(cards.map(c => Math.round(c.getBoundingClientRect().left)))];
          const card = cards.find(c => c.dataset.name === '米米诺');
          const head = card.querySelector('.char-head');
          if (head.getAttribute('aria-expanded') !== 'true') head.click();
          const opened = head.getAttribute('aria-expanded') === 'true' && !card.querySelector('.char-body').hidden;
          const de = document.documentElement;
          const over = de.scrollWidth - de.clientWidth;
          head.click();
          const closed = head.getAttribute('aria-expanded') === 'false' && card.querySelector('.char-body').hidden;
          return { cols: xs.length, over, opened, closed };
        """)
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.35)
        ok = 1 <= d["cols"] <= 2 and d["over"] <= 1 and d["opened"] and d["closed"]
        return ok, "375px：%d 列、溢出=%dpx、展开=%s、收起=%s" % (d["cols"], d["over"], d["opened"], d["closed"])
    do("P0-54", "375px 全角色页不溢出、折叠/展开正常", p0_54)

    def p0_55():
        go_chars()
        d = cdp.jsjson("""
          const want = { '卡契尔': ['昔日精品','破碎君王'], '埃特拉': ['J.E.T.'], '阿列什': ['热熔切割器'], '大潘': ['典范'] };
          const out = {};
          for (const name of Object.keys(want)) {
            const card = [...document.querySelectorAll('#view-chars .charcard')].find(c => c.dataset.name === name);
            if (!card) { out[name] = { found: false }; continue; }
            const head = card.querySelector('.char-head');
            if (head.getAttribute('aria-expanded') !== 'true') head.click();
            out[name] = { found: true,
                          weapons: [...card.querySelectorAll('.char-weapons .wname')].map(e => e.textContent.trim()),
                          wempty: !!card.querySelector('.wempty') };
          }
          return out;
        """)
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        by = {c["name"]: c for c in data["characters"]}
        wm = data.get("weapons") or {}
        ok = True
        miss = []
        want = {"卡契尔": ["昔日精品", "破碎君王"], "埃特拉": ["J.E.T."], "阿列什": ["热熔切割器"], "大潘": ["典范"]}
        for name, names in want.items():
            r = d.get(name) or {}
            if not (r.get("found") and r.get("weapons") == names and not r.get("wempty")):
                ok = False; miss.append(name)
            bucket_names = []
            for b in ("signature", "battlepass", "transition", "other"):
                bucket_names += (by.get(name, {}).get("weapons") or {}).get(b, [])
            if bucket_names != names:
                ok = False; miss.append(name + ".buckets")
        for name, wn in (("卡契尔", "昔日精品"), ("埃特拉", "J.E.T."), ("阿列什", "热熔切割器"), ("大潘", "典范")):
            w = wm.get(wn) or {}
            if not isinstance(w.get("farmLocations"), list):
                ok = False; miss.append(name + "." + wn)
        if "榜样" in by["大潘"]["weapons"].get("other", []):
            ok = False; miss.append("大潘仍引用榜样")
        return ok, "卡契尔=%s｜埃特拉=%s｜阿列什=%s｜大潘=%s%s" % (
            "/".join((d.get("卡契尔") or {}).get("weapons") or []),
            "/".join((d.get("埃特拉") or {}).get("weapons") or []),
            "/".join((d.get("阿列什") or {}).get("weapons") or []),
            "/".join((d.get("大潘") or {}).get("weapons") or []),
            "" if not miss else "；异常 " + ",".join(miss))
    do("P0-55", "卡契尔/埃特拉/阿列什/大潘武器按清单到位", p0_55)

    def p0_56():
        tmp = tempfile.mkdtemp(prefix="ef-cc-")
        try:
            shutil.copy(os.path.join(ROOT, "index.html"), tmp)
            shutil.copytree(os.path.join(ROOT, "images"), os.path.join(tmp, "images"))
            shutil.copytree(os.path.join(ROOT, "vendor"), os.path.join(tmp, "vendor"))
            with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
                data = json.load(fh)
            data["endfieldCC"] = {"active": True, "season": "测试赛季", "tiers": [], "pvUrl": "https://example.com/pv"}
            data["arknightsCC"]["pvUrl"] = ""
            with open(os.path.join(tmp, "comps.json"), "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
            proc, url, _ = env.start_server(tmp, "cc")
            try:
                env.open(url)
                d = cdp.jsjson("""
                  const cards = [...document.querySelectorAll('#cc-block .cc-card')];
                  return { tags: cards.map(c => (c.querySelector('.cc-tag') || {}).textContent || ''),
                           hrefs: cards.map(c => c.getAttribute('href') || ''),
                           targets: cards.map(c => c.getAttribute('target') || ''),
                           active: cards.map(c => !!c.querySelector('.cc-tag')) };""")
                ok = (d["tags"] == ["进行中 · 测试赛季", "查看 PV ›"]
                      and d["hrefs"][0] == "https://example.com/pv"
                      and "search.bilibili.com" in d["hrefs"][1]
                      and d["targets"] == ["_blank", "_blank"])
                return ok, "夹具 active=true/pvUrl 优先：标签=%s；链接=%s（空 pvUrl 走搜索兜底）" % (
                    "/".join(d["tags"]), " | ".join(h.split("/")[2] for h in d["hrefs"]))
            finally:
                proc.terminate(); time.sleep(0.3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            env.open(home)
    do("P0-56", "危机合约 active/pvUrl 生效；pvUrl 空走搜索兜底", p0_56)

    def p0_57():
        go_chars()
        cdp.js("document.querySelector('#view-chars .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        counts = []
        total = 0
        for i in range(6):
            cdp.js("document.querySelectorAll('#grid .card')[%d].click(); return 1;" % i)
            cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
            n = cdp.js("return document.querySelectorAll('#view-arch [data-poster]').length;")
            counts.append(n); total += n
            cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = total == 25 and counts == [4, 3, 4, 3, 5, 6] and cdp.ev("!!document.getElementById('poster-modal')")
        return ok, "6 个流派里「生成一图流」按钮 %d 个（%s，共 6 主 19 副）；#poster-modal 存在" % (total, "+".join(map(str, counts)))
    do("P0-57", "海报功能确认：每套配队仍保留生成一图流按钮", p0_57)

    def p0_58():
        go_chars()
        d = cdp.jsjson("""
          const avas = [...document.querySelectorAll('#view-chars .char-ava img')];
          const localAv = avas.filter(i => (i.getAttribute('src') || '').startsWith('./images/characters/'));
          const loadedAv = avas.filter(i => i.complete && i.naturalWidth > 0);
          const wi = [...document.querySelectorAll('#view-chars .wicon img')];
          const localWi = wi.filter(i => (i.getAttribute('src') || '').startsWith('./images/items/'));
          const iconNone = document.querySelectorAll('#view-chars .wicon.is-none').length;
          return { n: avas.length, localAv: localAv.length, loadedAv: loadedAv.length,
                   wi: wi.length, localWi: localWi.length, iconNone };
        """)
        ok = (d["n"] == 36 and d["localAv"] == 36 and d["loadedAv"] == 36
              and d["wi"] > 0 and d["localWi"] == d["wi"])
        return ok, "全角色页头像 %d/%d 用 ./images/characters 且加载成功；武器图标 %d/%d 用 ./images/items（首字占位 %d）" % (
            d["loadedAv"], d["n"], d["localWi"], d["wi"], d["iconNone"])
    do("P0-58", "本地优先：头像与武器图标都走 ./images/ 且全部加载", p0_58)

    def p0_59():
        go_chars()
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.45)
        d = cdp.jsjson("""
          const v = document.getElementById('view-chars');
          const cards = [...v.querySelectorAll('.charcard')].filter(c => !c.hidden);
          const xs = [...new Set(cards.map(c => Math.round(c.getBoundingClientRect().left)))];
          const avas = [...v.querySelectorAll('.char-ava')].map(e => e.getBoundingClientRect().width);
          const els = [...v.querySelectorAll('.char-el')].map(e => ({ ws: getComputedStyle(e).whiteSpace,
                                                                      h: e.getBoundingClientRect().height }));
          const tagBad = [...v.querySelectorAll('.charcard')].filter(c => {
            const cr = c.getBoundingClientRect();
            return [...c.querySelectorAll('.char-tags span')].some(t => {
              const r = t.getBoundingClientRect(); return r.right > cr.right + 1;
            });
          }).length;
          // 名字列在头像右侧（独立文本列）
          const card = cards[0];
          const ar = card.querySelector('.char-ava').getBoundingClientRect();
          const nr = card.querySelector('.char-name').getBoundingClientRect();
          // 强制第一张头像失败，验证小色块不盖名字
          const img = card.querySelector('.char-ava img');
          img.dataset.stage = '0'; img.dataset.raw = 'images/characters/__mraw__.png';
          img.src = 'images/characters/__mlocal__.png';
          return { cols: xs.length, avaMin: Math.min(...avas), avaMax: Math.max(...avas),
                   elWrap: els.filter(e => e.ws !== 'nowrap').length,
                   elMaxH: Math.max(...els.map(e => e.h)), tagBad,
                   nameRightOfAva: nr.left >= ar.right - 1 };
        """)
        okfb = cdp.wait_for("document.querySelector('#view-chars .charcard .char-ava').classList.contains('is-fallback')", 8)
        fb = cdp.jsjson("""
          const card = document.querySelector('#view-chars .charcard');
          const ava = card.querySelector('.char-ava');
          const fb = ava.querySelector('.op-fb');
          const cs = getComputedStyle(fb);
          const ar = ava.getBoundingClientRect(), fr = fb.getBoundingClientRect();
          const nr = card.querySelector('.char-name').getBoundingClientRect();
          return { display: cs.display, pos: cs.position, fontSize: parseFloat(cs.fontSize),
                   avaW: Math.round(ar.width), fbW: Math.round(fr.width), fbH: Math.round(fr.height),
                   overlapName: fr.right > nr.left && fr.bottom > nr.top && fr.top < nr.bottom,
                   text: fb.textContent.trim(), inCard: document.querySelector('#view-chars .charcard').contains(fb) };
        """)
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        ok = (d["cols"] == 1 and 40 <= d["avaMin"] and d["avaMax"] <= 48
              and d["elWrap"] == 0 and d["elMaxH"] <= 24 and d["tagBad"] == 0
              and d["nameRightOfAva"] and okfb
              and fb["display"] == "grid" and fb["pos"] == "absolute"
              and fb["fontSize"] <= fb["avaW"] / 2 and fb["fbW"] <= fb["avaW"] + 1
              and not fb["overlapName"] and len(fb["text"]) >= 1)
        return ok, "375px 单列=%d、头像 %.0f–%.0fpx、属性列换行 %d 条、标签溢出 %d；兜底色块 %.1fpx(%d×%d) 不压名字=%s" % (
            d["cols"], d["avaMin"], d["avaMax"], d["elWrap"], d["tagBad"], fb["fontSize"], fb["fbW"], fb["fbH"],
            not fb["overlapName"])
    do("P0-59", "375px 单列；头像 40–48px；色块不盖名字、标签不溢出", p0_59)

    def p0_60():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        chars = data["characters"]; wm = data["weapons"]
        cnames = [c["name"] for c in chars]; cfiles = [c["file"] for c in chars]
        bad = []
        for a in data["archetypes"]:
            for c in [a["mainComp"]] + a["subComps"]:
                for op in c["ops"]:
                    extra = set(op) - {"ref", "alternatives", "kind", "name"}
                    if extra: bad.append(c["id"] + ":" + ",".join(sorted(extra)))
                    if op.get("kind") != "flex":
                        if op.get("ref") not in cnames: bad.append(c["id"] + ":ref " + str(op.get("ref")))
                        for alt in op.get("alternatives") or []:
                            if not isinstance(alt, str) or alt not in cnames:
                                bad.append(c["id"] + ":alt " + str(alt))
        for ch in chars:
            for b in ("signature", "battlepass", "transition", "other"):
                for nm in (ch.get("weapons") or {}).get(b, []):
                    if not isinstance(nm, str) or nm not in wm:
                        bad.append(ch["name"] + ":" + str(nm))
        ok = (not bad and len(cnames) == len(set(cnames)) == 36 and len(cfiles) == len(set(cfiles)) == 36
              and "matrixTable" not in data and "matrixMeta" not in data)
        return ok, "干员 %d（name/file 去重 %d/%d）、武器单表 %d 把；配队 ops 只含引用；异常 %d%s" % (
            len(cnames), len(set(cnames)), len(set(cfiles)), len(wm), len(bad),
            "" if not bad else "：" + ",".join(bad[:3]))
    do("P0-60", "数据单源：配队只放引用、角色/武器各定义一次", p0_60)

    def p0_61():
        if cdp.ev("!document.getElementById('view-home').hidden") is not True:
            cdp.js("var b=document.querySelector('#view-arch .back') || document.querySelector('#view-chars .back'); if (b) b.click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        d = cdp.jsjson("""
          const box = document.getElementById('changelog');
          const ub = document.getElementById('update-btn');
          return { hidden: box.hidden, n: box.querySelectorAll('.chg-text').length,
                   text: (box.querySelector('.chg-text') || {}).textContent || '',
                   hasBtn: !!box.querySelector('button'),
                   checkBili: (document.body.textContent.match(/检查B站|检查更新/g) || []).length,
                   updateBtn: ub ? ub.textContent.trim() : '',
                   inMeta: !!(ub && ub.closest('.meta')),
                   updateBtns: [...document.querySelectorAll('button')].filter(b => b.id !== 'update-btn' && (b.textContent || '').includes('更新')).length };
        """)
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        latest = data["changelog"][0]
        want = latest["date"] + "：" + latest["text"]
        ok = (not d["hidden"] and d["n"] == 1 and d["text"] == want and not d["hasBtn"]
              and d["checkBili"] == 0 and d["updateBtn"] == "更新" and d["inMeta"] and d["updateBtns"] == 0
              and len(data["changelog"]) >= 2
              and "社区汇总，非官方结论" in cdp.js("return document.querySelector('.site-foot').textContent;"))
        return ok, "更新记录只显示 1 条（数据 %d 条取最新）：%s；顶部「%s」在 meta 行=%s；假按钮=%d" % (
            len(data["changelog"]), d["text"][:34], d["updateBtn"], d["inMeta"], d["updateBtns"] + d["checkBili"])
    do("P0-61", "更新记录只显示最新 1 条；顶部「更新」按钮就位、无假按钮", p0_61)

    def p0_62():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        arch = {a["id"]: a for a in data["archetypes"]}
        def names(comp):
            out = []
            for op in comp["ops"]:
                if op.get("kind") == "flex": out.append("补位")
                else: out.append(op["ref"] + (("|" + "/".join(op.get("alternatives") or [])) if op.get("alternatives") else ""))
            return out
        expect = {
            "physical": (["明河", "弭弗", "陈千语", "洁尔佩塔|骏卫/黎风"],
                         [["弭弗", "明河", "米米诺", "骏卫"], ["管理员", "陈千语", "米米诺", "骏卫"], ["阿列什", "陈千语", "埃特拉", "管理员"]]),
            "natura": (["提弗洛斯", "小刻", "诀", "梨诺"],
                       [["提弗洛斯", "萤石", "赛希", "噗切娜"], ["伊冯", "小刻", "诀", "洁尔佩塔"]]),
            "cryo": (["别礼", "祀", "汤汤", "诀"],
                     [["祀", "诀", "伊冯", "赛希"], ["别礼", "汤汤", "赛希", "佩丽卡"], ["伊冯", "洁尔佩塔", "埃特拉", "管理员"]]),
            "electric": (["庄方宜", "梨诺", "佩丽卡", "弧光"],
                         [["庄方宜", "梨诺", "佩丽卡", "诀"], ["艾维文娜", "佩丽卡", "梨诺", "弧光"]]),
            "heat": (["莱万汀", "祀", "诀", "卡缪|狼卫"],
                     [["莱万汀", "祀", "安塔尔", "秋栗"], ["莱万汀", "祀", "洁尔佩塔", "诀"],
                      ["祀", "诀", "卡缪", "梨诺"], ["莱万汀", "卡缪", "狼卫", "艾尔黛拉"]]),
            "rossi-mix": (["洛茜", "洁尔佩塔", "佩丽卡", "汤汤"],
                          [["洛茜", "卡缪", "洁尔佩塔", "诀"], ["洛茜", "明河", "佩丽卡", "洁尔佩塔"],
                           ["洛茜", "管理员", "陈千语", "佩丽卡|昼雪"], ["洛茜", "明河", "佩丽卡", "安塔尔"],
                           ["洛茜", "大潘", "管理员", "埃特拉|陈千语"]]),
        }
        bad = []
        for aid, (main_e, subs_e) in expect.items():
            a = arch[aid]
            if names(a["mainComp"]) != main_e: bad.append(aid + ".main=" + "/".join(names(a["mainComp"])))
            if [names(x) for x in a["subComps"]] != subs_e: bad.append(aid + ".subs")
        total_subs = sum(len(a["subComps"]) for a in data["archetypes"])
        srcs_ok = all("B站" in c.get("source", "") and "NGA" in c.get("source", "") and "2026-" in c.get("source", "")
                      for a in data["archetypes"] for c in [a["mainComp"]] + a["subComps"])
        old_toxic = "明河 + 米米诺 + 诀 + 狼卫" in json.dumps({k: [c["name"] for c in [a["mainComp"]] + a["subComps"]]
                                                              for k, a in arch.items()}, ensure_ascii=False)
        ok = not bad and total_subs == 19 and srcs_ok and not old_toxic
        return ok, "6 主 + 19 副：火队主=%s（备选狼卫）；物理 3 副/冰 3 副/火 4 副/洛茜 5 副；来源含 B站/NGA+日期=%s；旧有毒物理=%s%s" % (
            "/".join(names(arch["heat"]["mainComp"])), srcs_ok, old_toxic, "" if not bad else "；不一致 " + ",".join(bad))
    do("P0-62", "1.7 新六流派配队：6 主 + 19 副（火队补祀、旧队清除）", p0_62)

    def p0_63():
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const gi = [...document.querySelectorAll('#view-arch .panel .gicon img')];
          const wi = [...document.querySelectorAll('#view-arch .panel .witem .wicon img')];
          return { gi: gi.length, wi: wi.length,
                   giLocal: gi.filter(i => (i.getAttribute('src') || '').startsWith('./images/items/')).length,
                   wiLocal: wi.filter(i => (i.getAttribute('src') || '').startsWith('./images/items/')).length };
        """)
        # 强制一个武器图标失败（本地 + 远程都失败）
        cdp.js("""
          const img = document.querySelector('#view-arch .panel .witem .wicon img');
          img.dataset.stage = '0'; img.dataset.raw = 'images/items/__wraw__.png';
          img.src = 'images/items/__wlocal__.png';
          return 1;
        """)
        okfb = cdp.wait_for("document.querySelector('#view-arch .panel .witem .wicon').classList.contains('is-fallback')", 8)
        fb = cdp.jsjson("""
          const h = document.querySelector('#view-arch .panel .witem .wicon');
          const f = h.querySelector('.op-fb');
          const cs = getComputedStyle(f);
          const hr = h.getBoundingClientRect(), fr = f.getBoundingClientRect();
          return { display: cs.display, pos: cs.position, fontSize: parseFloat(cs.fontSize),
                   text: f.textContent.trim(), w: Math.round(hr.width), fw: Math.round(fr.width),
                   imgs: h.querySelectorAll('img').length };
        """)
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = (d["gi"] > 0 and d["giLocal"] == d["gi"] and d["wi"] > 0 and d["wiLocal"] == d["wi"]
              and okfb and fb["display"] == "grid" and fb["pos"] == "absolute"
              and fb["fontSize"] <= 12 and fb["fw"] <= fb["w"] + 1 and fb["imgs"] == 0 and len(fb["text"]) >= 1)
        return ok, "装备图标 %d/%d、武器图标 %d/%d 走 ./images/items；武器失败回退首字=%s 字号=%.0fpx 不超出=%s" % (
            d["giLocal"], d["gi"], d["wiLocal"], d["wi"], fb["text"], fb["fontSize"], fb["fw"] <= fb["w"] + 1)
    do("P0-63", "装备/武器图标本地优先，失败才回退小色块首字", p0_63)
    def p0_64():
        if cdp.ev("!document.getElementById('view-home').hidden") is not True:
            cdp.js("var b=document.querySelector('#view-arch .back') || document.querySelector('#view-chars .back'); if (b) b.click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        d = cdp.jsjson("""
          const b = document.getElementById('update-btn');
          if (!b) return { found: false };
          const before = b.textContent.trim();
          b.click();
          return { found: true, before, inMeta: !!b.closest('.meta'),
                   loadingText: b.textContent.trim(), loadingDisabled: b.disabled };
        """)
        okToast = cdp.wait_for("(() => { const t = document.getElementById('toast'); return t && !t.hidden && t.textContent.indexOf('当前已是最新') >= 0; })()", 8)
        t = cdp.jsjson("""
          return { toast: (document.getElementById('toast') || {}).textContent || '',
                   disabled: document.getElementById('update-btn').disabled,
                   text: document.getElementById('update-btn').textContent.trim(),
                   source: document.body.dataset.source || '' };
        """)
        ok = (d.get("found") and d["before"] == "更新" and d["inMeta"] and d["loadingDisabled"]
              and d["loadingText"] == "更新中…" and okToast and t["toast"] == "当前已是最新（1.7 · 2026-12-20）"
              and not t["disabled"] and t["text"] == "更新" and t["source"] == "json")
        return ok, "顶部「%s」→ 点击瞬间 disabled=%s 文案=「%s」→ 提示「%s」" % (
            d.get("before"), d.get("loadingDisabled"), d.get("loadingText"), t["toast"])
    do("P0-64", "「更新」按钮：loading 态 + 无变化提示当前已是最新", p0_64)

    def p0_65():
        tmp = tempfile.mkdtemp(prefix="ef-upd-")
        try:
            shutil.copy(os.path.join(ROOT, "index.html"), tmp)
            shutil.copytree(os.path.join(ROOT, "images"), os.path.join(tmp, "images"))
            shutil.copytree(os.path.join(ROOT, "vendor"), os.path.join(tmp, "vendor"))
            shutil.copy(os.path.join(ROOT, "comps.json"), tmp)
            proc, url, _ = env.start_server(tmp, "update")
            try:
                env.open(url)
                with open(os.path.join(tmp, "comps.json"), encoding="utf-8") as fh:
                    data = json.load(fh)
                data["lastUpdated"] = "2026-12-21"
                data["changelog"] = [{"date": "2026-12-21", "text": "测试更新：拉到新数据"}] + data["changelog"]
                for a in data["archetypes"]:
                    if a["id"] == "physical":
                        a["mainComp"]["name"] = "测试更新队"
                with open(os.path.join(tmp, "comps.json"), "w", encoding="utf-8") as fh:
                    json.dump(data, fh, ensure_ascii=False)
                cdp.js("document.getElementById('update-btn').click(); return 1;")
                okToast = cdp.wait_for("(() => { const t = document.getElementById('toast'); return t && !t.hidden && t.textContent.indexOf('已更新至') >= 0; })()", 8)
                r = cdp.jsjson("""
                  return { toast: (document.getElementById('toast') || {}).textContent || '',
                           updated: (document.getElementById('meta-updated') || {}).textContent || '',
                           chg: (document.querySelector('#changelog .chg-text') || {}).textContent || '',
                           source: document.body.dataset.source || '',
                           cards: document.querySelectorAll('#grid .card').length };
                """)
                cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
                cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
                comp = cdp.js("return (document.querySelector('#view-arch .comp-name') || {}).textContent || '';")
                cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
                cdp.wait_for("!document.getElementById('view-home').hidden", 8)
                ok = (okToast and r["toast"] == "已更新至 1.7 · 2026-12-21"
                      and "2026-12-21" in r["updated"] and "测试更新：拉到新数据" in r["chg"]
                      and r["source"] == "json" and r["cards"] == 6 and comp == "测试更新队")
                return ok, "改 comps.json 后点「更新」→ 提示「%s」、meta=「%s」、changelog=「%s」、物理主方案=「%s」" % (
                    r["toast"], r["updated"].strip(), r["chg"][:16], comp)
            finally:
                proc.terminate()
                time.sleep(0.3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            env.open(home)
    do("P0-65", "「更新」按钮：拉取到新数据 → 重渲染全站并提示", p0_65)

    def p0_66():
        tmp = tempfile.mkdtemp(prefix="ef-updfail-")
        try:
            shutil.copy(os.path.join(ROOT, "index.html"), tmp)
            shutil.copytree(os.path.join(ROOT, "images"), os.path.join(tmp, "images"))
            shutil.copytree(os.path.join(ROOT, "vendor"), os.path.join(tmp, "vendor"))
            shutil.copy(os.path.join(ROOT, "comps.json"), tmp)
            proc, url, _ = env.start_server(tmp, "updfail")
            try:
                env.open(url)
                os.remove(os.path.join(tmp, "comps.json"))
                cdp.js("document.getElementById('update-btn').click(); return 1;")
                okToast = cdp.wait_for("(() => { const t = document.getElementById('toast'); return t && !t.hidden && t.textContent.indexOf('拉取失败') >= 0; })()", 8)
                r = cdp.jsjson("""
                  return { toast: (document.getElementById('toast') || {}).textContent || '',
                           source: document.body.dataset.source || '',
                           cards: document.querySelectorAll('#grid .card').length,
                           disabled: document.getElementById('update-btn').disabled };
                """)
                ok = (okToast and r["toast"] == "拉取失败，已使用内置数据" and r["source"] == "snapshot"
                      and r["cards"] == 6 and not r["disabled"])
                return ok, "删除 comps.json 后点「更新」→ 提示「%s」、data-source=%s、卡片=%d" % (
                    r["toast"], r["source"], r["cards"])
            finally:
                proc.terminate()
                time.sleep(0.3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            env.open(home)
    do("P0-66", "「更新」按钮：拉取失败回退内嵌快照并提示", p0_66)

    def _ensure_home():
        if cdp.ev("!document.getElementById('view-home').hidden") is not True:
            cdp.js("var b=document.querySelector('#view-arch .back') || document.querySelector('#view-chars .back'); if (b) b.click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)

    def p0_67():
        _ensure_home()
        stats = {"cards": 0, "bad": [], "gearset": 0, "parts4": 0, "placeholder": 0}
        pick = None
        for i in range(6):
            cdp.js("document.querySelectorAll('#grid .card')[%d].click(); return 1;" % i)
            cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
            cdp.js("document.querySelectorAll('#view-arch .sub-head').forEach(function(b){ if (b.getAttribute('aria-expanded') !== 'true') b.click(); }); return 1;")
            cdp.pump(0.35)
            d = cdp.jsjson("""
              const out = { cards: 0, bad: [], gearset: 0, parts4: 0, placeholder: 0 };
              document.querySelectorAll('#view-arch .opcard[data-op]').forEach(function (c) {
                out.cards += 1;
                if (c.querySelector('.gearset')) out.gearset += 1;
                const slots = c.querySelectorAll('.gearslot').length;
                const wp = c.querySelectorAll('.witem').length;
                if (slots === 4) out.parts4 += 1;
                if (slots !== 4) out.bad.push(c.dataset.op + ':slots' + slots);
                if (!wp) out.bad.push(c.dataset.op + ':weapons');
                const imgs = [...c.querySelectorAll('.gicon img')];
                imgs.forEach(i => { if ((i.getAttribute('src') || '').indexOf('item_placeholder') >= 0) out.placeholder += 1; });
                if (imgs.some(i => !(i.getAttribute('src') || '').startsWith('./images/items/'))) out.bad.push(c.dataset.op + ':icon');
              });
              return out;
            """)
            stats["cards"] += d["cards"]; stats["gearset"] += d["gearset"]; stats["parts4"] += d["parts4"]
            stats["placeholder"] += d["placeholder"]; stats["bad"] += d["bad"]
            if i == 0:
                pick = cdp.jsjson("""
                  const get = n => {
                    const c = [...document.querySelectorAll('#view-arch .panel .opcard')].find(x => x.dataset.op === n);
                    if (!c) return null;
                    return { gears: [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()),
                             levels: [...c.querySelectorAll('.gearslot .lvl')].map(e => e.textContent.trim()),
                             icons: [...c.querySelectorAll('.gearslot .gicon img')].map(i => i.getAttribute('src') || ''),
                             variants: c.querySelectorAll('.eq-tab').length,
                             weapons: [...c.querySelectorAll('.witem .wname')].map(e => e.textContent.trim()) };
                  };
                  const subOp = (sid, op) => {
                    const c = document.querySelector('.sub[data-sub="' + sid + '"] .opcard[data-op="' + op + '"]');
                    return c ? [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()) : [];
                  };
                  return { minghe: get('明河'), mifu: get('弭弗'), chen: subOp('physical-sub-c', '陈千语'), alesh: subOp('physical-sub-c', '阿列什') };
                """)
                cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
                cdp.wait_for("!document.getElementById('view-home').hidden", 8)
                cdp.js("document.querySelectorAll('#grid .card')[5].click(); return 1;")
                cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
                pick["jie"] = cdp.jsjson("""
                  const c = [...document.querySelectorAll('#view-arch .panel .opcard')].find(x => x.dataset.op === '洁尔佩塔');
                  return c ? { gears: [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()),
                               icons: [...c.querySelectorAll('.gearslot .gicon img')].map(i => i.getAttribute('src') || '') } : null;
                """)
                cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
                cdp.wait_for("!document.getElementById('view-home').hidden", 8)
                continue
            cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        mh, mf = (pick or {}).get("minghe") or {}, (pick or {}).get("mifu") or {}
        chen = (pick or {}).get("chen") or []
        jie = (pick or {}).get("jie") or {}
        jie_icons = jie.get("icons") or []
        ok = (not stats["bad"] and stats["cards"] == 100 and stats["gearset"] == 0 and stats["parts4"] == 100
              and stats["placeholder"] == 0
              and mh.get("gears") == ["脉冲式轻甲", "脉冲式轻护手", "脉冲式护甲板", "生物辅助护板"]
              and all(x == "Lv.70" for x in mh.get("levels") or [])
              and mh.get("variants") == 2 and mh.get("weapons") == ["唤月", "聚合工业", "白夜新星"]
              and mf.get("gears") == ["旧锋装甲", "旧锋手甲", "旧锋刺刃", "点剑定位信标"]
              and mf.get("weapons") == ["赤缨", "幻想苦痛", "典范"]
              and chen == ["50式应龙重甲", "点剑战术手甲", "点剑轻装甲", "点剑战术手套"]
              and jie.get("gears") == ["长息装甲", "长息重手甲", "长息重护板", "长息加固板"]
              and len(jie_icons) == 4 and all(x.startswith("./images/items/") for x in jie_icons))
        return ok, "六流派干员卡 %d 张全部 4 格（%d）、套装块 %d、placeholder %d、问题 %d；明河 %d 个方案标签；陈千语=%s；洁尔佩塔=%s；弭弗=%s" % (
            stats["cards"], stats["parts4"], stats["gearset"], stats["placeholder"], len(stats["bad"]),
            mh.get("variants", 0), "/".join(chen), "/".join(jie.get("gears") or []), "/".join(mf.get("gears") or []))
    do("P0-67", "六流派每名干员 4 格真实图标槽 + 武器（多方案标签）", p0_67)

    def p0_68():
        _ensure_home()
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const it = [...document.querySelectorAll('#view-arch .panel .witem')]
            .find(e => (e.querySelector('.wname') || {}).textContent.trim() === '唤月');
          it.click();
          const m = document.getElementById('weapon-modal');
          return { links: [...m.querySelectorAll('a[href]')].map(a => ({ h: a.getAttribute('href'), t: a.getAttribute('target'), r: a.getAttribute('rel') })),
                   foot: (m.querySelector('.mx-foot') || {}).textContent || '',
                   iframe: m.querySelectorAll('iframe, canvas, .leaflet-container').length,
                   prio: m.querySelectorAll('.mx-priority').length };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        has_prio = any(w.get("priority") for w in (data.get("weapons") or {}).values())
        hrefs = [x["h"] for x in d["links"]]
        ok = (hrefs == ["https://opendfieldmap.cn/", "https://ef.yituliu.cn/"]
              and all(x["t"] == "_blank" and "noopener" in (x["r"] or "") for x in d["links"])
              and "第三方工具" in d["foot"] and d["iframe"] == 0 and d["iframe"] == 0
              and (d["prio"] >= 1 if has_prio else d["prio"] == 0))
        return ok, "武器弹窗外链=%s｜第三方说明含「第三方工具」=%s｜嵌入地图=%d｜词条优先显示=%d（数据有 priority=%s）" % (
            " / ".join(hrefs), "第三方工具" in d["foot"], d["iframe"], d["prio"], has_prio)
    do("P0-68", "武器弹窗：两个第三方外链+说明；无 priority 数据时不显示该行", p0_68)

    def p0_69():
        cdp.js("localStorage.removeItem('endfield_owned_ops'); localStorage.removeItem('endfield_plan_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        bar = cdp.jsjson("""
          const bar = document.getElementById('box-bar-home');
          return { text: bar.textContent, btns: [...bar.querySelectorAll('button')].map(b => b.textContent.trim()),
                   count: bar.querySelectorAll('.box-count').length, toggle: bar.querySelectorAll('#only-runnable').length,
                   demo: bar.querySelectorAll('[data-box-action="demo"],[data-box-action="demo-exit"],[data-box-action="advice"],[data-box-action="sync"]').length,
                   unset: bar.querySelectorAll('.box-unset').length };""")
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden", 8)
        cb = cdp.jsjson("""
          const bar = document.querySelector('#view-chars .boxbar');
          return { text: bar.textContent, toggle: bar.querySelectorAll('#only-owned').length,
                   count: bar.querySelectorAll('.box-count').length };""")
        cdp.js("document.querySelector('#view-chars .boxbar [data-box-action=\"manual\"]').click(); return 1;")
        okModal = cdp.wait_for("!document.getElementById('box-modal').hidden && document.querySelectorAll('#box-modal .box-grid-check').length === 36", 6)
        tabs = cdp.jsjson("""
          const m = document.getElementById('box-modal');
          return { title: (document.getElementById('box-modal-title') || {}).textContent || '',
                   tabs: [...m.querySelectorAll('.box-tab')].map(b => b.textContent.trim()),
                   active: ([...m.querySelectorAll('.box-tab.is-active')].map(b => b.textContent.trim())[0] || '') };""")
        cdp.js("""
          ['ArgentFlow', 'ChenQianyu'].forEach(function (f) {
            const cb = document.querySelector('#box-modal .box-grid-check[data-file=\"' + f + '\"]');
            if (cb) cb.click();
          });
          return 1;""")
        st = cdp.jsjson("""
          const m = document.getElementById('box-modal');
          return { owned: localStorage.getItem('endfield_owned_ops'),
                   title: (document.getElementById('box-modal-title') || {}).textContent || '',
                   modalText: m.textContent };""")
        cdp.js("document.querySelector('#box-modal [data-close]').click(); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden", 8)
        after = cdp.jsjson("""
          return { owned: localStorage.getItem('endfield_owned_ops'),
                   ownedCards: document.querySelectorAll('#view-chars .charcard.is-owned').length };""")
        cdp.js("document.querySelector('#view-chars .boxbar [data-box-action=\"clear\"]').click(); return 1;")
        cleared = cdp.jsjson("""
          const bar = document.querySelector('#view-chars .boxbar');
          return { owned: localStorage.getItem('endfield_owned_ops'), text: bar.textContent };""")
        cdp.js("localStorage.removeItem('endfield_owned_ops'); return 1;")
        ok = ("我的 Box" not in bar["text"] and "/ 36" not in bar["text"] and bar["count"] == 0 and bar["unset"] == 0
              and "手动勾选" in bar["btns"] and "文件导入" in bar["btns"] and "导出 Box" in bar["btns"]
              and "清空" in bar["btns"] and "养成计划 (0)" in bar["btns"]
              and bar["demo"] == 0 and bar["toggle"] == 0
              and "/ 36" not in cb["text"] and cb["toggle"] == 1 and cb["count"] == 0
              and okModal and tabs["title"] == "我的 Box" and tabs["tabs"] == ["手动勾选", "文件导入"]
              and tabs["active"] == "手动勾选"
              and st["owned"] == '["ArgentFlow","ChenQianyu"]' and "/ 36" not in st["title"] and "/ 36" not in st["modalText"]
              and after["owned"] == '["ArgentFlow","ChenQianyu"]' and after["ownedCards"] == 2
              and cleared["owned"] == "[]" and "/ 36" not in cleared["text"] and "我的 Box" not in cleared["text"] and "已拥有 0" not in cleared["text"])
        return ok, "首页 bar 无计数/无未设置；按钮=%s；弹窗标题「%s」、页签=%s；勾 2 人=%s；刷新后 owned 卡=%d；清空=%s" % (
            "/".join(bar["btns"]), tabs["title"], "/".join(tabs["tabs"]), st["owned"], after["ownedCards"], cleared["owned"])
    do("P0-69", "我的 Box 入口、手动勾选、localStorage 持久化与清空（无 0/36 计数）", p0_69)

    def p0_70():
        cdp.js("localStorage.removeItem('endfield_owned_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        by = {c["name"]: c for c in data["characters"]}
        owned = [by[n]["file"] for n in ("管理员", "陈千语", "米米诺", "骏卫")]
        cdp.js("localStorage.setItem('endfield_owned_ops', JSON.stringify(%s)); return 1;" % json.dumps(owned, ensure_ascii=False))
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        home = cdp.jsjson("""
          const h = document.getElementById('view-home');
          return { cards: document.querySelectorAll('#grid .card').length,
                   cardMiss: h.querySelectorAll('.card-miss').length, cannotRun: h.querySelectorAll('.cannot-run').length,
                   empty: h.querySelectorAll('#home-empty').length, missingText: (h.textContent.match(/缺：|可组 /g) || []).length,
                   onlyRunnable: !!document.getElementById('only-runnable'),
                   demoAdvice: document.querySelectorAll('[data-box-action="demo"],[data-box-action="advice"]').length };""")
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        cdp.js("document.querySelectorAll('#view-arch .sub-head').forEach(function(b){ if (b.getAttribute('aria-expanded') !== 'true') b.click(); }); return 1;")
        cdp.pump(0.35)
        arch = cdp.jsjson("""
          const v = document.getElementById('view-arch');
          return { missLines: v.querySelectorAll('.miss-line').length, subMiss: v.querySelectorAll('.sub-miss').length,
                   ocMiss: v.querySelectorAll('.oc-miss').length, hasMissing: v.querySelectorAll('.has-missing').length,
                   isMissing: v.querySelectorAll('.opcard.is-missing').length, unsetNote: v.querySelectorAll('.box-unset-note').length,
                   advice: v.querySelectorAll('[data-box-action="advice"]').length,
                   missingText: (v.textContent.match(/缺：/g) || []).length,
                   cards: v.querySelectorAll('.opcard').length };""")
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden", 8)
        chars = cdp.jsjson("""
          const v = document.getElementById('view-chars');
          return { owned: v.querySelectorAll('.charcard.is-owned').length, unowned: v.querySelectorAll('.charcard.is-unowned').length,
                   tags: [...v.querySelectorAll('.charcard.is-unowned .owned-tag')].filter(e => !e.hidden).length };""")
        cdp.js("document.getElementById('only-owned').click(); return 1;")
        only = cdp.jsjson("return [...document.querySelectorAll('#view-chars .charcard')].filter(c => !c.hidden).length;")
        cdp.js("document.getElementById('only-owned').click(); localStorage.removeItem('endfield_owned_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        ok = (home["cards"] == 6 and home["cardMiss"] == 0 and home["cannotRun"] == 0 and home["empty"] == 0
              and home["missingText"] == 0 and not home["onlyRunnable"] and home["demoAdvice"] == 0
              and arch["missLines"] == 0 and arch["subMiss"] == 0 and arch["ocMiss"] == 0 and arch["hasMissing"] == 0
              and arch["isMissing"] == 0 and arch["unsetNote"] == 0 and arch["advice"] == 0 and arch["missingText"] == 0
              and arch["cards"] >= 16
              and chars["owned"] == 4 and chars["unowned"] == 32 and chars["tags"] == 32 and only == 4)
        return ok, "拥有 4 人：首页无缺员/可组/未设置（card-miss %d、cannot-run %d、缺字 %d、only-runnable=%s）；流派页 miss/sub-miss/oc-miss/is-missing/unset/advice 全 0；全角色 已拥有 %d/未拥有 %d、只看已拥有=%d" % (
            home["cardMiss"], home["cannotRun"], home["missingText"], home["onlyRunnable"],
            chars["owned"], chars["unowned"], only)
    do("P0-70", "我的 Box 持有联动仅保留「只看已拥有」，旧缺员/可组/未设置渲染已清除", p0_70)

    def p0_71():
        cdp.js("localStorage.removeItem('endfield_owned_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cdp.js("document.querySelector('#box-bar-home [data-box-action=\"manual\"]').click(); return 1;")
        okOpen = cdp.wait_for("!document.getElementById('box-modal').hidden && document.querySelectorAll('#box-modal .box-grid-check').length === 36", 6)
        d = cdp.jsjson("""
          const m = document.getElementById('box-modal');
          const txt = m.textContent;
          const html = document.documentElement.innerHTML;
          return { tabs: [...m.querySelectorAll('.box-tab')].map(b => b.textContent.trim()),
                   active: ([...m.querySelectorAll('.box-tab.is-active')].map(b => b.textContent.trim())[0] || ''),
                   token: !!document.getElementById('skland-token'), uid: !!document.getElementById('box-uid'),
                   sklandBtn: !!m.querySelector('[data-box-action="do-skland"]'), uidBtn: !!m.querySelector('[data-box-action="do-uid"]'),
                   syncBtn: !!m.querySelector('[data-box-action="sync"]'),
                   copyHit: /森空岛|UID|凭证|自动同步/.test(txt),
                   codeHit: /syncSkland|syncUid|SKLAND_BINDING|SKLAND_CARD|ENKA_ENDPOINT|skland-token|box-uid/.test(html),
                   status: (document.getElementById('box-status') || {}).textContent || '',
                   checks: m.querySelectorAll('.box-grid-check').length };""")
        cdp.js("document.querySelector('#box-modal .box-tab[data-box-tab=\"file\"]').click(); return 1;")
        filePane = cdp.jsjson("""
          const step = document.getElementById('box-file');
          return { fileInput: !!step, accept: step ? (step.getAttribute('accept') || '') : '',
                   tabs: [...document.querySelectorAll('#box-modal .box-tab')].map(b => b.textContent.trim()),
                   active: ([...document.querySelectorAll('#box-modal .box-tab.is-active')].map(b => b.textContent.trim())[0] || '') };""")
        cdp.js("document.querySelector('#box-modal [data-close]').click(); return 1;")
        ok = (okOpen and d["tabs"] == ["手动勾选", "文件导入"] and d["active"] == "手动勾选"
              and not d["token"] and not d["uid"] and not d["sklandBtn"] and not d["uidBtn"] and not d["syncBtn"]
              and not d["copyHit"] and not d["codeHit"] and d["status"] == "" and d["checks"] == 36
              and filePane["fileInput"] and filePane["accept"] == ".json,.txt,.csv"
              and filePane["tabs"] == ["手动勾选", "文件导入"] and filePane["active"] == "文件导入")
        return ok, "Box 弹窗页签=%s；默认手动 36 复选框=%d；无 skland-token/box-uid/同步按钮与代码残留=%s；文件导入 accept=%s；未查询无报错=%s" % (
            "/".join(d["tabs"]), d["checks"], not d["codeHit"], filePane["accept"], d["status"] == "")
    do("P0-71", "Box 弹窗仅保留手动勾选/文件导入；森空岛/UID/同步代码与文案全部移除", p0_71)

    def p0_72():
        _ensure_home()
        cdp.js("localStorage.removeItem('endfield_plan_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden", 8)
        r = cdp.jsjson("""
          const pick = (name) => {
            const card = [...document.querySelectorAll('#view-chars .charcard')].find(c => c.dataset.name === name);
            const head = card.querySelector('.char-head');
            if (head.getAttribute('aria-expanded') !== 'true') head.click();
            const cb = card.querySelector('.char-plan-check');
            cb.click();
            return { expanded: head.getAttribute('aria-expanded'), hidden: card.querySelector('.char-body').hidden,
                     plan: localStorage.getItem('endfield_plan_ops') };
          };
          return { mi: pick('米米诺'), li: pick('梨诺') };
        """)
        # reload 保留
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        btnText = cdp.js("return (document.querySelector('#box-bar-home [data-box-action=\"plan\"]') || {}).textContent || '';")
        cdp.js("document.querySelector('#box-bar-home [data-box-action=\"plan\"]').click(); return 1;")
        okOpen = cdp.wait_for("!document.getElementById('plan-modal').hidden && !!document.querySelector('#plan-modal .plan-have')", 6)
        plan = cdp.jsjson("""
          const m = document.getElementById('plan-modal');
          const inp = m.querySelector('.plan-have');
          inp.value = '80'; inp.dispatchEvent(new Event('input', {bubbles: true}));
          const gap = (m.querySelector('[data-gap]') || {}).textContent || '';
          const need = (m.querySelector('[data-need]') || {}).textContent || '';
          return { title: (document.getElementById('plan-modal-title') || {}).textContent || '',
                   pills: [...m.querySelectorAll('.plan-pill')].map(e => e.childNodes[0].textContent),
                   mat: (m.querySelector('.plan-tbl td') || {}).textContent || '', need, gap,
                   pending: m.textContent.indexOf('材料待确认，以游戏内为准：梨诺') >= 0,
                   tables: m.querySelectorAll('.plan-tbl').length };
        """)
        cdp.js("document.querySelector('#plan-modal [data-close]').click(); return 1;")
        # 上限 12
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        files = [c["file"] for c in data["characters"]][:12]
        cdp.js("localStorage.setItem('endfield_plan_ops', JSON.stringify(%s)); return 1;" % json.dumps(files))
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden", 8)
        cdp.js("""
          const card = [...document.querySelectorAll('#view-chars .charcard')].find(c => c.dataset.file === %s);
          card.querySelector('.char-head').click();
          card.querySelector('.char-plan-check').click();
          return 1;
        """ % json.dumps(data["characters"][12]["file"]))
        lim = cdp.jsjson("""
          return { toast: (document.getElementById('toast') || {}).textContent || '',
                   checked: [...document.querySelectorAll('#view-chars .charcard')].find(c => c.dataset.file === %s).querySelector('.char-plan-check').checked,
                   plan: JSON.parse(localStorage.getItem('endfield_plan_ops') || '[]').length };
        """ % json.dumps(data["characters"][12]["file"]))
        cdp.js("localStorage.removeItem('endfield_plan_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        ok = (r["mi"]["expanded"] == "true" and not r["mi"]["hidden"]
              and json.loads(r["li"]["plan"]) == ["Mimino", "Liino"]
              and btnText == "养成计划 (2)" and okOpen
              and plan["title"] == "养成计划 (2 / 12)" and plan["mat"] == "红矛叶" and plan["need"] == "84"
              and plan["gap"] == "4" and plan["pending"]
              and lim["toast"] == "最多选择 12 名干员" and lim["checked"] is False and lim["plan"] == 12)
        return ok, "勾选米米诺+梨诺（展开不收起=%s/%s）→ localStorage=%s；刷新保留「%s」；面板需要 84 红矛叶、已有 80 → 缺口 %s；梨诺列待确认；第 13 人提示「%s」" % (
            r["mi"]["expanded"], not r["mi"]["hidden"], r["li"]["plan"], btnText, plan["gap"], lim["toast"])
    do("P0-72", "养成计划：勾选/持久化/材料汇总与缺口/待确认/上限 12", p0_72)

    def p0_73():
        _ensure_home()
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        cnt = cdp.jsjson("""
          return { tall: document.querySelectorAll('#view-arch [data-poster]').length,
                   wide: document.querySelectorAll('#view-arch [data-poster-wide]').length };""")
        cdp.js("document.querySelector('#view-arch .panel [data-poster-wide]').click(); return 1;")
        ok = cdp.wait_for("(() => { const i = document.getElementById('poster-img'); return i && i.complete && i.naturalWidth > 0; })()", 30)
        w = cdp.jsjson("""
          const i = document.getElementById('poster-img');
          const a = document.querySelector('#poster-modal a[download]');
          const stage = document.getElementById('poster-stage');
          return { w: i ? i.naturalWidth : 0, h: i ? i.naturalHeight : 0, alt: i ? i.alt : '',
                   download: a ? a.getAttribute('download') : '',
                   hasTitle: stage.textContent.indexOf('ENDFIELD // 1.7') >= 0,
                   hasTeam: stage.textContent.indexOf('明河弭弗物理队') >= 0 };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        # 竖版仍可生成
        cdp.js("document.querySelector('#view-arch .panel [data-poster]').click(); return 1;")
        okTall = cdp.wait_for("(() => { const i = document.getElementById('poster-img'); return i && i.complete && i.naturalWidth === 750 && i.naturalHeight >= 1000; })()", 30)
        tallH = cdp.js("const i=document.getElementById('poster-img'); return i ? i.naturalHeight : 0;")
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        # 失败兜底
        cdp.js("window.__h2c=window.html2canvas; window.html2canvas=undefined; document.querySelector('#view-arch .panel [data-poster-wide]').click(); return 1;")
        okFail = cdp.wait_for("(() => { const f=document.querySelector('#poster-modal .poster-fail'); return f && f.textContent.indexOf('截图生成失败，请直接截屏') >= 0; })()", 8)
        cdp.js("window.html2canvas=window.__h2c; [...document.querySelectorAll('[data-close]')].forEach(b => b.click()); document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok2 = (cnt["tall"] == 4 and cnt["wide"] == 4 and ok and w["w"] == 750 and 400 <= w["h"] <= 440
               and w["alt"] == "队伍速览图" and "-overview.png" in w["download"]
               and okTall and okFail)
        return ok2, "物理队 竖版 %d 个/速览 %d 个按钮；速览图 %d×%d（含标题+队名，下载名 %s）；竖版仍出图 750×%d；失败提示=%s" % (
            cnt["tall"], cnt["wide"], w["w"], w["h"], w["download"], tallH, okFail)
    do("P0-73", "横版速览图 750×420 + 竖版保留 + 失败提示", p0_73)

    def p0_74():
        _ensure_home()
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const links = [...document.querySelectorAll('#view-arch .tool-links a')];
          const panel = [...document.querySelectorAll('#view-arch .panel .tool-links a')].map(a => ({
            h: a.getAttribute('href'), t: a.getAttribute('target'), txt: a.textContent.trim() }));
          const subsWith = document.querySelectorAll('#view-arch .sub .tool-links').length;
          return { total: links.length, panel, subsWith,
                   subs: document.querySelectorAll('#view-arch .sub').length,
                   allBlank: links.every(a => a.getAttribute('target') === '_blank' && (a.getAttribute('rel') || '').indexOf('noopener') >= 0) };""")
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        hrefs = sorted(x["h"] for x in d["panel"])
        ok = (hrefs == sorted(["https://www.end-axis.com/", "https://github.com/HermesStar37/EndfieldRotPilot"])
              and d["subsWith"] == d["subs"] and d["subs"] >= 1 and d["allBlank"])
        return ok, "主方案外链=%s；副方案 %d/%d 都有工具外链；全部 target=_blank+noopener" % (
            " / ".join(x["txt"] + "→" + x["h"] for x in d["panel"]), d["subsWith"], d["subs"])
    do("P0-74", "排轴工具外链：Endaxis 与 RotPilot（第三方、新窗口）", p0_74)

    def p0_75():
        cdp.js("localStorage.removeItem('endfield_plan_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.4)
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden", 8)
        d = cdp.jsjson("""
          const card = [...document.querySelectorAll('#view-chars .charcard')].find(c => c.dataset.name === '米米诺');
          const head = card.querySelector('.char-head');
          head.click();
          const cb = card.querySelector('.char-plan-check');
          cb.click();
          const stillOpen = head.getAttribute('aria-expanded') === 'true' && !card.querySelector('.char-body').hidden;
          const de = document.documentElement;
          const barOverflow = de.scrollWidth - de.clientWidth;
          return { stillOpen, overflow: barOverflow, plan: localStorage.getItem('endfield_plan_ops') };
        """)
        cdp.js("document.querySelector('#view-chars .boxbar [data-box-action=\"manual\"]').click(); return 1;")
        cdp.wait_for("!document.getElementById('box-modal').hidden", 6)
        m1 = cdp.jsjson("""
          const m = document.getElementById('box-modal'), b = m.querySelector('.modal-box');
          const de = document.documentElement;
          return { w: Math.round(b.getBoundingClientRect().width), overflow: de.scrollWidth - de.clientWidth };""")
        cdp.js("document.querySelector('#box-modal [data-close]').click(); return 1;")
        cdp.js("document.querySelector('#view-chars .boxbar [data-box-action=\"plan\"]').click(); return 1;")
        cdp.wait_for("!document.getElementById('plan-modal').hidden", 6)
        m2 = cdp.jsjson("""
          const m = document.getElementById('plan-modal'), b = m.querySelector('.modal-box');
          const de = document.documentElement;
          return { w: Math.round(b.getBoundingClientRect().width), overflow: de.scrollWidth - de.clientWidth };""")
        cdp.js("document.querySelector('#plan-modal [data-close]').click(); return 1;")
        cdp.js("document.querySelector('#view-chars .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        cdp.js("document.querySelector('#view-arch .panel [data-poster-wide]').click(); return 1;")
        okP = cdp.wait_for("(() => { const i = document.getElementById('poster-img'); return i && i.complete && i.naturalWidth > 0; })()", 30)
        m3 = cdp.jsjson("""
          const i = document.getElementById('poster-img');
          const r = i ? i.getBoundingClientRect() : {width: 0, height: 0};
          const de = document.documentElement;
          return { w: Math.round(r.width), h: Math.round(r.height), overflow: de.scrollWidth - de.clientWidth };""")
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        cdp.js("localStorage.removeItem('endfield_plan_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        ok = (d["stillOpen"] and d["overflow"] <= 1 and d["plan"] == '["Mimino"]'
              and m1["w"] <= 375 and m1["overflow"] <= 1
              and m2["w"] <= 375 and m2["overflow"] <= 1
              and okP and m3["w"] <= 375 and m3["overflow"] <= 1)
        return ok, "375px：勾选不收起=%s、页面溢出=%d；Box 弹窗宽 %dpx；养成计划面板宽 %dpx；速览图显示宽 %dpx；溢出均 ≤1" % (
            d["stillOpen"], d["overflow"], m1["w"], m2["w"], m3["w"])
    do("P0-75", "375px 下 Box/养成计划/速览图不撑破，勾选不误触卡片", p0_75)

    def p0_76():
        # A) 真实数据：无公开数据的武器数量保持 29，不编造
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        wm = data.get("weapons") or {}
        ref = set()
        for ch in data.get("characters") or []:
            for b in ("signature", "battlepass", "transition", "other"):
                ref |= set((ch.get("weapons") or {}).get(b, []))
        no_data = sorted(k for k in ref if not (wm.get(k) or {}).get("stats"))
        bad = [k for k in no_data if (wm.get(k) or {}).get("farmLocations")]
        # B) 夹具：改一把武器的 stats/farmLocations → 跑 inline_data.py → 弹窗显示新属性/地点
        tmp = tempfile.mkdtemp(prefix="ef-weapon-")
        try:
            shutil.copy(os.path.join(ROOT, "index.html"), tmp)
            shutil.copytree(os.path.join(ROOT, "images"), os.path.join(tmp, "images"))
            shutil.copytree(os.path.join(ROOT, "vendor"), os.path.join(tmp, "vendor"))
            shutil.copy(os.path.join(ROOT, "comps.json"), tmp)
            os.makedirs(os.path.join(tmp, "tools"))
            shutil.copy(os.path.join(ROOT, "tools", "inline_data.py"), os.path.join(tmp, "tools"))
            jp = os.path.join(tmp, "comps.json")
            with open(jp, encoding="utf-8") as fh:
                fx = json.load(fh)
            fx["weapons"]["唤月"]["stats"] = {"base": "力量提升", "sub": "攻击提升", "skill": "测试技能"}
            fx["weapons"]["唤月"]["farmLocations"] = ["测试地点甲", "测试地点乙"]
            with open(jp, "w", encoding="utf-8") as fh:
                json.dump(fx, fh, ensure_ascii=False)
            r = subprocess.run([sys.executable, os.path.join("tools", "inline_data.py")], cwd=tmp,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
            rebuilt = r.returncode == 0 and "快照" in (r.stdout or "")
            # 快照与修改后的 JSON 一致
            with open(jp, encoding="utf-8") as fh:
                fx2 = json.load(fh)
            with open(os.path.join(tmp, "index.html"), encoding="utf-8") as fh:
                h = fh.read()
            mm = re.search(r'<script id="comps-snapshot" type="application/json">(.*?)</script>', h, re.S)
            snap_ok = bool(mm) and json.loads(mm.group(1)) == fx2
            proc, url, _ = env.start_server(tmp, "weapon")
            try:
                env.open(url)
                cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
                cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
                d = cdp.jsjson("""
                  const it = [...document.querySelectorAll('#view-arch .witem')]
                    .find(e => (e.querySelector('.wname') || {}).textContent.trim() === '唤月');
                  if (!it) return { found: false };
                  it.click();
                  const m = document.getElementById('weapon-modal');
                  const txt = m.textContent;
                  return { found: true,
                           rows: [...m.querySelectorAll('.mx-row')].map(r => r.textContent.trim()),
                           locs: [...m.querySelectorAll('.loc')].map(e => e.textContent),
                           tbd: txt.indexOf('属性待确认') >= 0 || txt.indexOf('该武器基质刷取地点待确认') >= 0,
                           links: m.querySelectorAll('.mx-links a').length, iframe: m.querySelectorAll('iframe, canvas').length };
                """)
                cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
                okW = (d.get("found") and any("力量提升" in x for x in d["rows"]) and any("攻击提升" in x for x in d["rows"])
                       and any("测试技能" in x for x in d["rows"])
                       and d["locs"] == ["测试地点甲", "测试地点乙"]
                       and not d["tbd"] and d["links"] == 2 and d["iframe"] == 0)
            finally:
                proc.terminate()
                time.sleep(0.3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            env.open(home)
        ok = (len(no_data) == 27 and not bad and rebuilt and snap_ok and okW)
        return ok, "真实数据无 stats 武器 %d 把（均 farmLocations 为空=%s）；夹具改「唤月」→ inline_data.py 退出=%s 快照一致=%s → 弹窗显示 力量提升/攻击提升/测试技能 + 测试地点甲/乙、无待确认、外链 2、iframe 0" % (
            len(no_data), not bad, rebuilt, snap_ok)
    do("P0-76", "29 把待确认武器保持原样；改 JSON+inline_data 后弹窗显示新属性/地点", p0_76)

    def p0_77():
        from PIL import Image
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        by = {c["name"]: c for c in data["characters"]}
        sets = [(c["name"], p.get("kind")) for c in data["characters"] for p in (c.get("equipment") or []) if p.get("kind") == "set"]
        refs = []
        for a in data["archetypes"]:
            for comp in [a["mainComp"]] + a["subComps"]:
                for op in comp["ops"]:
                    if op.get("kind") != "flex" and op["ref"] not in refs:
                        refs.append(op["ref"])
        bad = [(n, len(by[n].get("equipment") or [])) for n in refs
               if not (len(by[n].get("equipment") or []) == 4 and all(p.get("kind") == "part" for p in by[n]["equipment"]))]
        # 真图标要求：无占位图引用；所有装备/被引用武器图标 128×128 透明 PNG（角透明）
        icon_paths = set()
        for c in data["characters"]:
            for p in c.get("equipment") or []:
                if p.get("iconLocal"):
                    icon_paths.add(p["iconLocal"])
        wm = data["weapons"]
        for c in data["characters"]:
            for b in ("signature", "battlepass", "transition", "other"):
                for nm in (c.get("weapons") or {}).get(b, []):
                    w = wm.get(nm) or {}
                    if w.get("iconLocal"):
                        icon_paths.add(w["iconLocal"])
        bad_icon = []
        for rel in sorted(icon_paths):
            pth = os.path.join(ROOT, rel)
            if not os.path.exists(pth):
                bad_icon.append(rel + ":missing"); continue
            im = Image.open(pth)
            if im.size != (128, 128) or im.mode != "RGBA" or im.getpixel((0, 0))[3] != 0:
                bad_icon.append(rel + ":%s/%s/a%s" % (im.size, im.mode, im.getpixel((0, 0))[3]))
        ph_refs = [rel for rel in icon_paths if "item_placeholder" in rel]
        fake = "通用散件" in json.dumps(data, ensure_ascii=False)
        warn = any(c.get("warning") for c in data["characters"])
        _ensure_home()
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        time.sleep(1.2)
        d = cdp.jsjson("""
          const v = document.getElementById('view-arch');
          const cards = [...v.querySelectorAll('.panel .opcard')];
          const mf = cards.find(c => c.dataset.op === '弭弗');
          const imgs = [...v.querySelectorAll('.panel .gearslot .gicon img')];
          return { cards: cards.length,
                   allFour: cards.every(c => c.querySelectorAll('.gearslot').length === 4),
                   setBlocks: v.querySelectorAll('.gearset').length,
                   setText: (v.textContent.match(/套装指令|无单件图标|通用散件|纯猜测/g) || []).length,
                   mfIcons: mf ? [...mf.querySelectorAll('.gearslot .gicon img')].map(i => i.getAttribute('src') || '') : [],
                   mfLoaded: mf ? [...mf.querySelectorAll('.gearslot .gicon img')].filter(i => i.complete && i.naturalWidth > 0).length : 0,
                   mfCharBlocks: mf ? mf.querySelectorAll('.gicon.is-none').length : -1,
                   mfIconW: mf ? Math.round(mf.querySelector('.gearslot .gicon').getBoundingClientRect().width) : 0,
                   loadedAll: imgs.length === 16 && imgs.every(i => i.complete && i.naturalWidth === 128 && i.naturalHeight === 128),
                   imgCount: imgs.length,
                   giconBg: mf ? getComputedStyle(mf.querySelector('.gearslot .gicon')).backgroundColor : '',
                   giconFit: mf ? getComputedStyle(mf.querySelector('.gearslot .gicon img')).objectFit : '' };
        """)
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.45)
        m = cdp.jsjson("""
          const v = document.getElementById('view-arch');
          const cards = [...v.querySelectorAll('.panel .opcard')];
          const out = cards.map(c => {
            const grid = c.querySelector('.geargrid');
            const cols = grid ? getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length : 0;
            return { op: c.dataset.op, slots: c.querySelectorAll('.gearslot').length, cols,
                     lv: [...c.querySelectorAll('.gearslot .lvl')].map(e => e.textContent.trim()),
                     names: [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()),
                     imgs: c.querySelectorAll('.gearslot .gicon img').length };
          });
          const de = document.documentElement;
          return { out, overflow: de.scrollWidth - de.clientWidth,
                   setText: (v.textContent.match(/套装指令|无单件图标|通用散件|纯猜测/g) || []).length };""")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ops = m["out"]
        ok375 = (len(ops) == 4 and all(x["slots"] == 4 and x["cols"] == 2 and x["imgs"] == 4
                                        and all(l == "Lv.70" for l in x["lv"]) and all(x["names"]) for x in ops)
                 and m["overflow"] <= 1 and m["setText"] == 0)
        ok = (not sets and not bad and not bad_icon and not ph_refs and not fake and not warn
              and d["cards"] == 4 and d["allFour"] and d["setBlocks"] == 0 and d["setText"] == 0
              and len(d["mfIcons"]) == 4 and all("item_placeholder" not in x for x in d["mfIcons"])
              and d["mfLoaded"] == 4 and d["mfCharBlocks"] == 0 and d["mfIconW"] == 40
              and d["loadedAll"] and d["imgCount"] == 16 and d["giconFit"] == "contain"
              and d["giconBg"] == "rgb(27, 31, 36)" and ok375)
        return ok, "data set %d、非4件 %d；图标文件 %d 个（非 128×128/非透明 %d）；页面 placeholder 0、套装/假名/纯猜测 %d；物理主 16 图全部 128×128 加载、gicon 40px/contain/背景 %s；弭弗 4 真图已加载=%d；375px 2×2、溢出 %d" % (
            len(sets), len(bad), len(icon_paths), len(bad_icon), d["setText"], d["giconBg"], d["mfLoaded"], m["overflow"])
    do("P0-77", "全站装备 100% 真实图标：128×128 透明 PNG、无占位/套装/假名；375px 2×2", p0_77)

    def p0_78():
        cdp.js("localStorage.removeItem('endfield_owned_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        home = cdp.jsjson("""
          const h = document.getElementById('view-home'); const bar = document.getElementById('box-bar-home');
          return { missing: (h.textContent.match(/缺：|可组 |未设置我的 Box/g) || []).length,
                   cardMiss: h.querySelectorAll('.card-miss').length, cannotRun: h.querySelectorAll('.cannot-run').length,
                   empty: h.querySelectorAll('#home-empty').length,
                   barCount: bar.querySelectorAll('.box-count,.box-unset').length,
                   barText: bar.textContent,
                   demo: h.querySelectorAll('[data-box-action="demo"],[data-box-action="advice"]').length };""")
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        cdp.js("document.querySelectorAll('#view-arch .sub-head').forEach(function(b){ if (b.getAttribute('aria-expanded') !== 'true') b.click(); }); return 1;")
        cdp.pump(0.35)
        arch = cdp.jsjson("""
          const v = document.getElementById('view-arch');
          return { missLines: v.querySelectorAll('.miss-line').length, subMiss: v.querySelectorAll('.sub-miss').length,
                   ocMiss: v.querySelectorAll('.oc-miss').length, unsetNote: v.querySelectorAll('.box-unset-note').length,
                   hasMissing: v.querySelectorAll('.has-missing').length,
                   missing: (v.textContent.match(/缺：|未设置我的 Box/g) || []).length,
                   advice: v.querySelectorAll('[data-box-action="advice"]').length };""")
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        code = cdp.jsjson("""
          const html = document.documentElement.innerHTML;
          return { old: /compMissing|compRunnable|boxIsSet|ownedCount|demoAll|onlyRunnable|openAdviceModal|syncSkland|syncUid|SKLAND_BINDING|SKLAND_CARD|ENKA_ENDPOINT|box-unset|miss-line|sub-miss|oc-miss|card-miss|home-empty|advice-modal/.test(html),
                   count36: (document.getElementById('view-home').textContent + document.getElementById('box-bar-home').textContent).indexOf('/ 36') >= 0 || (document.getElementById('view-home').textContent + document.getElementById('box-bar-home').textContent).indexOf('已拥有 0') >= 0,
                   adviceModal: !!document.getElementById('advice-modal'),
                   homeEmpty: !!document.getElementById('home-empty') };""")
        cdp.js("localStorage.removeItem('endfield_owned_ops'); return 1;")
        ok = (home["missing"] == 0 and home["cardMiss"] == 0 and home["cannotRun"] == 0 and home["empty"] == 0
              and home["barCount"] == 0 and "/ 36" not in home["barText"] and "已拥有" not in home["barText"] and home["demo"] == 0
              and arch["missLines"] == 0 and arch["subMiss"] == 0 and arch["ocMiss"] == 0 and arch["unsetNote"] == 0
              and arch["hasMissing"] == 0 and arch["missing"] == 0 and arch["advice"] == 0
              and not code["old"] and not code["count36"] and not code["adviceModal"] and not code["homeEmpty"])
        return ok, "未设置 Box：首页缺员/可组/未设置=%d、card-miss=%d、bar 计数/未设置=%d、demo/advice=%d；流派页 miss/sub/oc/unset=%d/%d/%d/%d；旧代码残留=%s；advice-modal=%s" % (
            home["missing"], home["cardMiss"], home["barCount"], home["demo"],
            arch["missLines"], arch["subMiss"], arch["ocMiss"], arch["unsetNote"], code["old"], code["adviceModal"])
    do("P0-78", "旧缺员/未设置/计数逻辑与样式已清除（未设置 Box 页面无刷屏、无旧代码）", p0_78)

    def p0_79():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        wm = data.get("weapons") or {}
        by = {c["name"]: c for c in data["characters"]}
        dual = ["明河", "洁尔佩塔", "米米诺", "小刻", "洛茜", "别礼", "汤汤", "祀", "提弗洛斯"]
        bad = []
        for n in dual:
            ev = by[n].get("equipmentVariants") or []
            if len(ev) != 2: bad.append(n + ":variants")
        for c in data["characters"]:
            for v in c.get("equipmentVariants") or []:
                for it in v.get("items") or []:
                    if it["name"] in wm: bad.append(c["name"] + ":" + it["name"])
        _ensure_home()
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        init = cdp.jsjson("""
          const c = [...document.querySelectorAll('#view-arch .panel .opcard')].find(x => x.dataset.op === '明河');
          const mf = [...document.querySelectorAll('#view-arch .panel .opcard')].find(x => x.dataset.op === '弭弗');
          return { tabs: [...c.querySelectorAll('.eq-tab')].map(b => b.textContent.trim()),
                   active: (c.querySelector('.eq-tab.is-active') || {}).textContent || '',
                   gears: [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()),
                   mfTabs: mf.querySelectorAll('.eq-tab').length };""")
        sw = cdp.jsjson("""
          const c = [...document.querySelectorAll('#view-arch .panel .opcard')].find(x => x.dataset.op === '明河');
          c.querySelectorAll('.eq-tab')[1].click();
          return { active: (c.querySelector('.eq-tab.is-active') || {}).textContent || '',
                   gears: [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()),
                   slots: c.querySelectorAll('.gearslot').length,
                   sel: c.querySelector('.eq-tab.is-active').getAttribute('aria-selected'),
                   archVisible: !document.getElementById('view-arch').hidden };""")
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        cdp.js("document.querySelectorAll('#grid .card')[5].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        jie = cdp.jsjson("""
          const c = [...document.querySelectorAll('#view-arch .panel .opcard')].find(x => x.dataset.op === '洁尔佩塔');
          const a = [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim());
          c.querySelectorAll('.eq-tab')[1].click();
          return { tabs: [...c.querySelectorAll('.eq-tab')].map(b => b.textContent.trim()), before: a,
                   after: [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()) };""")
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        cdp.js("document.querySelectorAll('#grid .card')[2].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        si = cdp.jsjson("""
          const c = [...document.querySelectorAll('#view-arch .panel .opcard')].find(x => x.dataset.op === '祀');
          const d = [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim());
          c.querySelectorAll('.eq-tab')[1].click();
          return { d, a: [...c.querySelectorAll('.gearslot .gname')].map(e => e.textContent.trim()) };""")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.4)
        m = cdp.jsjson("""
          const v = document.getElementById('view-arch');
          const tabs = [...v.querySelectorAll('.eq-tabs')];
          const wrap = tabs.some(t => { const r = t.getBoundingClientRect(); return r.right > 376; });
          return { wrap, overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };""")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = (not bad and init["tabs"] == ["主推方案", "备选方案"] and init["active"] == "主推方案"
              and init["gears"] == ["脉冲式轻甲", "脉冲式轻护手", "脉冲式护甲板", "生物辅助护板"]
              and init["mfTabs"] == 0
              and sw["active"] == "备选方案" and sw["sel"] == "true" and sw["slots"] == 4
              and sw["gears"] == ["动火用外骨骼", "动火用手甲", "动火用测温镜", "动火用隔温板"]
              and sw["archVisible"]
              and jie["tabs"] == ["主推方案", "备选方案"] and jie["before"] == ["长息装甲", "长息重手甲", "长息重护板", "长息加固板"]
              and jie["after"] == ["点剑轻装甲", "点剑战术手甲", "点剑微型滤芯", "长息重护板"]
              and "悠久传承" not in si["d"] and "悠久传承" not in si["a"] and si["a"][3] in ("纾难印章", "长息加固板")
              and not m["wrap"] and m["overflow"] <= 1)
        return ok, "9 名双方案；明河标签 %s → 点备选原地换 4 格=%s（未跳页）；弭弗单方案标签 0；洁尔佩塔 %s→%s；祀无悠久传承；375px 标签不撑宽=%s 溢出 %d" % (
            "/".join(init["tabs"]), "/".join(sw["gears"]), "/".join(jie["before"]), "/".join(jie["after"]), not m["wrap"], m["overflow"])
    do("P0-79", "装备多方案 equipmentVariants：原地切换 4 格真图、单方案无标签、无武器混入", p0_79)

    def p0_80():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        wm = data.get("weapons") or {}
        exp = {
            "赤缨": ("力量提升", "攻击提升", "巧技", ["枢纽区", "源石研究园", "藏剑谷"]),
            "幻想苦痛": ("力量提升", "源石技艺强度提升", "压制", ["枢纽区", "矿脉源区", "清波寨", "试验园区"]),
            "典范": ("主能力提升", "攻击提升", "压制", ["枢纽区", "源石研究园", "武陵城"]),
            "灯火使命": ("敏捷提升", "终结技充能效率提升", "效益", ["枢纽区", "源石研究园", "首墩"]),
            "镀红祝福": ("敏捷提升", "灼热伤害提升", "流转", ["枢纽区", "供能高地", "首墩", "试验园区"]),
            "显赫声名": ("敏捷提升", "物理伤害提升", "残暴", ["供能高地"]),
        }
        bad = []
        for nm, (b, su, k, locs) in exp.items():
            w = wm.get(nm) or {}
            st = w.get("stats") or {}
            if (st.get("base"), st.get("sub"), st.get("skill")) != (b, su, k) or w.get("farmLocations") != locs:
                bad.append(nm)
        _ensure_home()
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const it = [...document.querySelectorAll('#view-arch .panel .witem')].find(e => e.getAttribute('data-weapon') === '赤缨' || (e.querySelector('.wname') || {}).textContent.trim() === '赤缨');
          if (!it) return { found: false };
          it.click();
          const m = document.getElementById('weapon-modal');
          const links = [...m.querySelectorAll('.mx-links a')].map(a => a.getAttribute('href'));
          return { found: true,
                   rows: [...m.querySelectorAll('.mx-row')].map(r => r.textContent.trim()),
                   locs: [...m.querySelectorAll('.loc')].map(e => e.textContent),
                   links, iframe: m.querySelectorAll('iframe, canvas').length,
                   hint: (m.querySelector('.mx-note') || {}).textContent || '' };""")
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = (not bad and d.get("found") and any("力量提升" in x for x in d["rows"])
              and any("攻击提升" in x for x in d["rows"]) and any("巧技" in x for x in d["rows"])
              and d["locs"] == ["枢纽区", "源石研究园", "藏剑谷"]
              and sorted(d["links"]) == sorted(["https://opendfieldmap.cn/", "https://ef.yituliu.cn/"])
              and d["iframe"] == 0 and "刻写券" in d["hint"])
        return ok, "6 把新基质核对异常 %d；赤缨弹窗词条/地点=%s｜%s；外链 2、iframe %d、刻写券提示=%s" % (
            len(bad), "/".join(x.split(" ")[-1] for x in d.get("rows") or []), "/".join(d.get("locs") or []),
            d.get("iframe", -1), "刻写券" in (d.get("hint") or ""))
    do("P0-80", "武器基质补全：赤缨/幻想苦痛/典范/灯火使命/镀红祝福/显赫声名三词条+地点", p0_80)

    def p0_81():
        cdp.js("localStorage.removeItem('endfield_owned_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cdp.js("document.querySelector('#box-bar-home [data-box-action=\"import\"]').click(); return 1;")
        okOpen = cdp.wait_for("!document.getElementById('box-modal').hidden && !!document.getElementById('box-file')", 6)
        accept = cdp.js("return document.getElementById('box-file').getAttribute('accept') || '';")
        cdp.js("""
          const inp = document.getElementById('box-file');
          const dt = new DataTransfer();
          dt.items.add(new File(['明河, 米米诺, 不存在的人'], 'box.txt', {type: 'text/plain'}));
          inp.files = dt.files;
          inp.dispatchEvent(new Event('change', {bubbles: true}));
          return 1;""")
        okTxt = cdp.wait_for("(() => { const el = document.getElementById('box-status'); return el && el.textContent.indexOf('已从文件导入') >= 0; })()", 8)
        r1 = cdp.jsjson("""
          return { status: (document.getElementById('box-status') || {}).textContent || '',
                   owned: localStorage.getItem('endfield_owned_ops') || '' };""")
        # 粘贴名单
        cdp.js("document.querySelector('#box-modal .box-tab[data-box-tab=\"manual\"]').click(); return 1;")
        cdp.wait_for("!!document.getElementById('box-paste')", 6)
        cdp.js("""
          document.getElementById('box-paste').value = '陈千语\\n米米诺';
          document.querySelector('#box-modal [data-box-action=\"paste\"]').click();
          return 1;""")
        okPaste = cdp.wait_for("(() => { const el = document.getElementById('box-status'); return el && el.textContent.indexOf('已匹配') >= 0; })()", 8)
        r2 = cdp.jsjson("""
          return { status: (document.getElementById('box-status') || {}).textContent || '',
                   owned: JSON.parse(localStorage.getItem('endfield_owned_ops') || '[]') };""")
        # 导出 Box：拦截 Blob / 下载 / 剪贴板
        cdp.js("""
          const RealBlob = window.Blob;
          window.__blobParts = null; window.__dl = ''; window.__clip = '';
          window.Blob = function (parts, opts) { window.__blobParts = parts; return new RealBlob(parts, opts); };
          const oc = URL.createObjectURL; URL.createObjectURL = function (b) { return 'blob:test'; };
          const ac = HTMLAnchorElement.prototype.click;
          HTMLAnchorElement.prototype.click = function () { window.__dl = this.getAttribute('download') || ''; };
          try { Object.defineProperty(navigator, 'clipboard', { value: { writeText: function (t) { window.__clip = t; return Promise.resolve(); } }, configurable: true }); } catch (e) {}
          document.querySelector('#box-bar-home [data-box-action=\"export\"]').click();
          return 1;""")
        okExp = cdp.wait_for("window.__dl === 'endfield-box.json' && !!window.__blobParts", 6)
        exp = cdp.jsjson("""
          const text = window.__blobParts ? window.__blobParts[0] : '{}';
          let j = {}; try { j = JSON.parse(text); } catch (e) {}
          return { text, name: window.__dl, clip: window.__clip, names: j.names || [], owned: j.owned || [] };""")
        # 清空后用导出的 JSON 再导入
        cdp.js("document.querySelector('#box-bar-home [data-box-action=\"clear\"]').click(); return 1;")
        cdp.js("document.querySelector('#box-bar-home [data-box-action=\"import\"]').click(); return 1;")
        cdp.wait_for("!!document.getElementById('box-file')", 6)
        cdp.js("""
          const inp = document.getElementById('box-file');
          const dt = new DataTransfer();
          dt.items.add(new File([%s], 'endfield-box.json', {type: 'application/json'}));
          inp.files = dt.files;
          inp.dispatchEvent(new Event('change', {bubbles: true}));
          return 1;""" % json.dumps(exp["text"], ensure_ascii=False))
        okRe = cdp.wait_for("(() => { const el = document.getElementById('box-status'); return el && el.textContent.indexOf('已从文件导入') >= 0; })()", 8)
        r3 = cdp.jsjson("""
          return { status: (document.getElementById('box-status') || {}).textContent || '',
                   owned: JSON.parse(localStorage.getItem('endfield_owned_ops') || '[]') };""")
        # 未识别文件
        cdp.js("""
          const inp = document.getElementById('box-file');
          const dt = new DataTransfer();
          dt.items.add(new File(['完全不存在的人'], 'bad.txt', {type: 'text/plain'}));
          inp.files = dt.files;
          inp.dispatchEvent(new Event('change', {bubbles: true}));
          return 1;""")
        okBad = cdp.wait_for("(() => { const el = document.getElementById('box-status'); return el && el.textContent.indexOf('未识别到本站干员') >= 0; })()", 8)
        badStatus = cdp.js("return (document.getElementById('box-status') || {}).textContent || '';")
        cdp.js("localStorage.removeItem('endfield_owned_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        ok = (okOpen and accept == ".json,.txt,.csv" and okTxt
              and r1["status"] == "已从文件导入 2 名干员，忽略 1 个未识别项"
              and json.loads(r1["owned"]) == ["ArgentFlow", "Mimino"]
              and okPaste and "已匹配 2 名干员" in r2["status"] and len(r2["owned"]) == 3 and "ChenQianyu" in r2["owned"]
              and okExp and exp["name"] == "endfield-box.json" and set(exp["names"]) == {"明河", "米米诺", "陈千语"}
              and set(exp["owned"]) == {"ArgentFlow", "Mimino", "ChenQianyu"} and "明河" in exp["clip"]
              and okRe and r3["status"] == "已从文件导入 3 名干员，忽略 0 个未识别项"
              and set(r3["owned"]) == {"ArgentFlow", "Mimino", "ChenQianyu"}
              and okBad and badStatus == "未识别到本站干员，请检查格式或改用手动勾选")
        return ok, "文件导入「%s」；粘贴「%s」；导出 endfield-box.json（names=%s，剪贴板含明河）；再导入「%s」；坏文件提示「%s」" % (
            r1["status"], r2["status"], "/".join(exp["names"]), r3["status"], badStatus)
    do("P0-81", "我的 Box：文件导入(JSON/TXT/CSV)/粘贴名单/导出 endfield-box.json 闭环", p0_81)

    def p0_82():
        cdp.js("localStorage.removeItem('endfield_owned_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        unset = cdp.jsjson("""
          const h = document.getElementById('home');
          return { demo: !!document.querySelector('[data-box-action="demo"]'),
                   exit: !!document.querySelector('[data-box-action="demo-exit"]'),
                   advice: !!document.querySelector('[data-box-action="advice"]'),
                   sync: !!document.querySelector('[data-box-action="sync"]'),
                   adviceModal: !!document.getElementById('advice-modal'),
                   overview: !!document.querySelector('.boxbar [data-box-action="manual"]') };""")
        # 设置 2 人后仍不出现示例/补强/同步入口
        cdp.js("localStorage.setItem('endfield_owned_ops', JSON.stringify(['ArgentFlow','Mimino'])); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        setd = cdp.jsjson("""
          const bar = document.getElementById('box-bar-home');
          return { btns: [...bar.querySelectorAll('button')].map(b => b.textContent.trim()),
                   dead: !!document.querySelector('[data-box-action="demo"],[data-box-action="demo-exit"],[data-box-action="advice"],[data-box-action="sync"]'),
                   adviceModal: !!document.getElementById('advice-modal'),
                   adviceText: document.documentElement.innerHTML.indexOf('openAdviceModal') >= 0 || document.documentElement.innerHTML.indexOf('demoAll') >= 0 };""")
        cdp.js("localStorage.removeItem('endfield_owned_ops'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        ok = (not unset["demo"] and not unset["exit"] and not unset["advice"] and not unset["sync"]
              and not unset["adviceModal"] and unset["overview"]
              and setd["dead"] == 0 and not setd["adviceModal"] and not setd["adviceText"]
              and "手动勾选" in setd["btns"] and "文件导入" in setd["btns"] and "导出 Box" in setd["btns"]
              and "清空" in setd["btns"] and any(b.startswith("养成计划") for b in setd["btns"]))
        return ok, "未设置/已设置均无 demo/示例/补强/同步按钮=%s；无 #advice-modal、无 openAdviceModal/demoAll 代码=%s；保留按钮=%s" % (
            not (unset["demo"] or unset["exit"] or unset["advice"] or unset["sync"] or setd["dead"]),
            not setd["adviceText"], "/".join(setd["btns"]))
    do("P0-82", "补强建议与示例预览（demoAll）整套逻辑已移除，Box 基础入口保留", p0_82)

    def p0_83():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        chars = data["characters"]
        _ensure_home()
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden", 8)
        def visible():
            return cdp.jsjson("return [...document.querySelectorAll('#view-chars .charcard')].filter(c => !c.hidden).map(c => c.dataset.name);")
        cdp.js("const si=document.getElementById('char-search'); si.value='明'; si.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        v1 = visible()
        cdp.js("const si=document.getElementById('char-search'); si.value=''; si.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        cdp.js("document.querySelector('#view-chars .chip[data-star=\"6\"]').click(); return 1;")
        v2 = visible()
        cdp.js("document.querySelector('#view-chars .chip[data-class=\"近卫\"]').click(); return 1;")
        v3 = visible()
        cdp.js("document.querySelector('#view-chars .chip[data-class=\"all\"]').click(); document.querySelector('#view-chars .chip[data-star=\"all\"]').click(); document.querySelector('#view-chars .chip[data-filter=\"physical\"]').click(); return 1;")
        v4 = visible()
        cdp.js("const si=document.getElementById('char-search'); si.value='伊'; si.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        v5 = visible()
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.4)
        m = cdp.jsjson("""
          const v = document.getElementById('view-chars');
          const ch = document.querySelector('#view-chars .chip[data-star]').getBoundingClientRect();
          return { overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                   chipRight: ch.right, searchW: Math.round(v.querySelector('#char-search').getBoundingClientRect().width) };""")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        cdp.js("document.querySelector('#view-chars .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        e1 = [c["name"] for c in chars if "明" in c["name"]]
        e2 = [c["name"] for c in chars if c.get("rarity") == "6"]
        e3 = [c["name"] for c in chars if c.get("rarity") == "6" and c.get("class") == "近卫"]
        e4 = [c["name"] for c in chars if "physical" in (c.get("archIds") or [])]
        e5 = [c["name"] for c in chars if "physical" in (c.get("archIds") or []) and "伊" in c["name"]]
        ok = (sorted(v1) == sorted(e1) and sorted(v2) == sorted(e2) and sorted(v3) == sorted(e3)
              and sorted(v4) == sorted(e4) and sorted(v5) == sorted(e5)
              and m["overflow"] <= 1 and m["chipRight"] <= 376 and m["searchW"] <= 375)
        return ok, "搜索「明」=%s；6星=%d；6星+近卫=%d；物理=%s；物理+「伊」=%s；375px 溢出 %d、芯片右缘 %d、搜索宽 %d" % (
            "/".join(v1), len(v2), len(v3), "/".join(v4), "/".join(v5), m["overflow"], round(m["chipRight"]), m["searchW"])
    do("P0-83", "全角色页搜索 + 星级/职业筛选可叠加；375px 不撑宽", p0_83)

    def p0_84():
        _ensure_home()
        labels = ["首页", "配队归档", "基建蓝图库", "矿点地图", "BOX & 库存", "体检中心", "搜索候选"]
        nav = cdp.jsjson("""
          const items = [...document.querySelectorAll('#site-nav .nav-item')];
          return { labels: items.map(b => b.textContent.trim()),
                   active: items.filter(b => b.classList.contains('is-active')).map(b => b.textContent.trim()),
                   aria: items.filter(b => b.getAttribute('aria-current') === 'page').map(b => b.textContent.trim()) };""")
        newviews = {}
        for vid in ("blueprints", "oremap", "inventory", "healthcheck", "candidates"):
            newviews[vid] = cdp.jsjson("""
              const v = document.getElementById('view-%s');
              return { exists: !!v, hidden: v ? v.hidden : true, text: v ? v.textContent.trim() : '' };""" % vid)
        # 依次点击 5 个新入口：切换、仅一个视图可见、滚动到顶、高亮
        steps = []
        for label in ("基建蓝图库", "矿点地图", "BOX & 库存", "体检中心", "搜索候选"):
            cdp.js("window.scrollTo(0, 360); return 1;")
            cdp.js("""
              const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === %s);
              if (b) b.click(); return 1;""" % json.dumps(label, ensure_ascii=False))
            time.sleep(0.35)
            d = cdp.jsjson("""
              const vids = ['home','arch','chars','blueprints','oremap','inventory','healthcheck','candidates'];
              const visible = vids.filter(id => !document.getElementById('view-' + id).hidden);
              return { visible, scrollY: window.scrollY,
                       active: ([...document.querySelectorAll('#site-nav .nav-item.is-active')].map(b => b.textContent.trim())[0] || ''),
                       status: (document.getElementById('status') || {}).textContent || '' };""")
            steps.append((label, d))
        # 配队归档：回首页但高亮配队归档
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '配队归档');
          b.click(); return 1;""")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        time.sleep(0.25)
        arc = cdp.jsjson("""
          return { cards: document.querySelectorAll('#grid .card').length,
                   active: ([...document.querySelectorAll('#site-nav .nav-item.is-active')].map(b => b.textContent.trim())[0] || ''),
                   homeHidden: document.getElementById('view-home').hidden };""")
        # 首页入口
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '首页');
          b.click(); return 1;""")
        time.sleep(0.25)
        homeNav = cdp.js("return ([...document.querySelectorAll('#site-nav .nav-item.is-active')].map(b => b.textContent.trim())[0] || '');")
        # 进入配队详情 / 全角色：保留原样并高亮配队归档；返回首页高亮首页
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        time.sleep(0.25)
        archNav = cdp.js("""
          return { active: ([...document.querySelectorAll('#site-nav .nav-item.is-active')].map(b => b.textContent.trim())[0] || ''),
                   onlyArch: ['home','arch','chars','blueprints','oremap','inventory','healthcheck','candidates']
                     .filter(id => !document.getElementById('view-' + id).hidden).join(',') };""")
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        time.sleep(0.25)
        backNav = cdp.js("return ([...document.querySelectorAll('#site-nav .nav-item.is-active')].map(b => b.textContent.trim())[0] || '');")
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-chars').hidden", 8)
        time.sleep(0.25)
        charsNav = cdp.js("return ([...document.querySelectorAll('#site-nav .nav-item.is-active')].map(b => b.textContent.trim())[0] || '');")
        cdp.js("document.querySelector('#view-chars .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        # PC 导航同排 / 375 不撑宽（可横向滚动）
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.4)
        mob = cdp.jsjson("""
          const nav = document.getElementById('site-nav');
          const cs = getComputedStyle(nav);
          return { overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                   wrap: cs.flexWrap, overflowX: cs.overflowX, navScrollW: nav.scrollWidth, navClientW: nav.clientWidth };""")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        ok = (nav["labels"] == labels and nav["active"] == ["首页"] and nav["aria"] == ["首页"]
              and all(newviews[v]["exists"] and newviews[v]["hidden"] and newviews[v]["text"] == "功能开发中" for v in newviews)
              and len(steps) == 5
              and all(d["visible"] == [vid] and d["scrollY"] == 0 and d["active"] == lab and d["status"]
                      for (lab, d), vid in zip(steps, ["blueprints", "oremap", "inventory", "healthcheck", "candidates"]))
              and arc["cards"] == 6 and arc["active"] == "配队归档" and not arc["homeHidden"]
              and homeNav == "首页" and archNav["active"] == "配队归档" and archNav["onlyArch"] == "arch"
              and backNav == "首页" and charsNav == "配队归档"
              and mob["overflow"] <= 1 and mob["wrap"] == "nowrap" and mob["overflowX"] == "auto"
              and mob["navScrollW"] > mob["navClientW"])
        return ok, "导航 7 项=%s；5 个新视图均仅「功能开发中」且初始隐藏；逐项切换可见=%s、scrollY=0、高亮正确；配队归档=%s/卡=%d；home→arch→back→chars 高亮=%s/%s/%s/%s；375px 溢出=%d、wrap=%s、overflowX=%s" % (
            "/".join(nav["labels"]), "/".join(d["visible"][0] for _, d in steps), arc["active"], arc["cards"],
            homeNav, archNav["active"], backNav, charsNav, mob["overflow"], mob["wrap"], mob["overflowX"])
    do("P0-84", "顶部 7 入口导航与 5 个占位视图：切换/隐藏/回顶/高亮/375px 横向滚动", p0_84)

    def p0_85():
        cdp.js("['endfield_owned_ops','ef_box_extra','ef_inventory_data','endfield_plan_ops'].forEach(function(k){ localStorage.removeItem(k); }); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === 'BOX & 库存');
          b.click(); return 1;""")
        okOpen = cdp.wait_for("!document.getElementById('view-inventory').hidden && document.querySelectorAll('#view-inventory .inv-tab').length === 2", 8)
        tabs = cdp.jsjson("""
          const v = document.getElementById('view-inventory');
          return { tabs: [...v.querySelectorAll('.inv-tab')].map(b => b.textContent.trim()),
                   active: ([...v.querySelectorAll('.inv-tab.is-active')].map(b => b.textContent.trim())[0] || ''),
                   boxHidden: v.querySelector('[data-inv-pane="box"]').hidden,
                   resHidden: v.querySelector('[data-inv-pane="res"]').hidden,
                   boxChecks: v.querySelectorAll('.inv-box-check').length,
                   extraRows: v.querySelectorAll('.inv-extra-row').length,
                   heads: [...v.querySelectorAll('.inv-tab')].map(b => b.getAttribute('role')),
                   catNames: [...v.querySelectorAll('.inv-cat-head')].map(h => h.childNodes[0].textContent.trim()),
                   rowCount: v.querySelectorAll('.inv-row').length,
                   unsetRows: v.querySelectorAll('.inv-row.is-unset').length };""")
        # 页面级手动勾选
        cdp.js("""
          ['ArgentFlow', 'Mimino'].forEach(function (f) {
            const cb = document.querySelector('#view-inventory .inv-box-check[data-file=\"' + f + '\"]');
            if (cb) cb.click();
          });
          return 1;""")
        cdp.pump(0.2)
        own1 = cdp.jsjson("""
          return { owned: localStorage.getItem('endfield_owned_ops'),
                   rows: document.querySelectorAll('#view-inventory .inv-extra-row').length,
                   files: [...document.querySelectorAll('#view-inventory .inv-extra-row')].map(r => r.getAttribute('data-extra-row')) };""")
        # 养成字段（等级 / 基质解锁 / 武器练度）
        cdp.js("""
          const vals = { level: '80', matrix: '已解锁', weapon: '精锻3' };
          Object.keys(vals).forEach(function (field) {
            const inp = document.querySelector('#view-inventory .inv-extra-input[data-extra-file=\"ArgentFlow\"][data-extra-field=\"' + field + '\"]');
            if (inp) { inp.value = vals[field]; inp.dispatchEvent(new Event('input', {bubbles: true})); }
          });
          return 1;""")
        extra = cdp.js("return localStorage.getItem('ef_box_extra') || '';")
        # 粘贴导入
        cdp.js("""
          document.getElementById('inv-box-paste').value = '陈千语\\n米米诺';
          document.querySelector('#view-inventory [data-inv-action=\"paste\"]').click();
          return 1;""")
        okPaste = cdp.wait_for("(() => { const el = document.getElementById('inv-box-status'); return el && el.textContent.indexOf('已匹配') >= 0; })()", 6)
        paste = cdp.jsjson("""
          return { status: (document.getElementById('inv-box-status') || {}).textContent || '',
                   owned: JSON.parse(localStorage.getItem('endfield_owned_ops') || '[]'),
                   rows: document.querySelectorAll('#view-inventory .inv-extra-row').length };""")
        # 页面级文件导入
        cdp.js("""
          const inp = document.getElementById('inv-box-file');
          const dt = new DataTransfer();
          dt.items.add(new File([JSON.stringify({names: ['明河', '米米诺']})], 'box.json', {type: 'application/json'}));
          inp.files = dt.files;
          inp.dispatchEvent(new Event('change', {bubbles: true}));
          return 1;""")
        okFile = cdp.wait_for("(() => { const el = document.getElementById('inv-box-status'); return el && el.textContent.indexOf('已从文件导入') >= 0; })()", 6)
        fileSt = cdp.jsjson("""
          return { status: (document.getElementById('inv-box-status') || {}).textContent || '',
                   owned: JSON.parse(localStorage.getItem('endfield_owned_ops') || '[]') };""")
        # 养成计划入口
        cdp.js("document.querySelector('#view-inventory [data-inv-action=\"plan\"]').click(); return 1;")
        okPlan = cdp.wait_for("!document.getElementById('plan-modal').hidden", 6)
        cdp.js("document.querySelector('#plan-modal [data-close]').click(); return 1;")
        # 切到资源库存
        cdp.js("document.querySelector('#view-inventory .inv-tab[data-inv-tab=\"res\"]').click(); return 1;")
        time.sleep(0.25)
        res = cdp.jsjson("""
          const v = document.getElementById('view-inventory');
          return { boxHidden: v.querySelector('[data-inv-pane="box"]').hidden, resHidden: v.querySelector('[data-inv-pane="res"]').hidden,
                   active: ([...v.querySelectorAll('.inv-tab.is-active')].map(b => b.textContent.trim())[0] || ''),
                   catNames: [...v.querySelectorAll('.inv-cat-head')].map(h => h.childNodes[0].textContent.trim()),
                   chips: [...v.querySelectorAll('[data-inv-cat-btn]')].map(b => b.textContent.trim()),
                   rowCount: v.querySelectorAll('.inv-row').length,
                   unset: v.querySelectorAll('.inv-row.is-unset').length,
                   inputsEmpty: [...v.querySelectorAll('.inv-qty')].every(i => i.value === '') };""")
        # 数量：null / 0 区分 + 批量保存
        cdp.js("""
          const rows = [...document.querySelectorAll('#view-inventory .inv-row')];
          function setVal(i, val) {
            const inp = rows[i].querySelector('.inv-qty');
            inp.value = val; inp.dispatchEvent(new Event('input', {bubbles: true}));
          }
          setVal(0, '12'); setVal(1, '0');
          return { aUnset: rows[0].classList.contains('is-unset'), bUnset: rows[1].classList.contains('is-unset'),
                   cUnset: rows[2].classList.contains('is-unset'), aVal: rows[0].querySelector('.inv-qty').value, bVal: rows[1].querySelector('.inv-qty').value };""")
        cdp.js("document.querySelector('#view-inventory [data-inv-action=\"save\"]').click(); return 1;")
        saved = cdp.jsjson("""
          const data = JSON.parse(localStorage.getItem('ef_inventory_data') || '{}');
          return { status: (document.getElementById('inv-res-status') || {}).textContent || '',
                   a: data['ore_originium'], b: data['ore_purple'], c: data['ore_blue'], keys: Object.keys(data).length };""")
        # 搜索
        cdp.js("const s=document.getElementById('inv-search'); s.value='源石'; s.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        search = cdp.jsjson("""
          const vis = [...document.querySelectorAll('#view-inventory .inv-row')].filter(r => !r.hidden);
          return { n: vis.length, ok: vis.every(r => r.getAttribute('data-inv-name').indexOf('源石') >= 0),
                   cats: [...document.querySelectorAll('#view-inventory .inv-cat')].filter(s => !s.hidden).map(s => s.getAttribute('data-inv-cat')) };""")
        cdp.js("const s=document.getElementById('inv-search'); s.value=''; s.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        # 分类筛选
        cdp.js("""
          const b = [...document.querySelectorAll('#view-inventory [data-inv-cat-btn]')].find(x => x.textContent.trim() === '电池');
          b.click(); return 1;""")
        catf = cdp.jsjson("""
          const vis = [...document.querySelectorAll('#view-inventory .inv-cat')].filter(s => !s.hidden).map(s => s.getAttribute('data-inv-cat'));
          const active = [...document.querySelectorAll('#view-inventory [data-inv-cat-btn].is-active')].map(b => b.textContent.trim());
          return { cats: vis, active };""")
        cdp.js("""
          const b = [...document.querySelectorAll('#view-inventory [data-inv-cat-btn]')].find(x => x.textContent.trim() === '全部');
          b.click(); return 1;""")
        # 导出库存 JSON
        cdp.js("""
          const RealBlob = window.Blob;
          window.__invBlob = null; window.__invDl = '';
          window.Blob = function (parts, opts) { window.__invBlob = parts; return new RealBlob(parts, opts); };
          URL.createObjectURL = function () { return 'blob:inv'; };
          HTMLAnchorElement.prototype.click = function () { window.__invDl = this.getAttribute('download') || ''; };
          document.querySelector('#view-inventory [data-inv-action=\"export-inv\"]').click();
          return 1;""")
        okExp = cdp.wait_for("window.__invDl === 'endfield-inventory.json' && !!window.__invBlob", 6)
        exp = cdp.jsjson("""
          const text = window.__invBlob ? window.__invBlob[0] : '{}';
          let j = {}; try { j = JSON.parse(text); } catch (e) {}
          return { name: window.__invDl, a: (j.items || {})['ore_originium'], b: (j.items || {})['ore_purple'] };""")
        # 导入库存 JSON
        cdp.js("""
          const inp = document.getElementById('inv-import-inv');
          const dt = new DataTransfer();
          dt.items.add(new File([JSON.stringify({items: {ore_originium: 7, bat_low: 0}})], 'inv.json', {type: 'application/json'}));
          inp.files = dt.files;
          inp.dispatchEvent(new Event('change', {bubbles: true}));
          return 1;""")
        okImp = cdp.wait_for("(() => { const el = document.getElementById('inv-res-status'); return el && el.textContent.indexOf('已导入库存 JSON') >= 0; })()", 6)
        imp = cdp.jsjson("""
          const data = JSON.parse(localStorage.getItem('ef_inventory_data') || '{}');
          const rows = [...document.querySelectorAll('#view-inventory .inv-row')];
          const get = id => rows.find(r => r.getAttribute('data-inv-id') === id);
          return { status: (document.getElementById('inv-res-status') || {}).textContent || '',
                   a: data['ore_originium'], b: data['bat_low'], c: data['ore_purple'],
                   aVal: get('ore_originium').querySelector('.inv-qty').value, bVal: get('bat_low').querySelector('.inv-qty').value,
                   bUnset: get('bat_low').classList.contains('is-unset'), cUnset: get('ore_purple').classList.contains('is-unset') };""")
        # 375px 不撑宽
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.4)
        mob = cdp.jsjson("""
          return { overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                   tabsRight: Math.max(...[...document.querySelectorAll('#view-inventory .inv-tab')].map(b => b.getBoundingClientRect().right)) };""")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        # 刷新后持久化：再进 BOX & 库存 → 资源库存 + BOX 字段
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === 'BOX & 库存');
          b.click(); return 1;""")
        cdp.wait_for("!document.getElementById('view-inventory').hidden && document.querySelectorAll('#view-inventory .inv-tab').length === 2", 8)
        cdp.js("document.querySelector('#view-inventory .inv-tab[data-inv-tab=\"res\"]').click(); return 1;")
        time.sleep(0.2)
        after = cdp.jsjson("""
          const rows = [...document.querySelectorAll('#view-inventory .inv-row')];
          const get = id => rows.find(r => r.getAttribute('data-inv-id') === id);
          return { a: get('ore_originium').querySelector('.inv-qty').value,
                   b: get('bat_low').querySelector('.inv-qty').value,
                   cEmpty: get('ore_purple').querySelector('.inv-qty').value === '',
                   cUnset: get('ore_purple').classList.contains('is-unset') };""")
        cdp.js("document.querySelector('#view-inventory .inv-tab[data-inv-tab=\"box\"]').click(); return 1;")
        time.sleep(0.2)
        boxAfter = cdp.jsjson("""
          const inp = document.querySelector('#view-inventory .inv-extra-input[data-extra-file=\"ArgentFlow\"][data-extra-field=\"level\"]');
          return { owned: JSON.parse(localStorage.getItem('endfield_owned_ops') || '[]'), level: inp ? inp.value : '', rows: document.querySelectorAll('#view-inventory .inv-extra-row').length };""")
        cdp.js("['endfield_owned_ops','ef_box_extra','ef_inventory_data','endfield_plan_ops'].forEach(function(k){ localStorage.removeItem(k); }); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cats_ok = res["catNames"] == ["原矿", "基建加工品", "电池", "装备原件", "瓶类消耗品", "植物采集物", "货币券类", "养成素材"]
        ok = (okOpen
              and tabs["tabs"] == ["BOX 设置", "资源库存"]
              and tabs["active"] == "BOX 设置"
              and not tabs["boxHidden"]
              and tabs["resHidden"]
              and tabs["boxChecks"] == 36
              and tabs["extraRows"] == 0
              and tabs["catNames"] == ["原矿", "基建加工品", "电池", "装备原件", "瓶类消耗品", "植物采集物", "货币券类", "养成素材"]
              and tabs["rowCount"] == 34
              and tabs["unsetRows"] == 34
              and own1["owned"] == '["ArgentFlow","Mimino"]'
              and own1["rows"] == 2
              and sorted(own1["files"]) == ["ArgentFlow", "Mimino"]
              and json.loads(extra or "{}").get("ArgentFlow") == {"level": "80", "matrix": "已解锁", "weapon": "精锻3"}
              and okPaste
              and "已匹配 2 名干员" in paste["status"]
              and len(paste["owned"]) == 3
              and paste["rows"] == 3
              and okFile
              and fileSt["status"] == "已从文件导入 2 名干员，忽略 0 个未识别项"
              and fileSt["owned"] == ["ArgentFlow", "Mimino"]
              and okPlan
              and res["boxHidden"] and not res["resHidden"]
              and not res["resHidden"]
              and res["active"] == "资源库存"
              and cats_ok
              and res["chips"] == ["全部", "原矿", "基建加工品", "电池", "装备原件", "瓶类消耗品", "植物采集物", "货币券类", "养成素材"]
              and res["rowCount"] == 34
              and res["unset"] == 34
              and res["inputsEmpty"]
              and saved["a"] == 12
              and saved["b"] == 0
              and saved["c"] is None
              and "已保存库存" in saved["status"]
              and saved["keys"] == 34
              and search["n"] > 0
              and search["ok"]
              and catf["cats"] == ["battery"]
              and catf["active"] == ["电池"]
              and okExp
              and exp["name"] == "endfield-inventory.json"
              and exp["a"] == 12
              and exp["b"] == 0
              and okImp
              and "已导入库存 JSON" in imp["status"]
              and imp["a"] == 7
              and imp["b"] == 0
              and imp["c"] is None
              and imp["aVal"] == "7"
              and imp["bVal"] == "0"
              and not imp["bUnset"]
              and imp["cUnset"]
              and mob["overflow"] <= 1
              and mob["tabsRight"] <= 376
              and after["a"] == "7"
              and after["b"] == "0"
              and after["cEmpty"]
              and after["cUnset"]
              and set(boxAfter["owned"]) == {"ArgentFlow", "Mimino"}
              and boxAfter["level"] == "80"
              and boxAfter["rows"] == 2)
        return ok, "页签=%s；BOX 36 勾选/粘贴/文件导入(%s)/养成字段 ef_box_extra=%s/养成计划弹窗=%s；资源 8 类 34 行、全未录入灰度=%d；保存(12/0/null)=%s/%s/%s；搜索命中 %d；分类=%s；导出 %s(12/0)；导入(7/0/null)=%s/%s/%s；刷新持久化=%s/%s；375px 溢出=%d" % (
            "/".join(tabs["tabs"]), fileSt["status"], extra, okPlan, res["unset"], saved["a"], saved["b"], saved["c"],
            search["n"], "/".join(catf["cats"]), exp["name"], imp["a"], imp["b"], imp["c"], after["a"], after["b"], mob["overflow"])
    do("P0-85", "BOX & 库存页：BOX 设置（页面级勾选/粘贴/文件/导出/清空/养成字段）+ 资源库存（8 类/搜索/筛选/保存/导入导出）", p0_85)

    def p0_86():
        _ensure_home()
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '基建蓝图库');
          b.click(); return 1;""")
        okOpen = cdp.wait_for("!document.getElementById('view-blueprints').hidden && document.querySelectorAll('#view-blueprints .bp-card').length === 8", 8)
        d0 = cdp.jsjson("""
          const v = document.getElementById('view-blueprints');
          const cards = [...v.querySelectorAll('.bp-card')];
          const first = cards[0];
          return { btns: [...v.querySelectorAll('[data-bp-view]')].map(b => ({ t: b.textContent.trim(), on: b.classList.contains('is-active') })),
                   viewBtns: v.querySelectorAll('[data-bp-view]').length,
                   verOpts: [...v.querySelectorAll('#bp-filter-version option')].map(o => o.value),
                   typeOpts: [...v.querySelectorAll('#bp-filter-type option')].map(o => o.textContent.trim()),
                   authorOpts: [...v.querySelectorAll('#bp-filter-author option')].map(o => o.value),
                   count: (document.getElementById('bp-count') || {}).textContent || '',
                   importBtn: (() => { const b = v.querySelector('[data-bp-action="import"]'); return b ? { t: b.textContent.trim(), dis: b.disabled } : null; })(),
                   cards: cards.length,
                   first: first ? { name: (first.querySelector('h3') || {}).textContent || '',
                                    meta: (first.querySelector('.bp-meta') || {}).textContent || '',
                                    tags: [...first.querySelectorAll('.bp-tag')].map(t => t.textContent.trim()),
                                    actions: [...first.querySelectorAll('.bp-actions button')].map(b => b.textContent.trim()) } : null,
                   table: v.querySelectorAll('table').length };""")
        # 筛选：版本
        def pick(sel, val):
            cdp.js("const el=document.querySelector(%s); el.value=%s; el.dispatchEvent(new Event('change',{bubbles:true})); return 1;" % (json.dumps(sel), json.dumps(val, ensure_ascii=False)))
        def visible_names():
            return cdp.jsjson("return [...document.querySelectorAll('#view-blueprints .bp-card')].map(c => (c.querySelector('h3')||{}).textContent||'');")
        pick("#bp-filter-version", "1.6"); v16 = visible_names(); pick("#bp-filter-version", "all")
        pick("#bp-filter-type", "高配"); vtype = visible_names(); pick("#bp-filter-type", "all")
        pick("#bp-filter-author", "阿岚"); vauthor = visible_names(); pick("#bp-filter-author", "all")
        cdp.js("const el=document.getElementById('bp-search'); el.value='电池'; el.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        vkw = visible_names()
        cdp.js("const el=document.getElementById('bp-search'); el.value=''; el.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        pick("#bp-filter-version", "1.7"); pick("#bp-filter-type", "新手起步"); vcombo = visible_names()
        pick("#bp-filter-version", "all"); pick("#bp-filter-type", "all")
        # 表格视图
        cdp.js("document.querySelector('#view-blueprints [data-bp-view=\"table\"]').click(); return 1;")
        table = cdp.jsjson("""
          const v = document.getElementById('view-blueprints');
          return { table: v.querySelectorAll('table').length, rows: v.querySelectorAll('table tbody tr').length,
                   heads: [...v.querySelectorAll('table th')].map(h => h.textContent.trim()),
                   cards: v.querySelectorAll('.bp-card').length,
                   active: ([...v.querySelectorAll('[data-bp-view].is-active')].map(b => b.textContent.trim())[0] || ''),
                   expBtns: v.querySelectorAll('table [data-bp-export]').length };""")
        cdp.js("document.querySelector('#view-blueprints [data-bp-view=\"card\"]').click(); return 1;")
        cdp.pump(0.15)
        # 详情弹窗
        cdp.js("document.querySelector('#view-blueprints .bp-card').click(); return 1;")
        okModal = cdp.wait_for("!document.getElementById('blueprint-modal').hidden", 6)
        modal = cdp.jsjson("""
          const m = document.getElementById('blueprint-modal');
          const a = m.querySelector('.bp-source a');
          return { title: (document.getElementById('blueprint-title') || {}).textContent || '',
                   text: m.textContent,
                   tags: [...m.querySelectorAll('.bp-tag')].map(t => t.textContent.trim()),
                   href: a ? a.getAttribute('href') : '', target: a ? a.getAttribute('target') : '',
                   rel: a ? a.getAttribute('rel') : '',
                   mats: [...m.querySelectorAll('.bp-materials li')].map(li => li.textContent.trim()),
                   note: (m.querySelector('.bp-note') || {}).textContent || '',
                   exp: m.querySelectorAll('[data-bp-export]').length };""")
        cdp.js("document.querySelector('#blueprint-modal [data-close]').click(); return 1;")
        closed = cdp.wait_for("document.getElementById('blueprint-modal').hidden", 4)
        # 单条导出
        cdp.js("""
          const RealBlob = window.Blob;
          window.__bpBlob = null; window.__bpDl = '';
          window.Blob = function (parts, opts) { window.__bpBlob = parts; return new RealBlob(parts, opts); };
          URL.createObjectURL = function () { return 'blob:bp'; };
          HTMLAnchorElement.prototype.click = function () { window.__bpDl = this.getAttribute('download') || ''; };
          document.querySelector('#view-blueprints .bp-card [data-bp-export]').click();
          return 1;""")
        okExp = cdp.wait_for("window.__bpDl === 'bp-001-blueprint.json' && !!window.__bpBlob", 6)
        exp = cdp.jsjson("""
          const text = window.__bpBlob ? window.__bpBlob[0] : '{}';
          let j = {}; try { j = JSON.parse(text); } catch (e) {}
          return { name: window.__bpDl, keys: Object.keys(j).sort(), id: j.id, nameField: j.name, author: j.author,
                   version: j.version, type: j.type, source: j.sourceVideo, mats: (j.materialList || []).length,
                   note: j.note, status: j.verifyStatus,
                   modalStillHidden: document.getElementById('blueprint-modal').hidden };""")
        # 预留导入入口
        imp = cdp.jsjson("""
          const b = document.querySelector('#view-blueprints [data-bp-action="import"]');
          return { exists: !!b, disabled: b ? b.disabled : false, text: b ? b.textContent.trim() : '' };""")
        # 其它占位视图不受影响
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '矿点地图');
          b.click(); return 1;""")
        cdp.wait_for("!document.getElementById('view-oremap').hidden", 6)
        other = cdp.jsjson("""
          const v = document.getElementById('view-oremap');
          const h = document.getElementById('view-healthcheck');
          const c = document.getElementById('view-candidates');
          return { ore: v.textContent.trim(), health: h.textContent.trim(), cand: c.textContent.trim() };""")
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '基建蓝图库');
          b.click(); return 1;""")
        time.sleep(0.3)
        # 375px 卡片单列 / 弹窗 / 表格容器横滚不撑宽
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.4)
        mob = cdp.jsjson("""
          const v = document.getElementById('view-blueprints');
          const grid = v.querySelector('.bp-grid');
          const cols = grid ? getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length : 0;
          return { overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                   cols, gridW: grid ? Math.round(grid.getBoundingClientRect().width) : 0 };""")
        cdp.js("document.querySelector('#view-blueprints [data-bp-view=\"table\"]').click(); return 1;")
        time.sleep(0.25)
        mobT = cdp.jsjson("""
          const v = document.getElementById('view-blueprints');
          const w = v.querySelector('.bp-table-wrap');
          return { overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                   wrap: !!w, wrapScroll: w ? w.scrollWidth : 0, wrapClient: w ? w.clientWidth : 0,
                   cols: getComputedStyle(v.querySelector('.bp-table')).minWidth };""")
        cdp.js("document.querySelector('#view-blueprints .bp-table tbody tr').click(); return 1;")
        okMobModal = cdp.wait_for("!document.getElementById('blueprint-modal').hidden", 6)
        mobModal = cdp.jsjson("""
          const m = document.getElementById('blueprint-modal');
          const box = m.querySelector('.modal-box');
          return { w: Math.round(box.getBoundingClientRect().width),
                   overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };""")
        cdp.js("document.querySelector('#blueprint-modal [data-close]').click(); return 1;")
        cdp.js("document.querySelector('#view-blueprints [data-bp-view=\"card\"]').click(); return 1;")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '首页');
          b.click(); return 1;""")
        time.sleep(0.25)
        ok = (okOpen
              and d0["btns"] == [{"t": "卡片视图", "on": True}, {"t": "表格视图", "on": False}]
              and d0["viewBtns"] == 2
              and d0["verOpts"] == ["all", "1.7", "1.6"]
              and d0["typeOpts"] == ["全部类型", "新手起步", "过渡", "高配"]
              and d0["authorOpts"] == ["all", "社区整理组", "阿岚", "北岛", "老K"]
              and d0["count"] == "共 8 条蓝图"
              and d0["cards"] == 8
              and d0["table"] == 0
              and d0["first"]
              and d0["first"]["name"] == "333 源石碎片满速产线"
              and "作者：社区整理组" in d0["first"]["meta"]
              and d0["first"]["tags"] == ["高配", "已核验"]
              and d0["first"]["actions"] == ["查看详情", "导出 JSON"]
              and d0["importBtn"]
              and d0["importBtn"]["dis"]
              and "导入" in d0["importBtn"]["t"]
              and v16 == ["1.6 经典源石矿循环（参考）"]
              and len(vtype) == 3
              and len(vtype) == 3 and "333 源石碎片满速产线" in vtype and "高配：武陵券自动产线" in vtype and "高配：装备原件全自动线" in vtype
              and len(vauthor) == 2
              and vkw == ["1.7 低耗电池产线"]
              and len(vcombo) == 2
              and table["table"] == 1
              and table["rows"] == 8
              and table["cards"] == 0
              and table["expBtns"] == 8
              and table["heads"] == ["名称", "作者", "版本", "类型", "核验状态", "操作"]
              and table["active"] == "表格视图"
              and okModal
              and modal["title"] == "333 源石碎片满速产线"
              and "社区整理组" in modal["text"]
              and "1.7" in modal["text"]
              and modal["tags"] == ["高配", "已核验"]
              and modal["href"].startswith("https://search.bilibili.com/")
              and modal["target"] == "_blank"
              and "noopener" in modal["rel"]
              and "源石矿" in "".join(modal["mats"])
              and "120" in "".join(modal["mats"])
              and "三班倒供电" in modal["note"]
              and modal["exp"] == 1
              and closed
              and okExp
              and exp["name"] == "bp-001-blueprint.json"
              and exp["keys"] == sorted(["id", "name", "author", "version", "type", "sourceVideo", "materialList", "note", "verifyStatus"])
              and exp["id"] == "bp-001"
              and exp["author"] == "社区整理组"
              and exp["version"] == "1.7"
              and exp["type"] == "高配"
              and exp["source"].startswith("https://")
              and exp["mats"] == 3
              and exp["status"] == "complete"
              and exp["note"]
              and exp["modalStillHidden"]
              and imp["exists"]
              and imp["disabled"]
              and "预留" in imp["text"]
              and "矿点地图" in other["ore"] and "功能开发中" not in other["ore"]
              and other["cand"] == "功能开发中"
              and mob["overflow"] <= 1
              and mob["cols"] == 1
              and mobT["overflow"] <= 1
              and mobT["wrap"]
              and mobT["wrapScroll"] > mobT["wrapClient"]
              and okMobModal
              and mobModal["w"] <= 375
              and mobModal["overflow"] <= 1)
        return ok, "卡片/表格=%d/%d 行；筛选 1.6=%s、高配=%d、阿岚=%d、电池=%s、1.7+新手=%d；详情标签=%s、来源=%s、材料=%d；导出=%s 字段=%d；预留导入 disabled=%s；占位视图=%s；375px 卡片列=%d 溢出=%d 弹窗宽=%d" % (
            table["rows"], table["rows"], "/".join(v16), len(vtype), len(vauthor), "/".join(vkw), len(vcombo),
            "/".join(modal["tags"]), modal["href"].split("/")[2], len(modal["mats"]), exp["name"], len(exp["keys"]),
            imp["disabled"], ("矿点已实现" if "功能开发中" not in other["ore"] else other["ore"][:10]), mob["cols"], mob["overflow"], mobModal["w"])
    do("P0-86", "基建蓝图库：卡片/表格切换、筛选、详情弹窗、单条导出 JSON、预留导入、375px 适配", p0_86)

    def p0_87():
        _ensure_home()
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '矿点地图');
          b.click(); return 1;""")
        okOpen = cdp.wait_for("!document.getElementById('view-oremap').hidden && document.querySelectorAll('#view-oremap .ore-row').length === 10", 8)
        d0 = cdp.jsjson("""
          const v = document.getElementById('view-oremap');
          const rows = [...v.querySelectorAll('.ore-row')];
          const first = rows[0];
          return { rows: rows.length, markers: v.querySelectorAll('.ore-marker').length,
                   regionOpts: [...v.querySelectorAll('#ore-filter-region option')].map(o => o.value),
                   resOpts: [...v.querySelectorAll('#ore-filter-resource option')].map(o => ({ v: o.value, t: o.textContent.trim() })),
                   cycleOpts: [...v.querySelectorAll('#ore-filter-cycle option')].map(o => o.value),
                   count: (document.getElementById('ore-count') || {}).textContent || '',
                   importBtn: (() => { const b = v.querySelector('[data-ore-action="import"]'); return b ? { dis: b.disabled, t: b.textContent.trim() } : null; })(),
                   first: first ? { name: (first.querySelector('.ore-name') || {}).textContent.trim(),
                                    sub: (first.querySelector('.ore-sub') || {}).textContent || '',
                                    chips: [...first.querySelectorAll('.ore-chip')].map(c => ({ t: c.textContent.trim(), id: c.getAttribute('data-inv-id') })),
                                    cycle: (first.querySelector('.ore-cycle') || {}).textContent || '',
                                    tags: [...first.querySelectorAll('.bp-tag')].map(t => t.textContent.trim()),
                                    actions: [...first.querySelectorAll('.ore-right button')].map(b => b.textContent.trim()) } : null,
                   allChipIds: [...v.querySelectorAll('.ore-chip')].map(c => c.getAttribute('data-inv-id')) };""")
        def pick(sel, val):
            cdp.js("const el=document.querySelector(%s); el.value=%s; el.dispatchEvent(new Event('change',{bubbles:true})); return 1;" % (json.dumps(sel), json.dumps(val, ensure_ascii=False)))
        def names():
            return cdp.jsjson("return [...document.querySelectorAll('#view-oremap .ore-row .ore-name')].map(e => e.textContent.replace(/●/g, '').trim());")
        pick("#ore-filter-region", "四号谷地"); vregion = names(); pick("#ore-filter-region", "all")
        pick("#ore-filter-resource", "ore_originium"); vres = names(); pick("#ore-filter-resource", "all")
        pick("#ore-filter-cycle", "每周一 04:00"); vcyc = names(); pick("#ore-filter-cycle", "all")
        cdp.js("const el=document.getElementById('ore-search'); el.value='露头'; el.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        vkw = names()
        cdp.js("const el=document.getElementById('ore-search'); el.value=''; el.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        # 简易点位标记 → 详情
        cdp.js("document.querySelector('#view-oremap .ore-marker').click(); return 1;")
        okModal = cdp.wait_for("!document.getElementById('ore-modal').hidden", 6)
        modal = cdp.jsjson("""
          const m = document.getElementById('ore-modal');
          return { title: (document.getElementById('ore-title') || {}).textContent || '',
                   text: m.textContent,
                   mats: [...m.querySelectorAll('.ore-materials li')].map(li => li.textContent.trim()),
                   note: (m.querySelector('.bp-note') || {}).textContent || '',
                   dis: [...m.querySelectorAll('button[disabled]')].map(b => b.textContent.trim()),
                   exp: m.querySelectorAll('[data-ore-export]').length };""")
        cdp.js("document.querySelector('#ore-modal [data-close]').click(); return 1;")
        closed = cdp.wait_for("document.getElementById('ore-modal').hidden", 4)
        # 单条导出
        cdp.js("""
          const RealBlob = window.Blob;
          window.__oreBlob = null; window.__oreDl = '';
          window.Blob = function (parts, opts) { window.__oreBlob = parts; return new RealBlob(parts, opts); };
          URL.createObjectURL = function () { return 'blob:ore'; };
          HTMLAnchorElement.prototype.click = function () { window.__oreDl = this.getAttribute('download') || ''; };
          document.querySelector('#view-oremap .ore-row [data-ore-export]').click();
          return 1;""")
        okExp = cdp.wait_for("window.__oreDl === 'op-001-orepoint.json' && !!window.__oreBlob", 6)
        exp = cdp.jsjson("""
          const text = window.__oreBlob ? window.__oreBlob[0] : '{}';
          let j = {}; try { j = JSON.parse(text); } catch (e) {}
          return { name: window.__oreDl, keys: Object.keys(j).sort(), id: j.id, nameField: j.name, region: j.region,
                   resource: j.resource, cycle: j.refreshCycle, note: j.note, status: j.verifyStatus,
                   modalHidden: document.getElementById('ore-modal').hidden };""")
        imp = cdp.jsjson("""
          const b = document.querySelector('#view-oremap [data-ore-action="import"]');
          return { dis: b ? b.disabled : false, t: b ? b.textContent.trim() : '' };""")
        # 体检 / 候选仍占位
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '体检中心');
          b.click(); return 1;""")
        cdp.wait_for("!document.getElementById('view-healthcheck').hidden", 6)
        other = cdp.jsjson("""
          return { health: document.getElementById('view-healthcheck').textContent.trim(),
                   cand: document.getElementById('view-candidates').textContent.trim() };""")
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '矿点地图');
          b.click(); return 1;""")
        time.sleep(0.3)
        # 375px
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.4)
        mob = cdp.jsjson("""
          const v = document.getElementById('view-oremap');
          const row = v.querySelector('.ore-row');
          return { overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                   rowCols: getComputedStyle(row).gridTemplateColumns.split(' ').filter(Boolean).length,
                   boardRight: Math.round(v.querySelector('.ore-board').getBoundingClientRect().right) };""")
        cdp.js("document.querySelector('#view-oremap .ore-row').click(); return 1;")
        okMobModal = cdp.wait_for("!document.getElementById('ore-modal').hidden", 6)
        mobModal = cdp.jsjson("""
          const m = document.getElementById('ore-modal');
          return { w: Math.round(m.querySelector('.modal-box').getBoundingClientRect().width),
                   overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };""")
        cdp.js("document.querySelector('#ore-modal [data-close]').click(); return 1;")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '首页');
          b.click(); return 1;""")
        time.sleep(0.25)
        inv_ids = {"ore_originium", "ore_purple", "ore_blue", "ore_copper", "ore_stone"}
        ok = (okOpen and d0["rows"] == 10 and d0["markers"] == 10
              and d0["regionOpts"] == ["all", "四号谷地", "武陵城", "清波寨", "矿脉源区", "试验园区", "供能高地"]
              and d0["resOpts"] == [{"v": "all", "t": "全部资源"}, {"v": "ore_originium", "t": "源石矿"}, {"v": "ore_purple", "t": "紫晶矿"},
                                    {"v": "ore_blue", "t": "蓝铁矿"}, {"v": "ore_copper", "t": "赤铜矿"}, {"v": "ore_stone", "t": "石料"}]
              and d0["cycleOpts"] == ["all", "每日 04:00", "每周一 04:00", "采集后 24h"]
              and d0["count"] == "共 10 个矿点"
              and d0["importBtn"] and d0["importBtn"]["dis"] and "预留" in d0["importBtn"]["t"]
              and d0["first"] and "谷地源石露头" in d0["first"]["name"] and "OP-001" in d0["first"]["sub"]
              and d0["first"]["chips"] == [{"t": "源石矿", "id": "ore_originium"}, {"t": "石料", "id": "ore_stone"}]
              and "每日 04:00" in d0["first"]["cycle"] and d0["first"]["tags"] == ["已核验"]
              and d0["first"]["actions"] == ["详情", "导出 JSON"]
              and set(d0["allChipIds"]) <= inv_ids
              and sorted(vregion) == sorted(["谷地源石露头", "谷地紫晶矿脉", "谷地石料采掘场"])
              and sorted(vres) == sorted(["谷地源石露头", "试验园区周边露头", "武陵城源石富矿"])
              and len(vcyc) == 2 and set(vcyc) == {"矿脉源区深层矿", "武陵城源石富矿"}
              and sorted(vkw) == sorted(["谷地源石露头", "试验园区周边露头"])
              and okModal and modal["title"] == "谷地源石露头" and "四号谷地" in modal["text"] and "每日 04:00" in modal["text"]
              and "源石矿" in "".join(modal["mats"]) and "ore_originium" in "".join(modal["mats"]) and "石料" in "".join(modal["mats"])
              and "路边露头" in modal["note"] and "回填库存（预留）" in modal["dis"] and modal["exp"] == 1 and closed
              and okExp and exp["name"] == "op-001-orepoint.json"
              and exp["keys"] == sorted(["id", "name", "region", "resource", "refreshCycle", "note", "verifyStatus"])
              and exp["id"] == "op-001" and exp["region"] == "四号谷地" and exp["resource"] == ["ore_originium", "ore_stone"]
              and exp["cycle"] == "每日 04:00" and exp["status"] == "complete" and exp["note"] and exp["modalHidden"]
              and imp["dis"] and "预留" in imp["t"]
              and "体检中心" in other["health"] and "功能开发中" not in other["health"]
              and other["cand"] == "功能开发中"
              and mob["overflow"] <= 1 and mob["rowCols"] == 1 and mob["boardRight"] <= 376
              and okMobModal and mobModal["w"] <= 375 and mobModal["overflow"] <= 1)
        return ok, "列表/标记=%d/%d；筛选 四号谷地=%d、源石矿=%d、每周一=%d、露头=%d；op-001 产出=%s/%s、导出字段=%d、resource=%s；预留导入=%s；体检/候选=%s；375px 溢出=%d 行=%d 弹窗宽=%d" % (
            d0["rows"], d0["markers"], len(vregion), len(vres), len(vcyc), len(vkw),
            d0["first"]["chips"][0]["t"] if d0["first"] and d0["first"]["chips"] else "",
            d0["first"]["chips"][1]["t"] if d0["first"] and len(d0["first"]["chips"]) > 1 else "",
            len(exp["keys"]), "/".join(exp["resource"]), imp["dis"], ("体检已实现" if "功能开发中" not in other["health"] else other["health"][:10]),
            mob["overflow"], mob["rowCols"], mobModal["w"])
    do("P0-87", "矿点地图：列表+点位标记、区域/资源/周期/关键词筛选、详情弹窗、单条导出 JSON、库存 ID 对齐、375px", p0_87)

    def p0_88():
        cdp.js("localStorage.setItem('ef_inventory_data', JSON.stringify({ore_originium: 100, craft_steel: 40, cur_valley: 0})); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '体检中心');
          b.click(); return 1;""")
        okOpen = cdp.wait_for("!document.getElementById('view-healthcheck').hidden && document.querySelectorAll('#view-healthcheck .hc-card').length === 14", 8)
        d0 = cdp.jsjson("""
          const v = document.getElementById('view-healthcheck');
          const cards = [...v.querySelectorAll('.hc-card')];
          const first = cards[0];
          const rows = [...v.querySelectorAll('.hc-cost-table tbody tr')].map(tr => ({ id: (tr.querySelector('code') || {}).textContent || '',
            need: tr.children[1] ? tr.children[1].textContent : '', inv: tr.children[2] ? tr.children[2].textContent : '', gap: tr.children[3] ? tr.children[3].textContent : '' }));
          return { cards: cards.length,
                   viewBtns: [...v.querySelectorAll('[data-hc-view]')].map(b => ({ t: b.textContent.trim(), on: b.classList.contains('is-active') })),
                   charOpts: [...v.querySelectorAll('#hc-filter-character option')].map(o => o.value),
                   weaponOpts: [...v.querySelectorAll('#hc-filter-weapon option')].map(o => o.value),
                   slotOpts: [...v.querySelectorAll('#hc-filter-slot option')].map(o => o.value),
                   statusOpts: [...v.querySelectorAll('#hc-filter-status option')].map(o => ({ v: o.value, t: o.textContent.trim() })),
                   count: (document.getElementById('hc-count') || {}).textContent || '',
                   importBtn: (() => { const b = v.querySelector('[data-hc-action="import"]'); return b ? { dis: b.disabled, t: b.textContent.trim() } : null; })(),
                   summaryText: (document.getElementById('hc-summary') || {}).textContent || '',
                   sumRows: rows.length,
                   first: first ? { name: (first.querySelector('h3') || {}).textContent || '',
                                    meta: (first.querySelector('.hc-meta') || {}).textContent || '',
                                    tags: [...first.querySelectorAll('.bp-tag')].map(t => t.textContent.trim()),
                                    stats: [...first.querySelectorAll('.hc-stat')].map(t => t.textContent.trim()),
                                    actions: [...first.querySelectorAll('.bp-actions button')].map(b => b.textContent.trim()) } : null };""")
        def pick(sel, val):
            cdp.js("const el=document.querySelector(%s); el.value=%s; el.dispatchEvent(new Event('change',{bubbles:true})); return 1;" % (json.dumps(sel), json.dumps(val, ensure_ascii=False)))
        def names():
            return cdp.jsjson("return [...document.querySelectorAll('#view-healthcheck .hc-card h3')].map(e => e.textContent.trim());")
        def summary_rows():
            return cdp.jsjson("""
              return [...document.querySelectorAll('#view-healthcheck .hc-cost-table tbody tr')].map(tr => ({
                id: (tr.querySelector('code') || {}).textContent || '', need: tr.children[1].textContent,
                inv: tr.children[2].textContent, gap: tr.children[3].textContent }));""")
        # 角色选择 → 自动带出适配武器基质
        pick("#hc-filter-character", "明河")
        ch = cdp.jsjson("""
          return { names: [...document.querySelectorAll('#view-healthcheck .hc-card h3')].map(e => e.textContent.trim()),
                   hint: (document.querySelector('#view-healthcheck .hc-hint') || {}).textContent || '',
                   count: (document.getElementById('hc-count') || {}).textContent || '' };""")
        rows = summary_rows()
        rowmap = {r["id"]: r for r in rows}
        # 其它筛选
        pick("#hc-filter-character", "all")
        pick("#hc-filter-weapon", "唤月"); vweapon = names(); pick("#hc-filter-weapon", "all")
        pick("#hc-filter-slot", "副槽"); vslot = names(); pick("#hc-filter-slot", "all")
        pick("#hc-filter-status", "pending"); vstatus = names(); pick("#hc-filter-status", "all")
        cdp.js("const el=document.getElementById('hc-search'); el.value='巧技'; el.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        vkw = names()
        cdp.js("const el=document.getElementById('hc-search'); el.value=''; el.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        pick("#hc-filter-character", "明河")
        cdp.js("const el=document.getElementById('hc-search'); el.value='技能'; el.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        vcombo = names()
        cdp.js("const el=document.getElementById('hc-search'); el.value=''; el.dispatchEvent(new Event('input',{bubbles:true})); return 1;")
        pick("#hc-filter-character", "all")
        # 表格视图
        cdp.js("document.querySelector('#view-healthcheck [data-hc-view=\"table\"]').click(); return 1;")
        table = cdp.jsjson("""
          const v = document.getElementById('view-healthcheck');
          return { rows: v.querySelectorAll('.hc-table tbody tr').length, cards: v.querySelectorAll('.hc-card').length,
                   heads: [...v.querySelectorAll('.hc-table th')].map(h => h.textContent.trim()),
                   active: ([...v.querySelectorAll('[data-hc-view].is-active')].map(b => b.textContent.trim())[0] || ''),
                   exp: v.querySelectorAll('.hc-table [data-hc-export]').length };""")
        cdp.js("document.querySelector('#view-healthcheck [data-hc-view=\"card\"]').click(); return 1;")
        cdp.pump(0.15)
        # 详情弹窗（明河 → 第一条 hm-001）
        pick("#hc-filter-character", "明河")
        cdp.js("document.querySelector('#view-healthcheck .hc-card').click(); return 1;")
        okModal = cdp.wait_for("!document.getElementById('health-modal').hidden", 6)
        modal = cdp.jsjson("""
          const m = document.getElementById('health-modal');
          return { title: (document.getElementById('health-title') || {}).textContent || '',
                   text: m.textContent,
                   tags: [...m.querySelectorAll('.bp-tag')].map(t => t.textContent.trim()),
                   stats: [...m.querySelectorAll('.hc-stat')].map(t => t.textContent.trim()),
                   costs: [...m.querySelectorAll('.hc-cost-list li')].map(li => li.textContent.trim()),
                   note: (m.querySelector('.hc-note') || {}).textContent || '',
                   dis: [...m.querySelectorAll('button[disabled]')].map(b => b.textContent.trim()),
                   exp: m.querySelectorAll('[data-hc-export]').length };""")
        cdp.js("document.querySelector('#health-modal [data-close]').click(); return 1;")
        closed = cdp.wait_for("document.getElementById('health-modal').hidden", 4)
        # 单条导出
        cdp.js("""
          const RealBlob = window.Blob;
          window.__hcBlob = null; window.__hcDl = '';
          window.Blob = function (parts, opts) { window.__hcBlob = parts; return new RealBlob(parts, opts); };
          URL.createObjectURL = function () { return 'blob:hc'; };
          HTMLAnchorElement.prototype.click = function () { window.__hcDl = this.getAttribute('download') || ''; };
          document.querySelector('#view-healthcheck .hc-card [data-hc-export]').click();
          return 1;""")
        okExp = cdp.wait_for("window.__hcDl === 'hm-001-matrix.json' && !!window.__hcBlob", 6)
        exp = cdp.jsjson("""
          const text = window.__hcBlob ? window.__hcBlob[0] : '{}';
          let j = {}; try { j = JSON.parse(text); } catch (e) {}
          return { name: window.__hcDl, keys: Object.keys(j).sort(), id: j.id, nameField: j.name, weapon: j.weapon,
                   slot: j.slot, stats: j.statList, costs: j.materialCost, status: j.verifyStatus, note: j.note,
                   modalHidden: document.getElementById('health-modal').hidden };""")
        imp = cdp.jsjson("""
          const b = document.querySelector('#view-healthcheck [data-hc-action="import"]');
          return { dis: b ? b.disabled : false, t: b ? b.textContent.trim() : '' };""")
        cand = cdp.js("return document.getElementById('view-candidates').textContent.trim();")
        # 375px
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 812, "deviceScaleFactor": 2, "mobile": True})
        time.sleep(0.4)
        mob = cdp.jsjson("""
          const v = document.getElementById('view-healthcheck');
          const grid = v.querySelector('.hc-grid');
          return { overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                   cols: grid ? getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length : 0,
                   toolbarRight: Math.max(...[...v.querySelectorAll('.hc-toolbar select, .hc-search, .hc-toolbar button')].map(e => e.getBoundingClientRect().right)) };""")
        cdp.js("document.querySelector('#view-healthcheck .hc-card').click(); return 1;")
        okMobModal = cdp.wait_for("!document.getElementById('health-modal').hidden", 6)
        mobModal = cdp.jsjson("""
          const m = document.getElementById('health-modal');
          return { w: Math.round(m.querySelector('.modal-box').getBoundingClientRect().width),
                   overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };""")
        cdp.js("document.querySelector('#health-modal [data-close]').click(); return 1;")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.3)
        cdp.js("""
          const b = [...document.querySelectorAll('#site-nav .nav-item')].find(x => x.textContent.trim() === '首页');
          b.click(); return 1;""")
        time.sleep(0.25)
        cdp.js("localStorage.removeItem('ef_inventory_data'); return 1;")
        cdp.send("Page.reload", {"ignoreCache": True})
        cdp.wait_for("document.body && document.body.dataset.ready === '1'", 12)
        inv_ids = {"ore_originium", "ore_purple", "ore_blue", "ore_copper", "ore_stone", "craft_shard", "craft_shell", "craft_fiber",
                   "craft_steel", "craft_precision", "cur_valley", "cur_wuling", "cur_credit", "cur_dispatch", "grow_exp", "grow_skill",
                   "grow_break", "grow_matrix"}
        cost_ids = [c.get("id") for c in (exp.get("costs") or [])]
        ok = (okOpen and d0["cards"] == 14 and d0["viewBtns"] == [{"t": "卡片视图", "on": True}, {"t": "表格视图", "on": False}]
              and d0["charOpts"] == ["all", "明河", "弭弗", "陈千语", "洁尔佩塔", "小刻", "别礼", "祀", "莱万汀", "洛茜", "庄方宜", "提弗洛斯", "骏卫", "艾尔黛拉"]
              and d0["weaponOpts"] == ["all", "唤月", "赤缨", "甜美交易", "赫拉芬格", "玉中身", "熔铸火焰", "狼之绯", "孤舟", "寒夜幽影", "不知归", "沧溟星梦"]
              and d0["slotOpts"] == ["all", "主槽", "技能槽", "副槽"]
              and [x["v"] for x in d0["statusOpts"]] == ["all", "pending", "partial", "complete"]
              and [x["t"] for x in d0["statusOpts"]] == ["全部核验状态", "待核验", "部分核验", "已核验"]
              and d0["count"] == "共 14 条基质" and d0["sumRows"] >= 5
              and "词条预览" in d0["summaryText"] and "消耗材料汇总" in d0["summaryText"]
              and "选择角色后自动带出" in d0["summaryText"]
              and d0["importBtn"] and d0["importBtn"]["dis"] and "预留" in d0["importBtn"]["t"]
              and d0["first"] and d0["first"]["name"] == "唤月·主基质" and "唤月" in d0["first"]["meta"]
              and d0["first"]["tags"] == ["主槽", "已核验"] and d0["first"]["stats"] == ["力量提升", "攻击提升", "巧技"]
              and d0["first"]["actions"] == ["查看详情", "导出 JSON"]
              and ch["names"] == ["唤月·主基质", "唤月·技能基质"] and "已选角色：明河" in ch["hint"]
              and "唤月 / 聚合工业 / 白夜新星" in ch["hint"] and "自动带出 2 条基质" in ch["hint"] and ch["count"] == "共 2 条基质"
              and rowmap.get("ore_originium") == {"id": "ore_originium", "need": "200", "inv": "100", "gap": "100"}
              and rowmap.get("craft_steel") == {"id": "craft_steel", "need": "40", "inv": "40", "gap": "0"}
              and rowmap.get("cur_valley") == {"id": "cur_valley", "need": "200", "inv": "0", "gap": "200"}
              and rowmap.get("grow_matrix") == {"id": "grow_matrix", "need": "4", "inv": "未录入", "gap": "4"}
              and sorted(vweapon) == sorted(["唤月·主基质", "唤月·技能基质"])
              and len(vslot) == 2 and len(vstatus) == 3
              and sorted(vkw) == sorted(["唤月·主基质", "赤缨·主基质"])
              and vcombo == ["唤月·技能基质"]
              and table["rows"] == 14 and table["cards"] == 0 and table["exp"] == 14
              and table["heads"] == ["名称", "武器", "部位", "词条", "核验状态", "操作"] and table["active"] == "表格视图"
              and okModal and modal["title"] == "唤月·主基质" and "武器：唤月" in modal["text"] and "主槽" in modal["text"]
              and "力量提升" in modal["stats"] and "攻击提升" in modal["stats"] and "巧技" in modal["stats"]
              and any("源石矿" in x and "ore_originium" in x and "需求 120" in x and "库存 100" in x and "20" in x for x in modal["costs"])
              and any("谷地券" in x and "cur_valley" in x and "需求 200" in x and "库存 0" in x for x in modal["costs"])
              and "主属性强化" in modal["note"] and "一键扣除库存（预留）" in modal["dis"] and modal["exp"] == 1 and closed
              and okExp and exp["name"] == "hm-001-matrix.json"
              and exp["keys"] == sorted(["id", "name", "weapon", "slot", "statList", "materialCost", "verifyStatus", "note"])
              and exp["id"] == "hm-001" and exp["weapon"] == "唤月" and exp["slot"] == "主槽" and len(exp["stats"] or []) == 3
              and exp["status"] == "complete" and exp["note"] and exp["modalHidden"]
              and cost_ids and set(cost_ids) <= inv_ids
              and imp["dis"] and "预留" in imp["t"] and cand == "功能开发中"
              and mob["overflow"] <= 1 and mob["cols"] == 1 and mob["toolbarRight"] <= 376
              and okMobModal and mobModal["w"] <= 375 and mobModal["overflow"] <= 1)
        return ok, "基质/卡片=%d、明河=%s（%s）；汇总 gaps 源石矿=%s/%s/%s、钢=%s、谷地券=%s、培养皿=%s/%s/%s；表格=%d 行；详情成本 %d 条；导出=%s 字段=%d costIds=%s；预留导入=%s；候选=%s；375px 溢出=%d 弹窗宽=%d" % (
            d0["cards"], "/".join(ch["names"]), ch["hint"][:30],
            rowmap.get("ore_originium", {}).get("need"), rowmap.get("ore_originium", {}).get("inv"), rowmap.get("ore_originium", {}).get("gap"),
            rowmap.get("craft_steel", {}).get("gap"), rowmap.get("cur_valley", {}).get("gap"),
            rowmap.get("grow_matrix", {}).get("inv"), rowmap.get("grow_matrix", {}).get("need"), rowmap.get("grow_matrix", {}).get("gap"),
            table["rows"], len(modal["costs"]), exp["name"], len(exp["keys"]), ",".join(cost_ids), imp["dis"], cand,
            mob["overflow"], mobModal["w"])
    do("P0-88", "体检中心：常量角色/基质、角色联动自动带出、词条与消耗汇总+库存缺口、筛选/视图切换、详情、导出、库存预留、375px", p0_88)


# ---------------------------------------------------------------- file:// / 静态
def file_url_check():
    prof = tempfile.mkdtemp(prefix="ef-file-")
    url = "file:///" + os.path.join(ROOT, "index.html").replace("\\", "/")
    try:
        r = subprocess.run([
            edge_path(), "--headless=new", "--disable-gpu", "--no-first-run",
            "--user-data-dir=" + prof, "--virtual-time-budget=4000", "--dump-dom", url,
        ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
        dom = r.stdout or ""
        import re as _re
        rendered = _re.sub(r"<script[\s\S]*?</script>", "", dom)  # 去掉内联脚本里的模板字符串
        cards = rendered.count('data-arch="')
        ready = 'data-ready="1"' in dom
        snap = 'data-source="snapshot"' in dom
        return (cards == 6 and ready and snap), \
            "file:// 直开：卡片=%d，data-ready=%s，data-source=snapshot=%s，DOM %d B" % (
                cards, ready, snap, len(dom))
    finally:
        time.sleep(0.3)
        shutil.rmtree(prof, ignore_errors=True)


def static_dep_check():
    with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    bad = []
    if 'type="module"' in html:
        bad.append('type="module"')
    for pat in ('src="http', "src='http", 'href="http://', "href='http://"):
        if pat in html:
            bad.append(pat.replace('"', "").replace("'", ""))
    for cdn in ("cdn.", "unpkg", "jsdelivr", "googleapis", "fonts."):
        if cdn in html:
            bad.append(cdn)
    links = html.count("<link")
    scripts = html.count("<script")
    extern = len(bad)
    return (not bad, "内联 CSS/JS；<link> %d 个（仅 data: favicon）、<script> %d 个、外部引用 %d 处%s" % (
        links, scripts, extern, "" if not bad else "：" + ",".join(bad)))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="逗号分隔的检查 id")
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    os.makedirs(OUT, exist_ok=True)
    env = Env(keep=args.keep)
    t0 = time.time()
    try:
        env.server, env.url, env.port = env.start_server(ROOT)
        env.start_browser()
        env.open(env.url)
        run_checks(env, only)

        if (not only) or (only & {"P0-22", "P0-23"}):
            def rec_extra(cid, name, fn):
                try:
                    ok, measured = fn()
                    record(cid, name, ok, measured)
                except Exception as exc:  # noqa: BLE001
                    record(cid, name, False, "执行出错: %s" % str(exc)[:200])

            rec_extra("P0-22", "file:// 双击直开可用", file_url_check)
            rec_extra("P0-23", "无外部依赖（无 CDN/module/http）", static_dep_check)
    finally:
        env.stop()

    total = len(results)
    passed = sum(1 for r in results if r["result"] == "PASS")
    failed = sum(1 for r in results if r["result"] == "FAIL")
    skipped = sum(1 for r in results if r["result"] == "SKIP")
    summary = {"total": total, "passed": passed, "failed": failed, "skipped": skipped,
               "engine": env.browser + " · CDP headless", "elapsed_s": round(time.time() - t0, 1),
               "when": time.strftime("%Y-%m-%dT%H:%M:%S")}
    report = {"summary": summary, "checks": results}
    with open(os.path.join(OUT, "smoke-report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("\nSUMMARY total=%d passed=%d failed=%d skipped=%d · %.1fs" % (
        total, passed, failed, skipped, summary["elapsed_s"]))
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
