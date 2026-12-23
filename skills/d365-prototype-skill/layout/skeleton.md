# 布局骨架：原生原型结构 + 物理布局尺寸 + 站点地图路由

对应原规范 §一、§二、§五。

## 用途

- 定义 D365 页面的唯一合法 HTML 骨架结构。
- 定义页面物理布局与尺寸度量规范（对齐实机视觉标准）。
- 定义站点地图（Sitemap）结构与多页面视图路由规则（含主从下钻四场景）。

## 一、 Dynamics 365 原生原型骨架结构

Agent 生成任何 Dynamics 365 页面原型时，必须且仅能使用以下 HTML 骨架：

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <!-- 浏览器标签标题与下方 .d365-app-subtitle 是同一个描述：两处必须逐字一致，只写系统/项目名称本身 -->
  <title>[系统/项目名称]</title>
  <link rel="stylesheet" href="d365-fluent-ui-lite.css">
</head>
<body>
<div class="d365-layout">
  <!-- 1. 顶部全局黑边栏（导航与全局操作） -->
  <header class="d365-global-header">
    <div class="d365-header-left">
      <span class="d365-app-title">Dynamics 365</span>
      <!-- 全局唯一的系统副标题：一个原型只有这一处，文字写入后永不变化 -->
      <span class="d365-app-subtitle">[系统/项目名称]</span>
    </div>
    <div class="d365-header-right">
      <!-- 搜索、设置、用户头像 -->
    </div>
  </header>

  <!-- 2. 主工作区 -->
  <div class="d365-workspace">
    <!-- 左侧导航栏 -->
    <nav class="d365-sitemap" id="sitemap">
      <!-- 区域选择器、分组与菜单子区域项 -->
    </nav>

    <!-- 右侧内容视图容器 -->
    <main class="d365-main-container">
      <!-- 3. 每一个独立子视图使用 d365-view-content 进行包裹与隐藏/显示切换 -->
      <div class="d365-view-content active" id="view-[特定视图ID]">
        
        <!-- 3.1 顶部命令栏卡片（物理浮动卡片） -->
        <section class="d365-command-bar">
          <div class="d365-command-group">
            <!-- 按钮组 -->
          </div>
        </section>

        <!-- 3.2 表单卡片（表单头部 + 选项卡栏 + Tab 内容区，全在工作区内部） -->
        <div class="d365-form-workspace">
          <!-- 表单头部 (Form Header) -->
          <div class="d365-form-header">
            <div class="d365-form-title-area">
              <div class="d365-entity-icon-box">
                <svg class="d365-icon" style="color:#ffffff; width:22px; height:22px;" viewBox="0 0 24 24"><rect x="4" y="2" width="16" height="20" rx="2" ry="2"></rect><line x1="9" y1="22" x2="9" y2="16"></line><line x1="15" y1="22" x2="15" y2="16"></line><line x1="9" y1="16" x2="15" y2="16"></line></svg>
              </div>
              <div>
                <div class="d365-record-title" id="title-record-name">[记录主名称]</div>
                <div class="d365-entity-label">[实体名称]</div>
              </div>
            </div>
            <div class="d365-form-header-fields">
              <div class="d365-header-field">
                <span class="d365-header-value">[字段值]</span>
                <span class="d365-header-label">[字段标签]</span>
              </div>
            </div>
          </div>

          <!-- 页签导航 Tab Bar -->
          <div class="d365-tab-bar">
            <div class="d365-tab active" data-target="tab-summary">摘要</div>
            <div class="d365-tab" data-target="tab-details">详细信息</div>
          </div>

          <!-- 3.3 Tab 内容区（必须位于工作区内部，是卡片内的滚动区） -->
          <div class="d365-form-body active" id="tab-summary">
            <!-- 默认形态：单栏 Section 纵向排列，表单主体不预留右栏 -->
            <div class="d365-col-12">
              <!-- 各种 Section 块 -->
            </div>

            <!-- 时间线是「按实体启用」的控件，只有活动关联实体才追加右栏。
                 满足准入条件时，把上面的 col-12 拆成 8+4 两栏，并在右栏放时间线 Section：

            <div class="d365-col-8"> ...Section 块... </div>
            <div class="d365-col-4">
              <div class="d365-section">
                <div class="d365-section-title">时间线</div>
                <div class="d365-timeline"> ...完整结构见 ./components/form.md... </div>
              </div>
            </div>

            -->
          </div>
        </div>
      </div>
    </main>
  </div>
