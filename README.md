# 终末地 1.7 · 主流配队手册

静态页面：首页六个流派 → 点进流派看主方案 + 副方案 → 点副方案原地展开；另有「全部角色」档案页（36 名干员）、
全角色装备武器速查表、武器基质弹窗、一图流海报与顶部「更新」按钮。
纯 HTML + CSS + 原生 JS，无运行时 CDN、无后端；数据在 `comps.json`，页面在 `index.html`。

在线站点：https://gggg2456.github.io/endfield-comps-17/
仓库：https://github.com/gggg2456/endfield-comps-17

---

## 打开与更新

```bash
双击 index.html                # file:// 走内置快照
python -m http.server 8000     # 本地服务 → http://localhost:8000/
```

- 页面顶部（版本/日期信息旁）有 **「更新」** 按钮：点击后以 `fetch('./comps.json?t=' + Date.now(), {cache:'no-store'})`
  真实拉取最新数据，对比 `version / lastUpdated / changelog`：
  - 有变化 → 重渲染全站并提示「已更新至 1.7 · YYYY-MM-DD」；
  - 无变化 → 提示「当前已是最新（1.7 · YYYY-MM-DD）」；
  - 失败 → 回退内嵌 `comps-snapshot`，提示「拉取失败，已使用内置数据」。
  请求期间按钮禁用并显示「更新中…」。没有「检查B站」等其它更新入口。
- 修改数据后让**线上/本地文件**生效（三步，别跳）：

```bash
1) 改 comps.json
2) python tools/inline_data.py     # 同步 index.html 里的内置快照（file:// 兜底）
3) 刷新页面（或点「更新」）
```

忘了第 2 步：`verify_data.py` 会报「内置快照与 comps.json 不一致」。

---

## 目录

```
index.html                  单文件页面（内联 CSS/JS + 数据快照）
comps.json                  唯一数据源（配队引用 + 36 干员 + 56 武器）
images/characters/*.png     36 张干员头像（228×282）
images/items/*.png          物品/武器图标（endfield.wiki.gg；统一去白底→透明→裁边居中→128×128 PNG）
vendor/html2canvas.min.js   海报渲染库（1.4.1，本地）
tools/                      verify_data / fetch_item_icons / inline_data / smoke_cdp / make_report / make_icon
app.ico app.png             应用图标（Pillow 自绘）
launcher.py                 Windows 便携启动器源码
.github/workflows/          build-exe.yml（onefile + onedir 便携版打包）
```

---

## 页面结构

### 首页（`#view-home`）

1. 六张流派卡（桌面 3 列 / 平板 2 列 / 手机 1 列）。
2. 「全部角色」入口（`#open-chars`）→ `#view-chars`。
3. 全角色装备武器速查表（36 行 × 角色/装备/武器；缺数据灰字「待补」；窄屏容器内横滑）。
4. 危机合约两张灰卡（`active:false` → 未开启、不可点；改 JSON 的 `active/season` 即激活）。
5. 首页**没有**基质一图流区块；基质属性与地点在武器弹窗里。

### 流派详情（`#view-arch`）

主方案完整展示 + 副方案卡（点击原地 `max-height` 展开）。干员三段式卡片：头像（桌面 64 / 手机 44）/
装备（固定 4 个 `part` 图标槽 2×2：40px 图标 + 名称 + Lv.70；图标为透明背景 128×128 PNG（居中统一占框），不再出现套装指令文字块或大号首字）/
武器分组（专武 / 通行证 / 过渡 / 其他）。底部「生成一图流」→ 750px 宽竖版海报。

### 全部角色（`#view-chars`）

- 锚点：全部 / 物理 / 自然 / 冰 / 电 / 火 / 混伤 / 1.7NEW；桌面 4 列、≤679px 单列上下排布。
- 默认折叠：头像、名字、稀有度、职业、属性色条 + 流派、`1.7 NEW`（仅小刻、米米诺）、功能标签。
- 展开：lore、主/副能力、核心机制、技能专精优先级、获取方式、平替提示、精英化关键材料、
  关联配队（跳对应流派）、武器（点开武器弹窗）。**不渲染**装备、3D 立绘、关键潜能。
