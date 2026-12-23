# 字段控件：Caret / 输入框族 / Lookup / OptionSet / Toggle / MultiSelect / DatePicker / 字段状态

对应原规范 §四（字段控件部分）。在填充 Section 内部的字段时，Agent 必须直接使用以下经过样式库标准化的 HTML 代码片段，不得自行拼接样式。

## 用途

- 定义全部字段类型控件的标准 HTML 片段与 JS 交互模板（**必须逐字复制**）。
- 定义字段属性状态（必填/只读/隐藏）与标签描述规范。

## 全局折角箭头（Caret）统一规范

所有场景必须使用以下三类统一折角箭头，**绝对禁止**使用其他尺寸或非标折角。全部 caret 共用 `stroke-width: 1px`、颜色 `#616161`，viewBox 与 CSS 尺寸成比例（宽高比 2:1）。

| CSS 类 | SVG 尺寸 | viewBox | 使用场景 |
|--------|---------|---------|---------|
| `.d365-caret-16` | 16×16 | `0 0 16 8` | 侧边栏、列表视图标题 |
| `.d365-caret-12` | 12×12 | `0 0 12 6` | 列表列头、区域选择器 |
| `.d365-caret-8`  | 8×8   | `0 0 8 4`  | 紧凑场景 |

* **向下折角（Down v）**：`<polyline points="0 0 [m] [h] [2m] 0"></polyline>`（16: `8 8 16`, 12: `6 6 12`, 8: `4 4 8`）
  * 侧边栏写法：`<svg class="d365-icon d365-caret-16" viewBox="0 0 16 8"><polyline points="0 0 8 8 16 0"></polyline></svg>`
  * 列表列头写法：`<svg class="d365-icon d365-caret-12" viewBox="0 0 12 6"><polyline points="0 0 6 6 12 0"></polyline></svg>`

* **向上折角（Up ^）**：`<polyline points="0 [h] [m] 0 [2m] [h]"></polyline>`（16: `0 8 8 0 16 8`, 12: `0 6 6 0 12 6`, 8: `0 4 4 0 8 4`）
  * 区域选择器向上箭头：`<svg class="d365-icon d365-caret-12" viewBox="0 0 12 6"><polyline points="0 6 6 0 12 6"></polyline></svg>`

## 1. 文本与数字输入框 (Text & Numeric Inputs)

本节涵盖所有基于 `<input>` / `<textarea>` 的字段类型。**重要原则**：货币、整数、小数等数值类字段由于浏览器原生 `type="number"` 不支持千分号显示，统一采用 `type="text"` + `inputmode` 属性 + JS 千分位格式化的策略。

### 1.1 单行文本 (Single Line Text)

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="中文标签">字段中文标签</span>
    <span class="d365-field-required">*</span>
  </div>
  <div class="d365-field-control">
    <input type="text" class="d365-input" placeholder="输入内容...">
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 通用样式 | 32px 高，灰底无边框 (`#f3f2f1`)，14px 字，2px 圆角 |
| 溢出处理 | `text-overflow: ellipsis` 超出截断 |
| 只读态 | `class="d365-input locked"` + `readonly`，背景保持灰色 |
| 必填指示器 | `.d365-field-required` 红色星号，靠 label-container 右边缘 |

### 1.2 多行文本 (Memo / Multiline Text)

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="备注">备注</span>
  </div>
  <div class="d365-field-control">
    <textarea class="d365-input-textarea" placeholder="输入备注信息...">多行文本默认值...</textarea>
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 最小高度 | `min-height: 56px`（约 2 行），用户可拖拽右下角 resize 扩展 |
| 内边距 | `padding: 6px 8px` |
| 字号行高 | `font-size: 14px`，`line-height: 1.5` |
| 聚焦动画 | 底部蓝色底线 0%→100% 展开，与 `.d365-input` 一致 |
| 只读态 | 同样使用 `class="d365-input-textarea locked"` + `readonly`（如需要） |
| 列表视图 | 列表中不显示全文，截断为缩略文本 + `...` |

### 1.3 整数 (Integer / Whole Number)

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="员工人数">员工人数</span>
  </div>
  <div class="d365-field-control">
    <input type="text" inputmode="numeric" class="d365-input d365-input-integer" value="3,200" placeholder="0" data-decimals="0">
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| `inputmode` | `numeric`（移动端弹出数字键盘） |
| CSS 类 | `.d365-input-integer` 额外提供 `text-align: right` 右对齐 |
| 千分位 | 初始 value 必须带千分号；**编辑中也保持标准格式**（实时归位，聚焦不去逗号——见 §1.7） |
| 精度 | `data-decimals="0"`（整数恒 0）：失焦按 0 位小数收笔 |
| 输入 | 只收数字；小数点与字母同级（`12.5` → `125`）；允许最前面一个负号 |
| 步进 | 无 `step` 属性（非 number 类型不适用） |

### 1.4 小数 (Decimal / Float)

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="折扣率">折扣率</span>
  </div>
  <div class="d365-field-control">
    <input type="text" inputmode="decimal" class="d365-input d365-input-decimal" value="0.0500" placeholder="0.0000" data-decimals="4">
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| `inputmode` | `decimal`（移动端弹出带小数点的数字键盘） |
| CSS 类 | `.d365-input-decimal` 提供 `text-align: right` 右对齐 |
| 精度控制 | 通过 `data-decimals` 属性指定小数位数（取值 = 字段表 precision）：失焦补齐；**编辑中小数位不补、也不许超**——第 p+1 位直接卡住（见 §1.7） |
| 千分位 | 整数部分同样带千分号（如 `12,345.67`），编辑中也实时归位，聚焦不去逗号 |
| 输入 | 只收数字、一个小数点、最前面一个负号；小数位最多 `data-decimals` 位 |
| 存储精度 | 同一字段在列表视图与表单窗体的 precision 必须一致 |

