# 仪表板 (Dashboard)

对应原规范 §12。

## 用途

- 定义仪表板的等分列网格布局（2/3/4 列）与卡片跨列规则。
- 定义统计卡片、漏斗图、条形图、堆叠柱状图、饼图、迷你表格的标准 HTML 模板。

## 1. 布局规则

仪表板（Dashboard）是 Dynamics 365 的首页概览视图，由多个图表卡片和 KPI 统计卡片按等分列网格排列组成。支持 2 列、3 列（默认）、4 列三种等分网格布局。

仪表板容器使用 CSS Grid 等分列布局。列宽永远均匀——2 列各 50%、3 列各 33.3%、4 列各 25%。卡片可跨 1~4 列。

```html
<!-- 默认 3 列仪表板 -->
<div class="d365-dashboard-container d365-dash-3col">
  <!-- 卡片自由排列，Grid 自动流式布局 -->
  <div class="d365-dashboard-stat-card d365-dash-span-1">...</div>
  <div class="d365-dashboard-card chart d365-dash-span-2">...</div>
</div>
```

| 规则 | 说明 |
|------|------|
| **默认列数** | 3 列（不写 class 时默认 `repeat(3, 1fr)`） |
| **2 列模式** | `.d365-dash-2col` → `repeat(2, 1fr)`，用于窄屏或简化仪表板 |
| **4 列模式** | `.d365-dash-4col` → `repeat(4, 1fr)`，用于宽屏数据密集仪表板 |
| **列宽** | 永远均分，`gap: 16px`。禁止手动设定列宽 |
| **卡片跨列** | `.d365-dash-span-1` ~ `.d365-dash-span-4`，超出列数时自动折行 |
| **卡片类型** | 图表卡片 `.d365-dashboard-card.chart`（`min-height: 200px`，图表类 `height: 340px`）+ 统计卡片 `.d365-dashboard-stat-card`（内容撑高） |

## 2. 统计卡片 (Stat Card)

KPI 数值卡片，用于展示累计客户数、总金额、新增数量等关键指标。

```html
<div class="d365-dashboard-stat-card d365-dash-span-1">
  <span class="d365-dashboard-stat-value">186</span>
  <span class="d365-dashboard-stat-label">累计客户数</span>
  <span class="d365-dashboard-stat-trend up">↑ 12% <span class="d365-dashboard-stat-caption">较上季度</span></span>
</div>
```

| 规则 | 说明 |
|------|------|
| 数值 | `.d365-dashboard-stat-value`：28px bold `#323130`，`line-height: 1.1` |
| 标签 | `.d365-dashboard-stat-label`：12px 灰色，全大写 `letter-spacing: 0.5px` |
| 趋势 | `.d365-dashboard-stat-trend`：13px bold，`.up` 绿色 `#107c41`，`.down` 红色 `#a80000` |
| 补充说明 | 趋势后面跟的"较上季度"这类补充说明写成 `.d365-dashboard-stat-caption`，**必须挂在趋势里**（它是趋势的补充，不是独立的第三行）；没有趋势就不写说明 |
| 卡片样式 | 白底 + 1px 浅灰边框 + 4px 圆角 + 阴影，padding `16px 20px`，hover 阴影加深 |
| 跨列 | 可跨 1~2 列。跨 2 列时可横向排列多个指标 |

## 3. 漏斗图 (Funnel Chart)

用于展示销售阶段转化漏斗，从顶部宽到底部窄逐层收拢。阶段名称以彩色图例形式显示在顶部，漏斗图形居中叠放，金额显示在每层右侧。

```html
<div class="d365-funnel-chart">
  <!-- 图例行 -->
  <div class="d365-funnel-legend">
    <span class="d365-funnel-legend-item">
      <span class="d365-funnel-legend-dot" style="background-color:#0078d4;"></span>初步洽谈
    </span>
    <!-- 更多图例项... -->
  </div>
  <!-- 阶段行：居中梯形 + 右侧数值 -->
  <div class="d365-funnel-stage-row">
    <div class="d365-funnel-stage" style="width:96%; background-color:#0078d4;"></div>
    <span class="d365-funnel-stage-value">¥52,000,000</span>
  </div>
  <!-- 逐层收窄: 78% → 60% → 44% → 28% -->
</div>
```