- 技能优先级下方注明「技能优先级为职业通用建议，具体以角色机制为准」。

### 武器弹窗（`#weapon-modal`）

配队页和全角色页里，武器整块 `<button class="witem" data-weapon>` 点击 → 标题、基础/附加/技能属性
（`stats.base/sub/skill`；缺 → 「属性待确认」）、刷取地点文字标签（`farmLocations`）、底部「使用谷地刻写券可定向锁定词条」。
无数据 → 「该武器基质刷取地点待确认」，不弹地图。

---

## 数据结构（单源，`comps.json`）

```jsonc
{
  "version": "1.7", "lastUpdated": "2026-12-20",
  "changelog": [ { "date": "2026-12-20", "text": "最新一条文案" }, { "date": "…", "text": "更早…" } ],
  "elements": { "physical": {"label":"物理","color":"#A9B6C4"}, … },
  "archetypes": [ {
    "id": "physical", "name": "物理队", "nameEn": "PHYSICAL", "tagline": "…",
    "mainComp": { "id": "physical-main", "name": "明河弭弗物理队", "tagline": "…",
      "ops": [ {"ref":"明河"}, {"ref":"弥弗"}, {"ref":"陈千语"},
               {"ref":"洁尔佩塔", "alternatives":["骏卫","黎风"]} ],
      "notes": ["…"], "source": "社区 1.7 配队（B站 / NGA / 社区攻略 · 用户整理）" },
    "subComps": [ /* 同结构；自由位写 {"kind":"flex","name":"补位"} */ ]
  } ],
  "characters": [ {
    "name": "米米诺", "file": "Mimino", "element": "physical", "archetype": "物理队", "archIds": ["physical"],
    "rarity": "5", "class": "辅助", "isNew": true, "tags": ["物理增伤","庇护","破防","脆弱"],
    "mainStat": "力量", "subStat": "意志", "lore": "…", "coreMechanic": "…",
    "skillPriority": "战技 > 终结技 > 连携技", "obtain": "活动赠送（满潜）",
    "substitute": "无米米诺可用黎风/骏卫过渡", "keyMaterial": "红矛叶×84",
    "avatar": "https://raw.githubusercontent.com/…/Mimino.png", "avatarLocal": "images/characters/Mimino.png",
    "equipment": [ { "name": "点剑轻装甲", "icon": null, "level": 70, "kind": "part" } ],
    "equipmentSource": "用户提供（未测试）", "warning": "未经测试 纯猜测",
    "comps": ["物理队·物理特化队", "物理队·开荒/萌新队"],
    "weapons": { "signature": ["明日之星"], "battlepass": [], "transition": [], "other": [] }
  } ],
  "weapons": {
    "明日之星": { "name": "明日之星", "icon": "https://…", "iconLocal": "images/items/item_….png",
                  "stats": {"base":"力量提升","sub":"终结技充能效率提升","skill":"强攻"},
                  "farmLocations": ["枢纽区","武陵城","首墩","雪松林"] }
  },
  "endfieldCC": { "active": false, "season": "", "tiers": [] },
  "arknightsCC": { "active": false, "season": "", "tiers": [] }
}
```

- **干员只在 `characters[]` 定义一次**（含装备/来源/武器名桶）；**武器只在 `weapons{}` 定义一次**（图标/属性/地点）；
  配队 `ops[]` 只放 `{ref, alternatives}` 或 `{kind:"flex"}`，不内嵌装备/武器/头像。`matrixTable` 已删除。
- 顶层 `changelog` 是数组（新的在前），页面**只渲染最新 1 条**。
- `isNew: true` 只有小刻、米米诺；洛茜 `false`。36 人按 `name` / `file` 去重。

### 当前六流派配队（B站/社区 1.7 最新整理）

