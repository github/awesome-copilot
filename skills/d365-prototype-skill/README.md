# d365-prototype-skill

**Dynamics 365 原型绘制规范 Skill 包（Windows / macOS 通用）** —— 指导 AI Agent 生成高还原度、交互一致、完全契合 Dynamics 365 OOTB 物理配置的 HTML 交互原型。

- **版本**：2026-10-26
- **本次修订（2026-10-26）**：修掉 `raw` 脚本与 `uiRules` 的运行期坑——视图里的 `<script>` 在解析期就能调用 `D365.*`（页头先放排队占位，runtime 就绪后按序补放，不再静默失效）；`onRecordLoad` 在表单**初始载入**时也触发（此前只有下钻触发）；同一字段在 BPF / Section 的重复锚点改值后互相同步，`uiRules` 读到的永远是刚改的值，`required` / `optional` / `readonly` / `editable` 对每一份锚点都生效，且 `editable` 不会解开构建期就锁定的副本（BPF 已完成阶段仍只读）。黄金样本补上 `uiRules` 与子网格 `parentField` 示例，探针 **100** 条，黄金基线重建为 `17b865eafdda`（配置指纹 `ab3f69253e45`，1445 行 / 306.1 KB）。
- **上次修订（2026-10-22）**：黄金样本按交付标准补齐（`contacts` 补摘要窗体、四张薄列表补到 5 行，7 实体 / 15 视图）；包合并为**单一跨平台包**——Windows 用 `python`、macOS 用 `python3`，其余内容与命令完全一致，不再维护平台分叉。`form.uiRules` 扩为业务规则式动作白名单（显隐 / 必填 / 只读 / 赋值），新增标准窗体 API `D365.setValue` / `setReadOnly` / `onChange` / `onRecordLoad` 与 `raw-script` 断言组（断言共 16 组）。黄金样本字段表 `examples/客户关系/实体字段表.xlsx` 随包收录（sha1 `0f911bbf1471`），黄金基线当时重建为 `ece526f82ce2`（2026-10-26 再次重建，见上）。
- **上次修订（2026-10-16）**：引入**渲染器 + 配置**，并把 **M2（BPF / 仪表板 / 自定义弹窗）** 一并落地。
  - **架构**：结构类规范不再靠手写与自检，而是由渲染器代码产生、由断言守住：`build.py`（字段表.xlsx + 配置 JSON → 渲染 → 校验 → 落盘，**校验不过就不出文件**）、`validate.py`（断言集）、`render/`（组件渲染，运行时交互机件一份）、`schema/config.md`（模型唯一需要读的规范）、`examples/客户关系/`（7 实体 / 15 视图黄金样本 + 100 条运行时断言的探针）。散文规范（本 README 的下半部分）保留为**回退路径与业务判断层**。
  - **M2 三块从 `raw` 平移进渲染器**：BPF（`render/bpf.py`：对勾常驻圆点、页脚三按钮常驻交给 CSS、**已完成阶段的字段由构建期派生只读三件套**）、仪表板六类图表（`render/dashboard.py`：宽度/堆叠高度/饼图角度全按数据算，不写像素字面值）、自定义弹窗（`render/custom_page.py`：页面定义与按钮认领，两组断言只查「有没有通路」）。两条路径（渲染器 / 手写）产出同一种标准。
  - **BPF 从「没人查」变成可查**：`validate.py --only bpf` 的构建期断言（对勾常驻 / 三态互斥 / 页脚只能是 0 个或恰 3 个 / 阶段序号连续 / `data-active-stage`）＋ 运行期断言（点「下一阶段」后对勾跟着 `.completed` 显形、页脚按钮跟着当前阶段搬家、运行期一个 SVG 都不许新增或删除）。手写模板自身的 BPF 也照此重写。
  - **裁定与数据卫生**：「散文 vs 实现」互相打架的地方逐条裁定落地（数值以 CSS 为准、幽灵类名改文档或补 CSS，见 `schema/config.md` 的裁定表）；修掉手写模板里「客户列表 5 行有 3 行点击无响应」的旧缺陷；字段表补上国家/省份/城市三个基础数据实体、`CostingSheets.new_opportunityid` 的 `lookupto` 从 D365 逻辑名改成 Sheet 名，并把 `Account.new_customerclass` 改回 `picklist` + 6 选项、`Opportunities.new_winrate` 精度改 2、Leads 两个选项集中文化（**未修**：`Activities.new_regarding` 建模为 `string`，语义上是多态 Lookup）。字段表指纹随之变为 `0f911bbf1471`。
  - **顺带修掉两处「静默失真」**：`tools/run_probe.py` 以前只搬产物**同级目录**的样式表，模板因此一直在**无样式**环境下跑断言（对勾显隐、蓝链颜色这类断言测不到东西还不报错），现在按 `<link href>` 解析并在找不到时直接报错；`validate.py` 的命令栏断言在标准按钮序列不完整时会自己抛 `ValueError` 而不是报问题。
  - **首列复选框「点方块没反应、点旁边空白反而好使」**：`.d365-checkbox-container` 是 `<label>`，点对勾方块时那次点击被浏览器**转发**给被标的 `<input>`，转发出的点击又冒泡回文档级处理器——同一个点击处理两遍等于没勾；格子上那句 `onclick="event.stopPropagation()"` 本意是拦住冒泡，副作用是点空白处什么都不发生。两条路径分别修：渲染器 `runtime.js` 的处理器按 `event.target` 是不是 `<input>` 分流（非 `<input>` 时 `preventDefault` 掐转发），手写模板补一个**捕获阶段**的 click 处理器把「点格子空白」接成「点那个复选框」。顺带统一了这一列的三条配套行为：逐行勾选时表头方块同步（全勾上才算勾上）、表头方块全选/全不选、复选框列列头不点亮排序指示器；状态栏也随之统一为「`行: N` 常驻 + 选中时追加 `已选定: N`」（此前渲染器自己写了一套「已选 N / 行: M」）。新增断言 `check-mark-selects` / `check-mark-untoggles` / `check-cell-selects` / `check-head-sync` / `check-head-all-none` / `check-head-nosort` ＋子网格三条，**逐个做过变异测试**（把修法撤回，对应断言必须红）。
