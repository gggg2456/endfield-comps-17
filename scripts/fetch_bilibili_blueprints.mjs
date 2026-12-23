#!/usr/bin/env node
// 抓取指定三位 B 站 UP 的终末地 1.7 蓝图（公开接口、低频、失败保留已有结果）
// 用法: node scripts/fetch_bilibili_blueprints.mjs [--sleep 900] [--limit 10]
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(ROOT, "blueprints.json");
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const args = process.argv.slice(2);
const argVal = (name, d) => { const i = args.indexOf(name); return i >= 0 && args[i + 1] ? Number(args[i + 1]) : d; };
const LIMIT = argVal("--limit", 10);
const SLEEP = argVal("--sleep", 900);
const CODE_RE = /EF(?:O01|01)[0-9A-Za-z]{15,17}/g;
const UPS = [
  { up: "魔法ZC目录", aliases: ["魔法ZC目录", "魔法Zc目录", "魔法Zc", "Zc目录"], query: "终末地 蓝图 魔法ZC目录",
    confirmed: [
      { bv: "BV1WVzWBuEoF", region: "四号谷地 / 武陵", output: "胶囊 / 装备原件 / 电池 / 植物自循环 / 幸运萝卜位置" },
      { bv: "BV1sfzxBjEhJ", region: "武陵", output: "息壤 / 金装备原件 / 芽针针剂 / 武陵电池" },
    ] },
  { up: "流星飞", aliases: ["MR流星飞", "流星飞"], query: "终末地 蓝图 流星飞",
    confirmed: [
      { bv: "BV1j1yBzwE8z", region: "北部禁区 / 水坝", output: "重建禁区一 / 二 / 三阶段 / 息壤小模块" },
      { bv: "BV12xy6zXEuN", region: "北部禁区 / 水坝（亚服）", output: "水坝一 / 二 / 三阶段", note: "BV12xy6zXEuN 为国际服复刻转载（B站UP：夢魘大可汗），简介注明蓝图来源 @MR流星飞 并链接 b23.tv/YkHDvJR → BV1j1yBzwE8z；本条目按用户指定归入流星飞水坝阶段码；源简介前缀写作 EFO01，已按 EF01 规范化" },
    ] },
  { up: "萧然Q", aliases: ["萧然Q", "萧然"], query: "终末地 蓝图 萧然Q",
    confirmed: [
      { bv: "BV1E6yBzvEk1", region: "北部禁区 / 重建禁区 / 应龙关", output: "重建一 / 二 / 三阶段 / 应龙关" },
      { bv: "BV16QCbzGEyR", region: "武陵 / 首墩 / 旧水坝 / 应龙关", output: "武陵毕业基建（模块化自适应）", note: "b23.tv/NVgREgl 指向 BV16QCbzGEyR（B站UP：夏后曦和）；按用户指定归入萧然Q 武陵毕业基建，码来自简介" },
    ] },
];
let requests = 0;
async function req(url, referer) {
  await sleep(SLEEP);
  requests++;
  const res = await fetch(url, { headers: { "User-Agent": UA, "Referer": referer || "https://www.bilibili.com/", "Accept": "application/json, text/plain, */*" } });
  const text = await res.text();
  let data;
  try { data = JSON.parse(text); } catch { throw new Error("HTTP " + res.status + " 非 JSON 响应"); }
  if (data.code !== 0) throw new Error("code=" + data.code + " " + (data.message || ""));
  return data;
}
const strip = (s) => String(s || "").replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").trim();
function codesFrom(text) {
  const out = [];
  for (const raw of String(text || "").match(CODE_RE) || []) {
    const c = raw.replace(/^EFO01/, "EF01");
    if (c.length >= 19 && c.length <= 21 && !out.includes(c)) out.push(c);
  }
  return out;
}
function regionFrom(title, desc) {
  const t = (title + "\n" + desc).toLowerCase();
  if (/重建|水坝|应龙关|北部禁区/.test(t)) return /应龙关/.test(t) ? "北部禁区 / 应龙关" : "北部禁区 / 水坝";
  if (/武陵/.test(t)) return "武陵";
  if (/四号谷地/.test(t)) return "四号谷地";
  return "终末地 1.7";
}
function outputFrom(title) {
  const t = strip(title);
  if (/武陵最终版|毕业基建/.test(t)) return "武陵毕业基建";
  if (/重建/.test(t)) return "重建禁区阶段";
  if (/水坝/.test(t)) return "水坝阶段";
  if (/蓝图/.test(t)) return "基建蓝图";
  return "视频内展示（见简介/评论区）";
}
function pubDate(ts) {
  try { return new Date(Number(ts) * 1000).toLocaleDateString("sv-SE", { timeZone: "Asia/Shanghai" }); } catch { return ""; }
}
async function videoDetail(bv) {
  const j = await req("https://api.bilibili.com/x/web-interface/view?bvid=" + encodeURIComponent(bv));
  const d = j.data || {};
  return { bvId: d.bvid || bv, aid: d.aid, title: d.title || "", desc: d.desc || "", owner: (d.owner && d.owner.name) || "", pubdate: d.pubdate, stat: d.stat || {} };
}
async function videoCodes(v) {
  const descCodes = codesFrom(v.title + "\n" + v.desc);
  let commentCodes = [];
  let commentErr = "";
  try {
    const j = await req("https://api.bilibili.com/x/v2/reply?type=1&oid=" + v.aid + "&sort=2&pn=1&ps=20");
    const replies = (j.data && j.data.replies) || [];
    const texts = [];
    for (const r of replies) {
      texts.push(r.message || "");
      for (const sub of r.replies || []) texts.push(sub.message || "");
    }
    commentCodes = codesFrom(texts.join("\n")).filter((c) => !descCodes.includes(c));
  } catch (e) { commentErr = String(e.message || e); }
  const codes = descCodes.concat(commentCodes);
  return { codes, descCodes, commentCodes, commentErr };
}
function toEntry(up, v, codes, cfg, sourceNote) {
  const notesParts = [];
  if (codes.length) {
    if (cfg && cfg.note) notesParts.push(cfg.note);
    else notesParts.push("蓝图码来自简介" + (codes.length ? "（共 " + codes.length + " 个）" : ""));
    if (cfg && cfg.note && codes.length) notesParts.push("蓝图码共 " + codes.length + " 个，来自简介/评论区");
  } else {
    notesParts.push("码在简介/评论区");
  }
  if (sourceNote) notesParts.push(sourceNote);
  const region = (cfg && cfg.region) || regionFrom(v.title, v.desc);
  return {
    up,
    title: strip(v.title),
    bvId: v.bvId,
    videoUrl: "https://www.bilibili.com/video/" + v.bvId,
    map: region.split(" / ")[0] || region,
    region,
    output: (cfg && cfg.output) || outputFrom(v.title),
    blueprintCodes: codes,
    items: codes.map((code) => ({ label: "蓝图码", code, beginner: false })),
    beginner: false,
    notes: notesParts.join("；"),
    sourceDate: pubDate(v.pubdate),
  };
}
async function run() {
  let oldList = [];
  try { oldList = JSON.parse(fs.readFileSync(OUT, "utf8")); if (!Array.isArray(oldList)) oldList = []; } catch {}
  const oldByKey = new Map(oldList.map((e) => [(e.up || "") + "|" + (e.bvId || ""), e]));
  const results = [];
  const seenGlobal = new Set();
  for (const cfg of UPS) {
    const perUp = [];
    const seen = new Set();
    const addEntry = (entry) => { if (!seen.has(entry.bvId)) { seen.add(entry.bvId); perUp.push(entry); } };
    // 1) 搜索（按 UP 关键词 + 发布时间排序），只保留该 UP 的结果
    let searchItems = [];
    try {
      const kw = encodeURIComponent(cfg.query);
      const j = await req("https://api.bilibili.com/x/web-interface/search/type?search_type=video&keyword=" + kw + "&order=pubdate", "https://search.bilibili.com/all?keyword=" + kw);
      const list = (j.data && j.data.result) || [];
      searchItems = list.map((r) => ({ bv: r.bvid, title: strip(r.title), author: strip(r.author) }))
        .filter((r) => r.bv && cfg.aliases.some((a) => r.author.indexOf(a) >= 0 || r.author.toLowerCase() === a.toLowerCase()))
        .slice(0, LIMIT);
    } catch (e) { console.error("[search]", cfg.up, String(e.message || e)); }
    // 确认条目优先，补足到最多 LIMIT 条
    const confirmedBvs = new Set(cfg.confirmed.map((c) => c.bv));
    const searchOnly = searchItems.filter((s) => !confirmedBvs.has(s.bv));
    const candidates = [
      ...cfg.confirmed.map((c) => ({ bv: c.bv, cfg: c })),
      ...searchOnly.map((s) => ({ bv: s.bv, cfg: null })),
    ].slice(0, LIMIT);
    for (const item of candidates) {
      try {
        const v = await videoDetail(item.bv);
        if (!v.bvId) continue;
        // 搜索条目必须仍属于指定 UP；确认条目按用户指定归属
        if (!item.cfg) {
          const owner = v.owner || "";
          if (!cfg.aliases.some((a) => owner.indexOf(a) >= 0 || owner.toLowerCase() === a.toLowerCase())) continue;
        }
        const vc = await videoCodes(v);
        let codes = vc.codes;
        const old = oldByKey.get(cfg.up + "|" + v.bvId);
        if (!codes.length && old && Array.isArray(old.blueprintCodes) && old.blueprintCodes.length) {
          codes = old.blueprintCodes;
          if (!v.title) v.title = old.title || "";
          if (!v.pubdate) v.pubdate = Math.floor(new Date(old.sourceDate || "2026-01-01").getTime() / 1000);
          if (old.region && item.cfg) item.cfg.region = item.cfg.region || old.region;
          if (old.output && item.cfg) item.cfg.output = item.cfg.output || old.output;
        }
        addEntry(toEntry(cfg.up, v, codes, item.cfg, item.cfg ? "" : (vc.commentCodes.length ? "含评论区补充 " + vc.commentCodes.length + " 个码；" : (vc.commentErr ? "评论区未抓取（码在简介/评论区）" : ""))));
      } catch (e) { console.error("[video]", cfg.up, item.bv, String(e.message || e)); }
    }
    // 若在线全部失败但本地已有对应 UP 的旧结果，则保留旧条目（避免清空已确认数据）
    if (!perUp.length) {
      try {
        const old = JSON.parse(fs.readFileSync(OUT, "utf8"));
        if (Array.isArray(old)) for (const e of old) if (e && e.up === cfg.up) perUp.push(e);
      } catch {}
    }
    for (const e of perUp) {
      const key = e.up + "|" + e.bvId;
      if (seenGlobal.has(key)) continue;
      seenGlobal.add(key); results.push(e);
    }
    console.error("[up]", cfg.up, "entries=", perUp.length);
  }
  if (!results.length) throw new Error("没有抓到任何蓝图数据，保留现有 blueprints.json");
  fs.writeFileSync(OUT, JSON.stringify(results, null, 2) + "\n", "utf8");
  console.log("[blueprints] wrote " + results.length + " entries, requests=" + requests + " -> " + OUT);
}
run().catch((e) => { console.error("[blueprints] failed:", e.message || e); process.exit(1); });
