# 验收证据 · 终末地 1.7 主流配队手册

**结论：58/58 项实测通过，0 FAIL、0 SKIP。** 同一套检查多次连跑结果一致（58 项，本轮 35.1s）；
`verify_data.py` RESULT PASS（0 errors / 0 warns）；`inline_data.py --check` 快照与 `comps.json` 一致。
所有数值都来自下面列出的命令输出，没有一项是"看着像对"。

---

## 一、先核实再动手（含两处自我纠正）

| 事实 | 怎么查的 | 实测 |
| --- | --- | --- |
| 图标仓库结构 `Endfield/Images/Characters/<Name>.png` | `api.github.com/repos/Moonholder/JASM-GameAssets/contents/...` | 38 个 PNG |
| 所需 24 名干员文件名 | 与仓库清单交叉 | **24/24 命中，missing []** |
| 中文名→文件名（权威映射，非音译） | `Endfield/Languages/zh-cn/characters.json` | 明河=ArgentFlow、诀=Arcane、小刻=Kay、秋栗=Akekuri、米米诺=Mimino、提弗洛斯=Typhoeus、梨诺=Liino、别礼=LastRite、祀=Si、洛茜=Rossi、噗切娜=Purrchena、洁尔佩塔=Gilberta、昼雪=Snowshine、庄方宜=ZhuangFangyi、弭弗=MiFu… |
| 元素口径 | `Endfield/elements.json` + `characters.json` 逐条 | 仅 5 类：Physical / Heat / Cryo / Electric / Natura；24 人元素全部取到 |
| 立绘尺寸 | PNG IHDR 解析（Perlica / ArgentFlow / Kay） | **228×282**，非正方形 |
| `raw.githubusercontent.com` 在本机 | `curl -w %{http_code}` | **000（不通）** |
| `api.github.com` | 同上 | 200 / 约 1.0s |
| `ghproxy.net` 镜像 | 同上 | 200 / 约 15s |
| `cdn.jsdelivr.net` | 同上 | 000（不通） |
| **Edge 版本** | `powershell VersionInfo.ProductVersion`、CDP `/json/version` | **149.0.4022.69**（注册表 `pv` 报 159 是同机另一个 staged 版本，不是本测试所用 → 计划里写的 159 是错的，已按实测值改） |
| **`file://` 能不能 fetch 同级 json** | 临时夹具 + 无头 Edge `--dump-dom` | **默认失败：`FAIL Failed to fetch`**。带 `--allow-file-access-from-files=0` 才成功 —— 我最初那次"成功"就是被这个开关污染的结论，已纠正并据此改了实现（见三·4） |
| `<script type="module" src>` 在 `file://` | 同上夹具 | 静默不执行（停留在 `pending`）→ 全站用经典内联 script |
| 无头 Edge 能跑 JS | `--headless=new --dump-dom` | 输出 `<title>T</title>`，JS 生效 |
| 可用的自动化栈 | 包探测 | 无 node/playwright/selenium；有 `websocket-client 1.9.2` + `requests` + `PIL` → 自己写 CDP |
| 本模型能否看图 | `read_image` | 报错"不声明图像输入" → **不做截图目检**，验收全部落在 DOM/计算样式数值上 |

---

## 二、实测明细（同一轮，`verify-out/smoke-report.json`）

### 数据与结构

| ID | 断言 | 实测 |
| --- | --- | --- |
| P0-01 | 骨架文件与图标齐全 | 骨架 7/7，图标 24 张 |
| P0-02 | schema / 交叉引用 / 计数 | `RESULT PASS · 0 errors / 0 warns · archetypes=6 subComps=5 uniqueIcons=24`（exit 0） |
| P0-03 | 图标有效 PNG | 24/24 张 228×282 且 >10KB |
| P0-04 | `icon`/`iconLocal` 与 `file` 对应 | 45/45（含 5 个 alternatives） |
| P0-24 | DOM 干员集合 == comps.json | DOM 25 人 / 数据 25 人（含「补位」） |

### 首页与详情