- **更早修订（2026-10-15）**：表单结构统一为**单卡片**（全部 Tab 体位于 `.d365-form-workspace` 内部；新增"不得为结构错误补 CSS 例外，结构错误必须显性暴露"原则）；查找下拉每个候选行必备明细字段与 caret；时间线每处必备输入区、交互 JS 改为 `closest('.d365-timeline')` 作用域定位（不再按 id）；只读字段锁图标与 `.locked`/`readonly` 成对出现；列表列三形态（主属性/Lookup 蓝链、其余纯文本）；站点地图恒展开 200px、不实现折叠；头部描述全局唯一（顶栏副标题与 `<title>` 逐字一致，不拼接实体名）；§四 章节号重排（BPF→§11、仪表板→§12）
- **格式**：Claude 系 Agent Skill（SKILL.md 入口 + 主题路由 + 资源目录）

## 结构

```
d365-prototype-skill/
├── SKILL.md                    # Skill 入口：生成方式（渲染器优先）/ 前置检查 / 读取顺序 / 主题路由
├── README.md                   # 本说明
├── build.py                    # 命令行门面：字段表.xlsx + 配置 JSON → 渲染 → 校验 → 落盘
├── validate.py                 # ② 断言集：断言不过就不出文件（取代外部 check_prototype_structure.py）
├── render/                     # 渲染器源码（构建期只产生结构，不含任何实体数据）
│   ├── model.py                # 字段/实体规范化：datatype → 呈现的唯一派生点
│   ├── xlsx_read.py            # 零依赖读 .xlsx（zipfile + ElementTree，不需要 openpyxl）
│   ├── icons.py                # 全部单色线条 SVG 集中于此
│   ├── controls.py             # 字段控件：唯一 datatype 分发点（含只读三件套）
│   ├── cmdbar.py               # 命令栏：按钮序列 + 分隔符 + CMD-CHECK
│   ├── grid.py                 # 列表视图 / 子网格
│   ├── rowdata.py              # 行载荷：data-record / data-refs（整条记录的非空字段文本）
│   ├── form.py                 # 表单头部 / Tab / Section / 字段区
│   ├── qvf.py                  # 快速视图窗体（只读单列）
│   ├── timeline.py             # 时间线（准入由配置的 activities 决定）
│   ├── bpf.py                  # 业务流程流（对勾常驻 / 页脚交 CSS / 已完成阶段只读）
│   ├── dashboard.py            # 仪表板 6 类图表（宽度与角度按数据算）+ 迷你表格下钻
│   ├── custom_page.py          # 自定义弹窗（页面定义 + 按钮认领）
│   ├── bp_rules.py             # rules 声明式求值 → Warning Bar + 按钮 disabled（构建期快照）
│   ├── ui_rules.py             # uiRules 校验 → 运行期显隐/必填/只读/赋值（D365 业务规则式）
│   ├── view.py                 # 视图编排（列表/明细/仪表板/raw 逃生舱）+ 记录池
│   ├── page.py                 # 顶层壳：侧栏 / 区域 / 全部视图 / 内联运行时
│   └── runtime.js              # 运行期交互机件（一份，构建时原样内联进产物）
├── schema/
│   └── config.md               # 布局配置说明（模型唯一需要读的规范）
├── tools/
│   ├── golden.py               # 黄金样本回归：渲染器一改，产物 DOM 变没变一测便知
│   └── run_probe.py            # 无头 Edge 运行时探针跑者（纯 ASCII 路径 / 探针注入 / 样式表一并搬 / PROBE:: 过滤）
├── core/
│   └── core-rules.md           # 六条红线 + 强制工作流（不建表不动笔）+ 防重试输出策略（§零）
├── metadata/
│   └── field-table.md          # 实体字段表 12 列格式 + 精度 + 映射 + OptionSet 校验（§三）
├── layout/
│   └── skeleton.md             # 原生骨架 + 物理布局尺寸 + Sitemap 路由（§一/二/五）
├── components/
│   ├── fields.md               # 输入框族 / Lookup / OptionSet / Toggle / MultiSelect / DatePicker / 字段状态（§四）
│   ├── grid.md                 # 列表视图 + 子网格 + 网格规范（§四.5 / §四.8）
│   ├── form.md                 # 表单头部 / Tab / Section / QVF / 时间线（含准入规则）/ BPF（§四 / §11）
│   ├── custom-page.md          # 自定义弹窗 + Web 资源（§四.9）
│   └── dashboard.md            # 仪表板图表卡片（§12）
├── command-bar/
│   └── command-bar.md          # 命令栏 6/7 按钮标准模板 + 自检清单（§六，唯一权威）
├── sop/
│   └── sop.md                  # 输入翻译 SOP + 示教范例（§七/八）
├── examples/
│   ├── d365_prototype_template.html    # 完整参考模板（命令栏以 command-bar.md 为准）
│   ├── template-probe.js               # 手写模板的运行时探针（36 条）：逐行蓝链/双击必须打开本行记录 + 首列复选框四路同效（方块/格子空白/整行/表头全选）与状态栏 + BPF 三态与对勾/页脚 + 迷你表格下钻 + 弹窗开关
│   └── 客户关系/                        # 黄金样本：配置 + 产物基准 + 运行时探针（见其 README）
└── assets/
    ├── d365-fluent-ui-lite.css         # 标准样式库（原型唯一合法样式来源，须与 HTML 同级分发）
    └── 实体元数据导入模版.xlsx           # 实体字段表 12 列标准模板
```

