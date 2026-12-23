# 实体字段表 —— 原型的唯一字段权威来源

对应原规范 §三。**实体字段表是 Agent 生成任何原型前必须建立的第一份文档。** 不允许跳过此步骤直接写 HTML。原型中出现的每一个字段标签（列表列头、表单标签、QVF 字段名），都必须能追溯到某个实体的字段表中的某一行。**从字段表查不到 = 这个字段不存在 = 不能画。**

## 用途

- 定义实体字段表的 12 列标准格式（对齐 `./assets/实体元数据导入模版.xlsx`）。
- 定义 datatype → 渲染规则映射、精度规则、字段 → 列表列映射规则。
- 定义跨实体字段引用（QVF / Lookup / Subgrid / 仪表板图表）的唯一来源规则。
- 定义 OptionSet 值校验与迭代同步规则。

## 核心定位

实体字段表在整个原型工程中扮演**单一权威来源（Single Source of Truth）**的角色：

```
实体字段表 (Entity Field Table)
    │
    ├── 列表视图 (Grid View)     → 列头文字 = displayname
    ├── 主窗体 (Main Form)       → 字段标签 = displayname
    ├── 快速视图窗体 (QVF)       → 字段标签 = displayname（来自被引用实体的字段表）
    └── Lookup 关联             → 目标实体名 = lookupto
```

**所有字段定义有且仅有一个来源：字段表。** Agent 不允许在任何视图中使用字段表之外的字段名。

## 强制工作流

Agent 在收到业务需求后，必须按以下顺序执行，不可跳过或打乱：

```
步骤 0: 定义实体
  识别当前系统涉及哪些实体（如 Account、Contact、Opportunity），为每个实体命名。

步骤 1: 建立字段表
  为每个实体填写字段表（12 列标准格式）。先建表，后画原型。

步骤 2: 画原型（全程引用字段表）
  - 列表视图：列头 ← 字段表的 displayname 列
  - 表单视图：字段标签 ← 字段表的 displayname 列
  - QVF：字段标签 ← 被引用实体的字段表的 displayname 列
  
步骤 3: 原型迭代（同步更新字段表）
  改进原型过程中如需新增/删除/修改字段：
    ① 先更新字段表
    ② 再调整 HTML 中的字段引用
    ③ 确保列表、表单、QVF 三处同步
```

## 字段元数据标准（12 列模板）

标准模板对齐 `./assets/实体元数据导入模版.xlsx`，包含以下 12 列：

| 列 | 字段 | 说明 | 示例 |
|---|------|------|------|
| A | **schemaname** | 字段逻辑名称（系统内部名） | `new_name`, `new_amount` |
| B | **displayname** | 字段显示名称（中文标签 → 用作列表列头、表单标签、QVF 标签的**唯一来源**） | "产品名称"、"产品数量" |
| C | **datatype** | 数据类型，决定渲染方式 | `string`, `decimal`, `money`, `picklist`, `lookup`, `memo`, `int`, `datetime`, `bool` |
| D | **decription** | 字段描述/备注 | "用于记录产品详细名称" |
| E | **optionlist** | 选项集：`值=标签;` 格式，分号分隔 | `1=顺丰;2=京东;` |
| F | **lookupto** | Lookup 关联的目标实体名 | `account`, `contact` |
| G | **isglobal** | 是否为全局选项集 | 留空或 `true` |
| H | **requiredlevel** | 必填级别 | `ApplicationRequired`（必填）/ `None`（非必填） |
| I | **maxlength** | 最大字符长度（string/memo 适用） | `50`, `2000` |
| J | **precision** | 小数精度位数（decimal/money 适用） | `0`（整数）, `2`（两位小数） |
| K | **minvalue** | 最小值（decimal/money/int 适用） | `0` |
| L | **maxvalue** | 最大值（decimal/money/int 适用） | `999999` |

## datatype → 渲染规则映射

| 模板 datatype | 对应 MDA 类型 | 列表对齐 | 列表格式化 | 示例值 |
|-------------|-------------|---------|-----------|-------|
| `string` | Text | 左对齐 | 纯文本，超出截断 | "仙乐健康" |
| `memo` | MultiLine Text | 左对齐 | 文本截断（列表不显示全文） | "备注内容..." |
| `int` | Integer | **右对齐** | 千分位，无小数 | "1,200" |
| `decimal` | Decimal | **右对齐** | 千分位 + 固定 precision 位小数 | "25.00"（precision=2） |
| `money` | Currency | **右对齐** | ¥ 前缀 + 千分位 + 固定 precision 位小数 | "¥2,600,000.00"（precision=2） |
| `picklist` | OptionSet | 左对齐 | 显示标签文本，非底层值 | "顺丰"（非 "1"） |
| `lookup` | Lookup | 左对齐 | 蓝色链接，显示关联实体主属性值 | "公牛集团" |
| `datetime` | DateTime | 左对齐 | `yyyy-MM-dd` 或 `yyyy-MM-dd HH:mm` | "2026-06-03" |
| `bool` | TwoOptions | 左对齐 | "是"/"否" 或自定义标签 | "是" |

