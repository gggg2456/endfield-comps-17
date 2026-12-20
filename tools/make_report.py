#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 smoke_cdp.py 的实测结果写成验收产物：P0-EXEC.yml + P1-TARGETS.yml。

原则：只抄实测值，没有实测就不写 PASS。运行顺序：

    python tools/verify_data.py
    python tools/smoke_cdp.py
    python tools/make_report.py
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT = os.path.join(ROOT, "verify-out", "smoke-report.json")

# id -> (assert 一句话, expect 可观察结果)
P0 = {
    "P0-01": ("页面骨架与 24 张图标文件都在仓库里", "6 个骨架文件 + 24 张 PNG，缺项为 0"),
    "P0-02": ("comps.json 的 schema、交叉引用、计数全部合法", "verify_data.py 打印 RESULT PASS 且 exit 0"),
    "P0-03": ("每张图标都是 228×282 的有效 PNG", "24/24 张尺寸 228×282 且 >10KB"),
    "P0-04": ("icon/iconLocal 与 file 字段严格对应（raw + 本地双链）", "45/45 一致（含 alternatives）"),
    "P0-05": ("首页渲染出 6 张流派卡，且数据确实来自 comps.json", "6 张、名称正确、data-source=json"),
    "P0-06": ("桌面网格 3 列、gap 20px", "列数=3、gap=20px"),
    "P0-07": ("卡片内边距 20px", "computed padding=20px"),
    "P0-08": ("点首页卡片进入对应流派详情页", "arch 可见、opacity=1、主方案名=明河物理队"),
    "P0-09": ("干员卡片左头像/中 2×2 装备/右武器三段式", "头像 84×84、装备格 4 个、装备图标 40×40、武器组 ≥2"),
    "P0-10": ("点副方案卡原地展开完整配队表", "aria-expanded=true、高度>40px、表格行≥3"),
    "P0-11": ("再次点击收起副方案", "aria-expanded=false、高度=0px"),
    "P0-12": ("详情页可返回流派总览", "home 可见、arch 隐藏、卡片 6 张"),
    "P0-13": ("本地图标全部解码成功（不靠网络）", "naturalWidth>0 的 img 数 == 总数，坏图 0"),
    "P0-14": ("图标加载失败回退为属性色块 + 名字首字", "出现 is-fallback、img 被移除、首字='明'"),
    "P0-15": ("桌面 1440 无横向溢出", "scrollWidth-clientWidth ≤ 1px"),
    "P0-15b": ("手机 390 单列且无横向溢出", "列数=1、溢出 ≤1px"),
    "P0-16": ("入场动画逐张 +60ms 阶梯", "animation-delay=0/0.06/0.12/0.18/0.24/0.3s"),
    "P0-17": ("悬停变柠檬黄边框 + 上移 2px，150ms", "border=rgb(232,255,89)、translateY=-2px、0.15s"),
    "P0-18": ("流派页切换 180ms 淡入淡出", "view transition-duration=0.18s"),
    "P0-19": ("副方案展开 200ms max-height 过渡", "sub-body transition-duration=0.2s"),
    "P0-20": ("prefers-reduced-motion 下动画/过渡全量降级", "matchMedia=true、animation/transition ≤1ms"),
    "P0-21": ("主流程无 console/JS 错误", "error 级事件 = 0"),
    "P0-22": ("file:// 双击直开也能出数据（走内置快照）", "卡片=6、data-ready=1、data-source=snapshot"),
    "P0-23": ("页面无外部依赖（无 CDN / ES module / http 资源）", "外部引用 0 处，仅 data: favicon"),
    "P0-24": ("渲染出来的干员集合与 comps.json 完全一致", "DOM 25 人 == 数据 25 人"),
    "P0-25": ("明河/小刻/米米诺 三人卡片数据完整", "各 4 件 Lv.70、武器分组正确、米米诺带「未经测试 纯猜测」"),
    "P0-26": ("每张干员卡带装备来源，配队下有来源汇总与更新说明", "卡内来源 ≥3 条、汇总行含「装备数据随社区攻略更新补全」"),
    "P0-27": ("过期提示按 lastUpdated 分 14/30 天两级", "0 天隐藏、20 天 is-warn、40 天 is-stale"),
    "P0-28": ("README 写清改数据三步流程", "命中 inline_data.py / comps.json / 刷新 / 三步"),
    "P0-29": ("基质一图流按 5 类武器分组并给刻写券提示", "5 组顺序正确、26 行、单手剑含显赫声名+供能高地、提示含 1/1330→1/24"),
    "P0-30": ("危机合约两张灰卡不可点", "2 张、标签「未开启」、cursor=default、无按钮"),
    "P0-31": ("一图流海报按卡片布局渲染", "PNG 宽 750、高 1000–2600 自适应、data URL >20KB"),
    "P0-32": ("无地点数据时不弹窗", "点击「地点待补」后弹窗仍隐藏"),
    "P0-33": ("有地点数据时弹窗带 Open Endfield Map 外链", "夹具给武器注入地点后弹窗打开、含地名与 https://opendfieldmap.cn/"),
    "P0-34": ("缺数据干员保留卡片框架；规范名武器能直接查地点", "梨诺 4 个空槽 + 补位卡占位 + 显赫声名弹窗给出供能高地"),
    "P0-35": ("装备与武器图标全部落到本地（不靠网络）", "部件与武器 100% 有 icon+iconLocal 且文件存在"),
    "P0-36": ("海报渲染失败时有明确兜底文案", "html2canvas 不可用时弹窗显示「截图生成失败，请直接截屏」"),
    "P0-37": ("file:// 双击直开时海报有确定结果", "要么出图、要么显示兜底文案，不许卡住或静默"),
    "P0-38": ("全页清掉「未收录」字样", "6 个流派 + 所有副方案展开后出现 0 次"),
    "P0-39": ("地点弹窗外链换成 opendfieldmap.cn 并带兜底提示", "href 以 https://opendfieldmap.cn/ 开头、文案含 Open Endfield Map、兜底含森空岛、end.wiki 残留 0"),
    "P0-40": ("基质表武器实例的地点全部绑上", "页面里出现在基质表的武器实例，is-tbd 数 = 0"),
    "P0-41": ("套装指令只渲染一个全宽块", "套装块内 .gearslot 数 = 0、全页 .gearslot.is-empty = 0"),
    "P0-42": ("GitHub Pages 子路径部署不踩根路径", "以 /endfield-comps-17/ 打开：6 卡、data-source=json、图标全载、0 报错"),
    "P0-43": ("装备/武器字段为空时显示待补而不是空白或「未知」", "梨诺装备列「装备待补」灰字、空武器列「武器待补」、未知/未收录=0、空框=0"),
    "P0-44": ("点武器名弹出基质详情（有数据）", "显赫声名 → 基础/附加/技能属性 + 刷取地点全命中"),
    "P0-45": ("无基质数据的武器弹窗明说不编造", "唤月 → 「该武器基质数据待补，不编造」且无地点"),
    "P0-46": ("基质表加提示行且武器名可点", "提示「点武器名查看基质详情」、26 个可点、明日之星弹窗词条与地点正确"),
    "P0-47": ("首页全角色装备武器速查表", "24 行、表头 角色/装备/武器、缺数据列显示待补、390 下横滑不撑破"),
    "P0-48": ("全角色卡展开显示全部档案字段", "米米诺：文案/主能力/副能力/核心机制/优先级/获取/平替/材料/配队/武器齐全"),
    "P0-49": ("1.7 NEW 仅小刻、米米诺", "带 .char-new 的卡片只有小刻与米米诺，洛茜无"),
    "P0-50": ("全角色页不渲染装备/立绘/潜能", "装备类节点=0、装备字样=0、潜能=0、图片数=卡片数"),
    "P0-51": ("全角色页锚点筛选", "全部/物理/混伤/1.7NEW 过滤结果正确"),
    "P0-52": ("关联配队可跳转", "点「物理队·主方案」进入物理队详情、主方案=明河物理队"),
    "P0-53": ("全角色页武器弹窗", "明日之星 → 力量提升/终结技充能效率提升/强攻 + 四地点 + 刻写券提示，无地图链接"),
    "P0-54": ("375px 全角色页可用", "1–2 列、溢出 0、折叠/展开正常"),
    "P0-55": ("补齐卡契尔/埃特拉/阿列什武器并标注大潘图标待补", "三人武器齐全无「武器待补」、有数据武器带 stats/farmLocations；大潘显示「图标待补」+ 首字回退"),
    "P0-56": ("危机合约 active 开关有效", "夹具 active=true 时标签变「进行中 · 测试赛季」、另一张仍「未开启」、仍不可点"),
    "P0-57": ("海报功能保留", "每套配队仍有 1 个「生成一图流」按钮（共 11 个）、#poster-modal 存在"),
}