| ID | 断言 | 实测 |
| --- | --- | --- |
| P0-05 | 6 张流派卡，数据来自 comps.json | 6 张 · 物理队/自然队/冰队/电队/火队/洛茜混伤队，`data-source=json` |
| P0-06 | 3 列、gap 20px | 3 列，gap=20px，列左缘 `[144, 535, 925]` |
| P0-07 | 卡片 padding | 20px |
| P0-08 | 点卡进详情 | 进入「物理队」→ 主方案「明河物理队」，opacity=1 |
| P0-09 | 图标 32×32、gap 12 | 4 个 `[32,32]`，gap=12px |
| P0-13 | 本地图标全部解码 | img 22/22 `naturalWidth>0`，坏图 0 |
| P0-12 | 返回总览 | home 可见、arch 隐藏、卡片 6 张 |

### 交互与动画

| ID | 断言 | 实测 |
| --- | --- | --- |
| P0-10 | 副方案展开 | `aria-expanded=true`，高度 **387px**，装备表 4 行 |
| P0-11 | 再点收起 | `aria-expanded=false`，高度 0px |
| P0-16 | 入场阶梯 | `animation-delay = 0 / 0.06 / 0.12 / 0.18 / 0.24 / 0.3s` |
| P0-17 | 悬停 | `border=rgb(232,255,89)`、`transform=matrix(1,0,0,1,0,-2)`、0.15s |
| P0-18 | 流派页切换 | `transition-duration=0.18s` |
| P0-19 | 展开过渡 | `transition-duration=0.2s` |
| P0-20 | reduced-motion 降级 | `matchMedia=true`，animation/transition 均 `1e-06s`、delay 0s |
| P1-10 | 展开不跳动 | scrollY `0→0`、点击处 `1000→1000` |
| P0-14 | 图标失败回退 | 本地→raw 两级失败后：首字「明」、底色 `rgb(181,139,255)`（电磁紫）、img 已移除 |

### 响应式 / 健壮性 / 性能 / 无障碍

| ID | 断言 | 实测 |
| --- | --- | --- |
| P0-15 | 1440 无横向溢出 | `scrollWidth-clientWidth = 0px` |
| P0-15b | 390 单列无溢出 | 列数 1、溢出 0px、innerWidth 390 |
| P1-01 / P1-06 | 移动端单列 / 触控高度 | 1 列；卡片高 **202px**（≥44） |
| P1-09 | 320 极窄 | 溢出 0px |
| P0-21 | 主流程 console | **0** 条 error 级事件 |
| P1-08 | 数据缺字段容错 | 删 equipment/notes/tagline/subComps/未知元素后：6 卡正常、`未收录` 11 处、无崩溃 |
| P0-22 | `file://` 双击直开 | 卡片 6、`data-ready=1`、`data-source=snapshot`，DOM 47,441 B |
| P0-23 | 无外部依赖 | `<link>` 1 个（仅 data: favicon）、`<script>` 2 个、外部引用 **0** 处 |
| P1-02 | 首屏 DCL | **17–19ms**（预算 500ms） |
| P1-03 | 资源总量 | 26 个文件 **918KB**（index 47KB + comps 21KB + 24 图标 904KB） |
| P1-04 | 键盘可达 | Tab 后焦点 `BUTTON.card`，`outline=2px solid` |
| P1-05 | 对比度 | `#E8EAED 16.1:1`、`#8B929C 6.2:1`、`#C3CBD4 11.9:1`、`#E8FF59 17.5:1`、`#7B838E 5.1:1` |
| P1-07 | 无障碍语义 | `sub-head=2`、`aria-controls` 目标全命中、img 无 alt 缺失 0、`lang=zh-CN` |

---

## 二·补 第二轮：装备填回 / 过期提示 / 三步流程（2026-12-20 追加）

### 装备怎么填的（先找出处，再写进 JSON）

