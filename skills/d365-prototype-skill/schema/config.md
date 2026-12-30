# 布局配置（模型唯一需要读的规范）

写原型不再写 HTML。写一份 **JSON 配置**，跑一条命令，得到 HTML + CSS。

```
python -I -X utf8 build.py 项目配置.json          # 构建（校验不过不出文件）
python -I -X utf8 build.py 项目配置.json --check  # 只比对：产物有没有被手改
```

产物永远是两个文件：`out/<app.file>` 与同目录的 `d365-fluent-ui-lite.css`。
**产物不要手改**——下一次构建会覆盖它，`--check` 也会报出来。配置表达不了的东西，
先向用户说明原因并确认，再用 `raw` 逃生舱；标准组件（页面骨架 / 站点地图、列表、表单、子网格、
QVF、BPF、仪表板、弹窗、命令栏）能覆盖的需求不许绕开标准组件。

## 两条铁律

1. **配置里只写字段名，永不写字段标签。** 标签一律从字段表的 `displayname` 查。
   写错字段名 → 构建期直接报错，并列出该 Sheet 的可用字段。
2. **构建期只产生结构，运行期只产生交互。** 你不用（也不能）写 JavaScript：
   列表/查找/选项集/日期/时间线/多选的交互都在 `render/runtime.js` 里，一份。

## 顶层结构

```json
{
  "app":     { "name": "仙乐健康全球客户关系管理系统", "file": "prototype.html" },
  "fields":  "实体字段表.xlsx",
  "areas":   [ ... 侧栏区域 ... ],
  "dashboards": [ { "id": "view-dashboard", "label": "销售仪表板", "cols": 3,
                    "cards": [ ... 六类图表 ... ] } ],
  "entities":{ "accounts": { ... }, "contacts": { ... } },
  "rawViews":[ { "id": "view-settings", "label": "设置", "html": "<div>…</div>" } ]
}
```

| 键 | 说明 |
|---|---|
| `app.name` | 应用名。**同时**用于 `<title>` 与顶栏副标题（规范要求两者全局唯一，这里只有一处赋值） |
| `app.file` | 产物文件名，默认 `prototype.html` |
| `fields` | 字段表路径（相对配置文件）。默认同目录的 `实体字段表.xlsx` |
| `dashboards` | 仪表板视图（M2 已进渲染器，见下）。`id` 要能被区域引用 |
| `rawViews` | 逃生舱视图：只剩配置表达不了的整页才用；`id` 必须能被区域引用 |

### areas（侧栏）

```json
"areas": [ { "key": "sales", "label": "销售事业部", "badge": "XS",
  "groups": [ { "title": "客户与销售", "items": ["view-accounts", "view-contacts"] } ] } ]
```

`items` 里写**视图 id**：实体列表视图是 `view-<实体key>`，明细视图是
`view-<实体key>-detail`（明细视图不必写进侧栏）。`badge` 最多 2 个字。

## entities

```json
"accounts": {
  "sheet": "Account",          // 字段表 Sheet 名；缺省用 key
  "label": "客户",             // 侧栏 / 实体名 / 新建向导文案
  "primary": "name",           // 主属性字段名；缺省取字段表第一行
  "icon": "building",          // 实体图标，见 render/icons.py 的名字表
  "aliases": ["account"],      // 字段表 lookupto 的别名（D365 逻辑名），一般不用写
  "activities": true,          // 活动关联实体：决定能不能画时间线
  "list":  { ... },
  "form":  { ... }
}
```

`aliases` 只为一种情况存在：字段表 `lookupto` 里写的是 **D365 逻辑名**（假想例：写 `opportunity`
而 Sheet 名是 `Opportunities`），两边对不上——构建期会报错并告诉你在哪个实体上加哪一条
（例：`"aliases": ["opportunity"]`）。**能改字段表就改字段表，这才是数据卫生的正解**；
`aliases` 是字段表没修好之前的兜底，不是长期写法（黄金样本里已经一条都不剩）。

`activities` 一个布尔同时管两件事：时间线准入，以及（有了侧栏时）摘要 Tab 的
两栏布局。标了 `true` 就必须**恰好有一条**时间线，没标就**一条都不许有**——
两条都在构建期断言。

### list

```json
"list": {
  "name": "我的活跃客户",
  "columns": ["name", { "field": "new_geography" },
              { "field": "new_terminalscale", "width": 200 }],
  "rows": [ { "name": "仙乐健康科技股份有限公司", "new_geography": "中国" } ],
  "buttons": [ { "id": "bulk-assign", "label": "批量分配", "icon": "assign" } ]
}
```

