#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终末地 1.7 配队手册 · 数据与资源静态验收（单源数据结构）

结构（2026-12-20 起）：
  characters[]  全站唯一干员来源（含装备/装备来源/武器名字桶）
  weapons{}     全站唯一武器定义（图标 / stats / farmLocations / iconNote）
  archetypes[].mainComp/subComps.ops  只放引用 {ref, alternatives?} 或 {kind:"flex", name}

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
REPORT = os.path.join(ROOT, "verify-out", "data-report.json")
EXPECT = {"archetypes": 6, "sub_comps": 19, "characters": 36, "unique_icons": 36}
PNG_W, PNG_H = 228, 282
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
BUCKETS = ("signature", "battlepass", "transition", "other")
DUAL_VARIANTS = {"明河", "洁尔佩塔", "米米诺", "小刻", "洛茜", "别礼", "汤汤", "祀", "提弗洛斯"}

errors = []
warns = []
stats = {}

ELEMENTS = {}
ICON_BASE = ""
LOCAL_BASE = ""
CHAR_FILES = set()
ITEM_FILES = set()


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


def list_pngs(rel):
    d = os.path.join(ROOT, rel)
    if not os.path.isdir(d):
        return set()
    return {f for f in os.listdir(d) if f.lower().endswith(".png")}


def check_files():
    need = [
        "index.html", "comps.json", "README.md",
        "tools/verify_data.py", "tools/download_icons.py", "tools/fetch_item_icons.py",
        "tools/inline_data.py", "tools/smoke_cdp.py", "tools/make_icon.py",
        "images/characters", "images/items", "vendor/html2canvas.min.js",
        ".github/workflows/build-exe.yml",
    ]
    for rel in need:
        if not os.path.exists(os.path.join(ROOT, rel)):
            err("缺少文件: " + rel)
    stats["files_checked"] = len(need)


def check_gear_piece(piece, tag):
    if not (isinstance(piece, dict) and (piece.get("name") or "").strip()):
        err(tag + " equipment 条目缺 name")
        return
    if piece.get("kind") not in ("part", "set"):
        err(tag + " 装备 %s 的 kind 必须是 part/set" % piece["name"])
    if piece.get("kind") == "part" and not isinstance(piece.get("level"), int):
        err(tag + " 部件 %s 缺 level" % piece["name"])
    icon = piece.get("icon")
    local = piece.get("iconLocal")
    if icon is not None and not (isinstance(icon, str) and icon.startswith("https://")):
        err(tag + " %s.icon 必须是 https 链接或 null" % piece["name"])
    if local is not None:
        if not (isinstance(local, str) and local.startswith("images/items/")):
            err(tag + " %s.iconLocal 必须以 images/items/ 开头" % piece["name"])
        elif os.path.basename(local) == "item_placeholder.png":
            err(tag + " %s 仍在使用占位图" % piece["name"])
        elif os.path.basename(local) not in ITEM_FILES:
            err("缺少物品图标文件（大小写精确）: " + local)
        else:
            _pth = os.path.join(ROOT, local)
            if png_size(_pth) != (128, 128):
                err("物品图标不是 128×128: " + local)
    if icon and local:
        stats["item_icons"] = stats.get("item_icons", 0) + 1
    stats["gear_pieces"] = stats.get("gear_pieces", 0) + 1