### 1.5 百分比 (Percentage)

百分比字段的语义通过**字段标签**表达（如 `预期年毛利率 (%)`），输入框中仅存储和显示数值，**不拼接 `%` 字符**。

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="预期年毛利率">预期年毛利率 (%)</span>
  </div>
  <div class="d365-field-control">
    <input type="text" inputmode="decimal" class="d365-input d365-input-decimal"
           value="22.00" placeholder="0.00" data-decimals="2">
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 标签命名 | 字段标签尾部带 `(%)` 表明百分比语义，如 `预期年毛利率 (%)` |
| 存储值 | 字段存 22 则输入框显示 22.00，不在值后拼接 `%` |
| 列表对齐 | 右对齐（同其他数值类型） |
| 输入类型 | `type="text"` + `.d365-input-decimal` + `data-decimals`（与 §1.4 小数同一条路）。**不用 `type="number"`**：它会把带千分位的字面值整条丢掉（控件空白），百分比字段的数字照样上千分位 |

### 1.6 货币 (Currency / Money)

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="金额">金额 (元)</span>
  </div>
  <div class="d365-field-control">
    <div class="d365-input-currency">
      <span class="d365-currency-prefix">¥</span>
      <input type="text" inputmode="decimal" class="d365-input" value="5,000,000.00" placeholder="0.00" data-decimals="2">
    </div>
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 容器 | `.d365-input-currency`：flex 布局，灰底 + 蓝色聚焦底线动画 |
| 前缀 | `.d365-currency-prefix`：`¥` 固定文字，`flex-shrink: 0`，`padding-left: 8px` |
| Input | `background: transparent` 继承外层灰底，`text-align: right` 右对齐 |
| 千分位 | 初始 value 必须带千分号（如 `5,000,000.00`），编辑中也实时归位 |
| 精度 | `data-decimals`（取值 = 字段表 precision，通常是 2）：失焦补齐；编辑中小数位最多 p 位，超出直接卡住 |
| 输入 | 只收数字、一个小数点、最前面一个负号，小数位不超过 `data-decimals`；**`¥` 不进 value**（由前缀元素承担） |
| 只读态 | `class="d365-input locked"` + `readonly`，聚焦时蓝色底线不展开 |

### 1.7 数值输入的编辑契约

货币 / 整数 / 小数三类控件的输入框**统一带 `data-decimals`**（小数位数，取自字段表 precision；整数恒 0）。构建期写进去的 value 必须是**标准文本**：千分位 + 恰好 `data-decimals` 位小数（如 `2,999.00`）。

运行期只管两件事，且都只改 value 字符串、不动 DOM：

| 时机 | 行为 |
|------|------|
| 编辑中（`input`） | 只留数字、至多一个小数点、至多一个**前导**负号（字母、空格、粘贴进来的 `¥` 与千分号一律丢）；整数部分**实时**补千分位。小数位**不补、也不许超**：第 p+1 位小数的击键**不落**（粘贴同样截到 p 位，不四舍五入），光标原地不动——不补是因为补了用户就删不掉小数（退格删一位、当场补回一位） |
| 收笔（`focusout` / 回车） | 按 `data-decimals` 补齐精度 + 千分位；空值仍是空值；只剩一个负号按空处理（不留 `-`）。四舍五入只对**非击键来源**的值生效（逃生舱 `raw` 里写死的超精度值，如 `1.239` → `1.24`）：击键根本进不了超精度位 |

- **整数**眼里小数点与字母同级：`12.5` → `125`（整数收小数点没有意义）；小数 / 货币即使精度为 0 也照收小数点，但那是个未完成的击键——后面一个数字都落不进来（编辑中的 `24.` 收笔成 `24`）。
- **货币符号不在 value 里**：`¥` 是输入框**左侧**独立的 `.d365-currency-prefix` 元素。
- 过滤与舍入**全程走字符串、不经过 `parseFloat`**：超长数字不掉精度，四舍五入也不撞二进制表示（`1.005` → `1.00` 那类经典错位）。

> [!IMPORTANT]
> **唯一实现**是渲染器里的 `render/runtime.js`「数值输入」段（随产物内联；`data-decimals` 由 `render/controls.py` 写出）。手写原型直接照抄该段，别另写一套 `blur` 格式化——多一份实现就多一处口径漂移。
> 手写模板 `examples/d365_prototype_template.html` 里的旧实现（`formatNumericValue` / `initNumericInput`：focus 去逗号、不拦非法字符）**尚未跟这一版标准**，照它抄得到的是旧行为；口径以本节为准。

> [!IMPORTANT]
> 任何读取这些字段值的 JS 逻辑（如防呆校验、联动计算）必须在 `parseFloat()` 前先 `.replace(/,/g, '')` 去掉千分号逗号，否则解析结果错误。示例：
> ```javascript
> const revenue = parseFloat(revenueInput.value.replace(/,/g, '')) || 0;
> ```

## 下拉面板的落点与高度（查找 / 单选 / 多选 / 日期 共用）

四个下拉组件（`.d365-lookup-dropdown` / `.d365-optionset-dropdown` / `.d365-multiselect-dropdown` / `.d365-datepicker-dropdown`）都是**绝对定位**的面板：面板每往下探一像素，外层滚动容器的可滚动区域就长一像素。底部字段一展开，Tab 内容区就往下扩、右侧冒滚动条、页面跳一下——根因就在这里，不是「Tab 没设高度」。五条硬规则：