- 列宽不写就用 `datatype` 的默认值（规范给的是区间，真实视图要逐列调）。
- 主属性列与所有 `datatype=lookup` 列**自动**是蓝链，不要手写。
- 右对齐、千分位、金额的 `¥`、精度全部由 `datatype` + `precision` 派生
  （数值控件带 `data-decimals`，运行期按它做编辑中的实时千分位、把超出精度的小数位
  卡住、收笔补齐，见 `../components/fields.md` §1.7）。
- `rows` 是原型里要显示的记录，同时也是**查找候选**和 QVF 的取值来源。

### form

```json
"form": {
  "record": { "name": "…", "new_geography": "中国" },   // 明细视图的初始记录
  "header": [ "new_geography", { "field": "statuscode", "label": "状态" },
              { "label": "综合评级", "value": "A级" } ],
  "icon": "building",
  "buttons": [ { "id": "submit-approval", "label": "提交审批", "icon": "send" },
               { "id": "configure-customerclass", "label": "分类规则", "icon": "gear",
                 "dialog": "custompage-customerclass" } ],
  "rules": [ ... ],              // 构建期：Warning Bar / 按钮禁用
  "uiRules": [ ... ],            // 运行期：显隐 / 必填 / 只读 / 赋值的业务规则式联动
  "bpf":    { ... },             // 业务过程流（可选）
  "dialog": { ... },             // 自定义页面弹窗（可选）
  "tabs": [ { "name": "摘要", "sections": [ ... ] } ]
}
```

`record` 缺省取该实体在 `list.rows` 里的第一条。表头既可以用字段名（标签与取值
都从字段表来），也可以用 `{label, value}` 写死一个静态值。

`buttons[]` 里多一个 `dialog: "<弹窗 id>"` ——这个按钮就用来打开下面那个弹窗
（规范要求弹窗由命令栏按钮触发）；不写 `dialog` 的按钮是纯装饰按钮。

### bpf（业务过程流）

```json
"bpf": {
  "name": "客户生命周期管理",         // 左侧流程名
  "duration": "当前阶段已开启 4 小时", // 可选
  "activeStage": 3,                  // 初始阶段（1 起）；必须 ≤ 阶段数
  "stages": [ { "label": "准入评估", "fields": ["new_customertype", "new_geography"] },
              { "label": "信用评估", "fields": ["new_creditlimit", "new_credithold"] } ]
}
```

阶段的 `fields` 与 Section 里同一套写法（字段名或 `{field, readonly, value,…}`）。
渲染器**派生**三件事，配置里一个字都不用写：

- 阶段 1..`activeStage-1` 的类名 `completed`、`activeStage` 的 `active`；
- **已完成阶段的字段一律只读**（锁定输入框 + 锁图标；开关这类控件在只读态
  也退回锁定输入框——只读就得真的点不动）；
- 每个圆点的对勾 SVG 常驻，显隐交给 CSS（运行期不生成任何 SVG）。

### dialog（自定义页面弹窗）

```json
"dialog": {
  "id": "custompage-customerclass",       // 命令栏按钮 / 子网格按钮靠它认领
  "title": "客户分类规则",
  "presentation": "quickcreate",          // 可选：dialog（缺省，居中弹窗）/ quickcreate（右侧面板）
  "entity": "service_package",            // 可选：字段按另一个实体解析（快速创建窗体）
  "fields": [ { "field": "new_customerclass", "value": "S级" } ],
  "qvf":    { "target": "part",                              // 可选：弹窗内嵌 QVF
              "fields": ["new_name"], "live": true },         // 不带节外壳与标题
  "cards":  [ { "title": "低于 B+ 级自动锁定", "desc": "…" } ],
  "cancel": "取消", "confirm": "保存规则",  // 可选，缺省「取消 / 保存」
  "confirmMsg": "客户分类规则已保存！"       // 可选，点主按钮后弹的提示
}
```

- `presentation` 省略时为 `dialog`：居中模态卡片。写 `quickcreate` 时改为**贴
  右缘、整高的快速创建面板**（遮罩、X / 取消 / 保存并关闭、遮罩与 ESC 不关的
  行为都不变）——对齐 D365 子网格「+ 新建」弹出的快速创建窗体。
- `entity` 省略时按声明它的实体解析（普通配置弹窗）。
- 写了 `entity` 时字段标签、类型、查找候选全部来自该实体，`record` 缺省为空对象——
  这是**关联实体的快速创建窗体**：子网格「+ 新建」按钮用 `actions[].dialog` 认领它，
  弹出的就是该实体的新建窗体（如「选购服务/备件包」）。这类字段不参与父表单的
  下钻回填（两个实体可能有同名字段），构建期自动打 `data-fixed`。
