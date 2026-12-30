# 表单组件：表单头部与选项卡 / Section 层级 / QVF / 时间线 / BPF

对应原规范 §四（表单部分）与 §11。

## 用途

- 定义表单页的单卡片物理结构（`form-workspace` 内含表单头部、选项卡栏与全部 `form-body`）。
- 定义"相关"选项卡导航下拉门、"Tab → Section" 层级模型与 Section 容器。
- 定义快速视图窗体（QVF）、时间线（Timeline）、业务流程流（BPF）的完整 HTML/JS 模板。
- **时间线首先要过准入关（§4.1）**：它是按实体启用的控件，只有与活动关联的实体才有，不是表单标配。

## 1. 表单头部与选项卡布局规范 (Form Header & Tab Bar)

表单页面是**一张工作区卡片**：`.d365-form-workspace` 内部依次装「表单头部 +（可选 BPF）+ 选项卡栏 + 全部 Tab 内容区（`.d365-form-body`）」。**Tab 内容区必须位于工作区内部**，不得写成工作区的兄弟节点——主体缺位时工作区（`flex-grow: 1`）会被拉伸成一块空白卡片、内容脱离卡片悬在页面底色上（实测事故：客户窗体多写一个 `</div>`，解析时工作区在选项卡栏处提前闭合，六个窗体中只有它出现"空卡片"症状）。

```
┌─ .d365-form-workspace (白色卡片, flex-grow: 1) ─────────────────────────────┐
│  ┌─ .d365-form-header (flex row, space-between) ─────────────────────────┐  │
│  │  ┌─ .d365-form-title-area ──┐  ┌─ .d365-form-header-fields ──┐        │  │
│  │  │ [图标] [记录名称]        │  │ [值]    [值]    [值]         │        │  │
│  │  │        [实体标签]        │  │ 标签    标签    标签          │        │  │
│  │  └──────────────────────────┘  └────────────────────────────┘        │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│  ┌─ .d365-bpf (可选: 仅少数关键流程实体) ─────────────────────────────────┐  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│  ┌─ .d365-tab-bar (position: relative) ───────────────────────────────────┐  │
│  │  [摘要]  [详细信息]  [相关 ▾]                                          │  │
│  │  ┌─ .d365-related-dropdown (absolute, 点击「相关」弹出) ────────────┐  │  │
│  │  │  [图标] 活动 / 联系人 / 商机 ...                                 │  │  │
│  │  └──────────────────────────────────────────────────────────────────┘  │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│  ┌─ .d365-form-body.active (滚动容器: 无背景/圆角/阴影/padding/边框) ──────┐│
│  │  (内部 d365-section 卡片提供视觉层次)                                   │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

- `.d365-form-workspace`：`display: flex; flex-direction: column; flex-grow: 1`，无滚动，CSS 里用 `overflow: hidden` 收边（撑满命令栏以下的剩余高度、卡片一直延伸到窗口底部；头部 / BPF / 选项卡栏 / 内容区全在这张卡片内部，见 `./layout/skeleton.md` 物理布局一节）
- `.d365-form-body`：`flex-grow: 1; overflow-y: auto`，**滚动容器，无背景、无圆角、无阴影、无内边距**，**必须位于 `.d365-form-workspace` 内部**（全部 Tab 体都要在；写在工作区外会把工作区拉伸成空白卡片）。视觉层次由内部 `.d365-section` 卡片承担
- `.d365-form-body.active` **不画外边框**——它就是一块纯滚动容器，与工作区、卡片之间不描线（**2026-10-16 用户裁定**，别自作主张补框）。另加一条 **`scrollbar-gutter: stable`**（滚动条位提前预留），治的是「内容一变长，滚动条冒出来把内容横向挤一下、页面跟着跳」：预留之后，Tab 内容区无论是否出现滚动条，可用宽度都一样（实测 `offsetWidth - clientWidth` 恒为 15px，就是滚动条位本身）
- Tab 内容区里**贴底的下拉字段**（查找 / 选项集 / 多选 / 日期）展开时不许把内容区撑高——面板最高 250px、下方放不下翻到输入框上方、落点那一侧放不下就压矮（余量够时面板整块落在滚动容器框内；容器短到连「内容区保底 80px」都放不下时，宁可让面板探出容器底边，也不把候选项挤没），规则见 `./fields.md` 的「下拉面板的落点与高度」
- 头部、选项卡栏与内容区在同一张白色卡片内视觉连续、没有接缝；滚动只发生在卡片内部，头部与选项卡栏固定不动

### "相关" 选项卡（关联实体导航）

"相关" **不是** 一个真正的 Tab 内容面板，而是一个**导航下拉门**。点击时不切换 `.d365-form-body`，而是在 tab 下方弹出一个关联实体选择面板。

**行为规则：**
- 点击"相关" tab 切换下拉面板的显示/隐藏（`.d365-tab-related` 不含 `data-target` 属性）
- 点击其他 tab（摘要/详细信息）时自动关闭相关下拉
- 点击页面其他区域自动关闭
- `.d365-tab-bar` 需设置 `position: relative` 作为下拉的定位锚点
- "相关"下拉面板以 `z-index` 覆在 Tab 内容区之上（面板 `position: absolute`，锚点 `.d365-tab-bar` 为 `position: relative`），不得要求 `.d365-form-workspace` 改用 `overflow: visible`
- "相关" tab 文字后需附带 12×6px 向下折角箭头（`.d365-caret-12`，`viewBox="0 0 12 6"`），与文字间距 8px

**下拉面板 `.d365-related-dropdown`：**
- 宽度固定 300px，高度自适应，`max-height: calc(100vh - 200px)` 不超出屏幕
- 卡片样式：白底、4px 圆角、`box-shadow`、无边框
- `position: absolute; top: 100%;`，JS 动态设置 `left` 与"相关" tab 左端对齐
- 每行 `.d365-related-item`：高度 32px，flex 行，16×16px 图标 + 14px 实体名称
- 悬浮行显示 `#f3f2f1` 底纹

### 表单头部 (`.d365-form-header`)

- `display: flex; justify-content: space-between; align-items: center;`
- 背景 `#ffffff`，`padding: 16px 24px`，**无边框线**
- `flex-shrink: 0` — 不参与滚动压缩

### 左侧标题区 (`.d365-form-title-area`)

```
[entity-icon-box: 36×36]  [记录名称 (20px bold)]
                          [实体标签 (14px uppercase)]
```