| 规则 | 怎么实现 | 治什么 |
|------|----------|--------|
| **最高 250px**，超出就滚 | CSS `max-height: 250px` 四个类共用一条规则；**滚的是面板里的那一区内容**，不是整个面板——查找 / 日期 / 多选的面板是「固定件 + 内容区」（各自节里详述），只有没有固定件的单选项集面板 `.d365-optionset-dropdown` 是自己滚（`overflow-y: auto`） | 长列表把内容推下去 |
| **下方放不下就翻到输入框上方** | 运行期 `placeDropdown()` 逐次量算：控件下方到容器底的空间 < 面板需要的高度，且**上方比下方宽裕** → 加 `.drop-up`（CSS 只把 `top: 100%` 改成 `bottom: calc(100% + 4px)`） | 「Tab 底部字段一开下拉，Tab 就往下长」 |
| **落点那一侧放不下就压矮** | 行内把该面板的 `max-height` 压到「那一侧的余量 − 间距」，多出来的靠**面板中间那一区**内滚动——**往下开时同样适用**，不只是翻上去的时候 | 面板探出容器：往下探撑高内容区（要下滚才看得全）、往上探**被裁掉且滚不回来**（可滚动区域只从内容起点往下算） |
| **压矮有保底：内容区至少能选** | 保底值 = `DROPDOWN_MIN_H(80) + 固定件高`，固定件高在**展开那一刻量**（`面板 clientHeight − 内容区 clientHeight`，含表头表尾的 padding 与分割线） | 只按 80px 保底的话，表头+表尾（实测 22+26=48px）会把内容区挤到只剩 30 来像素——一条 item 都看不全，等于这个下拉废了 |
| **整块落在容器里** | 上面几条合起来的不变量：余量够（≥ 保底值）时，展开后的面板矩形必须完全落在容器的框内 | 用户 2026-10-16 报的「成车出厂价·销售组织」就是这个越界：下方 324 放不下 345、上方也不比下方宽裕 → 往下探出 23px |

- 量算的「容器」是面板**最近的可滚动祖先**（表单里就是 `.d365-form-body`），不是视口——面板只需要待在用户看得见的滚动区域内。
- **容器短到连保底值都放不下时，宁可让面板探出容器底边**（实测：容器 170px、面板 154px，探出 72px），也不把内容区压到 80px 以下。两害相权：探出容器只是「要滚动才看得全」，内容区被挤没则是「当场选不了」。这条是「整块落在容器里」的**例外**，只在保底值兜不住时发生。
- **翻不翻由运行期决定，CSS 只认 `.drop-up` 这一个类**。别用纯 CSS 的 `:has()` / 媒体查询去猜空间——空间取决于滚动位置和内容长度，只有展开那一刻量一次才准。
- 四个组件的展开走同一个函数 `toggleDropdown()`（`render/runtime.js`），落点就在这一处量；面板初始状态一律不带 `.drop-up`，也不预置行内 `max-height`（写死就再也翻不回来了）。
- 手写模板路径（`examples/d365_prototype_template.html`）**只跟了样式那一半**：250px 封顶 / 固定件与内容区的滚动分工 / 滚动条位预留由共享样式库覆盖；**落点与压矮那半没跟**（模板的四个下拉各有一份手抄的开关逻辑，没有统一落点可挂）——手写原型遇到贴底下拉仍会撑高 Tab。

## 2. 查找字段 (Lookup)

查找字段（Lookup）是 Dynamics 365 中最复杂的字段类型之一。它呈现为一个**蓝色链接式输入框**，右侧带**放大镜搜索按钮**，点击后弹出查找面板供用户搜索并选择关联实体记录。

### 组件解剖

```
.d365-control-lookup (position: relative; flex row)
  ├── input.d365-input (蓝色链接色, readonly, 右侧留 28px 给按钮)
  ├── .d365-lookup-btn (absolute, right: 8px, 放大镜图标)
  │     └── SVG (12×12px 搜索图标)
  └── .d365-lookup-dropdown (absolute, top: 100%, 弹窗面板; flex column, 展开时 overflow: hidden)
        ├── .d365-lookup-dropdown-header (固定件, flex: 0 0 auto; 灰底, 实体名)
        ├── .d365-lookup-dropdown-list (唯一的滚动区; flex: 1 1 auto; min-height: 0; overflow-y: auto)
        │     ├── .d365-lookup-item (可选记录行)
        │     │     ├── .d365-lookup-item-icon (文件夹图标, 16×16px, 黑色, flex-start)
        │     │     ├── .d365-lookup-item-text (flex column)
        │     │     │     ├── .d365-lookup-item-title (14px, 主名称)
        │     │     │     └── .d365-lookup-item-details (flex column)
        │     │     │           ├── .d365-lookup-item-detail (12px, #605e5c, 默认可见)
        │     │     │           ├── .d365-lookup-item-detail (nth-child(2), 默认可见)
        │     │     │           ├── .d365-lookup-item-detail (nth-child(3), 折叠隐藏)
        │     │     │           └── .d365-lookup-item-detail (nth-child(4), 折叠隐藏)
        │     │     └── .d365-lookup-expand-caret (16×16px, 向下 caret, 右侧垂直居中)
        │     ├── .d365-lookup-item ...
        │     └── .d365-lookup-item[data-value="clear"] (清除值行, × 图标)
        │           ├── .d365-lookup-item-icon (× SVG)
        │           └── "清除值"
        └── .d365-lookup-dropdown-footer (固定件, flex: 0 0 auto; 顶部 1px 分割线)
              └── button.d365-lookup-new-btn (+ 新建{实体名})
```

**三段各一层，顺序固定：header / list / footer**。`header` 和 `footer` 不参与滚动区，滚动条只出现在 `list` 上——把 item 直接挂在面板下（旧结构）会让表头表尾跟着 item 一起滚走。构建期 `validate.py` 会拦「三段不齐」和「item 不在 list 里」两种写法。

