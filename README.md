# 终末地 1.7 · 主流配队手册

静态页面：首页六个流派 → 点进流派看主方案 + 副方案 → 点副方案原地展开。干员按**卡片**展示
（左头像 / 中 2×2 装备图标格 / 右武器按专武·通行证·其他·低星分组），每套配队可**生成一图流海报**。
无框架、无运行时 CDN、无后端；数据在 `comps.json`。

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

忘了第 2 步：`verify_data.py` 会直接报「内置快照与 comps.json 不一致」，不会带着旧数据发出去。

---

## 目录

```
index.html                  单文件页面（内联 CSS/JS + 数据快照）
comps.json                  唯一数据源
images/characters/*.png     24 张干员头像（228×282）
images/items/*.png          65 张装备/武器图标（来自 endfield.wiki.gg，缩到 128px）
vendor/html2canvas.min.js   海报渲染库（1.4.1，本地，运行时 0 CDN）
tools/download_icons.py     抓干员头像（GitHub raw → ghproxy 兜底）
tools/fetch_item_icons.py   抓装备/武器图标（wiki 中文名搜索 → 页面主图）
tools/inline_data.py        把 comps.json 内联成快照（--check 只检查）
tools/verify_data.py        数据/引用/计数/快照一致性
tools/smoke_cdp.py          Edge 无头 + CDP 实测（45 项）
tools/make_report.py        把实测写进 P0-EXEC.yml / P1-TARGETS.yml
verify-out/                 验收产物（data-report / smoke-report / wiki-icons 缓存）
```

---

## 数据结构

### 干员（`ops[]`，一人一卡）

```jsonc
{
  "name": "明河",
  "file": "ArgentFlow",                    // 头像文件名（GitHub 仓库里的 InternalName）
  "avatar": "https://raw.githubusercontent.com/…/ArgentFlow.png",
  "avatarLocal": "images/characters/ArgentFlow.png",
  "element": "electric",
  "tag": "",                               // 元素/UP/新角色角标，空串则不显示
  "equipment": [                           // 0 件 = 未收录；1 条 = 套装指令；4 条 = 精确部件
    { "name": "脉冲式轻甲", "icon": "https://endfield.wiki.gg/images/…", "iconLocal": "images/items/item_….png", "level": 70, "kind": "part" }
  ],
  "equipmentSource": "社区 1.7 物理队攻略（用户提供）",
  "weapons": {                             // 四个桶，没有就给 []
    "signature":  [{ "name": "唤月",     "icon": "…", "iconLocal": "…", "farmLocations": ["枢纽区","源石研究园"] }],
    "battlepass": [],                      // 通行证池无法确认 → 恒为空，页面不渲染该组
    "transition": [],                      // 过渡武器（原 lowStar 桶改名，含义改为「过渡」）
    "other":      [{ "name": "聚合工业", "icon": "…", "iconLocal": "…", "farmLocations": [] }]
  },
  "warning": "未经测试 纯猜测",             // 配装是推测时才出现
  "note": "辅助位可换「动火用三件套 + 长息散件」。",
  "alternatives": [ … ]                    // 同槽位备选（渲染成「备选：昼雪」）
}
```

### 基质表 / 危机合约

```jsonc
"matrixTable": [ { "type": "施术单元", "rows": [ { "name": "使命必达", "base": "意志", "sub": "终结", "skill": "追袭", "locations": ["枢纽区","研究园"] } ] } ],
"matrixMeta": { "note": "…", "source": "…", "url": "…", "pending": "其余武器的基质表待补…" },
"endfieldCC":  { "active": false, "season": "", "tiers": [] },
"arknightsCC": { "active": false, "season": "", "tiers": [] }
```

`matrixTable` 固定 5 组、顺序为 施术单元 / 单手剑 / 双手剑 / 长柄武器 / 手铳；某组没数据时 `rows: []`，
页面显示「数据待补」，不编造。

---

## 首页新增：全角色装备武器速查 & 武器基质弹窗

- 首页「流派卡」下方依次是：`// 基质刷取一图流`（可左右滑动的**表格**，不是图片）→ `// 全角色装备武器速查`
  → 危机合约灰卡。
- **全角色速查表**：24 名干员一行，列为 `角色 / 装备 / 武器`；装备来自各干员的 `equipment`，武器按
  `专武 / 通行证 / 过渡 / 其他` 前缀列出。没有数据的格子显示灰色小字 `待补`（不留空、不写「未知」）。
  窄屏时表格在自身容器内横向滑动（`min-width:720px`），不撑破页面。