- `fields[]` 里的 `{field, ..., mapFromParent: true}` 表示该字段是**父记录映射**
  （对齐 Power Apps 多对一映射）：打开快速创建窗体时，运行期把当前明细视图的
  记录标题写进该字段；映射字段通常同时写 `"readonly": true`。
- `qvf` 可选：在弹窗里嵌一张快速视图窗体，字段键与 Section 的 `qvf` 相同
  （`target` / `fields` / `record?` / `live?`）。**不带节外壳、也不显示标题**：
  快速创建窗体不允许节，卡片直接排在 `fields` 之后（如物料编码字段下面）；
  这里写 `title` 不生效。`record` 缺省为空对象（快速创建时还没有关联记录），
  选物料等查找字段后由 `live` 即时刷新。

弹窗的三种行为是结构性质，不用你操心：初始关闭（`.show` 由运行期切）、
**点遮罩不关、按 ESC 不关**（想关只能点右上角 X 或页脚按钮）、页脚固定
「次按钮 → 主按钮」各一个。内容区只用标准组件：字段、`cards` 的设置卡片、
`qvf` 的快速视图窗体。

### dashboards

```json
"dashboards": [ {
  "id": "view-dashboard", "label": "销售仪表板", "icon": "dashboard",
  "cols": 3,                                   // 2 / 3 / 4 等分列
  "cards": [
    { "type": "stat",    "span": 1, "label": "累计客户数", "count": "accounts" },
    { "type": "stat",    "span": 1, "label": "在跟商机总金额",
      "sum": { "entity": "opportunities", "field": "new_estimatedvalue" },
      "trend": "+12.5%", "dir": "up", "caption": "较上季度" },
    { "type": "funnel",  "span": 2, "title": "商机阶段金额漏斗",
      "entity": "opportunities", "groupBy": "new_opportunitystage",
      "value": "new_estimatedvalue" },
    { "type": "pie",     "span": 1, "title": "客户地域分布",
      "entity": "accounts", "groupBy": "new_geography" },
    { "type": "bar",     "span": 3, "title": "线索来源分布",
      "entity": "leads", "groupBy": "new_leadsource" },
    { "type": "stacked", "span": 2, "title": "近四月销售额（按区域）",
      "categories": ["7月", "8月", "9月", "10月"],
      "series": [ { "name": "中国", "values": [4000000, 5200000, 4800000, 6100000] } ] },
    { "type": "table",   "span": 1, "title": "重点客户",
      "entity": "accounts", "columns": ["name", "new_terminalscale", "statuscode"],
      "sort": "new_terminalscale", "order": "desc", "limit": 5 }
  ] } ]
```

| type | 必需键 | 说明 |
|---|---|---|
| `stat` | `label` + 一个数据源 | 数据源三选一：`count:"<实体>"` 条数、`sum:{entity,field}` 求和、`value:"…"` 写死。`trend` / `dir:"up\|down"` / `caption` 可选 |
| `funnel` | `title,entity,groupBy,value` | 按选项集分类的金额漏斗，**阶段顺序取自字段表 `optionlist`**（可用 `stages:[…]` 覆盖），条宽由渲染器算 |
| `pie`  | `title,entity,groupBy` | 每类条数与占比由渲染器算，图例写「名称 (条数)」 |
| `bar`  | `title,entity,groupBy` | 分类横向条形图 |
| `stacked` | `title,categories,series` | `series[].values` 与 `categories` 等长 |
| `table` | `title,entity,columns` | `sort` / `order` / `limit` 可选；首列自动是蓝链，点它下钻到该实体明细视图（列映射与**行载荷**都由渲染器写——下钻后表单字段按本行的值回填） |

`span` 是这张卡占几列（1–4），同一行加起来应当等于 `cols`。
`groupBy` 的**分类口径默认取自字段表 `optionlist`**（没有 `optionlist` 时才退化为
「数据里出现过的取值」）——所以分组字段一般就是 `datatype=picklist` 的那个；
零值分类不画（空条没有意义）。`value` 写的字段要是 `money` / `decimal` 这类数值列。

### Section（Tab 里的块）

四层是一棵树：**视图 → Tab → Section → 字段名数组**。

```json
{ "title": "客户基本信息", "cols": 2,
  "fields": ["name", "new_geography", { "field": "new_creditlimit", "readonly": true }] }
```

