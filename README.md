# 终末地 1.7 · 主流配队手册

静态页面：首页六个流派 → 点进流派看主方案 + 副方案 → 点副方案原地展开；另有「全部角色」档案页
（36 名干员，默认折叠）、全角色装备武器速查表、一图流海报。纯 HTML + CSS + 原生 JS，
无运行时 CDN、无后端；数据在 `comps.json`，页面在 `index.html`。

在线站点：https://gggg2456.github.io/endfield-comps-17/
仓库：https://github.com/gggg2456/endfield-comps-17

---

## 打开

```
双击 index.html                # file:// 走内置快照
python -m http.server 8000     # 或起本地服务 → http://localhost:8000/
```

- **http://** 读真文件 `comps.json`；**file://** 浏览器不允许 fetch 同级文件，页面回退到
  `index.html` 里的 `<script id="comps-snapshot">` 快照，标题区会标 `内置快照`。
- 两条路径渲染同一份数据，`verify_data.py` 断言快照与 `comps.json` **深度相等**。

## 改完数据看不到更新？三步，别跳

```bash
1) 改 comps.json
2) python tools/inline_data.py     # 重新内联快照（file:// 兜底）
3) 刷新页面
```

忘了第 2 步：`verify_data.py` 会直接报「内置快照与 comps.json 不一致」。

---

## 目录

```
index.html                  单文件页面（内联 CSS/JS + 数据快照）
comps.json                  唯一数据源（配队 + 36 名角色档案 + 武器属性）
images/characters/*.png     36 张干员头像（228×282）
images/items/*.png          73 张装备/武器图标（endfield.wiki.gg，缩到 128px）
vendor/html2canvas.min.js   海报渲染库（1.4.1，本地，运行时 0 CDN）
tools/                      校验 / 抓图标 / 内联快照 / CDP 实测 / 报告生成
app.ico app.png             应用图标（Pillow 自绘，tools/make_icon.py）
launcher.py                 Windows 便携启动器源码
.github/workflows/          Actions 打包 onefile + onedir 便携版
```

---

## 页面结构

### 首页（`#view-home`）

1. **六张流派卡**（`#grid`，桌面 3 列 / 平板 2 列 / 手机 1 列，gap 20px，padding 20px）。
2. **「全部角色」入口**（`#open-chars`）→ 进入全角色页。
3. **全角色装备武器速查表**（`#roster-block`）：按角色列 `角色 / 装备 / 武器`，缺数据显示灰色「待补」，
   窄屏在表格容器内横滑。
4. **危机合约灰卡**（`#cc-block`）：终末地 / 明日方舟两张，标签「未开启」，不可点、无悬停。
   `endfieldCC` / `arknightsCC` 的 `active` 改 `true` 即切换为「进行中」。

> 首页**没有**「基质刷取一图流」大区块；基质属性与地点收到武器弹窗里（见下）。

### 流派详情（`#view-arch`）

主方案完整展示 + 副方案卡（点击原地 `max-height` 展开）。每个干员一张**三段式卡片**：
左头像 / 中装备（精确 4 件 2×2 格；只到套装名则一个全宽块「套装指令 · 4件套 · 无单件图标」；
不足 4 件只画有的 + 灰字；实在为空 → 灰字「装备待补」）/ 右武器分组（专武 / 通行证 / 过渡 / 其他）。
底部「生成一图流」→ 750px 宽竖版海报（高度随干员数自适应），失败显示「截图生成失败，请直接截屏」。

### 全部角色（`#view-chars`）

- 锚点：全部 / 物理 / 自然 / 冰 / 电 / 火 / 混伤 / 1.7NEW；卡片网格桌面 4 列、手机 2 列（≤374px 1 列）。
- 默认折叠：头像、名字、稀有度、职业、属性色条 + 流派、`1.7 NEW` 标（仅小刻、米米诺）、功能标签。
- 点开卡片：`lore` 文案、主能力 / 副能力、`coreMechanic`、`skillPriority`、`obtain`、`substitute`、
  `keyMaterial`、关联配队（`[data-goto-arch]` 跳对应流派）、武器列表（点武器弹武器弹窗）。