| 流派 | 主方案 | 副方案 |
| --- | --- | --- |
| 物理队 | 明河 + 弭弗 + 陈千语 + 洁尔佩塔（备选：骏卫、黎风） | A 弭弗+明河+骏卫+陈千语 · B 弭弗+明河+米米诺+骏卫 · C1 管理员+陈千语+米米诺+骏卫 · C2 阿列什+陈千语+埃特拉+管理员（物理碎冰） |
| 自然队 | 提弗洛斯 + 小刻 + 诀（意志模式）+ 梨诺 | A 提弗洛斯+萤石+赛希+噗切娜 · B 伊冯+小刻+诀+洁尔佩塔 |
| 冰队 | 别礼 + 祀 + 汤汤 + 诀（意形态） | A 别礼+汤汤+赛希+佩丽卡（别汤赛佩） · B 伊冯+洁尔佩塔+埃特拉+管理员（竞速碎冰） |
| 电队 | 庄方宜 + 佩丽卡 + 梨诺 + 弧光（四号位也可补位） | A 庄方宜+佩丽卡+弧光+诀 · B 艾维文娜+佩丽卡+梨诺+弧光 |
| 火队 | 莱万汀 + 狼卫 + 秋栗 + 安塔尔 | A 莱万汀+佩丽卡+洁尔佩塔+补位（雷火剑） · B 莱万汀+卡缪+狼卫+艾尔黛拉（卡缪热启动） |
| 洛茜混伤队 | 洛茜 + 洁尔佩塔 + 佩丽卡 + 汤汤（备选：狼卫） | A1 洛茜+明河+诀+洁尔佩塔 · A2 洛茜+管理员+陈千语+佩丽卡 · B 洛茜+阿列什（钓鱼）+管理员+埃特拉（备选：陈千语） |

共 6 主方案 + 19 副方案（物理 3 / 自然 2 / 冰 3 / 电 2 / 火 4 / 洛茜 5）。原「明河+米米诺+诀+狼卫」物理主方案已移除；火队主方案改为 莱万汀+祀+诀+卡缪（备选狼卫）。逐条来源标 B站/NGA/TapTap/小黑盒 + 日期，页脚注明「社区汇总，非官方结论」。

---

## 我的 Box

- 首页与全角色页顶部的 `.boxbar` 显示 `我的 Box：已拥有 X / 36`，操作「同步角色 / 手动勾选 / 清空」；
  数据存 `localStorage["endfield_owned_ops"]`（干员 `file` 字符串数组）。
- 「同步角色」弹窗三个页签：
  - **森空岛凭证**：输入框粘贴 `data.content`（获取指引：登录森空岛网页版 → 访问 `https://web-api.skland.com/account/info/hg` → 复制 `data.content`）；
    前端带 `cred` 头尝试社区工具的 `zonai.skland.com` 绑定/角色接口，按名称或 file 匹配 36 人。成功提示「已同步 X 名干员」，
    失败（含跨域/签名/过期）提示「凭证无效或已过期，请重新获取」。凭证仅保存在页面内存，关闭弹窗/按 Esc 即清空，**不写 localStorage、不写日志**。
  - **UID 查询**：尝试公开展示柜接口（`enka.network`），成功提示「仅同步到展示柜角色，可继续手动补齐」；失败提示暂不可用。
  - **手动勾选**：36 人复选框网格，离线可用，始终作为兜底。
- 全站联动：
  - 全角色页：已拥有高亮（左侧柠檬黄条）、未拥有降透明并标「未拥有」（仍可展开）；顶部「只看已拥有 / 全部」开关；
    展开区含「已拥有」勾选。
  - 配队页：**未设置 Box（已拥有=0）时只显示「未设置我的 Box，点击勾选已拥有干员」，不逐队列缺员**；设置后缺员干员头像带「缺」标，主方案/副方案显示「缺：某某」并置灰，**不删队**（ref 或任一备选已拥有即满足）。
  - 首页：开关「仅显示我能组的队伍」，只显示至少一套可组方案的流派；卡片显示「可组 n/m」，缺主方案干员时列出缺失。

## 养成计划

- 全角色卡展开里勾选「加入养成计划」（`.char-body` 内，不会触发展开/收起）；上限 12 人；存 `localStorage["endfield_plan_ops"]`。
- 首页/全角色页顶部按钮「养成计划 (N)」打开面板：已选干员（可移除）、合并材料表（仅解析 `keyMaterial` 里带数量如「红矛叶×84」的，
  按材料累加；每行可填「已有」本地相减显示缺口，不落库）；无数量条目单列「材料待确认，以游戏内为准」；375px 下面板全屏不撑破。

