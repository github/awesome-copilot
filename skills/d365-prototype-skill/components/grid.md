# 网格组件：子网格 (Subgrid) + 列表视图 (Grid View) + 网格规范

对应原规范 §四.5、§四.8、§12.8、§12.9。

## 用途

- 定义子网格（Subgrid）的标准结构与层级红线。
- 定义列表视图（Grid View）的标准 HTML 模板与全部网格交互规范（列宽拖拽、排序标记、文本截断、字体分级、行高、复选框、悬浮）。
- 定义子网格按钮与列表行选定的补充规则。

## 1. 关联实体网格 (Subgrid)

子网格**必须**包裹在 `.d365-section` 内部，且节**必须**带有 `.d365-section-title`。

```html
<div class="d365-section">
  <div class="d365-section-title">子网格节标题</div>
  <div class="d365-subgrid">
    <div class="d365-subgrid-header">
      <span class="d365-subgrid-title">（结构保留但视觉隐藏）</span>
      <div class="d365-subgrid-actions">
        <button class="d365-subgrid-btn">
          <svg class="d365-icon" viewBox="0 0 24 24" style="width:12px; height:12px; margin-right:4px;"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
          <span>新建</span>
        </button>
        <button class="d365-subgrid-btn">
          <svg class="d365-icon" viewBox="0 0 24 24" style="width:12px; height:12px; margin-right:4px;"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>
          <span>关联</span>
        </button>
      </div>
    </div>
    <div class="d365-subgrid-table-container">
      <table class="d365-subgrid-table">
        <thead>
          <tr>
            <th style="width: 40px;">
              <label class="d365-checkbox-container">
                <input type="checkbox" onclick="toggleSubgridSelectAll(this)">
                <span class="d365-checkmark"></span>
              </label>
            </th>
            <th>列名1</th>
            <th>列名2</th>
          </tr>
        </thead>
        <tbody>
          <tr class="clickable" onclick="toggleSubgridRowSelection(this)">
            <td onclick="event.stopPropagation()">
              <label class="d365-checkbox-container">
                <input type="checkbox">
                <span class="d365-checkmark"></span>
              </label>
            </td>
            <td class="d365-link-cell">数据行1-列1</td>
            <td>数据行1-列2</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="d365-grid-status-bar"><span>行: N</span></div>
  </div>
</div>
```

**关键规则：**
- `.d365-subgrid-title`：`display: none`，结构保留但视觉隐藏；节标题 `.d365-section-title` 承担标题职责
- `.d365-subgrid-header`：`justify-content: flex-end`，按钮右对齐
- `.d365-subgrid-table-container`：`min-height` / `max-height` 均为 `200px`，固定 4 行视口；
  无数据时保留空白行区域，超出 4 行滚动
- `.d365-subgrid-table`：`table-layout: fixed`，行高 `42px`，`text-overflow: ellipsis`（首列复选框列除外）
- **主属性 / 查找列**：`td.d365-link-cell`（蓝链），与顶层列表统一。渲染器路径的产物不写任何 inline 事件（行点击由运行时委托处理）；手写路径的更旧写法是 `<a href="#" onclick="event.stopPropagation()">`，新写一律用 `.d365-link-cell`
- **全选复选框**：表头首列 `<th>` 内置 `toggleSubgridSelectAll(this)` 全选/取消全选
- **行选中**：`tr.clickable` + `onclick="toggleSubgridRowSelection(this)"`，选中时 `tr.selected` + 复选框勾选
- **状态栏**：复用 `.d365-grid-status-bar`，常驻 `<span>行: N</span>`；有选中行时在它后面追加一个 `<span>已选定: N</span>`，全部取消后那个 span **整个移除**（不显示「已选定: 0」，总数一直在，选中段才出现）
- **列宽拖拽**：`.d365-subgrid-table` 参与 `makeTableResizable()`，复选框列（40px）不参与拖拽

### 子网格按钮规则（补充）