| 规则 | 说明 |
|------|------|
| 图例 | `.d365-funnel-legend`：flex row，`justify-content: center`，`gap: 16px`，`margin-bottom: 16px`，**`flex-wrap: nowrap` 强制单行** |
| 图例项 | `.d365-funnel-legend-item`：12px 灰色，左侧 `.d365-funnel-legend-dot` 为 10×10px 色块 `border-radius: 2px`，**`white-space: nowrap` 文本不折行** |
| 阶段行 | `.d365-funnel-stage-row`：flex row，`justify-content: center`，`position: relative` |
| 梯形条 | `.d365-funnel-stage`：38px 高，`clip-path: polygon(4% 0%, 96% 0%, 92% 100%, 8% 100%)` 倒梯形，**`margin-bottom: 4px` 阶段间距**，**不包含文字** |
| 数值 | `.d365-funnel-stage-value`：`position: absolute; right: 8px`，14px 黑色，`white-space: nowrap`。**仅显示金额**（如 `¥52,000,000`），不显示数量 |
| 宽度 | 逐层递减（如 96% → 78% → 60% → 44% → 28%），通过 inline style 设定 |
| 颜色 | 默认 5 色分段：蓝 `#0078d4` → 绿 `#107c41` → 金 `#c19c00` → 橙 `#d83b01` → 红 `#a80000`。详见下方色彩扩展规则 |
| Hover | `filter: brightness(1.1)` 提亮 |

### 阶段数量与色彩扩展规则

漏斗图不限制阶段数量，5~8 个阶段均常见。阶段越多，每层宽度递减幅度越小（避免底层过窄）。色彩按以下调色板从顶到底依次取用：

| 阶段数 | 宽度递减示例 | 色彩顺序 |
|--------|-------------|---------|
| 5 阶段 | 96% → 78% → 60% → 44% → 28% | 蓝 → 绿 → 金 → 橙 → 红 |
| 6 阶段 | 96% → 82% → 68% → 54% → 40% → 26% | 蓝 → 青 `#038387` → 绿 → 金 → 橙 → 红 |
| 7 阶段 | 96% → 84% → 72% → 60% → 48% → 36% → 24% | 蓝 → 青 → 绿 → 金 → 橙 → 深橙 `#c43b00` → 红 |
| 8 阶段 | 96% → 86% → 76% → 66% → 56% → 46% → 36% → 26% | 蓝 → 青 → 绿 → 金 → 橙 → 深橙 → 红 → 深红 `#8b0000` |

> [!NOTE]
> 宽度通过每层的 inline `style="width: X%"` 控制，图例 `.d365-funnel-legend` 和阶段 `.d365-funnel-stage` 按需增删 HTML 元素即可，CSS 无需改动。

## 4. 条形图 (Bar Chart)

水平条形图，用于区域分布、分类对比等场景。每行左侧标签 + 右侧填充条。

```html
<div class="d365-bar-chart">
  <div class="d365-bar-row">
    <div class="d365-bar-label">中国</div>
    <div class="d365-bar-wrapper">
      <div class="d365-bar" style="width: 100%; background-color:#0078d4;">¥156,000,000</div>
    </div>
  </div>
  <!-- 更多行... -->
</div>
```

| 规则 | 说明 |
|------|------|
| 标签 | `.d365-bar-label`：固定 44px 宽，12px 灰色，左对齐 |
| 轨道 | `.d365-bar-wrapper`：`flex-grow: 1`，22px 高，`#faf9f8` 浅灰底，`border-radius: 2px` |
| 填充条 | `.d365-bar`：白色文字 11px bold，`border-radius: 2px`，`transition: width 0.4s ease` |
| 颜色 | 通过 inline style `background-color` 设定，不需要预定义类 |

## 5. 堆叠柱状图 (Stacked Bar Chart)

垂直堆叠柱状图，用于展示按两个维度交叉分组的数据（如 12 个月 × 5 个区域）。每个柱代表一个 X 轴分组（月份），柱内不同颜色的段代表该分组下各子类的数值占比。

