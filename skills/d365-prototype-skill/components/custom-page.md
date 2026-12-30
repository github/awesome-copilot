# 自定义页面与 Web 资源 (Custom Page & Web Resource)

对应原规范 §四.9。

## 用途

- 定义自定义页面的两种呈现形态：弹窗模式（Custom Page Dialog）与整页模式（Web Resource Page）。
- 两种模式共用 `.d365-setting-card` 等内部组件，外层容器不同。

## 1. 弹出自定义页面 (Custom Page Dialog)

弹窗模式：居中模态弹窗（缺省），或贴右缘的整高快速创建面板（`presentation: "quickcreate"`，见 §1.1），由命令栏 / 子网格按钮触发，用户在弹窗内完成配置或数据录入后关闭。对齐 D365 `Xrm.Navigation.navigateTo({target: 2})` 行为。

### 组件解剖

```
.d365-custom-page-overlay (fixed, 满屏遮罩, z-index: 2000)
  └── .d365-custom-page-dialog (居中白色卡片, 640px, max-height: 80vh)
        ├── .d365-custom-page-header (flex row, border-bottom)
        │     ├── .d365-custom-page-title (16px bold)
        │     └── .d365-custom-page-close (32×32px X 图标按钮)
        ├── .d365-custom-page-body (flex: 1, overflow-y: auto)
        │     └── (任意内容：字段 .d365-field、设置卡片 .d365-setting-card 等)
        └── .d365-custom-page-footer (flex row, justify-content: flex-end, border-top)
              ├── .d365-custom-page-btn-secondary (取消按钮)
              └── .d365-custom-page-btn-primary (确认/保存按钮)
```

### HTML 模板

```html
<!-- Overlay + Dialog (放在 </body> 前) -->
<div class="d365-custom-page-overlay" id="custompage-config">
  <div class="d365-custom-page-dialog">
    <!-- Header -->
    <div class="d365-custom-page-header">
      <span class="d365-custom-page-title">弹窗标题</span>
      <button class="d365-custom-page-close" onclick="closeCustomPage('custompage-config')" title="关闭">
        <svg class="d365-icon" viewBox="0 0 12 12"><line x1="1" y1="1" x2="11" y2="11"></line><line x1="11" y1="1" x2="1" y2="11"></line></svg>
      </button>
    </div>
    <!-- Body -->
    <div class="d365-custom-page-body">
      <!-- 复用现有组件：字段、设置卡片等 -->
      <div class="d365-setting-card">
        <input type="checkbox" id="cfg-xxx" checked>
        <div>
          <div class="d365-setting-card-title">配置项标题</div>
          <div class="d365-setting-card-desc">配置项辅助描述。</div>
        </div>
      </div>
    </div>
    <!-- Footer -->
    <div class="d365-custom-page-footer">
      <button class="d365-custom-page-btn d365-custom-page-btn-secondary" onclick="closeCustomPage('custompage-config')">取消</button>
      <button class="d365-custom-page-btn d365-custom-page-btn-primary" onclick="closeCustomPage('custompage-config'); alert('配置已保存！')">保存配置</button>
    </div>
  </div>
</div>
```

### 规则总表

| # | 规则 | 说明 |
|---|------|------|
| 1 | **遮罩层** | `.d365-custom-page-overlay`：`position: fixed; inset: 0`，背景 `rgba(0,0,0,0.3)`，z-index: 2000，默认 `display: none`，`.show` 改为 `display: flex` 居中 |
| 2 | **遮罩点击行为** | ⚠️ 点击遮罩层**不关闭**弹窗。对齐 D365 平台行为（无遮罩点击关闭 API） |
| 3 | **ESC 键** | ⚠️ 按 ESC **不关闭**弹窗。对齐 D365 平台行为 |
| 4 | **关闭方式** | 仅两种关闭途径：① 点击 Header X 关闭按钮 ② 点击 Footer「取消」按钮（或页脚主按钮执行业务逻辑后关闭，**且页脚必须存在**——两个按钮是「次 → 主」各一个）。**触发途径**：命令栏按钮（规范写法）或页面里其它显式按钮 |
| 5 | **弹窗卡片** | `.d365-custom-page-dialog`：`width: 640px; max-width: 90vw; max-height: 80vh`，白色背景，`border-radius: 4px`，`box-shadow: 0 8px 32px rgba(0,0,0,0.25)`，flex column 布局 |
| 6 | **入场动画** | overlay：`d365-overlay-fade-in` 0.15s 淡入；dialog：`d365-dialog-scale-in` 0.15s 从 96% 缩放到 100% + 淡入 |
| 7 | **Header** | `padding: 16px 24px`，`border-bottom: 1px solid #edebe9`，title 16px bold，X 按钮 32×32px hover 灰底 `border-radius: 2px` |
| 8 | **Body** | `flex: 1; overflow-y: auto; padding: 24px`，内容溢出时在 Body 内滚动（Header 和 Footer 固定） |
| 9 | **Footer 按钮布局** | `justify-content: flex-end; gap: 8px`，按钮右对齐。主按钮（Primary）在右，次按钮（Secondary）在左。对齐 D365 DialogCommitContainer 模式 |
| 10 | **主按钮 (Primary)** | `.d365-custom-page-btn-primary`：蓝底白字（`var(--d365-accent)`），`min-width: 80px`，hover 深蓝 `#005a9e` |
| 11 | **次按钮 (Secondary)** | `.d365-custom-page-btn-secondary`：透明底黑字 + 1px 灰边框，hover 灰底 |
| 12 | **Body 内容** | 复用现有标准组件，禁止在弹窗内使用非标布局。判据是**样式库里有定义**：`.d365-field`（字段）、`.d365-setting-card`（设置卡片）、`.d365-quick-view-form`（快速视图窗体）、`.d365-biz-*`（工商查询面板）、`.d365-webresource-*`（Web 资源容器）。凭空发明类名（样式库里没有）一律不合格 |