| 规则 | 说明 |
|------|------|
| 颜色 | `color: var(--d365-text-primary)`（黑色，非蓝色） |
| Hover | `background-color: var(--d365-bg-hover)`（灰底），`border-radius: 2px`，**不使用下划线** |
| 内边距 | `padding: 4px 8px`（呼吸空间） |
| 过渡 | `transition: background-color 0.15s` |
| 点击行为 | `actions[]` 写 `msg` 弹提示；写 `dialog` 打开本表单声明的弹窗（快速创建窗体，见 `./custom-page.md` §1.1）。两者只能二选一 |

## 2. 列表视图 (List / Grid View)

用于显示实体数据记录列表的标准页面布局（如活动的客户列表）。

```html
<div class="d365-grid-container">
  <div class="d365-grid-title-row">
    <div class="d365-grid-title-area">
      <span>活动记录列表名称</span>
      <svg class="d365-icon d365-caret-16" viewBox="0 0 16 8"><polyline points="0 0 8 8 16 0"></polyline></svg>
    </div>
    <div class="d365-grid-action-group">
      <!-- 包含编辑列、编辑筛选器、搜索框等标准行为组件 -->
    </div>
  </div>
  <div class="d365-grid-wrapper">
    <table class="d365-grid-table">
      <thead>
        <tr>
          <th style="width: 40px;">
            <label class="d365-checkbox-container">
              <input type="checkbox">
              <span class="d365-checkmark"></span>
            </label>
          </th>
          <th style="width: 220px;"><div class="d365-grid-th-inner">列头1 <svg class="d365-icon d365-caret-8" viewBox="0 0 8 4"><polyline points="0 0 4 4 8 0"></polyline></svg></div></th>
          <th style="width: 140px;"><div class="d365-grid-th-inner">列头2 <svg class="d365-icon d365-caret-8" viewBox="0 0 8 4"><polyline points="0 0 4 4 8 0"></polyline></svg></div></th>
        </tr>
      </thead>
      <tbody>
        <tr class="clickable" onclick="toggleRowSelection(this)" ondblclick="openRecordDetail()">
          <td onclick="event.stopPropagation()">
            <label class="d365-checkbox-container">
              <input type="checkbox">
              <span class="d365-checkmark"></span>
            </label>
          </td>
          <td class="d365-link-cell" onclick="openRecordDetail(); event.stopPropagation();">超链接文本 (通常是主属性)</td>
          <td>文本内容</td>
        </tr>
      </tbody>
    </table>
  </div>
  <div class="d365-grid-status-bar"><span>行: 1</span></div>
</div>
```

> [!IMPORTANT]
> **列表列按字段表定渲染形态，逐列判断，不许按列名猜**：
> 1. **主属性字段** → `.d365-link-cell` 蓝链单元格，单击下钻至表单（含 `event.stopPropagation()`）；
> 2. **Lookup 字段**（字段表 `datatype=lookup`）→ **同样是 `.d365-link-cell` 蓝链**，单元格里显示的是被关联实体的主属性值；把「公司」「客户」「关联商机」「所属国家」这类 lookup 列写成纯文本 `<td>` 属于缺陷；
> 3. **其余字段**（文本 / 选项集 / 货币 / 日期）→ 纯文本 `<td>`；反向误标（给非主属性、非 lookup 的列加蓝链）同样属于缺陷。
>
> 实测事故：模板曾有 6 个 lookup 列共 18 个单元格漏标蓝链（联系人「公司」、商机「客户」、核价单「关联商机」、省份「所属国家」、城市「所属省份 / 所属国家」），线索视图还反向把主属性「主题」漏标、把一个文本列（「姓名」）错标成了蓝链。部分原型的列表行由运行期脚本回填（如给主属性列自动补类补点击），但这类脚本**只兜底主属性列，不会修补 lookup 列**——静态 HTML 里必须逐列写对，不要指望运行期纠错。

### 列表列宽拖拽缩放规范（边缘检测法）