### HTML 模板

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="关联母公司">关联母公司</span>
  </div>
  <div class="d365-field-control">
    <div class="d365-control-lookup">
      <input type="text" class="d365-input" id="field-parent" value="仙乐健康集团" placeholder="选择记录..." readonly>
      <span class="d365-lookup-btn" id="lookup-btn-parent">
        <svg class="d365-icon" viewBox="0 0 24 24"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>
      </span>
      <div class="d365-lookup-dropdown" id="lookup-dropdown-parent">
        <div class="d365-lookup-dropdown-header">客户</div>
        <div class="d365-lookup-dropdown-list">
          <div class="d365-lookup-item" data-value="仙乐健康集团">
            <span class="d365-lookup-item-icon">
              <svg class="d365-icon" viewBox="0 0 24 24"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path></svg>
            </span>
            <div class="d365-lookup-item-text">
              <span class="d365-lookup-item-title">仙乐健康集团 (母公司)</span>
              <div class="d365-lookup-item-details">
                <span class="d365-lookup-item-detail">S级</span>
                <span class="d365-lookup-item-detail">中国</span>
                <span class="d365-lookup-item-detail">企业</span>
                <span class="d365-lookup-item-detail">活动</span>
              </div>
            </div>
            <svg class="d365-icon d365-lookup-expand-caret" viewBox="0 0 24 24"><polyline points="4 8.5 12 16.5 20 8.5"></polyline></svg>
          </div>
          <!-- 其余候选行、以及 data-value="clear" 的清除值行，都放进这个 list 里 -->
        </div>
        <div class="d365-lookup-dropdown-footer">
          <button class="d365-lookup-new-btn">+ 新建客户</button>
        </div>
      </div>
    </div>
  </div>
</div>
```

### 规则总表

| # | 规则 | 说明 |
|---|------|------|
| 1 | **容器** | `.d365-control-lookup`，`position: relative; display: flex; align-items: center; width: 100%` |
| 2 | **输入框外观** | `.d365-control-lookup .d365-input`：蓝色链接色 (`var(--d365-text-link)`, `#0078d4`)，`font-weight: 400`，`padding-right: 28px` 为放大镜按钮留空间 |
| 3 | **输入框只读** | Lookup 输入框必须设 `readonly` 属性——用户不能手动输入文本，只能通过查找面板选择 |
| 4 | **放大镜按钮** | `.d365-lookup-btn`，绝对定位 `right: 8px`，12×12px 搜索图标；hover 变蓝色 |
| 5 | **聚焦动画** | 输入框点击/聚焦时触发同样的蓝色底线动画（底部 2px 蓝色 border，由中心向两侧展开） |
| 6 | **下拉面板** | `.d365-lookup-dropdown`，绝对定位 `top: 100%; left: 0; width: 100%`，白底、`border: 1px solid #d2d0ce`、`box-shadow`、`border-radius: 2px`、`z-index: 10`、默认 `display: none`。**最高 250px、下方放不下翻到输入框上方**（落点那一侧放不下就压矮）——见前文「下拉面板的落点与高度」。展开时是 **flex column + `overflow: hidden` 三段纵向排列**（不是 `display: block`）：面板自己**不滚**，只把行内 `max-height` 的余量交给中间那一区吸收 |
| 7 | **下拉 header** | `.d365-lookup-dropdown-header`，灰底 (`#f3f2f1`)，`padding: 6px 12px`，`font-size: 14px; font-weight: 600`，底部 `1px solid` 分割线。显示查找目标实体的中文名（如"客户"）。**固定件**：`flex: 0 0 auto`，item 再多再长也跟着面板顶端不动 |
| 7b | **滚动区** | `.d365-lookup-dropdown-list`：**面板里唯一的滚动容器**（`flex: 1 1 auto; min-height: 0; overflow-y: auto; overflow-x: hidden`）。所有 `.d365-lookup-item`（含 `data-value="clear"` 的清除值行）都直接挂在这一层下，`min-height: 0` 不能省——flex 项默认 `min-height: auto`，省了它这一区就会被内容撑开、面板整个溢出而不是自己滚 |
| 8 | **下拉选项行** | `.d365-lookup-item`，`padding: 8px 12px`，flex 行，`gap: 8px`；hover 显示 `#f3f2f1` 灰底。每行包含图标 + `.d365-lookup-item-text`（flex column）：主名称 `.d365-lookup-item-title`（14px 黑色）+ `.d365-lookup-item-details` 容器内含多条 `.d365-lookup-item-detail`（12px `#605e5c`），均支持文本截断。**每个候选行必备三件**：图标 + `.d365-lookup-item-text`（`.d365-lookup-item-title` **和** `.d365-lookup-item-details` 明细行）+ caret，只有标题的"光板 item"不合格 |
| 9 | **选项图标** | `.d365-lookup-item-icon`：16×16px 文件夹 SVG 图标，颜色黑色，`align-items: flex-start; padding-top: 1px` 与 title 行顶对齐 |
| 10 | **明细字段容器** | `.d365-lookup-item-details` 为 flex column，每条 `.d365-lookup-item-detail` 独占一行，**仅显示字段值，不显示字段名称**（字段名称由查找视图列头统一管理）。默认折叠态：仅前 2 行 detail 可见（`nth-child(n+3) { display: none }`）；展开态 `.d365-lookup-item.expanded` 所有行可见 |
| 11 | **展开/折叠 caret** | `.d365-lookup-expand-caret` 为 16×16px 向下折角箭头（`polyline points="4 8.5 12 16.5 20 8.5"`），颜色 `#616161`，`align-self: center` 垂直居中，`border-radius: 2px`。hover 显示 `#e1dfdd` 底纹。展开态 `.expanded` 时 `rotate(180deg)` 向上旋转。**有明细行就必须有 caret，逐个 item 都有**——同一原型内所有查找下拉的行结构必须一致 |
| 12 | **item 选中** | 点击 `.d365-lookup-item` 任意位置（标题、明细、图标）→ 直接回填到 input 并关闭下拉，无需先展开。无论折叠/展开态均可选中 |
| 13 | **caret 独立交互** | 点击 caret → `e.stopPropagation()` 阻止选中，仅 toggle `.expanded` 类（展开/折叠明细），不影响 input 值 |
| 14 | **下拉 footer** | `.d365-lookup-dropdown-footer`，顶部 `1px solid` 分割线，`padding: 6px 12px`。内含 `.d365-lookup-new-btn`：28px 高，蓝色文字 12px，靠左放置，hover 显示 `#f3f2f1` 底纹。按钮文本格式 `+ 新建{实体名}`（如"+ 新建客户"）。**固定件**：`flex: 0 0 auto`，滚 item 时"新建"按钮始终在面板底部露出 |
| 15 | **外部点击关闭** | `document` 全局 click 事件关闭所有 `.d365-lookup-dropdown`，同时折叠所有 item（移除 `.expanded`） |
| 16 | **input 点击弹出** | 点击 Lookup 输入框弹出下拉面板（展开用切换 `.show` 类，样式里就是 `display: flex`；**不是 `display: block`**，块级会让面板自己滚、表头表尾跟着跑）；`e.stopPropagation()` 阻止冒泡 |
| 17 | **按钮 toggle** | 点击放大镜按钮 toggle 下拉显示/隐藏，与 input 点击行为不同——按钮是开关，input 是只开不关 |
| 18 | **蓝色链接导航（实机行为占位）** | 在真实 D365 中，点击已填充的 Lookup 蓝色链接文本可**跳转至关联实体的表单**。原型中通过 `input` 的 `onclick` 或外层链接处理，可暂以 alert 模拟 |