</div>
<!-- 基础交互 JS (站点地图子区域路由、Tab 切换、Lookup 搜索下拉、联动防呆) -->
<script>
  // 必须在此处注入控制逻辑
  // 注意：站点地图整体恒为展开，不写折叠/收起逻辑（详见下文「站点地图宽度规范」）
</script>
</body>
</html>
```

> [!IMPORTANT]
> **列容器内卡片间距**：`.d365-col-*` 列容器自身为 `display: flex; flex-direction: column; gap: 8px`。放在同一列内的 `.d365-section` 卡片之间自动保持 8px 间距。Agent 不得再对列内子元素额外设置 `margin-bottom` 或 `padding` 来制造间距。

## 二、 页面物理布局与尺寸度量规范

为对齐 Dynamics 365 实机视觉标准，Agent 生成的所有页面必须严格执行以下物理布局尺寸和过渡动画规范：

### 1. 顶部全局导航栏与九宫格禁用
- 顶部全局导航栏（`.d365-global-header`）的左侧区域，只允许显示 `Dynamics 365` 主标题与当前系统副标题（`.d365-app-subtitle`）。
- **全局只有一个「描述」，两处呈现、逐字一致、永不变化**：这个描述 = 项目 / 系统名称，在一个原型里只有两处呈现——① 顶栏副标题 `.d365-app-subtitle`；② 浏览器标签标题 `<title>`。两处**必须逐字相同**，且都不得随区域（Area）、视图、页面或数据切换而改写。
  - `.d365-app-subtitle` 在**页面上有且只有一处**：类名不得改写、不得加变体（如 `d365-app-subtitle-lg`）、不得复制出第二处，也不得在站点地图、视图标题、区域下拉、表单标题等位置再出现一处同类描述。
  - `<title>` **只写这个描述本身**：不得拼接实体名 / 视图名 / "表单 · 原型"等修饰（`XX 表单 - Dynamics 365 原型` 属违规——那会让每个视图的标签标题都不一样），也不得由 JS（`document.title = ...`）动态改写。
  - **违规判据**：同一原型出现两个不同的系统名 / 描述；两处文字不一致；或切换区域后副标题、标签标题发生变化（例如「销售事业部」显示 A 系统名、「基础数据管理」显示 B 系统名），均判定违规。
- **绝对禁用九宫格（Waffle Menu，即 9 个点的菜单图标）**。左侧绝对不能出现任何九宫格图标或额外的系统导航切换按钮。

### 2. 浮动卡片式物理布局（分离式命令栏）
- 页面主内容切换区 `.d365-view-content` 必须设置 `padding: 12px` 的四周内边距，并设置 `gap: 12px` 物理间距。它的背景色必须为白色（`#ffffff`）。
- **命令栏（Command Bar）卡片化**：
  - `.d365-command-bar` 必须表现为独立的白色浮动卡片。其样式必须配置 `border-radius: 4px` 和 `box-shadow: 0 0 3px rgba(0,0,0,0.15)`，且**绝对禁止**添加任何边框线。
- **内容区域（Grid / Form / Web Resource）卡片化**：
  - 数据网格容器（`.d365-grid-container`）、表单工作区（`.d365-form-workspace`）和自定义页面（`.d365-webresource-container`）必须表现为带圆角的独立白色卡片。其样式必须统一配置 `background-color: #ffffff`、`border-radius: 4px` 和 `box-shadow: 0 0 3px rgba(0,0,0,0.15)`，且**绝对禁止**添加任何边框线。
  - 数据网格容器必须设置 `overflow: hidden` 以保证内部直角表格边角不溢出卡片圆角。
  - **表单工作区必须撑满命令栏以下的剩余高度**：`.d365-form-workspace` 配置 `flex-grow: 1`，卡片与表单主体（`.d365-form-body`）一直延伸到窗口底部（与列表视图卡片的下缘齐平，距窗口底部 12px），**不得在内容下方留出空白、让卡片提前结束**——卡片提前结束会在表单主体下缘留下一道阴影边，看起来就像又给表单主体描了一层边。**工作区和主体都不画外边框**——`.d365-form-body` 自始至终是一块纯滚动容器（2026-10-16 用户裁定「Tab 内容区不要框」），别给它补边线来「修复」这道阴影。
  - **卡片内滚动由 `.d365-form-body` 承担**：`.d365-form-body { flex-grow: 1; overflow-y: auto; }`，表单头部与 Tab 栏固定不动、只有表单主体滚动；工作区自身用 `overflow: hidden` 收边（既避免滚动内容切掉卡片圆角，又使工作区成为滚动容器、`min-height: auto` 归零，于是窗口变矮时卡片可被压缩、由主体内部滚动，而不是顶出视图被裁掉；与其父视图容器的 `overflow: hidden` 一起还禁用了双滚动条）。激活的 Tab 体（`.d365-form-body.active`）再加 **`scrollbar-gutter: stable`**：滚动条位提前预留，内容长到出现滚动条时不会横向挤一下、页面跟着跳。
  - **表单主体必须位于工作区内部（单卡片结构）**：每个 `.d365-form-workspace` 都必须包含该窗体的**全部** Tab 体（`.d365-form-body`），主体不得写成工作区的兄弟节点——主体缺位时工作区（`flex-grow: 1`）会被拉伸成一块空白卡片、内容脱离卡片悬在页面底色上（实测事故：客户窗体多写一个 `</div>`，解析时工作区在选项卡栏处提前闭合，六个窗体中只有它出现"空卡片"症状）。**不得为结构错误补 CSS 例外**：结构错误必须显性暴露（崩得越明显越会被发现），写完表单必须核对工作区是否包住了全部 tab 体。
