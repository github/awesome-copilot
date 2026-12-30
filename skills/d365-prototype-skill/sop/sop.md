# Agent 接收输入翻译 SOP + 示教范例

对应原规范 §七、§八。

## 用途

- 定义 Agent 将用户输入（字段元数据 Excel / 文字描述 / 实机截图）翻译为 HTML 原型代码的标准作业程序。
- 提供 Few-Shot 示教范例，规范多轮迭代中的修改方式。

## 输入格式（优先接受 Excel / CSV 字段元数据）

Agent 应优先接受结构化的字段元数据作为输入，格式对齐 `./assets/实体元数据导入模版.xlsx`（12 列标准：`schemaname | displayname | datatype | decription | optionlist | lookupto | isglobal | requiredlevel | maxlength | precision | minvalue | maxvalue`）。亦可接受文字描述或实机截图作为输入。

## 步骤 1：业务实体解构 (Decomposition)

对用户给定的 Excel 字段元数据、系统截图或文字描述，识别并归类为 Dynamics 365 的标准对象：

1. **当前实体 (Entity Schema)**：判定是在哪个表中操作（如 Account、Contact、Opportunity）。
2. **命令栏动作 (Commands)**：抽离出当前表单需要的特有按钮（如"计算报价"、"同步SAP"）。
3. **选项卡 (Tabs)**：提取所有 Tab 名称（如 摘要、详细信息、核价单）。
4. **物理分栏节 (Sections)**：提取每个 Tab 下的分区（如 客户基本信息 Section，BOM明细 Section）。
5. **字段列表与类型映射 (Fields & Types)**：
   * 文字/金额/百分比 -> Textbox Input
   * 选择列表/评级 -> Option Set
   * 关联/负责人/母公司 -> Lookup
   * 是否/布尔 -> Two Options (Toggle)
   * 明细列表/子表 -> Subgrid

## 步骤 2：加载标准 HTML 骨架并填充

按照解构出来的树状层级，将组件依次套入"原生原型骨架"（详见 `./layout/skeleton.md`）中。

* 每一个 Section 中的字段，使用 `d365-section-fields d365-cols-2` 建立双列布局，保持界面的紧凑度。
* **时间线只在活动关联实体上出现**：先判定当前实体是否与活动关联（客户 / 商机 / 线索 / 联系人等），不满足则**不追加右栏时间线**，表单保持 `col-12` 单栏（判据见 `./components/form.md` §4.1）。

## 步骤 3：编写特定联动交互 JavaScript

* **必写基础交互**：Sitemap 切换激活态、Tab 切换、Lookup 弹出层隐藏/显示。
* **业务防呆联动 (Hard Validation Lines)**：如果业务规则涉及输入值校验或限制（例如毛利过低锁定审批按钮），必须使用 JS 获取字段输入值，动态控制 Warning Bar（信息栏）的显示与隐藏，以及命令栏中相关按钮的禁用类名 (`disabled`) 及点击拦截。

## 示教范例 (Few-Shot Training)

以下是当用户要求"**设计一个客户实体，字段包含名称、归属地域、预期毛利率、终端规模，当毛利率低于25%且规模低于200万时防呆拦截**"时，Agent 应输出的 HTML 结构逻辑。

*参考模板：skill 内路径 `./examples/d365_prototype_template.html`*

> [!IMPORTANT]
> **模板是"客户"实体的表单，客户属于活动关联实体，所以模板里有右栏时间线——这一栏不可照搬。** 换成产品、价目表、明细表、配置表等实体时，右栏时间线必须整栏去掉，表单主体改为 `col-12` 单栏。模板里可无脑复用的是骨架、命令栏、字段控件与防呆联动，**不是时间线**。

在上述模板中，我们通过 JS 监听 `field-target-margin` 和 `field-client-revenue`：

1. 动态运算 `customer_classification` (S/A/B+/B/C/F) 的算分逻辑。
2. 判定分数是否低于 B+ 级，从而动态控制 Warning Bar（类名 `.d365-message-bar`，元素 id `d365-warning-bar`）显隐，并对 `btn-submit-approval` 添加或移除 `disabled` 类。

Agent 在多轮交互中接收到修改请求（如："往基本信息添加一个必填的联系电话字段"）时，**只能定位到对应 Section，加入对应的标准 Field 片段，绝不能重写或漏写原有 CSS 结构**。

## 输出要求

- 多轮迭代修改时只做最小必要改动，定位到对应 Section 增删字段，禁止重写整个文件。
- 防呆联动必须同时实现 Warning Bar 显隐 + 按钮 disabled 拦截，缺一不可。