| type（缺省 `fields`） | 写法 |
|---|---|
| `fields` | `{title, cols: 1\|2\|3, labelwidth?: 150\|180\|220, fields: [...], readonly?: true, showlabel?: false, subgrid?: {...}}`；`cols` 只支持 1–3 |
| `subgrid` | `{type:"subgrid", title, entity:"Contacts", columns:[...], rows:[...], actions:[{label, icon, msg \| dialog}], parentField?, hideWhenEmpty?}` |
| `qvf` | `{type:"qvf", target:"Account", title, fields:[...], record?, live?}` 只读单列 |
| `timeline` | `{type:"timeline", title, items:[{icon, title, date, desc}]}` |
| `raw` | `{type:"raw", html:"…"}` 逃生舱 |

子网格 `actions[]` 是右上角的按钮：只写 `label` 是装饰按钮；`msg` 点击弹提示；
`dialog` 打开本表单 `form.dialog` 声明的弹窗——配 `dialog.entity` 指另一实体时，
弹出的就是该实体的快速创建窗体（对齐 D365 子网格「+ 新建」）。`dialog` 与 `msg`
只能二选一。

`hideWhenEmpty: true`：运行期按 `parentField` 过滤后，当前记录下没有任何匹配
行时，连同子网格所在 Section（含标题）一起隐藏；切到有匹配行的记录时恢复。
依赖 `parentField` 做判断，没写 `parentField` 会构建失败。

字段行可以只是字段名，也可以是
`{field, readonly, value, options, placeholder, span, rowspan, mapFromParent}`。
`mapFromParent` 用于快速创建窗体的父记录映射，见上一节 `dialog`。
`options` 用于字段表里没有的多选（`datatype` 之外的类型，显式声明才出现）。
`datatype=lookup` 时 `options` **不参与控件选择**：查找永远渲染查找控件；
写 `options: []` 表示「目标实体未声明，跳过候选解析」，控件仍是标准查找框，
只是候选为空（不会被当成多选）。

`labelwidth` 是 Section 标签列宽（对应 FormXML 的 `labelwidth`），
可选 `150`（默认）/ `180` / `220`；长标签可加到 220，避免被省略号截断。

`showlabel: false` 对应 FormXML 的 section `showlabel=false`：只画卡片、
不画标题。注意 `uiRules` 的 `sections` 目标按标题元素定位，标题隐藏的节
当前无法被运行期规则命中——配置了也是空操作。

`fields` 节还可以带一个 `subgrid`（写法同 `type:"subgrid"`，但不写 `type`）：
子网格渲染在字段下方、同一张卡片内。它仍是一个二级 Section，因此
`uiRules` 的 `sections` 目标可以直接按它的 `title` 单独显隐，不会把整张
字段卡一起藏掉。共享 CSS 会去掉二级卡片的重复外观与标题，视觉上仍是
一节；子网格自己的 header 继续显示标题。

`fields` 数组里还可以插一条 `{"raw": "<div>…</div>", "span": 2}`：渲染成嵌在
Section 网格里的跨列 Web 资源占位（`span` 省略时占满整行）。它与整节
`type:"raw"` 的逃生舱不同——字段仍由标准控件渲染，规则目标也不受影响。

`fields` 数组里也可以插一条 `{"qvf": {...}, "span": 1}`：QVF 卡直接排进字段
网格（`qvf` 写法同 `type:"qvf"`）。QVF 与字段是同级组件，**不再套一层
Section**。两列网格里按 `["字段A", "字段B", qvfA, qvfB]` 排列时，两张卡各占
一格，分别落在字段 A / B 正下方；`span` 省略时占满整行。卡仍带
`data-qvf-ref` / `data-qvf-records`，下钻与 `live` 行为与独立 QVF 节一致。

普通字段同样可以跨列：`{"field": "new_remarks", "span": 2}`（`span` 取
1..`cols`）。备注这类长文本用它占满整行，标签和控件仍由标准字段控件渲染。
`rowspan: N`（1..6）对应 FormXML 的 cell `rowspan`，用 `grid-row: span N`
跨行；被它覆盖的后续行不要再补空占位，否则纵向会双倍占位。

**只读**：`readonly: true`（或整个 Section `readonly: true`）时，字段一律渲染成
锁定文本框 + 标签上的锁图标——选项集/查找/日期/开关都不保留可交互控件。

**QVF 的 `target` 与子网格的 `entity`** 都必须在 `entities` 里声明过；
匹配时按实体 key、字段表 Sheet 名、或实体的 `aliases`。
子网格/QVF 的目标实体如果没有 `form`，则没有明细视图，下钻目标为空。
QVF 写 `"live": true` 时，渲染器把目标实体的记录池按主属性挂到卡上：在同一窗体里
改绑定的查找字段（如快速创建窗体选物料），卡的取值立即换成新记录；不写则只在
下钻换记录时跟随（`data-refs`）。