- 锚点下方有一行小字：「技能优先级为职业通用建议，具体以角色机制为准。」
- `keyMaterial` 与无记录的 `substitute` 统一显示「以游戏内为准」（米米诺的材料/平替用给定值）。
- **不渲染**：装备栏、3D 立绘、关键潜能。

### 武器弹窗（`#weapon-modal`）

配队页与全角色页里，**武器的整块 `<button class="witem" data-weapon>`** 点任意位置都会弹出：

- 标题「武器基质 · 武器名」
- 基础属性 / 附加属性 / 技能属性（`stats.base / sub / skill`；缺则显示「属性待确认」）
- 刷取地点：文字标签列表（`farmLocations`）
- 底部提示：使用谷地刻写券可定向锁定词条
- 无任何数据 → 「该武器基质刷取地点待确认」，不弹地图、不编造（弹窗内无外链）

---

## 数据结构（`comps.json`）

### 干员（配队 `ops[]`）

```jsonc
{
  "name": "明河", "file": "ArgentFlow",
  "avatar": "https://raw.githubusercontent.com/…/ArgentFlow.png",
  "avatarLocal": "images/characters/ArgentFlow.png",
  "element": "electric", "tag": "",
  "equipment": [ { "name": "脉冲式轻甲", "icon": "…", "iconLocal": "images/items/item_….png", "level": 70, "kind": "part" } ],
  "equipmentSource": "社区 1.7 物理队攻略（用户提供）",
  "weapons": {
    "signature":  [ { "name": "唤月", "icon": "…", "iconLocal": "…", "stats": null, "farmLocations": [] } ],
    "battlepass": [],
    "transition": [],
    "other":      [ { "name": "聚合工业", "icon": "…", "iconLocal": "…", "stats": null, "farmLocations": [] } ]
  },
  "warning": "未经测试 纯猜测",
  "note": "…",
  "alternatives": [ /* 同槽位备选 */ ]
}
```

- `equipment` 长度 1 表示「套装指令」整格（`kind: "set"`），长度 4 表示部件；配队内不再有空数组
  （空装备已用社区攻略里的套装兜底，`equipmentSource` 记来源）。
- `weapons` 四桶：`signature` 专武 / `battlepass` 通行证（当前恒空，不猜）/ `transition` 过渡 /
  `other` 其余。武器对象带 `stats`（三词条，可空）与 `farmLocations`（地点数组，可空）。

### 全角色档案（`characters[]`，36 条）

```jsonc
{
  "name": "米米诺", "file": "Mimino", "element": "physical",
  "archetype": "物理队", "archIds": ["physical"],
  "rarity": "5", "class": "辅助", "isNew": true,
  "tags": ["物理增伤","庇护","破防","脆弱"],
  "mainStat": "力量", "subStat": "意志",
  "lore": "来自四号谷地，行军者最年轻的精英之一，物理队低成本强力支援。",
  "coreMechanic": "战技装置留给队友接控制触发连携，终结技物理脆弱随意志提升。",
  "skillPriority": "战技 > 终结技 > 连携技", "obtain": "活动赠送（满潜）",
  "substitute": "无米米诺可用黎风/骏卫过渡", "keyMaterial": "红矛叶×84",
  "comps": ["物理队·主方案","物理队·开荒三人队"],
  "weapons": [ { "name": "明日之星", "bucket": "signature", "icon": "…", "iconLocal": "…", "stats": {…}, "farmLocations": [...] } ]
}
```

- `isNew: true` 只有 小刻、米米诺；洛茜 `false`。按 `name` / `file` 去重，每人只出现一次。
- 角色不含 `equipment` 字段（全角色页不显示装备）。
- 元素 / 稀有度 / 职业 / 主副属性 / 功能标签 取自 endfield.wiki.gg 的 Operator infobox；
  其中 3 名（陈千语→物理、提弗洛斯→自然、佩丽卡→电）按 wiki 纠正了早前从拆包数据拿到的元素。

### 其它顶层字段

