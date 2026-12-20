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
        stems, dims = set(), {}
        def walk(ops):
            for op in ops:
                if op.get("kind") == "flex":
                    continue
                stems.add(op["file"])
                walk(op.get("alternatives") or [])
        for a in data["archetypes"]:
            walk(a["mainComp"]["ops"])
            for s in a["subComps"]:
                walk(s["ops"])
        bad = []
        for stem in sorted(stems):
            p = os.path.join(ROOT, "images", "characters", stem + ".png")
            with open(p, "rb") as fh:
                head = fh.read(24)
            dim = struct.unpack(">II", head[16:24])
            dims[stem] = dim
            if dim != (228, 282) or os.path.getsize(p) < 10240:
                bad.append(stem)
        return (not bad, "%d/%d 张 228×282 且 >10KB%s" % (len(stems) - len(bad), len(stems),
                                                      "" if not bad else "，异常 " + ",".join(bad)))
    do("P0-03", "图标文件完整（24 张 / 228×282）", p0_03)

    def p0_04():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        base, local = data["iconBase"], data["iconLocalBase"]
        bad, avatars, items = [], 0, 0

        def check_item(entry, where):
            nonlocal items
            if entry.get("icon") and entry.get("iconLocal"):
                items += 1
                if not os.path.exists(os.path.join(ROOT, entry["iconLocal"])):
                    bad.append("%s 本地图标缺失" % entry.get("name"))

        def walk(ops):
            nonlocal avatars
            for op in ops:
                if op.get("kind") != "flex":
                    avatars += 1
                    if op.get("avatar") != base + op["file"] + ".png" or \
                       op.get("avatarLocal") != local + op["file"] + ".png":
                        bad.append(op["name"] + " 头像双链不一致")
                for piece in op.get("equipment") or []:
                    check_item(piece, op["name"])
                for bucket in ("signature", "battlepass", "other", "lowStar"):
                    for wp in (op.get("weapons") or {}).get(bucket) or []:
                        check_item(wp, op["name"])
                walk(op.get("alternatives") or [])

        for a in data["archetypes"]:
            walk(a["mainComp"]["ops"])
            for sub in a["subComps"]:
                walk(sub["ops"])
        return (not bad, "头像 %d/%d 双链一致、装备+武器图标 %d 个本地文件齐全%s" % (
            avatars - len([x for x in bad if "头像" in x]), avatars, items,
            "" if not bad else "，异常 " + ",".join(bad[:4])))
    do("P0-04", "icon URL 与 file 字段一致", p0_04)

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
        ok = ok and d["comp"] == "明河物理队"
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
        ok = (d.get("found") and d["ava"] == [84, 84] and d["slots"] == 4
              and len(d["groups"]) >= 2 and d["gi"] == [40, 40])
        return ok, "卡片头像 %s、装备格 %d、装备图标 %s、武器组 %s" % (
            d.get("ava"), d.get("slots", 0), d.get("gi"), "/".join(d.get("groups") or []))
    do("P0-09", "干员卡片三段式布局", p0_09)

    def p0_13():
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
            # 制造缺字段：主方案缺 equipment/notes、副方案缺 tagline、op 元素未知、流派缺 subComps
            main = data["archetypes"][0]["mainComp"]
            main.pop("notes", None)
            main["ops"][0].pop("equipment", None)
            main["ops"][0].pop("weapons", None)
            main["ops"][0]["element"] = "void"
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
                  return { panel: !!document.querySelector('#view-arch .panel'),
                           comps: document.querySelectorAll('#view-arch .sub').length,
                           tbd: document.querySelectorAll('#view-arch .gear-pending').length,
                           eqnote: !!document.querySelector('#view-arch .eq-note') };
                """)
                ok = d["cards"] == 6 and d["ready"] == "1" and not d["err"] and d2["panel"] and d2["tbd"] >= 1
                return ok, "缺字段副本：卡片=%d tbd=%d 面板=%s 崩溃=%s" % (
                    d["cards"], d2["tbd"], d2["panel"], d["err"])
            finally:
                proc.terminate()
                time.sleep(0.3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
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
                    want.add(op["name"])
                    for alt in op.get("alternatives") or []:
                        want.add(alt["name"])
        dom = set()
        for i in range(len(data["archetypes"])):
            cdp.js("document.querySelectorAll('#grid .card')[%d].click(); return 1;" % i)
            cdp.wait_for("!document.getElementById('view-arch').hidden", 6)
            names = cdp.jsjson("return [...new Set([...document.querySelectorAll('#view-arch .ava-name, #view-arch .op-name, #view-arch .alt-name')].map(e => e.textContent.trim()))];")
            dom |= set(names)
            cdp.js("document.querySelector('.back').click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        ok = dom == want
        return ok, "DOM %d 人 / 数据 %d 人%s" % (len(dom), len(want),
                                             "" if ok else "，差集 " + ",".join(sorted(dom ^ want)))
    do("P0-24", "DOM 干员集合 == comps.json", p0_24)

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
        # 第一个可聚焦元素是「跳到主要内容」，第二个才是首张流派卡
        for _ in range(2):
            for typ in ("rawKeyDown", "keyUp"):
                cdp.send("Input.dispatchKeyEvent", {
                    "type": typ, "key": "Tab", "code": "Tab",
                    "windowsVirtualKeyCode": 9, "nativeVirtualKeyCode": 9,
                })
        time.sleep(0.25)
        d = cdp.jsjson("""
          const a = document.activeElement;
          const s = a ? getComputedStyle(a) : null;
          return { tag: a ? a.tagName : '', cls: a ? a.className : '',
                   outline: s ? s.outlineWidth + ' ' + s.outlineStyle : '' };
        """)
        ok = d["tag"] == "BUTTON" and "card" in d["cls"] and d["outline"].startswith("2px")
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
        # 两级都用本地不存在的路径，避免依赖外网超时（raw 在部分网络下会挂很久）
        r = cdp.jsjson("""
          const img = [...document.images].find(i => i.dataset.stage === '0');
          if (!img) return { found: false };
          img.dataset.stage = '0';
          img.dataset.raw = 'images/characters/__missing_raw__.png';
          img.src = 'images/characters/__missing_local__.png';
          return { found: true, alt: img.alt };
        """)
        if not r.get("found"):
            return False, "没有可测的图标"
        ok = cdp.wait_for("""
          [...document.querySelectorAll('.op-ico, .mini-ico')].some(h => h.classList.contains('is-fallback'))
        """, 10)
        d = cdp.jsjson("""
          const h = [...document.querySelectorAll('.op-ico, .mini-ico')].find(e => e.classList.contains('is-fallback'));
          if (!h) return { fb: false };
          const fb = h.querySelector('.op-fb');
          return { fb: true, text: fb ? fb.textContent : '', bg: fb ? getComputedStyle(fb).backgroundColor : '',
                   imgs: h.querySelectorAll('img').length };
        """)
        ok = ok and d.get("fb") and d.get("imgs") == 0 and len(d.get("text", "")) >= 1
        return ok, "本地→raw 两级失败后回退色块：首字=%s 底色=%s img=%d" % (
            d.get("text"), d.get("bg"), d.get("imgs", -1))
    do("P0-14", "图标加载失败回退色块+首字", p0_14)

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
            ok = ok and len(mm["gears"]) == 4 and "未经测试 纯猜测" in mm["warn"] \
                 and mm["weapons"] == ["明日之星"] and mm["groups"] == ["专武"]
            detail.append("米米诺 4 件 + 专武明日之星 + 未经测试 纯猜测")
        if kay:
            ok = ok and len(kay["gears"]) == 4 and "拓荒增重钢甲" in kay["gears"] \
                 and kay["weapons"] == ["甜美交易", "灯火使命", "J.E.T.", "嵌合正义", "突击流星"] \
                 and kay["groups"] == ["专武", "过渡", "其他"]
            detail.append("小刻 4 件 + 专武/过渡/其他 5 把")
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
          const cs = cards[0] ? getComputedStyle(cards[0]) : null;
          return { n: cards.length,
                   names: cards.map(c => (c.querySelector('.cc-name') || {}).textContent || ''),
                   tags: cards.map(c => (c.querySelector('.cc-tag') || {}).textContent || ''),
                   cursor: cs ? cs.cursor : '',
                   buttons: document.querySelectorAll('#cc-block button').length };
        """)
        ok = (d["n"] == 2 and "终末地 危机合约" in d["names"][0]
              and "明日方舟 危机合约" in d["names"][1]
              and d["tags"] == ["未开启", "未开启"] and d["cursor"] == "default" and d["buttons"] == 0)
        return ok, "%d 张、标签=%s、cursor=%s、可点按钮=%d" % (
            d["n"], "/".join(d["tags"]), d["cursor"], d["buttons"])
    do("P0-30", "危机合约灰卡不可点", p0_30)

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
          return { found: true, open: !m.hidden,
                   text: m.textContent.replace(/\\s+/g, ' ').trim(),
                   tbd: m.querySelectorAll('.mx-tbd').length,
                   locs: m.querySelectorAll('.loc').length,
                   maps: m.querySelectorAll('a[href]').length };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        ok = (d.get("found") and d.get("open") and "该武器基质刷取地点待确认" in d["text"]
              and d.get("tbd") >= 3 and "刷取地点待确认" in d["text"] and d.get("locs") == 0 and d.get("maps") == 0)
        return ok, "点「唤月」→ 属性待确认 %d 行、%s" % (d.get("tbd"), d.get("text", "")[:46])
    do("P0-32", "无数据武器弹窗 → 属性待确认 + 刷取地点待确认", p0_32)

    def p0_33():
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        cdp.js("document.querySelectorAll('#grid .card')[0].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const it = [...document.querySelectorAll('#view-arch .witem')]
            .find(e => (e.querySelector('.wname') || {}).textContent.trim() === '十二问');
          if (!it) return { found: false };
          it.click();
          const m = document.getElementById('weapon-modal');
          return { found: true, open: !m.hidden,
                   text: m.textContent.replace(/\\s+/g, ' ').trim(),
                   locs: [...m.querySelectorAll('.loc')].map(e => e.textContent),
                   hint: (m.querySelector('.mx-note') || {}).textContent || '',
                   maps: m.querySelectorAll('a[href]').length };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        ok = (d.get("found") and d.get("open")
              and "敏捷提升" in d["text"] and "攻击提升" in d["text"] and "附术" in d["text"]
              and "供能高地" in "".join(d.get("locs") or [])
              and "使用谷地刻写券可定向锁定词条" in (d.get("hint") or "") and d.get("maps") == 0)
        return ok, "点「十二问」→ 敏捷提升/攻击提升/附术｜地点=%s｜提示=刻写券｜地图链接=%d" % (
            "/".join(d.get("locs") or []), d.get("maps"))
    do("P0-33", "有数据武器弹窗：属性 + 地点文字 + 刻写券提示", p0_33)

    def p0_34():
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        cdp.js("document.querySelectorAll('#grid .card')[1].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        d = cdp.jsjson("""
          const card = [...document.querySelectorAll('#view-arch .opcard')]
            .find(c => c.dataset.op === '梨诺');
          if (!card) return { found: false };
          const set = card.querySelector('.gearset');
          return { found: true, hasSet: !!set,
                   text: set ? set.textContent.replace(/\\s+/g, ' ').trim() : '',
                   pending: card.querySelectorAll('.gear-pending').length,
                   slots: card.querySelectorAll('.gearslot').length };
        """)
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        cdp.js("document.querySelectorAll('#grid .card')[3].click(); return 1;")
        cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
        flex = cdp.jsjson("""
          const c = document.querySelector('#view-arch .opcard.is-flex');
          return { flex: !!c, wempty: !!(c && c.querySelector('.wempty')) };
        """)
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 6)
        ok = (d.get("found") and d["hasSet"] and "长息套" in d["text"] and d["pending"] == 0
              and d["slots"] == 0 and flex["flex"] and flex["wempty"])
        return ok, "梨诺装备块=「%s」、待补空块=%d；补位卡武器待补=%s" % (
            d.get("text", "")[:34], d.get("pending"), flex["wempty"])
    do("P0-34", "配队页装备为空时用套装简写兜底", p0_34)

    def p0_35():
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        g = gi = w = wi = sets = 0
        miss = []

        def walk(ops):
            nonlocal g, gi, w, wi, sets
            for op in ops:
                for piece in op.get("equipment") or []:
                    if piece.get("kind") == "set":
                        sets += 1
                        continue
                    g += 1
                    ok = piece.get("icon") and piece.get("iconLocal") and \
                        os.path.exists(os.path.join(ROOT, piece["iconLocal"]))
                    gi += 1 if ok else 0
                    if not ok:
                        miss.append(piece.get("name"))
                for b in ("signature", "battlepass", "transition", "other"):
                    for wp in (op.get("weapons") or {}).get(b, []):
                        w += 1
                        ok = wp.get("icon") and wp.get("iconLocal") and \
                            os.path.exists(os.path.join(ROOT, wp["iconLocal"]))
                        wi += 1 if ok else 0
                        if not ok:
                            miss.append(wp.get("name"))
                walk(op.get("alternatives") or [])

        for a in data["archetypes"]:
            walk(a["mainComp"]["ops"])
            for sub in a["subComps"]:
                walk(sub["ops"])
        total, have = g + w, gi + wi
        ok = total > 0 and have == total
        return ok, "装备部件 %d/%d、武器 %d/%d 有本地图标（合计 %.1f%%）；套装指令 %d 条不计%s" % (
            gi, g, wi, w, 100.0 * have / total, sets,
            "" if not miss else "；缺 " + ",".join(miss[:3]))
    do("P0-35", "装备/武器图标 100% 落地本地", p0_35)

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
                   link: m.querySelectorAll('a[href]').length };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        ok = (d.get("found") and d.get("tags") == ["BUTTON"] and d.get("open")
              and "敏捷提升" in d["text"] and "物理伤害提升" in d["text"] and "残暴" in d["text"]
              and "供能高地" in d.get("locs", []) and d.get("link") == 0)
        return ok, "武器整块按钮=%s；点「显赫声名」→ 敏捷提升/物理伤害提升/残暴｜地点=%s" % (
            "/".join(d.get("tags") or []), "/".join(d.get("locs") or []))
    do("P0-39", "配队页点武器整块弹出属性+地点（不弹地图）", p0_39)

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
          const cards = [...document.querySelectorAll('#view-arch .opcard')];
          const sets = cards.filter(c => c.querySelector('.gearset'));
          return { sets: sets.length,
                   boxesInSetCards: sets.reduce((n, c) => n + c.querySelectorAll('.gearslot').length, 0),
                   emptySlots: document.querySelectorAll('#view-arch .gearslot.is-empty').length,
                   tags: sets.map(c => (c.querySelector('.gset-tag') || {}).textContent || '') };
        """)
        cdp.js("document.querySelector('.back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = (d["sets"] >= 1 and d["boxesInSetCards"] == 0 and d["emptySlots"] == 0
              and all("套装指令" in t for t in d["tags"]))
        return ok, "套装块 %d 个、块内空框 %d、空槽 %d、标签=%s" % (
            d["sets"], d["boxesInSetCards"], d["emptySlots"], (d["tags"][:1] or [""])[0][:22])
    do("P0-41", "套装指令只渲染 1 个全宽块，无空框", p0_41)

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
        empty = []
        for a in data["archetypes"]:
            for c in [a["mainComp"]] + a["subComps"]:
                for op in c["ops"]:
                    if op.get("kind") == "flex": continue
                    if not (op.get("equipment") or []):
                        empty.append(op["name"])
                    for alt in op.get("alternatives") or []:
                        if not (alt.get("equipment") or []):
                            empty.append(alt["name"])
        d = cdp.jsjson("""
          const unknown = (document.body.textContent.match(/未知|未收录/g) || []).length;
          return { unknown };
        """)
        ok = (not empty and d["unknown"] == 0)
        return ok, "配队 ops 装备为空 %d 个（%s）；页面 未知/未收录 = %d" % (
            len(set(empty)), ",".join(sorted(set(empty))[:4]) or "无", d["unknown"])
    do("P0-43", "配队页空装备已用已知套装补齐", p0_43)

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
        cdp.js("document.getElementById('open-chars').click(); return 1;")
        ok = cdp.wait_for("!document.getElementById('view-chars').hidden && getComputedStyle(document.getElementById('view-chars')).opacity === '1'", 8)
        d = cdp.jsjson("""
          const v = document.getElementById('view-chars');
          const cards = [...v.querySelectorAll('.charcard')];
          const xs = [...new Set(cards.map(c => Math.round(c.getBoundingClientRect().left)))];
          const heads = cards.map(c => c.querySelector('.char-head'));
          return { n: cards.length, cols: xs.length,
                   h2: (v.querySelector('.arch-title h2') || {}).textContent || '',
                   en: (v.querySelector('.arch-en') || {}).textContent || '',
                   chips: [...v.querySelectorAll('.chip')].map(b => b.textContent.trim()),
                   collapsed: heads.every(h => h.getAttribute('aria-expanded') === 'false'),
                   bodiesHidden: cards.every(c => c.querySelector('.char-body').hidden),
                   hasBack: !!v.querySelector('.back') };
        """)
        ok = (ok and d["n"] == 36 and 3 <= d["cols"] <= 4 and d["h2"] == "全部角色"
              and d["en"] == "ALL OPERATORS" and d["collapsed"] and d["bodiesHidden"] and d["hasBack"]
              and d["chips"] == ["全部", "物理", "自然", "冰", "电", "火", "混伤", "1.7NEW"])
        return ok, "36 卡、桌面 %d 列、默认折叠=%s；锚点=%s" % (
            d["cols"], d["collapsed"], "/".join(d["chips"]))
    do("P0-46", "全部角色页：入口/36 卡默认折叠/8 个锚点", p0_46)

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
        ok = (d["n"] == 24 and d["heads"] == ["角色", "装备", "武器"]
              and mh and "脉冲式轻甲" in mh["eq"] and "唤月" in mh["wn"]
              and ln and "长息" in ln["eq"]
              and m["sw"] > m["cw"] and m["overflow"] <= 1)
        return ok, "24 行/表头=%s；明河 装备含脉冲式轻甲 武器含唤月；梨诺装备=「%s」；390 溢出=%d、表内横滑 %d>%d" % (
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
              and "物理队·主方案" in d.get("comps", []))
        return ok, "米米诺展开：字段 %d 项、武器 %s、配队 %d；缺 %s" % (
            len(d.get("fields") or []), "/".join(d.get("weapons") or []), len(d.get("comps") or []),
            ",".join(miss) or "无")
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
          document.querySelectorAll('#view-chars .charcard').forEach(c => { if (c.hidden) return; });
          const card = [...document.querySelectorAll('#view-chars .charcard')].find(c => c.dataset.name === '米米诺');
          const head = card.querySelector('.char-head');
          if (head.getAttribute('aria-expanded') !== 'true') head.click();
          const btn = [...card.querySelectorAll('.comp-link')].find(b => b.textContent.includes('物理队·主方案'));
          btn.click(); return 1;
        """)
        ok = cdp.wait_for("!document.getElementById('view-arch').hidden && getComputedStyle(document.getElementById('view-arch')).opacity === '1'", 8)
        d = cdp.jsjson("""
          const v = document.getElementById('view-arch');
          return { title: (v.querySelector('.arch-title h2') || {}).textContent || '',
                   comp: (v.querySelector('.comp-name') || {}).textContent || '' };
        """)
        cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
        cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = ok and d["title"] == "物理队" and d["comp"] == "明河物理队"
        return ok, "点「物理队·主方案」→ 流派「%s」/ 主方案「%s」" % (d["title"], d["comp"])
    do("P0-52", "全角色页关联配队可跳转到对应流派", p0_52)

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
                   maps: m.querySelectorAll('a[href]').length };
        """)
        cdp.js("[...document.querySelectorAll('[data-close]')].forEach(b => b.click()); return 1;")
        ok = (d.get("found") and d.get("open")
              and any("力量提升" in r for r in d["rows"]) and any("终结技充能效率提升" in r for r in d["rows"])
              and any("强攻" in r for r in d["rows"])
              and all(x in d["locs"] for x in ("枢纽区", "武陵城", "首墩", "雪松林"))
              and "使用谷地刻写券" in d["hint"] and d["maps"] == 0)
        return ok, "全角色页点「明日之星」→ %s｜地点=%s" % (" / ".join(d["rows"]), "/".join(d["locs"]))
    do("P0-53", "全角色页点武器整块也弹出属性+地点", p0_53)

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
          const want = { '卡契尔': ['昔日精品','破碎君王'], '埃特拉': ['J.E.T.'], '阿列什': ['热熔切割器'] };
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
          const da = [...document.querySelectorAll('#view-chars .charcard')].find(c => c.dataset.name === '大潘');
          const dh = da.querySelector('.char-head');
          if (dh.getAttribute('aria-expanded') !== 'true') dh.click();
          const note = da.querySelector('.wicon-note');
          const none = da.querySelector('.char-weapons .wicon.is-none');
          return { out, daNote: note ? note.textContent.trim() : '', daNone: none ? none.textContent.trim() : '' };
        """)
        with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        by = {c["name"]: c for c in data["characters"]}
        ok = True
        miss = []
        for name, names in (("卡契尔", ["昔日精品", "破碎君王"]), ("埃特拉", ["J.E.T."]), ("阿列什", ["热熔切割器"])):
            r = d["out"].get(name) or {}
            if not (r.get("found") and r.get("weapons") == names and not r.get("wempty")):
                ok = False; miss.append(name)
            cw = {w["name"]: w for w in (by.get(name, {}).get("weapons") or [])}
            for wn in names:
                w = cw.get(wn)
                if not w or not isinstance(w.get("farmLocations"), list):
                    ok = False; miss.append(name + "." + wn)
        # 有公开数据的三把必须有 stats；破碎君王 无数据保持空，但弹窗会给待确认
        for name, wn in (("卡契尔", "昔日精品"), ("埃特拉", "J.E.T."), ("阿列什", "热熔切割器")):
            w = next(x for x in by[name]["weapons"] if x["name"] == wn)
            if not w.get("stats") or not w.get("farmLocations"):
                ok = False; miss.append(name + "." + wn + ".stats")
        ok = ok and d["daNote"] == "图标待补" and d["daNone"] == "榜"
        return ok, "卡契尔=%s｜埃特拉=%s｜阿列什=%s；大潘 图标首字=%s 标注=%s%s" % (
            "/".join((d["out"].get("卡契尔") or {}).get("weapons") or []),
            "/".join((d["out"].get("埃特拉") or {}).get("weapons") or []),
            "/".join((d["out"].get("阿列什") or {}).get("weapons") or []),
            d["daNone"], d["daNote"], "" if not miss else "；异常 " + ",".join(miss))
    do("P0-55", "补齐 3 人武器 + 大潘图标待补标注", p0_55)

    def p0_56():
        tmp = tempfile.mkdtemp(prefix="ef-cc-")
        try:
            shutil.copy(os.path.join(ROOT, "index.html"), tmp)
            shutil.copytree(os.path.join(ROOT, "images"), os.path.join(tmp, "images"))
            shutil.copytree(os.path.join(ROOT, "vendor"), os.path.join(tmp, "vendor"))
            with open(os.path.join(ROOT, "comps.json"), encoding="utf-8") as fh:
                data = json.load(fh)
            data["endfieldCC"] = {"active": True, "season": "测试赛季", "tiers": []}
            with open(os.path.join(tmp, "comps.json"), "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
            proc, url, _ = env.start_server(tmp, "cc")
            try:
                env.open(url)
                d = cdp.jsjson("""
                  return { tags: [...document.querySelectorAll('#cc-block .cc-tag')].map(e => e.textContent),
                           buttons: document.querySelectorAll('#cc-block button').length,
                           cards: document.querySelectorAll('#cc-block .cc-card').length };
                """)
                ok = (d["tags"] == ["进行中 · 测试赛季", "未开启"] and d["buttons"] == 0 and d["cards"] == 2)
                return ok, "active=true 时标签=%s、按钮=%d" % (" / ".join(d["tags"]), d["buttons"])
            finally:
                proc.terminate()
                time.sleep(0.3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            env.open(home)
    do("P0-56", "危机合约：active 开关改 JSON 即可激活", p0_56)

    def p0_57():
        total = 0
        texts = set()
        per = []
        for i in range(6):
            cdp.js("document.querySelectorAll('#grid .card')[%d].click(); return 1;" % i)
            cdp.wait_for("!document.getElementById('view-arch').hidden", 8)
            d = cdp.jsjson("""
              const btns = [...document.querySelectorAll('#view-arch [data-poster]')];
              return { n: btns.length, texts: btns.map(b => b.textContent.trim()),
                       hasModal: !!document.getElementById('poster-modal') };
            """)
            total += d["n"]; texts |= set(d["texts"]); per.append(d["n"])
            if not d["hasModal"]:
                return False, "缺少 #poster-modal"
            cdp.js("document.querySelector('#view-arch .back').click(); return 1;")
            cdp.wait_for("!document.getElementById('view-home').hidden", 8)
        ok = total == 11 and texts == {"生成一图流"}
        return ok, "6 个流派里「生成一图流」按钮 %d 个（每套配队 1 个：%s）；#poster-modal 存在" % (
            total, "+".join(str(x) for x in per))
    do("P0-57", "海报功能确认：每套配队仍保留生成一图流按钮", p0_57)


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
