---
name: d365-prototype-skill
description: 生成高还原度、交互一致、完全契合 Dynamics 365 (D365) 开箱即用物理配置的 HTML 交互原型：从实体字段表（Excel/CSV）加一份紧凑 JSON 配置，渲染列表视图、表单详情、快速视图窗体（QVF）、子网格、时间线、业务流程流（BPF）、仪表板与自定义弹窗，并带结构断言与运行时校验。Generate high-fidelity, interactive HTML prototypes matching Dynamics 365 (D365) model-driven app out-of-the-box UI — list views, main forms, quick view forms (QVF), subgrids, timelines, business process flows (BPF), dashboards and custom dialogs — from an entity field table plus a compact JSON config. Use when asked to draw, mock up or prototype Dynamics 365 pages（画原型、做原型、页面原型、D365 界面、列表页、表单页、BPF、仪表板）. 接收业务诉求、实体字段元数据或实机截图。
---

# d365-prototype-skill

## 用途
- 作为 Dynamics 365 原型绘制请求的统一入口 skill。
- 适用于列表视图（Grid）、表单详情（Main Form）、QVF、子网格、时间线（仅活动关联实体）、BPF、仪表板、自定义弹窗等页面生成与迭代修改。
- 负责统一前置检查、读取顺序、主题路由和通用输出要求。

## 生成方式（先读这一节）

默认走**渲染器**。结构类规范（命令栏序列、单卡片、蓝链、只读三件套、对齐/精度/千分位、
Tab 与 Section 容器、日历骨架、时间线准入……）已经固化进渲染器代码，
**不再需要逐条抄写与自检**：

1. 读 `./schema/config.md`（模型唯一需要读的规范），写或改**项目配置 JSON**；
2. 跑 `python -I -X utf8 build.py 项目配置.json` —— **校验不过就不出文件**；
3. 产物永远是 HTML + 同级 CSS 两件（双击即开）。**产物不得手改**——下次构建会覆盖它；
   配置表达不了的东西，先向用户说明原因并确认，再用配置里的 `raw` 逃生舱。

（本包 Windows / macOS 通用：Windows 用 `python`，macOS 用 `python3`；`-I` 与 `-X utf8`
是统一构建约定，别省。）

范例与完整命令见 `./examples/客户关系/`（7 个实体 / 15 个视图 = 328 行配置 + 100 条运行时断言的探针）。

### 标准组件优先（硬规则）

- **能覆盖就用标准组件覆盖**：页面骨架（全局顶栏 + 站点地图 + 工作区）、站点地图的全部结构与样式
  （☰、区域选择器、分组折叠、菜单项，由 `app` / `areas` / `nav` 配置驱动）、列表、表单、子网格、
  QVF、BPF、仪表板六类卡、自定义弹窗、标准命令栏——凡是这些标准组件能表达的需求，一律用标准组件；
  不得为局部效果另造结构，不得滥用 `raw`，也不得用自定义 HTML 替代已经覆盖的标准组件。
- **`raw` 和整体手写是例外**：只有标准组件确实表达不了时才能用，且**先向用户说明原因并确认**；
  能拆成「标准组件 + 少量配置」的，不许整页手写。
- **标准组件本身需要调整时**：先和用户确认；确认后修改**该标准组件的通用样式/行为**
  （`assets/d365-fluent-ui-lite.css` 或 `render/`），让所有原型一起生效。
  禁止在单个项目里写自定义 CSS / 行内样式，或只改这一个产物——那会让标准组件在项目之间分叉。

**仍然由你判断的（渲染器不会替你决定）**：涉及哪些实体、画哪些 Tab 与 Section、
`list.columns` / `form.header` 选哪些字段、选项集内容、防呆规则的阈值、BPF 阶段划分、
该实体有没有活动关联（配置里的 `activities`）、仪表板要哪几张卡与什么图表——这些是
**业务事实**，不是规范。

**渲染器覆盖范围（M2 已含 BPF / 仪表板 6 类图表 / 自定义弹窗）**：这三块现在也是
配置里写声明、渲染器产出，**不要再走 `raw`**（写法见 `./schema/config.md` 的
`### bpf` / `### dialog` / `### dashboards`）。`raw` 只剩真正表达不了的块；
只有当整页都在覆盖范围之外时才整体手写 HTML（**先和用户确认**），此时下文全部散文规范逐条适用。