## 装备多方案（equipmentVariants）

- `characters[].equipmentVariants`：`[{label,isDefault,items:[4×part],note}]`；单方案也转单元素数组、不显示标签。
- 9 名双方案：明河（脉冲套/动火散件）、洁尔佩塔（4长息/3点剑+1长息）、米米诺（长息套/4生物辅助）、小刻（3拓荒+1涉渊/3动火+1旧锋）、洛茜（3警用+1纾难/3警用+1生物辅助）、别礼（点剑+潮涌/拓荒+潮涌手甲+悬河供氧栓×2）、汤汤（碾骨套/清波套）、祀（应龙3件+纾难印章/应龙3件+长息散件）、提弗洛斯（涉渊重手甲低潜/主能力护板高潜）。
- 配队页标签点击原地切换 4 格（不刷新/不折叠/不跳页）；375px 标签可换行不撑宽；祀第 4 格禁止武器名（`

## 我的 Box（手动 / 文件 / 粘贴 / 导出）

- 弹窗默认页签「手动勾选」（36 人复选框）；顺序：手动勾选 / 文件导入 / 森空岛凭证 / UID 查询。
- 文件导入：`.json/.txt/.csv`，FileReader 本地读取不联网；JSON 递归识别 name/cnName/charName/file/avatar/id，TXT/CSV 按逗号/空格/换行；成功「已从文件导入 X 名干员，忽略 Y 个未识别项」，无匹配「未识别到本站干员，请检查格式或改用手动勾选」。
- 粘贴名单导入（手动页签内）：逗号/换行分隔，一键匹配合并勾选。
- 导出 Box：复制名单 + 下载 `endfield-box.json`（含 owned/names），可再次导入闭环。
- 森空岛凭证 / UID 查询为可选实验页签，顶部固定「自动同步受跨域与接口签名限制，可能失败；失败属正常，请直接用手动勾选或文件导入。」「凭证仅存于当前会话内存，不写 localStorage。」；失败中性提示「当前环境无法自动查询（跨域/签名限制），请使用「文件导入」或「手动勾选」完成设置。」；查询前无报错。
- 未设置 Box：引导「未设置我的 Box，点击勾选已拥有干员」+「查看全角色示例」（临时按全部 36 人已拥有展示、不写 localStorage，退出/刷新恢复），不刷屏缺员；设置后首页/流派页有「补强建议」（纯规则统计缺失频率/单缺解锁数，不编造强度）。

## 全角色页搜索与筛选

搜索框（干员名即时过滤）+ 星级（全部/6/5/4 星）+ 职业（全部/近卫/术师/先锋/重装/辅助/突击），可与属性锚点、只看已拥有叠加；375px 换行不撑宽。

## 危机合约卡片

两张卡改为 `<a target=_blank rel="noopener noreferrer">` 外链，角标「查看 PV ›」；`pvUrl` 优先，空则 B站官方搜索页兜底（不编 BV 号）；保留 active/season。

## 武器弹窗与辅助外链

- 武器弹窗保留：基础/附加/技能属性、刷取地点文字、刻写券提示、无数据「该武器基质刷取地点待确认」；
  新增两个新窗口外链「互动地图查看地点」→ `https://opendfieldmap.cn/`、「基质规划器」→ `https://ef.yituliu.cn/`，
  以及小字「外链为第三方工具，本站不内嵌地图。」；`priority` 字段有数据才显示「词条优先：…」，当前无数据故不显示。
- **补录武器基质数据（维护）**：当前有 27 把角色引用武器没有公开 stats/farmLocations，弹窗照常显示「属性待确认」与
  「该武器基质刷取地点待确认」，不编造词条与地点，也不隐藏整把武器。后续补到数据时，**只改 `comps.json` 里对应武器的
  `stats`（`base` / `sub` / `skill`）与 `farmLocations` 数组**，再跑 `python tools/inline_data.py` 更新内嵌快照并部署即可；
  **页面代码不动**（武器名、图标、弹窗与外链逻辑已就绪）。
- 每套配队（主方案 + 每张副方案）底部除「生成一图流」外新增「生成速览图」：750×420 横版海报
  （ENDFIELD // 1.7 + 队伍名 + 每名干员一行：头像/名字/武器/装备摘要 + 底部来源/日期/非官方），失败同样提示「截图生成失败，请直接截屏」。