| 子组件 | CSS 类 | 规格 |
|--------|--------|------|
| 容器 | `.d365-form-title-area` | `display: flex; align-items: center; gap: 12px` |
| 实体图标 | `.d365-entity-icon-box` | `36×36px`, `border-radius: 4px`, 背景 `var(--d365-accent)`, 内图标白色 `22×22px` |
| 记录名称 | `.d365-record-title` | `font-size: 20px`, `font-weight: 600`, 颜色 `var(--d365-text-primary)` |
| 实体标签 | `.d365-entity-label` | `font-size: 14px`, `font-weight: 600`, `text-transform: uppercase`, `letter-spacing: 0.5px`, 颜色 `var(--d365-text-secondary)`, `margin-top: 2px` |

> **顺序约束：** 记录名称在上，实体标签在下。实体标签与记录名称之间 `margin-top: 2px`。

### 右侧关键字段区 (`.d365-form-header-fields`)

| 子组件 | CSS 类 | 规格 |
|--------|--------|------|
| 容器 | `.d365-form-header-fields` | `display: flex; gap: 24px` |
| 字段 | `.d365-header-field` | `display: flex; flex-direction: column` |
| 字段值 | `.d365-header-value` | `font-size: 13px`, `font-weight: 600`, 颜色 `var(--d365-text-primary)`, `min-height: 18px` |
| 字段标签 | `.d365-header-label` | `font-size: 11px`, 颜色 `var(--d365-text-secondary)`, `margin-top: 3px` |

> **顺序约束：** 字段值在上，字段标签在下。字段标签与字段值之间 `margin-top: 3px`。

## 2. Tab → Section 层级模型与内容类型

### 层级结构

一个表单页面由以下层级组成：

```
Tab (页签)
 └─ Section（节）← 内容分组的唯一容器
      ├─ 1. 字段 (Field)
      ├─ 2. 子网格 (Subgrid)
      ├─ 3. 快速视图窗体 (Quick View Form)
      ├─ 4. Web 资源 (Web Resource)
      └─ 5. 时间线 (Timeline)
```

- **Tab**：`.d365-tab` 控制 `.d365-form-body` 的显示/隐藏
- **Section**：`.d365-section` 是 Tab 内容区内**唯一合法的分组容器**，所有内容必须放在 Section 内部
- **内容类型**：Section 内可以放置字段、子网格、快速视图窗体、Web 资源、时间线，支持混合组合
- **时间线是条件内容类型**：前 4 类对所有实体通用，时间线**只有与活动关联的实体才有**。不满足准入条件时，表单为 `col-12` 单栏，**不预留右栏**（准入规则见 §4.1）

### Section 容器 (`.d365-section`)

```
┌─ .d365-section (白色卡片, 带标题, 底部圆角) ─────────────────┐
│  .d365-section-title                                         │
│  ┌──────────────────────────────────────────────────────────┐│
│  │ 字段 / 子网格 / 快速视图 / Web资源 / 时间线              ││
│  └──────────────────────────────────────────────────────────┘│
└──────────────────────────────────────────────────────────────┘
```

| 属性 | 值 |
|------|----|
| 背景 | `#ffffff` |
| 圆角 | `border-radius: 4px` |
| 阴影 | `box-shadow: 0 0 3px rgba(0,0,0,0.15)` |
| 标题 | `.d365-section-title`：`font-size: 14px`, `font-weight: 600`, 颜色 `var(--d365-text-primary)` |
| 标题下间距 | `margin-bottom: 12px` |

### 字段 (Field)

> [!CAUTION]
> **字段容器红线：**
> 1. **绝对禁止**使用 `d365-section-body` 类——此类别**不存在于 CSS 样式库中**，是 Agent 高频臆造类名。Section 内的字段容器**唯一合法类名**为 `.d365-section-fields`。
> 2. **必须**为 `.d365-section-fields` 同时指定列数修饰类（`.d365-cols-1` / `.d365-cols-2` / `.d365-cols-3`），缺省时默认单列导致字段撑满整行。
> 3. **推荐**使用 `.d365-cols-2`（双列布局）作为表单 Section 的默认列数。仅当字段标签特别长（如 >15 个中文字符）或字段数量为奇数导致最后一行留空时，才考虑 `.d365-cols-1`。

Section 内的字段以网格列排布，通过 `.d365-section-fields.d365-cols-N` 控制列数（N 为 1–3，CSS 只定义了 1/2/3 三个修饰类）。每个字段由 `.d365-field` 包裹，内部分为标签区 `.d365-field-label-container` 和控件区 `.d365-field-control`。

```
.d365-section
  .d365-section-title
  .d365-section-fields.d365-cols-2
    .d365-field
      .d365-field-label-container
        .d365-field-label
        .d365-field-required (可选)
      .d365-field-control
        input / select / .d365-control-lookup / .d365-control-toggle
```

支持的字段控件类型详见 `./components/fields.md`。

### 子网格 (Subgrid)

子网格是嵌入在 Section 内的关联实体网格。结构与层级红线详见 `./components/grid.md`。

**层级规则（红线）：**
- 每个子网格**独占一个 Section**，不与其他内容类型混合
- 承载子网格的 Section **必须**带有 `.d365-section-title`
- `.d365-subgrid-title` **结构保留但视觉隐藏**（`display: none`），由 `.d365-section-title` 承担标题职责
- `.d365-subgrid-header` 内按钮 **右对齐**（`justify-content: flex-end`）

## 3. 快速视图窗体 (Quick View Form)

快速视图窗体是将另一个实体（通过 Lookup 关联）的一组只读字段嵌入当前 Section 的紧凑组件。它从关联记录中拉取预定义字段，只读展示，不可编辑。典型场景：在客户表单中预览"关联母公司"的关键信息（名称、注册资本、信用代码等）。

**核心约束：**
- **必须**放在 `.d365-section` 内部，由外层 `.d365-section-title` 承担标题职责。
  唯一例外是快速创建窗体（`dialog.qvf`）：那里不允许节，卡直接排在字段之后，
  见 `components/custom-page.md` §1.1