> [!IMPORTANT]
> **明细字段取自被关联实体字段表，同一原型所有查找下拉结构必须一致。** 每个候选行的明细行内容必须能在被关联实体的字段表中找到来源；一个原型里出现多处查找下拉时（如"经销商""关联母公司""客户"），它们的行结构（图标 + title + details 明细行 + caret）必须完全一致，不得出现有的行有明细、有的行只有标题的"光板 item"。实测事故：「潜在客户·经销商」与「客户·关联母公司」两个查找下拉长得不一样（后者合规），逐行核对见自检清单第 5 项。

### JS 交互规范（必须逐行复制）

> [!CAUTION]
> **查找字段的 JS 交互是高频遗漏项。** Agent 常常写出 input + 按钮的 HTML 壳，但遗漏下拉面板 DOM 和全部 JS 交互。以下模板必须完整复制。

```javascript
document.querySelectorAll('.d365-control-lookup').forEach(function(container) {
  var input = container.querySelector('.d365-input');
  var btn = container.querySelector('.d365-lookup-btn');
  var dropdown = container.querySelector('.d365-lookup-dropdown');
  if (!input || !btn || !dropdown) return;

  // Input click → open dropdown
  input.addEventListener('click', function(e) {
    e.stopPropagation();
    dropdown.style.display = 'block';
  });

  // Button click → toggle dropdown
  btn.addEventListener('click', function(e) {
    e.stopPropagation();
    var isVisible = dropdown.style.display === 'block';
    dropdown.style.display = isVisible ? 'none' : 'block';
  });

  // Item caret → toggle expand (without selecting)
  dropdown.querySelectorAll('.d365-lookup-expand-caret').forEach(function(caret) {
    caret.addEventListener('click', function(e) {
      e.stopPropagation();
      this.closest('.d365-lookup-item').classList.toggle('expanded');
    });
  });

  // Item body → select value and close
  dropdown.querySelectorAll('.d365-lookup-item').forEach(function(item) {
    item.addEventListener('click', function(e) {
      e.stopPropagation();
      input.value = this.getAttribute('data-value');
      dropdown.style.display = 'none';
    });
  });

  // Footer "新建" button
  var newBtn = dropdown.querySelector('.d365-lookup-new-btn');
  if (newBtn) {
    newBtn.addEventListener('click', function(e) {
      e.stopPropagation();
      alert('即将打开新建表单...');
      dropdown.style.display = 'none';
    });
  }
});

// Global: close all lookup dropdowns on outside click
document.addEventListener('click', function() {
  document.querySelectorAll('.d365-lookup-dropdown').forEach(function(d) {
    d.style.display = 'none';
  });
});
```

### Lookup Agent 自检清单

| # | 检查项 | ✅/❌ |
|---|--------|-------|
| 1 | `.d365-control-lookup` 内是否包含 `input.d365-input[readonly]`（非 `<span>`）？ | |
| 2 | 是否有 `.d365-lookup-btn` 包裹搜索 SVG？ | |
| 3 | 是否有完整的 `.d365-lookup-dropdown` 面板（header + items + footer）？ | |
| 4 | 每个 `.d365-lookup-item` 是否设置了 `data-value` 属性用于回填？ | |
| 5 | **每个** `.d365-lookup-item` 是否都有明细字段（`.d365-lookup-item-details` 内至少一条 `.d365-lookup-item-detail`）**和** `.d365-lookup-expand-caret` 折角箭头？只有标题的"光板 item"一律不合格 | |
| 6 | JS 是否绑定了 input 点击 → 弹出、按钮点击 → toggle、item 点击 → 选中回填并关闭？ | |
| 7 | JS 是否绑定了 caret 独立点击 → toggle `.expanded`（不触发选中）？ | |
| 8 | JS 是否绑定了全局 click 关闭所有下拉？ | |

### 与列表视图中 Lookup 列的关系

在列表视图中，Lookup 类型字段的列渲染为**蓝色链接**（`.d365-link-cell`），点击跳转至关联实体。这与表单中的 Lookup 输入框是**同一字段的两种视图表达**：