## 两种用法

**① 渲染器 + 配置（默认）** —— 写一份紧凑的 JSON，跑一条命令（macOS 上把 `python` 换成 `python3`，本 README 下同）：

```bash
python -I -X utf8 build.py 项目配置.json            # 校验不过就不出文件
python -I -X utf8 build.py 项目配置.json --check    # 产物有没有被手改
```

模型只读 `schema/config.md` 一份规范；字段标签、对齐、精度、命令栏、时间线准入、
只读三件套、BPF、仪表板六类图表、自定义弹窗等结构类规则由渲染器保证。范例
（7 实体 / 15 视图，配置 **328 行**）见 `examples/客户关系/`——同样的视图手写是
**6309 行**；其中 `golden.html` 是人工确认过的产物基准，`probe.js` 是 **100 条**
运行时断言。

**② 手写 HTML（回退）** —— 渲染器仍表达不了的块走配置里的 `raw` 逃生舱；
整页都在覆盖范围外时才整体手写，此时下方散文规范逐条适用。手写路径的
结构断言与运行期断言见「安装与本地测试」——**M2 三块（BPF / 仪表板 / 自定义弹窗）
两条路径共用同一组断言**，所以手写也不会漂。

## 能力范围

- 列表视图（Grid View）、表单详情（Main Form）、快速视图窗体（QVF）、子网格（Subgrid）、时间线（Timeline，仅活动关联实体）
- 业务流程流（BPF）、仪表板（统计卡 / 漏斗图 / 条形图 / 堆叠柱状图 / 饼图 / 迷你表格）
- 命令栏（列表 6 按钮 / 表单 7 按钮标准模板）、站点地图（Sitemap）与路由、自定义页面弹窗
- 全类型字段控件：Text / Memo / Integer / Decimal / Currency / Lookup / OptionSet / MultiSelect / Toggle / DatePicker
- 业务防呆联动（字段校验 → Warning Bar 显隐 + 按钮禁用）