def check_weapons_map(data):
    wm = data.get("weapons")
    if not isinstance(wm, dict) or not wm:
        err("weapons 必须是非空对象（全站唯一武器定义）")
        return {}
    for key, w in wm.items():
        tag = "weapons[%s]" % key
        if not isinstance(w, dict):
            err(tag + " 必须是对象"); continue
        if (w.get("name") or "") != key:
            err(tag + " name 必须与键一致")
        icon = w.get("icon")
        local = w.get("iconLocal")
        if icon is not None and not (isinstance(icon, str) and icon.startswith("https://")):
            err(tag + ".icon 必须是 https 链接或 null")
        if local is not None:
            if not (isinstance(local, str) and local.startswith("images/items/")):
                err(tag + ".iconLocal 必须以 images/items/ 开头")
            elif os.path.basename(local) == "item_placeholder.png":
                err(tag + " 仍在使用占位图")
            elif os.path.basename(local) not in ITEM_FILES:
                err("缺少物品图标文件（大小写精确）: " + local)
            elif png_size(os.path.join(ROOT, local)) != (128, 128):
                err(tag + " 图标不是 128×128")
        st = w.get("stats")
        if st is not None:
            if not isinstance(st, dict) or not all(
                    isinstance(st.get(k), str) and st.get(k).strip() for k in ("base", "sub", "skill")):
                err(tag + ".stats 必须含非空 base/sub/skill")
            else:
                stats["weapon_stats"] = stats.get("weapon_stats", 0) + 1
        locs = w.get("farmLocations")
        if not isinstance(locs, list) or any(not isinstance(x, str) or not x.strip() for x in locs):
            err(tag + ".farmLocations 必须是字符串数组（可为空）")
        elif locs:
            stats["weapon_locs"] = stats.get("weapon_locs", 0) + 1
        note = w.get("iconNote")
        if note is not None and not isinstance(note, str):
            err(tag + ".iconNote 必须是字符串")
    stats["weapons"] = len(wm)
    return wm