- **无自身标题**：QVF 容器不含标题元素（如 `h3` 或独立的 `.d365-section-title`）
- **强制单列**：所有字段纵向排列，不允许双列/多列
- **仅字段**：QVF 内部只能放置 `.d365-quick-view-field`，不能混入子网格、时间线、Web 资源等
- **所有字段只读**：不包含 `<input>`、`<select>`、toggle 等可编辑控件
- **值的视觉**：直接复用对应字段类型在主窗体中的展示样式（Lookup 蓝链色、Currency ¥ 前缀、值右对齐等），不额外定义新的值样式类
- **取值跟随查找字段**（渲染器）：卡上带 `data-qvf-ref`（本实体指向关联实体的查找字段名）。
  列表 / 子网格下钻换记录时按行的 `data-refs` 换卡；QVF 配置写 `"live": true` 时卡上
  另带 `data-qvf-records`（候选记录池），在同一窗体里改该查找字段，卡的取值立即换成
  新记录——适合「名称来自另一张表、本表不直接存储」的字段。

### 组件解剖

```
.d365-section
  .d365-section-title  ← 节标题（如"母公司关键信息"）
  .d365-quick-view-form  ← 1px 加深边框，无底色，单列 flex column
    .d365-quick-view-field
      .d365-quick-view-field-label  (130px, 14px 次要色)
      .d365-quick-view-field-value  (flex: 1, 14px 主色)
    .d365-quick-view-field
      ...
```

快速创建窗体（`presentation: "quickcreate"`）不允许其他节，其中的
`dialog.qvf` 省略 `.d365-section` / `.d365-section-title`，`.d365-quick-view-form`
直接排在弹窗字段之后（如物料编码字段下面）。

### HTML 模板

```html
<div class="d365-quick-view-form">
  <!-- Text (Primary Field): 蓝色链接色，使用已有的 .d365-link-cell -->
  <div class="d365-quick-view-field">
    <span class="d365-quick-view-field-label">客户名称</span>
    <span class="d365-quick-view-field-value d365-link-cell">仙乐健康集团</span>
  </div>
  <!-- Decimal/Percentage: 常规文本 -->
  <div class="d365-quick-view-field">
    <span class="d365-quick-view-field-label">预期年毛利率 (%)</span>
    <span class="d365-quick-view-field-value">32.00</span>
  </div>
  <!-- Currency: ¥ 前缀 + 右对齐 -->
  <div class="d365-quick-view-field">
    <span class="d365-quick-view-field-label">终端规模</span>
    <span class="d365-quick-view-field-value" style="justify-content:flex-end;">¥50,000,000.00</span>
  </div>
  <!-- OptionSet: 选项标签文本 -->
  <div class="d365-quick-view-field">
    <span class="d365-quick-view-field-label">客户分类</span>
    <span class="d365-quick-view-field-value">S级</span>
  </div>
  <!-- OptionSet: 选项标签文本 -->
  <div class="d365-quick-view-field">
    <span class="d365-quick-view-field-label">归属地域</span>
    <span class="d365-quick-view-field-value">中国</span>
  </div>
</div>
```

### CSS 规则

| 选择器 | 规则 |
|--------|------|
| `.d365-quick-view-form` | `border: 1px solid var(--d365-border-medium)`, `border-radius: 4px`, `background: transparent`, `padding: 12px 16px`, `display: flex; flex-direction: column; gap: 8px` |
| `.d365-quick-view-field` | `display: flex; align-items: center; min-height: 32px` |
| `.d365-quick-view-field-label` | `width: 130px; flex-shrink: 0`, `font-size: 14px`, color `var(--d365-text-secondary)`, 文本截断 |
| `.d365-quick-view-field-value` | `flex: 1; height: 32px`, `font-size: 14px`, color `var(--d365-text-primary)`, `background-color: #f3f2f1`（灰底，与 `.d365-input` 一致）, `border-radius: 2px`, `padding: 0 8px`, 文本截断 |

### 规则总表

| # | 规则 | 说明 |
|---|------|------|
| 1 | **容器边框** | `1px solid var(--d365-border-medium)`（`#d2d0ce`），圆角 `4px`，背景透明 |
| 2 | **无自身标题** | QVF 不含标题，由外层 `.d365-section-title` 提供上下文；快速创建窗体的 `dialog.qvf` 没有外层节，也不显示标题 |
| 3 | **强制单列** | `flex-direction: column`，字段永远纵向堆叠，不可使用双列或多列 |
| 4 | **仅字段** | QVF 内部只允许 `.d365-quick-view-field`，禁止混入子网格、时间线等其他内容类型 |
| 5 | **所有字段只读** | 值使用 `<span>` 展示，不包含任何 `<input>`、`<select>`、toggle 等可编辑控件 |
| 6 | **值复用已有样式** | Lookup 值加 `.d365-link-cell` 显示蓝色链接色；Currency/Decimal 用 inline style 右对齐；不创建新的值样式类 |
| 7 | **空值占位** | 字段值为空时显示 `-`（半角连字符），颜色用默认主色（`#323130`） |
| 8 | **值文本截断** | `.d365-quick-view-field-value` 配置 `white-space: nowrap; overflow: hidden; text-overflow: ellipsis`，超出时自动省略 |
| 9 | **字段数量不限** | 可放置任意数量的字段行，按关联实体的业务需要自由增减 |
| 10 | **字段必须真实存在** | QVF 中展示的每个字段**必须**是关联实体上真实存在的字段，字段标签必须与关联实体主窗体中的显示名称完全一致。**绝对禁止**在 QVF 中编造关联实体上不存在的字段（如客户实体没有"注册资本"就不能在 QVF 中显示"注册资本"） |

### QVF Agent 自检清单

| # | 检查项 | ✅/❌ |
|---|--------|-------|
| 1 | QVF 是否放在 `.d365-section` 内部？（快速创建窗体的 `dialog.qvf` 例外：直接排在字段之后，不包节） | |
| 2 | QVF 容器是否**没有**自带标题？ | |
| 3 | 字段是否**全部单列**排列（无双列）？ | |
| 4 | 是否**未混入**子网格/时间线/Web 资源？ | |
| 5 | 所有值是否用 `<span>`（非 `<input>`/`<select>`）展示？ | |
| 6 | Lookup 值是否加了 `.d365-link-cell` 类？ | |
| 7 | 空值是否显示了 `-`？ | |
| 8 | QVF 中的每个字段在关联实体的字段清单中是否**真实存在**？ | |
| 9 | QVF 字段标签是否与关联实体主窗体中的字段显示名称**完全一致**？ | |

## 4. 时间线 (Timeline)

### 4.1 准入规则（先判断能不能画，再考虑怎么画）

> [!CAUTION]
> **时间线不是每个表单的标配。** 它是 Dynamics 中**按实体启用**的表单控件，只出现在与活动（Activity）关联的实体上。给不具备活动关联的实体画时间线，与臆造字段同性质——都是把不存在的东西画进原型。