## 核心约束（Agent 端强制）

1. **不建实体字段表，不动笔** —— 字段表是唯一字段权威来源，防止 Agent 幻觉字段（渲染器里这条是硬的：字段名查不到就报错并列出可用字段）
2. **结构类规范由渲染器保证** —— 命令栏序列、单卡片、蓝链、只读三件套、对齐/精度、时间线准入等不再逐条自检；`validate.py` 的断言不过就不出文件
3. **六条红线一票否决**：禁自定义 CSS / 非标布局 / Emoji 图标 / 中英混编 / 实心黑三角指示器 + 字段必须物理映射
4. **时间线按实体启用** —— 只有与活动关联的实体才画（客户/商机/线索/联系人等）；无活动关联的一律不画，也不预留右栏（配置里就是 `activities` 一个布尔）
5. **产物不得手改** —— 手改会在下一次构建被覆盖，`--check` 也会报出来；要表达配置表达不了的东西，用 `raw` 逃生舱

## 安装与本地测试（Claude Code）

**Windows（PowerShell）**

```powershell
# 将本包复制到 Claude Code 个人技能目录即可使用
Copy-Item -Recurse .\d365-prototype-skill $env:USERPROFILE\.claude\skills\
```

**macOS（终端）**

```bash
mkdir -p ~/.claude/skills
cp -R ./d365-prototype-skill ~/.claude/skills/
```

同一台机器只装这一个目录即可；包内 Python 命令在 macOS 上把 `python` 换成 `python3`。

验证方式一（渲染器，改配置或渲染器后必跑）：

