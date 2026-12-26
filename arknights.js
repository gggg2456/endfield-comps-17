/* 明日方舟独立模块：数据来自 arknights-data.js（PRTS / Arknights 游戏数据），与终末地数据隔离。 */
(function () {
  var D = window.__ARK_DATA__ || { operators: [], recruit: [], tags: [], items: {}, professions: [], source: "" };
  var OPS = D.operators || [];
  var REC = D.recruit || [];
  var ITEMS = D.items || {};
  var TAGS = D.tags || [];
  var ECON = D.econ || { stageRecs: [] };
  var BY = {};
  OPS.forEach(function (o) { BY[o.name] = o; });
  var A = {
    view: "home", box: [], layout: "423",
    levels: { mfg: 3, trade: 3, power: 3, control: 5 },
    schedule: null, manual: { rooms: {} }, plan: [], stock: {}, chat: "", krooster: "", gacha: null,
    calcRooms: null, calcSlot: null, pickQ: "", calcCleared: false, arkOps: null, arkOpsLoading: false, arkOpsTried: false,
    matTab: "stage", matItem: "30012", galleryGroup: "all", galleryType: "all", galleryLiveTried: false, galleryLiveMsg: "", galleryQ: "", galleryLimit: 48, galleryOpen: null, packStore: null, packStoreLoading: false, packStoreTried: false, packScope: "active", packQ: "", matCostOp: "", matCostKind: "精二", matCostStar: "all", matQ: "", shopPrice: "", shopQty: "1",
    masteryTarget: "", masteryBonus: 0, masteryProf: "all", masteryRar: "all", encyQ: "", encyLevel: "all", encyLimit: 60, stageGroup: "all", storyId: "", storyMode: "text", storyLine: 0, storyTyped: "", riicView: "grid", riicSearch: "", funTab: "chars", funQ: "", funProf: "all", funBondType: "all", funTier: "all", funStratType: "general", funPersonal: null, funPersonalLoading: false, funPersonalError: "", funPersonalTried: false, funUid: "", funPersonalName: "", actStore: (ECON.activityStore || []), actStoreUpdated: "", actStoreLoading: false, actStoreFetched: false,
    pull: { jade: 0, originite: 0, single: 0, ten: 0, weekly: 0, weeks: 0, pity: 0 }
  };
  var LAYOUTS = { "243": { mfg: 2, trade: 4, power: 3 }, "153": { mfg: 1, trade: 5, power: 3 }, "252": { mfg: 2, trade: 5, power: 2 }, "333": { mfg: 3, trade: 3, power: 3 }, "342": { mfg: 3, trade: 4, power: 2 }, "423": { mfg: 4, trade: 2, power: 3 } };
  var ROOM_LABEL = { "制造站": "制造站", "贸易站": "贸易站", "发电站": "发电站", "控制中枢": "控制中枢", "会客室": "会客室", "办公室": "办公室", "训练室": "训练室", "加工站": "加工站", "宿舍": "宿舍" };
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function load() {
    try { var b = JSON.parse(localStorage.getItem("ark_box_v1") || "[]"); if (Array.isArray(b)) A.box = b.filter(function (n) { return BY[n]; }); } catch (e) {}
    try { var l = localStorage.getItem("ark_layout_v1"); if (l && LAYOUTS[l]) A.layout = l; } catch (e) {}
    try { var lv = JSON.parse(localStorage.getItem("ark_levels_v1") || "null"); if (lv) Object.assign(A.levels, lv); } catch (e) {}
    try { var m = JSON.parse(localStorage.getItem("ark_manual_v1") || "null"); if (m && m.rooms) A.manual = m; } catch (e) {}
    try { var p = JSON.parse(localStorage.getItem("ark_plan_v1") || "[]"); if (Array.isArray(p)) A.plan = p; } catch (e) {}
    try { var st = JSON.parse(localStorage.getItem("ark_stock_v1") || "{}"); if (st && typeof st === "object") A.stock = st; } catch (e) {}
    try { var cr = JSON.parse(localStorage.getItem("ark_calc_rooms_v1") || "null"); if (cr && typeof cr === "object") A.calcRooms = cr; } catch (e) {}
    try { var ao = JSON.parse(localStorage.getItem("ark_ops_v1") || "null"); if (Array.isArray(ao)) A.arkOps = ao; } catch (e) {}
    try { var sv = JSON.parse(localStorage.getItem("ark_schedule_v1") || "null"); if (sv && sv.layout === A.layout && Array.isArray(sv.schedule)) A.schedule = sv.schedule; } catch (e) {}
    try { var ac = JSON.parse(localStorage.getItem("ark_activity_store_v1") || "null"); if (ac && Array.isArray(ac.d) && ac.d.length) { A.actStore = ac.d; A.actStoreUpdated = ac.t || ""; } } catch (e) {}
  }
  var ROOM_DEFS = { control: { name: "控制中枢", room: "控制中枢", slots: 5 }, trade: { name: "贸易站", room: "贸易站", slots: 3 }, mfg: { name: "制造站", room: "制造站", slots: 3 }, power: { name: "发电站", room: "发电站", slots: 1 }, meeting: { name: "会客室", room: "会客室", slots: 2 }, training: { name: "训练室", room: "训练室", slots: 2 }, recycle: { name: "回收站", room: "回收站", slots: 2 }, dorm: { name: "宿舍", room: "宿舍", slots: 5 }, office: { name: "办公室", room: "办公室", slots: 1 }, workshop: { name: "加工站", room: "加工站", slots: 1 } };
  function calcRoomList() {
    var L = LAYOUTS[A.layout] || LAYOUTS["243"]; var out = [{ key: "control", group: "control", idx: 1 }];
    for (var i = 1; i <= L.trade; i++) out.push({ key: "trade" + i, group: "trade", idx: i });
    for (var j = 1; j <= L.mfg; j++) out.push({ key: "mfg" + j, group: "mfg", idx: j });
    for (var k = 1; k <= L.power; k++) out.push({ key: "power" + k, group: "power", idx: k });
    out.push({ key: "meeting", group: "meeting", idx: 1 }, { key: "training", group: "training", idx: 1 }, { key: "recycle", group: "recycle", idx: 1 });
    for (var d = 1; d <= 4; d++) out.push({ key: "dorm" + d, group: "dorm", idx: d });
    out.push({ key: "office", group: "office", idx: 1 }, { key: "workshop", group: "workshop", idx: 1 });
    return out;
  }
  function calcEnsureRooms() {
    if (!A.calcRooms || typeof A.calcRooms !== "object") A.calcRooms = {};
    calcRoomList().forEach(function (r) { var def = ROOM_DEFS[r.group]; if (!Array.isArray(A.calcRooms[r.key])) A.calcRooms[r.key] = new Array(def.slots).fill(""); if (A.calcRooms[r.key].length < def.slots) A.calcRooms[r.key].push(""); if (A.calcRooms[r.key].length > def.slots) A.calcRooms[r.key] = A.calcRooms[r.key].slice(0, def.slots); });
    return A.calcRooms;
  }
  function calcRoomName(r) { var def = ROOM_DEFS[r.group]; return def.name === "控制中枢" ? "控制中枢" : def.name + " " + r.idx; }
  function calcConflicts() {
    var m = calcEnsureRooms(); var seen = {}, out = [];
    calcRoomList().forEach(function (r) { (m[r.key] || []).forEach(function (n) { if (!n) return; if (seen[n]) out.push(n + " 在多个房间/岗位重复"); seen[n] = 1; }); });
    return out;
  }
  function calcRoomForOp(o, roomLabel) { return (o.base || []).some(function (b) { return b.room === roomLabel; }); }
  var CALC_SCORE_CACHE = null, CALC_SCORE_FOR = null;
  function calcSkillPct(text) {
    var m = String(text || "").match(/\+(\d+(?:\.\d+)?)%/g);
    if (!m) return 0;
    var max = 0; m.forEach(function (x) { var v = parseFloat(x.replace(/[+%]/g, "")); if (isFinite(v) && v > max) max = v; });
    return max;
  }
  function calcOpScores() {
    if (CALC_SCORE_CACHE && CALC_SCORE_FOR === D.operators) return CALC_SCORE_CACHE;
    var map = {};
    OPS.forEach(function (o) {
      var sc = { mfg_record: 0, mfg_gold: 0, mfg_shard: 0, trade: 0, power: 0, control: 0, meeting: 0, training: 0, recycle: 0, dorm: 0, office: 0, workshop: 0 };
      var any = {};
      (o.base || []).forEach(function (b) {
        var room = String(b.room || ""), text = String((b.name || "") + " " + (b.desc || ""));
        var pct = calcSkillPct(text);
        if (pct <= 0) return;
        if (room === "制造站") {
          var specific = false;
          if (/作战记录/.test(text)) { sc.mfg_record = Math.max(sc.mfg_record, pct); specific = true; }
          if (/贵金属|金属工艺|再生能源/.test(text)) { sc.mfg_gold = Math.max(sc.mfg_gold, pct); specific = true; }
          if (/源石类|源石工艺|地质学/.test(text)) { sc.mfg_shard = Math.max(sc.mfg_shard, pct); specific = true; }
          if (!specific && /生产力/.test(text)) { sc.mfg_record = Math.max(sc.mfg_record, pct); sc.mfg_gold = Math.max(sc.mfg_gold, pct); sc.mfg_shard = Math.max(sc.mfg_shard, pct); }
        } else if (room === "贸易站" && /订单获取效率/.test(text)) sc.trade = Math.max(sc.trade, pct);
        else if (room === "发电站") sc.power = Math.max(sc.power, pct);
        else if (room === "控制中枢") sc.control = Math.max(sc.control, pct);
        else if (room === "会客室") sc.meeting = Math.max(sc.meeting, pct);
        else if (room === "训练室") sc.training = Math.max(sc.training, pct);
        else if (room === "回收站") sc.recycle = Math.max(sc.recycle, pct);
        else if (room === "宿舍") sc.dorm = Math.max(sc.dorm, pct);
        else if (room === "办公室") sc.office = Math.max(sc.office, pct);
        else if (room === "加工站") sc.workshop = Math.max(sc.workshop, pct);
      });
      map[o.name] = sc;
    });
    CALC_SCORE_CACHE = map; CALC_SCORE_FOR = D.operators; return map;
  }
  function calcRecommend() {
    var m = calcEnsureRooms(); var used = {}; var scores = calcOpScores(); var box = boxSet(); var hasBox = boxOps().length > 0;
    var allOps = OPS.slice();
    function roomKey(group) { return group === "mfg" ? "制造站" : group === "trade" ? "贸易站" : group === "power" ? "发电站" : group === "control" ? "控制中枢" : group === "meeting" ? "会客室" : group === "training" ? "训练室" : group === "recycle" ? "回收站" : group === "dorm" ? "宿舍" : group === "office" ? "办公室" : group === "workshop" ? "加工站" : ""; }
    function hasRoom(o, room) { return (o.base || []).some(function (b) { return b.room === room; }); }
    function candPool(room, key) {
      var list = allOps.filter(function (o) { return !used[o.name] && hasRoom(o, room); });
      list.sort(function (a, b) {
        var sa = (scores[a.name] && scores[a.name][key]) || 0, sb = (scores[b.name] && scores[b.name][key]) || 0;
        if (sb !== sa) return sb - sa;
        var ba = box[a.name] ? 0 : 1, bb = box[b.name] ? 0 : 1; if (ba !== bb) return ba - bb;
        return (b.rarity - a.rarity) || (b.base.length - a.base.length);
      });
      return list;
    }
    function takeBest(room, key, preferBox) {
      var pool = candPool(room, key);
      if (!pool.length) return null;
      if (preferBox && hasBox) { var b = pool.filter(function (o) { return box[o.name]; }); if (b.length) pool = b; }
      return pool[0];
    }
    var rooms = calcRoomList();
    // 1) 制造站：先决定每个站产物，再取该产物得分最高的干员（Box 优先，Box 不足用全干员）
    var mfgRooms = rooms.filter(function (r) { return r.group === "mfg"; });
    var mfgProds = [["作战记录", "mfg_record"], ["赤金", "mfg_gold"], ["源石碎片", "mfg_shard"]];
    mfgRooms.forEach(function (r) {
      var def = ROOM_DEFS[r.group]; var arr = m[r.key] || []; while (arr.length < def.slots) arr.push("");
      var bestProd = null, bestNames = null, bestScore = -1;
      mfgProds.forEach(function (pr) {
        var tmpUsed = {}; var names = []; var total = 0;
        for (var i = 0; i < def.slots; i++) {
          var pool = allOps.filter(function (o) { return !used[o.name] && !tmpUsed[o.name] && hasRoom(o, "制造站"); });
          var sb = [], so = [];
          pool.forEach(function (o) { (((box[o.name] && hasBox) ? sb : so)).push(o); });
          function sortBy(p) { p.sort(function (a, b) { var sa = (scores[a.name] && scores[a.name][pr[1]]) || 0, sb2 = (scores[b.name] && scores[b.name][pr[1]]) || 0; if (sb2 !== sa) return sb2 - sa; return (b.rarity - a.rarity) || (b.base.length - a.base.length); }); return p; }
          var pick = sortBy(sb)[0] || sortBy(so)[0] || null;
          if (!pick) break;
          var sv = (scores[pick.name] && scores[pick.name][pr[1]]) || 0;
          if (sv <= 0 && pr[0] !== "作战记录") continue;
          tmpUsed[pick.name] = 1; names.push(pick.name); total += sv;
        }
        if (names.length > bestScore) { bestScore = total + names.length * 0.001; bestProd = pr; bestNames = names; }
        else if (names.length === 0 && !bestProd) { bestProd = pr; bestNames = []; }
      });
      if (bestProd) {
        var names = bestNames || [];
        for (var i = 0; i < def.slots; i++) {
          var nm = names[i]; if (!nm) {
            var pool2 = allOps.filter(function (o) { return !used[o.name] && hasRoom(o, "制造站"); });
            pool2.sort(function (a, b) { var ba = box[a.name] ? 0 : 1, bb = box[b.name] ? 0 : 1; if (ba !== bb) return ba - bb; return (b.rarity - a.rarity); });
            nm = pool2[0] ? pool2[0].name : "";
          }
          arr[i] = nm; if (nm) used[nm] = 1;
        }
      }
      m[r.key] = arr;
    });
    // 2) 贸易站
    rooms.filter(function (r) { return r.group === "trade"; }).forEach(function (r) {
      var def = ROOM_DEFS[r.group]; var arr = m[r.key] || []; while (arr.length < def.slots) arr.push("");
      for (var i = 0; i < def.slots; i++) {
        var pick = takeBest("贸易站", "trade", true);
        if (!pick) { var anyB = allOps.filter(function (o) { return !used[o.name]; }).sort(function (a, b) { var ba = box[a.name] ? 0 : 1, bb = box[b.name] ? 0 : 1; if (ba !== bb) return ba - bb; return b.rarity - a.rarity; })[0]; pick = anyB || null; }
        arr[i] = pick ? pick.name : ""; if (pick) used[pick.name] = 1;
      }
      m[r.key] = arr;
    });
    // 3) 其他房间：优先对应房间技能，其次补位
    rooms.forEach(function (r) {
      if (r.group === "mfg" || r.group === "trade") return;
      var def = ROOM_DEFS[r.group]; var arr = m[r.key] || []; while (arr.length < def.slots) arr.push("");
      var room = roomKey(r.group), key = r.group;
      for (var i = 0; i < def.slots; i++) {
        var pick = takeBest(room, key, true);
        if (!pick) { var anyB2 = allOps.filter(function (o) { return !used[o.name]; }).sort(function (a, b) { var ba = box[a.name] ? 0 : 1, bb = box[b.name] ? 0 : 1; if (ba !== bb) return ba - bb; return b.rarity - a.rarity; })[0]; pick = anyB2 || null; }
        arr[i] = pick ? pick.name : ""; if (pick) used[pick.name] = 1;
      }
      m[r.key] = arr;
    });
    // 4) 仍有空位时，用剩余干员兜底填满（优先 Box）
    rooms.forEach(function (r) {
      var def = ROOM_DEFS[r.group]; var arr = m[r.key] || []; while (arr.length < def.slots) arr.push("");
      for (var i = 0; i < def.slots; i++) {
        if (arr[i]) continue;
        var rest = allOps.filter(function (o) { return !used[o.name]; }).sort(function (a, b) { var ba = box[a.name] ? 0 : 1, bb = box[b.name] ? 0 : 1; if (ba !== bb) return ba - bb; return (b.rarity - a.rarity) || (b.base.length - a.base.length); });
        if (rest[0]) { arr[i] = rest[0].name; used[rest[0].name] = 1; }
      }
      m[r.key] = arr;
    });
    A.calcRooms = m; save("ark_calc_rooms_v1", m); return true;
  }
  function calcPickerHTML(room) {
    var q = (A.pickQ || "").trim().toLowerCase(); var bs = boxSet();
    var def = ROOM_DEFS[room.group];
    var list = OPS.filter(function (o) { if (q && (o.name + " " + o.profession + " " + o.rarity).toLowerCase().indexOf(q) < 0) return false; return true; });
    list.sort(function (a, c) { var ab = bs[a.name] ? 0 : 1, cb = bs[c.name] ? 0 : 1; if (ab !== cb) return ab - cb; var am = calcRoomForOp(a, def.room) ? 0 : 1, cm = calcRoomForOp(c, def.room) ? 0 : 1; if (am !== cm) return am - cm; return (c.rarity - a.rarity) || a.name.localeCompare(c.name, "zh-Hans-CN"); });
    var rows = list.slice(0, 80).map(function (o) {
      var sk = (o.base || []).filter(function (b) { return b.room === def.room; }).map(function (b) { return b.name; }).join("、");
      return '<button type="button" class="ark-pick-item" data-ark-pick="' + esc(o.name) + '" data-ark-op-tip="' + esc(o.name) + '"><b>' + esc(o.name) + '</b><span>' + o.rarity + '★ ' + esc(o.profession) + (sk ? " · " + esc(sk) : "") + '</span></button>';
    }).join("");
    return '<div class="ark-picker"><div class="ark-picker-head"><b>选择干员 · ' + esc(calcRoomName(room)) + '</b><button class="btn-ghost" type="button" data-ark-act="calc-picker-close">关闭</button></div><div class="ark-toolbar"><input type="search" data-ark-pick-search placeholder="搜索干员名 / 职业 / 星级…" value="' + esc(A.pickQ || "") + '"><button class="btn-ghost" type="button" data-ark-pick-clear>移除当前岗位</button></div><div class="ark-picker-list">' + (rows || '<div class="ark-card">没有匹配干员</div>') + '</div></div>';
  }

  function save(key, val) { try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) {} }
  function boxSet() { var o = {}; A.box.forEach(function (n) { o[n] = 1; }); return o; }
  function boxOps() { var s = boxSet(); return OPS.filter(function (o) { return s[o.name]; }); }
  function baseRooms(o) { var r = {}; (o.base || []).forEach(function (b) { r[b.room] = 1; }); return Object.keys(r); }
  function roomNeeds() { var L = LAYOUTS[A.layout] || LAYOUTS["243"]; var rows = []; for (var i = 1; i <= L.mfg; i++) rows.push({ key: "mfg" + i, name: "制造站 " + i, room: "制造站" }); for (var j = 1; j <= L.trade; j++) rows.push({ key: "trade" + j, name: "贸易站 " + j, room: "贸易站" }); for (var k = 1; k <= L.power; k++) rows.push({ key: "power" + k, name: "发电站 " + k, room: "发电站" }); rows.push({ key: "control", name: "控制中枢", room: "控制中枢" }); return rows; }
  function pickForRoom(room, used) {
    var bs = boxSet(); var hasBox = boxOps().length > 0;
    var cand = OPS.filter(function (o) { return !used[o.name] && (o.base || []).some(function (b) { return b.room === room; }); });
    cand.sort(function (a, b) {
      var ab = bs[a.name] ? 0 : 1, bb = bs[b.name] ? 0 : 1;
      if (ab !== bb) return ab - bb;
      return (b.rarity - a.rarity) || (b.base.length - a.base.length) || a.name.localeCompare(b.name, "zh-Hans-CN");
    });
    return cand;
  }
  function generateSchedule() {
    var rows = roomNeeds(); var out = []; var hasBox = boxOps().length > 0;
    var used = {};
    rows.forEach(function (row) {
      var a = [], b = [];
      var need = row.room === "控制中枢" ? 2 : 3;
      var pool = pickForRoom(row.room, used);
      for (var i = 0; i < pool.length && a.length < need; i++) { a.push(pool[i].name); used[pool[i].name] = 1; }
      pool = pickForRoom(row.room, used);
      for (var j = 0; j < pool.length && b.length < need; j++) { b.push(pool[j].name); used[pool[j].name] = 1; }
      var usedFallback = !hasBox || a.concat(b).some(function (n) { return !boxSet()[n]; });
      out.push({ key: row.key, name: row.name, room: row.room, a: a, b: b, need: need, source: hasBox ? (usedFallback ? "box+fallback" : "box") : "all" });
    });
    return out;
  }
  function boxEditor(limit) {
    var list = OPS.slice(0, limit || 0);
    var bs = boxSet();
    var rows = list.map(function (o) { return '<label class="ark-box-item"><input type="checkbox" data-ark-box="' + esc(o.name) + '"' + (bs[o.name] ? " checked" : "") + '> ' + esc(o.name) + ' <em>' + o.rarity + '★ ' + esc(o.profession) + '</em></label>'; }).join("");
    return '<div class="ark-box-editor"><div class="ark-toolbar"><input type="search" data-ark-box-filter placeholder="搜索干员名/职业/星级…" aria-label="搜索干员"><label class="btn-ghost ark-file">文件导入 Box（支持 MAA 干员识别 JSON）<input type="file" data-ark-file="box" accept=".json,.txt,.csv"></label><button class="btn-ghost" type="button" data-ark-act="box-export">导出 Box</button><button class="btn-ghost" type="button" data-ark-act="box-clear">清空 Box</button><span class="ark-muted">已选 ' + A.box.length + ' / ' + OPS.length + '</span></div><div class="ark-box-grid" id="ark-box-grid">' + rows + '</div></div>';
  }
  function table(head, rows) { return '<div class="riic-table-wrap ark-table-wrap"><table class="ark-table"><thead><tr>' + head.map(function (x) { return "<th>" + x + "</th>"; }).join("") + "</tr></thead><tbody>" + rows.map(function (r) { return "<tr>" + r.map(function (x) { return "<td>" + x + "</td>"; }).join("") + "</tr>"; }).join("") + "</tbody></table></div>"; }
  function boxSummary() { var b = boxOps(); return '<div class="ark-card"><b>本地 Box</b><span>已选 ' + b.length + ' 名干员' + (b.length ? '：' + esc(b.slice(0, 12).map(function (o) { return o.name; }).join("、")) + (b.length > 12 ? "…" : "") : "（尚未选择；排班将使用全干员预设参考，可勾选或文件导入你的 Box）") + '</span></div>'; }

  function buildMaaExport() {
    var m = calcEnsureRooms();
    var keyMap = { control: "control", trade: "trading", mfg: "manufacture", power: "power", meeting: "meeting", training: "training", recycle: "recycle", dorm: "dormitory", office: "hire", workshop: "processing" };
    var rooms = {};
    calcRoomList().forEach(function (r) {
      var k = keyMap[r.group]; if (!k) return;
      var ops = (m[r.key] || []).filter(Boolean); if (!ops.length) return;
      var entry = { autofill: false, operators: ops.slice(), skip: false, sort: false };
      if (r.group === "mfg") entry.product = "Pure Gold";
      if (r.group === "trade") entry.product = "LMD";
      (rooms[k] = rooms[k] || []).push(entry);
    });
    return {
      description: "由终端站基建计算器导出（按当前排班生成）",
      planTimes: "1班",
      title: "基建排班 · " + (A.layout || "243"),
      plans: [{
        Fiammetta: { enable: false, order: "pre", target: "" },
        drones: { enable: false, index: 1, order: "pre", room: "manufacture", rule: "all" },
        duration: 1440,
        name: "Shift 1",
        rooms: rooms
      }]
    };
  }
  function downloadMaaExport() {
    var data = buildMaaExport();
    var blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    var a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "arknights-infra-schedule-maa.json"; document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 800);
    showToast("已导出 MAA 基建作业 JSON");
  }
  var R = {};
  R.home = function () {
    setTimeout(function () { if (typeof window.__EF_GREET__ === "function") window.__EF_GREET__("arknights"); }, 380);
    var br = window.__SKLAND_BRIDGE__; var logged = !!(br && br.loggedIn());
    if (!window.__ARK_STAGES__) loadArkStageData(); if (!window.__ARK_SKINS__) loadArkSkinData();
    var latestStages = ((window.__ARK_STAGES__ && window.__ARK_STAGES__.stages) || []).filter(function (x) { return x.group === "活动剧情"; }).slice(0, 6);
    var latestSkins = ((window.__ARK_SKINS__ && window.__ARK_SKINS__.items) || []).slice(0, 6);
    var latestHtml = '<div class="ark-card home-latest-event"><h3 class="home-sec">最新活动 · 关卡与皮肤</h3>' +
      '<div class="home-latest-sub">最新支线关卡（星星不愿入睡）</div><div class="home-stage-strip">' + (latestStages.length ? latestStages.map(function (x) { return '<button class="stage-chip" type="button" data-ark-view="stages"><b>' + esc(x.code) + '</b><span>' + esc(x.name) + '</span></button>'; }).join("") : '<span class="ark-muted">正在加载关卡…</span>') + '</div>' +
      '<div class="home-latest-sub">最新皮肤（玲珑心愿）</div><div class="home-skin-strip">' + (latestSkins.length ? latestSkins.map(function (x) { return '<button class="mini-skin" type="button" data-ark-view="skins"><img loading="lazy" src="' + esc(x.img) + '" alt="' + esc(x.skin) + '" onerror="this.style.display=\'none\'"><span>' + esc(x.skin) + '</span></button>'; }).join("") : '<span class="ark-muted">正在加载皮肤…</span>') + '</div>' +
      '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-view="stages">查看全部关卡 →</button><button class="btn-ghost" type="button" data-ark-view="skins">查看皮肤专区 →</button></div></div>';
    var head = '<div class="ark-head"><h2>明日方舟 · 首页</h2><span class="arch-en">ARKNIGHTS HOME</span></div><p class="plan-note">森空岛同步账号的理智信息与基建信息（来自 player.getInfo）；下方为常用模块入口。</p>';
    var carousel = '<div id="ark-carousel" class="fx-carousel ark-carousel" aria-label="明日方舟模块透视轮播"><div class="fx-carousel-bg"></div><div class="fx-carousel-stage"></div><div class="fx-carousel-tabs"></div><div class="fx-carousel-nav"><button type="button" data-ark-carousel="prev">‹</button><button type="button" data-ark-carousel="next">›</button></div></div>';
    var info = logged ? '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="ark-home-refresh">刷新森空岛信息</button></div><div id="ark-home-info" class="ark-card">正在从森空岛读取理智与基建信息…</div>' : '<div class="ark-card">请先登录账户</div><div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-login>账号登录 / 森空岛同步</button></div>';
    var mods = '<h3 class="home-sec">常用模块</h3><div class="home-quick">' + [["riic", "基建排班"], ["cost", "养成计算"], ["check", "账号体检"], ["recruit", "公招计算"], ["wiki", "基建技能"]].map(function (x) { return '<button class="home-quick-card" type="button" data-ark-view="' + x[0] + '"><b>' + x[1] + '</b><span>点击进入</span></button>'; }).join("") + '</div>';
    if (logged) setTimeout(loadArkHomeInfo, 0);
    var live = (window.__LIVE_WIDGET__ && window.__LIVE_WIDGET__.html) ? window.__LIVE_WIDGET__.html("arknights") : "";
    var hb = (typeof window.__EF_HOME_BANNER__ === "function") ? window.__EF_HOME_BANNER__("arknights") : "";
    return hb + head + latestHtml + '<div id="ark-live">' + live + '</div>' + carousel + info + mods;
  };
  function loadArkHomeInfo() {
    var box = document.getElementById("ark-home-info"); if (!box) return;
    var br = window.__SKLAND_BRIDGE__;
    if (!br || !br.loggedIn() || !br.rememberToken || !br.rememberToken()) { box.textContent = "请先登录账户"; return; }
    fetch(br.apiBase() + "/ark-info", { method: "POST", headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Session-Id": arkGachaSid() }, body: JSON.stringify({ token: br.rememberToken() }) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok || j.error) throw new Error(j.error || "读取失败"); return j; });
    }).then(function (j) { if (box) box.innerHTML = arkInfoHTML(j && j.summary || {}); }).catch(function (e) { if (box) box.textContent = /登录|LOGIN/.test(e.message || "") ? "请先登录账户" : (e.message || "读取失败"); });
  }
  function arkInfoHTML(s) {
    s = s || {}; var ap = s.ap || {}; var b = s.building || {};
    var rooms = ["control", "powers", "manufactures", "tradings", "dormitories"].map(function (k) { var v = b[k]; var n = Array.isArray(v) ? v.length : (v ? 1 : 0); var lv = []; if (Array.isArray(v)) v.forEach(function (x) { lv.push(x.level); }); else if (v) lv.push(v.level); return (k === "control" ? "控制中枢" : k === "powers" ? "发电站" : k === "manufactures" ? "制造站" : k === "tradings" ? "贸易站" : "宿舍") + "：" + n + " 间" + (lv.length ? "（等级 " + lv.join("/") + "）" : ""); });
    return '<div class="ark-kv"><div><span>账号 / 等级：</span>' + esc((s.name || "待补") + " / " + (s.level == null ? "待补" : "Lv." + s.level)) + '</div>' +
      '<div><span>当前理智 / 上限：</span>' + esc(ap.current == null ? "待补" : (ap.current + " / " + (ap.max == null ? "待补" : ap.max))) + (ap.completeRecoveryTime ? "（恢复完成时间戳 " + esc(String(ap.completeRecoveryTime)) + "）" : "") + '</div>' +
      '<div><span>干员数：</span>' + esc(s.charsCount == null ? "待补" : String(s.charsCount)) + '</div>' +
      '<div><span>基建：</span>' + esc(rooms.join(" · ")) + '</div>' +
      '<div><span>控制中枢干员：</span>' + esc((b.control && b.control.chars || []).filter(Boolean).join("、") || "待补") + '</div>' +
      '<div><span>无人机：</span>' + esc(b.labor ? ("当前 " + b.labor.value + " / 上限 " + b.labor.maxValue) : "待补") + '</div>' +
      '<div><span>疲劳干员：</span>' + esc(b.tiredChars == null ? "待补" : String(b.tiredChars) + " 名") + '</div></div>';
  }
  function riicProductFor(group, names) {
    var ops = (names || []).map(function (n) { return BY[n]; }).filter(Boolean);
    var text = ops.map(function (o) { return (o.base || []).filter(function (b) { return b.room === ({mfg:"制造站",trade:"贸易站",recycle:"回收站",power:"发电站",control:"控制中枢",meeting:"会客室",training:"训练室",dorm:"宿舍",office:"办公室",workshop:"加工站"}[group] || ""); }).map(function (b) { return (b.name || "") + " " + (b.desc || ""); }).join(" "); }).join(" ");
    if (group === "mfg") {
      var cands = [["作战记录", /作战记录/], ["赤金", /赤金|贵金属/], ["源石碎片", /源石碎片/], ["基建材料", /基建材料/], ["芯片", /芯片/]];
      for (var i = 0; i < cands.length; i++) if (cands[i][1].test(text)) return { label: "制造产物", name: cands[i][0], icon: cands[i][0] === "作战记录" ? "中级作战记录" : cands[i][0] };
      return { label: "制造产物", name: "作战记录", icon: "中级作战记录" };
    }
    if (group === "trade") {
      var tc = [["合成玉", /合成玉/], ["源石碎片", /源石碎片/], ["龙门币", /龙门币|贵金属/]];
      for (var j = 0; j < tc.length; j++) if (tc[j][1].test(text)) return { label: "贸易订单", name: tc[j][0], icon: tc[j][0] };
      return { label: "贸易订单", name: "龙门币", icon: "龙门币" };
    }
    if (group === "recycle") return { label: "回收产物", name: "回收利用", icon: "", glyph: "♻" };
    var map = { power: ["设施功能", "电力供应", "⚡"], control: ["设施功能", "全局加成", "◈"], meeting: ["设施功能", "线索收集", "🔎"], training: ["设施功能", "技能训练", "🎓"], dorm: ["设施功能", "心情恢复", "💤"], office: ["设施功能", "联络刷新", "📋"], workshop: ["设施功能", "材料加工", "🛠"] };
    var x = map[group] || ["设施", "", "•"];
    return { label: x[0], name: x[1], icon: "", glyph: x[2] };
  }
  function riicSkillBonus(room, product) {
    var list = [];
    OPS.forEach(function (o) {
      var max = 0;
      (o.base || []).forEach(function (b) {
        if (b.room !== room) return;
        var d = String((b.name || "") + " " + (b.desc || ""));
        if (room === "制造站") {
          if (product === "作战记录") {
            if (!/生产力|作战记录/.test(d)) return;
            if (/贵金属|金属工艺|源石类|源石工艺|地质学|再生能源/.test(d) && !/作战记录/.test(d)) return;
          } else if (product === "赤金") {
            if (!/生产力|贵金属|金属工艺|再生能源/.test(d)) return;
            if (/作战记录/.test(d) && !/贵金属|金属工艺|再生能源/.test(d)) return;
            if (/源石类|源石工艺|地质学/.test(d) && !/贵金属|金属工艺/.test(d)) return;
          } else if (product === "源石碎片") {
            if (!/源石类|源石工艺/.test(d)) return;
          } else return;
        } else if (room === "贸易站") {
          if (!/订单获取效率/.test(d)) return;
        } else return;
        var m = d.match(/生产力[^。；]*?\+(\d+(?:\.\d+)?)%/);
        if (!m) m = d.match(/订单获取效率[^。；]*?\+(\d+(?:\.\d+)?)%/);
        if (!m) m = d.match(/\+(\d+(?:\.\d+)?)%/);
        if (m) { var v = parseFloat(m[1]); if (isFinite(v) && v > 0) max = Math.max(max, v); }
      });
      if (max > 0) list.push(max);
    });
    list.sort(function (a, b) { return b - a; });
    return list.slice(0, 3).reduce(function (a, b) { return a + b; }, 0);
  }
  function riicIdealText(group, names) {
    if (group === "power") { var lv = Math.max(1, Math.min(3, Number(A.levels.power) || 3)); return [60, 130, 270][lv - 1] + " 电力"; }
    if (group !== "mfg" && group !== "trade") return "";
    var p = riicProductFor(group, names); if (!p) return "";
    var base = null, unit = "";
    if (group === "mfg") {
      if (p.name === "作战记录") { base = 8; unit = "件/日"; }
      else if (p.name === "赤金") { base = 1440 / 70; unit = "件/日"; }
      else if (p.name === "源石碎片") { base = 24; unit = "件/日"; }
      else return "待补";
    } else {
      if (p.name === "龙门币") { base = 10265.49; unit = "龙门币/日"; }
      else return "待补";
    }
    var bonus = riicSkillBonus(group === "mfg" ? "制造站" : "贸易站", p.name);
    var val = base * (1 + bonus / 100);
    return "约 " + (val >= 1000 ? Math.round(val).toLocaleString("en-US") : (Math.round(val * 10) / 10)) + " " + unit + "（顶配 +" + (Math.round(bonus * 10) / 10) + "%）";
  }
  function riicIdealHTML(group, names) {
    if (group === "power") {
      var lv = Math.max(1, Math.min(3, Number(A.levels.power) || 3));
      var pwr = [60, 130, 270][lv - 1];
      return '<div class="riic-room-out">理想产出 <b>' + pwr + ' 电力</b><em>' + lv + ' 级发电站</em></div>';
    }
    if (group !== "mfg" && group !== "trade") return "";
    var p = riicProductFor(group, names); if (!p) return "";
    var base = null, unit = "";
    if (group === "mfg") {
      if (p.name === "作战记录") { base = 1440 / 180; unit = "件/日"; }
      else if (p.name === "赤金") { base = 1440 / 70; unit = "件/日"; }
      else if (p.name === "源石碎片") { base = 1440 / 60; unit = "件/日"; }
      else { return '<div class="riic-room-out">理想产出 <b>待补</b><em>缺少 ' + esc(p.name) + ' 基础产速</em></div>'; }
    } else {
      if (p.name === "龙门币") { base = 10265.49; unit = "龙门币/日"; }
      else { return '<div class="riic-room-out">理想产出 <b>待补</b><em>缺少 ' + esc(p.name) + ' 基础产速</em></div>'; }
    }
    var bonus = riicSkillBonus(group === "mfg" ? "制造站" : "贸易站", p.name);
    var val = base * (1 + bonus / 100);
    var txt = val >= 1000 ? Math.round(val).toLocaleString("en-US") : (Math.round(val * 10) / 10);
    return '<div class="riic-room-out">理想产出 <b>约 ' + txt + ' ' + unit + '</b><em>顶配 3 人加成 +' + (Math.round(bonus * 10) / 10) + '%（全干员）</em></div>';
  }
  function riicProdHTML(group, names) {
    var p = riicProductFor(group, names); if (!p) return "";
    var ico = p.icon ? '<span class="riic-prod-ico"><i>' + esc(p.name.slice(0, 1)) + '</i><img src="' + esc(itemIconURL(p.icon)) + '" alt="" loading="lazy" onerror="this.remove()"></span>' : '<span class="riic-prod-ico is-glyph"><i>' + esc(p.glyph || "•") + '</i></span>';
    return '<div class="riic-room-prod"><span class="riic-prod-label">' + esc(p.label) + '</span>' + ico + '<b>' + esc(p.name) + '</b></div>' + riicIdealHTML(group, names);
  }
  R.riic = function () {
    var L = LAYOUTS[A.layout] || LAYOUTS["423"];
    var m = calcEnsureRooms(); var rooms = calcRoomList();
    var anyAssigned = rooms.some(function (r) { return (m[r.key] || []).some(Boolean); });
    if (!anyAssigned) { calcRecommend(); m = calcEnsureRooms(); rooms = calcRoomList(); }
    var totalSlots = rooms.reduce(function (n, r) { return n + ROOM_DEFS[r.group].slots; }, 0);
    var filled = rooms.reduce(function (n, r) { return n + ((m[r.key] || []).filter(Boolean).length); }, 0);
    var boxN = boxOps().length;
    var activeRoom = null; if (A.calcSlot) { var parts = String(A.calcSlot).split("|"); rooms.forEach(function (r) { if (r.key === parts[0]) activeRoom = r; }); }
    var q = (A.riicSearch || "").trim().toLowerCase();
    function visible(r) { if (!q) return true; var names = (m[r.key] || []).filter(Boolean).join(" "); return (calcRoomName(r) + " " + ROOM_DEFS[r.group].name + " " + names).toLowerCase().indexOf(q) >= 0; }
    var roomHtml = rooms.map(function (r) {
      if (!visible(r)) return "";
      var def = ROOM_DEFS[r.group]; var arr = (m[r.key] || []).slice(); while (arr.length < def.slots) arr.push("");
      var names = arr.filter(Boolean);
      var body;
      if (!names.length) body = '<button type="button" class="riic-base-slot riic-empty-slot" data-ark-slot="' + esc(r.key) + '|0"><span class="riic-wait">占</span></button>';
      else body = '<div class="riic-base-slots">' + arr.map(function (n, idx) {
        if (!n) return '<button type="button" class="riic-base-slot" data-ark-slot="' + esc(r.key) + '|' + idx + '"><span class="riic-wait">占</span></button>';
        var o = BY[n];
        return '<button type="button" class="riic-base-slot is-filled" data-ark-slot="' + esc(r.key) + '|' + idx + '" data-ark-op-tip="' + esc(n) + '">' + (o ? '<img src="' + esc(o.avatar) + '" alt="" loading="lazy" onerror="this.style.display=\'none\'">' : '') + '<span>' + esc(n) + '</span></button>';
      }).join("") + '</div>';
      return '<article class="riic-base-room riic-room-' + esc(r.group) + '" data-riic-room="' + esc(r.key) + '" data-riic-name="' + esc(calcRoomName(r)) + '"><div class="riic-base-room-head"><b>' + esc(calcRoomName(r)) + '</b><span>' + names.length + '/' + def.slots + '</span></div>' + riicProdHTML(r.group, names) + body + '</article>';
    }).join("");
    var tableHtml = '<div class="ark-table-wrap"><table class="ark-table"><thead><tr><th>设施</th><th>人数</th><th>产物 / 功能</th><th>理想产出</th><th>干员</th></tr></thead><tbody>' + rooms.map(function (r) {
      if (!visible(r)) return "";
      var def = ROOM_DEFS[r.group]; var names = (m[r.key] || []).filter(Boolean);
      var prod = riicProductFor(r.group, names); var ideal = riicIdealText(r.group, names);
      return '<tr><td>' + esc(calcRoomName(r)) + '</td><td>' + names.length + '/' + def.slots + '</td><td>' + esc(prod ? prod.name : "—") + '</td><td>' + esc(ideal || "—") + '</td><td>' + (names.join("、") || '点击排班') + '</td></tr>';
    }).join("") + '</tbody></table></div>';
    return '<div class="ark-head riic-head"><div><h2>配置 Box 与布局</h2><span class="arch-en">INFRA CALCULATOR</span></div><div class="riic-head-actions"><button class="btn-ghost" type="button" data-ark-act="riic-config-toggle">配置 Box 与布局</button><button class="btn-ghost" type="button" data-ark-act="riic-auto">已生成 · 重试生成</button><button class="btn-ghost" type="button" data-ark-act="riic-clear">重置排班</button><button class="btn-ghost" type="button" data-ark-act="riic-save">保存</button><button class="btn-ghost" type="button" data-ark-act="riic-export-maa">导出到 MAA</button></div></div>' +
      '<div class="ark-card"><b>布局 ' + esc(A.layout) + '</b> · 已排 <b>' + filled + ' / ' + totalSlots + '</b> 个岗位 · 名单 <b>' + boxN + '</b> 名' + (boxN ? '（本地 Box）' : '（全干员预设参考）') + ' · 点击任意干员可更换</div>' +
      '<div class="ark-toolbar"><input type="search" id="riic-search" data-ark-riic-search placeholder="搜索干员或房间" value="' + esc(A.riicSearch || '') + '"><button class="btn-ghost" type="button" data-ark-act="riic-config-toggle">配置 Box 与布局</button><button class="btn-ghost" type="button" data-ark-act="riic-auto">自动排班</button><button class="btn-ghost" type="button" data-ark-act="riic-clear">重置排班</button><button class="btn-ghost" type="button" data-ark-act="riic-save">保存</button><button class="btn-ghost" type="button" data-ark-act="riic-export-maa">导出到 MAA</button></div>' +
      '<div class="ark-riic-tabs"><button class="btn-ghost' + (A.riicView === "grid" ? " is-active" : "") + '" type="button" data-ark-riic-view="grid">图流布局</button><button class="btn-ghost' + (A.riicView === "list" ? " is-active" : "") + '" type="button" data-ark-riic-view="list">列表式布局</button></div>' +
      (activeRoom ? calcPickerHTML(activeRoom) : '') +
      (A.riicView === "list" ? tableHtml : '<div class="riic-layout-canvas" data-view="grid">' + roomHtml + '</div>') +
      '<details class="bp-adv" id="riic-config-panel"><summary>配置 Box 与布局（Box ' + boxN + ' / ' + OPS.length + ' 名）</summary>' +
        boxEditor(120) + '<div class="ark-toolbar"><label>布局<select data-ark-select="layout">' + Object.keys(LAYOUTS).map(function (k) { return '<option value="' + k + '"' + (k === A.layout ? " selected" : "") + '>' + k + '（制造' + LAYOUTS[k].mfg + '/贸易' + LAYOUTS[k].trade + '/发电' + LAYOUTS[k].power + '）</option>'; }).join("") + '</select></label>' +
        '<label>制造站等级<select data-ark-select="level:mfg">' + [1,2,3].map(function (n) { return '<option value="' + n + '"' + (Number(A.levels.mfg) === n ? " selected" : "") + '>' + n + ' 级</option>'; }).join("") + '</select></label><label>贸易站等级<select data-ark-select="level:trade">' + [1,2,3].map(function (n) { return '<option value="' + n + '"' + (Number(A.levels.trade) === n ? " selected" : "") + '>' + n + ' 级</option>'; }).join("") + '</select></label><label>发电站等级<select data-ark-select="level:power">' + [1,2,3].map(function (n) { return '<option value="' + n + '"' + (Number(A.levels.power) === n ? " selected" : "") + '>' + n + ' 级</option>'; }).join("") + '</select></label></div></details>' +
      '<p class="ark-note">结果为规则预设参考：本地 Box 优先，缺员自动用全干员补位；点击干员头像/名字可手动更换，清空后重新点自动排班。</p>';
  };
  R.manual = function () {
    var rooms = roomNeeds(); var m = A.manual.rooms || {};
    var rows = [];
    rooms.forEach(function (rm) {
      ["A", "B"].forEach(function (sh) {
        var val = ((m[rm.key] && m[rm.key][sh]) || []).join("、");
        rows.push(['<input data-ark-manual="' + rm.key + '|' + sh + '" value="' + esc(val) + '" placeholder="输入干员名，用、或逗号分隔">', esc(rm.name), sh + " 班"]);
      });
    });
    var conflicts = manualConflicts();
    return '<div class="ark-head"><h2>手动排班</h2><span class="arch-en">MANUAL SCHEDULE</span></div><p class="plan-note">可编辑设施、班次、干员；冲突校验：同一班次同一干员不可重复出现。支持导入/导出 JSON。</p>' +
      '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="manual-save">保存手动排班</button><button class="btn-ghost" type="button" data-ark-act="manual-export">导出 JSON</button><label class="btn-ghost ark-file">导入 JSON<input type="file" data-ark-file="manual" accept=".json"></label><button class="btn-ghost" type="button" data-ark-act="manual-check">检查冲突</button></div>' +
      (conflicts.length ? '<p class="ark-err">冲突：' + esc(conflicts.join("；")) + '</p>' : '<p class="ark-ok">冲突校验：通过</p>') +
      table(["干员（A/B 班）", "设施", "班次"], rows);
  };
  function manualConflicts() {
    var out = []; var m = A.manual.rooms || {};
    Object.keys(m).forEach(function (rk) { ["A", "B"].forEach(function (sh) { var arr = m[rk][sh] || []; var seen = {}; arr.forEach(function (n) { if (!n) return; if (seen[n]) out.push(rk + " " + sh + " 班重复干员 " + n); seen[n] = 1; if (!BY[n]) out.push(rk + " " + sh + " 班未知干员 " + n); }); }); });
    return out;
  }
  R.grow = function () {
    var b = boxOps(); b.sort(function (a, c) { return (c.rarity - a.rarity) || (c.base.length - a.base.length); });
    var ownedN = b.length;
    var e2 = b.filter(function (o) { return o.rarity >= 5; }).length;
    var row = function (o) {
      var pr = o.rarity >= 6 ? "优先" : o.rarity >= 5 ? "次优先" : o.rarity >= 4 ? "按需" : "暂缓";
      var reason = o.base.length ? o.base.slice(0, 3).map(function (x) { return x.name + "（" + x.room + "）"; }).join("；") : "基建技能数据待补";
      return '<tr><td><b>' + o.rarity + '★ ' + esc(o.name) + '</b></td><td>' + esc(o.profession) + '</td><td>' + pr + '</td><td>' + esc(reason) + '</td></tr>';
    };
    var listHtml = b.length ? '<div class="ark-table-wrap"><table class="ark-table"><thead><tr><th>干员</th><th>职业</th><th>优先级</th><th>理由（基建技能）</th></tr></thead><tbody>' + b.slice(0, 40).map(row).join("") + '</tbody></table></div>' : '<div class="ark-card">尚未设置本地 Box：请到「基建排班」手动勾选或文件导入干员。</div>';
    return '<div class="ark-head riic-head"><div><h2>训练建议</h2><span class="arch-en">TRAINING ADVICE</span></div><div class="riic-head-actions"><button class="btn-ghost" type="button" data-ark-view="riic">前往生成排班</button></div></div>' +
      '<div class="train-summary"><div class="train-stat"><span>最近一次排班</span><b>' + (boxOps().length ? "本地 Box" : "—") + '</b><p>根据最近排班整理的培养方向</p></div><div class="train-stat"><span>布局</span><b>' + esc(A.layout || "243") + '</b><p>' + calcRoomList().length + ' 个房间</p></div><div class="train-stat"><span>已拥有 / 已精二</span><b>' + ownedN + ' / ' + e2 + '</b><p>来自本地 Box</p></div><div class="train-stat"><span>设施</span><b>2 贸易 · 4 制造</b><p>3 发电 · 4 宿舍</p></div></div>' +
      '<p class="plan-note">仅基于本地 Box 的静态规则：按稀有度与已收录基建技能推荐优先培养干员；培养建议 ' + b.length + ' 条 · 只看已拥有。</p>' +
      '<div class="train-sections"><div class="train-sec"><span>01</span><b>干员练度扫描</b><em>' + (b.length ? "已读取 " + b.length + " 名" : "尚未导入干员数据") + '</em></div><div class="train-sec"><span>02</span><b>设施领域分析</b><em>基于基建技能覆盖</em></div><div class="train-sec"><span>03</span><b>优先级队列</b><em>' + (b.length ? "按稀有度与技能排序" : "前往生成排班") + '</em></div></div>' +
      listHtml + '<h3 class="home-sec">编辑 Box</h3>' + boxEditor(80);
  };
  R.check = function () {
    var b = boxOps(); var cnt = {}; b.forEach(function (o) { cnt[o.rarity] = (cnt[o.rarity] || 0) + 1; });
    var cover = {}; MAX_ROOMS.forEach(function (r) { cover[r] = 0; }); b.forEach(function (o) { baseRooms(o).forEach(function (r) { if (cover[r] !== undefined) cover[r]++; }); });
    var gaps = []; MAX_ROOMS.forEach(function (r) { if (!cover[r]) gaps.push("缺少可进驻「" + r + "」的干员"); });
    var rows = MAX_ROOMS.map(function (r) { return [esc(r), cover[r] + " 名", cover[r] ? "有覆盖" : "缺口"]; });
    return '<div class="ark-head"><h2>账号体检</h2><span class="arch-en">BOX CHECKUP</span></div><p class="plan-note">本地分析 Box：统计稀有度/职业分布，检查基建核心技能覆盖缺口与可优化项；不走云端。</p>' + boxSummary() +
      '<div class="ark-card"><b>Box 统计</b><span>共 ' + b.length + ' 名：' + [6, 5, 4, 3, 2, 1].map(function (r) { return r + "★ " + (cnt[r] || 0); }).join(" · ") + '</span></div>' +
      table(["基建房间", "Box 可覆盖干员", "结论"], rows) + (gaps.length ? '<p class="ark-err">缺口：' + esc(gaps.join("；")) + '</p>' : '<p class="ark-ok">核心房间均有可用干员覆盖。</p>') +
      '<h3 class="home-sec">编辑 Box</h3>' + boxEditor(80);
  };
  var MAX_ROOMS = ["制造站", "贸易站", "发电站", "控制中枢", "会客室", "办公室", "训练室", "加工站", "宿舍"];
  function fetchArkOps() {
    var br = window.__SKLAND_BRIDGE__;
    if (!br || !br.loggedIn || !br.loggedIn() || !br.rememberToken || !br.rememberToken()) return;
    if (A.arkOpsLoading || A.arkOpsTried) return;
    A.arkOpsTried = true; A.arkOpsLoading = true;
    fetch(br.apiBase() + "/ark-info", { method: "POST", headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Session-Id": arkGachaSid() }, body: JSON.stringify({ token: br.rememberToken() }) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok || j.error) throw new Error(j.error || "读取失败"); return j; });
    }).then(function (j) {
      var ops = (j && j.summary && Array.isArray(j.summary.operators)) ? j.summary.operators : [];
      if (ops.length) { A.arkOps = ops; save("ark_ops_v1", ops); }
      A.arkOpsLoading = false;
      if (A.view === "cost") render("cost");
    }).catch(function () { A.arkOpsLoading = false; if (A.view === "cost") render("cost"); });
  }
  R.cost = function () {
    var br = window.__SKLAND_BRIDGE__;
    var logged = !!(br && br.loggedIn && br.loggedIn());
    var synced = (A.arkOps && A.arkOps.length) ? A.arkOps : null;
    if (logged && !A.arkOpsTried && !A.arkOpsLoading) fetchArkOps();
    var syncedByName = {};
    if (synced) synced.forEach(function (x) { syncedByName[x.name] = x; });
    var opts = synced ? synced.map(function (x) { return BY[x.name]; }).filter(Boolean) : [];
    if (!opts.length) opts = OPS.filter(function (o) { return o.rarity >= 3; });
    if (!A.costOp || !opts.some(function (o) { return o.name === A.costOp; })) A.costOp = (opts[0] && opts[0].name) || "";
    var cur = A.costOp || ""; var o = BY[cur]; var st = stFor(cur, syncedByName);
    var defaultTarget = st && Number(st.elite) >= 2 ? "专三" : "精二";
    var target = A.costTarget || defaultTarget;
    var skillIdx = Number(A.costSkill || 0);
    var totals = {}; var notes = [];
    function add(id, n) { totals[id] = (totals[id] || 0) + n; }
    var curElite = st ? (Number(st.elite) || 0) : 0;
    if (o) {
      if (curElite < 1 && target !== "专三" || (target === "专三" && curElite < 1)) { if (o.promo && o.promo[0]) o.promo[0].forEach(function (x) { add(x[0], x[1]); }); }
      if (curElite < 2 && (target === "精二" || target === "专三" || target === "精二模组")) { if (o.promo && o.promo[1]) o.promo[1].forEach(function (x) { add(x[0], x[1]); }); }
      if (target === "专三") {
        var sk = o.skills && o.skills[skillIdx];
        if (sk) {
          var spec = 0;
          if (st && Array.isArray(st.skills)) { for (var si = 0; si < st.skills.length; si++) { if (sk.id && st.skills[si].id === sk.id) { spec = Number(st.skills[si].sp) || 0; break; } } }
          for (var lv = spec; lv < sk.mastery.length; lv++) (sk.mastery[lv].cost || []).forEach(function (x) { add(x[0], x[1]); });
          if (spec >= 3) notes.push("该技能已专三，无需额外专精材料");
        } else notes.push("专精技能数据待补");
      }
      if (target === "精二模组") notes.push("模组升级材料待补（未接入模组数据）");
    }
    var rows = Object.keys(totals).sort().map(function (id) {
      var have = Number(A.stock[id] || 0); var need = totals[id]; return [matNameCell(ITEMS[id] || ("材料 " + id)), String(need), '<input type="number" min="0" data-ark-stock="' + id + '" value="' + esc(String(have)) + '" style="width:80px">', String(Math.max(0, need - have))];
    });
    var stateText = "";
    if (st) stateText = '森空岛干员信息：' + esc(st.name) + ' · 当前 ' + (Number(st.elite) >= 2 ? "精二" : Number(st.elite) >= 1 ? "精一" : "精零") + ' Lv.' + esc(String(st.level)) + (Array.isArray(st.skills) && st.skills.length ? " · 技能专精 " + st.skills.map(function (x) { return esc(String(x.id).slice(-6)) + "=" + (x.sp || 0); }).join("/") : "");
    var statusLine = logged ? (synced ? stateText + '（已按当前练度自动扣除已达成部分）' : (A.arkOpsLoading ? "正在读取森空岛干员信息…" : "森空岛干员信息读取中/失败，可手动选择全部干员")) : "请先登录账户以读取森空岛干员信息（当前可按全部干员手动计算）";
    var optsHtml = opts.map(function (x) { var sx = stFor(x.name, syncedByName); return '<option value="' + esc(x.name) + '"' + (x.name === cur ? " selected" : "") + '>' + esc(x.name) + ' ' + x.rarity + '★' + (sx ? ' · 精' + (Number(sx.elite) || 0) + ' Lv.' + sx.level : '') + '</option>'; }).join("");
    var targetOpts = ["精一", "精二", "专三", "精二模组"].map(function (t) { return '<option value="' + t + '"' + (t === target ? " selected" : "") + '>' + t + '</option>'; }).join("");
    return '<div class="ark-head"><h2>养成计算</h2><span class="arch-en">GROWTH COST</span></div><p class="plan-note">自动读取森空岛已同步的明日方舟干员信息（等级/精英化/技能专精），选择目标练度后按 PRTS 晋升与专精材料计算缺口；纯本地只读，不含等级经验/技能 1-7 级/模组（待补）。</p>' +
      '<div class="ark-card">' + esc(statusLine) + '</div>' +
      '<div class="ark-toolbar"><select data-ark-cost-op>' + optsHtml + '</select><select data-ark-cost-target>' + targetOpts + '</select><select data-ark-cost-skill>' + ((o && o.skills) || []).map(function (s, i) { return '<option value="' + i + '"' + (i === skillIdx ? " selected" : "") + '>' + esc(s.name) + '</option>'; }).join("") + '</select>' + (logged && !synced && !A.arkOpsLoading ? '<button class="btn-ghost" type="button" data-ark-act="cost-refresh">读取森空岛干员</button>' : '') + '</div>' +
      (o ? '<p class="plan-note">干员：' + esc(o.name) + ' · 目标：' + esc(target) + (st ? ' · 当前精英化 ' + (Number(st.elite) || 0) : ' · 未读取到当前练度') + '</p>' : '<p class="ark-card">该干员数据待补。</p>') +
      (rows.length ? table(["材料", "需要", "已有", "缺口"], rows) : '<div class="ark-card">该目标没有需要补充的本地材料数据（已达成或数据待补）。</div>') + (notes.length ? '<p class="ark-err">' + esc(notes.join("；")) + '</p>' : '') +
      '<p class="ark-note">材料数据来自 PRTS character_table / item_table；未收录项标待补。</p>';
  };
  function stFor(name, map) { if (map && map[name]) return map[name]; if (A.arkOps) { for (var i = 0; i < A.arkOps.length; i++) if (A.arkOps[i].name === name) return A.arkOps[i]; } return null; }
  R.mastery = function () {
    var br = window.__SKLAND_BRIDGE__; var logged = !!(br && br.loggedIn && br.loggedIn());
    var synced = (A.arkOps && A.arkOps.length) ? A.arkOps : null;
    if (logged && !A.arkOpsTried && !A.arkOpsLoading) fetchArkOps();
    var syncedByName = {}; if (synced) synced.forEach(function (x) { syncedByName[x.name] = x; });
    var owned = synced ? synced.map(function (x) { return BY[x.name]; }).filter(Boolean) : [];
    var basePool = owned.length ? owned : OPS.filter(function (o) { return o.rarity >= 4; });
    if (!basePool.length) basePool = OPS.filter(function (o) { return o.rarity >= 5; }).slice(0, 60);
    var mr = A.masteryRar || "all", mp = A.masteryProf || "all";
    var profs = (D.professions || []).slice();
    OPS.forEach(function (x) { if (x.profession && profs.indexOf(x.profession) < 0) profs.push(x.profession); });
    var b = basePool.filter(function (o) { if (mr !== "all" && String(o.rarity) !== String(mr)) return false; if (mp !== "all" && o.profession !== mp) return false; return true; });
    if (!A.masteryOp || !BY[A.masteryOp] || !b.some(function (x) { return x.name === A.masteryOp; })) A.masteryOp = (b[0] && b[0].name) || "";
    var cur = A.masteryOp || ""; var o = BY[cur]; var skIdx = Number(A.masterySkill || 0);
    if (o && o.skills && skIdx >= o.skills.length) skIdx = 0;
    var sk = o && o.skills && o.skills[skIdx];
    var st = stFor(cur, syncedByName);
    var targetLabels = ["专一", "专二", "专三"]; var target = A.masteryTarget || "专三";
    var targetN = { "专一": 1, "专二": 2, "专三": 3 }[target] || 3;
    var curSpec = 0;
    if (st && Array.isArray(st.skills) && sk) { for (var si = 0; si < st.skills.length; si++) { if (st.skills[si].id === sk.id) { curSpec = Number(st.skills[si].sp) || 0; break; } } }
    var bonus = Math.max(0, Number(A.masteryBonus) || 0);
    var fmtH = function (sec) { if (!sec) return "无需训练"; var h = sec / 3600; return (Math.round(h * 100) / 100) + " 小时（约 " + Math.ceil(h) + " 小时）"; };
    var levels = []; var baseTime = 0; var totals = {};
    var levelRows = [];
    if (sk && sk.mastery) {
      for (var lv = curSpec; lv < targetN; lv++) {
        var m = sk.mastery[lv]; if (!m) continue;
        var lname = "专" + (lv + 1);
        levels.push(lname);
        var ltime = Number(m.time || 0); baseTime += ltime;
        (m.cost || []).forEach(function (x) { totals[x[0]] = (totals[x[0]] || 0) + x[1]; });
        var lcostHtml = (m.cost || []).map(function (x) { return '<span class="ark-mat-inline">' + matNameCell(ITEMS[x[0]] || ("材料 " + x[0])) + ' ×' + esc(String(x[1])) + '</span>'; }).join("");
        var ls = 0, lmiss = 0; (m.cost || []).forEach(function (x) { var v = matValueOf(x[0]); if (v == null) lmiss += x[1]; else ls += v * x[1]; });
        levelRows.push([esc(lname), fmtH(ltime), fmtH(ltime / (1 + bonus / 100)), lcostHtml || '无', lmiss ? ('部分待补') : (Math.round(ls * 10) / 10 + ' 理智')]);
      }
    }
    var est = baseTime / (1 + bonus / 100);
    var totalSanity = 0, missQty = 0;
    var matRows = Object.keys(totals).sort().map(function (id) {
      var v = matValueOf(id); var qty = totals[id];
      if (v == null) { missQty += qty; return [matNameCell(ITEMS[id] || ("材料 " + id)), String(qty), '待补', '待补']; }
      totalSanity += v * qty;
      return [matNameCell(ITEMS[id] || ("材料 " + id)), String(qty), (Math.round(v * 10) / 10) + ' 理智', (Math.round(v * qty * 10) / 10) + ' 理智'];
    });
    var stateLine = st ? ('森空岛已读取：' + esc(st.name) + ' · ' + (Number(st.elite) >= 2 ? "精二" : Number(st.elite) >= 1 ? "精一" : "精零") + ' Lv.' + esc(String(st.level)) + ' · 该技能当前专精 ' + curSpec) : (logged ? (A.arkOpsLoading ? "正在读取森空岛干员信息…" : "未读取到森空岛练度（按未专精计算）") : "未登录森空岛（按未专精计算；登录后自动读取当前专精）");
    var rows = [
      ["省操作方案", "保持当前训练位，不专门换训练员", "不需要换人（除非心情耗尽）", fmtH(est), "连续排队完成 " + (levels.length ? levels.join(" → ") : "无需剩余等级") + "；按上方加速 " + bonus + "% 估算"],
      ["极速方案", "训练位空闲时优先安排；训练员加成以游戏内实际为准（具体训练员数据待补）", "每完成一级可检查是否有更高加成训练员（待补）", fmtH(est), "理论最短时间 = PRTS 基础时间 ÷ (1 + 加速%)；若使用更高加成，把上方加速%调高即可重算"]
    ];
    return '<div class="ark-head"><h2>专精规划</h2><span class="arch-en">MASTERY PLAN</span></div><p class="plan-note">选择干员、技能和目标专精等级；已登录森空岛时自动读取当前专精并只计算剩余等级与材料；时间基于 PRTS 专精基础时间和你填写的加速比例。</p>' +
      '<div class="ark-card">' + esc(stateLine) + '</div>' +
      '<div class="ark-toolbar"><select data-ark-mastery-rar><option value="all">全部星级</option>' + [6,5,4,3,2,1].map(function (n) { return '<option value="' + n + '"' + (String(mr) === String(n) ? " selected" : "") + '>' + n + '★</option>'; }).join("") + '</select><select data-ark-mastery-prof><option value="all">全部职业</option>' + profs.map(function (p) { return '<option value="' + esc(p) + '"' + (mp === p ? " selected" : "") + '>' + esc(p) + '</option>'; }).join("") + '</select><select data-ark-mastery-op>' + b.map(function (x) { var sx = stFor(x.name, syncedByName); return '<option value="' + esc(x.name) + '"' + (x.name === cur ? " selected" : "") + '>' + esc(x.name) + ' ' + x.rarity + '★' + (sx ? ' · 精' + (Number(sx.elite) || 0) + ' Lv.' + sx.level : '') + '</option>'; }).join("") + '</select><select data-ark-mastery-skill>' + ((o && o.skills) || []).map(function (s, i) { return '<option value="' + i + '"' + (i === skIdx ? " selected" : "") + '>' + esc(s.name) + '</option>'; }).join("") + '</select><select data-ark-mastery-target>' + targetLabels.map(function (t) { return '<option value="' + t + '"' + (t === target ? " selected" : "") + '>' + t + '</option>'; }).join("") + '</select><label class="ark-pull-field">训练室/训练员加速（%）<input type="number" min="0" step="1" data-ark-mastery-bonus value="' + esc(String(bonus)) + '"></label>' + (logged && !synced && !A.arkOpsLoading ? '<button class="btn-ghost" type="button" data-ark-act="cost-refresh">读取森空岛干员</button>' : '') + '</div>' +
      (!b.length ? '<div class="ark-card">当前星级/职业筛选下没有可规划干员，请调整筛选。</div>' : '') +
      (o && sk ? '<div class="ark-mastery-summary"><div class="ark-card"><span>当前 → 目标</span><b>' + curSpec + ' → ' + targetN + '</b><em>' + (levels.length ? esc(levels.join(" → ")) : "已达成") + '</em></div><div class="ark-card"><span>PRTS 基础时间</span><b>' + (baseTime ? fmtH(baseTime) : "0 小时") + '</b><em>按加速 ' + bonus + '%：' + fmtH(est) + '</em></div><div class="ark-card"><span>剩余材料</span><b>' + Object.keys(totals).length + ' 种 / ' + costQty(totals) + ' 件</b><em>' + (missQty ? missQty + ' 件价值待补' : '参考 ' + (Math.round(totalSanity * 10) / 10) + ' 理智') + '</em></div></div>' : '<p class="ark-card">技能数据待补</p>') +
      '<h3 class="home-sec">省操作 / 极速方案</h3>' + table(["方案", "训练员", "换人时机", "预计时间", "说明"], rows) +
      '<h3 class="home-sec">剩余等级安排</h3>' + (levelRows.length ? table(["等级", "PRTS 基础时间", "预计时间", "需要材料（带图标）", "参考花费"], levelRows) : '<div class="ark-card">目标已达成，无需训练。</div>') +
      '<h3 class="home-sec">剩余专精材料</h3>' + (matRows.length ? table(["材料", "需要数量", "参考单价", "参考小计"], matRows) : '<div class="ark-card">目标已达成或无需额外材料。</div>') +
      '<p class="ark-note">专精基础时间与材料来自 PRTS skill_table / character_table；训练员具体加速数值与换人时机未收录，标“待补”；表中“预计时间”只按你填写的加速比例对基础时间做换算；材料图标来自 PRTS。</p>';
  };
  R.recruit = function () {
    var sel = A.recruitSel || [];
    var opts = TAGS.map(function (t) { return '<label class="ark-tag"><input type="checkbox" data-ark-recruit-tag="' + esc(t) + '"' + (sel.indexOf(t) >= 0 ? " checked" : "") + '>' + esc(t) + '</label>'; }).join("");
    var cands = REC.filter(function (o) { var ok = sel.every(function (t) { return o.tags.indexOf(t) >= 0; }); if (sel.indexOf("高级资深干员") >= 0 && o.rarity !== 6) ok = false; if (sel.indexOf("资深干员") >= 0 && o.rarity !== 5) ok = false; return ok; });
    var rows = cands.map(function (o) { return [esc(o.name), o.rarity + "★", esc(o.tags.join(" / "))]; });
    return '<div class="ark-head"><h2>公招计算</h2><span class="arch-en">RECRUITMENT</span></div><p class="plan-note">勾选标签（本地内置 PRTS 公开招募标签数据）计算可能干员与星级；高资/资深需 9 小时，4★及以下组合待补。</p>' +
      '<div class="ark-tag-list">' + opts + '</div><div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="recruit-clear">清空标签</button></div>' +
      (sel.length ? (rows.length ? table(["可能干员", "星级", "全部标签"], rows) : '<div class="ark-card">当前本地数据未收录该组合；4★及以下或组合结果待补。</div>') : '<div class="ark-card">请选择标签；仅选择「高级资深干员」可列出 6★ 候选，仅选择「资深干员」列出 5★ 候选。</div>') +
      '<p class="ark-note">当前本地公招库 ' + REC.length + ' 名（5★/6★，来自 PRTS 公开招募页面）；4★及以下待补。</p>';
  };
  R.wiki = function () {
    var q = A.wikiQ || ""; var rar = A.wikiRar || "all"; var cls = A.wikiCls || "all"; var room = A.wikiRoom || "all"; var tag = A.wikiTag || "all"; var unlock = A.wikiUnlock || "all";
    var rooms = []; OPS.forEach(function (o) { (o.base || []).forEach(function (b) { if (rooms.indexOf(b.room) < 0) rooms.push(b.room); }); });
    var tags = []; OPS.forEach(function (o) { wikiTags(o).forEach(function (t) { if (tags.indexOf(t) < 0) tags.push(t); }); });
    function unlockKind(u) { u = String(u || ""); if (/初始/.test(u)) return "initial"; if (/精英|精[一二12]/.test(u)) return "elite"; return "other"; }
    function skillTagsOf(b) { var out = []; if (b.room) out.push(b.room); var t = b.desc || ""; [["效率提升", /效率|生产力|速度/], ["心情", /心情/], ["线索", /线索/], ["订单", /订单/], ["贸易", /贸易/], ["制造", /制造/], ["发电", /发电/], ["会客", /会客/], ["训练", /训练/], ["宿舍", /宿舍/], ["加工", /加工/], ["回收", /回收/], ["副产物", /副产品|副产物/], ["专精", /专精/]].forEach(function (y) { if (y[1].test(t) && out.indexOf(y[0]) < 0) out.push(y[0]); }); return out; }
    function skillMatches(o, b) {
      if (room !== "all" && b.room !== room) return false;
      if (unlock !== "all" && unlockKind(b.unlock) !== unlock) return false;
      if (tag !== "all" && skillTagsOf(b).indexOf(tag) < 0) return false;
      if (q) {
        var ql = q.toLowerCase(); var inOp = (o.name + " " + o.profession).toLowerCase().indexOf(ql) >= 0;
        if (!inOp && (b.name + " " + (b.desc || "") + " " + (b.room || "") + " " + (b.unlock || "")).toLowerCase().indexOf(ql) < 0) return false;
      }
      return true;
    }
    var list = [];
    OPS.forEach(function (o) {
      if (!o.base || !o.base.length) return;
      if (rar !== "all" && String(o.rarity) !== String(rar)) return;
      if (cls !== "all" && o.profession !== cls) return;
      var skills = o.base.filter(function (b) { return skillMatches(o, b); });
      if (skills.length) list.push({ o: o, skills: skills });
    });
    var cards = list.map(function (it) {
      var o = it.o;
      var skHtml = it.skills.map(function (sk) {
        var kind = unlockKind(sk.unlock); var stags = skillTagsOf(sk);
        return '<div class="bs-skill"><div class="bs-skill-head"><b>' + esc(sk.name) + '</b><span class="bs-unlock bs-' + kind + '">' + esc(sk.unlock || "初始解锁") + '</span><span class="bs-room">' + esc(sk.room || "") + '</span></div><p>' + esc(sk.desc || "") + '</p>' + (stags.length ? '<div class="bs-tags">' + stags.map(function (t) { return '<span class="wiki-tag">#' + esc(t) + '</span>'; }).join("") + '</div>' : '') + '</div>';
      }).join("");
      return '<article class="bs-card"><div class="bs-head"><img loading="lazy" src="' + esc(o.avatar || "") + '" alt="" onerror="this.style.display=\'none\'"><div><b>' + esc(o.name) + '</b><span>' + o.rarity + '★ · ' + esc(o.profession) + '</span></div></div>' + skHtml + '</article>';
    }).join("");
    var skillCount = list.reduce(function (n, it) { return n + it.skills.length; }, 0);
    return '<div class="ark-head"><h2>基建技能</h2><span class="arch-en">ARKNIGHTS BASE SKILLS</span></div><p class="plan-note">基建技能筛选与展示：星级 / 职业 / 工作房间 / 技能标签 / 解锁条件 / 关键词搜索；选择房间或条件后只显示匹配的技能。数据来自 PRTS 最新 gamedata。</p>' +
      '<div class="ark-toolbar"><select data-ark-wiki="rar"><option value="all">全部星级</option>' + [6, 5, 4, 3, 2, 1].map(function (n) { return '<option value="' + n + '"' + (String(rar) === String(n) ? " selected" : "") + '>' + n + '★</option>'; }).join("") + '</select>' +
      '<select data-ark-wiki="cls"><option value="all">全部职业</option>' + (D.professions || []).map(function (p) { return '<option value="' + esc(p) + '"' + (cls === p ? " selected" : "") + '>' + esc(p) + '</option>'; }).join("") + '</select>' +
      '<select data-ark-wiki="room"><option value="all">全部工作房间</option>' + rooms.map(function (x) { return '<option value="' + esc(x) + '"' + (room === x ? " selected" : "") + '>' + esc(x) + '</option>'; }).join("") + '</select>' +
      '<select data-ark-wiki="tag"><option value="all">全部技能标签</option>' + tags.map(function (x) { return '<option value="' + esc(x) + '"' + (tag === x ? " selected" : "") + '>' + esc(x) + '</option>'; }).join("") + '</select>' +
      '<select data-ark-wiki="unlock"><option value="all">全部解锁条件</option><option value="initial"' + (unlock === "initial" ? " selected" : "") + '>初始解锁</option><option value="elite"' + (unlock === "elite" ? " selected" : "") + '>精英化提升 / 解锁</option></select>' +
      '<input type="search" data-ark-wiki-q placeholder="搜索干员 / 技能名 / 效果…" value="' + esc(q) + '"><button class="btn-ghost" type="button" data-ark-wiki-clear="1">清除选择</button></div>' +
      '<p class="ark-muted">共 ' + list.length + ' 名干员 · ' + skillCount + ' 条技能（数据来自 PRTS，' + OPS.length + ' 名干员中 ' + OPS.filter(function (o) { return o.base && o.base.length; }).length + ' 名有基建技能）</p>' +
      (cards ? '<div class="bs-grid">' + cards + '</div>' : '<div class="ark-card">没有符合筛选的干员（该条件数据待补）。</div>');
  };
  function wikiTags(o) { var out = []; (o.base || []).forEach(function (b) { if (b.room) out.push(b.room); var t = b.desc || ""; [["效率", /效率|生产力|速度/, "效率提升"], ["心情", /心情/, "心情"], ["线索", /线索/, "线索"], ["订单", /订单/, "订单"], ["贸易", /贸易/, "贸易"], ["制造", /制造/, "制造"], ["发电", /发电/, "发电"], ["会客", /会客/, "会客"], ["训练", /训练/, "训练"], ["宿舍", /宿舍/, "宿舍"]].forEach(function (x) { if (x[1].test(t) && out.indexOf(x[2]) < 0) out.push(x[2]); }); }); return out; }
  function assistantReply(q, style) {
    var s = String(q || "").trim();
    if (!s) return "请输入问题，例如「243 怎么排」「高资怎么选」「技能 制造站」。";
    if (/243|153|252|333|342/.test(s)) { var k = (s.match(/243|153|252|333|342/) || ["243"])[0]; var r = []; var old = A.layout; A.layout = k; var sc = generateSchedule(); A.layout = old; sc.slice(0, 6).forEach(function (x) { r.push(x.name + "：" + (x.a.join("、") || "待补") + " / " + (x.b.join("、") || "待补")); }); return "布局 " + k + " 预设参考（按本地 Box 规则推荐，非求解器）：\n" + r.join("\n") + "\n完整表见「基建排班」。"; }
    if (/高资|高级资深/.test(s)) { var six = REC.filter(function (o) { return o.rarity === 6; }).slice(0, 18).map(function (o) { return o.name; }); return "6★ 公招候选（需 9 小时；本地库 " + REC.length + " 名 5★/6★）：" + (six.join("、") || "待补"); }
    if (/公招|标签/.test(s)) return "公招：先选高资/资深，再选 2–3 个标签；本地库仅收录 5★/6★ 标签组合，4★及以下待补。详见「公招计算」。";
    if (/练|培养/.test(s)) { var b = boxOps().sort(function (a, c) { return (c.rarity - a.rarity) || (c.base.length - a.base.length); }); return b.length ? "按 Box 规则优先：" + b.slice(0, 8).map(function (o) { return o.name + "(" + o.rarity + "★)"; }).join("、") + "；理由见「练卡建议」。" : "尚未设置本地 Box，请先在「基建排班」勾选干员。"; }
    if (/技能|制造|贸易|发电|控制中枢/.test(s)) { var kws = s.split(/\s+/); var hits = []; OPS.forEach(function (o) { (o.base || []).forEach(function (b) { if (kws.some(function (w) { return w && (o.name.indexOf(w) >= 0 || b.name.indexOf(w) >= 0 || b.room.indexOf(w) >= 0 || b.desc.indexOf(w) >= 0); }) && hits.length < 12) hits.push(o.name + "：" + b.name + "（" + b.room + "）"); }); }); return hits.length ? "本地技能匹配：\n" + hits.join("\n") : "本地数据未找到匹配；可到「技能 Wiki」筛选，缺失项标待补。"; }
    var byName = BY[s] || OPS.filter(function (o) { return o.name.indexOf(s) >= 0; })[0];
    if (byName) return byName.name + " " + byName.rarity + "★ " + byName.profession + "：\n" + (byName.base.length ? byName.base.map(function (b) { return "- " + b.name + "（" + b.room + " / " + b.unlock + "）：" + b.desc; }).join("\n") : "基建技能待补");
    return (style === "krooster" ? "可露希尔：本店只查本地数据。试试问「243 怎么排」「高资怎么选」「制造站技能」。\n" : "本地规则助手：") + "未找到直接结果；可试试「243 怎么排」「公招 高资」「技能 制造站」或干员名。";
  }
  R.assistant = function () {
    return '<div class="ark-head"><h2>智能助理</h2><span class="arch-en">LOCAL ASSISTANT</span></div><p class="plan-note">纯本地规则问答/搜索助手：调用本地技能、公招、排班数据；不接外部 API，不假装云端 AI。</p>' +
      '<div class="ark-toolbar"><input type="search" data-ark-chat-input placeholder="例如：243怎么排 / 公招高资怎么选 / 技能 制造站"><button class="btn-ghost" type="button" data-ark-act="assistant-ask">提问</button></div>' +
      '<div class="ark-quick"><button class="btn-ghost" type="button" data-ark-quick="243怎么排">243怎么排</button><button class="btn-ghost" type="button" data-ark-quick="公招高资怎么选">公招高资怎么选</button><button class="btn-ghost" type="button" data-ark-quick="技能 制造站">技能 制造站</button><button class="btn-ghost" type="button" data-ark-quick="练谁">练谁</button></div>' +
      (A.chat ? '<div class="ark-chat"><b>你：</b>' + esc(A.chatQ || "") + '<pre>' + esc(A.chat) + '</pre></div>' : '<div class="ark-card">输入问题或点快捷问题；回答仅依据本地数据。</div>');
  };
  R.krooster = function () {
    return '<div class="ark-head"><h2>可露希尔助理</h2><span class="arch-en">KROOSER ASSISTANT</span></div><p class="plan-note">可露希尔风格的本地规则助手：查本地技能/公招/排班/Box；不联网、不调用外部 API。</p>' +
      '<div class="ark-toolbar"><input type="search" data-ark-krooster-input placeholder="可露希尔，243 怎么排？公招高资怎么选？"><button class="btn-ghost" type="button" data-ark-act="krooster-ask">问可露希尔</button></div>' +
      '<div class="ark-quick"><button class="btn-ghost" type="button" data-ark-krooster-quick="243怎么排">243 怎么排</button><button class="btn-ghost" type="button" data-ark-krooster-quick="高资怎么选">高资怎么选</button><button class="btn-ghost" type="button" data-ark-krooster-quick="制造站技能">制造站技能</button></div>' +
      (A.krooster ? '<div class="ark-chat"><b>你：</b>' + esc(A.kroosterQ || "") + '<pre>' + esc(A.krooster) + '</pre></div>' : '<div class="ark-card">可露希尔只查本地货架：技能、公招、排班和你的 Box。</div>');
  };
  function loadArkInfo() {
    var box = document.getElementById("ark-info-box"); if (!box) return;
    var br = window.__SKLAND_BRIDGE__;
    if (!br || !br.loggedIn() || !br.rememberToken || !br.rememberToken()) { box.textContent = "请先登录账户"; return; }
    box.textContent = "正在从森空岛读取明日方舟理智与基建…";
    fetch(br.apiBase() + "/ark-info", { method: "POST", headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Session-Id": arkGachaSid() }, body: JSON.stringify({ token: br.rememberToken() }) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok || j.error) throw new Error(j.error || "读取失败"); return j; });
    }).then(function (j) {
      var s = (j && j.summary) || {}; var ap = s.ap || {}; var b = s.building || {};
      var rooms = ["control", "powers", "manufactures", "tradings", "dormitories"].map(function (k) { var v = b[k]; var n = Array.isArray(v) ? v.length : (v ? 1 : 0); var lv = []; if (Array.isArray(v)) v.forEach(function (x) { lv.push(x.level); }); else if (v) lv.push(v.level); return (k === "control" ? "控制中枢" : k === "powers" ? "发电站" : k === "manufactures" ? "制造站" : k === "tradings" ? "贸易站" : "宿舍") + "：" + n + " 间" + (lv.length ? "（等级 " + lv.join("/") + "）" : ""); });
      var controlChars = (b.control && b.control.chars || []).filter(Boolean).join("、") || "待补";
      box.innerHTML = '<div class="ark-kv"><div><span>账号 / 等级：</span>' + esc((s.name || "待补") + " / " + (s.level == null ? "待补" : "Lv." + s.level)) + '</div>' +
        '<div><span>当前理智 / 上限：</span>' + esc(ap.current == null ? "待补" : (ap.current + " / " + (ap.max == null ? "待补" : ap.max))) + (ap.completeRecoveryTime ? "（恢复完成时间戳 " + esc(String(ap.completeRecoveryTime)) + "）" : "") + '</div>' +
        '<div><span>干员数：</span>' + esc(s.charsCount == null ? "待补" : String(s.charsCount)) + '</div>' +
        '<div><span>基建：</span>' + esc(rooms.join(" · ")) + '</div>' +
        '<div><span>控制中枢干员：</span>' + esc(controlChars) + '</div>' +
        '<div><span>无人机：</span>' + esc(b.labor ? ("当前 " + b.labor.value + " / 上限 " + b.labor.maxValue) : "待补") + '</div>' +
        '<div><span>疲劳干员：</span>' + esc(b.tiredChars == null ? "待补" : String(b.tiredChars) + " 名") + '</div></div>' +
        '<p class="ark-note">数据来自森空岛 player.getInfo（明日方舟角色卡）：status.ap 理智 + building 基建房间/干员；不保存原始数据。</p>';
    }).catch(function (e) { box.textContent = /登录|LOGIN/.test(e.message || "") ? "请先登录账户" : (e.message || "读取失败"); });
  }
  function md5hex(str) {
    var bytes = unescape(encodeURIComponent(String(str))), K = [], S = [7,12,17,22,7,12,17,22,7,12,17,22,7,12,17,22,5,9,14,20,5,9,14,20,5,9,14,20,5,9,14,20,4,11,16,23,4,11,16,23,4,11,16,23,4,11,16,23,6,10,15,21,6,10,15,21,6,10,15,21,6,10,15,21];
    for (var i = 0; i < 64; i++) K[i] = Math.floor(Math.abs(Math.sin(i + 1)) * 4294967296) >>> 0;
    var bitLen = bytes.length * 8, msg = bytes + String.fromCharCode(0x80);
    while (msg.length % 64 !== 56) msg += String.fromCharCode(0);
    msg += String.fromCharCode(bitLen & 255, (bitLen >>> 8) & 255, (bitLen >>> 16) & 255, (bitLen >>> 24) & 255, 0, 0, 0, 0);
    var a0 = 0x67452301, b0 = 0xefcdab89, c0 = 0x98badcfe, d0 = 0x10325476;
    for (var off = 0; off < msg.length; off += 64) {
      var M = []; for (var j = 0; j < 16; j++) { var idx = off + j * 4; M[j] = (msg.charCodeAt(idx) | (msg.charCodeAt(idx + 1) << 8) | (msg.charCodeAt(idx + 2) << 16) | (msg.charCodeAt(idx + 3) << 24)) >>> 0; }
      var A = a0, B = b0, C = c0, D = d0;
      for (var j2 = 0; j2 < 64; j2++) {
        var F, g;
        if (j2 < 16) { F = (B & C) | (~B & D); g = j2; }
        else if (j2 < 32) { F = (D & B) | (~D & C); g = (5 * j2 + 1) % 16; }
        else if (j2 < 48) { F = B ^ C ^ D; g = (3 * j2 + 5) % 16; }
        else { F = C ^ (B | ~D); g = (7 * j2) % 16; }
        F = (F + A + K[j2] + M[g]) >>> 0;
        A = D; D = C; C = B; B = (B + ((F << S[j2]) | (F >>> (32 - S[j2])))) >>> 0;
      }
      a0 = (a0 + A) >>> 0; b0 = (b0 + B) >>> 0; c0 = (c0 + C) >>> 0; d0 = (d0 + D) >>> 0;
    }
    function hex(n) { var out = ""; for (var i = 0; i < 4; i++) out += ("0" + ((n >>> (i * 8)) & 255).toString(16)).slice(-2); return out; }
    return hex(a0) + hex(b0) + hex(c0) + hex(d0);
  }
  function itemIconURL(name) { if (!name) return ""; var fn = "道具_带框_" + name + ".png"; var h = md5hex(fn); return "https://media.prts.wiki/" + h.charAt(0) + "/" + h.slice(0, 2) + "/" + encodeURIComponent(fn); }
  function itemIconHTML(name, cls) { if (!name) return ""; return '<img class="' + (cls || "ark-item-icon") + '" src="' + esc(itemIconURL(name)) + '" alt="" loading="lazy" onerror="this.style.display=\'none\'">'; }
  function matNameCell(name) { return '<span class="ark-mat-name">' + itemIconHTML(name) + '<span>' + esc(name) + '</span></span>'; }
  function fetchActivityStore(force) {
    if (A.actStoreLoading) return;
    if (A.actStoreFetched && !force) return;
    A.actStoreLoading = true; A.actStoreFetched = true;
    fetch("https://backend.yituliu.cn/item/v5/store/activity", { headers: { "Accept": "application/json" } }).then(function (r) { return r.json(); }).then(function (j) {
      if (j && j.code === 200 && Array.isArray(j.data)) {
        A.actStore = j.data; A.actStoreUpdated = new Date().toLocaleString("zh-CN", { hour12: false });
        try { localStorage.setItem("ark_activity_store_v1", JSON.stringify({ t: A.actStoreUpdated, d: j.data })); } catch (e) {}
      }
      A.actStoreLoading = false;
      if (A.view === "mat" && A.matTab === "shop") render("mat");
    }).catch(function () { A.actStoreLoading = false; if (A.view === "mat" && A.matTab === "shop") render("mat"); });
  }
  function matRecFor(id) { var a = (ECON.stageRecs || []); if (!a.length) return null; for (var i = 0; i < a.length; i++) if (String(a[i].itemId) === String(id)) return a[i]; return a[0]; }
  function matOccLabel(occ) { return { ALWAYS: "稳定", OFTEN: "较常见", USUAL: "一般", SOMETIMES: "较少", ALMOST: "较稳定" }[occ] || (occ || "待补"); }
  function costTotals(op, kind) {
    var totals = {}; function add(id, n) { totals[id] = (totals[id] || 0) + n; }
    if (!op) return totals;
    if (kind === "精一" || kind === "精二") {
      if (op.promo && op.promo[0]) op.promo[0].forEach(function (x) { add(x[0], x[1]); });
      if (kind === "精二" && op.promo && op.promo[1]) op.promo[1].forEach(function (x) { add(x[0], x[1]); });
    } else {
      var lv = { "专一": 1, "专二": 2, "专三": 3 }[kind] || 1;
      (op.skills || []).forEach(function (sk) { for (var i = 0; i < lv; i++) { var m = (sk.mastery || [])[i]; if (m) (m.cost || []).forEach(function (x) { add(x[0], x[1]); }); } });
    }
    return totals;
  }
  function costQty(totals) { return Object.keys(totals).reduce(function (n, k) { return n + Number(totals[k] || 0); }, 0); }
  function pullResultHTML(v) {
    v = v || {};
    var num = function (x) { return Math.max(0, Number(x) || 0); };
    var jade = num(v.jade), stone = num(v.originite), single = num(v.single), ten = num(v.ten), weekly = num(v.weekly), weeks = num(v.weeks), pity = Math.min(98, Math.max(0, Math.floor(num(v.pity))));
    var currentJade = jade + stone * 180 + single * 600 + ten * 6000;
    var futureJade = weekly * weeks;
    var currentPulls = Math.floor(currentJade / 600), futurePulls = Math.floor(futureJade / 600), total = currentPulls + futurePulls;
    var next = pity + 1; var rate = next <= 50 ? 2 : Math.min(100, 2 + (next - 50) * 2);
    var exp = 0, surv = 1;
    for (var n = next; n <= 99; n++) { var r = n <= 50 ? 2 : Math.min(100, 2 + (n - 50) * 2); exp += surv * (r / 100) * (n - pity); surv *= (1 - r / 100); }
    if (surv > 0) exp += surv * (99 - pity);
    var pNone = 1; for (var k = 1; k <= Math.min(total, 500); k++) { var rn = pity + k; var rr = rn <= 50 ? 2 : Math.min(100, 2 + (rn - 50) * 2); pNone *= (1 - rr / 100); }
    var atLeast = total > 0 ? (1 - pNone) * 100 : 0;
    var to300 = Math.max(0, 300 - total);
    var parts = [
      { name: "现有合成玉", val: jade, color: "#7CC4FF" },
      { name: "源石折算", val: stone * 180, color: "#B58BFF" },
      { name: "单抽凭证", val: single * 600, color: "#9ED8A7" },
      { name: "十连凭证", val: ten * 6000, color: "#F0CE8A" },
      { name: "未来周收入", val: futureJade, color: "#FF8E6B" }
    ];
    var totalVal = parts.reduce(function (a, x) { return a + x.val; }, 0);
    var pie = "", legend = "";
    if (totalVal > 0) {
      var circ = 2 * Math.PI * 42, offset = 0;
      parts.forEach(function (x) {
        if (x.val <= 0) return;
        var len = circ * x.val / totalVal, pct = (x.val / totalVal * 100);
        pie += '<circle cx="60" cy="60" r="42" fill="none" stroke="' + x.color + '" stroke-width="18" stroke-dasharray="' + len.toFixed(2) + ' ' + circ.toFixed(2) + '" stroke-dashoffset="' + (-offset).toFixed(2) + '" transform="rotate(-90 60 60)"><title>' + esc(x.name) + '：' + x.val + ' 玉（' + pct.toFixed(1) + '%）</title></circle>';
        offset += len;
        legend += '<div class="ark-pie-item"><span class="ark-pie-dot" style="background:' + x.color + '"></span><span class="ark-pie-name">' + esc(x.name) + '</span><span class="ark-pie-val">' + x.val + ' 玉 · ' + Math.floor(x.val / 600) + ' 抽 · ' + pct.toFixed(1) + '%</span></div>';
      });
      pie = '<svg class="ark-pie" viewBox="0 0 120 120" role="img" aria-label="抽数来源占比饼图"><circle cx="60" cy="60" r="42" fill="none" stroke="#1B1F24" stroke-width="18"></circle>' + pie + '<text x="60" y="57" text-anchor="middle" fill="#E8EEF5" font-size="15" font-family="ui-monospace,monospace">' + total + '</text><text x="60" y="72" text-anchor="middle" fill="#8B98A8" font-size="8" font-family="ui-monospace,monospace">预计总抽数</text></svg>';
    } else {
      pie = '<svg class="ark-pie" viewBox="0 0 120 120" role="img" aria-label="暂无数据"><circle cx="60" cy="60" r="42" fill="none" stroke="#1B1F24" stroke-width="18"></circle><text x="60" y="63" text-anchor="middle" fill="#8B98A8" font-size="9" font-family="ui-monospace,monospace">暂无抽数</text></svg>';
      legend = '<div class="ark-pie-item"><span class="ark-pie-name" style="color:var(--dim)">填写合成玉/源石/凭证或周收入后显示来源占比</span></div>';
    }
    return '<div class="ark-card"><b>合计可抽：' + total + ' 抽</b>（现有 ' + currentPulls + ' 抽 + 未来 ' + futurePulls + ' 抽）<br>' +
      '合成玉等价合计：' + (currentJade + futureJade) + ' 玉<br>' +
      '距离 300 抽限定井还差：' + to300 + ' 抽' + (total >= 300 ? '（已够 1 井）' : '') + '<br>' +
      '当前垫抽 ' + pity + ' 抽 → 下一抽六星率 ' + rate + '%（50 抽后每抽 +2%，100% 封顶）<br>' +
      '预计到下一个六星还需约 ' + exp.toFixed(1) + ' 抽；这 ' + total + ' 抽内至少出 1 个六星的概率约 ' + atLeast.toFixed(1) + '%</div>' +
      '<div class="ark-card ark-pie-card"><div class="ark-pie-wrap">' + pie + '<div class="ark-pie-legend"><h3 class="home-sec">抽数来源占比</h3>' + legend + '</div></div></div>' +
      '<p class="ark-note">按明日方舟常规六星保底规则估算：前 50 抽 2%，第 51 抽起每抽 +2%；未计入限定池特殊规则/赠抽/签到，结果仅供参考。饼图按合成玉等价来源统计，周收入计入“未来周收入”。</p>';
  }
  var MAT_VALUE = {};
  (ECON.stageRecs || []).forEach(function (r) { if (r.value != null) MAT_VALUE[String(r.itemId)] = Number(r.value); });
  function matValueOf(id) { return MAT_VALUE[String(id)] != null ? MAT_VALUE[String(id)] : null; }
  function stageChartHTML(rec) {
    var stages = (rec && rec.stages) || [];
    if (!stages.length) return '';
    var data = stages.slice(0, 5).slice().sort(function (a, b) { return a.exp - b.exp; });
    var max = Math.max.apply(null, data.map(function (x) { return x.exp; })) || 1;
    var W = 620, H = 230, padL = 42, padR = 16, padT = 18, padB = 46;
    var plotW = W - padL - padR, plotH = H - padT - padB;
    var bars = data.map(function (x, i) {
      var bw = Math.min(64, plotW / data.length * 0.62);
      var step = plotW / data.length;
      var cx = padL + step * i + step / 2;
      var bh = Math.max(2, plotH * x.exp / max);
      var y = padT + plotH - bh;
      var color = i === 0 ? "#9ED8A7" : "#7CC4FF";
      return '<rect x="' + (cx - bw / 2).toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="3" fill="' + color + '" opacity="' + (i === 0 ? "1" : ".72") + '"><title>' + esc(x.code + " " + x.name + "：期望 " + x.exp + " 理智/个 · 掉率 " + x.rate + "%") + '</title></rect>' +
        '<text x="' + cx.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" fill="' + color + '" font-size="11" font-family="ui-monospace,monospace">' + x.exp + '</text>' +
        '<text x="' + cx.toFixed(1) + '" y="' + (H - padB + 16) + '" text-anchor="middle" fill="#C9D2DC" font-size="11" font-family="ui-monospace,monospace">' + esc(x.code) + '</text>' +
        '<text x="' + cx.toFixed(1) + '" y="' + (H - padB + 31) + '" text-anchor="middle" fill="#8B98A8" font-size="9" font-family="ui-monospace,monospace">掉率 ' + x.rate + '%</text>';
    }).join("");
    var grid = [0, 0.25, 0.5, 0.75, 1].map(function (p) {
      var y = padT + plotH * (1 - p);
      return '<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) + '" stroke="#1B1F24" stroke-width="1"></line><text x="' + (padL - 6) + '" y="' + (y + 3).toFixed(1) + '" text-anchor="end" fill="#8B98A8" font-size="9" font-family="ui-monospace,monospace">' + Math.round(max * p) + '</text>';
    }).join("");
    return '<div class="ark-chart-card"><div class="ark-chart-head"><b>关卡期望理智对比</b><span>柱越低越省理智（单位：理智/个，最多显示前 5 个常驻关卡）</span></div>' +
      '<svg class="ark-chart" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(rec.name) + ' 各关卡期望理智对比柱状图">' + grid +
      '<line x1="' + padL + '" y1="' + (padT + plotH) + '" x2="' + (W - padR) + '" y2="' + (padT + plotH) + '" stroke="#3A424C" stroke-width="1"></line>' +
      bars + '<text x="' + padL + '" y="14" fill="#8B98A8" font-size="9" font-family="ui-monospace,monospace">期望理智</text></svg>' +
      '<p class="ark-note">绿色为当前最优关卡；柱高表示单件期望理智（单次理智 ÷ 单件掉率），越低越省理智。</p></div>';
  }
  var arkPacksLoading = false;
  function loadArkPacksData() {
    if (window.__ARK_PACKS__ || arkPacksLoading) return;
    arkPacksLoading = true;
    var sc = document.createElement("script");
    sc.src = "arknights-packs-data.js?v=20261225d";
    sc.onload = function () { arkPacksLoading = false; if (A.view === "mat" && A.matTab === "pack") render("mat"); };
    sc.onerror = function () { arkPacksLoading = false; };
    document.body.appendChild(sc);
  }
  function fetchPackStore() {
    if (A.packStoreLoading) return;
    A.packStoreLoading = true; A.packStoreTried = true;
    if (A.view === "mat" && A.matTab === "pack") render("mat");
    fetch("https://backend.yituliu.cn/item/v5/store/pack", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (j) {
      A.packStoreLoading = false;
      if (j && j.code === 200 && Array.isArray(j.data) && j.data.length) { A.packStore = j.data; A.packStoreUpdated = new Date().toLocaleString("zh-CN"); }
      if (A.view === "mat" && A.matTab === "pack") render("mat");
    }).catch(function () { A.packStoreLoading = false; if (A.view === "mat" && A.matTab === "pack") render("mat"); });
  }
  function packItemValue(id, values) {
    if (values && values[id] && values[id].value != null) return Number(values[id].value);
    var v = matValueOf(id); return v == null ? null : v;
  }
  function packContents(p) {
    var out = [], seen = {};
    (p.packContent || []).forEach(function (c) { var id = String(c.itemId || ""); if (!id) return; var qty = Number(c.quantity) || 0; if (qty <= 0) return; if (seen[id]) { seen[id].qty += qty; return; } var x = { id: id, name: c.itemName || id, qty: qty }; seen[id] = x; out.push(x); });
    [["orig", "4002", "至纯源石", Number(p.originium) || 0], ["oru", "4003", "合成玉", Number(p.orundum) || 0], ["tkt", "7003", "寻访凭证", Number(p.gachaTicket) || 0], ["tkt10", "7004", "十连寻访凭证", Number(p.tenGachaTicket) || 0]].forEach(function (x) {
      if (x[3] <= 0 || seen[x[1]]) return; var o = { id: x[1], name: x[2], qty: x[3] }; seen[x[1]] = o; out.push(o);
    });
    return out;
  }
  function packCalc(p, values) {
    var cs = packContents(p); var total = 0, missing = 0;
    cs.forEach(function (c) { var v = packItemValue(c.id, values); if (v == null) missing += c.qty; else total += v * c.qty; c.value = v; c.subtotal = v == null ? null : v * c.qty; });
    var price = Number(p.price) || 0; var baseline = (185 * 135) / 648;
    return { contents: cs, price: price, total: total, missing: missing, perYuan: price > 0 ? total / price : null, ratio: (price > 0 && baseline) ? (total / price) / baseline * 100 : null };
  }
  R.mat = function () {
    var tabs = [["stage", "关卡推荐"], ["shop", "商店性价比"], ["value", "物品价值表"], ["cost", "精英化与专精性价比"], ["pack", "礼包性价比"]];
    var head = '<div class="ark-head"><h2>材料收益</h2><span class="arch-en">MATERIALS</span></div><p class="plan-note">参考一图流掉落统计与 PRTS 关卡数据：期望理智 = 单次理智 ÷ 单件掉率；仅统计常驻关卡，结果为参考值，不提供外部跳转。</p>' +
      '<div class="ark-toolbar">' + tabs.map(function (t) { return '<button type="button" class="btn-ghost' + (A.matTab === t[0] ? " is-active" : "") + '" data-ark-mat-tab="' + t[0] + '">' + t[1] + '</button>'; }).join("") + '</div>';
    var recs = ECON.stageRecs || [];
    if (A.matTab === "stage") {
      if (!recs.length) return head + '<div class="ark-card">关卡推荐数据待补</div>';
      var cur = matRecFor(A.matItem); A.matItem = cur.itemId;
      var opts = recs.map(function (r) { return '<option value="' + esc(r.itemId) + '"' + (String(r.itemId) === String(A.matItem) ? " selected" : "") + '>' + esc(r.name) + ' T' + esc(String(r.tier)) + '</option>'; }).join("");
      var rows = (cur.stages || []).map(function (st, i) { return [esc(st.code), esc(st.name), st.ap + ' 理智', st.rate + '%', st.exp + ' 理智/个', esc(String(st.samples)), i === 0 ? '最优' : '']; });
      var best = (cur.stages || [])[0];
      return head + '<div class="ark-toolbar"><select data-ark-mat-item>' + opts + '</select><span class="ark-muted">常驻关卡 · 按期望理智从低到高排序</span></div>' +
        (best ? '<div class="ark-card"><b>' + esc(cur.name) + '</b> · 最优关卡 <b>' + esc(best.code) + ' ' + esc(best.name) + '</b> · 期望 <b>' + best.exp + ' 理智/个</b> · 掉率 ' + best.rate + '% · 样本 ' + esc(String(best.samples)) + '</div>' : '') +
        stageChartHTML(cur) +
        table(["关卡", "名称", "单次理智", "单件掉率", "期望理智", "样本数", "推荐"], rows) + '<p class="ark-note">掉率来自公开掉落统计（quantity/times）；样本较少的关卡仅供参考；活动关卡随版本轮换，未列入常驻推荐。</p>';
    }
    if (A.matTab === "shop") {
      fetchActivityStore(false);
      var acts = A.actStore || [];
      var updated = A.actStoreUpdated ? '最后更新：' + esc(A.actStoreUpdated) + ' · ' : '';
      if (!acts.length) return head + '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="act-store-refresh">刷新活动商店</button></div><div class="ark-card">活动商店数据暂未获取，请点击刷新（实时接口）；当前数据待补。</div>';
      var storeHtml = '';
      acts.forEach(function (act) {
        var base = Number(act.actPPRBase) || 2.5, stair = Number(act.actPPRStair) || 0.5;
        var byArea = {};
        (act.actStore || []).forEach(function (it) {
          var qty = Number(it.itemQuantity) || 1, price = Number(it.itemPrice) || 0;
          var val = matValueOf(it.itemId); var eff = (val != null && price > 0) ? val * qty / price : null;
          (byArea[it.itemArea] = byArea[it.itemArea] || []).push({ it: it, val: val, eff: eff, qty: qty, price: price });
        });
        var areaHtml = Object.keys(byArea).sort(function (a, b) { return Number(a) - Number(b); }).map(function (area) {
          byArea[area].sort(function (a, b) { if (a.eff == null && b.eff == null) return 0; if (a.eff == null) return 1; if (b.eff == null) return -1; return b.eff - a.eff; });
          var cards = byArea[area].map(function (x) {
            var cls = "eff-t5";
            if (x.eff != null) { if (x.eff < 0) cls = "eff-t6"; else if (x.eff < base - 3 * stair) cls = "eff-t1"; else if (x.eff < base - 2 * stair) cls = "eff-t2"; else if (x.eff < base - stair) cls = "eff-t3"; else if (x.eff < base) cls = "eff-t4"; }
            return '<div class="act-good">' + itemIconHTML(x.it.itemName, "act-good-icon") +
              '<div class="act-good-info"><b>' + esc(x.it.itemName) + '</b>' +
              '<span>价格：' + esc(String(x.price)) + ' 活动币 · 数量：' + esc(String(x.qty)) + '</span>' +
              '<span>参考理智价值：' + (x.val == null ? '待补' : (Math.round(x.val * 10) / 10) + ' 理智') + '</span>' +
              '<span class="act-eff ' + cls + '">性价比：' + (x.eff == null ? '待补' : x.eff.toFixed(2)) + (x.eff != null ? ' 理智/币' : '') + '</span></div></div>';
          }).join("");
          return '<h3 class="home-sec">第 ' + esc(String(area)) + ' 层</h3><div class="act-good-grid">' + cards + '</div>';
        }).join("");
        storeHtml += '<div class="ark-card"><b>' + esc(act.actName || '当前活动商店') + '</b>' + (act.endTime ? ' · 结束时间 ' + esc(new Date(Number(act.endTime)).toLocaleString("zh-CN", { hour12: false })) : '') + '<br><span class="ark-muted">' + updated + (A.actStoreLoading ? '正在刷新实时数据…' : '活动商店性价比 = 物品参考理智价值 × 数量 ÷ 活动币价格；≥' + base + ' 为高性价比（颜色越绿越划算）') + '</span></div>' + areaHtml;
      });
      return head + '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="act-store-refresh">刷新活动商店（实时）</button><span class="ark-muted">' + updated + '</span></div>' +
        storeHtml + '<p class="ark-note">活动商店物品与价格通过公开活动商店接口实时获取（每次进入/点击刷新会更新），参考理智价值来自常驻关卡掉落统计；未收录掉率的新材料/芯片/经验书等参考价值标待补，不编造数值。</p>';
    }
    if (A.matTab === "value") {
      var q = (A.matQ || "").trim().toLowerCase();
      var list = recs.filter(function (r) { return !q || (r.name + " " + r.itemId).toLowerCase().indexOf(q) >= 0; });
      var rows = list.map(function (r) { var best = (r.stages || [])[0]; return [matNameCell(r.name), 'T' + esc(String(r.tier)), best ? esc(best.code) + ' ' + esc(best.name) : '待补', best ? best.rate + '%' : '待补', best ? best.exp + ' 理智' : '待补', best ? esc(String(best.samples)) : '待补']; });
      return head + '<div class="ark-toolbar"><input type="search" data-ark-mat-q placeholder="搜索材料名 / itemId…" value="' + esc(A.matQ || "") + '"><span class="ark-muted">共 ' + recs.length + ' 种材料</span></div>' +
        (rows.length ? table(["材料", "阶级", "最优关卡", "掉率", "参考理智价值", "样本数"], rows) : '<div class="ark-card">没有匹配材料</div>') +
        '<p class="ark-note">参考理智价值 = 该材料在常驻关卡中的最低期望理智（单次理智 ÷ 单件掉率），不是官方定价；未收录掉率统计的材料标待补。</p>';
    }
    if (A.matTab === "pack") {
      if (!window.__ARK_PACKS__) { loadArkPacksData(); return head + '<div class="ark-card">正在加载礼包数据…</div>'; }
      if (!A.packStore && !A.packStoreLoading && !A.packStoreTried) setTimeout(fetchPackStore, 0);
      var P = window.__ARK_PACKS__ || {}; var values = P.values || {};
      var all = (A.packStore && A.packStore.length) ? A.packStore : (P.packs || []);
      var now = Date.now();
      function isActive(p) { return Number(p.end || 0) > now; }
      var scope = A.packScope || "active";
      var q = (A.packQ || "").trim().toLowerCase();
      var list = all.filter(function (p) {
        if (Number(p.price) <= 0) return false;
        if (scope === "active" && !isActive(p)) return false;
        if (q && ((p.displayName || "") + " " + (p.officialName || "") + " " + (p.tags || "") + " " + (p.packContent || []).map(function (x) { return x.itemName || ""; }).join(" ")).toLowerCase().indexOf(q) < 0) return false;
        return true;
      }).map(function (p) { var c = packCalc(p, values); return { p: p, c: c }; }).sort(function (a, b) { return (b.c.ratio || 0) - (a.c.ratio || 0); });
      var cards = list.map(function (x) {
        var p = x.p, c = x.c;
        var img = p.imageLink ? (/^https?:/i.test(p.imageLink) ? p.imageLink : "https://cos.yituliu.cn/" + String(p.imageLink).replace(/^\/+/, "")) : "";
        var contentHtml = c.contents.map(function (it) { return '<span class="ark-mat-inline">' + (it.name ? itemIconHTML(it.name, "ark-item-icon") : '') + '<span>' + esc(it.name) + ' ×' + esc(String(it.qty)) + '</span></span>'; }).join("");
        var status = isActive(p) ? (Number(p.start || 0) > now ? "即将上架" : "在售") : "已结束";
        var tags = String(p.tags || "").split(",").map(function (t) { return t.trim(); }).filter(function (t) { return t && t !== "activity" && t !== "event"; }).slice(0, 4).map(function (t) { return '<span class="fun-tag">' + esc(t) + '</span>'; }).join("");
        return '<article class="pack-card"><div class="pack-img">' + (img ? '<img src="' + esc(img) + '" alt="' + esc(p.displayName || "") + '" loading="lazy" onerror="this.parentNode.style.display=\'none\'">' : '') + '<span class="pack-status">' + esc(status) + '</span></div>' +
          '<div class="pack-body"><div class="pack-head"><b>' + esc(p.displayName || p.officialName || "") + '</b><span class="pack-price">¥' + c.price.toFixed(c.price % 1 ? 1 : 0) + '</span></div>' +
          '<div class="pack-tags">' + tags + '</div>' +
          '<div class="pack-contents">' + contentHtml + '</div>' +
          '<div class="pack-metrics"><span>参考价值 <b>' + (c.missing ? '≥ ' : '') + (Math.round(c.total * 10) / 10) + ' 理智</b></span><span>每元 <b>' + (c.perYuan == null ? '—' : (Math.round(c.perYuan * 10) / 10) + ' 理智') + '</b></span><span>综合性价比 <b>' + (c.ratio == null ? '—' : (Math.round(c.ratio) + '%')) + '</b></span></div>' +
          (c.missing ? '<div class="ark-note">含 ' + c.missing + ' 件未定价物品（待补），总值只计可估价部分</div>' : '') + '</div></article>';
      }).join("");
      var activeN = all.filter(isActive).length;
      return head + '<div class="ark-toolbar"><input type="search" data-ark-pack-search placeholder="搜索礼包名 / 内容 / 标签" value="' + esc(A.packQ || "") + '"><select data-ark-pack-scope><option value="active"' + (scope === "active" ? " selected" : "") + '>当前在售（' + activeN + '）</option><option value="all"' + (scope === "all" ? " selected" : "") + '>全部礼包（' + all.length + '）</option></select><button class="btn-ghost" type="button" data-ark-act="pack-refresh">刷新最新礼包</button></div>' +
        '<p class="ark-note">数据源：一图流公开礼包库（' + esc(A.packStoreUpdated || P.generated || "") + '）；按综合性价比从高到低排序。基准：648 元源石包（185 至纯源石）。</p>' +
        '<div class="pack-grid">' + (cards || '<div class="ark-card">没有匹配的礼包</div>') + '</div>' +
        '<p class="ark-note">参考价值 = 内容物品按一图流物品价值表折算成理智；特权券、头像、主题等未定价物品标「待补」，总值只计可估价部分。礼包会从一图流礼包库自动同步最新上架内容，购买请以游戏内为准。</p>';
    }

    // cost
    var kind = A.matCostKind || "精二"; var kinds = ["精一", "精二", "专一", "专二", "专三"];
    var starFilter = A.matCostStar || "all"; var stars = [["all", "全部星级"], ["4", "4★"], ["5", "5★"], ["6", "6★"]];
    var opNames = OPS.filter(function (o) { return o.rarity >= 3; }).map(function (o) { return o.name; });
    if (!A.matCostOp || !BY[A.matCostOp]) A.matCostOp = opNames[0] || "";
    var op = BY[A.matCostOp]; var totals = costTotals(op, kind); var qty = costQty(totals);
    var sanity = 0, missing = 0; Object.keys(totals).forEach(function (id) { var v = matValueOf(id); if (v == null) missing += Number(totals[id] || 0); else sanity += v * Number(totals[id] || 0); });
    var matRows = Object.keys(totals).sort().map(function (id) { var v = matValueOf(id); return [matNameCell(ITEMS[id] || ("材料 " + id)), String(totals[id]), v == null ? '待补' : (v + ' 理智'), v == null ? '待补' : (Math.round(v * Number(totals[id]) * 10) / 10) + ' 理智']; });
    var ranked = OPS.filter(function (o) { return o.rarity >= 4 && (starFilter === "all" || Number(o.rarity) === Number(starFilter)); }).map(function (o) { var tt = costTotals(o, kind); var cost = 0, miss = 0; Object.keys(tt).forEach(function (id) { var v = matValueOf(id); if (v == null) miss += tt[id]; else cost += v * tt[id]; }); return { name: o.name, rarity: o.rarity, qty: costQty(tt), cost: Math.round(cost * 10) / 10, miss: miss }; }).sort(function (a, b) { return b.cost - a.cost; }).slice(0, 12);
    var rankRows = ranked.map(function (x) { return [esc(x.name), String(x.qty), x.cost + ' 理智' + (x.miss ? '（部分待补）' : '')]; });
    return head + '<div class="ark-toolbar"><select data-ark-mat-cost-op>' + opNames.map(function (n) { return '<option value="' + esc(n) + '"' + (n === A.matCostOp ? " selected" : "") + '>' + esc(n) + '</option>'; }).join("") + '</select><select data-ark-mat-cost-kind>' + kinds.map(function (k) { return '<option value="' + k + '"' + (k === kind ? " selected" : "") + '>' + k + '</option>'; }).join("") + '</select><select data-ark-mat-cost-star>' + stars.map(function (x) { return '<option value="' + x[0] + '"' + (String(starFilter) === x[0] ? " selected" : "") + '>' + x[1] + '</option>'; }).join("") + '</select><span class="ark-muted">' + (op ? esc(op.name) + ' ' + esc(kind) + '：' + qty + ' 件材料 / 参考 ' + (Math.round(sanity * 10) / 10) + ' 理智' + (missing ? '（' + missing + ' 件价值待补）' : '') : '') + '</span></div>' +
      (matRows.length ? table(["材料", "数量", "参考单价", "参考总价值"], matRows) : '<div class="ark-card">该目标暂无材料数据（待补）</div>') +
      (function () {
        var pool = OPS.filter(function (o) { return o.rarity >= 4 && (starFilter === "all" || Number(o.rarity) === Number(starFilter)); });
        function kindCost(o, kd) { var tt = costTotals(o, kd); var cost = 0, miss = 0; Object.keys(tt).forEach(function (id) { var v = matValueOf(id); if (v == null) miss += tt[id]; else cost += v * tt[id]; }); return { cost: cost, miss: miss, qty: costQty(tt) }; }
        var rarities = [4, 5, 6].filter(function (r) { return starFilter === "all" || Number(starFilter) === r; }).map(function (r) {
          var arr = pool.filter(function (o) { return Number(o.rarity) === r; }).map(function (o) { return kindCost(o, kind); });
          var avg = arr.length ? arr.reduce(function (a, x) { return a + x.cost; }, 0) / arr.length : 0;
          var missN = arr.filter(function (x) { return x.miss > 0; }).length;
          return { label: r + '★', count: arr.length, avg: avg, missN: missN };
        });
        var maxAvg = Math.max.apply(null, rarities.map(function (x) { return x.avg; })) || 1;
        var starBars = rarities.map(function (x) {
          var pct = Math.max(0, Math.round(x.avg / maxAvg * 100));
          return '<div class="cost-bar-row"><span class="cost-bar-label">' + x.label + '<em>' + x.count + ' 人</em></span><span class="cost-bar-track"><span class="cost-bar-fill" style="width:' + pct + '%"></span></span><span class="cost-bar-val">均 ' + (Math.round(x.avg * 10) / 10) + ' 理智' + (x.missN ? '（' + x.missN + ' 人部分待补）' : '') + '</span></div>';
        }).join("");
        var elites = ["精一", "精二"].map(function (kd) {
          var arr = pool.map(function (o) { return kindCost(o, kd); });
          var avg = arr.length ? arr.reduce(function (a, x) { return a + x.cost; }, 0) / arr.length : 0;
          var total = arr.reduce(function (a, x) { return a + x.cost; }, 0);
          return { label: kd, avg: avg, total: total };
        });
        var maxE = Math.max.apply(null, elites.map(function (x) { return x.avg; })) || 1;
        var eliteBars = elites.map(function (x) {
          var pct = Math.max(0, Math.round(x.avg / maxE * 100));
          return '<div class="cost-bar-row"><span class="cost-bar-label">' + x.label + '</span><span class="cost-bar-track"><span class="cost-bar-fill ' + (x.label === kind ? "is-current" : "") + '" style="width:' + pct + '%"></span></span><span class="cost-bar-val">均 ' + (Math.round(x.avg * 10) / 10) + ' 理智 · 合计 ' + (Math.round(x.total)) + '</span></div>';
        }).join("");
        var specKinds = ["专一", "专二", "专三"];
        function specAvg(rar, kd) {
          var arr = pool.filter(function (o) { return Number(o.rarity) === rar; }).map(function (o) { return kindCost(o, kd); });
          return arr.length ? arr.reduce(function (a, x) { return a + x.cost; }, 0) / arr.length : 0;
        }
        var specRows = [4, 5, 6].map(function (r) {
          var cnt = pool.filter(function (o) { return Number(o.rarity) === r; }).length;
          return [r + '★', String(cnt)].concat(specKinds.map(function (kd) {
            var v = specAvg(r, kd); var txt = (Math.round(v * 10) / 10) + ' 理智';
            return kd === kind ? '<b style="color:var(--accent)">' + txt + '</b>' : txt;
          }));
        });
        var side = '<div class="ark-card cost-chart-card"><h3 class="home-sec">星级分布（' + esc(kind) + ' 平均参考花费）</h3>' + starBars +
          '<p class="ark-note">按 4★ / 5★ / 6★ 统计当前目标（' + esc(kind) + '）的平均材料参考理智花费；人数为该星级已收录干员数。</p></div>' +

          '<div class="ark-card cost-chart-card"><h3 class="home-sec">不同精英化（平均参考花费）</h3>' + eliteBars +
          '<p class="ark-note">精一 / 精二为全干员平均材料参考花费；高亮条为当前所选目标。不含龙门币、经验与强度收益。</p></div>';
        return '<div class="ark-cost-layout"><div class="ark-cost-rank"><h3 class="home-sec">' + esc((starFilter === "all" ? "" : starFilter + "★ ")) + esc(kind) + ' 材料参考花费排行（前 12）</h3>' + table(["干员", "材料件数", "参考理智花费"], rankRows) + '</div><div class="ark-cost-side">' + side + '</div></div>' +
          '<p class="ark-note">参考花费 = 各材料参考理智价值 × 数量之和；不含龙门币、经验、技能 1–7 级与强度收益，高花费不等于弱，仅作培养成本参考。</p>';
      })();
  };
  R.pull = function () {
    var v = A.pull || {};
    var f = function (k, ph) { return '<label class="ark-pull-field">' + ph + '<input type="number" min="0" data-ark-pull="' + k + '" value="' + esc(String(v[k] == null ? 0 : v[k])) + '"></label>'; };
    return '<div class="ark-head"><h2>攒抽计算器</h2><span class="arch-en">PULL PLANNER</span></div><p class="plan-note">按当前合成玉、源石、寻访凭证和预计周收入估算可抽数、300 抽限定井进度与六星保底概率；纯本地计算。</p>' +
      '<div class="ark-pull-grid">' + f("jade", "合成玉") + f("originite", "源石（1 源石 = 180 玉）") + f("single", "单抽凭证") + f("ten", "十连凭证") + f("weekly", "每周预计合成玉") + f("weeks", "计划攒几周") + f("pity", "当前垫抽（距上次六星）") + '</div>' +
      '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="pull-calc">重新计算</button><span class="ark-muted">单抽券按 1 抽、十连券按 10 抽计；1 源石按 180 合成玉计</span></div><div id="ark-pull-result">' + pullResultHTML(v) + '</div>';
  };
  R.data = function () {
    return '<div class="ark-head"><h2>数据工具</h2><span class="arch-en">LOCAL DATA</span></div><p class="plan-note">明日方舟数据与终末地隔离：独立文件 arknights-data.js + 独立本地存储 ark_*；下方可导入/导出/清理本地 Box 与规划数据。</p>' +
      table(["项目", "数量 / 状态"], [["干员总数", String(OPS.length)], ["有基建技能干员", String(OPS.filter(function (o) { return o.base && o.base.length; }).length)], ["公招标签", String(TAGS.length)], ["公招 5★/6★ 干员", String(REC.length)], ["材料名称", String(Object.keys(ITEMS).length)], ["数据来源", esc(D.source || "PRTS")], ["本地 Box", A.box.length + " 名"]]) +
      '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="box-export">导出 Box</button><label class="btn-ghost ark-file">导入 Box<input type="file" data-ark-file="box" accept=".json,.txt,.csv"></label><button class="btn-ghost" type="button" data-ark-act="ark-clear-data">清空明日方舟本地数据</button></div>' +
      '<h3 class="home-sec">森空岛账号信息（理智 / 基建）</h3><div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="ark-info-load">读取森空岛理智与基建</button></div><div id="ark-info-box" class="ark-card">登录森空岛并同步后，可读取明日方舟当前理智与基建房间/干员信息。</div>' +
      '<p class="ark-note">未公开或未收录数据统一标“待补”，不编造；终末地模块数据不受影响。</p>';
  };
  function arkGachaSummaryHTML(s) {
    s = s || {}; var pools = s.pools || {}, sixPools = s.sixPools || {};
    var rows = Object.keys(pools).sort(function (a, b) { return pools[b] - pools[a]; }).map(function (k) { return '<tr><td>' + esc(k) + '</td><td>' + pools[k] + '</td><td>' + (sixPools[k] || 0) + '</td></tr>'; }).join("");
    return '<div class="ark-table-wrap"><table class="ark-table"><thead><tr><th>统计项</th><th>结果</th></tr></thead><tbody>' +
      '<tr><td>已记录抽数</td><td>' + esc(String(s.total == null ? "待补" : s.total)) + '</td></tr>' +
      '<tr><td>六星数量</td><td>' + esc(String(s.six == null ? "待补" : s.six)) + '</td></tr>' +
      '<tr><td>六星出率</td><td>' + esc(String(s.rate == null ? "待补" : s.rate + "%")) + '</td></tr>' +
      '<tr><td>平均出货抽数</td><td>' + esc(String(s.avg == null ? "待补" : s.avg)) + '</td></tr>' +
      '<tr><td>当前保底进度</td><td>' + esc(s.pity == null ? "待补" : ("已连续 " + s.pity + " 抽未出六星")) + '</td></tr>' +
      '<tr><td>UP 分布</td><td>' + esc(s.upNote || "接口抽卡记录不含 UP 标记，UP 分布待补") + '</td></tr></tbody></table></div>' +
      (rows ? '<h3 class="home-sec">卡池分布（已记录）</h3><div class="ark-table-wrap"><table class="ark-table"><thead><tr><th>卡池</th><th>抽数</th><th>六星</th></tr></thead><tbody>' + rows + '</tbody></table></div>' : '') +
      '<p class="ark-note">抽卡数据来自森空岛官方寻访记录接口；仅显示接口仍能返回的记录，历史抽卡可能缺失；不保存/不上传原始记录。</p>';
  }
  function arkGachaSid() {
    var sid = "";
    try { sid = sessionStorage.getItem("ef_skland_sid") || ""; } catch (e) {}
    if (!sid) { try { sid = crypto.randomUUID(); } catch (e) { sid = "ark-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 12); } try { sessionStorage.setItem("ef_skland_sid", sid); } catch (e) {} }
    return sid;
  }
  function loadArkGacha() {
    var br = window.__SKLAND_BRIDGE__;
    var el = document.getElementById("ark-gacha-result"); if (!el) return;
    if (!br || !br.loggedIn()) { el.innerHTML = '请先登录账户'; return; }
    var tok = br.rememberToken ? br.rememberToken() : "";
    if (!tok) { el.innerHTML = '请先登录账户（请重新同步一次森空岛，以启用自动抽卡记录）'; return; }
    el.textContent = "正在从森空岛读取抽卡记录…";
    fetch(br.apiBase() + "/gacha", { method: "POST", headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Session-Id": arkGachaSid() }, body: JSON.stringify({ game: "arknights", token: tok }) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok || j.error) throw new Error(j.error || "读取失败"); return j; });
    }).then(function (j) { el.innerHTML = arkGachaSummaryHTML(j.summary || {}); }).catch(function (e) {
      var msg = (e && e.message) || "读取失败"; el.textContent = /登录|令牌|LOGIN/.test(msg) ? "请先登录账户" : msg;
    });
  }
  var FUN_PROF = { WARRIOR: "近卫", TANK: "重装", SNIPER: "狙击", CASTER: "术师", MEDIC: "医疗", SUPPORT: "辅助", PIONEER: "先锋", SPECIAL: "特种" };
  function funText(v) {
    return String(v == null ? "" : v)
      .replace(/<@[^>]*>/g, "")
      .replace(/<color=[^>]*>/g, "")
      .replace(/<\/color>/g, "")
      .replace(/<\/>/g, "")
      .replace(/<[^>]+>/g, "")
      .replace(/\\n/g, "\n")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
  }
  function funSafe(v) { return esc(v == null ? "" : String(v)); }
  function funSrc(url) {
    var u = String(url || "").trim(); if (!u) return "";
    if (/^data:/i.test(u) || /^images\//i.test(u)) return u;
    if (/^https?:\/\//i.test(u)) return "https://wsrv.nl/?url=" + encodeURIComponent(u.replace(/^https?:\/\//i, ""));
    return u;
  }
  function funImg(url, cls) {
    if (!url) return "";
    return '<img class="' + (cls || "fun-ico") + '" src="' + funSafe(funSrc(url)) + '" alt="" loading="lazy" onerror="this.style.display=\'none\'">';
  }
  function funSectionDesc(text) { return text ? '<div class="fun-desc">' + funSafe(funText(text)).replace(/\n/g, "<br>") + '</div>' : ""; }
  function funTime(v) {
    var n = Number(v); if (!isFinite(n) || n <= 0) return "";
    var d = new Date(n < 1e12 ? n * 1000 : n);
    try { return d.toLocaleString("zh-CN", { hour12: false, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }); } catch (e) { return d.toISOString().slice(0, 16).replace("T", " "); }
  }
  var FUN_TITLE_KEYS = [["COIN", "资金管理"], ["KILL", "补救能力"], ["DAMAGE", "领袖挑战"], ["BOND", "盟约理解"], ["CHAR", "人力调度"], ["EQUIP", "装备活用"]];
  function fetchFunPersonal(force) {
    if (A.funPersonalLoading) return;
    var br = window.__SKLAND_BRIDGE__;
    if (!br || !br.loggedIn || !br.loggedIn() || !br.rememberToken || !br.rememberToken()) {
      A.funPersonalError = "请先登录森空岛账号并同步，登录后这里会显示你自己的卫戍协议生涯与对战记录。"; A.funPersonalTried = true; if (A.view === "fun") render(A.view); return;
    }
    A.funPersonalLoading = true; A.funPersonalError = ""; A.funPersonalTried = true;
    if (A.view === "fun") render(A.view);
    var body = { token: br.rememberToken(), uid: A.funUid || "", seasonId: "act3autochess" };
    fetch(br.apiBase() + "/ark-garrison", { method: "POST", headers: { "Content-Type": "application/json", "Accept": "application/json", "X-Session-Id": arkGachaSid() }, body: JSON.stringify(body) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok || j.ok === false) throw new Error(j.error || ("HTTP " + r.status)); return j; });
    }).then(function (j) {
      A.funPersonal = j; A.funPersonalLoading = false; A.funUid = j.uid || A.funUid; A.funPersonalName = j.name || j.uid || "";
      if (A.view === "fun") render(A.view);
    }).catch(function (e) {
      A.funPersonalLoading = false; A.funPersonalError = "读取个人卫戍数据失败：" + ((e && e.message) || e); if (A.view === "fun") render(A.view);
    });
  }
  function funPersonalHTML(F) {
    var p = A.funPersonal;
    var logged = !!(window.__SKLAND_BRIDGE__ && window.__SKLAND_BRIDGE__.loggedIn && window.__SKLAND_BRIDGE__.loggedIn());
    if (A.funPersonalLoading) return '<div class="fun-personal"><div class="ark-card">正在从森空岛读取你的卫戍协议数据…</div></div>';
    if (A.funPersonalError || !p) {
      return '<div class="fun-personal"><div class="ark-card"><b>我的对战数据</b><p class="ark-note" style="margin:6px 0">' + esc(A.funPersonalError || "登录森空岛后读取你自己的卫戍协议生涯与对战记录。") + '</p><div class="ark-toolbar">' + (logged ? '<button class="btn-ghost" type="button" data-ark-act="fun-personal-refresh">重新读取</button>' : '<button class="btn-ghost" type="button" data-ark-login="1">登录森空岛</button><button class="btn-ghost" type="button" data-ark-act="fun-personal-refresh">登录后刷新数据</button>') + '</div></div></div>';
    }
    var career = p.career || {}; var recs = p.records || [];
    var success = recs.filter(function (r) { return r.completeState === true || r.completeState === 1; }).length;
    var trophies = recs.map(function (r) { return Number(r.trophyAfter != null ? r.trophyAfter : r.trophyBefore); }).filter(function (n) { return isFinite(n); });
    var bestT = trophies.length ? Math.max.apply(null, trophies) : null;
    var kills = recs.reduce(function (n, r) { return n + (Number(r.killCnt) || 0); }, 0);
    var stratMap = {}, bondMap = {}, charMap = {}, itemMap = {};
    (F.strategies || []).forEach(function (x) { stratMap[x.strategyId] = x; });
    (F.bonds || []).forEach(function (x) { bondMap[x.bondId] = x; });
    (F.chars || []).forEach(function (x) { charMap[x.charId] = x; });
    (F.items || []).forEach(function (x) { itemMap[x.itemId] = x; });
    var badges = (career.bandBadges || []).map(function (b) { var st = stratMap[b.id] || {}; return '<span class="fun-personal-badge">' + funImg(st.iconLocal || st.iconUrl || b.badgeUrl, "fun-badge-ico") + '<span>' + funSafe(st.name || b.id) + (b.masterVictor ? ' · 大师' : '') + '</span></span>'; }).join("");
    var tc = career.titleTypeCnt || {}; var titleStats = FUN_TITLE_KEYS.map(function (x) { var v = Number(tc[x[0]] || 0); return '<div class="fun-title-row"><span>' + x[1] + '</span><b>' + v + '</b></div>'; }).join("");
    var titlesHtml = ["normalTitles", "specialTitles"].map(function (k) {
      var arr = career[k]; if (!Array.isArray(arr) || !arr.length) return "";
      return '<div class="fun-block"><h4>' + (k === "normalTitles" ? "称号" : "趣味称号") + '</h4><div class="fun-tags">' + arr.map(function (t) { return '<span class="fun-tag">' + funSafe(t.name) + (t.count != null ? " ×" + funSafe(t.count) : "") + '</span>'; }).join("") + '</div></div>';
    }).join("");
    var scalar = Object.keys(career).filter(function (k) { var v = career[k]; return (typeof v === "number" || typeof v === "string") && v !== "" && v !== null && !/^(name|uid|season|activity)$/i.test(k); }).map(function (k) { return '<span class="fun-kv"><em>' + funSafe(k) + '</em><b>' + funSafe(career[k]) + '</b></span>'; }).join("");
    var cards = recs.map(function (r, idx) {
      var ok = r.completeState === true || r.completeState === 1; var unknown = r.completeState == null;
      var st = stratMap[r.bandId] || {};
      var squad = (r.chessSquad || []).map(function (op) {
        var c = charMap[op.charId] || {}; var sk = (c.skills || []).find(function (s) { return s.skillId === op.skillId; }) || {};
        var md = (c.modules || []).find(function (m) { return m.moduleId === op.moduleId; }) || {};
        var eq = (op.equips || []).map(function (e) { var it = itemMap[e.itemId || e.equipId || e] || {}; return funSafe(it.name || e.itemId || e.equipId || ""); }).filter(Boolean).join("、");
        return '<span class="fun-op" title="' + funSafe((sk.name || "") + " " + (md.name || "") + (eq ? " · " + eq : "")) + '">' + funImg(c.avatarLocal || c.avatarUrl || op.avatarUrl, "fun-op-ava") + '<span>' + funSafe(c.name || op.charId) + '</span></span>';
      }).join("");
      var bonds = (r.bondInfo || []).map(function (b) { var bd = bondMap[b.bondId] || {}; return '<span class="fun-tag">' + funSafe(bd.name || b.bondId) + (b.layer != null ? " 层" + funSafe(b.layer) : "") + (b.activate ? " · 激活" : "") + '</span>'; }).join("");
      return '<details class="fun-card fun-record"><summary>' + ((st.iconLocal || st.iconUrl) ? funImg(st.iconLocal || st.iconUrl, "fun-strategy-ico") : '') +
        '<span class="fun-card-main"><b>' + (unknown ? "结果未知" : ok ? "模拟成功" : "模拟中断") + ' · ' + funSafe(r.modeType || "模式") + ' / ' + funSafe(r.modeDifficulty || "难度") + '</b>' +
        '<em>' + funSafe(funTime(r.gameEndTs) || "时间未知") + (r.passRound != null ? " · 回合 " + funSafe(r.passRound) : "") + ' · 击杀 ' + funSafe(r.killCnt != null ? r.killCnt : "—") + ' · 奖杯 ' + funSafe(r.trophyBefore != null ? r.trophyBefore : "—") + '→' + funSafe(r.trophyAfter != null ? r.trophyAfter : "—") + '</em></span></summary>' +
        '<div class="fun-card-body"><div class="fun-block"><h4>策略</h4><div class="fun-tags">' + (st.name ? '<span class="fun-tag">' + funSafe(st.name) + '</span>' : '<span class="fun-note">未记录</span>') + '</div></div>' +
        '<div class="fun-block"><h4>干员（' + (r.chessSquad || []).length + '）</h4><div class="fun-ops">' + (squad || '<span class="fun-note">无</span>') + '</div></div>' +
        (bonds ? '<div class="fun-block"><h4>盟约</h4><div class="fun-tags">' + bonds + '</div></div>' : '') +
        '<div class="fun-block"><h4>其他</h4><div class="fun-kv-grid"><span class="fun-kv"><em>消耗金币</em><b>' + funSafe(r.coinCost != null ? r.coinCost : "—") + '</b></span><span class="fun-kv"><em>同步次数</em><b>' + funSafe(r.syncCnt != null ? r.syncCnt : "—") + '</b></span><span class="fun-kv"><em>版本</em><b>' + funSafe(r.versionId || "—") + '</b></span><span class="fun-kv"><em>赛季</em><b>' + funSafe(r.activityId || p.seasonId || "—") + '</b></span></div></div>' +
        '</div></details>';
    }).join("");
    return '<div class="fun-personal"><div class="ark-card fun-personal-head"><div><b>我的卫戍协议数据</b><span>' + funSafe(p.name || p.uid || "") + ' · UID ' + funSafe(p.uid || "") + ' · 赛季 ' + funSafe(p.seasonId || "act3autochess") + '</span></div><div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="fun-personal-refresh">刷新</button></div></div>' +
      '<div class="ark-mastery-summary"><div class="ark-card"><span>对战记录</span><b>' + recs.length + ' 场</b><em>成功 ' + success + ' · 中断 ' + (recs.length - success) + '</em></div>' +
      '<div class="ark-card"><span>最高奖杯</span><b>' + (bestT == null ? "—" : bestT) + '</b><em>奖杯按最新战绩统计</em></div>' +
      '<div class="ark-card"><span>累计击杀</span><b>' + kills + '</b><em>记录内合计</em></div>' +
      '<div class="ark-card"><span>称号 / 徽章</span><b>' + (Array.isArray(career.normalTitles) ? career.normalTitles.length : 0) + ' / ' + (career.bandBadges || []).length + '</b><em>来自森空岛生涯数据</em></div></div>' +
      '<div class="fun-personal-grid"><div class="ark-card"><h3 class="home-sec">生涯徽章</h3><div class="fun-personal-badges">' + (badges || '<span class="fun-note">暂无徽章数据</span>') + '</div><div class="fun-title-stats">' + titleStats + '</div>' + titlesHtml + '</div>' +
      '<div class="ark-card"><h3 class="home-sec">生涯其他字段</h3><div class="fun-kv-grid">' + (scalar || '<span class="fun-note">暂无</span>') + '</div></div></div>' +
      '<h3 class="home-sec">对战记录（' + recs.length + '）</h3>' + (cards || '<div class="ark-card">暂无对战记录</div>') + '</div>';
  }
  var funCharReturn = null, funCurrentDetail = null;
  function funCharModalHTML(c) {
    var pn = FUN_PROF[c.charProfession] || c.charProfession || "—";
    var photo = c.halfBodyLocal || c.halfBodyUrl || c.avatarLocal || c.avatarUrl || "";
    var F0 = window.__ARK_FUN__ || {}; var bondById = {}; (F0.bonds || []).forEach(function (b) { bondById[b.bondId] = b; });
    var bondRow = '<div class="fun-char-bonds fun-char-bonds-modal"><span class="fun-note">盟约：</span>' + funBondChips(c.bonds, bondById) + '</div>';
    var traits = (c.traits || []).slice().sort(function (a, b) { return Number(a.mergeLevel || 0) - Number(b.mergeLevel || 0); });
    var adv = traits.length ? traits.map(function (t) {
      var lv = Number(t.mergeLevel || 0);
      var stage = lv <= 0 ? "不进阶" : (lv === 1 ? "进阶" : "进阶 " + lv);
      return '<div class="fun-adv-tier"><div class="fun-adv-head"><b>' + funSafe(stage) + '</b></div>' + funSectionDesc(t.traitDesc) + '</div>';
    }).join("") : '<p class="fun-note">暂无进阶效果数据</p>';
    return '<div class="modal-box fun-char-modal-box"><button class="modal-close" type="button" data-ark-fun-char-close="1" aria-label="关闭">关闭</button>' +
      '<div class="fun-char-detail-head"><h3>' + funSafe(c.name) + '</h3><p class="fun-note">' + funSafe(pn) + ' · 商店 ' + funSafe(c.shopLevel) + ' 级 · 售价 ' + funSafe(c.purchasePrice) + '</p></div>' +
      bondRow +
      '<div class="fun-char-photo-wrap">' + funImg(photo, "fun-char-photo") + '</div>' +
      '<h4 class="fun-detail-h">进阶</h4><div class="fun-adv-list">' + adv + '</div></div>';
  }
  function openFunChar(charId, keepReturn) {
    var F = window.__ARK_FUN__; if (!F) return;
    var c = (F.chars || []).find(function (x) { return String(x.charId) === String(charId); }); if (!c) return;
    var m = document.getElementById("ark-fun-char-modal"); if (!m) return;
    if (!keepReturn) funCharReturn = null;
    funCurrentDetail = { kind: "char", id: charId };
    m.innerHTML = funCharModalHTML(c); m.hidden = false;
  }
  function closeFunChar() {
    var m = document.getElementById("ark-fun-char-modal"); if (!m) return;
    if (funCharReturn) { var r = funCharReturn; funCharReturn = null; if (r.kind === "bond") { openFunDetail("bond", r.id); return; } }
    funCurrentDetail = null; m.hidden = true;
  }
  function openFunDetail(kind, id) {
    var F = window.__ARK_FUN__; if (!F) return;
    var m = document.getElementById("ark-fun-char-modal"); if (!m) return;
    funCurrentDetail = { kind: kind, id: id };
    var title = "", ico = "", meta = "", body = "", raw = null;
    if (kind === "item") {
      var it = (F.items || []).find(function (x) { return String(x.itemId) === String(id); }); if (!it) return;
      title = it.name || "道具"; ico = it.iconLocal || it.iconUrl; meta = "商店 " + (it.shopLevel != null ? it.shopLevel : "—") + " 级 · 价格 " + (it.purchasePrice != null ? it.purchasePrice : "—") + (it.cannotPurchase ? " · 不可购买" : ""); body = funSectionDesc(it.effectDesc); raw = it;
    } else if (kind === "strategy") {
      var st = (F.strategies || []).find(function (x) { return String(x.strategyId) === String(id); }); if (!st) return;
      title = st.name || "策略"; ico = st.iconLocal || st.iconUrl; meta = "发起人：" + (st.initiatorName || "—") + " · 生命 " + (st.hp != null ? st.hp : "—"); body = funSectionDesc(st.effect); raw = st;
    } else if (kind === "bond") {
      var b = (F.bonds || []).find(function (x) { return String(x.bondId) === String(id); }); if (!b) return;
      title = b.name || "盟约"; ico = b.iconLocal || b.iconUrl; meta = (b.bondType === 1 ? "核心盟约" : b.bondType === 2 ? "附加盟约" : "羁绊") + " · 激活 " + (b.activeCount != null ? b.activeCount : "—") + " 人";
      var cmap = {}; (F.chars || []).forEach(function (x) { cmap[x.charId] = x; });
      var bc = funBondMembers(b);
      var members = bc.map(function (c) { var ch = cmap[c.charId] || {}; var name = c.name || ch.name || c.charId || ""; return '<button type="button" class="fun-op fun-op-btn" data-ark-fun-jump-char="' + funSafe(c.charId) + '">' + funImg(ch.avatarLocal || c.avatarLocal || c.avatarUrl, "fun-op-ava") + '<span>' + funSafe(name) + '</span></button>'; }).join("");
      body = funSectionDesc(b.effect) + (members ? '<div class="fun-block"><h4>相关干员（' + bc.length + '）· 点击干员查看</h4><div class="fun-ops">' + members + '</div></div>' : ""); raw = b;
    } else return;
    m.innerHTML = '<div class="modal-box fun-char-modal-box"><button class="modal-close" type="button" data-ark-fun-char-close="1" aria-label="关闭">关闭</button>' +
      '<div class="fun-detail-top">' + (ico ? funImg(ico, "fun-detail-ico") : '') + '<div><h3>' + funSafe(title) + '</h3><p class="fun-note">' + funSafe(meta) + '</p></div></div>' +
      '<div class="fun-card-body fun-detail-body">' + body + '</div>' +
      '</div>';
    m.hidden = false;
  }

  function funTierHTML(kind, max) {
    var F = window.__ARK_FUN__ || {}; var arr = kind === "chars" ? (F.chars || []) : (F.items || []);
    var counts = {}; arr.forEach(function (x) { var t = Number(x.shopLevel); if (t) counts[t] = (counts[t] || 0) + 1; });
    var total = arr.length;
    var btns = '<button class="btn-ghost' + (A.funTier === "all" ? " is-active" : "") + '" type="button" data-ark-fun-tier="all">全部 ' + total + '</button>';
    for (var i = 1; i <= max; i++) btns += '<button class="btn-ghost' + (String(A.funTier) === String(i) ? " is-active" : "") + '" type="button" data-ark-fun-tier="' + i + '">' + i + ' 阶 ' + (counts[i] || 0) + '</button>';
    return '<div class="fun-tier-row"><span class="fun-tier-label">阶层分布</span>' + btns + '</div>';
  }
  var arkFunDataLoading = false;
  function loadArkFunData() {
    if (window.__ARK_FUN__ || arkFunDataLoading) return;
    arkFunDataLoading = true;
    var sc = document.createElement("script");
    sc.src = "arknights-fun-data.js?v=20261225b";
    sc.onload = function () { arkFunDataLoading = false; if (A.view === "fun") render("fun"); };
    sc.onerror = function () { arkFunDataLoading = false; var root = document.getElementById("ark-root-fun"); if (root) root.innerHTML = '<div class="ark-head"><h2>趣味数据</h2><span class="arch-en">森空岛 · 卫戍协议</span></div><div class="ark-card">趣味数据加载失败，请刷新重试。</div>'; };
    document.body.appendChild(sc);
  }
  function funStrategyType(x) {
    var F = window.__ARK_FUN__ || {}; var txt = String((x && x.effect) || "");
    return (F.bonds || []).some(function (b) { return b.name && txt.indexOf("【" + b.name + "】") >= 0; }) ? "bond" : "general";
  }
  function funBondMembers(b) {
    var F = window.__ARK_FUN__ || {}; var out = [], seen = {};
    var byId = {}; (F.chars || []).forEach(function (c) { byId[c.charId] = c; });
    function push(c) {
      if (!c || !c.charId || seen[c.charId]) return;
      seen[c.charId] = 1;
      var cm = byId[c.charId] || {};
      out.push({ charId: c.charId, name: c.name || cm.name || c.charId || "", avatarLocal: cm.avatarLocal || c.avatarLocal, avatarUrl: cm.avatarUrl || c.avatarUrl });
    }
    (b.chars || []).forEach(push);
    (F.chars || []).forEach(function (c) { if ((c.bonds || []).some(function (x) { return String(x.bondId) === String(b.bondId); })) push(c); });
    return out;
  }
  function funBondChips(bonds, bondById) {
    var arr = bonds || []; if (!arr.length) return '<span class="fun-note">无盟约</span>';
    return arr.map(function (b) {
      var info = bondById[b.bondId] || {}; var name = b.name || info.name || b.bondId || "";
      var ico = info.iconLocal || info.iconUrl || b.iconUrl || "";
      return '<span class="fun-char-bond">' + (ico ? funImg(ico, "fun-bond-mini") : '') + '<span>' + funSafe(name) + '</span></span>';
    }).join("");
  }
  var arkGalleryLoading = false;
  function loadArkGalleryData(cb, force) {
    if (window.__ARK_GALLERY__ && !force) { if (cb) cb(); return; }
    if (arkGalleryLoading) return; arkGalleryLoading = true;
    var sc = document.createElement("script"); sc.src = "arknights-gallery-data.js?v=20261225g" + (force ? "&t=" + Date.now() : "");
    sc.onload = function () { arkGalleryLoading = false; if (A.view === "gallery") render("gallery"); };
    sc.onerror = function () { arkGalleryLoading = false; if (A.view === "gallery") render("gallery"); };
    document.body.appendChild(sc);
  }
  function arkGalleryFlat() {
    var G = window.__ARK_GALLERY__; if (!G) return [];
    var out = [];
    (G.groups || []).forEach(function (g, gi) { (g.items || []).forEach(function (it, ii) { out.push({ group: g.name, type: g.type || "side", gi: gi, ii: ii, alt: it.a || "", thumb: it.t || "", full: it.f || it.t || "" }); }); });
    return out;
  }
  var arkPrtsGalleryLoading = false, arkPrtsSeq = 0;
  var arkGalleryView = { list: [], idx: 0 };
  function arkGalleryModalHTML() {
    var v = arkGalleryView; var x = v.list[v.idx]; if (!x) return "";
    var gm = document.getElementById("ark-gallery-modal"); if (!gm) return "";
    gm.innerHTML = '<div class="modal-box gallery-modal-box"><button class="modal-close" type="button" data-ark-gallery-close="1">关闭</button>' +
      '<h3>' + esc(x.group) + ' <small class="gallery-count">' + (v.idx + 1) + ' / ' + v.list.length + '</small></h3>' +
      '<div class="gallery-stage"><button class="gallery-nav gallery-prev" type="button" data-ark-gallery-prev="1" aria-label="上一张">‹</button>' +
      '<div class="gallery-big"><img src="' + esc(x.full || x.thumb) + '" alt="' + esc(x.alt || "") + '" onerror="this.onerror=null;this.src=\'' + esc(x.thumb || "") + '\'"></div>' +
      '<button class="gallery-nav gallery-next" type="button" data-ark-gallery-next="1" aria-label="下一张">›</button></div>' +
      '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-gallery-prev="1">‹ 上一张</button><button class="btn-ghost" type="button" data-ark-gallery-next="1">下一张 ›</button><a class="btn-ghost" href="' + esc(x.full || x.thumb) + '" target="_blank" rel="noopener noreferrer">打开原图 ↗</a><a class="btn-ghost" href="https://prts.wiki/w/%E5%89%A7%E6%83%85%E8%B5%84%E6%BA%90%E6%A6%82%E8%A7%88" target="_blank" rel="noopener noreferrer">来源：PRTS 剧情资源概览 ↗</a></div></div>';
    return gm.innerHTML;
  }
  function arkGalleryOpenAt(idx) {
    var v = arkGalleryView; if (!v.list.length) return;
    v.idx = ((idx % v.list.length) + v.list.length) % v.list.length;
    var gm = document.getElementById("ark-gallery-modal"); if (!gm) { gm = document.createElement("div"); gm.id = "ark-gallery-modal"; gm.className = "modal"; gm.hidden = true; document.body.appendChild(gm); }
    arkGalleryModalHTML(); gm.hidden = false;
  }
  function arkPrtsClassify(name) { if (/傀影与猩红孤钻|水月与深蓝之树|沙中之火|探索者的银凇止境|萨卡兹的无终奇语|岁的界园志异|沉沦者的黑流树海|集成战略|肉鸽/.test(name)) return ""; return /第.*章|主线|主题曲/.test(name) ? "main" : "side"; }
  function arkPrtsParseHtml(html) {
    var doc = null; try { doc = new DOMParser().parseFromString(html, "text/html"); } catch (e) { return null; }
    if (!doc) return null;
    var out = [], cur = null;
    var nodes = doc.querySelectorAll("h1,h2,h3,h4,h5,img");
    Array.prototype.forEach.call(nodes, function (el) {
      if (/^H[1-5]$/.test(el.tagName)) {
        var name = String(el.textContent || "").replace(/\[编辑\]/g, "").trim();
        if (!name || name === "目录") { cur = null; return; }
        var typ = arkPrtsClassify(name);
        if (!typ) { cur = null; return; }
        cur = { name: name, type: typ, items: [] }; out.push(cur);
      } else if (cur) {
        var src = el.getAttribute("data-src") || el.getAttribute("src") || "";
        if (!src) return;
        if (src.indexOf("//") === 0) src = "https:" + src;
        else if (src.charAt(0) === "/") src = "https://prts.wiki" + src;
        if (!/\.(png|jpg|jpeg|webp)/i.test(src)) return;
        var full = src.replace(/\/thumb\//, "/").replace(/\/\d+px-[^/]+$/, "");
        cur.items.push({ a: el.getAttribute("alt") || "", t: src, f: full });
      }
    });
    var groups = out.map(function (g) { var seen = {}, items = []; g.items.forEach(function (it) { var k = it.t; if (seen[k]) return; seen[k] = 1; items.push(it); }); return { name: g.name, type: g.type, items: items }; }).filter(function (g) { return g.items.length; });
    if (!groups.length) return null;
    return { source: "PRTS 剧情CG（实时同步）", url: "https://prts.wiki/", generated: new Date().toLocaleString("zh-CN", { hour12: false }), groups: groups, live: true };
  }
  function arkPrtsJsonp(title, cb) {
    var seq = ++arkPrtsSeq; var cbn = "__arkPrtsCb" + seq; var done = false;
    function finish(res) { if (done) return; done = true; try { delete window[cbn]; } catch (e) {} var sc = document.getElementById("ark-prts-" + seq); if (sc) sc.remove(); cb(res); }
    window[cbn] = function (j) { finish(j); };
    var sc = document.createElement("script"); sc.id = "ark-prts-" + seq;
    sc.src = "https://prts.wiki/api.php?action=parse&page=" + encodeURIComponent(title) + "&prop=text&format=json&formatversion=2&origin=*&callback=" + cbn;
    sc.onerror = function () { finish(null); };
    sc.onload = function () { setTimeout(function () { finish(null); }, 1500); };
    document.body.appendChild(sc);
    setTimeout(function () { finish(null); }, 8000);
  }
  function fetchPrtsGallery(force) {
    if (arkPrtsGalleryLoading) return;
    if (A.galleryLiveTried && !force) return;
    A.galleryLiveTried = true; arkPrtsGalleryLoading = true;
    var titles = ["剧情资源概览", "剧情CG一览", "剧情CG", "回忆画集"];
    var i = 0;
    function next() {
      if (i >= titles.length) { arkPrtsGalleryLoading = false; A.galleryLiveMsg = "PRTS 实时同步失败（可能被网络拦截），当前显示本地快照"; if (A.view === "gallery") render("gallery"); return; }
      var title = titles[i++];
      arkPrtsJsonp(title, function (j) {
        var html = j && j.parse && j.parse.text ? (typeof j.parse.text === "string" ? j.parse.text : j.parse.text["*"]) : "";
        var parsed = html ? arkPrtsParseHtml(html) : null;
        if (parsed) {
          window.__ARK_GALLERY__ = parsed; arkPrtsGalleryLoading = false; A.galleryLiveMsg = "PRTS 实时同步成功：" + parsed.groups.length + " 个活动分组 / " + parsed.groups.reduce(function (n, g) { return n + g.items.length; }, 0) + " 张";
          A.galleryGroup = "all"; A.galleryLimit = 48; if (A.view === "gallery") render("gallery");
        } else next();
      });
    }
    next();
  }
  R.gallery = function () {
    if (!window.__ARK_GALLERY__) { loadArkGalleryData(); return '<div class="ark-head"><h2>插图册</h2><span class="arch-en">EVENT GALLERY</span></div><div class="ark-card">正在加载活动插图数据…</div>'; }
    if (!A.galleryLiveTried) setTimeout(function () { fetchPrtsGallery(false); }, 100);
    var G = window.__ARK_GALLERY__; var groups = G.groups || [];
    var all = arkGalleryFlat();
    var q = (A.galleryQ || "").trim().toLowerCase();
    var grp = A.galleryGroup || "all"; var gt = A.galleryType || "all";
    var list = all.filter(function (x) {
      if (gt !== "all" && x.type !== gt) return false;
      if (grp !== "all" && x.group !== grp) return false;
      if (q && (x.group + " " + x.alt).toLowerCase().indexOf(q) < 0) return false;
      return true;
    });
    var limit = Number(A.galleryLimit) || 48; var shown = list.slice(0, limit);
    var subGroups = groups.filter(function (g) { return gt === "all" || g.type === gt; });
    var opts = '<option value="all"' + (grp === "all" ? " selected" : "") + '>全部' + (gt === "main" ? "主线" : gt === "side" ? "支线" : "活动") + '（' + list.length + ' 张）</option>' + subGroups.map(function (g) { return '<option value="' + esc(g.name) + '"' + (grp === g.name ? " selected" : "") + '>' + esc(g.name) + '（' + g.items.length + '）</option>'; }).join("");
    var mainN = all.filter(function (x) { return x.type === "main"; }).length, sideN = all.filter(function (x) { return x.type === "side"; }).length;
    var cards = shown.map(function (x) { return '<button class="gallery-item" type="button" data-ark-gallery-img="' + x.gi + "|" + x.ii + '" title="' + esc(x.group) + '"><img loading="lazy" src="' + esc(x.thumb) + '" alt="' + esc(x.alt) + '"><span>' + esc(x.group) + '</span></button>'; }).join("");
    return '<div class="ark-head"><h2>插图册</h2><span class="arch-en">EVENT GALLERY</span></div>' +
      '<p class="plan-note">收录明日方舟活动剧情插图，已按 <b>主线 / 支线</b> 区分，并排除集成战略（肉鸽）图片；插图与剧情资源优先抓取 PRTS「剧情资源概览 / 剧情CG」，失败时显示本地快照；点击查看大图。共 ' + all.length + ' 张 · ' + groups.length + ' 个活动分组（主线 ' + mainN + ' 张 / 支线 ' + sideN + ' 张）。</p>' +
      '<div class="ark-toolbar"><button class="btn-ghost' + (gt === "all" ? " is-active" : "") + '" type="button" data-ark-gallery-type="all">全部</button><button class="btn-ghost' + (gt === "main" ? " is-active" : "") + '" type="button" data-ark-gallery-type="main">主线（' + mainN + '）</button><button class="btn-ghost' + (gt === "side" ? " is-active" : "") + '" type="button" data-ark-gallery-type="side">支线（' + sideN + '）</button><button class="btn-ghost" type="button" data-ark-gallery-refresh="1">刷新插图册</button></div>' +
      '<div class="ark-toolbar"><select data-ark-gallery-group>' + opts + '</select><input type="search" data-ark-gallery-q placeholder="搜索活动名…" value="' + esc(A.galleryQ || '') + '"><span class="ark-muted">显示 ' + Math.min(limit, list.length) + ' / ' + list.length + '</span></div>' +
      '<div class="gallery-grid">' + (cards || '<div class="ark-card">没有匹配的插图</div>') + '</div>' +
      (list.length > limit ? '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-gallery-more="1">加载更多（剩余 ' + (list.length - limit) + ' 张）</button></div>' : '') +
      '<p class="ark-note">来源：' + esc(G.source || "PRTS 剧情资源概览") + ' · 更新 ' + esc(G.generated || "") + (A.galleryLiveMsg ? ' · ' + esc(A.galleryLiveMsg) : (arkPrtsGalleryLoading ? ' · 正在尝试从 PRTS 实时同步最新插图…' : '')) + '；图片版权归鹰角网络所有，本站仅作索引外链展示。</p>';
  };
  R.voice = function () {
    setTimeout(function () {
      var root = document.getElementById("ark-root-voice");
      if (root && typeof window.__EF_RENDER_VOICE__ === "function") window.__EF_RENDER_VOICE__(root, "arknights");
    }, 0);
    return '<div class="ark-card">正在加载角色语音…</div>';
  };
  var arkEncyLoading = false, arkEncyTimer = null;
  function loadArkEnemyData(cb) {
    if (window.__ARK_ENEMY__) { if (cb) cb(); return; }
    if (arkEncyLoading) return; arkEncyLoading = true;
    var sc = document.createElement("script"); sc.src = "arknights-enemy-data.js?v=20261226c";
    sc.onload = function () { arkEncyLoading = false; if (A.view === "encyclopedia") render("encyclopedia"); };
    sc.onerror = function () { arkEncyLoading = false; if (A.view === "encyclopedia") render("encyclopedia"); };
    document.body.appendChild(sc);
  }
  R.encyclopedia = function () {
    if (!window.__ARK_ENEMY__) { loadArkEnemyData(); return '<div class="ark-head"><h2>百科全书</h2><span class="arch-en">ENEMY ENCYCLOPEDIA</span></div><div class="ark-card">正在加载敌人图鉴数据…</div>'; }
    var D = window.__ARK_ENEMY__; var all = D.items || [];
    var q = (A.encyQ || "").trim().toLowerCase(); var lv = A.encyLevel || "all";
    var list = all.filter(function (x) { if (lv !== "all" && x.level !== lv) return false; if (q && ((x.name || "") + " " + (x.index || "") + " " + (x.desc || "")).toLowerCase().indexOf(q) < 0) return false; return true; });
    var limit = Number(A.encyLimit) || 60; var shown = list.slice(0, limit);
    var lvLabel = { BOSS: "领袖", ELITE: "精英", NORMAL: "普通" };
    var cards = shown.map(function (x, i) {
      var img = "https://ghproxy.net/https://raw.githubusercontent.com/yuanyan3060/ArknightsGameResource/main/enemy/" + x.id + ".png";
      return '<button class="ency-card" type="button" data-ark-ency="' + esc(x.id) + '"><div class="ency-img"><img loading="lazy" src="' + esc(img) + '" alt="' + esc(x.name) + '" onerror="this.style.display=\'none\'"></div><div class="ency-body"><b>' + esc(x.name) + '</b><p>' + esc([x.index ? "编号 " + x.index : "", lvLabel[x.level] || x.level].filter(Boolean).join(" · ")) + ' · ' + esc((x.desc || "").slice(0, 60)) + '</p></div></div>';
    }).join("");
    return '<div class="ark-head"><h2>百科全书</h2><span class="arch-en">ENEMY ENCYCLOPEDIA</span></div>' +
      '<p class="plan-note">明日方舟敌人图鉴：收录敌方名称、编号、地位与描述，图片来自公开拆包资源仓库；支持按名称/描述搜索和按地位筛选。</p>' +
      '<div class="ark-toolbar"><select data-ark-ency-level><option value="all"' + (lv === "all" ? " selected" : "") + '>全部地位</option><option value="BOSS"' + (lv === "BOSS" ? " selected" : "") + '>领袖</option><option value="ELITE"' + (lv === "ELITE" ? " selected" : "") + '>精英</option><option value="NORMAL"' + (lv === "NORMAL" ? " selected" : "") + '>普通</option></select><input type="search" data-ark-ency-q placeholder="搜索敌人名称 / 编号 / 描述…" value="' + esc(A.encyQ || "") + '"><span class="ark-muted">显示 ' + Math.min(limit, list.length) + ' / ' + list.length + ' · 共 ' + all.length + ' 条</span></div>' +
      '<div class="ency-grid">' + (cards || '<div class="ark-card">没有匹配的敌人</div>') + '</div>' +
      (list.length > limit ? '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-ency-more="1">加载更多（剩余 ' + (list.length - limit) + '）</button></div>' : '') +
      '<p class="ark-note">来源：' + esc(D.source || "PRTS 敌方数据") + ' · 更新 ' + esc(D.generated || "") + '；图片仅作图鉴展示，版权归鹰角网络所有。</p>';
  };
  function openArkEnemyModal(id) {
    var D = window.__ARK_ENEMY__; if (!D) return; var x = (D.items || []).find(function (i) { return i.id === id; }); if (!x) return;
    var m = document.getElementById("ark-ency-modal"); if (!m) { m = document.createElement("div"); m.id = "ark-ency-modal"; m.className = "modal"; document.body.appendChild(m); }
    var img = "https://ghproxy.net/https://raw.githubusercontent.com/yuanyan3060/ArknightsGameResource/main/enemy/" + x.id + ".png";
    var lvLabel = { BOSS: "领袖", ELITE: "精英", NORMAL: "普通" };
    m.innerHTML = '<div class="modal-box ency-modal-box"><button class="modal-close" type="button" data-ark-ency-close="1">关闭</button><h3>' + esc(x.name) + '</h3><div class="ency-big"><img src="' + esc(img) + '" alt="' + esc(x.name) + '" onerror="this.style.display=\'none\'"></div><div class="ency-desc"><b>编号：</b>' + esc(x.index || "—") + ' · <b>地位：</b>' + esc(lvLabel[x.level] || x.level || "—") + (x.damage && x.damage.length ? ' · <b>伤害类型：</b>' + esc(x.damage.join(" / ")) : "") + '\n\n' + esc(x.desc || "") + (x.ability ? '\n\n<b>能力：</b>' + esc(x.ability) : "") + '</div></div>';
    m.hidden = false;
  }
  var arkStageLoading = false, arkStoryLoading = false;
  function loadArkStageData() {
    if (window.__ARK_STAGES__ || arkStageLoading) return; arkStageLoading = true;
    var sc = document.createElement("script"); sc.src = "arknights-stage-data.js?v=20261226c";
    sc.onload = function () { arkStageLoading = false; if (A.view === "stages") render("stages"); };
    sc.onerror = function () { arkStageLoading = false; if (A.view === "stages") render("stages"); };
    document.body.appendChild(sc);
  }
  function loadArkStoryData() {
    if (window.__ARK_STORY__ || arkStoryLoading) return; arkStoryLoading = true;
    var sc = document.createElement("script"); sc.src = "arknights-story-data.js?v=20261226c";
    sc.onload = function () { arkStoryLoading = false; if (A.view === "story") render("story"); };
    sc.onerror = function () { arkStoryLoading = false; if (A.view === "story") render("story"); };
    document.body.appendChild(sc);
  }
  function stageEnemyModal(id, name, img) {
    var m = document.getElementById("ark-stage-enemy-modal"); if (!m) { m = document.createElement("div"); m.id = "ark-stage-enemy-modal"; m.className = "modal"; document.body.appendChild(m); }
    m.innerHTML = '<div class="modal-box ency-modal-box"><button class="modal-close" type="button" data-ark-stage-enemy-close="1">关闭</button><h3>' + esc(name) + '</h3><div class="ency-big"><img src="' + esc(img) + '" alt="' + esc(name) + '" onerror="this.style.display=\'none\'"></div><div class="ark-toolbar"><a class="btn-ghost" href="https://wiki.biligame.com/arknights/' + encodeURIComponent(name) + '" target="_blank" rel="noopener noreferrer">查看 Wiki 页面 ↗</a><button class="btn-ghost" type="button" data-ark-stage-enemy-close="1">关闭</button></div></div>';
    m.hidden = false;
  }
  R.stages = function () {
    if (!window.__ARK_STAGES__) { loadArkStageData(); return '<div class="ark-head"><h2>关卡</h2><span class="arch-en">STAGES</span></div><div class="ark-card">正在加载最新关卡与敌人数据…</div>'; }
    var D = window.__ARK_STAGES__; var all = D.stages || []; var grp = A.stageGroup || "all";
    var list = all.filter(function (x) { return grp === "all" || x.group === grp; });
    var groups = ["all", "主线", "活动剧情"];
    var cards = list.map(function (x) {
      var ens = (x.enemies || []).map(function (e) { return '<button class="stage-enemy" type="button" data-ark-stage-enemy="' + esc(e.id + "|" + e.name + "|" + e.img) + '"><img loading="lazy" src="' + esc(e.img) + '" alt="' + esc(e.name) + '" onerror="this.style.display=\'none\'"><span>' + esc(e.name) + '</span></button>'; }).join("");
      return '<article class="stage-card">' + (x.img ? '<div class="stage-map-wrap"><img class="stage-map" loading="lazy" src="' + esc(x.img) + '" alt="' + esc(x.code || "") + ' ' + esc(x.name || "") + ' 关卡地图" onerror="this.parentNode.style.display=\'none\'"></div>' : '') + '<div class="stage-head"><span class="stage-code">' + esc(x.code || "") + '</span><b>' + esc(x.name || "") + '</b><span class="ark-muted">' + esc(x.group || "") + '</span></div><p class="stage-desc">' + esc(x.desc || "") + '</p><div class="stage-enemies">' + (ens || '<span class="ark-muted">该关卡无敌人记录</span>') + '</div></article>';
    }).join("");
    return '<div class="ark-head"><h2>关卡</h2><span class="arch-en">STAGES & ENEMIES</span></div>' +
      '<p class="plan-note">最新主线与活动关卡：展示关卡编号、名称、说明以及该关卡出场的敌人（含敌人图片）；数据来自 PRTS stage_table / enemy_handbook 与关卡文件，支持按主线/活动筛选。</p>' +
      '<div class="ark-toolbar">' + groups.map(function (g) { var n = g === "all" ? all.length : all.filter(function (x) { return x.group === g; }).length; return '<button class="btn-ghost' + (grp === g ? " is-active" : "") + '" type="button" data-ark-stage-group="' + g + '">' + (g === "all" ? "全部" : g) + '（' + n + '）</button>'; }).join("") + '<span class="ark-muted">共 ' + list.length + ' 个关卡</span></div>' +
      '<div class="stage-grid">' + cards + '</div>' +
      '<p class="ark-note">来源：' + esc(D.source || "") + ' · 更新 ' + esc(D.generated || "") + '；关卡图片暂以敌人图鉴与活动资料为主，点击敌人查看大图与 Wiki 页面。</p>';
  };
  R.story = function () {
    if (!window.__ARK_STORY__) { loadArkStoryData(); return '<div class="ark-head"><h2>剧情</h2><span class="arch-en">STORY</span></div><div class="ark-card">正在加载剧情数据…</div>'; }
    var D = window.__ARK_STORY__; var stories = D.stories || [];
    if (!A.storyId || !stories.some(function (s) { return s.id === A.storyId; })) A.storyId = stories[0] && stories[0].id;
    var st = stories.filter(function (s) { return s.id === A.storyId; })[0] || stories[0]; if (!st) return '<div class="ark-card">暂无剧情数据</div>';
    var lines = st.lines || []; var mode = A.storyMode || "text"; var idx = Math.max(0, Math.min(lines.length - 1, Number(A.storyLine) || 0)); var cur = lines[idx] || { n: "", t: "" };
    var tabs = '<div class="story-tabs">' + stories.map(function (x) { return '<button class="btn-ghost' + (x.id === st.id ? " is-active" : "") + '" type="button" data-ark-story-id="' + esc(x.id) + '">' + esc(x.group + " · " + x.title) + '</button>'; }).join("") + '</div>';
    var modeTabs = '<div class="ink-tabs story-tabs"><button class="btn-ghost' + (mode === "text" ? " is-active" : "") + '" type="button" data-ark-story-mode="text">文字模式</button><button class="btn-ghost' + (mode === "anim" ? " is-active" : "") + '" type="button" data-ark-story-mode="anim">动画模式</button></div>';
    if (mode === "text") {
      var txt = lines.map(function (l) { return l.n + "：" + l.t; }).join("\n\n");
      return '<div class="ark-head"><h2>剧情</h2><span class="arch-en">STORY</span></div><p class="plan-note">主线与活动剧情脚本，支持文字模式与动画模式切换；文字来自 PRTS 剧情记录 / 剧情脚本数据。共 ' + stories.length + ' 篇。</p>' + tabs + modeTabs + '<div class="story-box"><div class="ink-meta">' + esc(st.group + " · " + st.title + " · " + lines.length + " 句") + '</div><div class="story-text">' + esc(txt) + '</div></div>';
    }
    var o = BY[cur.n] || (OPS.find(function (x) { return x.name === cur.n; })) || null; var ava = o && o.avatar ? '<img src="' + esc(o.avatar) + '" alt="" onerror="this.style.display=\'none\'">' : esc((cur.n || "？").slice(0, 1));
    var typed = A.storyTyped || ""; var display = typed.length ? typed : "";
    return '<div class="ark-head"><h2>剧情</h2><span class="arch-en">STORY</span></div><p class="plan-note">动画模式：按游戏对话逐句播放（打字机 + 干员头像）；点击「下一句」或「自动播放」继续。文字来自 PRTS 剧情脚本，头像取已收录干员资源。</p>' + tabs + modeTabs +
      '<div class="story-box"><div class="ink-meta">' + esc(st.group + " · " + st.title) + '</div><div class="story-stage"><div class="story-ava">' + ava + '</div><div class="story-main"><div class="story-speaker">' + esc(cur.n || "旁白") + '</div><div class="story-line" id="ark-story-line">' + esc(typed || cur.t) + '</div><div class="story-controls"><button class="btn-ghost" type="button" data-ark-story-prev="1">‹ 上一句</button><button class="btn-ghost" type="button" data-ark-story-next="1">下一句 ›</button><button class="btn-ghost" type="button" data-ark-story-auto="1">自动播放</button><button class="btn-ghost" type="button" data-ark-story-skip="1">显示整句</button><span class="story-progress">' + (idx + 1) + ' / ' + lines.length + '</span></div></div></div></div>';
  };
  var arkSkinLoading = false;
  function loadArkSkinData(cb) {
    if (window.__ARK_SKINS__) { if (cb) cb(); return; }
    if (arkSkinLoading) return; arkSkinLoading = true;
    var sc = document.createElement("script"); sc.src = "arknights-skin-data.js?v=20261226d";
    sc.onload = function () { arkSkinLoading = false; if (cb) cb(); else if (A.view === "skins") render("skins"); else if (A.view === "home") render("home"); };
    sc.onerror = function () { arkSkinLoading = false; if (A.view === "skins") render("skins"); };
    document.body.appendChild(sc);
  }
  R.skins = function () {
    if (!window.__ARK_SKINS__) { loadArkSkinData(); return '<div class="ark-head"><h2>皮肤</h2><span class="arch-en">SKINS</span></div><div class="ark-card">正在加载皮肤数据…</div>'; }
    var all = window.__ARK_SKINS__.items || []; var q = (A.skinQ || "").trim().toLowerCase(); var limit = Number(A.skinLimit) || 60;
    var list = all.filter(function (x) { return !q || (x.skin + " " + x.char + " " + x.group).toLowerCase().indexOf(q) >= 0; }); var shown = list.slice(0, limit);
    var cards = shown.map(function (x, i) { return '<button class="skin-card" type="button" data-ark-skin="' + i + '"><div class="skin-img"><img loading="lazy" src="' + esc(x.img) + '" alt="' + esc(x.skin) + '" onerror="this.style.display=\'none\'"></div><div class="skin-body"><b>' + esc(x.skin) + '</b><span>' + esc(x.char) + ' · ' + esc(x.group || "时装") + '</span></div></button>'; }).join("");
    return '<div class="ark-head"><h2>皮肤</h2><span class="arch-en">SKINS</span></div><p class="plan-note">明日方舟皮肤专区：收录最新皮肤立绘与所属干员，支持搜索，点击查看大图与说明。</p>' +
      '<div class="ark-toolbar"><input type="search" data-ark-skin-q placeholder="搜索皮肤 / 干员 / 系列…" value="' + esc(A.skinQ || "") + '"><span class="ark-muted">显示 ' + Math.min(limit, list.length) + ' / ' + list.length + ' · 共 ' + all.length + ' 款</span></div>' +
      '<div class="skin-grid">' + (cards || '<div class="ark-card">没有匹配的皮肤</div>') + '</div>' + (list.length > limit ? '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-skin-more="1">加载更多（剩余 ' + (list.length - limit) + '）</button></div>' : '') +
      '<p class="ark-note">来源：' + esc(window.__ARK_SKINS__.source || "") + ' · 更新 ' + esc(window.__ARK_SKINS__.generated || "") + '；图片版权归鹰角网络所有。</p>';
  };
  function openArkSkinModal(idx) {
    var all = window.__ARK_SKINS__.items || []; var x = all[Number(idx)]; if (!x) return;
    var m = document.getElementById("ark-skin-modal"); if (!m) { m = document.createElement("div"); m.id = "ark-skin-modal"; m.className = "modal"; document.body.appendChild(m); }
    m.innerHTML = '<div class="modal-box ency-modal-box"><button class="modal-close" type="button" data-ark-skin-close="1">关闭</button><h3>' + esc(x.skin) + ' · ' + esc(x.char) + '</h3><div class="ency-big"><img src="' + esc(x.img) + '" alt="' + esc(x.skin) + '" onerror="this.style.display=\'none\'"></div><div class="ency-desc">' + esc(x.group || "") + (x.desc ? '\n\n' + x.desc : "") + '</div></div>';
    m.hidden = false;
  }
  var arkSkillLoading = false;
  function loadArkCharSkillData() {
    if (window.__ARK_SKILLS__ || arkSkillLoading) { if (window.__ARK_SKILLS__ && A.view === "charskills") render("charskills"); return; }
    arkSkillLoading = true;
    var sc = document.createElement("script"); sc.src = "arknights-skill-data.js?v=20261226c";
    sc.onload = function () { arkSkillLoading = false; if (A.view === "charskills") render("charskills"); };
    sc.onerror = function () { arkSkillLoading = false; if (A.view === "charskills") render("charskills"); };
    document.body.appendChild(sc);
  }
  R.charskills = function () {
    if (!window.__ARK_SKILLS__) { loadArkCharSkillData(); return '<div class="ark-head"><h2>角色技能</h2><span class="arch-en">OPERATOR SKILLS</span></div><div class="ark-card">正在加载角色技能数据…</div>'; }
    var D = window.__ARK_SKILLS__; var all = D.items || []; var q = (A.skillQ || "").trim().toLowerCase(); var rar = A.skillRar || "all";
    var list = all.filter(function (x) { if (rar !== "all" && x.rar !== rar) return false; if (q && ((x.name || "") + " " + (x.cls || "") + " " + x.skills.map(function (sk) { return sk.name + " " + sk.desc; }).join(" ")).toLowerCase().indexOf(q) < 0) return false; return true; });
    var limit = Number(A.skillLimit) || 40; var shown = list.slice(0, limit);
    var cards = shown.map(function (x) {
      var img = "https://ghproxy.net/https://raw.githubusercontent.com/yuanyan3060/ArknightsGameResource/main/avatar/" + x.id + ".png";
      var sks = x.skills.map(function (sk) { return '<div class="charskill-item"><b>' + esc(sk.name) + '</b><span class="charskill-meta">' + esc(sk.type || "") + (sk.sp && sk.sp.spCost ? ' · 消耗 ' + esc(String(sk.sp.spCost)) + ' SP' : '') + '</span><p>' + esc(sk.desc || "") + '</p></div>'; }).join("");
      return '<article class="charskill-card"><div class="charskill-head"><div class="acq-img"><img loading="lazy" src="' + esc(img) + '" alt="' + esc(x.name) + '" onerror="this.style.display=\'none\'"></div><div><b>' + esc(x.name) + '</b><span>' + esc(x.rar) + ' · ' + esc(x.cls) + '</span></div></div>' + sks + '</article>';
    }).join("");
    var rars = ["all","6★","5★","4★","3★","2★","1★"];
    return '<div class="ark-head"><h2>角色技能</h2><span class="arch-en">OPERATOR SKILLS</span></div>' +
      '<p class="plan-note">明日方舟角色技能一览：收录全部干员的战斗技能（名称、类型、SP、效果说明），数据来自 PRTS character_table / skill_table。</p>' +
      '<div class="ark-toolbar">' + rars.map(function (r) { return '<button class="btn-ghost' + (rar === r ? " is-active" : "") + '" type="button" data-ark-skill-rar="' + r + '">' + (r === "all" ? "全部" : r) + '</button>'; }).join("") + '<input type="search" data-ark-skill-q placeholder="搜索干员 / 技能名 / 技能效果…" value="' + esc(A.skillQ || "") + '"><span class="ark-muted">显示 ' + Math.min(limit, list.length) + ' / ' + list.length + ' · 共 ' + all.length + ' 名干员</span></div>' +
      '<div class="charskill-grid">' + (cards || '<div class="ark-card">没有匹配的角色技能</div>') + '</div>' + (list.length > limit ? '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-skill-more="1">加载更多（剩余 ' + (list.length - limit) + '）</button></div>' : '') +
      '<p class="ark-note">来源：' + esc(D.source || "PRTS character_table / skill_table") + ' · 更新 ' + esc(D.generated || "") + '。</p>';
  };
  var ARK_MUSIC_ITEMS = [
    { title: "《明日方舟》EP - December Will Shine", bv: "BV1T6S4zeEfK", date: "2026-12-24", tag: "官方 EP" },
    { title: "《明日方舟》EP - 午夜钟敲十三下", bv: "BV16f1izBEZq", date: "2026-12-02", tag: "官方 EP" },
    { title: "《明日方舟》EP - A Necessary Message", bv: "BV16fsf6PEBH", date: "2026-10-29", tag: "官方 EP" },
    { title: "《明日方舟》EP - Heavenly Me", bv: "BV18JGbzjEn4", date: "2025-05-01", tag: "官方 EP" },
    { title: "《明日方舟》EP - Mystic Light Quest", bv: "BV1Ky411q7QC", date: "2024-08-01", tag: "官方 EP" },
    { title: "《明日方舟》EP - 浸春芜", bv: "BV1F7421T7dr", date: "2024-02-01", tag: "官方 EP" }
  ];
  R.music = function () {
    var idx = Math.max(0, Math.min(ARK_MUSIC_ITEMS.length - 1, Number(A.musicIdx) || 0)); var cur = ARK_MUSIC_ITEMS[idx];
    var list = ARK_MUSIC_ITEMS.map(function (x, i) {
      return '<button type="button" class="music-item' + (i === idx ? " is-active" : "") + '" data-ark-music-idx="' + i + '"><span class="music-tag">' + esc(x.tag) + '</span><b>' + esc(x.title) + '</b><em>' + esc(x.date) + '</em></button>';
    }).join("");
    return '<div class="ark-head"><h2>官方音乐</h2><span class="arch-en">OFFICIAL MUSIC</span></div>' +
      '<p class="plan-note">明日方舟官方音乐来自塞壬唱片-MSR：这里嵌入 B 站官方账号发布的 EP 视频，可直接在站内观看收听，也可前往塞壬唱片官网。音频与版权归官方所有，不在本站搬运。</p>' +
      '<div class="music-player-card"><div class="music-now"><span class="music-tag">' + esc(cur.tag) + '</span><b>' + esc(cur.title) + '</b><span>' + esc(cur.date) + '</span></div>' +
      '<div class="music-frame"><iframe id="ark-music-frame" src="https://player.bilibili.com/player.html?bvid=' + esc(cur.bv) + '&page=1&high_quality=1&danmaku=0" title="' + esc(cur.title) + '" loading="lazy" allowfullscreen></iframe></div>' +
      '<div class="ark-toolbar"><a class="btn-ghost" href="https://www.bilibili.com/video/' + esc(cur.bv) + '/" target="_blank" rel="noopener noreferrer">在 B 站打开 ↗</a><a class="btn-ghost" href="https://monster-siren.hypergryph.com/" target="_blank" rel="noopener noreferrer">塞壬唱片官网 ↗</a></div></div>' +
      '<div class="music-list-head"><b>明日方舟官方 EP</b><span>点击切换曲目</span></div><div class="music-list">' + list + '</div>' +
      '<p class="ark-note">视频嵌入自 Bilibili 官方账号；若嵌入播放受限，可点「在 B 站打开」观看。</p>';
  };
  R.fun = function () {
    var F = window.__ARK_FUN__;
    if (!F || !F.chars) { loadArkFunData(); return '<div class="ark-head"><h2>趣味数据</h2><span class="arch-en">森空岛 · 卫戍协议</span></div><div class="ark-card">正在加载卫戍协议资料与图片…</div>'; }
    var season = (F.season || [])[0] || {}; var vi = F.versionInfo || {};
    var funBr = window.__SKLAND_BRIDGE__; if (funBr && funBr.loggedIn && funBr.loggedIn() && !A.funPersonal && !A.funPersonalLoading && !A.funPersonalTried) setTimeout(function () { fetchFunPersonal(false); }, 30);
    var tab = A.funTab || "chars";
    var funCharsByCid = {}; (F.chars || []).forEach(function (x) { funCharsByCid[x.charId] = x; });
    var tabs = [["chars", "干员", F.chars.length], ["items", "道具", F.items.length], ["strategies", "策略", F.strategies.length], ["bonds", "盟约", F.bonds.length]];
    var q = (A.funQ || "").trim().toLowerCase();
    function hit(arr) { if (!q) return true; return arr.join(" ").toLowerCase().indexOf(q) >= 0; }
    var body = "";
    if (tab === "chars") {
      var profs = {}; F.chars.forEach(function (c) { profs[FUN_PROF[c.charProfession] || c.charProfession || "其他"] = 1; });
      var list = F.chars.filter(function (c) {
        var pn = FUN_PROF[c.charProfession] || c.charProfession || "";
        if (A.funProf !== "all" && pn !== A.funProf) return false;
        if (A.funTier !== "all" && Number(c.shopLevel) !== Number(A.funTier)) return false;
        var bonds = (c.bonds || []).map(function (b) { return b.name || ""; }).join(" ");
        var skills = (c.skills || []).map(function (x) { return x.name || ""; }).join(" ");
        return hit([c.name, pn, c.charSubProfession || "", bonds, skills]);
      });
      var bondById = {}; (F.bonds || []).forEach(function (b) { bondById[b.bondId] = b; });
      body = funTierHTML("chars", 5) + '<div class="ark-toolbar fun-filter"><select data-ark-fun-prof><option value="all">全部职业</option>' + Object.keys(profs).map(function (p) { return '<option value="' + funSafe(p) + '"' + (A.funProf === p ? " selected" : "") + '>' + funSafe(p) + '</option>'; }).join("") + '</select><span class="ark-muted">共 ' + list.length + ' / ' + F.chars.length + ' 名干员</span></div>' +
        '<div class="fun-grid fun-grid-char">' + list.map(function (c) {
          var pn = FUN_PROF[c.charProfession] || c.charProfession || "—";
          return '<article class="fun-card fun-char-card"><button type="button" class="fun-char-open" data-ark-fun-char="' + funSafe(c.charId) + '">' + funImg(c.avatarLocal || c.avatarUrl, "fun-char-ava") + '<span class="fun-card-main"><b>' + funSafe(c.name) + '</b><em>' + funSafe(pn) + ' · 商店' + funSafe(c.shopLevel) + '级 · 售价 ' + funSafe(c.purchasePrice) + '</em><span class="fun-char-bonds">' + funBondChips(c.bonds, bondById) + '</span></span><span class="fun-char-arrow">查看 ›</span></button></article>';
        }).join("") + '</div>';
    } else if (tab === "items") {
      var items = F.items.filter(function (it) { return (A.funTier === "all" || Number(it.shopLevel) === Number(A.funTier)) && hit([it.name, it.effectDesc]); });
      body = funTierHTML("items", 6) + '<div class="ark-muted" style="margin:4px 0">共 ' + items.length + ' / ' + F.items.length + ' 件道具；点击卡片查看完整效果</div><div class="fun-grid">' + items.map(function (it) {
        return '<article class="fun-card fun-card-click"><button type="button" class="fun-card-open" data-ark-fun-detail="item|' + funSafe(it.itemId) + '">' + funImg(it.iconLocal || it.iconUrl, "fun-item-ico") + '<span class="fun-card-main"><b>' + funSafe(it.name) + '</b><em>商店 ' + funSafe(it.shopLevel) + ' 级 · 价格 ' + funSafe(it.purchasePrice) + (it.cannotPurchase ? " · 不可购买" : "") + '</em></span><span class="fun-char-arrow">查看 ›</span></button></article>';
      }).join("") + '</div>';
    } else if (tab === "strategies") {
      var stAll = F.strategies || []; var stType = A.funStratType || "general";
      var genN = stAll.filter(function (x) { return funStrategyType(x) === "general"; }).length;
      var bondN = stAll.filter(function (x) { return funStrategyType(x) === "bond"; }).length;
      var sts = stAll.filter(function (x) { return funStrategyType(x) === stType && hit([x.name, x.initiatorName, x.effect]); });
      body = '<div class="fun-tier-row"><span class="fun-tier-label">策略类型</span><button class="btn-ghost' + (stType === "general" ? " is-active" : "") + '" type="button" data-ark-fun-strat-type="general">泛用性策略 ' + genN + '</button><button class="btn-ghost' + (stType === "bond" ? " is-active" : "") + '" type="button" data-ark-fun-strat-type="bond">盟约型策略 ' + bondN + '</button></div>' +
        '<div class="ark-muted" style="margin:4px 0">共 ' + sts.length + ' / ' + stAll.length + ' 个策略；点击卡片查看完整效果</div><div class="fun-grid">' + sts.map(function (x) {
        return '<article class="fun-card fun-card-click"><button type="button" class="fun-card-open" data-ark-fun-detail="strategy|' + funSafe(x.strategyId) + '">' + funImg(x.iconLocal || x.iconUrl, "fun-strategy-ico") + '<span class="fun-card-main"><b>' + funSafe(x.name) + '</b><em>发起人：' + funSafe(x.initiatorName || "—") + ' · 生命 ' + funSafe(x.hp) + '</em></span><span class="fun-char-arrow">查看 ›</span></button></article>';
      }).join("") + '</div>';
    } else {
      var types = [["all", "全部盟约"], ["1", "核心盟约"], ["2", "附加盟约"]];
      var bonds = F.bonds.filter(function (b) {
        if (A.funBondType !== "all" && String(b.bondType) !== String(A.funBondType)) return false;
        var names = (b.chars || []).map(function (c) { return c.name || (BY[c.charId] || {}).name || ""; }).join(" ");
        return hit([b.name, b.effect, names]);
      });
      body = '<div class="ark-toolbar fun-filter"><select data-ark-fun-bond-type>' + types.map(function (x) { return '<option value="' + x[0] + '"' + (A.funBondType === x[0] ? " selected" : "") + '>' + x[1] + '</option>'; }).join("") + '</select><span class="ark-muted">共 ' + bonds.length + ' / ' + F.bonds.length + ' 个盟约；点击卡片查看完整效果</span></div><div class="fun-grid">' + bonds.map(function (b) {
        return '<article class="fun-card fun-card-click"><button type="button" class="fun-card-open" data-ark-fun-detail="bond|' + funSafe(b.bondId) + '">' + funImg(b.iconLocal || b.iconUrl, "fun-bond-ico") + '<span class="fun-card-main"><b>' + funSafe(b.name) + '</b><em>' + (b.bondType === 1 ? "核心盟约" : b.bondType === 2 ? "附加盟约" : "羁绊") + ' · 激活 ' + funSafe(b.activeCount) + ' 人</em></span><span class="fun-char-arrow">查看 ›</span></button></article>';
      }).join("") + '</div>';
    }
    return '<div class="ark-head"><h2>趣味数据</h2><span class="arch-en">森空岛 · 卫戍协议</span></div>' +
      '<div class="ark-mastery-summary"><div class="ark-card"><span>收录内容</span><b>卫戍协议完整资料</b><em>干员 / 道具 / 策略 / 盟约</em></div><div class="ark-card"><span>赛季 / 版本</span><b>' + funSafe(season.name || season.seasonId || "—") + '</b><em>' + funSafe(vi.phaseName || "") + ' · ' + funSafe(vi.versionId || "") + '</em></div><div class="ark-card"><span>干员</span><b>' + F.chars.length + '</b><em>道具 ' + F.items.length + ' · 策略 ' + F.strategies.length + ' · 盟约 ' + F.bonds.length + '</em></div></div>' +
      funPersonalHTML(F) +
      '<div class="ark-riic-tabs fun-tabs">' + tabs.map(function (t) { return '<button class="btn-ghost' + (tab === t[0] ? " is-active" : "") + '" type="button" data-ark-fun-tab="' + t[0] + '">' + t[1] + '（' + t[2] + '）</button>'; }).join("") + '</div>' +
      '<div class="ark-toolbar"><input type="search" data-ark-fun-search placeholder="搜索' + (tab === "chars" ? "干员名 / 职业 / 技能 / 盟约" : tab === "items" ? "道具名 / 效果" : tab === "strategies" ? "策略名 / 发起人 / 效果" : "盟约名 / 效果 / 干员") + '" value="' + funSafe(A.funQ || "") + '"></div>' + body +
      '<p class="ark-note">数据来源：森空岛公开资料接口（' + funSafe(F.generated || "") + ' 抓取），展示卫戍协议全部干员/道具/策略/盟约数据；点击卡片在弹窗查看完整效果与成员，列表卡片固定高度不撑开同行。</p>';
  };
  R.skland = function () {
    var br = window.__SKLAND_BRIDGE__; var logged = !!(br && br.loggedIn());
    var acc = br && br.account ? br.account() : null;
    var body = logged
      ? '<div class="ark-card"><b>森空岛已同步</b><p class="ark-note">当前账号：' + esc((acc && (acc.nickname || acc.name)) || "已同步") + '。可在侧边栏 / 首页刷新森空岛信息、抽卡记录与基建数据。</p><div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="ark-home-refresh">刷新森空岛信息</button><button class="btn-ghost" type="button" data-ark-login>重新同步森空岛</button></div></div>'
      : '<div class="ark-card"><b>尚未同步森空岛</b><p class="ark-note">同步后可读取账号基础信息、干员与武器 Box、基建设施、抽卡记录等数据；也可继续使用本地 Box / 文件导入。本站不会要求鹰角账号密码或短信验证码。</p><div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-login>账号登录 / 森空岛同步</button></div></div>';
    return '<div class="ark-head"><h2>森空岛同步</h2><span class="arch-en">SKLAND SYNC</span></div><p class="plan-note">森空岛扫码或凭证授权入口：凭证仅用于同步和展示你的游戏数据，请勿通过聊天、Issue 或公开渠道发送。</p>' + body;
  };
  R.gacha = function () {
    var br = window.__SKLAND_BRIDGE__; var logged = !!(br && br.loggedIn());
    var head = '<div class="ark-head"><h2>抽卡分析</h2><span class="arch-en">GACHA ANALYSIS</span></div><p class="plan-note">数据来自森空岛同步：统计六星数、出率、各卡池分布与当前保底进度；未登录时只显示登录提示。</p>';
    if (!logged) return head + '<div class="ark-card">请先登录账户</div><div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-login>账号登录 / 森空岛同步</button></div>';
    if (!(br.rememberToken && br.rememberToken())) return head + '<div class="ark-card">请先登录账户（请重新同步一次森空岛，以启用自动抽卡记录）</div><div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-login>重新同步森空岛</button></div>';
    setTimeout(loadArkGacha, 0);
    return head + '<div class="ark-toolbar"><button class="btn-ghost" type="button" data-ark-act="gacha-refresh">刷新抽卡数据</button></div><div id="ark-gacha-result" class="ark-card">正在从森空岛读取抽卡记录…</div>';
  };
  var ARK_SLIDES = [["riic", "基建排班"], ["check", "账号体检"], ["mastery", "专精规划"], ["cost", "养成计算"], ["recruit", "公招计算"], ["wiki", "基建技能"]];
  var arkCarIdx = 0, arkCarTimer = null;
  function arkCarUpdate() {
    var root = document.getElementById("ark-carousel"); if (!root) return;
    var els = root.querySelectorAll(".fx-slide"); var n = els.length; if (!n) return;
    arkCarIdx = ((arkCarIdx % n) + n) % n;
    els.forEach(function (el, i) { el.classList.remove("is-active", "is-prev", "is-next", "is-hidden"); var diff = (i - arkCarIdx + n) % n; if (diff === 0) el.classList.add("is-active"); else if (diff === 1) el.classList.add("is-next"); else if (diff === n - 1) el.classList.add("is-prev"); else el.classList.add("is-hidden"); });
    var bg = root.querySelector(".fx-carousel-bg");
    if (bg) bg.style.background = "radial-gradient(ellipse at " + (25 + arkCarIdx * 14) + "% 20%,rgba(" + [124, 224, 180, 196][arkCarIdx % 4] + "," + [196, 180, 124, 140][arkCarIdx % 4] + ",255,.12),transparent 62%)";
    root.querySelectorAll(".fx-carousel-tab").forEach(function (tb, i) { tb.classList.toggle("is-active", i === arkCarIdx); });
  }
  function arkCarInit() {
    var root = document.getElementById("ark-carousel"); if (!root) return;
    var stage = root.querySelector(".fx-carousel-stage"); if (!stage) return;
    stage.innerHTML = ARK_SLIDES.map(function (x, i) { return '<button type="button" class="fx-slide" data-ark-view="' + x[0] + '"><h4>' + esc(x[1]) + '</h4><p>明日方舟 · 本地工具模块</p><span>点击进入 · 3D 透视切换</span></button>'; }).join("");
    var tabs = root.querySelector(".fx-carousel-tabs");
    if (tabs) tabs.innerHTML = ARK_SLIDES.map(function (x, i) { return '<button type="button" class="fx-carousel-tab" data-ark-view="' + x[0] + '">' + esc(x[1]) + '</button>'; }).join("");
    arkCarUpdate();
    if (arkCarTimer) clearInterval(arkCarTimer);
    arkCarTimer = setInterval(function () { if (document.getElementById("ark-carousel") && !document.getElementById("view-ark-home").hidden) { arkCarIdx++; arkCarUpdate(); } }, 4200);
  }
  var VIEWS = [
    ["home", "首页"],
    ["riic", "基建计算器"], ["manual", "手动排班"], ["grow", "练卡建议"],
    ["check", "账号体检"], ["cost", "养成计算"], ["mastery", "专精规划"], ["recruit", "公招计算"],
    ["wiki", "基建技能"], ["charskills", "角色技能"], ["stages", "关卡"], ["story", "剧情"], ["gallery", "插图册"], ["skins", "皮肤"], ["encyclopedia", "百科全书"], ["music", "音乐"], ["fun", "趣味数据"],
    ["skland", "森空岛同步"], ["gacha", "抽卡分析"], ["pull", "攒抽计算器"], ["mat", "材料收益"], ["data", "数据工具"], ["voice", "角色语音"]
  ];
  function ensure() {
    var main = document.getElementById("main"); if (!main) return;
    var nav = document.getElementById("ark-nav");
    if (!nav) {
      nav = document.createElement("nav"); nav.id = "ark-nav"; nav.className = "site-nav ark-nav"; nav.hidden = true; nav.setAttribute("aria-label", "明日方舟导航");
      var nico = (typeof window.__EF_NAV_ICON__ === "function") ? window.__EF_NAV_ICON__ : function (k) { return ""; };
      function navBtn(k) { return '<button class="nav-item" type="button" data-ark-view="' + k + '">' + nico(k) + labelOf(k) + '</button>'; }
      nav.innerHTML = navBtn("home") +
        '<div class="ark-nav-group">基建排班</div>' + ["riic", "manual", "grow"].map(navBtn).join("") +
        '<div class="ark-nav-group">养成规划</div>' + ["check", "cost", "mastery", "recruit"].map(navBtn).join("") +
        '<div class="ark-nav-group">技能资料</div>' + ["wiki", "charskills", "stages", "story", "gallery", "skins", "encyclopedia", "music", "fun"].map(navBtn).join("") +
        '<div class="ark-nav-group">智能助理</div><button class="nav-item" type="button" data-ai-open="1">' + nico("voice") + '阿米娅助理</button>' +
        '<div class="ark-nav-group">我的账号</div>' + ["skland", "gacha", "pull", "mat", "data"].map(navBtn).join("");
      var siteNav = document.getElementById("site-nav"); if (siteNav && siteNav.parentNode) siteNav.parentNode.insertBefore(nav, siteNav.nextSibling); else (document.getElementById("admin-sidebar") || document.body).appendChild(nav);
    }
    VIEWS.forEach(function (v) {
      var id = "view-ark-" + v[0]; var sec = document.getElementById(id);
      if (!sec) { sec = document.createElement("section"); sec.id = id; sec.className = "view"; sec.hidden = true; sec.setAttribute("aria-label", "明日方舟 " + v[1]); sec.innerHTML = '<div id="ark-root-' + v[0] + '"></div>'; main.appendChild(sec); }
    });
  }
  function labelOf(k) { for (var i = 0; i < VIEWS.length; i++) if (VIEWS[i][0] === k) return VIEWS[i][1]; return k; }
  function render(id) {
    ensure(); A.view = id;
    var sec = document.getElementById("view-ark-" + id); if (!sec) return;
    var root = document.getElementById("ark-root-" + id); if (!root) return;
    try { root.innerHTML = (R[id] || function () { return ""; })(); } catch (e) { root.innerHTML = '<div class="ark-err">渲染出错：' + esc(e.message || e) + '</div>'; }
    $$(".nav-item", document.getElementById("ark-nav")).forEach(function (b) { b.classList.toggle("is-active", b.getAttribute("data-ark-view") === id); });
    if (id === "home") setTimeout(arkCarInit, 0);
  }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function showAll() {
    ensure(); $$("#main > .view").forEach(function (v) { v.hidden = true; v.classList.remove("is-active"); });
    var sec = document.getElementById("view-ark-" + A.view); if (sec) { sec.hidden = false; sec.classList.add("is-active"); }
    var nav = document.getElementById("ark-nav"); if (nav) nav.hidden = false;
    var sn = document.getElementById("site-nav"); if (sn) sn.hidden = true;
    render(A.view);
  }
  function hideAll() {
    $$("#main > .view").forEach(function (v) { if (v.id.indexOf("view-ark-") === 0) { v.hidden = true; v.classList.remove("is-active"); } });
    var nav = document.getElementById("ark-nav"); if (nav) nav.hidden = true;
    var sn = document.getElementById("site-nav"); if (sn) sn.hidden = false;
  }
  function parseGacha(raw) {
    var arr = Array.isArray(raw) ? raw : (raw.gacha || raw.data || raw.list || raw.records || null);
    if (!Array.isArray(arr)) return null;
    var total = arr.length, six = 0, pity = 0, up = {}, anyRarity = false;
    arr.forEach(function (it) {
      var r = Number(it.rarity || it.star || it.rarityLevel || 0); if (r) anyRarity = true;
      if (r >= 6) { six++; pity = 0; } else if (anyRarity) pity++;
      var pool = it.pool || it.poolName || it.gacha || ""; var isUp = it.isUp || it.up || (it.upChar && String(it.char || it.name || it.charName) === String(it.upChar));
      var nm = it.char || it.name || it.charName || "";
      if (isUp && nm) up[pool || "UP"] = (up[pool || "UP"] || 0) + 1;
    });
    var upText = Object.keys(up).map(function (k) { return k + "：" + up[k]; }).join("；");
    return { total: total, six: six, pity: anyRarity ? pity : null, upText: upText || "待补（记录缺少 UP 字段）", file: A.gachaFile || "" };
  }
  document.addEventListener("click", function (ev) {
    var t = ev.target; if (!t || !t.closest) return;
    var ac = t.closest("[data-ark-carousel]");
    if (ac) { arkCarIdx += (ac.getAttribute("data-ark-carousel") === "prev" ? -1 : 1); arkCarUpdate(); return; }
    var av = t.closest("[data-ark-view]");
    if (av) { A.view = av.getAttribute("data-ark-view"); showAll(); return; }
    if (t.closest("[data-ark-login]")) { if (window.__EF_SITE_ACCOUNT_ENABLED__ !== false && typeof window.__EF_SITE_LOGGED_IN__ === "function" && !window.__EF_SITE_LOGGED_IN__()) { if (typeof window.__EF_OPEN_SITE_AUTH__ === "function") window.__EF_OPEN_SITE_AUTH__("register"); showToast("请先注册并登录站内账号，再同步森空岛"); return; } var br0 = window.__SKLAND_BRIDGE__; if (br0 && br0.openLogin) br0.openLogin(); return; }
    if (t.closest('[data-ark-act="gacha-refresh"]')) { render("gacha"); return; }
    if (t.closest('[data-ark-act="ark-home-refresh"]')) { loadArkHomeInfo(); return; }
    if (t.closest("[data-ark-wiki-clear]")) { A.wikiRar = "all"; A.wikiCls = "all"; A.wikiRoom = "all"; A.wikiTag = "all"; A.wikiUnlock = "all"; A.wikiQ = ""; render("wiki"); return; }
    var q = t.closest("[data-ark-quick]"); if (q) { A.chatQ = q.getAttribute("data-ark-quick"); A.chat = assistantReply(A.chatQ, "assistant"); render(A.view); return; }
    var kq = t.closest("[data-ark-krooster-quick]"); if (kq) { A.kroosterQ = kq.getAttribute("data-ark-krooster-quick"); A.krooster = assistantReply(A.kroosterQ, "krooster"); render(A.view); return; }
    var gitem = t.closest("[data-ark-gallery-img]");
    if (gitem) {
      var gv = String(gitem.getAttribute("data-ark-gallery-img") || "").split("|"); var gi = Number(gv[0]) || 0, ii = Number(gv[1]) || 0;
      var G = window.__ARK_GALLERY__; var gg = (G && G.groups || [])[gi]; if (!gg || !gg.items[ii]) return;
      var curList = arkGalleryFlat();
      var gt = A.galleryType || "all", grp = A.galleryGroup || "all", q = (A.galleryQ || "").trim().toLowerCase();
      var filtered = curList.filter(function (x) { if (gt !== "all" && x.type !== gt) return false; if (grp !== "all" && x.group !== grp) return false; if (q && (x.group + " " + x.alt).toLowerCase().indexOf(q) < 0) return false; return true; });
      var targetIdx = -1; for (var k = 0; k < filtered.length; k++) { if (filtered[k].gi === gi && filtered[k].ii === ii) { targetIdx = k; break; } }
      if (targetIdx < 0) filtered = curList;
      arkGalleryView.list = filtered; arkGalleryOpenAt(targetIdx < 0 ? 0 : targetIdx); return;
    }
    if (t.closest("[data-ark-gallery-prev]")) { arkGalleryOpenAt(arkGalleryView.idx - 1); return; }
    if (t.closest("[data-ark-gallery-next]")) { arkGalleryOpenAt(arkGalleryView.idx + 1); return; }
    if (t.closest("[data-ark-gallery-close]")) { var gm2 = document.getElementById("ark-gallery-modal"); if (gm2) gm2.hidden = true; return; }
    if (t.closest("[data-ark-gallery-type]")) { A.galleryType = t.closest("[data-ark-gallery-type]").getAttribute("data-ark-gallery-type") || "all"; A.galleryGroup = "all"; A.galleryLimit = 48; render("gallery"); return; }
    if (t.closest("[data-ark-gallery-refresh]")) { A.galleryLiveMsg = ""; A.galleryLiveTried = false; showToast("正在尝试从 PRTS 实时同步最新插图…"); fetchPrtsGallery(true); loadArkGalleryData(null, true); setTimeout(function () { if (A.view === "gallery") render("gallery"); }, 1200); return; }
    if (t.closest("[data-ark-gallery-more]")) { A.galleryLimit = (Number(A.galleryLimit) || 48) + 48; render("gallery"); return; }
    var stg = t.closest("[data-ark-stage-group]"); if (stg) { A.stageGroup = stg.getAttribute("data-ark-stage-group") || "all"; render("stages"); return; }
    var ste = t.closest("[data-ark-stage-enemy]"); if (ste) { var sp = String(ste.getAttribute("data-ark-stage-enemy")).split("|"); stageEnemyModal(sp[0], sp[1], sp[2]); return; }
    if (t.closest("[data-ark-stage-enemy-close]")) { var sem = document.getElementById("ark-stage-enemy-modal"); if (sem) sem.hidden = true; return; }
    var sbid = t.closest("[data-ark-story-id]"); if (sbid) { A.storyId = sbid.getAttribute("data-ark-story-id"); A.storyLine = 0; A.storyTyped = ""; render("story"); return; }
    var sbm = t.closest("[data-ark-story-mode]"); if (sbm) { A.storyMode = sbm.getAttribute("data-ark-story-mode") === "anim" ? "anim" : "text"; A.storyLine = 0; A.storyTyped = ""; render("story"); return; }
    var sbn = t.closest("[data-ark-story-next]"); if (sbn) { A.storyLine = (Number(A.storyLine) || 0) + 1; A.storyTyped = ""; render("story"); return; }
    var sbp = t.closest("[data-ark-story-prev]"); if (sbp) { A.storyLine = Math.max(0, (Number(A.storyLine) || 0) - 1); A.storyTyped = ""; render("story"); return; }
    var sbs = t.closest("[data-ark-story-skip]"); if (sbs) { A.storyTyped = ""; var stt = window.__ARK_STORY__ && (window.__ARK_STORY__.stories || []).filter(function (x) { return x.id === A.storyId; })[0]; var ln = stt && stt.lines[Number(A.storyLine) || 0]; if (ln) { var le = document.getElementById("ark-story-line"); if (le) le.textContent = ln.t; } return; }
    var sba = t.closest("[data-ark-story-auto]"); if (sba) { A.storyAuto = !A.storyAuto; if (A.storyAuto) { if (!window.__arkStoryAutoTimer) window.__arkStoryAutoTimer = setInterval(function () { if (A.view !== "story" || !A.storyAuto) { clearInterval(window.__arkStoryAutoTimer); window.__arkStoryAutoTimer = null; return; } A.storyLine = (Number(A.storyLine) || 0) + 1; A.storyTyped = ""; render("story"); }, 2400); } else if (window.__arkStoryAutoTimer) { clearInterval(window.__arkStoryAutoTimer); window.__arkStoryAutoTimer = null; } render("story"); return; }

    var skr = t.closest("[data-ark-skill-rar]"); if (skr) { A.skillRar = skr.getAttribute("data-ark-skill-rar") || "all"; A.skillLimit = 40; render("charskills"); return; }
    if (t.closest("[data-ark-skill-more]")) { A.skillLimit = (Number(A.skillLimit) || 40) + 40; render("charskills"); return; }
    var skCard = t.closest("[data-ark-skin]"); if (skCard) { openArkSkinModal(skCard.getAttribute("data-ark-skin")); return; }
    if (t.closest("[data-ark-skin-close]")) { var skm = document.getElementById("ark-skin-modal"); if (skm) skm.hidden = true; return; }
    if (t.closest("[data-ark-skin-more]")) { A.skinLimit = (Number(A.skinLimit) || 60) + 60; render("skins"); return; }
    var amEncy = t.closest("[data-ark-ency]"); if (amEncy) { openArkEnemyModal(amEncy.getAttribute("data-ark-ency")); return; }
    if (t.closest("[data-ark-ency-close]")) { var aem = document.getElementById("ark-ency-modal"); if (aem) aem.hidden = true; return; }
    if (t.closest("[data-ark-ency-more]")) { A.encyLimit = (Number(A.encyLimit) || 60) + 60; render("encyclopedia"); return; }
    var amusic = t.closest("[data-ark-music-idx]"); if (amusic) { A.musicIdx = Number(amusic.getAttribute("data-ark-music-idx")) || 0; render("music"); return; }
    if (t.closest("[data-ark-fun-char]")) { openFunChar(t.closest("[data-ark-fun-char]").getAttribute("data-ark-fun-char")); return; }
    var fdetail = t.closest("[data-ark-fun-detail]");
    if (fdetail) { var fv = String(fdetail.getAttribute("data-ark-fun-detail") || "").split("|"); openFunDetail(fv[0], fv[1]); return; }
    if (t.closest("[data-ark-fun-char-close]")) { closeFunChar(); return; }
    var funtab = t.closest("[data-ark-fun-tab]"); if (funtab) { A.funTab = funtab.getAttribute("data-ark-fun-tab") || "chars"; A.funQ = ""; A.funProf = "all"; A.funBondType = "all"; A.funTier = "all"; A.funStratType = "general"; render(A.view); return; }
    var funtier = t.closest("[data-ark-fun-tier]"); if (funtier) { A.funTier = funtier.getAttribute("data-ark-fun-tier") || "all"; render(A.view); return; }
    var funst = t.closest("[data-ark-fun-strat-type]"); if (funst) { A.funStratType = funst.getAttribute("data-ark-fun-strat-type") || "general"; render(A.view); return; }
    var funjump = t.closest("[data-ark-fun-jump-char]"); if (funjump) { var jcid = funjump.getAttribute("data-ark-fun-jump-char"); funCharReturn = funCurrentDetail && funCurrentDetail.kind === "bond" ? { kind: "bond", id: funCurrentDetail.id } : null; openFunChar(jcid, true); return; }
    var riicv = t.closest("[data-ark-riic-view]"); if (riicv) { A.riicView = riicv.getAttribute("data-ark-riic-view") || "grid"; render(A.view); return; }
    var mtab = t.closest("[data-ark-mat-tab]"); if (mtab) { A.matTab = mtab.getAttribute("data-ark-mat-tab") || "stage"; render("mat"); return; }
    var mgo = t.closest("[data-ark-mat-go]"); if (mgo) { A.matTab = "stage"; A.matItem = mgo.getAttribute("data-ark-mat-go"); render("mat"); return; }
    var slotBtn = t.closest("[data-ark-slot]");
    if (slotBtn) { A.calcSlot = slotBtn.getAttribute("data-ark-slot"); A.pickQ = ""; render(A.view); return; }
    if (t.closest("[data-ark-pick-clear]")) { if (A.calcSlot) { var pp = String(A.calcSlot).split("|"); var mm = calcEnsureRooms(); if (mm[pp[0]]) mm[pp[0]][Number(pp[1]) || 0] = ""; save("ark_calc_rooms_v1", mm); } A.calcSlot = null; render(A.view); return; }
    var pickBtn = t.closest("[data-ark-pick]");
    if (pickBtn) { if (A.calcSlot) { var pp2 = String(A.calcSlot).split("|"); var m2 = calcEnsureRooms(); if (m2[pp2[0]]) m2[pp2[0]][Number(pp2[1]) || 0] = pickBtn.getAttribute("data-ark-pick") || ""; save("ark_calc_rooms_v1", m2); } A.calcSlot = null; render(A.view); return; }
    var act = t.closest("[data-ark-act]"); if (!act) return;
    var a = act.getAttribute("data-ark-act");
    if (a === "calc-layout") { A.layout = act.getAttribute("data-ark-layout") || "243"; save("ark_layout_v1", A.layout); A.calcRooms = null; A.calcSlot = null; render("calc"); return; }
    if (a === "calc-recommend") { if (!calcRecommend()) { showToast("请先导入或勾选本地 Box"); } render("calc"); return; }
    if (a === "calc-clear") { A.calcRooms = {}; A.calcCleared = true; try { localStorage.removeItem("ark_calc_rooms_v1"); } catch (e) {} A.calcSlot = null; render("calc"); return; }
    if (a === "calc-picker-close") { A.calcSlot = null; render(A.view); return; }
    if (a === "fun-personal-refresh") { A.funPersonalTried = false; fetchFunPersonal(true); return; }
    if (a === "ark-info-load") { loadArkInfo(); return; }
    if (a === "cost-refresh") { A.arkOpsTried = false; fetchArkOps(); return; }
    if (a === "act-store-refresh") { fetchActivityStore(true); if (A.view === "mat" && A.matTab === "shop") render("mat"); return; }
    if (a === "pack-refresh") { A.packStoreTried = false; A.packStore = null; fetchPackStore(); return; }
    if (a === "mat-shop-calc") { var sp = document.querySelector('[data-ark-shop-price]'), sq = document.querySelector('[data-ark-shop-qty]'); A.shopPrice = sp ? sp.value : ""; A.shopQty = sq ? sq.value : "1"; render("mat"); return; }
    if (a === "pull-calc") { render("pull"); return; }
    if (a === "box-clear") { A.box = []; save("ark_box_v1", A.box); if (A.view === "riic" || A.view === "calc") { A.calcRooms = {}; A.calcCleared = false; calcRecommend(); } render(A.view); return; }
    if (a === "box-export") { try { var blob = new Blob([JSON.stringify({ game: "arknights", owned: A.box }, null, 2)], { type: "application/json" }); var dl = document.createElement("a"); dl.href = URL.createObjectURL(blob); dl.download = "arknights-box.json"; document.body.appendChild(dl); dl.click(); dl.remove(); } catch (e) {} return; }
    if (a === "riic-generate" || a === "riic-auto") { A.calcCleared = false; calcRecommend(); render(A.view); return; }
    if (a === "riic-config-toggle") { var cp = document.getElementById("riic-config-panel"); if (cp) { cp.open = !cp.open; cp.scrollIntoView({ block: "nearest" }); } return; }
    if (a === "riic-clear") { A.calcRooms = {}; A.calcCleared = false; A.calcSlot = null; calcRecommend(); render(A.view); return; }
    if (a === "riic-export-maa") { downloadMaaExport(); return; }
    if (a === "riic-save") { A.schedule = A.schedule || generateSchedule(); save("ark_schedule_v1", { layout: A.layout, schedule: A.schedule }); save("ark_calc_rooms_v1", calcEnsureRooms()); showToast("已保存排班"); return; }
    if (a === "riic-load") { try { var sv = JSON.parse(localStorage.getItem("ark_schedule_v1") || "null"); if (sv && Array.isArray(sv.schedule)) { A.layout = sv.layout || A.layout; A.schedule = sv.schedule; render("riic"); showToast("已恢复上次保存的排班"); } } catch (e) {} return; }
    if (a === "manual-save") { collectManual(); save("ark_manual_v1", A.manual); render(A.view); return; }
    if (a === "manual-export") { collectManual(); var blob2 = new Blob([JSON.stringify(A.manual, null, 2)], { type: "application/json" }); var dl2 = document.createElement("a"); dl2.href = URL.createObjectURL(blob2); dl2.download = "arknights-manual-schedule.json"; document.body.appendChild(dl2); dl2.click(); dl2.remove(); return; }
    if (a === "manual-check") { collectManual(); save("ark_manual_v1", A.manual); render(A.view); return; }
    if (a === "plan-add") { var sel = document.querySelector("[data-ark-plan-op]"), tg = document.querySelector("[data-ark-plan-target]"); if (sel && !A.plan.some(function (x) { return x.name === sel.value && x.target === tg.value; })) { A.plan.push({ name: sel.value, target: tg.value }); save("ark_plan_v1", A.plan); } render(A.view); return; }
    if (a === "plan-remove") { var idx = Number(act.getAttribute("data-ark-idx")); A.plan.splice(idx, 1); save("ark_plan_v1", A.plan); render(A.view); return; }
    if (a === "recruit-clear") { A.recruitSel = []; render(A.view); return; }
    if (a === "assistant-ask") { var inp = document.querySelector("[data-ark-chat-input]"); A.chatQ = inp ? inp.value : ""; A.chat = assistantReply(A.chatQ, "assistant"); render(A.view); return; }
    if (a === "krooster-ask") { var ki = document.querySelector("[data-ark-krooster-input]"); A.kroosterQ = ki ? ki.value : ""; A.krooster = assistantReply(A.kroosterQ, "krooster"); render(A.view); return; }
    if (a === "ark-clear-data") { try { Object.keys(localStorage).forEach(function (k) { if (k.indexOf("ark_") === 0) localStorage.removeItem(k); }); } catch (e) {} A.box = []; A.plan = []; A.manual = { rooms: {} }; A.schedule = null; save("ark_box_v1", []); render(A.view); return; }
  });
  document.addEventListener("change", function (ev) {
    var t = ev.target; if (!t) return;
    if (t.matches && t.matches("[data-ark-box]")) { var n = t.getAttribute("data-ark-box"); if (t.checked) { if (A.box.indexOf(n) < 0) A.box.push(n); } else A.box = A.box.filter(function (x) { return x !== n; }); save("ark_box_v1", A.box); if (A.view === "riic" || A.view === "calc") { A.calcRooms = {}; A.calcCleared = false; calcRecommend(); render(A.view); } return; }
    if (t.matches && t.matches("[data-ark-file]")) {
      var kind = t.getAttribute("data-ark-file"); var f = t.files && t.files[0]; if (!f) return;
      var rd = new FileReader(); rd.onload = function () {
        try {
          if (kind === "box") {
          var j = JSON.parse(rd.result);
          var raw = Array.isArray(j) ? j : (j.chars || j.operators || j.owned || j.names || []);
          var idToName = {}; OPS.forEach(function (o) { if (o.id) idToName[o.id] = o.name; });
          var picks = [];
          raw.forEach(function (x) {
            if (typeof x === "string") { if (BY[x]) picks.push(x); return; }
            if (!x || x.own === false) return;
            var nm = x.name || idToName[x.id] || idToName[x.charId] || "";
            if (nm && BY[nm]) picks.push(nm);
          });
          A.box = picks.filter(function (n, i) { return picks.indexOf(n) === i; });
          save("ark_box_v1", A.box);
          if (A.view === "riic" || A.view === "calc") { A.calcRooms = {}; A.calcCleared = false; calcRecommend(); }
        }
          else if (kind === "manual") { var j2 = JSON.parse(rd.result); if (j2 && j2.rooms) { A.manual = j2; save("ark_manual_v1", A.manual); } }
          else if (kind === "gacha") { var j3 = JSON.parse(rd.result); A.gachaFile = f.name; A.gacha = parseGacha(j3); }
        } catch (e) { showToast("文件解析失败：请检查 JSON 格式"); }
        render(A.view);
      }; rd.readAsText(f, "utf-8"); return;
    }
    if (t.matches && t.matches("[data-ark-manual]")) { var p = String(t.getAttribute("data-ark-manual")).split("|"); setManual(p[0], p[1], t.value); return; }
    if (t.matches && t.matches("[data-ark-fun-prof]")) { A.funProf = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-fun-bond-type]")) { A.funBondType = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-pack-scope]")) { A.packScope = t.value === "all" ? "all" : "active"; render("mat"); return; }
    if (t.matches && t.matches("[data-ark-select]")) {
      var k = t.getAttribute("data-ark-select");
      if (k === "layout") { A.layout = t.value; save("ark_layout_v1", A.layout); A.schedule = null; }
      else if (k.indexOf("level:") === 0) { A.levels[k.slice(6)] = Number(t.value); save("ark_levels_v1", A.levels); }
      render(A.view); return;
    }
    if (t.matches && t.matches("[data-ark-cost-op]")) { A.costOp = t.value; render(A.view); return; }

    if (t.matches && t.matches("[data-ark-skill-q]")) { clearTimeout(A.skillT); var skq = t.value; A.skillT = setTimeout(function () { A.skillQ = skq; A.skillLimit = 40; render("charskills"); }, 220); return; }
    if (t.matches && t.matches("[data-ark-skin-q]")) { clearTimeout(A.skinT); var sq = t.value; A.skinT = setTimeout(function () { A.skinQ = sq; A.skinLimit = 60; render("skins"); }, 220); return; }
    if (t.matches && t.matches("[data-ark-ency-level]")) { A.encyLevel = t.value || "all"; A.encyLimit = 60; render("encyclopedia"); return; }
    if (t.matches && t.matches("[data-ark-ency-q]")) { clearTimeout(arkEncyTimer); var eq = t.value; arkEncyTimer = setTimeout(function () { A.encyQ = eq; A.encyLimit = 60; render("encyclopedia"); }, 220); return; }
    if (t.matches && t.matches("[data-ark-gallery-group]")) { A.galleryGroup = t.value || "all"; A.galleryLimit = 48; render("gallery"); return; }
    if (t.matches && t.matches("[data-ark-gallery-q]")) { clearTimeout(A.galleryT); var gq = t.value; A.galleryT = setTimeout(function () { A.galleryQ = gq; A.galleryLimit = 48; render("gallery"); }, 220); return; }
    if (t.matches && t.matches("[data-ark-mat-item]")) { A.matItem = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-mat-cost-op]")) { A.matCostOp = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-mat-cost-kind]")) { A.matCostKind = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-mat-cost-star]")) { A.matCostStar = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-cost-target]")) { A.costTarget = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-cost-skill]")) { A.costSkill = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-stock]")) { A.stock[t.getAttribute("data-ark-stock")] = Math.max(0, Number(t.value) || 0); save("ark_stock_v1", A.stock); render(A.view); return; }
    if (t.matches && t.matches("[data-ark-mastery-rar]")) { A.masteryRar = t.value || "all"; A.masteryOp = ""; A.masterySkill = 0; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-mastery-prof]")) { A.masteryProf = t.value || "all"; A.masteryOp = ""; A.masterySkill = 0; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-mastery-op]")) { A.masteryOp = t.value; A.masterySkill = 0; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-mastery-skill]")) { A.masterySkill = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-mastery-target]")) { A.masteryTarget = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-mastery-bonus]")) { A.masteryBonus = Number(t.value) || 0; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-wiki]")) { var wk = t.getAttribute("data-ark-wiki"); if (wk === "rar") A.wikiRar = t.value; if (wk === "cls") A.wikiCls = t.value; if (wk === "room") A.wikiRoom = t.value; if (wk === "tag") A.wikiTag = t.value; if (wk === "unlock") A.wikiUnlock = t.value; render(A.view); return; }
    if (t.matches && t.matches("[data-ark-recruit-tag]")) { var tg = t.getAttribute("data-ark-recruit-tag"); A.recruitSel = A.recruitSel || []; if (t.checked) { if (A.recruitSel.indexOf(tg) < 0) A.recruitSel.push(tg); } else A.recruitSel = A.recruitSel.filter(function (x) { return x !== tg; }); render(A.view); return; }
  });
  document.addEventListener("input", function (ev) {
    var t = ev.target; if (!t) return;
    if (t.matches && t.matches("[data-ark-pack-search]")) { clearTimeout(A.packT); var pq = t.value; A.packT = setTimeout(function () { A.packQ = pq; render("mat"); }, 220); return; }
    if (t.matches && t.matches("[data-ark-mat-q]")) { clearTimeout(A.matT); A.matT = setTimeout(function () { A.matQ = t.value; render("mat"); }, 250); return; }
    if (t.matches && t.matches("[data-ark-pull]")) {
      var k = t.getAttribute("data-ark-pull"); A.pull[k] = t.value;
      var vals = {}; $$("[data-ark-pull]").forEach(function (inp) { vals[inp.getAttribute("data-ark-pull")] = inp.value; });
      var box = document.getElementById("ark-pull-result"); if (box) box.innerHTML = pullResultHTML(vals);
      return;
    }
    if (t.matches && t.matches("[data-ark-fun-search]")) { clearTimeout(A.funT); var fv = t.value; A.funT = setTimeout(function () { A.funQ = fv; render(A.view); }, 220); return; }
    if (t.matches && t.matches("[data-ark-riic-search]")) { A.riicSearch = t.value; var qv = t.value.trim().toLowerCase(); document.querySelectorAll(".riic-base-room").forEach(function (c) { var hit = !qv || (c.textContent || "").toLowerCase().indexOf(qv) >= 0; c.style.opacity = hit ? "1" : ".2"; }); return; }
    if (t.matches && t.matches("[data-ark-pick-search]")) { A.pickQ = t.value; var picker = document.querySelector(".ark-picker-list"); if (picker) { clearTimeout(A.pickT); A.pickT = setTimeout(function () { render("calc"); }, 220); } return; }
    if (t.matches && t.matches("[data-ark-wiki-q]")) { clearTimeout(A.wikiT); A.wikiT = setTimeout(function () { A.wikiQ = t.value; render("wiki"); }, 250); return; }
    if (t.matches && t.matches("[data-ark-box-filter]")) {
      var q = t.value.trim().toLowerCase(); var grid = document.getElementById("ark-box-grid"); if (!grid) return;
      var bs = boxSet(); var list = OPS.filter(function (o) { return !q || (o.name + " " + o.profession + " " + o.rarity).toLowerCase().indexOf(q) >= 0; }).slice(0, 120);
      grid.innerHTML = list.map(function (o) { return '<label class="ark-box-item"><input type="checkbox" data-ark-box="' + esc(o.name) + '"' + (bs[o.name] ? " checked" : "") + '> ' + esc(o.name) + ' <em>' + o.rarity + '★ ' + esc(o.profession) + '</em></label>'; }).join("");
    }
  });
  function setManual(key, shift, val) { A.manual.rooms = A.manual.rooms || {}; A.manual.rooms[key] = A.manual.rooms[key] || {}; A.manual.rooms[key][shift] = String(val || "").split(/[、,，;；\s]+/).map(function (x) { return x.trim(); }).filter(Boolean); }
  function collectManual() {
    $$("[data-ark-manual]").forEach(function (inp) { var p = String(inp.getAttribute("data-ark-manual")).split("|"); setManual(p[0], p[1], inp.value); });
  }
  load();
  ensure();
  window.__ARK_APP__ = { show: function (view) { if (view) A.view = view; showAll(); }, hide: hideAll, render: render, state: A };
  (function () {
    if (window.__ARK_OP_TIP_BOUND__) return; window.__ARK_OP_TIP_BOUND__ = true;
    function tipEl() { var t = document.getElementById("ark-op-tip"); if (!t) { t = document.createElement("div"); t.id = "ark-op-tip"; t.className = "ark-op-tip"; t.hidden = true; document.body.appendChild(t); } return t; }
    function showTip(name, x, y) {
      var o = BY[name]; if (!o) return; var t = tipEl();
      var bs = (o.base || []).map(function (b) { return '<div class="ark-op-tip-skill"><b>' + esc(b.name || "基建技能") + '</b> <span>' + esc(b.room || "") + (b.unlock ? ' · ' + esc(b.unlock) : "") + '</span><p>' + esc(b.desc || "") + '</p></div>'; }).join("");
      if (!bs) bs = '<div class="ark-op-tip-skill"><span>暂无基建技能数据</span></div>';
      t.innerHTML = '<div class="ark-op-tip-head"><b>' + esc(o.name) + '</b><span>' + (o.rarity || "") + '★ ' + esc(o.profession || "") + '</span></div>' + bs;
      t.hidden = false;
      var w = 300, vw = window.innerWidth || 1200, vh = window.innerHeight || 800;
      var left = Math.min(vw - w - 10, Math.max(8, x + 14)), top = y + 14;
      var h = t.offsetHeight || 120; if (top + h > vh - 8) top = Math.max(8, y - h - 12);
      t.style.left = left + "px"; t.style.top = top + "px";
    }
    document.addEventListener("mouseover", function (e) { var el = e.target.closest && e.target.closest("[data-ark-op-tip]"); if (el) showTip(el.getAttribute("data-ark-op-tip"), e.clientX, e.clientY); });
    document.addEventListener("mousemove", function (e) { var el = e.target.closest && e.target.closest("[data-ark-op-tip]"); if (el) showTip(el.getAttribute("data-ark-op-tip"), e.clientX, e.clientY); else { var t = document.getElementById("ark-op-tip"); if (t) t.hidden = true; } });
    document.addEventListener("mouseout", function (e) { var el = e.target.closest && e.target.closest("[data-ark-op-tip]"); if (el) { var t = document.getElementById("ark-op-tip"); if (t) t.hidden = true; } });
    document.addEventListener("focusin", function (e) { var el = e.target.closest && e.target.closest("[data-ark-op-tip]"); if (el) { var r = el.getBoundingClientRect(); showTip(el.getAttribute("data-ark-op-tip"), r.left, r.bottom); } });
    document.addEventListener("focusout", function (e) { var el = e.target.closest && e.target.closest("[data-ark-op-tip]"); if (el) { var t = document.getElementById("ark-op-tip"); if (t) t.hidden = true; } });
  })();
  window.__ARK_READY__ = true;
})();