### JS 交互范式

```javascript
// 打开自定义页面弹窗
function openCustomPage(overlayId) {
  const overlay = document.getElementById(overlayId);
  if (overlay) overlay.classList.add('show');
}

// 关闭自定义页面弹窗
function closeCustomPage(overlayId) {
  const overlay = document.getElementById(overlayId);
  if (overlay) overlay.classList.remove('show');
}
```

> [!IMPORTANT]
> `openCustomPage()` 和 `closeCustomPage()` 必须暴露为全局函数（非模块作用域），以便命令栏按钮的 `onclick` 属性可直接调用。
> **两条路径的等价写法**：手写时用上面这两个全局函数（`onclick="openCustomPage('id')"` / `onclick="closeCustomPage('id')"`，可与 `alert(...)` 拼在同一条里）；渲染器路径改成运行期委托——打开的按钮带 `data-custom-page="<id>"`、关闭的按钮带 `data-action="close-page"`。
> 断言（`validate.py <产物.html> --only custompage`）只认「有没有通路」，两种写法都放行；页脚的存在与「次 → 主」形状两条路径都查。

### 1.1 快速创建窗体（子网格「+ 新建」）

子网格右上角的新建按钮可以在渲染器配置里写
`actions: [{ "label": "新建…", "icon": "plus", "dialog": "<弹窗 id>" }]`，
点击打开本表单 `form.dialog` 声明的弹窗。把 `form.dialog.entity` 写成子网格的
目标实体时，弹窗字段按该实体解析、记录为空——这就是 D365 子网格「+ 新建」弹出的
快速创建窗体。外壳与普通配置弹窗完全一致（X / 取消 / 保存，遮罩与 ESC 不关）。
这类弹窗带 `data-entity` 标明字段归属，字段在构建期打 `data-fixed`，不参与父表单的
下钻回填。

快速创建窗体在实机里是**贴右缘的整高面板**，不是居中卡片：给 `form.dialog` 加
`"presentation": "quickcreate"`，overlay 多一个 `d365-custom-page-quickcreate`
类，`.d365-custom-page-dialog` 变为 480px 宽、整高、无圆角、右侧投影，标题放大、
X 为描边方块，字段单列并加大行距，页脚无分隔线；主按钮右侧带下拉箭头（拆分按钮
形态）。打开 / 关闭仍是同一套 `data-custom-page` / `data-action="close-page"`
委托；`validate.py --only custompage` 的结构断言两种形态都适用。

快速创建窗体还支持两件与实机一致的事：

- **父记录映射**：字段写 `{"field": "...", "readonly": true, "mapFromParent": true}`，
  打开面板时运行期把当前明细视图的 `.d365-record-title` 写进该字段（对齐 Power Apps
  多对一映射；映射字段通常只读）。字段行带 `data-parent-map`，值不参与下钻回填。
- **弹窗内 QVF**：`dialog.qvf` 的字段键与 Section 的 `qvf` 相同（`target / fields /
  record? / live?`），但**不包 `.d365-section`、不显示标题**——快速创建窗体不允许
  其他节，快速视图窗体自身只有一个节，所以卡片直接排在 `fields` 之后（如物料编码
  字段下面），`title` 在这里不生效。写 `"live": true` 时，选择绑定的查找字段
  （如物料编码）后，卡内取值立即换成该记录（名称来自物料表、不直接存在本表时
  就用它）。`target` 实体同样要有 `list.rows` 供候选与换值。

## 2. 整页 Web 资源 (Web Resource Page)

整页模式：作为独立的整页卡片嵌入 `.d365-view-content`，用于仪表板、配置面板或业务看板。对齐 D365 HTML Web Resource。

```html
<div class="d365-webresource-container">
  <div class="d365-webresource-title-row">
    <h2>Web 资源标题</h2>
    <span class="d365-webresource-badge">Web Resource: custom_resource_name.html</span>
  </div>
  <p class="d365-webresource-desc">
    自定义页面的简要业务说明与指引。
  </p>
  <div class="d365-setting-card">
    <input type="checkbox" id="setting-id">
    <div>
      <div class="d365-setting-card-title">配置项标题</div>
      <div class="d365-setting-card-desc">配置项辅助描述。</div>
    </div>
  </div>
</div>
```

若 Web 资源作为 Section 内嵌内容，则承载于 `.d365-webresource-container`（`min-height: 200px`，背景 `#faf9f8`，`padding: 12px`，嵌入方式为 `<iframe>` 或直接内联内容）。

## 断言入口

> [!TIP]
> 结构（两条路径共用）：`python -I -X utf8 validate.py <产物.html> --only custompage`——
> 查弹窗**初始态必须关闭**、每个弹窗都有按钮能打开它、关闭按钮无文字且真能关、
> 页脚按钮存在且形状是「次 → 主」、内容区里有样式库认得的组件、设置卡片里恰 1 个复选框。
> 交互（遮罩点击与 ESC 都不关、X 与页脚主按钮都能关）在 `examples/客户关系/probe.js`
> 与 `examples/template-probe.js` 各有一份。渲染器路径下这些都由 `render/custom_page.py`
> 产出，手写时才需要照上面的模板逐条对齐。

## 输出要求

- 弹窗必须暴露全局 `openCustomPage` / `closeCustomPage` 函数。
- 弹窗只允许 X 按钮 / 取消按钮关闭，禁止遮罩点击和 ESC 关闭。
