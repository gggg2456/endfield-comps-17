#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终末地 1.7 配队手册 · 数据与资源静态验收

用法:
    python tools/verify_data.py            # 全量校验
    python tools/verify_data.py --files    # 只校验骨架文件
    python tools/verify_data.py --json     # 额外打印 JSON 结果

退出码: 0 = RESULT PASS, 1 = 有 ERROR
"""
import argparse
import json
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON_DIR = os.path.join(ROOT, "assets", "icons")
REPORT = os.path.join(ROOT, "verify-out", "data-report.json")
EXPECT_ARITY = {"archetypes": 6, "subComps": 5, "unique_icons": 24}
PNG_W, PNG_H = 228, 282
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

errors = []
warns = []
stats = {}


def err(msg):
    errors.append(msg)


def warn(msg):
    warns.append(msg)


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def check_files():
    need = [
        "index.html",
        "comps.json",
        "README.md",
        "tools/verify_data.py",
        "tools/download_icons.py",
        "tools/smoke_cdp.py",
        "tools/inline_data.py",
        "images/characters",
        "images/items",
        "vendor/html2canvas.min.js",
    ]
    for rel in need:
        if not os.path.exists(os.path.join(ROOT, rel)):
            err("缺少文件: " + rel)
    stats["files_checked"] = len(need)


def check_item_icon(entry, tag):
    """装备部件 / 武器条目的图标：icon 是 https 或 null，iconLocal 指向 images/items/"""
    name = entry.get("name") or "?"
    icon = entry.get("icon")
    local = entry.get("iconLocal")
    if icon is not None and not (isinstance(icon, str) and icon.startswith("https://")):
        err(tag + " %s.icon 必须是 https 链接或 null" % name)
    if local is not None:
        if not isinstance(local, str) or not local.startswith("images/items/"):
            err(tag + " %s.iconLocal 必须以 images/items/ 开头" % name)
        elif not os.path.exists(os.path.join(ROOT, local)):
            err("缺少物品图标文件: " + local)
    if icon and local:
        stats["item_icons"] = stats.get("item_icons", 0) + 1


def op_files(ops, where, depth=0):
    """收集并校验一组 ops，返回本组头像文件集合"""
    seen_names = set()
    files = set()
    for i, op in enumerate(ops):
        tag = "%s.ops[%d]" % (where, i)
        if not isinstance(op, dict):
            err(tag + " 不是对象")
            continue
        name = (op.get("name") or "").strip()
        if not name:
            err(tag + " name 为空")
        if name in seen_names:
            err(tag + " 同队重名干员: " + name)
        seen_names.add(name)

        if op.get("kind") == "flex":
            if op.get("file"):
                err(tag + " flex 槽位不应带 file")
            if op.get("avatar") or op.get("avatarLocal"):
                err(tag + " flex 槽位不应带头像")
            stats["flex_slots"] = stats.get("flex_slots", 0) + 1
        else:
            stem = op.get("file") or ""
            if not stem:
                err(tag + " 缺少 file: " + name)
                continue
            if op.get("element") not in ELEMENTS:
                err(tag + " element 非法: %r (%s)" % (op.get("element"), name))
            want_avatar = ICON_BASE + stem + ".png"
            want_local = LOCAL_BASE + stem + ".png"
            if op.get("avatar") != want_avatar:
                err(tag + " avatar 与 file 不一致: %r != %r" % (op.get("avatar"), want_avatar))
            if op.get("avatarLocal") != want_local:
                err(tag + " avatarLocal 与 file 不一致: %r != %r" % (op.get("avatarLocal"), want_local))
            files.add(stem)
            path = os.path.join(ROOT, want_local)
            if not os.path.exists(path):
                err("缺少头像文件: " + want_local)
            else:
                size = os.path.getsize(path)
                dim = png_size(path)
                if size < 10240:
                    err("头像过小(%d B): %s" % (size, want_local))
                if dim != (PNG_W, PNG_H):
                    err("头像尺寸异常 %r: %s" % (dim, want_local))

        for key in ("tag", "note", "weaponNote", "warning", "equipmentSource"):
            v = op.get(key)
            if v is not None and not isinstance(v, str):
                err(tag + " %s 必须是字符串" % key)
        if "farmLocations" in op:
            err(tag + " farmLocations 应挂在武器对象上，不在干员级")
        stats["farm_rows"] = stats.get("farm_rows", 0)

        # 装备：1 条套装指令 / 4 个部件（配队内不允许空）
        eq = op.get("equipment")
        if not isinstance(eq, list):
            err(tag + " equipment 必须是数组")
        else:
            if op.get("kind") != "flex" and len(eq) not in (1, 4):
                err(tag + " equipment 长度应为 1（套装指令）/4（部件），实际 %d（配队页不允许空）" % len(eq))
            for piece in eq:
                if not (isinstance(piece, dict) and (piece.get("name") or "").strip()):
                    err(tag + " equipment 条目缺 name")
                    continue
                if piece.get("kind") not in ("part", "set"):
                    err(tag + " 装备 %s 的 kind 必须是 part/set" % piece["name"])
                if piece.get("kind") == "part" and not isinstance(piece.get("level"), int):
                    err(tag + " 部件 %s 缺 level" % piece["name"])
                check_item_icon(piece, tag)
                stats["gear_pieces"] = stats.get("gear_pieces", 0) + 1

        # 武器：4 个桶，缺就给空数组
        wp = op.get("weapons")
        if not isinstance(wp, dict):
            err(tag + " weapons 必须是对象")
        else:
            if sorted(wp) != sorted(["signature", "battlepass", "transition", "other"]):
                err(tag + " weapons 必须正好 4 个桶（signature/battlepass/transition/other）")
            for bucket in ("signature", "battlepass", "transition", "other"):
                lst = wp.get(bucket)
                if not isinstance(lst, list):
                    err(tag + " weapons.%s 必须是数组" % bucket)
                    continue
                for item in lst:
                    if not (isinstance(item, dict) and (item.get("name") or "").strip()):
                        err(tag + " weapons.%s 条目缺 name" % bucket)
                        continue
                    check_item_icon(item, tag)
                    locs = item.get("farmLocations")
                    if not isinstance(locs, list) or any(
                            not isinstance(x, str) or not x.strip() for x in locs):
                        err(tag + " 武器 %s.farmLocations 必须是字符串数组" % item.get("name"))
                    st = item.get("stats")
                    if st is not None:
                        if not isinstance(st, dict) or not all(
                                isinstance(st.get(k), str) and st.get(k).strip() for k in ("base", "sub", "skill")):
                            err(tag + " 武器 %s.stats 必须含非空 base/sub/skill" % item.get("name"))
                        else:
                            stats["weapon_stats"] = stats.get("weapon_stats", 0) + 1
                    if isinstance(locs, list) and locs:
                        stats["weapon_locs"] = stats.get("weapon_locs", 0) + 1
                    stats["weapons"] = stats.get("weapons", 0) + 1

        alts = op.get("alternatives")
        if alts is not None:
            if depth > 0:
                err(tag + " alternatives 不允许嵌套")
            if not isinstance(alts, list) or not alts:
                err(tag + " alternatives 必须是非空数组")
            else:
                stats["alternatives"] = stats.get("alternatives", 0) + len(alts)
                files |= op_files(alts, tag + ".alternatives", depth + 1)
    return files


def check_comp(comp, where, comp_ids, all_files):
    if not isinstance(comp, dict):
        err(where + " 不是对象")
        return
    cid = comp.get("id") or ""
    if not cid:
        err(where + " 缺少 id")
    elif cid in comp_ids:
        err(where + " comp id 重复: " + cid)
    else:
        comp_ids.add(cid)

    for key in ("name", "tagline", "source"):
        if not (comp.get(key) or "").strip():
            err(where + " 缺少 " + key)

    ops = comp.get("ops")
    if not isinstance(ops, list) or not 3 <= len(ops) <= 5:
        err(where + " ops 数量应为 3–5, 实际 %r" % (len(ops) if isinstance(ops, list) else ops))
        ops = ops if isinstance(ops, list) else []

    notes = comp.get("notes")
    if not isinstance(notes, list) or not notes:
        err(where + " notes 必须是非空数组")
    else:
        for i, n in enumerate(notes):
            if not isinstance(n, str) or not n.strip():
                err("%s.notes[%d] 必须是非空字符串" % (where, i))

    all_files |= op_files(ops, where)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    global ELEMENTS, ICON_BASE, LOCAL_BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", action="store_true", help="只校验骨架文件")
    ap.add_argument("--json", action="store_true", help="打印 JSON 结果")
    args = ap.parse_args()

    if args.files:
        check_files()
        return finish(args)

    data_path = os.path.join(ROOT, "comps.json")
    if not os.path.exists(data_path):
        err("缺少 comps.json")
        return finish(args)
    try:
        with open(data_path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:  # noqa: BLE001
        err("comps.json 解析失败: %s" % exc)
        return finish(args)

    ELEMENTS = data.get("elements") or {}
    ICON_BASE = data.get("iconBase") or ""
    LOCAL_BASE = data.get("iconLocalBase") or ""

    # 内置快照必须与 comps.json 完全一致，否则 file:// 兜底会和真数据漂移
    try:
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        m = re.search(r'<script id="comps-snapshot" type="application/json">(.*?)</script>', html, re.S)
        if not m:
            err("index.html 里找不到 comps-snapshot 块（file:// 兜底缺失）")
        else:
            snapshot = json.loads(m.group(1))
            stats["snapshot_bytes"] = len(m.group(1).strip())
            if snapshot != data:
                err("内置快照与 comps.json 不一致，请运行 tools/inline_data.py")
    except Exception as exc:  # noqa: BLE001
        err("内置快照校验失败: %s" % exc)

    if data.get("version") != "1.7":
        err("version 应为 '1.7', 实际 %r" % data.get("version"))
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", data.get("lastUpdated") or ""):
        err("lastUpdated 缺失或不是 YYYY-MM-DD")
    if "updated" in data:
        warn("存在旧字段 updated，已由 lastUpdated 取代，建议删掉")
    if not ICON_BASE.startswith("https://raw.githubusercontent.com/"):
        err("iconBase 应为 GitHub raw 链接")
    if not LOCAL_BASE.endswith("/"):
        err("iconLocalBase 应以 / 结尾")

    if sorted(ELEMENTS) != sorted(["physical", "heat", "cryo", "electric", "natura"]):
        err("elements 必须正好是 5 类, 实际 %r" % sorted(ELEMENTS))
    for key, meta in ELEMENTS.items():
        if not isinstance(meta, dict):
            err("elements.%s 必须是对象" % key)
            continue
        if not (meta.get("label") or "").strip():
            err("elements.%s 缺少 label" % key)
        if not HEX.match(meta.get("color") or ""):
            err("elements.%s.color 不是 #RRGGBB" % key)

    # 基质刷取一图流：5 个固定分组 + 行字段齐全
    TYPES = ["施术单元", "单手剑", "双手剑", "长柄武器", "手铳"]
    mt = data.get("matrixTable")
    if not isinstance(mt, list) or [g.get("type") for g in mt] != TYPES:
        err("matrixTable 必须是 5 个分组，顺序 %s" % " / ".join(TYPES))
    else:
        for g in mt:
            rows = g.get("rows")
            if not isinstance(rows, list):
                err("matrixTable[%s].rows 必须是数组" % g.get("type"))
                continue
            for r in rows:
                for key in ("name", "base", "sub", "skill"):
                    if not (r.get(key) or "").strip():
                        err("matrixTable[%s] 的行缺少 %s" % (g.get("type"), key))
                locs = r.get("locations")
                if not isinstance(locs, list) or not locs:
                    err("matrixTable[%s].%s 缺少 locations" % (g.get("type"), r.get("name")))
        stats["matrix_rows"] = sum(len(g.get("rows") or []) for g in mt)
        if stats["matrix_rows"] < 1:
            err("matrixTable 没有任何行")

    # 武器地点绑定覆盖率：基质表 + 手工两条，命中就必须有 locations
    import re as _re

    def _norm(x):
        return _re.sub(r"[\s·：:\.。\"'“”‘’「」()（）\[\]【】]", "", x or "").lower()

    want = set()
    for g in data.get("matrixTable") or []:
        for r in g.get("rows") or []:
            want.add(_norm(r.get("name")))
    want |= {_norm("四二式·肃阵"), _norm("联结点")}

    hit = unbound = other = 0
    unbound_names = []
    def _scan(ops):
        nonlocal hit, unbound, other
        for op in ops:
            for b in ("signature", "battlepass", "transition", "other"):
                for wp in (op.get("weapons") or {}).get(b, []):
                    if _norm(wp.get("name")) in want:
                        if wp.get("farmLocations"):
                            hit += 1
                        else:
                            unbound += 1
                            unbound_names.append(wp.get("name"))
                    else:
                        other += 1
            _scan(op.get("alternatives") or [])
    for a in data.get("archetypes") or []:
        _scan(a["mainComp"]["ops"])
        for sub in a.get("subComps") or []:
            _scan(sub["ops"])
    stats["matrix_weapon_instances"] = hit + unbound
    stats["matrix_weapon_bound"] = hit
    if unbound:
        err("基质表命中但没绑地点: %s" % ",".join(sorted(set(unbound_names))))

    # 危机合约：先占位，未开启
    for cc in ("endfieldCC", "arknightsCC"):
        obj = data.get(cc)
        if not isinstance(obj, dict):
            err("%s 必须是对象" % cc)
            continue
        if not isinstance(obj.get("active"), bool):
            err("%s.active 必须是布尔" % cc)
        if not isinstance(obj.get("season"), str):
            err("%s.season 必须是字符串" % cc)
        if not isinstance(obj.get("tiers"), list):
            err("%s.tiers 必须是数组" % cc)

    archetypes = data.get("archetypes")
    if not isinstance(archetypes, list):
        err("archetypes 必须是数组")
        archetypes = []
    if len(archetypes) != EXPECT_ARITY["archetypes"]:
        err("流派数应为 %d, 实际 %d" % (EXPECT_ARITY["archetypes"], len(archetypes)))

    seen_ids, comp_ids, all_files = set(), set(), set()
    subs = 0
    for i, arch in enumerate(archetypes):
        where = "archetypes[%d]" % i
        aid = arch.get("id") or ""
        if not aid:
            err(where + " 缺少 id")
        elif aid in seen_ids:
            err(where + " 流派 id 重复: " + aid)
        seen_ids.add(aid)
        for key in ("name", "nameEn", "tagline"):
            if not (arch.get(key) or "").strip():
                err(where + " 缺少 " + key)
        if arch.get("nameEn") and arch["nameEn"] != arch["nameEn"].upper():
            err(where + " nameEn 应为全大写")
        if "mainComp" not in arch:
            err(where + " 缺少 mainComp")
        else:
            check_comp(arch["mainComp"], where + ".mainComp", comp_ids, all_files)
        sub_list = arch.get("subComps")
        if not isinstance(sub_list, list):
            err(where + " subComps 必须是数组")
            sub_list = []
        for j, sub in enumerate(sub_list):
            subs += 1
            check_comp(sub, "%s.subComps[%d]" % (where, j), comp_ids, all_files)

    if subs != EXPECT_ARITY["subComps"]:
        err("副方案数应为 %d, 实际 %d" % (EXPECT_ARITY["subComps"], subs))
    if len(all_files) != EXPECT_ARITY["unique_icons"]:
        err("不重复干员图标数应为 %d, 实际 %d" % (EXPECT_ARITY["unique_icons"], len(all_files)))

    # ---------- characters（全角色档案） ----------
    chars = data.get("characters")
    EXPECT_CHARS = 36
    if not isinstance(chars, list) or len(chars) != EXPECT_CHARS:
        err("characters 必须是 %d 名干员的数组, 实际 %r" % (EXPECT_CHARS, len(chars) if isinstance(chars, list) else chars))
        chars = chars if isinstance(chars, list) else []
    seen_names, seen_files, seen_icons = set(), set(), set()
    new_names = []
    for i, ch in enumerate(chars):
        w = "characters[%d]" % i
        nm = (ch.get("name") or "").strip()
        if not nm:
            err(w + " 缺 name"); continue
        if nm in seen_names: err(w + " 干员重复: " + nm)
        seen_names.add(nm)
        f = (ch.get("file") or "").strip()
        if not f: err(w + " 缺 file: " + nm)
        elif f in seen_files: err(w + " file 重复: " + f)
        seen_files.add(f)
        if ch.get("element") not in ELEMENTS:
            err(w + " element 非法: %r" % ch.get("element"))
        for key in ("archetype", "rarity", "class", "mainStat", "subStat", "lore",
                    "coreMechanic", "skillPriority", "obtain", "substitute", "keyMaterial"):
            if not (ch.get(key) or "").strip():
                err(w + " %s 缺 %s" % (nm, key))
        if not isinstance(ch.get("tags"), list) or not 2 <= len(ch.get("tags") or []) <= 4:
            err(w + " %s tags 应为 2–4 个" % nm)
        if not isinstance(ch.get("comps"), list):
            err(w + " %s comps 必须是数组" % nm)
        if not isinstance(ch.get("archIds"), list) or not ch.get("archIds"):
            err(w + " %s archIds 必须是非空数组" % nm)
        if ch.get("isNew") is True:
            new_names.append(nm)
        if "equipment" in ch:
            err(w + " %s 全角色页不渲染装备，characters 不应带 equipment" % nm)
        if f:
            local = "images/characters/%s.png" % f
            if not os.path.exists(os.path.join(ROOT, local)):
                err("缺少角色头像: " + local)
        for wp in ch.get("weapons") or []:
            if not (wp.get("name") or "").strip():
                err(w + " %s 武器缺 name" % nm); continue
            if wp.get("bucket") not in ("signature", "battlepass", "transition", "other"):
                err(w + " %s 武器 %s bucket 非法" % (nm, wp.get("name")))
            locs = wp.get("farmLocations")
            if not isinstance(locs, list) or any(not isinstance(x, str) or not x.strip() for x in locs):
                err(w + " %s 武器 %s farmLocations 必须是字符串数组" % (nm, wp.get("name")))
            st = wp.get("stats")
            if st is not None and not (isinstance(st, dict) and all(
                    isinstance(st.get(k), str) and st.get(k).strip() for k in ("base", "sub", "skill"))):
                err(w + " %s 武器 %s stats 非法" % (nm, wp.get("name")))
            check_item_icon(wp, w)
            seen_icons.add(wp.get("name"))
    if sorted(new_names) != sorted(["小刻", "米米诺"]):
        err("isNew=true 只能是小刻/米米诺, 实际 %r" % new_names)
    if "洛茜" in seen_names:
        luo = next(c for c in chars if c.get("name") == "洛茜")
        if luo.get("isNew") is not False:
            err("洛茜 isNew 必须为 false")
    for must in ("小刻", "米米诺", "洛茜", "洁尔佩塔", "管理员", "陈千语", "明河", "诀", "狼卫", "提弗洛斯",
                 "莱万汀", "卡缪", "汤汤", "梨诺", "伊冯", "噗切娜", "萤石", "别礼", "祀", "庄方宜", "佩丽卡",
                 "秋栗", "安塔尔", "昼雪", "余烬", "骏卫", "黎风", "弭弗", "赛希", "艾维文娜", "大潘", "卡契尔",
                 "弧光", "埃特拉", "阿列什", "艾尔黛拉"):
        if must not in seen_names:
            err("characters 缺少干员: " + must)
    stats["characters"] = len(chars)

    stats.update({
        "archetypes": len(archetypes),
        "main_comps": len(archetypes),
        "sub_comps": subs,
        "comp_ids": len(comp_ids),
        "unique_icons": len(all_files),
        "elements": len(ELEMENTS),
        "errors": len(errors),
        "warns": len(warns),
        "unique_icon_files": sorted(all_files),
    })
    return finish(args)


def finish(args):
    stats["errors"] = len(errors)
    stats["warns"] = len(warns)
    ok = not errors
    stats["result"] = "PASS" if ok else "FAIL"
    for msg in errors:
        print("  ERROR  " + msg)
    for msg in warns:
        print("  WARN   " + msg)
    print("RESULT %s · %d errors / %d warns · archetypes=%s subComps=%s uniqueIcons=%s" % (
        stats["result"], len(errors), len(warns),
        stats.get("archetypes", "-"), stats.get("sub_comps", "-"), stats.get("unique_icons", "-")))
    try:
        os.makedirs(os.path.dirname(REPORT), exist_ok=True)
        with open(REPORT, "w", encoding="utf-8") as fh:
            json.dump({"result": stats["result"], "stats": stats,
                       "errors": errors, "warns": warns}, fh, ensure_ascii=False, indent=2)
    except OSError as exc:
        print("  WARN  报告写入失败: %s" % exc)
    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