1. **边缘区域检测**：不在 `th` 内插入 DOM 拖拽手柄元素。改为 `th` 的 `mousemove` 事件中检测鼠标距右边缘 ≤8px 时，光标切换为 `col-resize`；鼠标离开 `th` 时恢复默认。
2. **mousedown 冻结全部列**：mousedown 时立即用 `Math.round(getBoundingClientRect().width)` 将所有列宽度锁定为像素值，防止 `table-layout: fixed` 下未拖拽列自动伸缩。
3. **拖拽仅变更当前列**：拖拽过程中仅修改当前 `th.style.width`，其他列保持冻结不变。最小宽度 ≥50px。
4. **横向滚动条支持**：外层容器 `.d365-grid-wrapper` 已 `overflow-x: auto`，列宽超出时自动出现横向滚动条。
5. **跳过复选框列**：宽度为 40px 的复选框列不挂载 resize 事件。
6. **JS 实现**：参见 `./examples/d365_prototype_template.html` 中的 `makeTableResizable()` 函数。

### 列表列头排序标记规范

1. **悬浮列头**：`th:hover` 时显示 `box-shadow: inset 0 0 0 2px var(--d365-accent)`（深蓝内边框），表明该列可排序/可操作。
2. **排序激活态**：点击 `.d365-grid-th-inner` 后，当前 `th` 添加 `.d365-th-sorted` 类，显示同样的深蓝内边框。同一时刻仅一列可处于排序态；点击已排序列则取消排序。

### 列表文本截断与悬浮气泡规范

1. **表格固定布局**：数据列表表格必须在 CSS 中应用 `table-layout: fixed;`。
2. **文本不换行与省略截断**：普通数据单元格 `td` 必须使用 CSS 属性实现溢出截断（`white-space: nowrap; overflow: hidden; text-overflow: ellipsis;`）。**但是，复选框列（第一列）必须排除在外（配置 `overflow: visible; text-overflow: clip;`），以防止复选框在宽度受限时被错误地截断成 `...` 垃圾字符。**
3. **自适应气泡 (Tooltip) 触发**：仅当单元格文本的 `scrollWidth > clientWidth`（即文字被省略号 `...` 截断）时，鼠标悬浮才允许弹出 Fluent 风格的悬浮气泡框（`.d365-grid-tooltip`），并定位在单元格正下方。若文本未被截断，严禁触发气泡框。

### 字体与字重分级规范

为对齐 Dynamics 365 真实系统的视觉规范，原型中的文本字号与加粗（font-weight）必须严格划分为以下四类体系：

1. **标题级元素（统一加粗 `font-weight: 600`）**：
   * **顶部左上角标题**：`Dynamics 365`（`.d365-app-title`）与副标题（如 `Jetour` / `.d365-app-subtitle`）字号统一为 `14px`，加粗，前景色为纯白色 `#ffffff`。
   * **主页面视图名称**：`All Leads` 等视图标题（`.d365-grid-title-area`），字号统一为 `20px`，加粗。
   * **表单记录名称**：`.d365-record-title`，字号统一为 `20px`，加粗。
2. **导航与区域表头元素（统一加粗 `font-weight: 600`）**：
   * **站点地图"区域"名称**：底部区域选择器（`.d365-area-selector`），字号统一为 `14px`，加粗。
   * **站点地图"组"名称**：侧边栏分组标题（`.d365-sitemap-group-title`），字号统一为 `14px`，加粗，颜色为深色 `#323130`，并且**取消大写转换（取消 `text-transform: uppercase`）**，采用 Mixed Case（如 "Marketing Campaign"）。
   * **表单物理分区标题**：`.d365-section-title`，字号统一为 `14px`，加粗。
   * **列表与子网格表头 (th)**：`.d365-grid-table th` 及其内部排序图标、`.d365-subgrid-table th`，字号统一为 `14px`，加粗，前景色设为深色 `#323130`。
   * **表单选项卡 (Tab)**：`.d365-tab` 字号统一为 `16px`，未激活项常规体，激活项 `.d365-tab.active` 加粗（`font-weight: 600`）。