P1 = {
    "P1-01": ("移动端单列断点生效", "390px 下 1 列", "CDP 量卡片 left 去重值"),
    "P1-02": ("首屏 DCL 在预算内", "<500ms", "navigation timing"),
    "P1-03": ("静态资源总量可控", "<3MB", "index+json+24 图标字节求和"),
    "P1-04": ("键盘可达且焦点环可见", "Tab 后焦点=button.card，outline 2px solid", "CDP dispatchKeyEvent Tab"),
    "P1-05": ("文字对比度达标", "正文≥7:1、次要≥4.5:1", "WCAG 相对亮度公式计算"),
    "P1-06": ("移动端触控目标高度达标", "≥44px", "390px 下卡片 getBoundingClientRect"),
    "P1-07": ("无障碍语义齐全", "aria-expanded/aria-controls/alt/lang 全有", "DOM 属性统计"),
    "P1-08": ("数据缺字段时降级不崩", "6 卡正常、出现「未收录」、无崩溃", "临时目录放删字段副本"),
    "P1-09": ("320px 极窄仍不溢出", "溢出 ≤1px", "CDP 设备模拟"),
    "P1-10": ("展开时页面不跳动", "scrollY 与点击处位置 Δ≤1px", "展开前后 rect 对比"),
}


def q(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

    if not os.path.exists(REPORT):
        print("FAIL 找不到 %s，先跑 tools/smoke_cdp.py" % os.path.relpath(REPORT, ROOT))
        return 1
    with open(REPORT, encoding="utf-8") as fh:
        data = json.load(fh)
    checks = {c["id"]: c for c in data["checks"]}
    s = data["summary"]

    p0_rows = [cid for cid in P0 if cid in checks]
    p1_rows = [cid for cid in P1 if cid in checks]
    missing = [cid for cid in list(P0) + list(P1) if cid not in checks]

    # P0-EXEC 只收 P0 行，summary 必须与自己的行数一致（P1 单独一份）
    passed = sum(1 for cid in p0_rows if checks[cid]["result"] == "PASS")
    failed = sum(1 for cid in p0_rows if checks[cid]["result"] == "FAIL")
    skipped = sum(1 for cid in p0_rows if checks[cid]["result"] == "SKIP")

    all_passed = sum(1 for c in checks.values() if c["result"] == "PASS")
    note = ("终末地 1.7 配队手册 · %s 实测（%s，%.1fs）；本文件 %d 行，全量 %d 项 %d/%d 通过（P1 见 P1-TARGETS.yml）%s" % (
        data["summary"]["when"], data["summary"]["engine"], data["summary"]["elapsed_s"],
        len(p0_rows), len(checks), all_passed, len(checks),
        "" if not missing else "；未出现在报告中的检查：" + ",".join(missing)))

    lines = ["version: 1",
             "summary: { total: %d, passed: %d, failed: %d }" % (len(p0_rows), passed, failed),
             "note: " + q(note + ("；SKIP %d" % skipped if skipped else "")),
             "checks:"]
    for cid in p0_rows:
        c = checks[cid]
        assertion, expect = P0[cid]
        lines += [
            "  - id: %s" % cid,
            '    assert: %s' % q(assertion),
            '    run: %s' % q("python tools/smoke_cdp.py --only " + cid),
            '    expect: %s' % q(expect),
            '    measured: %s' % q("%s — %s" % (c["result"], c["measured"])),
            "    result: %s" % ("pass" if c["result"] == "PASS" else "fail"),
        ]
    with open(os.path.join(ROOT, "P0-EXEC.yml"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")

    p1 = ["version: 1",
          "summary: { total: %d, passed: %d, failed: %d }" % (
              len(p1_rows),
              sum(1 for cid in p1_rows if checks[cid]["result"] == "PASS"),
              sum(1 for cid in p1_rows if checks[cid]["result"] == "FAIL")),
          "note: " + q("P1 量化目标 · 数值来自 verify-out/smoke-report.json（同一轮实测）"),
          "targets:"]
    for cid in p1_rows:
        c = checks[cid]
        name, target, method = P1[cid]
        p1 += [
            "  - id: %s" % cid,
            '    name: %s' % q(name),
            '    target: %s' % q(target),
            '    method: %s' % q(method),
            '    measured: %s' % q(c["measured"]),
            "    result: %s" % ("pass" if c["result"] == "PASS" else "fail"),
        ]
    with open(os.path.join(ROOT, "P1-TARGETS.yml"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(p1) + "\n")

    print("P0-EXEC.yml    rows=%d passed=%d failed=%d" % (len(p0_rows), passed, failed))
    print("P1-TARGETS.yml rows=%d passed=%d" % (
        len(p1_rows), sum(1 for cid in p1_rows if checks[cid]["result"] == "PASS")))
    if missing:
        print("WARN 报告里缺少: " + ",".join(missing))
    return 0 if failed == 0 and not missing else 2


if __name__ == "__main__":
    sys.exit(main())