| 视图 | 渲染 | 交互 |
|------|------|------|
| 列表 (Grid) | `<td class="d365-link-cell">` 蓝色链接文本 | 单击 → 跳转关联实体 |
| 表单 (Form) | `.d365-control-lookup` 蓝色只读 input + 搜索按钮 | 点击输入/按钮 → 弹出查找面板 → 选择记录回填 |

## 3. 单选下拉框 (Option Set)

选项集使用自定义下拉组件，**不再使用原生 `<select>`**。组件由输入区 `.d365-optionset-input` 和弹出面板 `.d365-optionset-dropdown` 组成。

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="归属地域">归属地域</span>
    <span class="d365-field-required">*</span>
  </div>
  <div class="d365-field-control">
    <div class="d365-control-optionset" id="optionset-{fieldname}">
      <div class="d365-optionset-input" tabindex="0">
        <span class="d365-optionset-value">默认选中文本</span>
        <svg class="d365-icon d365-optionset-caret" viewBox="0 0 24 24"><polyline points="4 8.5 12 16.5 20 8.5"></polyline></svg>
      </div>
      <div class="d365-optionset-dropdown">
        <div class="d365-optionset-option selected" data-value="val1">
          <span class="d365-optionset-check-icon"><svg class="d365-icon" viewBox="0 0 16 16"><polyline points="13.5 4.5 6 12 2.5 8.5"></polyline></svg></span>
          <span>选项A</span>
        </div>
        <div class="d365-optionset-option" data-value="val2">
          <span class="d365-optionset-check-icon"><svg class="d365-icon" viewBox="0 0 16 16"><polyline points="13.5 4.5 6 12 2.5 8.5"></polyline></svg></span>
          <span>选项B</span>
        </div>
      </div>
    </div>
  </div>
</div>
```

**关键规则：**
- `.d365-optionset-input`：灰底 (`#f3f2f1`) 无边框，高度 `32px`，字号 `14px`，右侧 120° 折角箭头
- `.d365-optionset-dropdown`：白色卡片，`border-radius: 4px`，`box-shadow: 0 0 3px rgba(0,0,0,0.15)`，弹出后浮于输入框上方（最高 250px、下方放不下翻到上方、放不下就压矮——见「下拉面板的落点与高度」）
- `.d365-optionset-option`：行高 `36px`，悬浮灰底 `#f3f2f1`，选中项左侧显示黑色勾号
- **JS 初始化**：调用 `initOptionsetDropdown(containerId)` 绑定点击展开、选项回填、外部点击关闭行为
- 每个 `.d365-control-optionset` 容器必须带唯一 `id`

## 4. 两个选项 (Two Options / Toggle)

两个选项字段使用滑块开关 `.d365-control-toggle`，由轨道 `.d365-control-toggle-track`、圆球 `.d365-control-toggle-thumb` 和文字标签 `.d365-control-toggle-label` 组成。初始态通过 `.on` 类控制。

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="VIP客户">VIP 客户</span>
  </div>
  <div class="d365-field-control">
    <div class="d365-control-toggle on" id="toggle-vip" onclick="this.classList.toggle('on')">
      <div class="d365-control-toggle-track">
        <div class="d365-control-toggle-thumb"></div>
      </div>
      <span class="d365-control-toggle-label">是</span>
    </div>
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 轨道 | 40×20px，圆角 10px，`#c8c6c4` 灰色；`.on` 态变为蓝色 |
| 圆球 | 16×16px 白色圆，默认 `left: 2px`；`.on` 态 `left: 22px`，`transition: 0.15s` |
| 标签 | 14px，JS 同步切换"是"/"否"文本 |
| 交互 | `onclick="this.classList.toggle('on')"` 切换状态；JS 监听更新标签文字 |

## 5. 多选选项集 (MultiSelect Option Set)

多选选项集由输入区 `.d365-multiselect-input`（展示已选 tag）和下拉面板 `.d365-multiselect-dropdown`（选项列表 + 全选按钮）组成。结构类比 Option Set，但选项可多选。

```html
<div class="d365-control-multiselect" id="multiselect-service">
  <div class="d365-multiselect-input" tabindex="0">
    <div class="d365-multiselect-tags">
      <div class="d365-multiselect-tag" data-value="audit">
        <span>核价审计</span>
        <button class="d365-multiselect-tag-remove" title="移除">
          <svg class="d365-icon" viewBox="0 0 12 12"><line x1="1" y1="1" x2="11" y2="11"></line><line x1="11" y1="1" x2="1" y2="11"></line></svg>
        </button>
      </div>
    </div>
    <svg class="d365-icon d365-multiselect-caret" viewBox="0 0 24 24"><polyline points="4 8.5 12 16.5 20 8.5"></polyline></svg>
  </div>
  <div class="d365-multiselect-dropdown">
    <div class="d365-multiselect-select-all">全选</div>
    <div class="d365-multiselect-dropdown-list">
      <div class="d365-multiselect-option selected" data-value="audit">
        <span class="d365-multiselect-checkbox">
          <svg class="d365-icon" viewBox="0 0 16 16"><polyline points="13.5 4.5 6 12 2.5 8.5"></polyline></svg>
        </span>
        <span>核价审计</span>
      </div>
      <!-- 更多 .d365-multiselect-option ... -->
    </div>
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 输入区 | 32px min-height，灰底无边框，`position: relative`，内含 tag 容器 + caret |
| Tag 标签 | 22px 高，`#e1dfdd` 灰底，13px 字，右侧 × 按钮移除 |
| 下拉面板 | 绝对定位 `top: calc(100% + 4px)`，白底卡片样式（4px 圆角 + box-shadow），z-index 1000；最高 250px、下方放不下翻到上方、放不下就压矮（见「下拉面板的落点与高度」）。展开时 flex 纵列两段：`.d365-multiselect-select-all`（**固定件**） / `.d365-multiselect-dropdown-list`（**唯一的滚动区**） |
| 固定件 | `.d365-multiselect-select-all` 是**固定件**：`flex: 0 0 auto`，32px 高，钉在列表**头**上——options 再多再长，它也不跟着滚（2026-10-16 用户裁定「钉住」：要滚的只有选项）。压矮面板时同样轮不到它缩，差额全由滚动区吸收 |
| 滚动区 | `.d365-multiselect-dropdown-list`：**面板里唯一的滚动容器**（`flex: 1 1 auto; min-height: 0; overflow-y: auto; overflow-x: hidden`）。所有 `.d365-multiselect-option` 都直接挂在这一层下。构建期 `validate.py` 会拦「两段不齐」和「选项不在滚动区里」两种写法 |
| 选项行 | 36px 高，14px 字，复选框 16×16px（3px 圆角，蓝底白勾）；悬浮 `#f3f2f1` |
| 全选按钮 | 32px 高，13px 蓝色文字，底部 1px 分割线；全部选中后文字变为"全部取消" |
| Tag 同步 | 选中选项 → 新增 tag；取消选项 → 移除对应 tag；tag × 按钮 → 取消选项 |
| 外部点击关闭 | 全局 click 监听关闭所有 `.d365-multiselect-dropdown.show` |