3. **正文与子区域级元素（统一常规体 `font-weight: 400` / 不加粗）**：
   * **站点地图"子区域"名称**：侧边栏列表项 `.d365-sitemap-item`（包括普通状态、悬停状态及**激活选定状态 `.active`**）字号为 `14px`，统一设为**不加粗**，移除激活项加粗的样式。
   * **主页面正文及数据行 (td)**：单元格数据（`.d365-grid-table td`）及其包含的超链接列（`.d365-link-cell`），字号为 `14px`，统一设为**不加粗**。
   * **命令栏按钮**：按钮文本 `.d365-command-btn`，字号为 `14px`，统一设为**不加粗**。
   * **表单字段标签及录入值**：标签 `.d365-field-label` 与输入框 `.d365-input`，字号为 `14px`，统一设为**不加粗**。

### 列表行高规范
- `.d365-grid-table td` 行高统一为 `42px`。

### 复选框规范
- 复选框尺寸 `17×17px`，圆角 `border-radius: 3px`。
- 选中态勾号为白色，背景和边框变为主题蓝 `#0078d4`。

### 网格卡片内部间距规范
- 网格容器 `.d365-grid-container` 左右内边距 `padding: 0 12px`，使内容区与卡片边框之间保留呼吸空间。
- 网格滚动区 `.d365-grid-wrapper` 左右内边距 `padding: 0 8px`，使行分割线两端不顶到卡片边缘。
- 标题行 `.d365-grid-title-row` 左内边距为 `0`（视图选择器贴近左侧），右内边距保持 `24px`。

### 命令栏按钮悬浮与聚焦规范
- **返回按钮** `.d365-command-back-btn` 悬浮/聚焦时显示方形底纹 `border-radius: 2px`，与其他命令栏按钮统一，**禁用圆形底纹**。
- **视图选择器** `.d365-grid-title-area` 悬浮时显示方形底纹 `border-radius: 2px`，背景色 `#f3f2f1`。

### 列表单元格悬浮规范
- 鼠标悬浮行时，整行显示浅灰背景 `#f3f2f1`。
- 鼠标所在单元格额外显示更深的灰色底纹 `#c8c6c4`，圆角 `border-radius: 2px`，形成层次聚焦效果。

### 编辑列/编辑筛选器图标颜色规范
- `.d365-grid-action-link` 中的 SVG 图标颜色统一为 `#0F6CBD`，文本颜色保持 `#605e5c`。

## 3. 列表行选定规则（补充）

> [!IMPORTANT]
> 所有列表视图（含静态 HTML 和 JS 动态生成的视图）的 `<tbody>` 数据行必须可点击选定。

| 规则 | 说明 |
|------|------|
| 行标记 | `<tr class="clickable" onclick="toggleRowSelection(this)">` |
| 复选框列 | 第一个 `<td>` 必须加 `onclick="event.stopPropagation()"` 防止冒泡；**点这个格子的空白处与点格子里的对勾方块必须是同一件事**（都选中该行），见下方「复选框列的点击契约」 |
| 动态行 | JS `createElement('tr')` 后必须 `tr.className = 'clickable'; tr.onclick = function() { toggleRowSelection(this); }` |
| 状态栏 | `.d365-grid-status-bar` 里那个「行: N」常驻不动，选定行后追加 `<span>已选定: N</span>`，取消后整段移除（形态见下方「复选框列的点击契约」） |
| 禁止默认选定 | 数据行不得预设 `class="selected"` 或 `checked` 属性 |

### 复选框列的点击契约

首列复选框有四条路径，用户分不出它们的区别，所以必须**条条同效**：点对勾方块 `.d365-checkmark`、点格子空白、点 `<input>`、点整行（非蓝链格）。任何一个失灵都是缺陷——最常见的表现是「点方块没反应，点旁边空白反而好使」。

实现时有两个陷阱，两条路径（`render/runtime.js` 与手写模板）都踩过：