## 精度规则

Agent 在渲染 decimal、money、int 类型字段时，**必须根据字段的业务语义推断精度**，不得一刀切使用默认值。精度在视图（列表列）和窗体（input step）上**必须保持一致**。

**货币 (money) 精度：**
- 默认保留 **2 位小数**（如 `¥2,600,000.00`）
- 输入框 `step="0.01"`
- 极少数高精度货币场景（如加密货币/汇率）可用 4 位

**小数 (decimal) 精度由业务语义决定：**

| 业务场景 | precision | 示例值 | step |
|---------|-----------|--------|------|
| 百分比（毛利率、税率） | 2 | `22.00%` | `step="0.01"` |
| 数量/面积/体积 | 0–2 | `150.50` | `step="0.01"` |
| 重量（kg） | 2–3 | `1.250` | `step="0.001"` |
| 评分/等级系数 | 1–2 | `4.5` | `step="0.1"` |
| 科学/工程计量 | 3–6 | `0.001234` | `step="0.000001"` |

**整数 (int) 精度：**
- 始终 `step="1"`，不显示小数点
- 列表视图可加千分位：`3,200`

**百分数字段特殊处理：**
- 百分比含义通过**字段标签**表达（如"预期年毛利率 (%)"），不在值上拼接 `%` 字符
- 存储值与显示值保持一致：字段存 22 则列表显示 22.00、输入框 value=22
- 对齐仍为右对齐

**视图与表单格式一致性：**
- 同一字段在列表视图、表单窗体的 **precision** 必须一致
- 列表列头必须与表单字段标签**名称一致**（如均为"预期年毛利率 (%)"），不允许列表简写、表单全写
- 列表格式化、input step 值、千分位规则均据此推导

**货币字段表单模板：**
货币字段在表单中使用 `.d365-input-currency` 容器包裹 ¥ 前缀和 input。**必须使用 `type="text"`（非 `type="number"`）**，因为浏览器原生 number 输入框不支持千分号显示。

```html
<div class="d365-input-currency">
  <span class="d365-currency-prefix">¥</span>
  <input type="text" inputmode="decimal" class="d365-input"
         value="2,600,000.00" placeholder="0.00" data-decimals="2">
</div>
```

`¥` 是输入框**左侧**的独立元素，**不进 value**；`data-decimals` = 字段表 precision，
运行期据此做编辑中的实时千分位、把超出精度的小数位卡住、收笔补齐（三类数值控件的
统一契约见 `../components/fields.md` §1.7）。

## 字段 → 列表列的映射规则

| 字段类型 | 列头 | 数据对齐 | 列宽建议 | 特殊渲染 |
|---------|------|---------|---------|---------|
| **主属性字段 (Primary Field)** | displayname | 左对齐 | 宽 (≥220px) | 蓝色链接 `.d365-link-cell`，点击/双击下钻至表单 |
| **Lookup (查找)** | displayname | 左对齐 | 宽 (≥200px) | 蓝色链接 `.d365-link-cell`，点击跳转至关联实体 |
| **Text / Email / Phone / URL** | displayname | 左对齐 | 中 (120-260px) | 纯文本 |
| **OptionSet (选项集)** | displayname | 左对齐 | 窄 (100-140px) | 显示选项的文本标签（非底层数值） |
| **TwoOptions (是否)** | displayname | 左对齐 | 窄 (80-100px) | 显示"是/否"或自定义标签 |
| **Currency (货币)** | displayname | **右对齐** | 窄 (120-160px) | ¥ 前缀 + 千分位 + 统一精度 |
| **Decimal / Integer / Float** | displayname | **右对齐** | 窄 (100-140px) | 按 precision 保留小数 |
| **DateTime (日期时间)** | displayname | 左对齐 | 中 (130-180px) | `yyyy-MM-dd` 或 `yyyy-MM-dd HH:mm` |

> [!IMPORTANT]
> 列头文字 **必须精确等于** `displayname`，一字不差。不允许 Agent 自行简写、扩写或美化。

## 跨实体字段引用规则

当原型中包含以下跨实体引用时，Agent 必须使用目标实体的字段表：

| 场景 | 引用的字段表 |
|------|------------|
| **快速视图窗体 (QVF)** | 被关联实体（lookupto 指向的实体）的字段表 |
| **Lookup 下拉面板的明细字段** | 被关联实体的字段表。**每个候选行都必须有明细字段**（图标 + 主名称 + 明细行 + caret），只有标题的"光板 item"不合格——见 `./components/fields.md` 查找字段规则 #8/#11 |
| **子网格 (Subgrid) 列** | 子网格对应实体的字段表 |
| **仪表板跨实体图表** | 各数据源实体的字段表 |