**唯一判据：该实体在 Dynamics 中是否存在与活动实体的关联关系。**

| 判定 | 实体 | 处理 |
|------|------|------|
| **与活动关联 → 有时间线** | 客户 (Account)、联系人 (Contact)、商机 (Opportunity)、线索 (Lead)、报价单 (Quote)、订单 (Order)、发票 (Invoice)、合同 (Contract)、案例 (Case)、营销活动 (Campaign)、竞争对手 (Competitor) | 允许绘制时间线 |
| **与活动无关联 → 无时间线** | 产品 (Product)、价目表 (Price List)、货币 (Currency)、单位 (Unit)，以及各类自定义明细表 / 配置表 / 参数表 | **一律不画**。表单为 `col-12` 单栏，**不预留右栏** |
| **不确定**（自定义实体、未说明是否启用活动） | — | **默认不画** |

> [!IMPORTANT]
> **活动关联不体现在实体元数据表中。** 不要试图从字段表找依据，也不要把"是否活动关联"作为字段表的新增列。遇到自定义实体无法确认时，**不要中断生成去追问用户**——按保守默认（不画）处理，并在输出说明中标注"该实体未确认活动关联，未绘制时间线"。

**反面判据**：如果 Agent 说不出"这个实体挂了哪些活动"，那就是不该画时间线。

### 4.2 物理位置：必须包在 Section 内

时间线展示与该记录关联的活动审计历史（便签、通话记录、状态变更等），位于 Tab 内容区的**右栏**（`.d365-col-4`），且**必须包在 `.d365-section` 内**。

**卡片外观与"时间线"标题都由 Section 承担**：`.d365-section` 提供白底 / 4px 圆角 / `box-shadow` / 内边距，`.d365-section-title` 写"时间线"。`.d365-timeline` 在 Section 内自动去壳（CSS 已内置 `.d365-section .d365-timeline` 规则），**不再渲染自身的 `.d365-timeline-header`**——重复渲染会出现两行"时间线"标题。

```
.d365-col-4
  .d365-section                ← 提供卡片外观 + 「时间线」标题
    .d365-section-title        ← 文本写「时间线」
    .d365-timeline             ← 去壳：无阴影 / 无内边距 / 透明底
      .d365-timeline-input-area            ← 每处时间线必备（结构不含任何 id，多窗体逐处复制、逐字一致）
        .d365-timeline-input-box
          input (只读占位)
          .d365-timeline-attach-btn
          input[type="file"] (隐藏)
        .d365-timeline-editor (展开后可见)
          textarea
          .d365-timeline-editor-actions
            .d365-timeline-btn-save
            .d365-timeline-btn-cancel
      .d365-timeline-list
        .d365-timeline-item
          svg.d365-timeline-icon
          .d365-timeline-content
            .d365-timeline-meta
              .d365-timeline-title
              .d365-timeline-date
            .d365-timeline-desc
```

**HTML 模板：**

```html
<div class="d365-col-4">
  <div class="d365-section">
    <div class="d365-section-title">时间线</div>
    <div class="d365-timeline">
      <div class="d365-timeline-input-area">
        <div class="d365-timeline-input-box" onclick="expandTimelineEditor(event)">
          <input type="text" placeholder="输入内容以添加到时间线..." readonly>
          <button class="d365-timeline-attach-btn" title="上传附件" onclick="attachTimelineFile(event)">
            <svg class="d365-icon" viewBox="0 0 24 24"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"></path></svg>
          </button>
          <input type="file" style="display:none;" onchange="/* 处理文件选择 */">
        </div>
        <div class="d365-timeline-editor" style="display:none;">
          <textarea placeholder="输入内容..." rows="3"></textarea>
          <div class="d365-timeline-editor-actions">
            <button class="d365-timeline-btn-save" onclick="saveTimelineNote(event)">保存</button>
            <button class="d365-timeline-btn-cancel" onclick="collapseTimelineEditor(event)">取消</button>
          </div>
        </div>
      </div>
      <div class="d365-timeline-list">
        <div class="d365-timeline-item">
          <svg class="d365-icon d365-timeline-icon" viewBox="0 0 24 24"><!-- 条目类型图标 --></svg>
          <div class="d365-timeline-content">
            <div class="d365-timeline-meta">
              <span class="d365-timeline-title">条目标题</span>
              <span class="d365-timeline-date">今天 15:45</span>
            </div>
            <div class="d365-timeline-desc">条目详细描述文本。</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>
```

| 子组件 | 说明 |
|--------|------|
| `.d365-timeline-header` | **不再渲染**。标题由外层 `.d365-section-title` 承担；CSS 中 `.d365-section .d365-timeline-header` 置为 `display: none`，仅作存量文件兜底 |
| `.d365-timeline-input-area` | 输入区容器，包裹 input-box 和展开编辑器。**每处时间线必备**——多窗体逐处复制、结构逐字一致，且结构里不含任何 id（JS 按 `closest('.d365-timeline')` 作用域定位） |
| `.d365-timeline-input-box` | 快速便签输入框（`#f3f2f1` 灰底、无边框），flex 行布局容纳只读 input + 回形针按钮；点击展开编辑器 |
| `.d365-timeline-attach-btn` | 回形针按钮，28×28px，悬浮灰底，点击展开编辑器并触发隐藏的 `<input type="file">` |
| `.d365-timeline-editor` | 展开的文本编辑面板（默认 `display:none`），灰底无边框，内含 textarea 和操作按钮 |
| `.d365-timeline-btn-save` | 保存按钮，蓝色实心（`--d365-accent`），白色文字，28px 高 |
| `.d365-timeline-btn-cancel` | 取消按钮，白底灰边框，28px 高，悬浮变灰 |
| `.d365-timeline-item` | 单条时间线条目，flex 行布局容纳图标 + 内容卡片 |
| `.d365-timeline-icon` | 条目左侧活动类型图标，20×20px，`flex-shrink: 0`，无容器无边框 |
| `.d365-timeline-title` | 条目标题，14px bold |
| `.d365-timeline-date` | 条目时间戳，12px |
| `.d365-timeline-desc` | 条目详细描述，14px |

**关键规则：**

