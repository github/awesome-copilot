# 实体视图命令栏标准按钮规范

对应原规范 §六。

## 用途

- 定义列表视图（5 个标准按钮 + 返回）与表单详情视图（7 个标准按钮 + 返回）的逐按钮 HTML 模板。
- 本主题文档是命令栏的**唯一权威来源**：即使 `./examples/d365_prototype_template.html` 等参考文件存在，其命令栏配置可能与本节不一致，Agent **必须以本节为准**。

> [!CAUTION]
> **命令栏是 Agent 最高频偏离项。本节提供完整的逐按钮 HTML 模板——Agent 必须逐字复制，不得自行组合、删减、调整顺序或改写标签文字。**
>
> **绝对红线：**
> 1. **禁止**使用除本节模板之外的任何命令栏 HTML 作为参考源。
> 2. **禁止**在列表视图和表单视图的 5 或 7 个标准按钮之间插入分隔符。分隔符只存在于两个位置：① 返回按钮之后（与标准按钮之间），② 标准按钮与自定义按钮之间。
> 3. **禁止**改写按钮标签文字。`"导出 Excel"` 不得写成 `"导出至 Excel"`，`"从 Excel 导入"` 不得写成 `"导入数据"`。
> 4. **返回按钮**必须是 `class="d365-command-back-btn"`（**不是** `class="d365-command-btn d365-command-back-btn"`），**仅包含 SVG 图标，不含 `<span>` 文本**。返回按钮的图标 SVG 固定为 `<line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline>`。
> 5. 表单视图的 **7 个标准按钮一个都不能少**——禁止因为"这个项目不需要 Word 模板"而删除按钮。

## Agent 自检清单（每次生成命令栏后逐项核对）

| # | 检查项 | ✅/❌ |
|---|--------|-------|
| 1 | 返回按钮是否使用了 `d365-command-back-btn`（非 `d365-command-btn`）？ | |
| 2 | 返回按钮是否**仅含 SVG 图标、无文字 `<span>`**？ | |
| 3 | 5 个（列表）或 7 个（表单）标准按钮是否**全部存在**？ | |
| 4 | 标准按钮之间是否**没有任何** `d365-command-separator`？ | |
| 5 | 分隔符是否**只**出现在返回按钮之后 + 自定义按钮之前？ | |
| 6 | 按钮标签文字是否精确匹配模板（"导出 Excel" 而非 "导出至 Excel"）？ | |
| 7 | 按钮顺序是否与模板完全一致（不可重排）？ | |
| 8 | 自定义按钮是否在标准按钮**之后**、以分隔符分隔？ | |

## 列表视图命令栏

每个实体的**列表视图 (List/Grid View)** 的命令栏（`.d365-command-bar` > `.d365-command-group`）必须包含以下六个标准按钮，顺序固定为：

```
[返回(仅图标)] | [新建] [刷新] [删除] [导出 Excel] [从 Excel 导入]
```

- **返回按钮**：仅图标（无文本），与其他按钮之间有一条分隔符
- **其余五个按钮**：紧密排列，之间**没有**分隔符
- 所有按钮图标统一使用黑色（`var(--d365-text-primary)`，即 `#323130`)

### 标准按钮模板

```html
<section class="d365-command-bar">
  <div class="d365-command-group">
    <!-- 返回（仅图标，无文字） -->
    <button class="d365-command-back-btn" title="返回">
      <svg class="d365-icon" viewBox="0 0 24 24"><line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline></svg>
    </button>
    <div class="d365-command-separator"></div>
    <!-- 新建 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
      </span>
      <span>新建</span>
    </button>
    <!-- 刷新 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="23 4 23 10 17 10"></polyline><polyline points="1 20 1 14 7 14"></polyline><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path></svg>
      </span>
      <span>刷新</span>
    </button>
    <!-- 删除 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
      </span>
      <span>删除</span>
    </button>
    <!-- 导出 Excel -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>
      </span>
      <span>导出 Excel</span>
    </button>
    <!-- 从 Excel 导入 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2v-4"></path><polyline points="17 8 12 3 7 8"></polyline><line x1="12" y1="3" x2="12" y2="15"></line></svg>
      </span>
      <span>从 Excel 导入</span>
    </button>
    <!-- 如有实体特有自定义按钮，在此处以分隔符分隔后追加 -->
  </div>
</section>
```

## 自定义按钮规则

- 标准按钮（六个）与自定义按钮之间以 `d365-command-separator` 分隔
- 自定义按钮根据实体业务场景自由增减（如商机的"赢得商机/失去商机"、活动的"标记为完成"等）
- 所有按钮统一使用 `d365-command-btn` 类，文本统一为 `14px` 常规体
- 自定义按钮图标同样使用黑色（`#323130`）

## 表单详情视图命令栏

每个实体的**表单详情视图 (Form/Detail View)** 的命令栏（`.d365-command-bar` > `.d365-command-group`）必须包含以下七个标准按钮，顺序固定为：

```
[返回(仅图标)] | [保存] [保存并关闭] [新建] [删除] [分配] [刷新] [Word 模板]
```

### 按钮结构模板