子网格可以写 `parentField`（子实体上指向当前实体的查找字段名）。声明后，从列表
下钻换记录时，只显示该查找值等于当前记录主属性的行，状态栏的「行: N」同步更新；
不写则维持静态示例表（所有行始终显示）。
渲染器允许省略 `form`（用于纯列表实体），但**交付标准要求站点地图上的每个业务实体都必须配置 `form`**，并给每张菜单列表准备像样的示例数据（建议 ≥5 行）。

### rules（业务规则的声明式写法）

```json
"rules": [ { "when": "new_targetmargin < 25 and new_creditlimit < 3000000",
             "warn": "毛利率低于 25% 且信用额度不足 300 万，需上级审批后方可提交。",
             "disable": ["submit-approval"] } ]
```

- 表达式是**受限**语法：`字段名 比较符 字面量`，用 `and` / `or` 连接，不支持括号。
  能用到的判断只有「几条与或」——需要复杂逻辑就是该落到真系统的信号。
- `disable` 里写**自定义按钮的 id**（`buttons[].id`）。
- 求值时机是**构建期**，针对 `form.record`。产物里 Warning Bar 的显隐与按钮的
  disabled 就是这个初始状态，**运行期不重算**（核心不变量的直接后果）。
  若要随编辑实时重算，走 M2：runtime 读属性重算，也只写已有节点的文本与类名。

### uiRules（运行期联动：业务规则式）

对应 D365 的**业务规则（Business Rule）** + 窗体事件的动作模型：条件命中时
设置可见性、必填性、只读性，或给字段赋字面量。与上一条 `rules` 不是一回事——
`rules` 是构建期的一次性防呆（Warning Bar / 按钮禁用），`uiRules` 是运行期随字段
变化实时重算的联动。

动作白名单（与窗体事件裁定一致）：**可见性 / 必填 / 只读 / 赋值**。样式与颜色、
动态创建 DOM、客户端导出、全表单 DOM 监听都不在 `uiRules` 里，也不允许写在
`raw` 脚本里（`raw-script` 断言组会拦）。

```json
"uiRules": [
  { "name": "特批申请：只留特批相关字段",
    "when": "new_policy_category == 特批申请",
    "show": { "fields": ["new_special_limit_ratio"],
              "sections": ["特批限量限比"],
              "buttons": ["rpdf-submit-btn"] },
    "hide": { "fields": ["new_recruit_limit_ratio"],
              "sections": ["签单返阶梯"],
              "tabs": ["渠道价格与利润"] },
    "required": ["new_special_limit_ratio"],
    "readonly": ["new_policy_category"],
    "set": { "new_approval_status": "待审批", "new_is_recruit_model": false } },

  { "name": "终态：隐藏终止按钮",
    "when": "new_accrual_voucher_status == 已自动终止 or new_accrual_voucher_status == 已手工终止",
    "hide": { "buttons": ["rpdf-terminate-btn"] } }
]
```

- **条件语法**与 `rules` 完全相同：`字段名 比较符 字面量`，用 `and` / `or` 连接，
  不支持括号。字段必须是这个表单 Section 里真实存在的字段；它同时是规则的触发点
  （该字段 `change` 时重算）。
- **可见性目标**分四组：`fields`（字段的 schema name）、`sections`（Section 标题，
  含 `fields` 节里内嵌子网格的二级 Section 标题）、`tabs`（Tab 名称）、
  `buttons`（`form.buttons[].id`，只限自定义按钮）。
  标题 / 名称 / id 必须在**本表单内唯一**，否则构建期报错——规则靠它们定位，
  重名就无法确定藏哪一个。
- **字段动作**：`required` / `optional` 控制必填星号；`readonly` / `editable`
  控制只读外观（输入框置 `disabled`，选项集 / 查找 / 日期 / 开关这类自定义控件
  置 `aria-disabled`，外观统一由 `.d365-runtime-readonly` 承担）。默认状态取
  构建期字段元数据（`requiredlevel` / 只读派生），规则只覆盖命中后的状态。
- **重复锚点**：同一字段在 BPF 与 Section 各有一份控件时，改任意一份都会先把值
  同步到其余锚点、再重算规则（规则读到的永远是刚改的值）；`required` / `optional`
  作用于每一份**可编辑**锚点，构建期派生的只读副本保持只读、不加运行期星号；
  `readonly` / `editable` 同样作用于所有锚点，但 `editable` 不会解开构建期就锁定的
  副本（BPF 已完成阶段仍只读）。