## 前置检查
1. 先识别当前涉及哪些实体（如 Account、Contact、Opportunity）。
2. **必须先建立实体字段表**（12 列标准格式，对齐 `./assets/实体元数据导入模版.xlsx`），不建表不动笔——字段表是唯一字段权威来源，从字段表查不到的字段 = 不存在 = 不能画。
3. **先判定时间线归属**：时间线是按实体启用的表单控件，只有与活动关联的实体（客户、联系人、商机、线索、报价单、订单、发票、合同、案例等）才画；产品、价目表、货币、单位及各类明细表 / 配置表**一律不画**。活动关联不体现在实体元数据表中，**不要为此中断生成去追问用户**——无法确认时默认不画，并在输出说明中标注"该实体未确认活动关联，未绘制时间线"。判据见 `./components/form.md` §4.1；渲染器路径下这就是配置里的 `activities` 布尔。
4. 若信息缺失（实体不清、字段不明、业务规则含糊），先向用户确认，不要臆造字段名、布局或业务逻辑。
5. 若用户提供实机截图，先按输入翻译 SOP 解构（见 `./sop/sop.md`）。

## 读取顺序
1. 统一从当前文件进入，先完成前置检查，再按以下主题路径继续读取。
2. 默认只依赖当前入口和按需命中的主题文档；不要把"可见"误认为"本次已主动读取"。
3. **生成或修改原型（默认路径）先读**：
   - `./schema/config.md`（配置格式；结构类规范在渲染器代码里，不必读散文）
4. 需要手写 HTML、写 `raw`、或判断业务事实时读核心红线与输出策略：
   - `./core/core-rules.md`（六条红线 + 强制工作流 + 防重试输出策略）
5. 建字段表时读：
   - `./metadata/field-table.md`（12 列格式、精度规则、映射规则、OptionSet 校验、跨实体引用）
6. 按需求路由到对应主题页：
   - 页面骨架 / 物理布局 / Sitemap 路由：`./layout/skeleton.md`
   - 字段控件（输入框/Lookup/OptionSet/Toggle/MultiSelect/DatePicker/字段状态）：`./components/fields.md`
   - 列表视图 / 子网格 / 网格规范：`./components/grid.md`
   - 表单头部 / Tab / Section / QVF / 时间线（含准入判定）/ BPF：`./components/form.md`
   - 自定义弹窗 / Web 资源：`./components/custom-page.md`
   - 仪表板（统计卡/漏斗图/条形图/堆叠柱状图/饼图/迷你表格）：`./components/dashboard.md`
   - 命令栏按钮模板：`./command-bar/command-bar.md`
   - 输入翻译 SOP / 示教范例：`./sop/sop.md`
7. 需要完整参考实现时读取：
   - `./examples/客户关系/项目配置.json`（渲染器路径的现成范例：列表 / 表单 / 子网格 / QVF / 时间线 / 规则 / 自定义按钮 / **BPF / 仪表板 6 类图表 / 自定义弹窗**；含 `form.uiRules` 与子网格 `parentField` 的用法）
   - `./examples/d365_prototype_template.html`（手写路径的完整模板，含全部 JS 交互范式；**命令栏除外**——命令栏以 `./command-bar/command-bar.md` 为唯一权威）

## 主题路由
- 列表视图、列头、行选中、列宽拖拽、文本截断：进入 `./components/grid.md`
- 表单字段、输入框、Lookup、OptionSet、Toggle、DatePicker、字段状态：进入 `./components/fields.md`
- 表单头部、选项卡、Section 布局、QVF、时间线、BPF：进入 `./components/form.md`（**画任何时间线前先读 §4.1 准入规则**）
- 命令栏按钮、返回按钮、CMD-CHECK 自检：进入 `./command-bar/command-bar.md`
- 仪表板图表卡片：进入 `./components/dashboard.md`
- 自定义弹窗、Web 资源页面：进入 `./components/custom-page.md`
- 实体/字段元数据确认、精度、OptionSet 校验：进入 `./metadata/field-table.md`
- 页面骨架、Sitemap、视图路由：进入 `./layout/skeleton.md`