```html
<div class="d365-stacked-bar-chart">
  <!-- 图例 -->
  <div class="d365-stacked-bar-legend">
    <span class="d365-stacked-bar-legend-item">
      <span class="d365-stacked-bar-legend-dot" style="background-color:#0078d4;"></span>中国
    </span>
    <!-- 更多图例项... -->
  </div>
  <!-- 柱体区 -->
  <div class="d365-stacked-bar-body">
    <div class="d365-stacked-bar-group">
      <div class="d365-stacked-bar">
        <div class="d365-stacked-bar-segment" style="height:50px; background-color:#0078d4;"></div>
        <div class="d365-stacked-bar-segment" style="height:28px; background-color:#107c41;"></div>
        <!-- 更多段... -->
      </div>
      <span class="d365-stacked-bar-xaxis-label">1月</span>
    </div>
    <!-- 更多月份... -->
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 容器 | `.d365-stacked-bar-chart`：flex column，`height: 100%` 撑满卡片内容区 |
| 图例 | `.d365-stacked-bar-legend`：flex row，`justify-content: center`，`gap: 14px`，`nowrap` 强制单行 |
| 图例项 | `.d365-stacked-bar-legend-item`：11px 灰色，左侧 10×10px 色块，`white-space: nowrap` |
| 柱体区 | `.d365-stacked-bar-body`：flex row，`gap: 3px`，`align-items: flex-end` 底部对齐，`border-bottom: 1px solid` 基线，`min-height: 140px` |
| 柱组 | `.d365-stacked-bar-group`：`flex: 1` 均分宽度，flex column 柱+标签 |
| 柱身 | `.d365-stacked-bar`：`max-width: 32px`，`flex-direction: column-reverse` 段从底部向上堆叠，`border-radius: 2px 2px 0 0`，`overflow: hidden` |
| 段 | `.d365-stacked-bar-segment`：通过 inline `style="height: Npx"` 控制高度，颜色通过 `background-color` 设定。hover `opacity: 0.8` |
| Y 轴 | `.d365-stacked-bar-yaxis`：`flex-direction: column; justify-content: space-between` 纵向均匀分布，`width: 62px`，`padding-right: 8px`，`padding-bottom: 20px`（对齐柱体底部） |
| Y 轴标签 | `.d365-stacked-bar-yaxis-label`：**14px** 灰色，`white-space: nowrap`。从 ¥30M（顶）到 ¥6M（底）均匀排列 |
| X 轴 | `.d365-stacked-bar-xaxis`：flex row 与柱体等宽，`.d365-stacked-bar-xaxis-label` 10px 灰色居中 |
| 网格线 | `.d365-stacked-bar-body` 使用 `background-image: linear-gradient(to top, var(--d365-border-light) 1px, transparent 1px); background-size: 100% 25%` 生成 4 条水平网格线，与 Y 轴刻度对齐 |
| 数据标签 | `.d365-stacked-bar-segment::after { content: attr(title) }` 即时弹出，`transition: none` 零延迟。格式：`区域-¥金额`（如 `中国-¥10,800,000`）。黑底白字 12px bold，居中于色块上方 6px |
| 段数量 | 不限。每增加一个维度类别就多加一个 `.d365-stacked-bar-segment`，同时对应增加一个图例项 |
| 配色 | 系列颜色按调色板**依次**取用（蓝 `#0078d4` → 青 `#038387` → 绿 `#107c41` → 金 `#c19c00` → 橙 `#d83b01` → 深橙 `#c43b00` → 红 `#a80000` → 深红 `#8b0000`），第 N 个系列就用第 N 色——**不许跳色**（跳色会让图例色标与段色对不上，这是实测出过的错）。图例色块的 `background-color` 必须与同系列段色**逐项相等** |
| 柱数量 | 不限。X 轴分组（如 12 个月）每增加一组就多加一个 `.d365-stacked-bar-group` |
| 高度 | 段高度建议参考一个基准值，如 max 总额 = 200px，其余按比例换算。示例中 12 月峰值约 194px |

## 6. 饼图 (Pie Chart)

CSS `conic-gradient` 实现的纯 CSS 饼图，配合图例列表展示占比分布。