```bash
python -I -X utf8 build.py       examples/客户关系/项目配置.json
python -I -X utf8 tools/golden.py examples/客户关系/项目配置.json          # 黄金样本回归
python -I -X utf8 tools/run_probe.py examples/客户关系/out/prototype.html examples/客户关系/probe.js

# 手写模板自检（改了模板的示例数据后必跑）
python -I -X utf8 tools/run_probe.py examples/d365_prototype_template.html examples/template-probe.js

# M2 三块的**结构**那一半（产物与模板都跑；交互那一半在上面那条模板探针里）
python -I -X utf8 validate.py examples/d365_prototype_template.html --only bpf,dashboard,custompage
python -I -X utf8 validate.py examples/客户关系/out/prototype.html --config examples/客户关系/项目配置.json --only bpf,dashboard,custompage
```

**手写模板那一侧的门槛是最后两条**：全量断言对手写模板无意义（模板本来就是渲染器的
前身，字段锚点、日历骨架这些历史漂移会一直红），所以模板的自检口径就是
「`--only bpf,dashboard,custompage` 全绿 + `template-probe.js` 36 条全绿」——
它保证两条路径（渲染器 / 手写）产出同一种标准。改了渲染器或模板，两边都要跑到绿。

> 断言要和**字段表**比对时必须带 `--config <配置.json>`（css 是第二个位置参数，
> 老写法 `validate.py <产物.html> <css> <config>` 也仍然认）。不带 config 时
> 与字段表相关的断言无从比对，全量跑会报出一堆「字段不在字段表里」的假错。

（`examples/客户关系/` **自带字段表** `实体字段表.xlsx`（sha1 `0f911bbf1471`），
它是黄金样本的一部分、随包分发，并与 `golden.json` 的 `field_table_sha1` 绑定。
字段表按**配置同级目录**解析，上面的命令因此可以直接在包根目录跑。
`run_probe.py` 需要本机装了 Edge。）

验证方式二（手写路径）：对 Claude 说"用 d365-prototype-skill 生成客户实体原型，字段包含客户名称、
归属地域、预期毛利率、终端规模"，检查输出是否遵守红线、字段是否可追溯、命令栏是否带 CMD-CHECK 注释。

## 维护说明

规范文档按章节拆分，每次规范更新后按章节同步到本包对应主题文档：

| 规范章节 | 主题文档 |
|---------|---------|
| §零 输出执行策略 / 红线 | `core/core-rules.md` |
| §三 实体字段表 | `metadata/field-table.md` |
| §一/二/五 骨架·布局·Sitemap | `layout/skeleton.md` |
| §四 字段控件 | `components/fields.md` |
| §四.5 / §四.8 子网格·列表 | `components/grid.md` |
| §四 表单 / §11 BPF | `components/form.md` |
| §四.9 自定义页面 | `components/custom-page.md` |
| §12 仪表板 | `components/dashboard.md` |
| §六 命令栏 | `command-bar/command-bar.md` |
| §七/八 SOP·示教 | `sop/sop.md` |
| 资源文件 | `assets/`、`examples/` 同步替换 |

同步后检查 SKILL.md 的路由与速查规则是否有对应变更。

**反方向也要同步**：改渲染器或断言 = 改规范。`components/*.md` 里的规则总表、自检清单、
违规案例是**手写路径的依据**，渲染器改了而散文没跟上，两边就会再次打架——`schema/config.md`
的裁定表正是为这类「散文 vs 实现」的分歧建的，新分歧应逐条裁定后写进去，而不是每次现场判断。
本轮的 M2（BPF 已完成阶段只读、仪表板色序与饼图弧长、弹窗两种开关写法）就是这么落进去的：
散文写规则 → 渲染器产出 → 断言守住 → 裁定表记账。

### 渲染器：规范写进代码

改动渲染器 = 改规范。判断「这次改动是不是有意的」，靠黄金样本：
`tools/golden.py` 报差异时会给出可 grep 的节点路径，确认有意再 `--update`，
并**重新人工看一遍 `golden.html`**（基准错了后面全错）。