- `matrixTable` / `matrixMeta`：早前的 26 条基质表，保留作武器属性/地点的兜底数据源（页面已不渲染表格）。
- `lastUpdated`：过期提示条唯一依据（≥14 天黄条、≥30 天红条）。

---

## 图标与来源

| 类型 | 来源 | 本地镜像 |
| --- | --- | --- |
| 干员头像 | [Moonholder/JASM-GameAssets](https://github.com/Moonholder/JASM-GameAssets)（社区拆包） | `images/characters/`（36） |
| 装备 / 武器 | [endfield.wiki.gg](https://endfield.wiki.gg/) 的 `Category:Gear images` / `Category:Weapon images` | `images/items/`（73） |

**三级回退**：本地镜像 → 外链 → 元素色块 + 名称首字。重抓：

```bash
python tools/fetch_item_icons.py            # 缺的才抓，缓存 verify-out/wiki-icons.json
python tools/download_icons.py --verify     # 头像只校验
```

已知：武器「榜样」（大潘）在 wiki 无对应条目，图标走首字回退并在武器条目上标「图标待补」；「拓荒增量供养拴」实为
「拓荒增量供氧栓」（Frontiers Extra O2 Tube），数据已按条目名更正。装备「显赫声明」与
「显赫声名」以 wiki cnname **显赫声名** 为准。

---

## Windows 启动器 / 发布

- 便携版（Release `v1.7-portable`）：Actions 在 `windows-latest` 上构建，`EndfieldComps17-portable.zip`
  （onedir + 内置离线页面）与 `EndfieldComps17.exe`（onefile）。启动器先播约 1.8 秒开场动画，
  再以 `msedge --app` 打开站点；线上不可达回退本地 `index.html`。
- 单文件版在部分本机会被 PyInstaller 自解包拦截（`Could not create temporary directory!`），
  那种情况用便携包。
- 未签名 exe 首次运行会弹 SmartScreen：点「更多信息 → 仍要运行」。
- 工作流 `.github/workflows/build-exe.yml`：手动 `workflow_dispatch` 或推 `v*` tag 触发；
  tag 时自动挂 Release 资产。

---

## 验收

```bash
python tools/verify_data.py        # 数据 / 引用 / characters / 快照一致性 → RESULT PASS
python tools/inline_data.py --check
python tools/smoke_cdp.py          # Edge 无头 CDP：68 项
python tools/make_report.py        # 回填 P0-EXEC.yml / P1-TARGETS.yml
```

---

## 已知限制（如实）

- **装备**：6 名精确到部件；社区共识只到套装名的按套装指令录入（含本次新增的 卡缪 / 汤汤 / 梨诺 /
  伊冯 / 噗切娜 / 萤石 / 别礼 / 祀 / 庄方宜 / 佩丽卡 / 昼雪，来源写在 `equipmentSource`）。
  12 名仅名单角色（余烬、骏卫、黎风、弭弗、赛希、艾维文娜、大潘、卡契尔、弧光、埃特拉、阿列什、
  艾尔黛拉）只进全角色档案，不在配队里。
- **角色档案**：`skillPriority` 按职业给通用优先级（米米诺用给定值），页面已注明「技能优先级为职业通用建议」；
  `keyMaterial` 除米米诺外与无记录的 `substitute` 统一写「以游戏内为准」；`lore` / `coreMechanic`
  据元素、职业、功能标签与配队资料写成，不含未经核实的剧情细节。
- **武器属性**：已录入矩阵表 26 条 + 指定 15 条 + 「联结点」地点；卡契尔（昔日精品 / 破碎君王）、
  埃特拉（J.E.T.）、阿列什（热熔切割器）的武器已补齐。其余没有公开数据的武器 `stats` / 地点为空 →
  弹窗显示「属性待确认 / 该武器基质刷取地点待确认」，不编造。
- 未加森空岛 19 张汇总图（仓库没有该资源、站点本机不可达）；页面按需求只保留可交互数据。
- 不做版本切换 / 搜索 / 后端；页面布局数值由 CDP 实测，**观感由用户截图终检**。