- **赋值动作**：`set` 是「字段名 → 字面量」，值只能是字符串 / 数字 / 布尔值 /
  null（布尔转「是 / 否」，null 转空串）。赋值走标准回填路径，**不派发 change**；
  `set` 在同一个规则里先于显隐执行，命中后不会因为条件转假而回滚。复杂计算留在
  窗体事件的 `D365.setValue` 里，不要塞进条件表达式。
- **语义**：可见性目标默认可见；规则按声明顺序执行，条件命中的规则应用它的动作，
  **后面的命中覆盖前面的**。`show` 只用于覆盖前面规则造成的隐藏，单独写 `show`
  不会改变默认可见的状态。
- **求值时机**：表单载入 / 列表行下钻回填完成后各算一次；之后条件字段触发
  `change` 时重算（文本 / 数字输入框在失焦时触发，选项集 / 查找 / 日期 / 开关 /
  多选在选定后由 runtime 派发）。只切已有节点的类名与 `disabled`，不生成 DOM。
- 目标 Section 只能是渲染器产出的 Section（`fields` / `subgrid` / `qvf` / `timeline`）；
  `raw` 里的 HTML 构建期不可见，不能作为目标。
- 这是**原型交互**的声明式写法，不替代真系统里的 D365 业务规则；两者语义对齐，
  迁移时条件与动作可以一一对应。

#### 窗体事件标准 API（raw 脚本）

`raw` 里确有计算逻辑时，只允许通过 `runtime.js` 暴露的标准 API 操作表单，
不要直接写控件的 DOM / 样式。可用入口：

| API | 作用 |
|---|---|
| `D365.setValue(viewId, field, value, fire)` | 写字段值；`fire=true` 时派发 change |
| `D365.setReadOnly(viewId, field, on)` | 设置字段只读（输入框 `disabled`，自定义控件 `aria-disabled`） |
| `D365.onChange(viewId, field, handler)` | 给指定字段绑定 change（替代全局 `input` / `change` 委托） |
| `D365.onRecordLoad(viewId, handler)` | 列表行下钻 / 表单载入后回调（替代 `MutationObserver`） |
| `D365.applyUiRules(viewId)` | 手动重算 `uiRules`（通常由 runtime 自动调用） |

视图里的 `<script>` 在解析期就会执行，早于页面末尾内联的 runtime；页头已放排队
占位（`window.D365.__queue`），所以脚本里直接写 `D365.setValue` 等调用是安全的，
runtime 就绪后按原顺序补放。`onRecordLoad` 在表单**初始载入**与每次列表行下钻后
都会触发。

允许：赋值、显隐、必填、只读、自定义弹窗与 `alert` 提醒。
禁止：行内样式 / 改颜色、`document.createElement` / `innerHTML` 等动态 DOM、
`Blob` / `URL.createObjectURL` 等客户端导出、`MutationObserver` 等全表单监听。
构建期由 `raw-script` 断言组扫描 `.d365-form-workspace` 内的 `<script>`。

## 逃生舱 raw

```json
"rawViews": [ { "id": "view-settings", "label": "设置", "icon": "gear",
                "html": "<div class=\"d365-settings-grid\">…</div>" } ]
```

Section 里也可以放 `{"type":"raw","html":"…"}`。规则只有一条：**它就该是渲染器
将来会产出的文本**（下一个里程碑把它平移进渲染器，不是重写）。
raw 里若放了控件，自己保证 `data-field` / `data-action` 约定一致。

**用之前先和用户确认**，说明标准组件为什么覆盖不了。标准组件本身的样式 / 行为
需要调整时，改共享的通用样式（`assets/d365-fluent-ui-lite.css` 或 `render/`），
不要在一个项目里写自定义 CSS / 行内样式，也不要只改这一个产物。

BPF / 仪表板 / 自定义弹窗在 M2 已经进渲染器（上面三节），**不要再走 raw**。

## 构建会替你挡掉的错