```html
<section class="d365-command-bar">
  <div class="d365-command-group">
    <!-- 返回（仅图标，无文字） -->
    <button class="d365-command-back-btn" title="返回列表">
      <svg class="d365-icon" viewBox="0 0 24 24"><line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline></svg>
    </button>
    <div class="d365-command-separator"></div>
    <!-- 保存 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"></path><polyline points="17 21 17 13 7 13 7 21"></polyline><polyline points="7 3 7 8 15 8"></polyline></svg>
      </span>
      <span>保存</span>
    </button>
    <!-- 保存并关闭 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"></path><polyline points="17 21 17 13 7 13 7 21"></polyline><polyline points="7 3 7 8 15 8"></polyline><path d="M9 21v-8h6v8"></path><line x1="15" y1="9" x2="9" y2="15"></line><line x1="15" y1="15" x2="9" y2="9"></line></svg>
      </span>
      <span>保存并关闭</span>
    </button>
    <!-- 新建 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
      </span>
      <span>新建</span>
    </button>
    <!-- 删除 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
      </span>
      <span>删除</span>
    </button>
    <!-- 分配 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="8.5" cy="7" r="4"></circle><polyline points="18 10 21 13 18 16"></polyline><line x1="12" y1="13" x2="21" y2="13"></line></svg>
      </span>
      <span>分配</span>
    </button>
    <!-- 刷新 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><polyline points="23 4 23 10 17 10"></polyline><polyline points="1 20 1 14 7 14"></polyline><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path></svg>
      </span>
      <span>刷新</span>
    </button>
    <!-- Word 模板 -->
    <button class="d365-command-btn">
      <span class="d365-command-btn-icon">
        <svg class="d365-icon" viewBox="0 0 24 24"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path><line x1="8" y1="7" x2="16" y2="7"></line><line x1="8" y1="11" x2="16" y2="11"></line><line x1="8" y1="15" x2="12" y2="15"></line></svg>
      </span>
      <span>Word 模板</span>
    </button>
  </div>
</section>
```

## 表单命令栏自定义按钮规则

- 标准按钮（七个）与自定义按钮之间以 `d365-command-separator` 分隔
- 自定义按钮根据实体业务场景自由增减（如"提交审批"、"停用"、"计算报价"等）
- 所有按钮统一使用 `d365-command-btn` 类，文本统一为 `14px` 常规体
- 自定义按钮图标同样使用黑色（`#323130`）

## 常见违规案例（Agent 必须避免）

以下是从实际 Agent 输出中收集的高频违规，每条都是真实发生过的错误：

| # | 违规描述 | 错误示例 | 正确做法 |
|---|---------|---------|---------|
| 1 | 列表视图缺少返回按钮 | 命令栏直接从"新建"开始 | 第一个按钮必须是 `<button class="d365-command-back-btn">`（仅图标） |
| 2 | 返回按钮带文字 | `<button class="d365-command-btn d365-command-back-btn">`<br>`<span>返回</span>` | 只用 `<button class="d365-command-back-btn">`，内部仅含 SVG 图标，无 `<span>` |
| 3 | 返回按钮图标用错 SVG | `<polyline points="15 18 9 12 15 6">`（折角箭头） | 必须用规范的左箭头：`<line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline>` |
| 4 | 标准按钮间插入了分隔符 | `[新建] \| [刷新] \| [删除]` | 5/7 个标准按钮连续排列，之间无分隔符 |
| 5 | 按钮标签文字任意改写 | `"导出至 Excel"`、`"导入数据"`、`"新建送样"` | 必须用 `"导出 Excel"`、`"从 Excel 导入"`、`"新建"` |
| 6 | 表单详情缺少标准按钮 | 只有「编辑」「新建」「刷新」「删除」 | 必须完整包含 7 个标准按钮：保存/保存并关闭/新建/删除/分配/刷新/Word 模板 |
| 7 | 按钮顺序被打乱 | 删除放在刷新前面、导出放在新建前面 | 严格按照模板顺序，不可重排 |
| 8 | 自定义按钮放在标准按钮之前 | `[推进阶段] \| [新建] [刷新]...` | 自定义按钮必须在标准按钮之后，以分隔符分隔 |
| 9 | 参照了错误的参考源 | 照搬 `d365_prototype_template.html` 中的命令栏配置 | 以本主题文档的 HTML 模板为唯一权威来源 |

## 自我保护规则

> [!IMPORTANT]
> 在输出包含命令栏的视图之前，必须在代码注释中插入一行自检声明：
> ```html
> <!-- CMD-CHECK: 返回(仅图标)|新建|刷新|删除|导出Excel|从Excel导入 [自定义...] -->
> ```
> （表单视图对应改为 `返回(仅图标)|保存|保存并关闭|新建|删除|分配|刷新|Word模板 [自定义...]`）
> 该注释强制 Agent 在生成代码的同时完成自检，大幅降低遗漏概率。

## 输出要求

- 生成命令栏后逐项核对 Agent 自检清单（8 项）。
- 输出代码必须包含 `<!-- CMD-CHECK: ... -->` 自检注释行。