- **仪表板与卡片左右边缘对齐**：
  - 仪表板内容区 `.d365-dashboard-container` 必须设置内边距为 `padding: 0 0 12px 0`，以使内部的各个子仪表板卡片在左、右侧与顶部的命令栏卡片完美垂直对齐，并在底部保留下边缘。

### 3. 站点地图宽度规范
- 站点地图左侧导航栏（`.d365-sitemap`）宽度固定为 **`200px`**，**永远保持展开**。
- **不实现站点地图整体的折叠/收起**：原型阶段站点地图始终展开，`.d365-sitemap.collapsed` 之类的折叠态样式一律不写，也不得绑定任何会改变 `.d365-sitemap` 宽度的交互。
- 左上角汉堡按钮（☰，`.d365-sitemap-toggle`）**仅作视觉占位**保留，不得绑定点击事件、不得给 `cursor: pointer` 与 hover 底纹——它是静态图标，不提示"可点击"。区域（Area）切换只改右下方的内容视图，与它无关。
  - **违规判据**：点击 ☰ 后站点地图收起只剩图标、右下方内容区随之变宽，即判定违规。
- 底部区域选择器的下拉切换菜单（`.d365-area-dropdown`）宽度必须设为 `100%`，自适应同步为 `200px`。

### 4. 站点地图分组折叠动画与 Caret 状态
- 站点地图分组在折叠/展开时，必须应用高度平滑缩放、透明度淡出及垂直位移动画：
  - 分组项子容器（`.d365-sitemap-items-container`）必须通过 `transition: height 0.25s cubic-bezier(0.4, 0, 0.2, 1), opacity 0.2s ease-out` 进行缩放：展开态 `height: auto`、折叠态 `height: 0`，配合 `interpolate-size: allow-keywords` 让 auto 高度可过渡。**不设 `max-height` 上限**——固定上限会在第 9 项起被 `overflow: hidden` 剪掉（返利模块售后政策组实测 9 项 = 324px，原 300px 上限剪掉了最后一项）。
  - 折叠状态下，子区域菜单项（`.d365-sitemap-item`）必须使用 `transform: translateY(-15px); opacity: 0;` 以实现由下往上平移淡出的过渡效果。
  - 折叠状态下的分组折角 caret 指示器（`.d365-caret-16`）必须通过 `transform: rotate(180deg)` 顺时针旋转。

## 三、 站点地图 (Sitemap) 与页面跳转路由规范

### 区域选择器与切换下拉菜单 (Area Selector & Dropdown)

底部区域选择器为用户提供了在不同导航"区域"（如"销售事业部"、"系统设置"）之间切换的入口。为对标实机，HTML 必须遵守以下物理结构与视觉规范：

1. **当前区域展示 (.d365-area-selector)**：
   - 左侧使用 `.d365-area-badge` 呈现当前区域首字母缩写（如 `XS`, `JC`, `XT`），文字加粗，并且各区域使用不同的物理底色。
   - 中间呈现当前区域的中文名称全称。
   - 右侧使用两个垂直叠放的折角箭头（`.d365-area-caret` 容器内放两个 `.d365-caret-12`，一上一下）。