```html
<div class="d365-chart-pie-container">
  <div class="d365-mock-pie" style="background: conic-gradient(#0078d4 0% 25%, #038387 25% 75%, #107c41 75% 95%, #c19c00 95% 100%);"></div>
  <div class="d365-chart-legend">
    <div class="d365-legend-item">
      <div class="d365-legend-color" style="background-color: #0078d4;"></div>
      <span>S 级 (5)</span>
    </div>
    <!-- 更多图例项... -->
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 饼图 | `.d365-mock-pie`：120×120px 圆，`conic-gradient` 按百分比分段着色 |
| 色段 | 色段**写在盘子的行内 `background` 上**（`conic-gradient(#色 起% 止%, …)`），从 0% 起、**末段必须收在 100%**（留缺口会露出底色）；相邻两段首尾相接，不许有空隙 |
| 图例 | `.d365-chart-legend`：flex column，`gap: 6px`，12px 字号；每项文字写「名称 (条数)」，**弧长必须与条数成正比**（段的角度 = 该条数 ÷ 总数） |
| 色块 | `.d365-legend-color`：12×12px，`border-radius: 2px`，颜色与对应色段逐项一致 |
| 容器 | `.d365-chart-pie-container`：flex row，`justify-content: space-around`，居中 |
| 配色 | 色段与色块都从调色板依次取（见漏斗那节的色序表）；零值分类不画 |

## 7. 迷你表格 (Mini Table)

卡片内嵌的紧凑数据表格，用于 TOP N 排行、近期事件等列表。

```html
<table class="d365-dashboard-mini-table" data-entity="opportunities"
       data-form="view-opportunity-detail"
       data-cells="name=0,estimatedvalue=1,winrate=2">
  <thead>
    <tr><th>商机名称</th><th class="text-right">金额</th><th class="text-right">赢率</th></tr>
  </thead>
  <tbody>
    <tr>
      <td class="d365-link-cell">仙乐健康-益生菌CDMO一期</td>
      <td class="text-right">¥52,000,000</td>
      <td class="text-right">80%</td>
    </tr>
  </tbody>
</table>
```

| 规则 | 说明 |
|------|------|
| 表头 | `th`：14px bold，`height: 38px`，`padding: 0 8px`，底部 1px 实线 `#edebe9`。hover 显示深蓝内边框 `inset 0 0 0 2px`。对齐网格表格表头 |
| 数据行 | `td`：14px，`height: 38px`，`padding: 0 8px`，底部 1px 分割线，末行无分割线。`overflow: hidden; text-overflow: ellipsis; white-space: nowrap` 文本截断 |
| 行悬浮 | `tr:hover`：浅灰底 `#f3f2f1`（与网格表格一致） |
| 单元格悬浮 | `td:hover`：深灰底 `#c8c6c4` + `border-radius: 2px`（双层聚焦层次，与网格表格一致） |
| 表格布局 | `table-layout: fixed`，不得换行 |
| 列宽拖拽 | 表头支持 `makeTableResizable()` 拖拽调整列宽（已纳入初始化选择器） |
| 对齐 | `.text-right` 右对齐，`.text-secondary` 灰色 |
| 蓝链 | 首列是蓝链就用 `.d365-link-cell`（**不许**用行内 `style` 手涂蓝 + `cursor:pointer`——那样有蓝链的样子没有蓝链的样式契约） |
| 下钻三属性 | `data-entity`（数据来自哪个实体）、`data-form`（点开哪个明细视图）、`data-cells`（`字段名=列号`，逗号分隔，列号从 0 起——迷你表格没有复选框列）。**三者要么齐、要么全不写**：写了 `data-form` 首列就必须是 `.d365-link-cell`（蓝链必须点得动），不写就不许有蓝链；`data-cells` 的项数必须与列数相等 |
| 行载荷 | 要能点开的行还得带 `data-record`（本行记录的非空字段、显示文本的 JSON，渲染器写）：运行期照表单的 `data-field` 锚点回填，记录里没有的字段填成空。**只写 `data-cells` 的行只有列里的字段会换**，表单其余字段留着构建期示例值（详见 `./grid.md` 输出要求） |

## 断言入口

> [!TIP]
> 走渲染器（配置顶层 `dashboards`）时本节不必逐条自查——卡片多一个像素字面值都不该有，
> 宽度 / 堆叠高度 / 饼图角度全由渲染器按数据算。跑：
>
> ```powershell
> python -I -X utf8 validate.py <产物.html> --config <项目配置.json> --only dashboard
> ```
>
> 它查：容器列类齐全、每张卡的必需元素（统计卡的值与名、图表卡的标题与内容区）、
> 饼图各段首尾相接且收在 100%、**弧长与图例「名称 (条数)」成正比**、堆叠柱
> **第 N 系列取调色板第 N 色**且图例色块逐项相等、迷你表格的 `data-*` 三属性齐或不齐、
> 图表里的行内样式只允许上面这张白名单里的形状。运行期（含迷你表格首列点得开）在
> `examples/客户关系/probe.js` 的仪表板八条里。

## 输出要求

- 仪表板容器必须设置 `padding: 0 0 12px 0`，保证卡片与命令栏卡片垂直对齐（详见 `./layout/skeleton.md` §二）。
- 图表数据必须来自对应实体的字段表（跨实体图表引用详见 `./metadata/field-table.md`）。