| 写错了 | 构建期行为 |
|---|---|
| 字段名不在字段表 | 报错并列出该 Sheet 可用字段 |
| 选项集取值不在 `optionlist` | 报错并列出合法选项 |
| `cols: 4` | 报错（CSS 只到 3） |
| 活动关联实体没画/多画时间线 | 报错 |
| 区域引用了没声明的视图 | 报错并列出已声明视图 |
| 字段表里没有的 Sheet | 报错并列出全部 Sheet |
| `bpf.activeStage` 超出阶段数 | 报错并给出合法区间（初始阶段写死在配置里） |
| `dialog` 缺 `id` / `title`，或 `fields`+`cards`+`qvf` 都空 | 报错 |
| `dialog.presentation` 不是 `dialog` / `quickcreate` | 报错 |
| `dialog.qvf` 缺 `target` 或 `fields` | 报错 |
| `buttons[].dialog` 指向没有的弹窗 | 报错 |
| 子网格 `actions[].dialog` 指向本表单没有的弹窗 | 报错 |
| 子网格 `actions[]` 同时写 `dialog` 与 `msg` | 报错 |
| 图表 `span` 不在 1–4、`cols` 不是 2/3/4 | 报错 |
| `stat` 的 `value`/`count`/`sum` 写了两个或零个 | 报错（数值来源只能一个） |
| `stacked.series[].values` 与 `categories` 不等长 | 报错 |
| 图表 `groupBy` 的取值一条都没匹配上 | 报错（分组的取值必须来自字段表 `optionlist`） |
| `uiRules` 条件字段不在本表单 Section 里 | 报错（规则不能被不存在的控件触发） |
| `uiRules` 目标字段 / Section 标题 / Tab 名称 / 按钮 id 找不到 | 报错并列出可用的目标 |
| `uiRules` 的 `set` 不是非空对象，或值不是标量 | 报错（只接受字符串 / 数字 / 布尔 / null） |
| 有 `uiRules` 时 Section 标题 / Tab 名称 / 按钮 id 重复 | 报错（按名称定位，重名无法确定目标） |
| raw 脚本使用动态 DOM / 行内样式 / 客户端导出 / MutationObserver | 报错（窗体事件只允许显隐 / 必填 / 只读 / 赋值，弹窗与提醒除外） |

产物层面还有一层断言（`validate.py`）：类名白名单、禁行内样式、禁 Emoji，
命令栏按钮序列、必填星号 ↔ `requiredlevel`、只读三件套、列表蓝链逐格、
金额格式、日历骨架 42 格且初始为空、下钻目标存在……**断言不过就不出文件**。

## 已知的数据卫生问题（动字段表时要一起修）

- **已修（2026-10-16）**：国家 / 省份 / 城市三个基础数据实体原本在字段表里没有 Sheet
  （登记藏在模板注释里）→ 已补录 `Country` / `State` / `City` 三个 Sheet，各 4 个字段。
- **已修（2026-10-16）**：`CostingSheets.new_opportunityid` 的 `lookupto` 原本写 D365 逻辑名
  `opportunity`，与 Sheet 名 `Opportunities` 对不上（靠配置的 `aliases` 兜住）→ 已改成 Sheet 名，
  `aliases` 从黄金样本配置里删掉。
- **已修（2026-10-16）**：`Account.new_customerclass` 原本是 `string`，规范示例是 `picklist`
  + 6 选项（S/A/B+/B/C/F）→ 字段表改成 `picklist` 并补齐 `optionlist`。
- **已修（2026-10-16）**：`Opportunities.new_winrate`（赢率 %）precision=0 → 改成 2
  （「百分比 → precision 2」）。
- **已修（2026-10-16）**：Leads 的 `new_salesstage`（`1-Contact`/`2-Qualified`…）与
  `new_leadsource`（半英半中）→ 选项集改为中文标签（品牌名 Instagram / Facebook 保留原文），
  与「一律中文」对齐。
- **字段表指纹**：`bb830f596f6f` → `38910145450b` → `c86412fcbf0f` → `0f911bbf1471`
  （最后一步是上面三条数据卫生修复）。字段表一改，`golden.json` 里的
  `field_table_sha1` 与 `config_hash` 都要跟着重建。
- **未修**：`Activities.new_regarding` 字段表是 `string`，语义上是多态 lookup——
  以字段表为准（原型照字段表渲染，正是为了让这类问题显式可见）。

## 已裁定：与散文措辞不一致的十处

散文规范与渲染器行为有出入的地方，一次裁定掉，之后**以本表为准**
（黄金样本覆盖到哪、没覆盖哪，见 `../examples/客户关系/README.md`）：