## 技术实现识别
- 【渲染器路径】默认走渲染器（见上文「生成方式」）：下文中「命令栏逐字复制 + CMD-CHECK 自检」「单卡片结构」「列表蓝链」「只读三件套」「时间线准入」等**结构类**条目都由渲染器与 `validate.py` 保证，你不必再逐条检查；它们是渲染器代码与断言集的来源依据，也是手写与写 `raw` 时的依据。
- 【全局红线】六条红线一票否决：① 禁用自定义 CSS（只用 `./assets/d365-fluent-ui-lite.css`，须复制到 HTML 输出目录同级）② 禁用非标布局 ③ 字段必须物理映射真实类型 ④ 禁用 Emoji 图标（统一单色线条 Inline SVG）⑤ 语言单选（全中文，严禁中英混编）⑥ 禁用粗实心黑三角（统一细线折角 SVG caret）。
- 【字段表先行】生成任何 HTML 前必须先完成实体字段表；列表列头、表单标签、QVF 字段名全部从字段表 `displayname` 派生，不得臆造；必填星号由 `requiredlevel` 派生（`ApplicationRequired` 才标 `*`，`None` 不标）。
- 【实体与菜单】站点地图子区域里出现的每个业务实体都必须有 `form`（列表视图常驻，详情视图由 `form` 生成）；交付前逐项核对实体键集合 = 站点地图里的 `view-<entity>` 集合。每个菜单列表要有像样的示例数据（建议每张 ≥5 行），不留 0 行、两三行或整列为空的列表。
- 【输出策略】骨架先行（首次 Write 800–1200 行），视图逐个 Edit 追加；Write 失败立即缩小范围重试，禁止重复空参数调用；先跑通再扩展。
- 【列表】列表行点击区分四种场景：单击行=选中不跳转、单击蓝链=跳转（stopPropagation）、双击行=跳转、单击复选框=仅勾选；表头/列宽/截断/字体分级见 `./components/grid.md`。
- 【表单】单卡片：`.d365-form-workspace` 内含表单头部、选项卡栏与**全部** `.d365-form-body`（Tab 体不得写成工作区兄弟节点）；Section 字段容器唯一合法类名 `.d365-section-fields.d365-cols-2`，**禁止臆造 `.d365-section-body`**；时间线必须包在 Section 内（见下条）。
- 【时间线】**按实体启用，不是表单标配**：只有与活动关联的实体才画（客户/联系人/商机/线索/报价单/订单/发票/合同/案例等）；无活动关联的实体一律不画，表单为 `col-12` 单栏、**不预留右栏**；无法确认时默认不画。绘制时 `.d365-timeline` 必须包在 `.d365-section` 内，卡片与"时间线"标题由 Section 承担，不再输出 `.d365-timeline-header`。
- 【QVF】只读 span、强制单列、无自身标题、字段必须真实存在于被关联实体字段表。主窗体 / Section 内嵌时包在 `.d365-section` 里；唯一例外是快速创建弹窗的 `dialog.qvf`：快速创建窗体不允许节，卡不包 `.d365-section`、不显示标题，直接排在字段之后（如物料编码下面）。
- 【BPF】**渲染器路径**：配置 `form.bpf`（`name` + `stages[].label/fields` + `activeStage`），渲染器产出对勾常驻圆点、页脚三按钮常驻、`data-active-stage`，已完成阶段的字段由构建期派生只读三件套——**不要手改产物补这些**。**手写路径**：对勾 SVG 常驻每个圆点内（`.completed` 由 CSS 显形，运行期不得生成 SVG）；阶段间横线由 `.d365-bpf-track-scroll` 的 2px 渐变背景绘制，**没有连接线元素**；JS 三职责（状态更新 + 动态生成按钮 + 下拉交互），页脚按钮在 HTML 里**一个都不能硬编码**——断言只认两种形状：**0 个**（手写，交给 JS）或**恰 3 个**且类名与顺序齐全（渲染器）。结构跑 `python -I -X utf8 validate.py <产物.html> --only bpf`、交互跑 `examples/template-probe.js` 的 BPF 段。
- 【命令栏】列表 6 按钮 / 表单 7 按钮，逐字复制模板，禁止增删改序、禁止标准按钮间插分隔符、禁止改写标签文字；输出带 `<!-- CMD-CHECK: ... -->` 自检注释。表单自定义按钮要弹窗时加 `"dialog": "<弹窗 id>"` 认领，别自己写 `onclick`。
- 【仪表板】**渲染器路径**：顶层 `dashboards` 写卡片声明（`stat` / `funnel` / `bar` / `stacked` / `pie` / `table`），**宽度、堆叠高度、饼图角度一律由渲染器按数据算**，不许写任何像素/百分比字面值；`groupBy` 的分类取值必须来自字段表 `optionlist`（不许臆造分类，一条都没匹配上就构建失败）。手写时 CSS Grid 3 列默认、卡片跨 1~4 列，图表模板见 `./components/dashboard.md`。结构与数值断言跑 `--only dashboard`（含饼图弧长与图例条数成正比、堆叠柱第 N 系列取第 N 色）。
- 【自定义弹窗】两条路径产出同一种结构（Header + Body + Footer「次 → 主」）。渲染器路径：`form.dialog` 定义 `id`/`title`/`fields`/`cards`/`confirm`，命令栏按钮用 `dialog` 认领；手写路径：全局 `openCustomPage` / `closeCustomPage`。两边都只允许 X 按钮 / 取消按钮关闭，遮罩点击与 ESC 一律不关。断言跑 `--only custompage`。
- 【快速创建窗体】子网格「+ 新建」的弹窗写 `form.dialog.presentation: "quickcreate"`：贴右缘、整高面板（不是居中卡片），字段单列，主按钮为「保存并关闭」拆分形态。字段可写 `{"field": "...", "readonly": true, "mapFromParent": true}`——打开时运行期按多对一关系把当前记录标题自动填入（通常同时只读）；`dialog.qvf` 可内嵌一张无节快速视图卡（`target` / `fields` / `record?` / `live?`），直接排在字段之后；写 `"live": true` 时选择关联查找字段即刷新卡内取值。
- 【防呆联动】业务校验规则必须 JS 动态控制 Warning Bar 显隐 + 命令栏按钮 `disabled` 拦截。
- 【运行期联动】随字段编辑实时显隐 / 必填 / 只读 / 赋值用 `form.uiRules`（业务规则式，条件语法与 `rules` 相同，写法见 `./schema/config.md`）；同一字段在 BPF 与 Section 有多份锚点时，改任意一份都会同步，规则对整份表单重算。`raw` 里的计算逻辑只允许用标准窗体 API（`D365.setValue` / `setReadOnly` / `onChange` / `onRecordLoad` / `applyUiRules`）——视图 `<script>` 解析期直接调用即可（页头排队占位，runtime 就绪后补放），`onRecordLoad` 在初始载入与每次下钻后都会触发。