- **点武器名**（干员卡片里的武器，或基质表里的武器名）→ 弹出「武器基质」：
  武器类型 / 基础属性 / 附加属性 / 技能属性 / 刷取地点。数据来自 `matrixTable`（按去空格去标点后的名字匹配）。
  表里没有的武器 → 弹窗显示 **「该武器基质数据待补，不编造」**，没有地点。
- **空字段**：装备为空 → `装备待补`（11px 灰字，保留头像）；武器为空 → `武器待补`。全站没有「未知」「未收录」。
- 关于「一图流图片」：没有采用外部汇总图，页面保留可滚动表格作为主视图（按你的原话：图片不能替代表格）。
  当前仓库里也没有森空岛那 19 张图，且该站本机不可达，所以未加图片区。

## 干员卡片

桌面三段：`104px 1fr 236px`

- **左**：84×84 头像 + 名字条；`tag` 非空时右上角挂角标（如「新角色」）。
- **中**：装备区三种形态——
  1. **精确 4 件**：2×2 格子，每格 40×40 图标 + `Lv.70` + 名称；
  2. **只到套装名**：**一个全宽块**（图标可选 + 套装名 + `套装指令 · 4件套 · 无单件图标`），不再画空框；
  3. **散件不足 4 件**：只画实际有的格子，底部一行 11px 灰字「其余槽位通用/待补」；
  4. **完全没有数据**：一行 11px 灰字「待补」——**全站不再有「未收录」字样，也没有虚线空框**。
  卡内带装备来源、`warning`（红色左边条）与 `note`。
- **右**：武器按 专武 / 通行证 / 过渡 / 其他 分组，每组只在该组有武器时出现；
  武器图 `object-fit: contain`（长条图不拉伸），装备图 `object-fit: cover`。
- **手机（<680px）**：头像行在上 → 装备格居中 → 武器栏在下方纵向排列，无横向溢出。

---

## 图标