> [!CAUTION]
> **跨实体引用红线**：QVF 中展示的每个字段必须能在被关联实体的字段表中找到对应行。如果被关联实体（如 Account）的字段表中没有"注册资本"这个字段，则 QVF 中**绝对不能**出现"注册资本"。Agent 不得以"看起来合理"为由编造目标实体不存在的字段。

## 字段溯源自检规则

Agent 在输出 HTML 后，必须执行以下自检：将原型中出现的每一个字段标签（`displayname`），逐条追溯到对应实体的字段表。无法追溯的字段标签 → 幻觉 → 删除。

```
原型中的字段标签          追溯结果
─────────────────────────────────────
客户名称              →  Account.displayname ✓
预期年毛利率 (%)       →  Account.displayname ✓
终端规模               →  Account.displayname ✓
注册资本               →  ❌ 字段表中不存在 → 删除
统一社会信用代码        →  ❌ 字段表中不存在 → 删除
```

## OptionSet 值校验规则

> [!CAUTION]
> OptionSet（选项集/picklist）字段在原型中展示的值**必须**是 `optionlist` 中定义的有效选项标签。Agent 不得将未在 `optionlist` 中出现的值赋给 OptionSet 字段。

**校验逻辑：**
```
字段: optionset-customertype
optionlist: "1=企业;2=个人;3=政府"
有效标签集合: {企业, 个人, 政府}

传入值 "S级" → ❌ 不在有效集合中 → 拒绝设置 + 报错
传入值 "企业" → ✓ 设置成功
```

**每个 OptionSet 字段在字段表中都有明确的 `optionlist`：**

| 字段 | optionlist | 有效值 |
|------|-----------|--------|
| 客户类型 | `1=企业;2=个人;3=政府` | 企业、个人、政府 |
| 归属地域 | `1=中国;2=亚太;3=欧洲;4=北美;5=其他` | 中国、亚太、欧洲、北美、其他 |
| 状态 | `1=活动;2=非活动` | 活动、非活动 |
| 状态原因 | `1=在用;2=观察期;3=暂停;4=终止` | 在用、观察期、暂停、终止 |

**JS 防御**：`updateOptionsetDisplay()` 函数必须在校验失败时输出 `console.error`，Agent 看到控制台报错应立即排查字段映射是否正确。

## 迭代同步规则

在原型改进过程中，如业务需求涉及新增、删除或修改字段：

```
① 先改字段表（新增/删除行，或修改 displayname/datatype 等属性）
② 再改 HTML（列表、表单、QVF 中对应字段的引用同步调整）
③ 自检追溯（确保表中每个字段在原型中都有对应，原型中每个标签在表中都有来源）
```

**禁止**先改 HTML 再补字段表，或只改字段表不更新 HTML。两步必须按顺序完成。

## 示例：Account（客户）实体字段表

以下为当前原型中 Account 实体的完整字段表：

| schemaname | displayname | datatype | optionlist | requiredlevel | precision |
|-----------|-------------|----------|------------|---------------|-----------|
| `name` | 客户名称 | `string` | — | ApplicationRequired | — |
| `new_parentaccount` | 关联母公司 | `lookup` | — | None | — |
| `new_targetmargin` | 预期年毛利率 (%) | `decimal` | — | None | 2 |
| `new_terminalscale` | 终端规模 | `money` | — | None | 2 |
| `new_customerclass` | 客户分类 | `picklist` | `1=S级;2=A级;3=B+级;4=B级;5=C级;6=F级` | None | — |
| `new_geography` | 归属地域 | `picklist` | `1=中国;2=亚太;3=欧洲;4=北美;5=其他` | None | — |
| `new_employeecount` | 员工人数 | `int` | — | None | 0 |
| `new_creditlimit` | 信用额度 | `money` | — | None | 2 |
| `new_notes` | 备注 | `memo` | — | None | — |

> 此表为 Agent 生成 Account 相关原型时的**唯一合法字段来源**。列表视图的列头、表单的字段标签、QVF 的字段选择均**必须**从此表派生。

### 必填星号派生规则

表单字段标签旁的必填星号（`<span class="d365-field-required">*</span>`）**必须**由字段表 `requiredlevel` 列派生：

| requiredlevel | UI 呈现 |
|---------------|---------|
| `ApplicationRequired` | 显示必填星号 `*` |
| `None` | 不显示星号 |

禁止凭业务直觉给字段标必填；字段表为 `None` 却标 `*` 属于字段表与 UI 不一致，视同红线违规。

## 输出要求

- 开始画原型前，声明每个涉及实体的字段表（或引用已建立的 `materials/<Entity>_实体字段表.xlsx`）。
- 原型完成后，逐条列出字段标签的追溯结果；存在无法追溯的标签必须删除并说明。