## 通用执行要求
- 严禁臆造实体字段名、CSS 类名（如 `d365-section-body` 不存在）、布局容器或业务逻辑。
- 只按当前需求读取必要主题文档，不把 skill 内全部资料视为默认已读。
- 所有图标使用 Fluent UI 风格单色线条 Inline SVG，禁用 Emoji。
- 界面文本仅呈现一种语言（全中文），严禁括号/斜杠中英混编。
- 字段标签 `title` 必须写业务描述（≥10 字），严禁仅重复标签文本。
- 头部描述全局唯一：`<title>` 与顶栏副标题 `.d365-app-subtitle` 是同一个描述（系统/项目名称），两处**逐字一致、永不变化**；`<title>` 不得拼接实体名/视图名（`XX 表单 - Dynamics 365 原型` 属违规）。
- 多轮迭代修改只做最小必要改动，定位到对应 Section 增删字段，禁止重写整个文件。

## 输出要求
- 说明本次命中的二级主题入口。
- 给出实际参考的规则文件路径（如 `./components/fields.md` 查找字段部分）。
- 给出修改文件路径或建议落点。
- **渲染器路径**：给出配置 JSON 的路径与构建命令（`python -I -X utf8 build.py <配置>`），
  由渲染器产出产物；命令栏的 `<!-- CMD-CHECK -->` 与其余断言都由构建过程负责，不要手写，也不要手改产物。
- 手写路径：输出命令栏视图时旁路 `<!-- CMD-CHECK: ... -->` 自检注释。
- 若存在信息缺失、字段未入表或元数据未确认，明确标记并先向用户确认。