2. **切换下拉菜单 (.d365-area-dropdown)**：
   - 顶部包含标题栏 `.d365-area-dropdown-header`，文本为 `更改区域`（font-size: 13px, font-weight: 600, **无**下划线/分割线）。其 `padding-left` 必须精确设为 `40px` 以保证和下方选项文本垂直左对齐。
   - 下方各选项（`.d365-area-dropdown-item`）一律**禁用**多余的业务功能图标。
   - 仅在当前激活/选中项的左侧 `.d365-area-check-icon` 容器内渲染 Inline SVG 勾选框 `✓`，非选中项的左侧保留等宽空白占位。
   - 选中项的字体与背景颜色保持与普通项一致（白色背景，正常字体颜色），绝对禁止使用高亮蓝色字体或灰色背景。

### 多页面视图路由规则

1. 主工作区 `main.d365-main-container` 内部包含多个包裹在 `.d365-view-content` 中的子容器，每个子容器对应一个子区域视图。
2. 通过 JS 监听 `.d365-sitemap-item` 的点击事件：
   * 清除其它子区域的 `.active` 状态，对当前项添加 `.active`。
   * 隐藏所有 `.d365-view-content` 视图（移除 `.active` 类）。
   * 显示当前项 `data-view` 对应的 `.d365-view-content` 视图（添加 `.active` 类）。
3. **主从下钻路由 (Grid to Form Drilldown)**：
   * 点击标准实体（如 Account）子区域时，默认显示其 **列表视图 (Grid View)**。
   * **行交互规则（重要红线）**：列表行点击行为必须区分四种场景，不可混淆：
     1. **单击行（非链接、非复选框）** → 切换复选框 + `.selected` 行高亮，**禁止跳转**。
     2. **单击蓝链单元格**（`.d365-link-cell`）→ 跳转至表单详情，**必须 `event.stopPropagation()` 阻止冒泡**，避免同时触发行选中。
     3. **双击行**（`ondblclick`，`tr.clickable`）→ 跳转至表单详情。
     4. **单击复选框** → 仅切换勾选（`onclick="event.stopPropagation()"`），不触发行选中。
   * **JS 实现范式**：
     - `tr`：`onclick="toggleRowSelection(this)"` + `ondblclick="openFormDetail()"`
     - 蓝链 `td`：`onclick="openFormDetail(); event.stopPropagation();"`
     - 复选框 `td`：`onclick="event.stopPropagation()"`
   * **命令栏返回按钮规则**：列表视图和表单详情视图的命令栏**均包含**标准返回按钮（详见 `./command-bar/command-bar.md`）。表单视图的返回按钮用于返回列表视图，列表视图的返回按钮用于返回上级导航。

### 常见字段布局违规案例（Agent 高频错误）

| # | 违规描述 | 错误示例 | 正确做法 |
|---|---------|---------|---------|
| 1 | 使用不存在的类名 | `<div class="d365-section-body">` | `<div class="d365-section-fields d365-cols-2">` |
| 2 | 遗漏列数修饰类 | `<div class="d365-section-fields">`（缺少 `d365-cols-2`） | `<div class="d365-section-fields d365-cols-2">` |
| 3 | 子网格裸放在 Section 外 | `<div class="d365-subgrid">...` 直接放在 `.d365-col-8` 下 | 子网格必须包裹在 `.d365-section` 内，Section 的 `.d365-section-title` 作为可见标题 |
| 4 | 子网格标题误用 | `<span class="d365-section-title">` 放在 `.d365-subgrid-header` 内 | `.d365-section-title` 放在外层 `.d365-section` 下；`.d365-subgrid-title` 由 CSS 隐藏 |
| 5 | 时间线裸放在 Section 外 | `<div class="d365-col-4"><div class="d365-timeline">...` | 时间线必须包在 `.d365-section` 内，卡片外观与"时间线"标题均由 Section 承担（见 `./components/form.md`） |
| 6 | Lookup 臆造类名 | `<span class="d365-lookup-value">` + `<div class="d365-lookup-input">` | `<input class="d365-input" readonly>` + `<span class="d365-lookup-btn">`（见 `./components/fields.md` 完整模板） |
| 7 | 非活动关联实体也画时间线 | 产品 / 价目表 / 明细表 / 配置表表单出现右栏时间线 | 时间线只属于活动关联实体。不满足准入条件时，表单为 `col-12` 单栏，**不预留右栏** |

## 输出要求

- 画原型时始终复用本节骨架，不自行发明布局容器。
- 路由与下钻交互必须区分四种行交互场景，禁止混淆。