| 类型 | 来源 | 本地镜像 |
| --- | --- | --- |
| 干员头像 | [Moonholder/JASM-GameAssets](https://github.com/Moonholder/JASM-GameAssets)（社区拆包） | `images/characters/` |
| 装备 / 武器 | [endfield.wiki.gg](https://endfield.wiki.gg/) 的 `Category:Gear images` / `Category:Weapon images` | `images/items/` |

**三级回退**：本地镜像 → 外链 → 元素色块 + 名称首字（不出现裂图）。头像 84×84、装备 40×40、
武器 32×20 `contain`。

重抓：

```bash
python tools/fetch_item_icons.py            # 缺的才抓，结果缓存到 verify-out/wiki-icons.json
python tools/fetch_item_icons.py --dry      # 只解析不下载
python tools/download_icons.py --verify     # 头像只校验
```

抓取方式（实测可用）：拿**中文名**在 wiki 搜（站点英文标题，但 Infobox 带 "In Other Languages"），
命中后解析页面正文取信息框主图；武器优先 `*_icon.png`。标点会被搜索摘要吃掉，所以匹配时还会按
「去标点后的标题」兜一次（`J.E.T.` → 页面 `JET`，图标 `/images/JET_icon.png`）。
中文→英文例：唤月 = Lunar Calling、艺术暴君 = Artzy Tyrannical、甜美交易 = Sweet Deal。

**覆盖率（`P0-35` 实测）**：装备部件 **48/48**、武器 **91/91** 都有本地图标（合计 100%）；
17 条「套装指令」按设计没有单件图标（只到套装名）。

**一处更正**：资料里的「拓荒增量供养拴」在 wiki 无对应条目，实际条目名是
**拓荒增量供氧栓**（Frontiers Extra O2 Tube）；数据已按条目名更正，并在秋栗卡的 note 里留了说明。

---

## 一图流海报

配队面板与每个副方案底部都有「生成一图流」：

- html2canvas 1.4.1（本地 `vendor/`，**只引这一个库**）；
- 750px 宽、深色底、直角卡片、细边框，**高度随干员数自适应**（4 人约 1400–1500px）；
- 内容：顶部 `ENDFIELD // 1.7` + 配队名 → 每名干员一张三段式卡片（纵向）→ 要点 → 来源 + 版本 + 「配队速查 · 非官方」；
- 出图后可「下载 PNG」；失败（`file://` 下 canvas 被污染等）显示
  **「截图生成失败，请直接截屏」**，并附错误原因。

---

## 基质刷取一图流

首页卡片下方独立区块：`// 基质刷取一图流`，顶部提示
「使用谷地刻写券可定向锁定词条，毕业概率从 1/1330 降至 1/24」，按 5 类武器分组（窄屏横向滑动）。
当前录入 **26 条**（施术单元 11 / 单手剑 5 / 双手剑 6 / 长柄武器 3 / 手铳 1），全部来自你给的 5 组表；
表外武器在武器条目上标「待补」，不猜。

## 危机合约（占位）

首页底部两张并排灰卡：`终末地 危机合约 / ENDFIELD CC`、`明日方舟 危机合约 / ARKNIGHTS CC`，
标签「未开启」、`cursor: default`、非 `<button>`、不可点、无悬停。数据在 `endfieldCC` / `arknightsCC`，
开季时把 `active` 改 `true`、填 `season` 即可（渲染已支持）。

## 刷取地点

地点挂在**每把武器**上（`weapons.*[].farmLocations`），不再挂干员：一把武器一个「地点 / 待补」小标签。
有地点 → 按钮 → 弹窗列地点 +「使用谷地刻写券可定向锁定词条」+
**「打开互动地图（Open Endfield Map）查看位置」→ https://opendfieldmap.cn/**，
下面还有一行 11px 灰字「若无法打开，可访问森空岛官方地图」；没地点 → 灰色「待补」，点击不弹窗。

> 绑定规则：名字**去空格去标点后比对**（`J.E.T.`=`JET`、`作品：蚀迹`=`作品蚀迹`、`显赫声明`→`显赫声名`）。
> 实测：**29 个武器实例 / 15 把武器**有地点（含手工补的 `四二式·肃阵`、`联结点`）；
> **61 个实例 / 31 把武器**仍是「待补」——经核对，它们**全都不在** 26 条基质表里（表内命中 0），
> 属于「确实没有公开数据」，逐个名单写在 EVIDENCE 里。
> 「显赫声明 / 显赫声名」已合并：以 wiki 条目 **Eminent Repute** 的 `cnname = 显赫声名` 为规范名，基质表按规范名录入，**供能高地**已绑到管理员那把上；GameKee 上的异写页面数据一致，不再保留。

---

## Windows 启动器（可选）

`launcher.py` + `app.ico`：先播约 1.8 秒无边框开场动画（深色底 + 柠檬黄 `//` + 进度条，点击/按任意键跳过），
再以 `msedge --app=<url> --window-size=1280,860` 打开站点（去地址栏，像独立桌面程序）；
线上 800ms 探测不可达就回退本地 `index.html`；找不到 Edge 依次退 Chrome、系统默认浏览器。

站点地址优先级：`--url` 参数 > 环境变量 `ENDFIELD_URL` > 同目录 `site.txt` > `launcher.py` 里的 `SITE_URL`
（当前已填 Pages 地址）。`--dry-run` 只打印决策、不开窗口，便于排查：

```bash
python launcher.py --dry-run                 # 打印会打开哪个地址、用哪个浏览器
python launcher.py --dry-run --url https://example.invalid/x/    # 验证不可达 → 回退本地
```

### 便携版直接下载

**不用自己打包**，Release 里已经是 CI 在 `windows-latest` 上构建的产物：

- Release 页：https://github.com/gggg2456/endfield-comps-17/releases/tag/v1.7-portable
- `EndfieldComps17-portable.zip` — **14,013,422 B（13.37 MB）**：解压后双击 `EndfieldComps17-portable.exe`；
  内含 `_internal/` 与**离线页面**（`index.html`、`comps.json`、`images/`、`vendor/`），断网自动回退本地页面
- `EndfieldComps17.exe` — **11,607,620 B（11.07 MB）**：单文件版，部分机器会被 PyInstaller 自解包拦截，跑不起来就用上面的便携包

> 说明：创建 Release 时新建的 `v1.7-portable` tag 会触发 `Build Windows EXE`，CI 会把这两个资产自动挂到同一个
> Release 上（所以 Release 里是 CI 构建的版本，不是本地手工包的版本）。重发版就重推一个 `v*` tag。

### 用 GitHub Actions 打包（推荐）

`.github/workflows/build-exe.yml`：Actions 页面手动 **Run workflow**，或推 `v*` tag 自动触发。
`windows-latest` 上跑 `pyinstaller==6.22.0`，一次出两个产物（在本次 run 的 **Artifacts** 里下载）：

| Artifact | 内容 | 本轮实测 |
| --- | --- | --- |
| `EndfieldComps17-windows` | 单文件 `EndfieldComps17.exe` | **11.37 MB** |
| `EndfieldComps17-portable` | `--onedir` 文件夹 + **内置 index.html/comps.json/images/vendor**，打成 zip | **13.85 MB** |

便携包里带了页面，所以**断网也能开**（启动器回退同目录 `index.html`）；单文件版只在 exe 旁边有
`index.html` 时才能离线回退。

**本机实测（同一份源码本地构建）**：

```
onedir  : --dry-run → exit 0，打印 site/target/browser  ✓
onefile : --dry-run → 超时 25s、exit 124、日志文件都没生成
          （PyInstaller 自解包阶段就失败，Python 还没启动）
```

结论：这台机器对 onefile 的临时目录解压有拦截（AV/策略），**与代码无关**；所以对外主推便携包，
单文件版留给能跑的环境。两个产物都由 CI 产出，构建本身是绿的。

本地手动打包（一般不需要）：

```bash
python -m PyInstaller --onedir --noconsole --icon=app.ico --name "EndfieldComps17-portable" launcher.py
```

> 两点和你给的配方不一样，原因写在这里：
> `--uac-execution-level` 在 PyInstaller 6.22 **不存在**（只有 `--uac-admin`/`--uac-uiaccess`），传了会构建失败；
> `--runtime-tmpdir` 不展开环境变量，会把 runner 的 `C:\Users\runneradmin\...` 写死进 exe，换机即失败，
> 所以不传，默认用系统 `%TEMP%`。

### SmartScreen

Windows 未签名 exe 首次运行会弹「Windows 已保护你的电脑」。点 **更多信息 → 仍要运行** 即可。
若想彻底免弹窗，需代码签名证书（本项目没有）。


---

## 验收

```bash
python tools/verify_data.py        # 数据 + 引用 + 快照一致性
python tools/inline_data.py --check
python tools/smoke_cdp.py          # Edge 无头 CDP：45 项
python tools/make_report.py        # 回填 P0-EXEC.yml / P1-TARGETS.yml
```

覆盖：卡片三段式尺寸、装备格/图标、武器分组、三名干员完整数据与 warning、来源与说明行、
基质 5 组与刻写券提示、危机合约不可点、海报 750 宽与高度自适应、地点待补不弹窗、地点弹窗
（夹具）+ end.wiki 外链、缺数据占位、以及原有的 3 列/单列、gap/padding、动画、reduced-motion、
键盘、对比度、溢出、`file://` 直开、console 零 error。

---

## 已知限制（如实）

- **装备**：精确到部件 6 人（明河/小刻/米米诺/秋栗/莱万汀/狼卫）；社区共识只到套装名的 7 人
  （诀/洁尔佩塔/洛茜/提弗洛斯/管理员/陈千语/安塔尔，以「套装指令」整格显示，不拆部件）；
  其余干员 `equipment: []` → 4 个灰色「未收录」槽，卡片框架保留。
- **米米诺**的四种件带 `warning: 未经测试 纯猜测`（你标注的），社区另一套「长息四件」写在 note 里。
- **武器分桶**：`signature` 只填你确认过的专武（本页出现 15 人）；`battlepass` **恒为空**（你说无法确认，不猜）；
  原 `lowStar` 按你的要求改名 `transition`，填一图流里的过渡项（小刻：灯火使命 / J.E.T. / 嵌合正义，卡缪：灯火使命）；
  其余武器全部进 `other`，**不再标「待细分」**。
- **刷取地点**：只绑基质表里同名的 13 把武器；表外的过渡/其他武器留空标「待补」（见上）。
- **刷取地点**：数据待补（见上），机制已就绪。
- **基质表**：只录 6 条有出处的，5 组结构齐备，其余「数据待补」。
- 我读不了图片，**卡片观感（头像裁切、图标清晰度、海报排版）需要你过一眼**；尺寸/溢出/对比度都是量过的。
- 1019px 以上 3 列、680–1039px 2 列、更窄 1 列；不做版本切换/搜索/筛选/后端。