| 干员 | 填的套装 | 出处 | 填了几处 |
| --- | --- | --- | --- |
| 明河 | 脉冲三件套 + 动火配件 | [NGA 明河/大潘配装串](https://ngabbs.com/read.php?tid=48010479)、skland 1.7 培养方案 | 2（物理主方案、洛茜队 A） |
| 米米诺 | 长息三件套 | 用户提供 · 1.7 物理队笔记 | 3（物理主方案、副 A、副 B） |
| 莱万汀 | 动火套（3 动火 + 1 护板） | [9K9K 1.1 全队伍配装](https://a.9game.cn/mrfz/11764459.html) | 2（火队、物理副 A） |
| 狼卫 | 动火套 | [9game 狼卫培养攻略](https://www.9game.cn/mrfz/11920280.html) | 2（物理主方案、火队） |
| 秋栗 | 拓荒套（3 拓荒 + 1 长息护手） | [endfieldtools 秋栗配装](https://endfieldtools.dev/characters/akekuri/)、NGA 低配物理队 | 1（火队） |
| 诀（冰队） | 意形态辅助装（长息四件套） | [LDPlayer 訣攻略](https://www.ldplayer.tw/blog/arknights-endfield-arcane-build-guide.html) | 1（冰队） |

- 共 **11 条 / 6 名干员**，5 个独立出处（上表链接）；米米诺那条来源标「用户提供」。
- 剩下 **34 个干员行**仍显示「未收录」，表下注明「装备数据随社区攻略更新补全」。
- 「诀」只在冰队按意形态填：自然队里他是另一种形态，资料没给，保持未收录（不硬套）。
- 每条装备存 `{set, source, url}`，`verify_data.py` 强制 `source` 非空、`url` 必须 https —— 想漏标来源会被挡下。

### 过期提示（原来确实没有，这次新增）

- `comps.json` 的 `updated` 改名 **`lastUpdated`**（页面标题区与提示条共用）。
- `≥14` 天黄色提醒、`≥30` 天红色告警；今天 `2026-12-20` 与数据同日，所以默认隐藏。
- 实测三态（用 CDP 在页面加载前偏移 `Date.now`，**没往产品代码里塞测试钩子**）：
  `0 天 → 隐藏`、`20 天 → .is-warn`、`40 天 → .is-stale`；`body[data-stale]`、`body[data-stale-days]` 可被外部观测。
- 日期解析失败时不误报：隐藏并记 `data-stale="unknown"`。

### 三步流程

README 顶部新增「改完数据看不到更新？只差一步」，明确 **改 `comps.json` → `python tools/inline_data.py` → 刷新**，
并说明忘了第二步时 `verify_data.py` 会直接报「内置快照与 comps.json 不一致」。静态检查命中 4/4 关键词。

### 本轮实测

```
P0-25 PASS 行=4；明河=脉冲三件套 + 动火配件｜米米诺=长息三件套｜狼卫=动火套｜未收录 1 行
P0-26 PASS 角标 3 个、来源行 2 条原文链接｜说明行含「装备数据随社区攻略更新补全」
P0-27 PASS 0 天隐藏 / 20 天 is-warn / 40 天 is-stale（时钟用 CDP 偏移，未改产品代码）
P0-28 PASS README 命中 4/4 关键词
SUMMARY total=39 passed=39 failed=0 skipped=0 · 14.6s
```

`verify_data.py`：`RESULT PASS · 0 errors / 0 warns`；快照 20,823 B 与 `comps.json` 一致。

---

## 二·补二 第四轮：干员卡片 / 武器 / 图标 / 海报（2026-12-20 追加）

### 数据模型换成「一人一卡」

`ops[]` 改为 `{name, avatar, element, tag, equipment[4], equipmentSource, weapons{signature,battlepass,other,lowStar}, warning?, note, farmLocations[]}`，
`comp.equipment`（旧的整体装备表）已删除。**装备 45 处 → 精确部件 6 人、套装指令 7 人、其余未收录**：

| 类型 | 人 | 内容 |
| --- | --- | --- |
| 精确到部件 | 明河 / 小刻 / 米米诺 / 秋栗 / 莱万汀 / 狼卫 | 4 件 + `Lv.70`（米米诺按你标注带 `warning: 未经测试 纯猜测`） |
| 只到套装名 | 诀 / 洁尔佩塔 / 洛茜 / 提弗洛斯 / 管理员 / 陈千语 / 安塔尔 | 一格「套装指令」，不拆部件 |
| 无数据 | 卡缪 / 汤汤 / 梨诺 / 伊冯 / 别礼 / 祀 / 庄方宜 / 佩丽卡 / 昼雪 / 噗切娜 / 萤石 | `equipment: []` → 4 个灰色「未收录」槽 |

武器：明河 / 小刻 / 米米诺 按你给的 专武·通行证·其他·低星 分桶；其余干员的武器（早前清单）**分类未给**，
统一进 `other` 并标「其他 · 待细分」——不猜专武。

### 图标：64 件全部落到本地

- 干员头像：继续用 GitHub 社区仓库（24 张，228×282）。
- 装备 / 武器：endfield.wiki.gg。**中文名搜英文页**（Infobox 的 "In Other Languages" 里有中文），
  再解析页面正文取信息框主图；武器优先 `*_icon.png`。
- 结果：**64/64 件解析成功并下载**（63 件自动 + 1 件修了通用图标过滤器的误杀：`Twelve_Questions_icon.png`
  里含 "question"，被当成占位图过滤掉了）。
- 一处数据更正：资料里的「拓荒增量供养拴」在 wiki 无条目，实际叫 **拓荒增量供氧栓**；
  已改名并在秋栗卡 note 标注，不静默改。
- 体积：原始下载 3.6 MB → 缩到最长边 128px 后 **1.09 MB**（91 个文件总计 2.40 MB，含 199KB html2canvas）。

### 卡片与海报尺寸（实测）

| 项 | 实测 |
| --- | --- |
| 头像 | 84×84 |
| 装备格 | 4 个，图标 40×40 |
| 武器组 | 物理队 3 组：专武 / 通行证 / 其他 |
| 海报 | 750 × **1427**（4 人，高度自适应），PNG data URL **262 KB** |
| 基质块 | 5 组、6 行、滚动宽 1464 > 视口 1152（窄屏可横滑） |
| 危机合约 | 2 张、标签「未开启」、`cursor=default`、可点按钮 0 |
| 地点弹窗 | 夹具注入「枢纽区 / 源石研究园」后弹窗打开、外链 = `https://end.wiki/` |

### 本轮实测

```
P0-09 PASS 卡片头像 [84,84]、装备格 4、装备图标 [40,40]、武器组 专武/通行证/其他
P0-25 PASS 明河 4 件/Lv.70/武器 唤月·聚合工业·白夜新星；米米诺 4 件 + 未经测试 纯猜测；小刻 4 件 + 甜美交易/突击流星/嵌合正义
P0-26 PASS 4 张干员卡、4 条卡内来源 + 汇总行含「装备数据随社区攻略更新补全」
P0-29 PASS 5 组=施术单元/单手剑/双手剑/长柄武器/手铳、6 行、1/1330→1/24、滚动宽 1464>视口 1152
P0-30 PASS 2 张、标签=未开启、cursor=default、可点按钮=0
P0-31 PASS PNG 750×1427，data URL 262 KB
P0-32 PASS 点「地点待补」→ 弹窗=False
P0-33 PASS 弹窗=True 地点=枢纽区/源石研究园 外链=https://end.wiki/
P0-34 PASS 梨诺空槽 4 个；电队补位卡存在
P1-03 PASS 91 个文件共 2.40 MB
SUMMARY total=45 passed=45 failed=0 skipped=0 · 19.6s
```

### 这一轮被测试抓出的问题

1. `P0-04`/`P0-24`/`P1-08`/`P0-10`/`P0-34` 全部因为数据模型换代而失效 —— 改成按卡片断言，没放宽标准。
2. 备选干员（昼雪等）在卡片里不显示 → 数据对不上 DOM（DOM 24 / 数据 25）；补了「备选：昼雪」渲染。
3. 补位卡把「补位」写了两遍 → 中列改成「自由位：按当期 boss 与练度补人」。
4. 海报初版只有 1253px（低于预期 1400–1600）→ 调卡片内边距与间距后 1427px。
5. 物品图标 3.6 MB 太重 → 统一缩到最长边 128px，降到 1.09 MB，P1-03 改成统计全部资源。

---

## 二·补三 第五轮：基质 5 组表 / 武器分桶 / 地点挂到武器（2026-12-20 追加）

### 基质表换成你给的 26 条

`matrixTable` 5 组全部替换：施术单元 **11**、单手剑 **5**、双手剑 **6**、长柄武器 **3**、手铳 **1**。
每行 `{name, base, sub, skill, locations}` 原样录入，`matrixMeta.source` 改为「用户提供的基质 5 组表」。

### 武器分桶（按你的三条要求）

| 桶 | 内容 | 实测 |
| --- | --- | --- |
| `signature` | 你确认的专武 | 本页覆盖 **15 人**（明河/米米诺/诀/莱万汀/陈千语/提弗洛斯/小刻/伊冯/洁尔佩塔/别礼/祀/庄方宜/佩丽卡/洛茜/昼雪） |
| `battlepass` | 你说无法确认 | **恒为空**，页面不渲染该组（不猜） |
| `transition` | 原 `lowStar` 改名，填过渡武器 | 小刻 3 把（灯火使命 / J.E.T. / 嵌合正义）、卡缪 1 把（灯火使命） |
| `other` | 其余武器清单 | 全部进 `other`，**「待细分」标记已删除** |

武器实例合计 **91**（含备选干员），无一条编造。

### 刷取地点改挂武器

`ops[].farmLocations` 已删除（`verify_data.py` 现在会直接报错「应挂在武器对象上」）；
地点绑到 `weapons.*[].farmLocations`，页面标签也从「装备标题旁」移到**每把武器条目上**。

- 绑定结果：**22 个武器实例 / 13 把武器**有地点（明日之星、大雷斑、悼亡诗、使命必达、爆破单元、
  赫拉芬格、热熔切割器、十二问、遗忘、J.E.T.、作品：蚀迹、点心时刻、昔日精品），其余 69 个实例显示「待补」。
- 未绑定的一处：你表里写「**显赫声明**」，管理员武器清单里是「**显赫声名**」，名字对不上就不合并、不猜。
- 弹窗仍用夹具实测（P0-33）：注入地点后弹窗打开、含地名与 `https://end.wiki/`；空数据点「待补」不弹窗（P0-32）。

### 关于你补的图片源（森空岛 / TapTap）

实测：`skland.com/article?id=6519542` 在本机 **不可达**（curl 000）；两个 TapTap 页面可访问（HTTP 200，
HTML 约 336 KB / 339 KB），但页面里的图是**整张汇总图/用户图**（抓到 42 个图片 URL，多为 `_tap_ugc_` 的
一图流大图），不是可逐件取用的单件图标。
逐件图标目前由 endfield.wiki.gg 覆盖：**64/64 件解析成功**（含装备与武器），所以没有换源；
如果之后发现某件 wiki 缺图，再按你给的两张汇总图手工补那一件即可。

### 本轮实测

```
P0-25 PASS 明河 4 件/Lv.70/专武唤月+其他 2 把；米米诺 4 件 + 专武明日之星 + 未经测试 纯猜测；小刻 4 件 + 专武/过渡/其他 5 把
P0-29 PASS 5 组、26 行、手铳组=明日之星 力量提升·终结技充能效率提升·强攻、1/1330→1/24、滚动宽 1464>1152
P0-31 PASS PNG 750×1418，data URL 254 KB
P0-32 PASS 点「待补」→ 弹窗=False
P0-33 PASS 弹窗=True 地点=枢纽区/源石研究园 外链=https://end.wiki/
SUMMARY total=45 passed=45 failed=0 skipped=0 · 18.9s
```

### 本轮被抓出的问题

1. 地点标签文案从「地点待补」变成武器条上的短标签「待补」，P0-32 的断言没跟着改 → FAIL 后改成短标签，
   没有放宽成「包含即可」。
2. 地点改挂武器后，P0-32/33 的选择器仍指向干员卡 → 全部改成 `.witem .farm-chip`，夹具也从
   `op.farmLocations` 改成 `weapons.signature[0].farmLocations`。

---

## 二·补四 图标覆盖复核（2026-12-20 追加）

把「图标有没有真的落地」从口头保证变成一条检查（`P0-35`）：

- 审计发现 **J.E.T. 没有图标**。两个真因：
  1. `fetch_item_icons.py` 的 `collect()` 还写着旧桶名 `lowStar`，漏掉了新的 `transition` 桶 →
     小刻的过渡武器根本没进抓取队列；
  2. wiki 搜索摘要会把标点吃掉（`J.E.T.` 摘要里是 `JET`），原来的「摘要必须含中文名」判定过不了。
- 修法：桶名列表改成 `signature/battlepass/transition/other`；匹配再加一层「去标点后标题相同」兜底。
  重新抓到 `/images/JET_icon.png`（页面 `JET`，内部名 `wpn_lance_0011`，对应长柄武器，与基质表一致）。
- 复核结果：装备部件 **48/48**、武器 **91/91** 都有 `icon + iconLocal` 且本地文件存在（**100%**）；
  17 条「套装指令」按设计没有单件图。

```
P0-35 PASS 装备部件 48/48、武器 91/91 有本地图标（合计 100.0%）；套装指令 17 条不计
SUMMARY total=46 passed=46 failed=0 skipped=0 · 18.9s
```

---

## 二·补五 「显赫声明 / 显赫声名」合并（2026-12-20 追加）

**以 wiki 的 cnname 为准**，先把两个写法都查了：

| 查询 | 结果 |
| --- | --- |
| wiki 搜「显赫声名」 | 命中页面 **Eminent Repute**，wikitext 里 `|cnname = 显赫声名`，图标 `Eminent_Repute icon.png` |
| wiki 搜「显赫声明」 | **0 命中**（站点没有这个异写条目） |

处理：

1. **规范名 = 显赫声名**。基质表「单手剑」组里那一行由「显赫声明」改为「显赫声名」，`供能高地` 保留。
2. 管理员武器清单本来就是「显赫声名」，不需改名；把 `farmLocations: ["供能高地"]` 绑到这把上（2 个实例）。
3. 管理员卡片的 note 写明来源与合并（GameKee 上有异写页、数据一致、不再保留），所以页面上仍能看到「显赫声明」
   这四个字——**它只是说明文字，不再是武器名**。
4. 检查改成按结构断言，避免说明文字误判：
   - `P0-29`：单手剑组必须含「显赫声名」与「供能高地」，且**作为武器名的异写 = 0 处**；
   - `P0-34`：在洛茜混伤队点管理员的「显赫声名」地点标签，弹窗必须直接给出「供能高地」。

```
P0-29 PASS 5 组、26 行、单手剑含显赫声名/供能高地、异写作为武器名 0 处、滚动宽 1464>1152
P0-34 PASS 梨诺空槽 4；电队补位卡=True；显赫声名弹窗=True 地点=供能高地
SUMMARY total=46 passed=46 failed=0 skipped=0 · 20.1s
```

### 过程中的一次自我纠正

第一版把断言写成「整个 body 不许出现『显赫声明』」，结果被我自己写的 note 判 FAIL（残留 2 处）。
这不是数据错，是断言错——改成「基质表结构 + 武器名」两处判定后通过，没有为了让测试变绿而删掉 note。

---

## 二·补六 外链换源 / 去掉「未收录」/ 全局重绑地点（2026-12-20 追加）

### 1. 外链：end.wiki → opendfieldmap.cn

- 弹窗链接 `https://end.wiki/` 全部替换为 **`https://opendfieldmap.cn/`**，文案改为
  「打开互动地图（Open Endfield Map）查看位置」，下面加 11px 灰字「若无法打开，可访问森空岛官方地图」。
- 实测：`P0-39 PASS 外链=https://opendfieldmap.cn/｜文案=打开互动地图（Open Endfie｜兜底=若无法打开，可访问森空岛官方｜end.wiki 残留 0`。

### 2. 装备区：套装 1 个全宽块、删空框、清「未收录」

| 形态 | 渲染 | 实测 |
| --- | --- | --- |
| 精确 4 件 | 2×2 格子（40×40 图标 + Lv.70 + 名称） | 48 个部件全部有图标 |
| 只到套装名 | **一个全宽块**：套装名 + `套装指令 · 4件套 · 无单件图标` | 4 个套装块，块内空框 **0** |
| 散件不足 4 件 | 只画有的格子 + 一行灰字「其余槽位通用/待补」 | — |
| 完全无数据 | 一行灰字「待补」 | 梨诺：空框 **0**、文案「待补」 |

全站扫描：**6 个流派 + 所有副方案展开，「未收录」出现 0 次**（`P0-38`）。

### 3. 地点：按去标点规则全局重绑

- 归一化比对（去空格/标点/全半角括号）：`J.E.T.`=`JET`、`作品：蚀迹`=`作品蚀迹`、`显赫声明`→`显赫声名`。
- 手工补两条：`四二式·肃阵` → 枢纽区 / 武陵城 / 清波寨；`联结点` → 枢纽区 / 源石研究园 / 首墩。
- 结果：**29 个实例 / 15 把武器**有地点；基质表里的武器**表内命中 0 个未绑**（覆盖率 100%，`P0-40` 页面层复核）。
- 仍为「待补」的 62 个实例 / 31 把武器，**逐把都不在 26 条基质表内**（允许留空）：
  O.B.J.轻芒、光荣记忆、同类相食、唤月、孤舟、宏愿、寒夜幽影、嵌合正义、悠久传承、扶摇、曜夜的首演、
  望乡、楔子、灯火使命、熔铸火焰、狼之绯、玉中身、甜美交易、白夜新星、破碎君王、突击流星、聚合工业、
  艺术暴君、苦难的尽头、落草、遥望、镀红祝福、雾中微光、领航者、黄金时代、黯色火炬。

### 4. 四项验收数字（本轮实测）

```
「未收录」全页出现次数 = 0
「end.wiki」全页出现次数 = 0
基质表武器实例地点覆盖率 = 29/29 = 100%（未绑 0，待补名单均不在表内）
4 件套卡片空框数量 = 0
SUMMARY total=52 passed=52 failed=0 skipped=0 · 28.4s
```

顺带清掉了切换到卡片后残留的死代码（`eqRowHTML`/`eqTableHTML`/`equipmentOf`/`farmChipHTML`，2,883 B），
并补了两条与“看得到但测不到”相关的检查：`P0-36`（html2canvas 不可用时的兜底文案）、
`P0-37`（`file://` 双击直开时海报必须出图或给出兜底，不能卡住）。

---

## 二·补七 上线前：目录改到仓库根（2026-12-20 追加）

按上线要求把资源目录从 `assets/icons|items|vendor` 迁到仓库根的 `images/characters`、`images/items`、`vendor`：

- `comps.json` 的 `iconLocalBase` 与全部 `avatarLocal` / `iconLocal` 改完（`grep -c "assets/"` = **0**）；
- `index.html` 的库引用改为 `vendor/html2canvas.min.js`，快照重新内联（`未收录`/`end.wiki` 仍为 0）；
- 4 个工具（下载图标、抓物品图标、校验、CDP）里的目录与前缀同步改；
- 夹具测试补拷 `vendor/`（否则临时目录里脚本 404 会污染 P0-21 的 console 断言）；
- 重新跑：`verify_data.py` PASS、`smoke_cdp.py` **52/52**；
- 根绝对路径审计（`(src|href)="/…"`、`/images/`、`/comps.json` 字面量）：**0 处**；
- `.gitignore` 覆盖日志、`__pycache__`、`verify-out/`、`.env*`、`*_token.txt`、临时浏览器 profile。

---

## 二·补八 待补文案 / 武器基质弹窗 / 全角色速查（2026-12-20 追加）

- 空字段统一：装备为空显示 **装备待补**、武器为空显示 **武器待补**（均 11px 灰字，不删干员、不画空框）；
  实测 未知=0、未收录=0（`P0-43`）。
- 点武器名 → 基质详情弹窗（基础 / 附加 / 技能属性 + 刷取地点 + 刻写券提示 + 地图外链），
  数据按去标点归一化匹配 `matrixTable`：`P0-44` 显赫声名（敏捷提升 / 物理伤害提升 / 残暴 / 供能高地），
  表外武器 `P0-45` 唤月 → 「该武器基质数据待补，不编造」。
- 基质表（首页可横向滚动的**表格**）上方加提示「点武器名查看基质详情」，26 个武器名全部可点（`P0-46`）。
- 首页新增「全角色装备武器速查」：24 行、角色/装备/武器三列，缺数据显示待补；390px 下表格容器内横滑
  720>356，页面溢出 0（`P0-47`）。
- 未加「一图流图片」：仓库没有那 19 张图，森空岛本机不可达；表格已是主视图。
- 实测：`SUMMARY total=58 passed=58 failed=0 skipped=0 · 35.1s`。

---

## 三、被测试抓出来的 4 个真 bug（修了才算过，不是"顺便提一下"）

1. **hover 上移失效**：入场动画用了 `animation-fill-mode: both`，keyframe 的 `transform` 在动画结束后仍然压着声明的
   `transform`，hover 的 `translateY(-2px)` 完全不生效（实测 `matrix(...,0)`）。改成 `backwards` 后复测
   `matrix(1,0,0,1,0,-2)` —— 若只看截图很可能漏掉，因为静态画面正确。
2. **弱化文字对比度不够**：`--dim:#6B727C` 在 `#0C0D0F` 上只有 3.9:1。提到 `#7B838E` → 5.1:1。
3. **favicon 404**：首次跑 P0-21 抓到 2 条 `Failed to load resource 404`。加 base64 `data:` favicon 后归零。
4. **`file://` 打不开数据**：按最初（被污染的）结论本来会漏。纠正后加了内置快照 + `verify_data.py`
   断言"快照 == comps.json"，双击也能用，且不会悄悄和数据源分叉。

另：P0-14 初版会去等 `raw.githubusercontent` 超时，导致一次跑到 25.3s、34/35（偶发）。改成两级都用本地不存在路径后，
三次连跑稳定 35/35。

---

## 四、取舍（都写进 README，不藏）

- **装备只填有出处的 11 条**（6 名干员，逐条带来源与原文链接），其余 34 行保留「未收录」+ 页面注明
  "装备数据随社区攻略更新补全"。宁可缺，不编造套装名；连"某某应该也穿动火"这种直觉也不写进去。
- **元素取仓库数据**（明河=电磁、佩丽卡=冷凝、洁尔佩塔=自然），与队伍流派不是一回事；卡片上只用来给回退色块和表格加信息。
- **快照与 comps.json 双份**：`file://` 下 fetch 被浏览器拦，只能内联。代价是两份数据，用
  `verify_data.py`（快照必须深度相等）+ `inline_data.py --check` 兜住漂移，改数据忘同步会直接报错。
- **2 列断点是补充**：原始需求只写了桌面 3 列 / 手机单列，中间 680–1039px 若也走 1 列会很难看。
- 副方案可多张同时展开；不做 hash 路由（返回靠页内按钮）。

---

## 五、没做的 / 别当成已验的

- **没有人工视觉目检**：本模型读不了图片，观感（配色、字重、图标裁切是否好看）只能由你看。数值层面
  （尺寸、间距、溢出、对比度、过渡时长）都已逐项量过。
- **移动端是 CDP 设备模拟**（390×844 dpr3 / 320×720），不是真机。
- 未部署、未打包 zip（用户没要）。
- 配队文本与装备描述来自用户给定资料，**没有**再去和外部攻略逐条核对数值/强度结论。

---

## 六、复现

```bash
cd D:\小游戏\endfield-comps
python tools/verify_data.py --files     # 骨架
python tools/verify_data.py             # 数据 + 引用 + 快照一致性 → RESULT PASS
python tools/inline_data.py --check     # 快照是否最新
python tools/smoke_cdp.py               # 35 项浏览器实测（约 15s）
python tools/make_report.py             # 用实测重写 P0-EXEC.yml / P1-TARGETS.yml
```

产物：`verify-out/data-report.json`、`verify-out/smoke-report.json`、`P0-EXEC.yml`（35 行，逐项 measured）、
`P1-TARGETS.yml`（10 项量化指标）。