1. **必须包在 Section 内，自身去壳**：时间线只能作为 `.d365-section` 的内容出现，卡片外观与"时间线"标题都由 Section 承担。`.d365-section .d365-timeline` 会自动清除背景 / 阴影 / 内边距。禁止把 `.d365-timeline` 直接挂在 `.d365-col-4` 下，也禁止给 `.d365-timeline` 加任何卡片样式（会造成双层阴影）。
2. **标题无分割线**：标题文字由外层 `.d365-section-title` 承担（14px bold），不渲染底部横杠；`.d365-timeline-header` 不再输出。
3. **输入框灰底无边框**：`.d365-timeline-input-box` 使用 `background-color: #f3f2f1`，`border: none`，与标准输入字段风格一致。内部 `<input>` 字号 14px。
4. **统一字号 14px**：header、输入框、meta（标题+日期）、desc 全部使用 14px。
5. **无色号层级分化**：时间线内所有文字统一使用 `--d365-text-primary`（#323130），不存在"次要色"概念。
6. **无连接竖线**：时间线条目之间不渲染左侧连接竖线（已移除 `::before` 伪元素），图标与内容卡片独立排列。
7. **活动类型图标**：时间线条目图标使用 `.d365-timeline-icon`（20×20px SVG），直接作为 `.d365-timeline-item` 的 flex 子元素，无需圆形容器和边框。不同活动类型使用不同图标区分（便签、电话、邮件、约会等）。
8. **上传附件按钮**：输入框右侧放置 `.d365-timeline-attach-btn`（回形针图标，28×28px），点击触发隐藏的 `<input type="file">` 打开系统资源选择器。按钮悬浮时显示 `#e1dfdd` 方形底纹。
9. **点击展开编辑器**：点击 `.d365-timeline-input-box` 或回形针按钮，编辑器展开，同时输入框 placeholder 变为"标题"，输入框移除 `readonly` 变为可编辑（用于输入条目标题）。textarea 自动聚焦。
10. **保存便签**：点击"保存"按钮，取输入框内容为标题（为空时默认"便签"），textarea 内容为描述，组装新 `.d365-timeline-item` 插入列表顶部（时间戳为当前时间），折叠编辑器并清空输入框和 textarea。
11. **取消编辑**：点击"取消"或点击编辑器外部区域，折叠编辑器并清空输入框和 textarea，placeholder 恢复为"输入内容以添加到时间线..."，输入框恢复 `readonly`。
12. **输入区必备、各窗体结构一致**：每处时间线都必须包含完整的 `.d365-timeline-input-area`（input-box + attach 按钮 + 展开编辑器），多个窗体（如客户、线索各一处）的结构必须逐字一致；结构里**不写任何 id**。

> [!IMPORTANT]
> **时间线 JS 不得按 id 定位。** 一个原型里时间线往往出现多处，任何 `#timeline-editor` / `#timeline-file-input` 式 id 与全局 `document.querySelector('.d365-timeline-list')` 都会命中错误的实例（实测事故：在客户时间线保存的便签插进了潜在客户的时间线列表）。交互函数统一用事件作用域：`el.closest('.d365-timeline')` 取所属时间线，函数签名带 `event`（`expandTimelineEditor(event)` / `attachTimelineFile(event)` / `saveTimelineNote(event)` / `collapseTimelineEditor(event)`）。

### 时间线 Agent 自检清单

| # | 检查项 | ✓ |
|---|--------|---|
| 1 | 当前实体**是否与活动关联**？说不出挂了哪些活动，就不该画 | |
| 2 | 若实体无活动关联（产品 / 价目表 / 明细表 / 配置表等），是否**完全没有**时间线？ | |
| 3 | 时间线是否包在 `.d365-section` 内，而不是直接挂在 `.d365-col-4` 下？ | |
| 4 | 承载时间线的 Section 标题是否为"时间线"？ | |
| 5 | 是否**没有**输出 `.d365-timeline-header`（避免出现两行"时间线"标题）？ | |
| 6 | `.d365-timeline` 是否未附加任何卡片样式（阴影 / 内边距 / 背景）？ | |
| 7 | 时间线条目图标是否使用了活动类型对应的单色线条 SVG（便签 / 电话 / 邮件 / 约会）？ | |
| 8 | 每处时间线是否都有完整的 `.d365-timeline-input-area`（输入区必备，一处不落）？ | |
| 9 | 各窗体时间线的输入区结构是否一致？交互 JS 是否按 `closest('.d365-timeline')` 作用域定位、未按 id 定位？ | |

## 5. 业务流程流 (Business Process Flow / BPF)

BPF 位于 `form-workspace` **内部**，夹在 `form-header` 和 `tab-bar` 之间。它是一个横向条，用于引导用户按阶段推进业务流程。BPF 仅在少数关键业务流程中存在（如"商机跟进流程"、"客户生命周期"、"线索转化流程"、"招投标流程"），不应在所有实体上泛滥使用。