def check_characters(data, weapons):
    chars = data.get("characters")
    if not isinstance(chars, list) or len(chars) != EXPECT["characters"]:
        err("characters 必须是 %d 名干员的数组, 实际 %r" % (
            EXPECT["characters"], len(chars) if isinstance(chars, list) else chars))
        chars = chars if isinstance(chars, list) else []
    seen_names, seen_files = set(), set()
    new_names = []
    ref_names = set()
    for a in data.get("archetypes") or []:
        for c in [a.get("mainComp") or {}] + list(a.get("subComps") or []):
            for op in (c.get("ops") or []):
                if isinstance(op, dict) and op.get("kind") != "flex":
                    if op.get("ref"): ref_names.add(op["ref"])

    for i, ch in enumerate(chars):
        w = "characters[%d]" % i
        nm = (ch.get("name") or "").strip()
        if not nm:
            err(w + " 缺 name"); continue
        if nm in seen_names:
            err(w + " 干员重复: " + nm)
        seen_names.add(nm)
        f = (ch.get("file") or "").strip()
        if not f:
            err(w + " 缺 file: " + nm)
        elif f in seen_files:
            err(w + " file 重复: " + f)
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
        # 头像双链与本地文件（大小写精确）
        if f:
            if ch.get("avatar") != ICON_BASE + f + ".png":
                err(w + " %s avatar 与 file 不一致" % nm)
            if ch.get("avatarLocal") != LOCAL_BASE + f + ".png":
                err(w + " %s avatarLocal 与 file 不一致" % nm)
            if f + ".png" not in CHAR_FILES:
                err("缺少角色头像（大小写精确）: images/characters/%s.png" % f)
            else:
                pth = os.path.join(ROOT, LOCAL_BASE + f + ".png")
                size = os.path.getsize(pth)
                dim = png_size(pth)
                if size < 10240:
                    err("头像过小(%d B): %s" % (size, f))
                if dim != (PNG_W, PNG_H):
                    err("头像尺寸异常 %r: %s" % (dim, f))
        # 装备（唯一来源）
        eq = ch.get("equipment")
        if not isinstance(eq, list):
            err(w + " %s equipment 必须是数组" % nm)
            eq = []
        if any(p.get("kind") == "set" for p in eq):
            err(w + " %s 仍有 kind:set 套装指令" % nm)
        if len(eq) not in (0, 4):
            err(w + " %s equipment 长度应为 0/4，实际 %d" % (nm, len(eq)))
        if nm in ref_names and not eq:
            err(w + " %s 在配队里出现，但 equipment 为空" % nm)
        if eq and not (ch.get("equipmentSource") or "").strip():
            err(w + " %s 有装备但缺 equipmentSource" % nm)
        for piece in eq:
            check_gear_piece(piece, w + " " + nm)
            if piece.get("name") in weapons:
                err(w + " %s 装备槽混入武器名: %s" % (nm, piece.get("name")))
            if piece.get("name") == "通用散件":
                err(w + " %s 出现假名「通用散件」" % nm)
        # equipmentVariants：每套 4 个 part；双方案干员至少 2 套
        ev = ch.get("equipmentVariants")
        if eq:
            if not isinstance(ev, list) or not ev:
                err(w + " %s 缺少 equipmentVariants（单方案也要转单元素数组）" % nm)
            else:
                defs = 0
                for vi, var in enumerate(ev):
                    if not isinstance(var, dict) or not (var.get("label") or "").strip():
                        err(w + " %s variants[%d] 缺 label" % (nm, vi)); continue
                    if not isinstance(var.get("isDefault"), bool):
                        err(w + " %s variants[%d].isDefault 必须布尔" % (nm, vi))
                    if var.get("isDefault"): defs += 1
                    items = var.get("items")
                    if not isinstance(items, list) or len(items) != 4 or any(x.get("kind") != "part" for x in items):
                        err(w + " %s variants[%d] 必须正好 4 个 part" % (nm, vi)); continue
                    for piece in items:
                        check_gear_piece(piece, w + " " + nm + " variant")
                        if piece.get("name") in weapons:
                            err(w + " %s variants[%d] 装备槽混入武器名: %s" % (nm, vi, piece.get("name")))
                        if piece.get("name") == "通用散件":
                            err(w + " %s variants[%d] 出现假名「通用散件」" % (nm, vi))
                if defs != 1:
                    err(w + " %s variants 必须正好 1 个 isDefault" % nm)
                if nm in DUAL_VARIANTS and len(ev) < 2:
                    err(w + " %s 必补多方案，实际 only %d 套" % (nm, len(ev)))
                if nm not in DUAL_VARIANTS and len(ev) != 1:
                    err(w + " %s 单方案应只有 1 套，实际 %d 套" % (nm, len(ev)))
        # 武器桶：只放武器名，且必须在 weapons{} 中定义
        wp = ch.get("weapons")
        if not isinstance(wp, dict) or sorted(wp) != sorted(BUCKETS):
            err(w + " %s weapons 必须正好 4 个桶（signature/battlepass/transition/other）" % nm)
            continue
        for b in BUCKETS:
            lst = wp.get(b)
            if not isinstance(lst, list):
                err(w + " %s weapons.%s 必须是数组" % (nm, b)); continue
            for item in lst:
                if not isinstance(item, str):
                    err(w + " %s weapons.%s 只能放武器名（对象定义在 weapons{} 里）" % (nm, b))
                elif item not in weapons:
                    err(w + " %s weapons.%s 引用了未定义的武器: %r" % (nm, b, item))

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
    stats["unique_icons"] = len(seen_files)
    return chars, seen_names


def check_multi_verify(obj, tag, field="verification"):
    v = obj.get(field) if isinstance(obj, dict) else None
    if not isinstance(v, dict):
        err(tag + " 缺少 %s（多方核验记录，未通过不得上项目）" % field); return
    if v.get("status") != "verified" or v.get("confirmed") is not True:
        err(tag + " 未通过多方核验（status=verified 且 confirmed=true 才可上项目）")
    srcs = v.get("sources")
    uniq = set()
    if isinstance(srcs, list):
        uniq = {x.strip() for x in srcs if isinstance(x, str) and x.strip()}
    if len(uniq) < 2:
        err(tag + " 多方核验来源不足：至少需要 2 个独立来源，实际 %r" % sorted(uniq))
    if not (v.get("checkedAt") or "").strip():
        err(tag + " 多方核验缺少 checkedAt")