- **同一个点击被处理两遍**：`.d365-checkbox-container` 是 `<label>`，点在里面的方块上时浏览器会把点击**转发**给被标的 `<input>`，转发出的那次点击又冒泡回文档级处理器——于是「勾选 → 再勾选」等于没勾。处理器必须按 `event.target` 分流：目标**是** `<input>` 时只对齐行状态（`.selected`、状态栏），目标**不是**时 `event.preventDefault()` 掐掉转发、由处理器自己决定勾选。`preventDefault` 只能掐住转发，掐不住原生 toggle（`target` 是 `<input>` 的那一次），所以分流是必须的，不是防御性写法。
- **格子的空点在冒泡阶段被吞掉**：首列 `<td>` 那句 `stopPropagation` 在冒泡阶段就把事件拦下了，冒泡阶段再挂处理器收不到它。补这条路只能挂**捕获阶段**，且判据必须是 `e.target === cell`（方块 / 标签 / `<input>` 上的点击走原生那条路，接了会无限递归）。

另外三条同属这一列：

- **表头方块 = 全选 / 全不选**（两条路径一致）；**逐行勾选时表头要同步**——全勾上才算勾上，部分选中显示为未勾选（样式库没有半选态，对勾只有两种样子）。
- **复选框列的列头不得点亮排序指示器**：那一列没有可排序的实体字段，灯亮起来是在说假话；排序处理器对它应直接放行。
- **探针必须按用户真能点出来的路径断言**：点 `.d365-checkmark`、点格子空白，都得用带 `{bubbles: true, cancelable: true}` 的 `MouseEvent`；直接 `input.click()` 绕开了 `<label>` 转发和 `preventDefault`，会测出一条用户根本不存在的通路（本缺陷就是这么漏掉的）。

## 输出要求

- 列表/子网格列头文字必须精确等于字段表 displayname（详见 `./metadata/field-table.md`）。
- 行交互遵循主从下钻四场景（详见 `./layout/skeleton.md`）。
- **要下钻的行得带上这一行的记录**：渲染器产出的行挂 `data-record`（本行记录的非空字段、显示文本的 JSON），
  运行期按表单自己的 `data-field` 锚点逐字段回填，记录里没有的字段**填成空**。
  手写的行没有 `data-record` 时退回按 `data-cells` 的列号填——**只有列表列里的字段会换，
  其他字段留着构建期的示例值**（标题是 A、字段里是 B）。手写又要下钻的行请照渲染器的写法补 `data-record`。
- 生成后自检：table-layout 是否 fixed、复选框列是否排除截断、行高/字体分级是否符合本节规范；并逐列核对列渲染形态（见下方自检清单）。

## 列表视图 Agent 自检清单

生成或校验任何列表视图时，逐项核对，一项不满足即不合格：

1. **列名与字段表逐字一致**：每列表头（displayname）与实体字段表 Sheet 中一字不差，列数、列序与目标视图一致。
2. **主属性列 = 蓝链**：主属性字段列带 `.d365-link-cell`，单击可下钻（`event.stopPropagation()`）；整行另有 `ondblclick` 打开表单。
3. **Lookup 列 = 蓝链**：字段表中每个 `datatype=lookup` 的列都渲染为 `.d365-link-cell`，显示被关联实体主属性值——**一列不漏**（「公司」「客户」「关联商机」「所属国家」这类列名最容易漏）。
4. **无反向误标**：文本 / 选项集 / 货币 / 日期列一律纯文本 `<td>`，不得带 `.d365-link-cell`；每个蓝链列都要能指出它在字段表里是主属性或 lookup。
5. **数值列对齐与精度**：货币 / 数值列右对齐（`style="text-align:right;"`），货币带 `¥` 与千分位，小数位数与字段表 precision 一致。
6. **行交互四场景齐全**：复选框单选；整行单击选行；双击开表单；蓝链单元格单击下钻且不触发选行（`stopPropagation`）。
7. **复选框列四路同效**：点对勾方块、点格子空白、点整行，都能勾选/取消该行并同步 `.selected`、状态栏与表头方块（全勾上才算勾上）；表头方块全选/全不选；复选框列列头不点亮排序指示器。自检方式只能靠实点——**每个原型都必须跑一遍探针**（渲染器产物跑 `examples/客户关系/probe.js` 的 `check-*` 断言，手写模板跑 `examples/template-probe.js`），别用 `input.click()` 代替真实点击。