```
┌─ .d365-form-workspace ─────────────────────────────────────────────────────────────┐
│  ┌─ .d365-form-header ───────────────────────────────────────────────────────────┐ │
│  │  ...                                                                           │ │
│  └────────────────────────────────────────────────────────────────────────────────┘ │
│  ┌─ .d365-bpf ───────────────────────────────────────────────────────────────────┐ │
│  │  客户生命周期管理              ◇──────◇──────◆──────◇──────◇                   │ │
│  │  当前阶段已开启 4 小时       准入   合同   BOM   审批   持续                    │ │
│  │                             评估   谈判   核价   签约   服务                    │ │
│  └────────────────────────────────────────────────────────────────────────────────┘ │
│  ┌─ .d365-tab-bar ───────────────────────────────────────────────────────────────┐ │
│  │  [摘要] [详细信息] [相关 ▾]                                                     │ │
│  └────────────────────────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

### 组件解剖

```
.d365-bpf (flex row, padding: 8px 24px 10px, gap: 24px, border-bottom)
  ├── .d365-bpf-left (flex column, 140-180px)
  │     ├── .d365-bpf-process-name (14px bold, 流程名称)
  │     └── .d365-bpf-duration (12px, #605e5c, 阶段停留时间)
  ├── .d365-bpf-track (position: relative, flex: 1)
  │     └── .d365-bpf-track-scroll (flex row, overflow-x: auto；2px 渐变横线画在这里)
  │           └── .d365-bpf-stage (flex column, 圆点 + 标签 [+ 内联下拉面板])
  │                 ├── .d365-bpf-diamond (28×28px 圆形)
  │                 │     └── SVG checkmark（**常驻**，仅 .completed 由 CSS 显形）
  │                 └── .d365-bpf-stage-label (14px, 阶段名称)
  └── .d365-bpf-dropdowns (CSS 已就绪的绝对定位容器：轨道横向滚动会裁切内联在 stage 里的
                          下拉面板——M2 渲染 BPF 时把面板移到这里；手写仍是内联)
```

阶段之间**没有任何连接线元素**。

### 阶段圆点 (Diamond) 三种状态

| 状态 | CSS 类 | 圆点样式 | 标签 |
|------|--------|---------|------|
| **已完成** | `.d365-bpf-stage.completed` | 实心蓝 (`--d365-accent`) + 白勾（勾由 `.completed` 显形） | 深色，常规 |
| **活动 (当前)** | `.d365-bpf-stage.active` | 白底蓝环 (`--d365-accent`) + 同心蓝心点，无勾 | 深色，**加粗 600** |
| **未激活 (未来)** | `.d365-bpf-stage` (no class) | 白底灰环 (`#c8c6c4`)，无勾 | 灰色 (`#605e5c`) |

三态的颜色与图标显隐**全部由 CSS 承担**，JS 只切换类名。

### 阶段间连接线

| 状态 | 样式 |
|------|------|
| 全部阶段 | 横贯轨道的 2px 灰线 (`#c8c6c4`)，由 `.d365-bpf-track-scroll` 的渐变背景绘制，**不随阶段状态变色**，也没有对应的元素 |

### HTML 模板

```html
<div class="d365-bpf" id="bpf-bar">
  <!-- 左侧流程信息 -->
  <div class="d365-bpf-left">
    <span class="d365-bpf-process-name">客户生命周期管理</span>
    <span class="d365-bpf-duration">当前阶段已开启 4 小时</span>
  </div>
  <!-- 右侧阶段轨道 -->
  <div class="d365-bpf-track" id="bpf-track">
    <div class="d365-bpf-track-scroll">
      <div class="d365-bpf-stage completed" data-stage="1">
        <div class="d365-bpf-diamond">
          <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
        </div>
        <span class="d365-bpf-stage-label">准入评估</span>
      </div>
      <div class="d365-bpf-stage completed" data-stage="2">
        <div class="d365-bpf-diamond">
          <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
        </div>
        <span class="d365-bpf-stage-label">合同谈判</span>
      </div>
      <div class="d365-bpf-stage active" data-stage="3">
        <div class="d365-bpf-diamond">
          <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
        </div>
        <span class="d365-bpf-stage-label">BOM核价</span>
      </div>
      <div class="d365-bpf-stage" data-stage="4">
        <div class="d365-bpf-diamond">
          <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
        </div>
        <span class="d365-bpf-stage-label">审批签约</span>
      </div>
      <div class="d365-bpf-stage" data-stage="5">
        <div class="d365-bpf-diamond">
          <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
        </div>
        <span class="d365-bpf-stage-label">持续服务</span>
      </div>
    </div>
  </div>
</div>
```

### 规则总表

| # | 规则 | 说明 |
|---|------|------|
| 1 | **容器** | `.d365-bpf`：flex row，`padding: 8px 24px 10px`，`gap: 24px`，底部 `1px solid` 分割线与 tab-bar 分隔。**无卡片样式**（无圆角、无阴影、白底），是 form-workspace 内部的一个条 |
| 2 | **位置** | 位于 `form-workspace` 内部，夹在 `form-header` 闭合之后、`tab-bar` 开始之前。不在 form-workspace 之外 |
| 3 | **左侧面板** | `.d365-bpf-left`：flex column，`flex-shrink: 0`，`min-width: 140px; max-width: 180px` |
| 4 | **流程名称** | `.d365-bpf-process-name`：`font-size: 14px; font-weight: 600`，支持文本截断 |
| 5 | **阶段停留时间** | `.d365-bpf-duration`：`font-size: 12px; color: #605e5c`，文案如"当前阶段已开启 <1 分钟 / 4 小时 / 67 天" |
| 6 | **阶段轨道** | `.d365-bpf-track`：`position: relative; flex: 1`，`overflow: visible`；里面一层 `.d365-bpf-track-scroll`：flex row，`overflow-x: auto`（阶段过多时可横向滚动），**阶段间横线就是它画的** |
| 7 | **阶段列** | `.d365-bpf-stage`：flex column，`align-items: center`，`gap: 4px`，`flex-shrink: 0`，`cursor: pointer` |
| 8 | **阶段圆点** | `.d365-bpf-diamond`：28×28px 圆形，`border: 2px solid #c8c6c4`。对勾 SVG `.d365-icon` **常驻每个圆点内**（CSS 默认 `display: none`），仅 `.completed` 阶段由 CSS 显形——运行期一律不生成 SVG。三态：已完成实心蓝 + 白勾、当前空心蓝环 + 蓝心点、未来灰环 |
| 9 | **连接线** | **没有连接线元素**。阶段间那条横线由 `.d365-bpf-track-scroll` 的 2px 渐变背景绘制（`linear-gradient` 定位于圆点中心高度，横贯整条轨道），不随阶段状态变色 |
| 10 | **阶段点击** | 点击阶段：更新该阶段及之前所有阶段的 `completed` / `active` 类名，颜色与对勾随之由 CSS 呈现 |
| 11 | **已完成阶段的字段只读** | 阶段下拉面板里的字段跟着阶段状态走：**已完成的阶段（`data-stage` 小于初始 `data-active-stage`）里的字段一律只读三件套**（`.d365-input.locked` + `readonly` + `.d365-field-readonly` 锁图标），当前与未来阶段可编辑。已完成的阶段不该还能改——能改的话「已完成」是假的。渲染器路径由构建期按配置的 `activeStage` 派生；手写路径自己写全。Note：开关（TwoOptions）这类控件没有锁定变体，只读时**退回锁定输入框**显示「是 / 否」，不要留一个还能点的滑块 |
| 12 | **使用约束** | BPF 仅用于关键业务流程实体，禁止在所有实体上滥用。典型场景：商机（商机跟进流程）、客户（客户生命周期）、潜在客户（线索转化流程） |

### JS 交互规范（必须逐行复制）

> [!CAUTION]
> **BPF 的 JS 交互是最高频遗漏项之一。** Agent 常常写出了 BPF 的 HTML 骨架（菱形、标签、下拉面板壳子），但 JS 只实现了阶段点击切换状态，**漏掉了动态按钮生成**——导致"下一阶段"和"设为可用"按钮全部缺失。以下模板必须完整复制，不得删减任何函数。

> [!NOTE]
> **M2 进渲染器后不这样写**：BPF 是构建期快照（初始阶段由配置给定），footer 按钮改为每个阶段**常驻**三个（下一阶段 / 设为可用 / 完成），由 CSS 按 `completed` / `active` / 未激活显隐——运行期只切类名。这既符合核心不变量，也顺带消灭了「漏写 `refreshBPFButtons`」这个最高频缺陷。本节的 JS 是**手写路径**的做法（手写时没有构建期）。

#### 下拉面板结构（每个阶段内部）

BPF 每个阶段菱形下必须携带一个隐藏的下拉面板 `.d365-bpf-stage-dropdown`，用于展示该阶段的字段和操作按钮：

```html
<div class="d365-bpf-stage completed" data-stage="1">
  <div class="d365-bpf-diamond">
    <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>
  </div>
  <span class="d365-bpf-stage-label">OPP</span>
  <!-- 下拉面板 -->
  <div class="d365-bpf-stage-dropdown">
    <div class="d365-bpf-stage-dropdown-header">商机建立 (OPP)</div>
    <div class="d365-bpf-stage-dropdown-fields">
      <!-- 可选：阶段关联字段，复用 .d365-field 标准片段；其中的只读字段同样要带 .d365-field-readonly 锁图标（见 ./components/fields.md 字段属性状态） -->
    </div>
    <!-- footer 由 JS 动态生成，不要在 HTML 中硬编码 -->
  </div>
</div>
```

#### JS 完整模板

以下代码封装为 `window.initBPF(bpfTrackId)` 函数，页面加载时自动调用。**必须包含全部三个职责：状态更新 + 动态按钮 + 下拉交互。**（连接线是 CSS 画的、没有元素；对勾 SVG 常驻圆点内——两者都不需要 JS。模板 `examples/d365_prototype_template.html` 的 BPF 片段已于 2026-10-16 按本节重写，可整段照抄。）

> [!TIP]
> **本节哪几条已经不用人查了**（一条命令，见 `README.md` 的「本地测试方法」）：
> 构建期结构——`python -I -X utf8 validate.py <产物.html> --only bpf`（对勾是否常驻每个圆点、三态是否互斥、页脚是否只能 0 个或恰 3 个、阶段序号是否连续、`data-active-stage` 是否存在、已完成阶段的字段是否只读）；
> 运行期交互——`tools/run_probe.py` 跑 `examples/template-probe.js`（点「下一阶段」后对勾跟着 `.completed` 显形、页脚按钮跟着当前阶段搬家、推进全过程中运行期一个 SVG 都不许新增或删除）。
> 剩下靠人的是清单 1、9、10（位置、下拉面板边界检测、面板内字段的三件套）——那是业务判断与别处的规则，不是 BPF 自己的。

```javascript
window.initBPF = function(bpfTrackId) {
  var bpfTrack = document.getElementById(bpfTrackId);
  if (!bpfTrack) return;
  var bpfStages = bpfTrack.querySelectorAll('.d365-bpf-stage');
  var totalStages = bpfStages.length;

  function closeAllBPFDropdowns() {
    bpfTrack.querySelectorAll('.d365-bpf-stage-dropdown').forEach(function(d) { d.classList.remove('show'); });
  }

  // ====== 职责 1: 动态按钮生成（高频遗漏项） ======
  function refreshBPFButtons(activeStageNum) {
    var nextStageNum = activeStageNum + 1;
    bpfStages.forEach(function(s) {
      var sNum = parseInt(s.getAttribute('data-stage'));
      var dropdown = s.querySelector('.d365-bpf-stage-dropdown');
      if (!dropdown) return;
      var footer = dropdown.querySelector('.d365-bpf-stage-dropdown-footer');

      // ① 当前激活阶段 → 按钮（最后一阶段 "完成"，其他 "下一阶段"）
      if (sNum === activeStageNum) {
        if (!footer) {
          footer = document.createElement('div');
          footer.className = 'd365-bpf-stage-dropdown-footer';
          dropdown.appendChild(footer);
        }
        footer.querySelector('.d365-bpf-next-stage-btn')?.remove();
        footer.querySelector('.d365-bpf-set-active-btn')?.remove();
        footer.querySelector('.d365-bpf-finish-btn')?.remove();
        var btn = document.createElement('button');
        if (sNum === totalStages) {
          btn.className = 'd365-bpf-finish-btn';
          btn.textContent = '完成';
          btn.addEventListener('click', function(e) { e.stopPropagation(); alert('商机流程已完成！'); });
        } else {
          btn.className = 'd365-bpf-next-stage-btn';
          btn.textContent = '下一阶段';
          btn.addEventListener('click', function(e) { e.stopPropagation(); window.advanceBPF(nextStageNum); });
        }
        footer.appendChild(btn);
      }
      // ② 已完成阶段 → "设为可用" 按钮
      else if (sNum < activeStageNum) {
        if (!footer) {
          footer = document.createElement('div');
          footer.className = 'd365-bpf-stage-dropdown-footer';
          dropdown.appendChild(footer);
        }
        footer.querySelector('.d365-bpf-next-stage-btn')?.remove();
        if (!footer.querySelector('.d365-bpf-set-active-btn')) {
          var btn = document.createElement('button');
          btn.className = 'd365-bpf-set-active-btn';
          btn.textContent = '设为可用';
          btn.addEventListener('click', function(e) { e.stopPropagation(); window.advanceBPF(sNum); });
          footer.appendChild(btn);
        }
      }
      // ③ 未来阶段 → 清除所有按钮
      else {
        if (footer) {
          footer.querySelector('.d365-bpf-next-stage-btn')?.remove();
          footer.querySelector('.d365-bpf-set-active-btn')?.remove();
        }
      }
    });
  }

  // ====== 职责 2: 状态更新（只切类名——圆点颜色与对勾显隐全由 CSS 承担） ======
  function updateBPFState(activeStageNum) {
    bpfStages.forEach(function(s) {
      var sNum = parseInt(s.getAttribute('data-stage'));
      s.classList.remove('completed', 'active');
      if (sNum < activeStageNum) {
        s.classList.add('completed');   // 白勾由 CSS 显形，无需（也不许）运行期生成 SVG
      } else if (sNum === activeStageNum) {
        s.classList.add('active');
      }
    });
  }

  // ====== 对外 API（把上述两项打包，供按钮与外部调用） ======
  window.updateBPFState = function(activeStageNum) {
    updateBPFState(activeStageNum);
    refreshBPFButtons(activeStageNum);
  };

  window.advanceBPF = function(stageNum) {
    updateBPFState(stageNum);
    refreshBPFButtons(stageNum);
    closeAllBPFDropdowns();
  };

  // ====== 职责 3: 下拉面板交互（含边界溢出检测） ======
  bpfStages.forEach(function(stage) {
    var dropdown = stage.querySelector('.d365-bpf-stage-dropdown');
    if (dropdown) {
      dropdown.addEventListener('click', function(e) { e.stopPropagation(); });
    }
    stage.addEventListener('click', function(e) {
      e.stopPropagation();
      if (!dropdown) return;
      var wasOpen = dropdown.classList.contains('show');
      closeAllBPFDropdowns();
      if (!wasOpen) {
        var rect = stage.getBoundingClientRect();
        var vw = window.innerWidth;
        var vh = window.innerHeight;
        var DW = 360; // CSS 固定宽度
        // 高度测量：临时放到屏幕外显示 → 读 scrollHeight → 隐藏
        dropdown.style.left = '-9999px';
        dropdown.style.top = '-9999px';
        dropdown.classList.add('show');
        var dh = dropdown.scrollHeight;
        dropdown.classList.remove('show');
        dropdown.style.left = '';
        dropdown.style.top = '';
        // 水平：clamp 在视口内，优先左对齐
        var left = rect.left;
        if (left + DW > vw - 12) { left = Math.max(12, vw - DW - 12); }
        // 垂直：优先下方，空间不足则翻转到上方
        var top = rect.bottom + 4;
        if (top + dh > vh - 12) {
          top = rect.top - dh - 4;
          if (top < 12) { top = 12; }
        }
        dropdown.style.left = left + 'px';
        dropdown.style.top = top + 'px';
        dropdown.classList.add('show');
      }
    });
  });

  document.addEventListener('click', function() { closeAllBPFDropdowns(); });

  // ====== 初始化 ======
  var initialStage = parseInt(bpfTrack.getAttribute('data-active-stage')) || 1;
  updateBPFState(initialStage);
  refreshBPFButtons(initialStage);
};

// 页面加载后自动初始化
if (document.getElementById('bpf-track')) {
  window.initBPF('bpf-track');
}
```

> [!IMPORTANT]
> **初始激活阶段**：通过 `bpf-track` 上的 `data-active-stage` 属性指定（如 `data-active-stage="5"` 表示 D-WN 为当前阶段）。JS 自动读取该属性决定初始状态。若未指定则默认阶段 1。

### BPF Agent 自检清单

> 第 2–8 项已由命令覆盖（构建期 `validate.py --only bpf` + 运行期 `template-probe.js`），人工只需过第 1、9、10 项——详见上面的 TIP。

| # | 检查项 | ✅/❌ |
|---|--------|-------|
| 1 | BPF 是否位于 `.d365-form-workspace` 内部、`form-header` 闭合之后、`tab-bar` 之前？ | |
| 2 | 每个阶段是否都携带了 `.d365-bpf-stage-dropdown` 下拉面板？ | |
| 3 | 下拉面板的 footer（`.d365-bpf-stage-dropdown-footer`）是否**由 JS 动态生成**，而非硬编码在 HTML 中？ | |
| 4 | `refreshBPFButtons` 是否实现了三种情况：激活→"下一阶段"、已完成→"设为可用"、未来→清除？ | |
| 5 | 每个阶段的圆点内是否都**常驻**了 SVG 对勾（而不是只给已完成阶段写）？ | |
| 6 | `window.advanceBPF` 和 `window.updateBPFState` 是否暴露为全局函数？ | |
| 7 | 页面加载后是否自动调用了 `window.initBPF('bpf-track')`？ | |
| 8 | `bpf-track` 元素上是否设置了 `data-active-stage` 属性指定初始阶段？ | |
| 9 | 下拉面板定位是否包含边界溢出检测（右侧溢出→左对齐翻转、底部溢出→上方弹出）？ | |
| 10 | 下拉面板内复用 `.d365-field` 片段的只读字段，是否三样齐全（`.d365-input.locked` + `readonly` + `.d365-field-readonly` 锁图标）？ | |
| 11 | 只读的范围对不对：**已完成阶段**（`data-stage` < `data-active-stage`）里的字段全部只读、当前与未来阶段全部可编辑？开关这类没有锁定变体的控件是不是退回锁定输入框了？ | |

### BPF 常见违规案例

| # | 违规描述 | 错误表现 | 正确做法 |
|---|---------|---------|---------|
| 1 | JS 未调用 `initBPF` | 定义了函数但从不调用，BPF 无任何交互 | 页面加载后执行 `if (document.getElementById('bpf-track')) window.initBPF('bpf-track');` |
| 2 | 漏掉 `refreshBPFButtons` | 阶段可以切换但"下一阶段""设为可用"按钮全部缺失 | 必须在 `updateBPFState` 后调用 `refreshBPFButtons` |
| 3 | 按钮硬编码在 HTML 中 | 只有第一个激活阶段有"下一阶段"按钮，推进后新阶段无按钮 | HTML 中不写 footer，全部由 JS 动态生成 |
| 4 | 对勾 SVG 未常驻（只写在已完成阶段） | 点击"下一阶段"后，新变成已完成的圆点里没有白勾 | 每个圆点内都写 SVG 对勾，`display: none` → `.completed` 显形全由 CSS 承担；运行期不得生成 SVG |
| 5 | 下拉面板缺失 | 点击阶段无反应或报错 | 每个阶段必须携带 `.d365-bpf-stage-dropdown` |
| 6 | `advanceBPF` 未关闭下拉 | 推进后上一个阶段的下拉面板仍悬浮在页面上 | `advanceBPF` 最后一步必须调用 `closeAllBPFDropdowns()` |
| 7 | 已完成阶段里的字段还能改 | 阶段 1 的开关/输入框照常可点，界面说"已完成"却拦不住人改 | 已完成阶段的字段一律只读三件套（`readonly` + `.locked` + 锁图标）；没有锁定变体的控件（开关）退回锁定输入框 |

## 输出要求

- 表单页必须遵循单卡片结构：`.d365-form-workspace` 内含表单头部、选项卡栏与**全部** `.d365-form-body`（Tab 体不得写成工作区的兄弟节点，详见 §1）。
- QVF / 时间线 / BPF 生成后按各自自检清单逐项核对。
- BPF 的 `initBPF` JS 模板必须完整复制，footer 按钮禁止硬编码。