def check_multi_verification(data):
    for a in data.get("archetypes") or []:
        if not isinstance(a, dict):
            continue
        mc = a.get("mainComp")
        if isinstance(mc, dict):
            check_multi_verify(mc, "archetypes[%s].mainComp" % a.get("id"))
        for sc in a.get("subComps") or []:
            if isinstance(sc, dict):
                check_multi_verify(sc, "archetypes[%s].subComps[%s]" % (a.get("id"), sc.get("id")))
    for c in data.get("characters") or []:
        if not isinstance(c, dict):
            continue
        has_eq = bool(c.get("equipment")) or any(bool(v.get("items")) for v in (c.get("equipmentVariants") or []) if isinstance(v, dict))
        if has_eq:
            check_multi_verify(c, "characters[%s]" % c.get("name"), "equipmentVerification")
    for name, w in (data.get("weapons") or {}).items():
        if isinstance(w, dict):
            check_multi_verify(w, "weapons[%s]" % name)


def check_comp(comp, where, comp_ids, char_names):
    if not isinstance(comp, dict):
        err(where + " 不是对象"); return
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
    seen = set()
    for i, op in enumerate(ops):
        tag = "%s.ops[%d]" % (where, i)
        if not isinstance(op, dict):
            err(tag + " 必须是对象"); continue
        for forbidden in ("equipment", "weapons", "avatar", "avatarLocal", "element", "icon", "iconLocal", "file"):
            if forbidden in op:
                err(tag + " 只能放引用，不应内嵌 " + forbidden)
        if op.get("kind") == "flex":
            if not (op.get("name") or "").strip():
                err(tag + " flex 槽位缺 name")
            if op.get("ref") or op.get("alternatives"):
                err(tag + " flex 槽位不应带 ref/alternatives")
            key = "flex:" + op.get("name", "")
        else:
            ref = op.get("ref")
            if not isinstance(ref, str) or not ref.strip():
                err(tag + " 缺少 ref（配队只放干员引用）"); continue
            if ref not in char_names:
                err(tag + " ref 未在 characters 中定义: " + ref)
            key = ref
            alts = op.get("alternatives")
            if alts is not None:
                if not isinstance(alts, list) or not alts:
                    err(tag + " alternatives 必须是非空数组")
                else:
                    for alt in alts:
                        if not isinstance(alt, str):
                            err(tag + " alternatives 只能放干员名")
                        elif alt not in char_names:
                            err(tag + " alternative 未在 characters 中定义: " + alt)
        if key in seen:
            err(tag + " 同队重复干员引用: " + key)
        seen.add(key)
    notes = comp.get("notes")
    if not isinstance(notes, list) or not notes:
        err(where + " notes 必须是非空数组")
    else:
        for i, n in enumerate(notes):
            if not isinstance(n, str) or not n.strip():
                err("%s.notes[%d] 必须是非空字符串" % (where, i))


