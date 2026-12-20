#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 comps.json 内联进 index.html 的 <script id="comps-snapshot"> 块。

为什么要这一步：实测（Edge 159）默认配置下 `file://` 里 fetch 同级 comps.json 会
「Failed to fetch」（加 --allow-file-access-from-files 才能读），双击打开时页面会拿不到
数据。页面仍然先 fetch comps.json（http:// 下永远走真文件），只有读不到时才用这份快照。

改 comps.json 之后重跑本脚本，并跑一次 verify_data.py（它会断言快照与 comps.json 一致）。

用法:
    python tools/inline_data.py            # 内联并写回 index.html
    python tools/inline_data.py --check    # 只检查是否一致（不改文件）
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "index.html")
JSON_PATH = os.path.join(ROOT, "comps.json")
PATTERN = re.compile(
    r'(<script id="comps-snapshot" type="application/json">)(.*?)(</script>)',
    re.S,
)


def payload():
    with open(JSON_PATH, encoding="utf-8") as fh:
        data = json.load(fh)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    # 防止 </script> 截断，同时保持 JSON 合法
    return text.replace("</", "<\\/")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    with open(HTML, encoding="utf-8") as fh:
        html = fh.read()
    m = PATTERN.search(html)
    if not m:
        print("FAIL  index.html 里找不到 comps-snapshot 块")
        return 1

    current = m.group(2).strip()
    want = payload()
    same = current == want

    if args.check:
        if same:
            print("RESULT PASS  快照与 comps.json 一致（%d B）" % len(current))
            return 0
        print("RESULT FAIL  快照已过期（快照 %d B / 期望 %d B），请运行 tools/inline_data.py"
              % (len(current), len(want)))
        return 1

    if same:
        print("SKIP  快照已是最新（%d B）" % len(current))
        return 0

    html = html[:m.start(2)] + want + html[m.end(2):]
    with open(HTML, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html)
    print("OK    已内联 %d B 快照，index.html 现有 %d B" % (len(want), len(html)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