## 6. 日期选择器 (Date Picker)

日期字段使用自定义日期选择器组件（**不使用原生 `<input type="date">`**），点击输入区弹出月历面板。支持日/月/年三层视图快速导航。

```html
<div class="d365-control-datepicker" id="datepicker-contract-expiry">
  <div class="d365-datepicker-input" tabindex="0">
    <span class="d365-datepicker-value">2027-12-31</span>
    <svg class="d365-icon d365-datepicker-icon" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 输入区 | 32px 高，灰底无边框，左侧日期值 + 右侧日历图标，点击任意位置弹出 |
| 弹出面板 | 224px 宽，白底卡片样式（4px 圆角 + box-shadow），padding 10px，z-index 1000；最高 250px、下方放不下翻到上方、放不下就压矮（见「下拉面板的落点与高度」）。展开时 flex column 三段：`.d365-datepicker-header`（固定） / `.d365-datepicker-grid`（**唯一的滚动区**） / `.d365-datepicker-footer`（固定，"今天"按钮）——只有月历网格滚，年月标题和"今天"不跟着跑 |
| 日视图（默认） | 7 列日历网格，22px 格高，12px 字号；选中蓝底白字，今天蓝色框标记，非当月灰色 |
| 月视图 | 点击"年 月"标题进入，4 列 × 3 行均匀排列 12 个月，格高 40px |
| 年视图 | 在月视图中再点击年份进入，4 列 × 3 行显示 12 个年份，按 12 年一页对齐 |
| 导航箭头 | 日视图 → 上/下月，月视图 → 上/下年，年视图 → ±12 年 |
| "今天"按钮 | 12px 蓝色文字，右对齐，点击跳回当天日视图 |
| JS 初始化 | `document.querySelectorAll('.d365-control-datepicker').forEach(initDatePicker)` |
| 外部点击关闭 | 全局 click 监听关闭所有 `.d365-datepicker-dropdown.show` |

## 7. 字段属性状态 (Field Properties)

Dynamics 365 中每个字段可以处于三种属性状态之一：**必填 (Required)**、**只读 (Read-only / Locked)**、**隐藏 (Hidden)**。这些状态通过 `.d365-field-label-container` 中的指示器图标和 `.d365-field-control` 中的输入控件样式来表达。

### 必填 (Required)

必填字段在标签右侧显示红色星号 `*`。输入框样式不变，与普通可编辑字段相同。

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="客户名称">客户名称</span>
    <span class="d365-field-required">*</span>
  </div>
  <div class="d365-field-control">
    <input type="text" class="d365-input" value="...">
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 指示器 | `.d365-field-required`，红色 (`var(--d365-error)`, `#a80000`)，14px 粗体，靠 label-container 右边缘对齐（`margin-left: auto`） |
| 输入框 | 标准 `.d365-input`，32px 灰底无边框，可编辑 |
| 元数据来源 | `requiredlevel = ApplicationRequired` → 渲染必填指示器 |

### 只读 (Read-only / Locked)

只读字段在标签右侧显示**锁图标**（灰色小锁 SVG，靠 label-container 右边缘对齐），输入框使用 `.d365-input.locked` 样式（灰色背景、不可编辑、禁用光标）。

```html
<div class="d365-field">
  <div class="d365-field-label-container">
    <span class="d365-field-label" title="客户分类">客户分类</span>
    <span class="d365-field-readonly">
      <svg class="d365-icon" viewBox="0 0 24 24"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>
    </span>
  </div>
  <div class="d365-field-control">
    <input type="text" class="d365-input locked" readonly value="-">
  </div>
</div>
```

| 规则 | 说明 |
|------|------|
| 指示器 | `.d365-field-readonly`，内含 14×14px 锁形 SVG 图标，颜色 `#605e5c`，靠 label-container 右边缘对齐（`margin-left: auto`） |
| 并列显示 | 当字段同时为必填+只读时，`*` 和锁图标紧邻排列在 label-container 右侧：`[标签] *🔒 [输入框]`。`*` 在前、锁在后，通过 `.d365-field-required + .d365-field-readonly { margin-left: 0 }` 使两者紧邻 |
| 输入框 | `.d365-input.locked` + `readonly` 属性，灰底 (`#f3f2f1`)，颜色 `var(--d365-text-secondary)`，光标 `not-allowed` |
| 适用场景 | 系统计算字段（如自动评级）、审计字段（创建人/创建时间/修改人/修改时间）、只读业务字段 |
| 禁止编辑 | 必须同时设置 CSS 类 `.locked` 和 HTML 属性 `readonly`，双重保障 |