def main():
    global ELEMENTS, ICON_BASE, LOCAL_BASE, CHAR_FILES, ITEM_FILES
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", action="store_true", help="只校验骨架文件")
    ap.add_argument("--json", action="store_true", help="打印 JSON 结果")
    args = ap.parse_args()

    if args.files:
        check_files()
        return finish(args)

    CHAR_FILES = list_pngs("images/characters")
    ITEM_FILES = list_pngs("images/items")

    data_path = os.path.join(ROOT, "comps.json")
    if not os.path.exists(data_path):
        err("缺少 comps.json"); return finish(args)
    try:
        with open(data_path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:  # noqa: BLE001
        err("comps.json 解析失败: %s" % exc); return finish(args)

    check_multi_verification(data)

    ELEMENTS = data.get("elements") or {}
    ICON_BASE = data.get("iconBase") or ""
    LOCAL_BASE = data.get("iconLocalBase") or ""

    if data.get("version") != "1.7":
        err("version 应为 '1.7', 实际 %r" % data.get("version"))
    if not DATE.match(data.get("lastUpdated") or ""):
        err("lastUpdated 缺失或不是 YYYY-MM-DD")
    if "updated" in data:
        warn("存在旧字段 updated，已由 lastUpdated 取代")
    if "matrixTable" in data or "matrixMeta" in data:
        err("matrixTable/matrixMeta 已废弃：武器属性/地点统一放 weapons{}")
    if not ICON_BASE.startswith("https://raw.githubusercontent.com/"):
        err("iconBase 应为 GitHub raw 链接")
    if LOCAL_BASE != "images/characters/":
        err("iconLocalBase 应为 images/characters/")
    if sorted(ELEMENTS) != sorted(["physical", "heat", "cryo", "electric", "natura"]):
        err("elements 必须正好是 5 类, 实际 %r" % sorted(ELEMENTS))
    for key, meta in ELEMENTS.items():
        if not isinstance(meta, dict) or not (meta.get("label") or "").strip():
            err("elements.%s 缺少 label" % key)
        elif not HEX.match(meta.get("color") or ""):
            err("elements.%s.color 不是 #RRGGBB" % key)

    # 更新记录：只保留最新一条
    cl = data.get("changelog")
    if not isinstance(cl, list) or not cl:
        err("changelog 必须是非空数组（新的在前，页面只展示最新 1 条）")
    else:
        for i, item in enumerate(cl):
            if not isinstance(item, dict) or not DATE.match(item.get("date") or "") or not (item.get("text") or "").strip():
                err("changelog[%d] 必须含 date(YYYY-MM-DD) 与非空 text" % i)
    stats["changelog"] = len(cl) if isinstance(cl, list) else 0

    # 快照必须与 comps.json 深度相等
    try:
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        m = re.search(r'<script id="comps-snapshot" type="application/json">(.*?)</script>', html, re.S)
        if not m:
            err("index.html 里找不到 comps-snapshot 块")
        else:
            snapshot = json.loads(m.group(1))
            stats["snapshot_bytes"] = len(m.group(1).strip())
            if snapshot != data:
                err("内置快照与 comps.json 不一致，请运行 tools/inline_data.py")
    except Exception as exc:  # noqa: BLE001
        err("内置快照校验失败: %s" % exc)

    weapons = check_weapons_map(data)
    chars, char_names = check_characters(data, weapons)

    archetypes = data.get("archetypes")
    if not isinstance(archetypes, list):
        err("archetypes 必须是数组"); archetypes = []
    if len(archetypes) != EXPECT["archetypes"]:
        err("流派数应为 %d, 实际 %d" % (EXPECT["archetypes"], len(archetypes)))

    seen_ids, comp_ids = set(), set()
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
            check_comp(arch["mainComp"], where + ".mainComp", comp_ids, char_names)
        sub_list = arch.get("subComps")
        if not isinstance(sub_list, list):
            err(where + " subComps 必须是数组"); sub_list = []
        for j, sub in enumerate(sub_list):
            subs += 1
            check_comp(sub, "%s.subComps[%d]" % (where, j), comp_ids, char_names)

    if subs != EXPECT["sub_comps"]:
        err("副方案数应为 %d, 实际 %d" % (EXPECT["sub_comps"], subs))
    if len(char_names) != EXPECT["unique_icons"]:
        err("角色数应为 %d, 实际 %d" % (EXPECT["unique_icons"], len(char_names)))

    for cc in ("endfieldCC", "arknightsCC"):
        obj = data.get(cc)
        if not isinstance(obj, dict):
            err("%s 必须是对象" % cc); continue
        if not isinstance(obj.get("active"), bool):
            err("%s.active 必须是布尔" % cc)
        if not isinstance(obj.get("season"), str):
            err("%s.season 必须是字符串" % cc)
        if not isinstance(obj.get("tiers"), list):
            err("%s.tiers 必须是数组" % cc)
        if not isinstance(obj.get("pvUrl"), str):
            err("%s.pvUrl 必须是字符串（可为空，页面走搜索兜底）" % cc)

    bp_path = os.path.join(ROOT, "blueprints.json")
    bp_count = 0
    if os.path.exists(bp_path):
        try:
            bps = json.load(open(bp_path, encoding="utf-8"))
        except Exception as exc:
            err("blueprints.json 解析失败: %s" % exc); bps = []
        if not isinstance(bps, list):
            err("blueprints.json 必须是数组"); bps = []
        allowed_up = {"魔法ZC目录", "流星飞", "萧然Q", "金乌___", "Bio-Hazard", "夏后曦和"}
        seen_bv = set()
        for i, b in enumerate(bps):
            where = "blueprints[%d]" % i
            if not isinstance(b, dict):
                err(where + " 必须是对象"); continue
            for k in ("up", "title", "bvId", "videoUrl", "map", "region", "output", "blueprintCodes", "notes", "sourceDate", "items"):
                if k not in b:
                    err(where + " 缺少字段 " + k)
            if b.get("up") not in allowed_up:
                err(where + " UP 不在指定三位内: %s" % b.get("up"))
            bv = str(b.get("bvId") or "")
            if not re.fullmatch(r"BV[0-9A-Za-z]{10}", bv):
                err(where + " bvId 非法")
            if b.get("videoUrl") != "https://www.bilibili.com/video/" + bv:
                err(where + " videoUrl 与 bvId 不一致")
            uniq = bv + "|" + str(b.get("map") or "") + "|" + str(b.get("region") or "") + "|" + str(b.get("label") or "") + "|" + ",".join(str(x) for x in (b.get("blueprintCodes") or []))
            if uniq in seen_bv:
                err(where + " 同视频同地图/地区/码条目重复: " + uniq)
            seen_bv.add(uniq)
            codes = b.get("blueprintCodes")
            if not isinstance(codes, list):
                err(where + " blueprintCodes 必须是数组"); codes = []
            for c in codes:
                if not isinstance(c, str) or not re.fullmatch(r"EF01[0-9A-Za-z]{15,17}", c):
                    err(where + " 蓝图码格式非法: %r" % (c,))
            items = b.get("items")
            if not isinstance(items, list):
                err(where + " items 必须是数组"); items = []
            for it in items:
                if not isinstance(it, dict) or not it.get("label") or not it.get("code"):
                    err(where + " items 条目需含 label/code")
                elif it.get("code") not in codes:
                    err(where + " items 蓝图码不在 blueprintCodes 中: %s" % it.get("code"))
            if len(items) != len(codes):
                err(where + " items 数量与 blueprintCodes 不一致")
            notes = str(b.get("notes") or "")
            if not codes and "码在简介/评论区" not in notes:
                err(where + " 无蓝图码时必须标注「码在简介/评论区」")
            if not DATE.match(str(b.get("sourceDate") or "")):
                err(where + " sourceDate 必须为 YYYY-MM-DD")
        bp_count = len(bps)
    try:
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        import re as _re
        m = _re.search(r"window\.__BUILD_STATIC__ = (\{.*?\});</script>", html, _re.S)
        if m:
            sb = json.loads(m.group(1))
            wiki = sb.get("wiki") or []
            stats["wiki"] = len(wiki)
            if wiki and len(wiki) != 35:
                err("技能 Wiki 干员数应为 35, 实际 %d" % len(wiki))
            if not wiki:
                err("build-static 缺少技能 Wiki 数据（应为 35 名干员）")
    except Exception as exc:
        err("build-static 解析失败: %s" % exc)
    stats.update({
        "blueprints": bp_count,
        "archetypes": len(archetypes),
        "main_comps": len(archetypes),
        "sub_comps": subs,
        "comp_ids": len(comp_ids),
        "characters": len(chars),
        "weapons": len(weapons),
        "unique_icons": len(char_names),
        "errors": len(errors),
        "warns": len(warns),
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
    print("RESULT %s · %d errors / %d warns · characters=%s weapons=%s subComps=%s" % (
        stats["result"], len(errors), len(warns),
        stats.get("characters", "-"), stats.get("weapons", "-"), stats.get("sub_comps", "-")))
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