- 每套配队要点旁有排轴工具外链（新窗口、第三方）：「在 Endaxis 中打开此轴」→ `https://www.end-axis.com/`、
  「RotPilot 轴提示」→ `https://github.com/HermesStar37/EndfieldRotPilot`。

## 图标与来源

| 类型 | 来源 | 本地镜像 |
| --- | --- | --- |
| 干员头像 | [Moonholder/JASM-GameAssets](https://github.com/Moonholder/JASM-GameAssets)（社区拆包） | `images/characters/`（36） |
| 装备 / 武器 | [endfield.wiki.gg](https://endfield.wiki.gg/) `Category:Gear images` / `Category:Weapon images` | `images/items/` |

**加载顺序（头像、武器、装备一致）**：`./images/...` 本地（`avatarLocal`/`iconLocal`）→ 远程 `avatar`/`icon`
（`data-raw`）→ 元素色块 + 名称首字。色块为绝对定位小尺寸（随容器缩放），只在 `.is-fallback` 时出现，不会压住
名字/星级/职业。重抓：

```bash
python tools/fetch_item_icons.py            # 缺的才抓，缓存 verify-out/wiki-icons.json
python tools/download_icons.py --verify
```

已知：大潘武器「榜样」wiki 无条目 → 首字回退并标「图标待补」；「拓荒增量供养拴」实为「拓荒增量供氧栓」；
「显赫声明」以 wiki cnname「显赫声名」为准；社区称呼「钓鱼」= 阿列什。

---

## Windows 启动器 / 发布

- 便携版（Release `v1.7-portable`）：Actions `build-exe.yml` 构建，`EndfieldComps17-portable.zip`（onedir + 内置离线页面）
  与 `EndfieldComps17.exe`（onefile）。启动器先播约 1.8 秒开场动画，再 `msedge --app` 打开站点，断网回退本地 `index.html`。
- 单文件版在部分本机会被 PyInstaller 自解包拦截，用便携包；未签名 exe 首次运行点「更多信息 → 仍要运行」。
- 推 `v*` tag 或手动 `workflow_dispatch` 触发构建；tag 时自动挂 Release 资产（离线包内页面随 tag 更新）。

---

## 验收

```bash
python tools/verify_data.py        # 数据 / 引用 / 单源 / 快照一致性 → RESULT PASS
python tools/inline_data.py --check
python tools/smoke_cdp.py          # Edge 无头 CDP：94 项
python tools/make_report.py        # 回填 P0-EXEC.yml（84 行 P0）/ P1-TARGETS.yml（10 项）
```

覆盖：首页/详情/全角色/海报/武器弹窗、新配队、更新按钮三态（loading/最新/有更新/拉取失败）、本地优先与回退、
375px 单列不重叠、数据单源、更新记录只显示最新 1 条、子路径部署等。

---

## 已知限制（如实）

- 角色档案：`skillPriority` 为职业通用建议（米米诺用给定值）；`keyMaterial` 除米米诺外与无记录的 `substitute` 写「以游戏内为准」；
  `lore` / `coreMechanic` 据元素、职业、功能标签与配队资料写成。
- 装备：全部干员均为 4 个 `part` 图标槽（无 `kind:"set"`、无占位图、无「通用散件」）；135 个物品图标统一为透明 128×128 PNG（`tools/process_icons.py` 复跑即可）；`equipmentSource` 标「用户提供 1.7 配装」；米米诺不再有「纯猜测」警告。
- 武器属性：矩阵 26 条 + 指定 15 条 + 「联结点」地点；其余武器 `stats`/地点为空，弹窗显示待确认，不编造。
- 纯静态前端不爬 B站、不写回仓库；新配队由外部流程整理进 `comps.json` 并提交，页面「更新」拉取最新提交。
- 森空岛/Enka 同步接口可能因跨域或签名策略在浏览器内不可用：失败时给出规范提示，手动勾选始终可用（不是假功能）。
- 不做版本切换 / 搜索 / 后端；布局数值由 CDP 实测，**观感由用户截图终检**。