黄金样本用的字段表**随包分发**：`examples/客户关系/实体字段表.xlsx`
（sha1 `0f911bbf1471`，与 `golden.json` 里记的指纹一致）。它是黄金样本的一部分，
改字段表就必须同步重建基线（`--update`），否则 `golden.py` 会先报「字段表换了」并停下。
字段表按**配置同级目录**解析，直接在包根目录跑 `build.py examples/客户关系/项目配置.json` 即可。

| 渲染器文件 | 它保证的规范 |
|---|---|
| `render/model.py` | 标签/对齐/千分位/精度/必填星号/字段标题 → 全部由 `datatype` + 元数据派生 |
| `render/controls.py` | 字段 → 控件物理映射（含只读三件套：`.locked` + `readonly` + 锁图标；**只读布尔退回锁定输入框**——样式库里没有开关的锁定变体） |
| `render/cmdbar.py` | 命令栏 6/7 按钮序列、分隔符位置、CMD-CHECK（自检注释由渲染器产出） |
| `render/grid.py` | 列三形态（主属性 + lookup 蓝链）、列宽默认值、状态栏行数 |
| `render/form.py` | 单卡片、`cols-1/2/3` 配对、Tab 体归属、时间线准入（`activities`） |
| `render/qvf.py` / `timeline.py` | QVF 只读单列无自身标题；`section=False` 供快速创建弹窗（不包节，直接排在字段之后）/ 时间线输入区与无 id 约束 |
| `render/bpf.py` | 对勾 SVG 常驻圆点、页脚三按钮常驻交 CSS、**已完成阶段的字段构建期派生只读**、`data-active-stage` |
| `render/dashboard.py` | 六类图表的宽度/堆叠高度/饼图角度按数据算（不写像素字面值）；分类顺序来自字段表 `optionlist`；迷你表格三属性齐或全无 |
| `render/custom_page.py` | 弹窗结构 + 按钮认领（`buttons[].dialog` ↔ `form.dialog`）、页脚「次 → 主」；`presentation: quickcreate` 右侧整高面板、`mapFromParent` 父记录映射、`dialog.qvf` 无节 QVF |
| `render/ui_rules.py` | `form.uiRules` 的校验与 JSON 序列化；动作白名单 = 显隐（字段/Section/Tab/按钮）/ 必填 / 只读 / 赋值；`runtime.js` 在载入 / 下钻 / change 后重算 |
| `render/runtime.js` | 列表四场景点击、查找、选项集、日历、时间线、返回栈、区域下拉、迷你表格下钻、下拉面板落点；标准窗体 API `D365.setValue` / `setReadOnly` / `onChange` / `onRecordLoad` / `applyUiRules`；页头排队占位（raw 脚本解析期即可调用 API）、初始载入也触发 `onRecordLoad`、重复 `data-field` 锚点改值后互相同步 |
| `validate.py` | 产物层断言：类名白名单、禁行内样式/Emoji/预设选中、按钮序列、蓝链逐格、日历 42 格；`raw-script` 组拦截动态 DOM / 行内样式 / 客户端导出 / 全表单监听…… |

断言分 16 组：`structure` / `ids` / `cmdbar` / `inline-style` / `classes` / `text` /
`grids` / `fields` / `datepickers` / `links` / `bpf` / `dashboard` / `custompage` /
`ui-rules` / `raw-script` / `misc`，`--only` 按组跑。`build.py` 每次构建跑全量，
不过就不出文件。

### 打包（单一跨平台包）

本目录就是唯一的 zip 源（`d365-prototype-skill.zip`），Windows / macOS 共用一份，不再维护平台分叉。打包前：

1. 删掉 `**/__pycache__/`、`**/out/`；保留 `examples/客户关系/实体字段表.xlsx`
   （黄金样本的一部分），其他本地字段表副本不进包；
2. 清单核对：46 个文件，`SKILL.md` 在根、无目录条目；
3. zip 里用正斜杠路径（用 Python 的 `zipfile` 打包，不要用资源管理器「发送到压缩包」）；
4. 解压到干净目录，从解出的副本跑一遍 build + golden + 探针。