> [!IMPORTANT]
> **锁图标与 `.locked` / `readonly` 必须成对出现，一处不漏。** 输入框只要是 `.d365-input.locked`（带 `readonly`），其 `.d365-field-label-container` 里就必须有 `.d365-field-readonly` 锁图标——审计字段（创建人 / 创建时间 / 修改人 / 修改时间）、系统生成的编号（线索编号、核价标识等）、BPF 阶段下拉面板中复用 `.d365-field` 片段的只读字段（信用评级、合同金额、谈判结果等），全部适用，没有例外。仅在 `title` 里写"不可手工修改"**不能**代替锁图标——用户靠界面上的锁判断字段能否编辑，不靠悬浮提示。实测事故：模板 32 处只读输入曾有 25 处漏锁（仅客户窗体的审计区合规），由用户逐个肉眼发现。

### 隐藏 (Hidden)

隐藏字段不渲染在表单 UI 中，由业务规则动态控制其可见性。隐藏方式为对整个 `.d365-field` 行设置 `display: none` 或通过 JavaScript 根据业务条件切换。

| 规则 | 说明 |
|------|------|
| HTML 结构 | 隐藏字段的 HTML 结构**可以存在于 DOM 中**（保留字段值），通过 `style="display: none"` 或 JS 控制隐藏/显示 |
| 触发条件 | 由业务规则决定，例如：当某选项集选中特定值时显示对应字段，当用户角色无权限时隐藏敏感字段 |
| 列头约束 | 若字段为隐藏，则对应的列表视图列也需同步隐藏 |
| 标签约束 | 若字段根据业务规则动态显示/隐藏，label 和 input 必须同步显隐（整个 `.d365-field` 行控制） |
| 禁止 | 不得仅隐藏 input 而保留 label 残影在界面上 |

### 标签描述规范 (Field Label Tooltip)

字段标签的 `title` 属性（鼠标悬浮时弹出的气泡）**必须**填写该字段的业务描述和用途说明，**严禁**仅重复标签文本。

| 规则 | 说明 |
|------|------|
| **内容要求** | `title` 必须包含：字段的业务定义、计算逻辑（如适用）、对下游流程的影响（如适用）。至少有 10 个字的描述性文字 |
| **反例** | `title="客户名称"` — 仅重复标签文本，无任何业务信息 |
| **正例** | `title="客户的法定全称，须与工商注册信息一致。该字段为记录主属性，用于列表显示和搜索匹配。"` |
| **系统字段** | 审计字段（创建人、创建时间、修改人、修改时间）的 `title` 必须标注"由系统自动记录，不可编辑" |
| **计算字段** | 如客户分类等由公式/JS 计算的字段，`title` 必须说明计算公式、输入字段、更新时机 |
| **交互约定** | tooltip 由浏览器原生 `title` 属性实现，无需自定义 CSS。悬浮 1~2 秒后自动弹出 |

### 字段属性状态 Agent 自检清单

| # | 检查项 | ✓ |
|---|--------|---|
| 1 | 每个必填字段的标签右侧是否有红色 `*`（`.d365-field-required`）？ | |
| 2 | 每个只读字段是否三样齐全：`.d365-input.locked` + `readonly` 属性 + 标签右侧 `.d365-field-readonly` 锁图标？ | |
| 3 | 必填+只读的字段，是否"`*` 在前、锁在后"紧邻排列？ | |
| 4 | 有没有只在 `title` 里写"不可修改"、界面上却没有锁的"假只读"字段？ | |
| 5 | 隐藏字段是否整行（label + input 一起）控制显隐，没有只藏 input 的 label 残影？ | |

## 断言入口

> [!TIP]
> 走渲染器（字段表 datatype 驱动）时本节不必逐条自查——控件由 `render/controls.py` 唯一产出，
> 数值契约有构建期断言兜着：
>
> ```powershell
> python -I -X utf8 validate.py <产物.html> --config <项目配置.json> --only fields
> ```
>
> 它查：数值控件缺 `data-decimals`、精度与字段表 precision 不符、value 不是
> 「千分位 + 恰好 p 位小数」的标准文本、货币控件的 `¥` 不是输入框**左侧**的独立
> `.d365-currency-prefix`——任一条不满足即构建失败。运行期行为（只收数字 / 小数点 /
> 前导负号、编辑中实时千分位、**超精度的小数位直接卡住**、失焦按精度补齐）在
> `examples/客户关系/probe.js` 的 16 条与台铃试跑探针的 6 条断言里。
>
> **下拉面板的落点**另有 8 条运行期断言（客户样本）与 10 条（台铃试跑）：面板最高
> 250px 且内容超限时 `overflow-y` 真的生效、下方宽裕时照旧往下开、贴底时 `.drop-up`
> 生效、**每一种情形都要求面板矩形整块落在容器框内**且**不许改变容器的 `scrollHeight`**
> （成车出厂价·销售组织那处越界就是这么抓到的），再加上「把容器压到 320px 高」的短
> 窗口两条——两侧都放不下时面板必须压矮到落点那一侧的空间里。外加
> `.d365-form-body.active` **四条边都没有边框**与 `scrollbar-gutter: stable` 真的
> 预留出滚动条位。这些只能靠量几何，构建期断言看不见（面板是运行期才展开的）。

## 输出要求

- 所有控件必须使用本节标准片段，禁止自行拼接样式。
- Lookup 的 JS 模板必须完整复制，禁止只写 HTML 壳。
- **数值格式化不许自己写**：唯一实现是 `render/runtime.js` 的「数值输入」段（见 §1.7），
  走渲染器时它已随产物内联、无需再挂；手写照抄该段。
- 输出后按各组件自检清单逐项核对。