| 处 | 散文怎么说 | 裁定（渲染器怎么做） |
|---|---|---|
| 查找字段 / 查找列的蓝链点击 | `metadata/field-table.md`：「点击跳转至关联实体」 | 跳**本实体**明细视图——与手写模板 `examples/d365_prototype_template.html` 实际行为一致。跨实体跳转要把目标记录的取值带进 DOM，属于 M2 的关联记录卡片 |
| 多选选项集 | `components/fields.md` §5 有完整控件规范 | 字段表的 datatype 表里**没有**多选类型 → 多选只经配置的 `options` 显式声明出现，不在字段表里凭空造类型 |
| BPF / 仪表板 / 自定义弹窗 | 各有主题文档 | **2026-10-16 M2 已全部进渲染器**（`bpf` / `dashboards` / `dialog` 三节）：raw 里那段 HTML 由渲染器函数产出，手写模板已按同一套断言回归 |
| 已完成阶段的只读态 | `components/form.md` 只说「下拉面板内的只读字段三件套齐全」 | **只读由构建期按 `activeStage` 派生**（`阶段号 < activeStage` ⇒ 只读三件套），两条路径一致；TwoOptions 这类没有锁定变体的控件在只读态**退回锁定输入框**——只读就得真的点不动，留个还能点的开关是假的 |
| BPF 阶段连接线与对勾 | `components/form.md` 曾写 `.d365-bpf-connector`（40×2px 元素、已完成变绿） | **没有连接线元素**：阶段间横线是 `.d365-bpf-track-scroll` 的 2px 渐变背景，不随状态变色；对勾 SVG **常驻每个圆点**、由 `.completed` 显形，运行期一律不生成 SVG。手写模板两者原先都不符合（连接线没有，但对勾只写在已完成阶段的圆点里），2026-10-16 已照散文重写；此后结构由 `validate.py <产物.html> --only bpf`、交互由 `examples/template-probe.js` 守 |
| 子网格蓝链的颜色 | `components/grid.md`：主属性 / lookup 列必须是蓝链 | **类名在 ≠ 样式生效**：子网格里 `.d365-subgrid-table td`（0,1,1）的 `color` 压过 `.d365-link-cell`（0,1,0），格子有类名却是黑的——CSS 补了 `.d365-subgrid-table td.d365-link-cell`；`probe.js` 改成用 `getComputedStyle` 逐格比对链接蓝，不再只查类名 |
| 弹窗的开关写法与内容区组件 | `components/custom-page.md` 示例用 `onclick="openCustomPage('id')"` / `closeCustomPage('id')` 全局函数 | **两种写法都合法**，断言只认「有没有通路」：渲染器产出 `data-custom-page` / `data-action="close-page"` 委托，手写产物的 `onclick` 全局函数同样放行。内容区的「标准组件」判据是**有没有样式**：`.d365-field`、`.d365-setting-card`，以及样式库里的 `.d365-biz-*` / `.d365-webresource-*` 面板类族 |
| 列表/子网格状态栏的左内边距 | 散文未规定「与谁对齐」 | 以**「文字与卡片内容左缘（标题行文字）对齐」**为准：`.d365-grid-status-bar` 左内边距为 0（顶层列表那 12px 缩进由 `.d365-grid-container` 承担，子网格没有外层缩进，同一个类名才在两处落在同一条竖线上）；`probe.js` 量像素断言 |
| 状态栏的形态与文案 | `components/grid.md` §2 示例写 `<span>行: 1</span><span>已选定: 0</span>`（两个 span 常在，「0」也显示）；渲染器 `runtime.js` 原先自己写一套「已选 N / 行: M」 | 以**「总数常驻 + 选中段才出现」**为准：构建期写死的 `<span>行: N</span>` 运行期只读不改，选中行后追加 `<span>已选定: N</span>`，全部取消后整段移除。手写模板本来就是两个 span，2026-10-16 渲染器改成同一形态（此前同一块状态栏，两个路径文案不同）；散文示例里的 `已选定: 0` 已删。（选中数是交互状态不是实体数据，运行期生成这个 `span` 不碰核心不变量） |
| 列表首列复选框的点击范围 | `components/grid.md` §3：第一个 `<td>` 加 `onclick="event.stopPropagation()"`「防止冒泡」 | **「防止冒泡」只说了半句——那一下还必须是「勾选该行」**：点对勾方块、点格子空白、点整行三路同效，并同步 `.selected` / 状态栏 / 表头方块（全勾上才算勾上，无半选态）；表头方块全选/全不选；复选框列列头不点亮排序指示器。两个坑：`.d365-checkbox-container` 是 `<label>`，点方块时点击被转发给 `<input>` 又冒泡回文档级处理器，**同一个点击处理两遍等于没勾**（处理器按 `target` 是不是 `<input>` 分流，非 `<input>` 时 `preventDefault` 掐转发）；格子上那句 `stopPropagation` 在冒泡阶段，补「点空白」只能挂捕获阶段、判据 `e.target === cell`。2026-10-16 两条路径同此，`probe.js` 的 `check-*` 与 `template-probe.js` 的 `check-*` / `subgrid-*` 断言守；探针一律用真实鼠标事件（`{bubbles,cancelable}`）打用户真能点到的元素，`input.click()` 会绕开 `<label>` 转发测出假通路 |
