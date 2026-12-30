# -*- coding: utf-8 -*-
"""字段控件的**唯一** datatype 分发点（对应规范 components/fields.md）。

模型不再「查表选控件」——它连选的机会都没有：字段一旦在字段表里标了 datatype，
这里就只有一个分支能产出它。红线③（字段必须物理映射真实类型）由此成为结构性质。

控件一律带 `data-field="<schemaname>"` 作为回填锚点：
  - 不写 id，避免同名字段在多 Tab / 多 Section 重复时产生重复 id；
  - 运行期只按 data-field 找元素写值，不新建 DOM（见 __init__.py 的核心不变量）。
"""

import html as _html

from .icons import ICON

# 查找候选行的明细字段：只取这些标量类型，memo/bool 挤在一行里没有信息量
DETAIL_TYPES = ('string', 'picklist', 'lookup', 'int', 'decimal', 'money', 'datetime')
DETAIL_LIMIT = 4


def esc(text):
    """属性值与文本统一转义。"""
    return _html.escape(str(text), quote=True)


def _attr(name, value):
    return ' %s="%s"' % (name, esc(value)) if value not in (None, '') else ''


# ---------------------------------------------------------------- label 区

def field_label(f, readonly=False, show_required=True):
    """字段标签行：标签 + 必填星号（由 requiredlevel 派生）+ 只读锁。"""
    parts = ['<div class="d365-field-label-container">']
    parts.append('<span class="d365-field-label" title="%s">%s</span>'
                 % (esc(f.desc), esc(f.label)))
    if show_required and f.required and not readonly:
        parts.append('<span class="d365-field-required">*</span>')
    if readonly:
        parts.append('<span class="d365-field-readonly">%s</span>' % ICON('lock'))
    parts.append('</div>')
    return ''.join(parts)


def field(f, control_html, readonly=False, show_required=True, fixed=False,
          span=None, rowspan=None, parent_map=False):
    """字段公共骨架 .d365-field = 标签行 + 控件。

    fixed=True 给「取值由配置写死」的字段打 `data-fixed`：这类字段不参与
    下钻回填（运行期按记录回填会把配置写死的值冲掉），见 runtime.fillField。
    span / rowspan 让字段在 Section 网格里跨列 / 跨行（与 raw 项共用
    `.d365-field-span-N`）。
    parent_map=True 给快速创建窗体的映射字段打 `data-parent-map`：打开弹窗时
    运行期按多对一关系填入当前明细记录的值（见 runtime.mapParentFields）。
    """
    attrs = ''
    if fixed:
        attrs += ' data-fixed="1"'
    if parent_map:
        attrs += ' data-parent-map="1"'
    if f.required and not readonly and show_required:
        attrs += ' data-required="1"'
    if readonly:
        attrs += ' data-readonly="1"'
    cls = 'd365-field' + (' d365-field-span-%d' % span if span else '') \
        + (' d365-field-rowspan-%d' % rowspan if rowspan and rowspan > 1 else '')
    return ('<div class="%s"%s>%s<div class="d365-field-control">%s</div></div>'
            % (cls, attrs,
               field_label(f, readonly=readonly, show_required=show_required),
               control_html))


# ---------------------------------------------------------------- 各控件

def _text(f, value, readonly=False):
    if readonly:
        return ('<input type="text" class="d365-input locked"%s value="%s" readonly>'
                % (_attr('data-field', f.name), esc(f.input_text(value))))
    return ('<input type="text" class="d365-input"%s value="%s"%s%s>'
            % (_attr('data-field', f.name), esc(f.input_text(value)),
               _attr('maxlength', f.maxlength if f.dtype == 'string' else ''),
               ' placeholder="%s"' % esc(f.label) if f.dtype == 'string' else ''))


def _memo(f, value, readonly=False):
    return ('<textarea class="d365-input-textarea%s"%s%s%s>%s</textarea>'
            % (' locked' if readonly else '', _attr('data-field', f.name),
               ' readonly' if readonly else '',
               '' if readonly else ' placeholder="输入%s"' % esc(f.label),
               esc(value or '')))


def _decimals(f):
    """数值控件的小数位数——运行期「实时千分位 + 收笔补精度」的唯一依据。

    整数恒为 0（规范 components/fields.md §1.3）：字段表若给 `int` 标了非零
    precision，列表与 `input_text` 会照它渲染小数，而整数控件又不该收小数点
    ——校验器会把这条数据卫生问题当场报出来，这里不替它圆场。
    """
    return 0 if f.dtype == 'int' else f.precision


def _integer(f, value, readonly=False):
    cls = 'd365-input d365-input-integer' + (' locked' if readonly else '')
    return ('<input type="text" inputmode="numeric" class="%s"%s value="%s" placeholder="0"%s%s>'
            % (cls, _attr('data-field', f.name), esc(f.input_text(value)),
               _attr('data-decimals', _decimals(f)),
               ' readonly' if readonly else ''))


def _decimal(f, value, readonly=False):
    """小数：`type="text"`，与 _money / _integer 同一条路（**不是** type=number）。

    值走 input_text() → 带千分位（`2,999.00`），而 `type="number"` 的字面值
    只接受 `^-?\\d*\\.?\\d*$`，浏览器会**静默丢弃整个 value**——控件显示空白，
    列表 / 表头 / 仪表板却正常，是「原型坏了」而不是小瑕疵（台铃价格模块
    试跑实测：15 个 decimal 控件里 3 个中招，正是两个主金额字段）。
    D365 的小数本来就是文本框，千分位该显示出来。
    """
    cls = 'd365-input d365-input-decimal' + (' locked' if readonly else '')
    return ('<input type="text" inputmode="decimal" class="%s"%s value="%s" placeholder="0.00"%s%s>'
            % (cls, _attr('data-field', f.name), esc(f.input_text(value)),
               _attr('data-decimals', _decimals(f)),
               ' readonly' if readonly else ''))


def _money(f, value, readonly=False):
    """货币：**`¥` 前缀是独立元素**（`¥` 不进 value，否则运行期回填与格式化都得
    替它擦屁股），输入框与整数 / 小数走同一套 data-decimals 契约。"""
    inp = ('<input type="text" inputmode="decimal" class="d365-input%s"%s value="%s" placeholder="0.00"%s%s>'
           % (' locked' if readonly else '', _attr('data-field', f.name),
              esc(f.input_text(value)), _attr('data-decimals', _decimals(f)),
              ' readonly' if readonly else ''))
    return '<div class="d365-input-currency"><span class="d365-currency-prefix">¥</span>%s</div>' % inp


def _bool(f, value, readonly=False):
    """TwoOptions：值一律渲染为「是 / 否」文字，不预设 selected 态。

    只读态**退回锁定输入框**（与 _text 同一副样子）：样式库里没有开关的
    锁定变体贴法，滑块留在那里就是个还能点的可编辑控件——「已完成阶段的
    字段只读」在界面上必须真的点不动，所以只读一律走 `.d365-input.locked`。
    """
    on = f.cell_text(value) == '是'
    if readonly:
        return ('<input type="text" class="d365-input locked"%s value="%s" readonly>'
                % (_attr('data-field', f.name), '是' if on else '否'))
    return ('<div class="d365-control-toggle%s"%s>'
            '<div class="d365-control-toggle-track"><div class="d365-control-toggle-thumb"></div></div>'
            '<span class="d365-control-toggle-label">%s</span></div>'
            % (' on' if on else '', _attr('data-field', f.name), '是' if on else '否'))


def _picklist(f, value, readonly=False):
    """选项集：显示值与下拉里的 selected 态必须一致，且只能取 optionlist 内的标签。"""
    shown = f.input_text(value)
    if shown and shown not in f.options:
        shown = ''
    opts = []
    for o in f.options:
        opts.append('<div class="d365-optionset-option%s" data-value="%s">'
                    '<span class="d365-optionset-check-icon">%s</span><span>%s</span></div>'
                    % (' selected' if o == shown else '', esc(o), ICON('check16'), esc(o)))
    return ('<div class="d365-control-optionset"%s>'
            '<div class="d365-optionset-input" tabindex="0">'
            '<span class="d365-optionset-value">%s</span>%s</div>'
            '<div class="d365-optionset-dropdown">%s</div></div>'
            % (_attr('data-field', f.name), esc(shown),
               ICON('chevron_down', cls='d365-optionset-caret'), ''.join(opts)))


def _datepicker(f, value):
    """日期控件：弹层骨架（表头 / 7 个星期标题 / 42 个日期格 / 今天）全部在构建期产出。

    42 个格子运行时只被**写入文字与类名**，不新建节点——这是核心不变量在
    这个控件上的落点：模板的日历是 JS 拼 innerHTML 拼出来的，这里反过来。
    """
    heads = ''.join('<div class="d365-datepicker-day-header">%s</div>' % d
                    for d in '日一二三四五六')
    cells = '<div class="d365-datepicker-day"></div>' * 42
    return ('<div class="d365-control-datepicker"%s>'
            '<div class="d365-datepicker-input" tabindex="0">'
            '<span class="d365-datepicker-value">%s</span>%s</div>'
            '<div class="d365-datepicker-dropdown">'
            '<div class="d365-datepicker-header">'
            '<span class="d365-datepicker-nav" data-nav="-1">%s</span>'
            '<span class="d365-datepicker-month"></span>'
            '<span class="d365-datepicker-nav" data-nav="1">%s</span></div>'
            '<div class="d365-datepicker-grid">%s%s</div>'
            '<div class="d365-datepicker-footer">'
            '<span class="d365-datepicker-today">今天</span></div>'
            '</div></div>'
            % (_attr('data-field', f.name), esc(value or ''),
               ICON('calendar', cls='d365-datepicker-icon'),
               ICON('caret12_down', cls='d365-caret-12'),
               ICON('caret12_down', cls='d365-caret-12'),
               heads, cells))


def _lookup(f, value, target=None, records=None, placeholder=None):
    """查找：完整结构（输入框 / 放大镜 / 下拉面板 / 明细行 / caret / footer）。

    每个候选行都必须是「图标 + 主名称 + 明细行 + caret」四件套，
    光板 item 不合格（规范 components/fields.md 查找字段 #8/#11）。

    面板是「header + list + footer」三段：**滚动的是 list**，header/footer 是固定件
    （2026-10-16 用户裁定：要滚动时只有 items 滚）。items 因此必须包一层容器——
    没有它，250px 封顶之后跟着滚的就是整个面板，表头表尾一起跑掉，footer 里的
    「+ 新建」还得下滚才够得着。
    """
    label = target.label if target is not None else '记录'
    ph = placeholder or ('选择%s...' % label)

    detail_names = []
    if target is not None:
        for name in target.order:
            tf = target.fields[name]
            if name == target.primary or tf.dtype not in DETAIL_TYPES:
                continue
            detail_names.append(name)
            if len(detail_names) >= DETAIL_LIMIT:
                break

    items = []
    for rec in (records or []):
        details = []
        for name in detail_names:
            tf = target.fields[name]
            text = tf.cell_text(rec.get(name))
            if text:
                details.append('<span class="d365-lookup-item-detail">%s</span>' % esc(text))
        title = esc(rec.get(target.primary if target is not None else 'name', ''))
        items.append(
            '<div class="d365-lookup-item" data-value="%s">'
            '<span class="d365-lookup-item-icon">%s</span>'
            '<div class="d365-lookup-item-text">'
            '<span class="d365-lookup-item-title">%s</span>%s</div>%s</div>'
            % (title, ICON('folder'), title,
               '<div class="d365-lookup-item-details">%s</div>' % ''.join(details) if details else '',
               ICON('chevron_down', cls='d365-lookup-expand-caret') if details else ''))

    return ('<div class="d365-control-lookup">'
            '<input type="text" class="d365-input"%s value="%s" placeholder="%s" readonly>'
            '<span class="d365-lookup-btn">%s</span>'
            '<div class="d365-lookup-dropdown">'
            '<div class="d365-lookup-dropdown-header">%s</div>'
            '<div class="d365-lookup-dropdown-list">%s</div>'
            '<div class="d365-lookup-dropdown-footer">'
            '<button class="d365-lookup-new-btn">+ 新建%s</button></div>'
            '</div></div>'
            % (_attr('data-field', f.name), esc(f.input_text(value)), esc(ph),
               ICON('search'), esc(label), ''.join(items), esc(label)))


# 运行时「选中新选项」时克隆此骨架填入文字；标签里的叉号图标仍来自渲染器。
_TAG_TEMPLATE = ('<div class="d365-multiselect-tag" data-value=""><span></span>'
                 '<button class="d365-multiselect-tag-remove" title="移除">%s</button></div>'
                 % ICON('close8'))


def _multiselect(f, value, options):
    """多选：非字段表标准 datatype，由配置显式声明字段名 + 选项表时使用。"""
    picked = value if isinstance(value, (list, tuple)) else ([value] if value else [])
    picked = [str(v) for v in picked]
    tags = ''.join(
        '<div class="d365-multiselect-tag" data-value="%s"><span>%s</span>'
        '<button class="d365-multiselect-tag-remove" title="移除">%s</button></div>'
        % (esc(v), esc(v), ICON('close8')) for v in picked)
    opts = ''.join(
        '<div class="d365-multiselect-option%s" data-value="%s">'
        '<span class="d365-multiselect-checkbox">%s</span><span>%s</span></div>'
        % (' selected' if o in picked else '', esc(o), ICON('check16'), esc(o))
        for o in options)
    all_on = bool(options) and all(o in picked for o in options)
    # 面板与查找/日期同构：首行「全选」是固定件，选项包在滚动区里
    # （2026-10-16 用户裁定「钉住」——要滚的只有选项，「全选」不许跟着跑）。
    return ('<div class="d365-control-multiselect"%s>'
            '<div class="d365-multiselect-input" tabindex="0">'
            '<div class="d365-multiselect-tags">%s</div>%s</div>'
            '<div class="d365-multiselect-dropdown">'
            '<div class="d365-multiselect-select-all">%s</div>'
            '<div class="d365-multiselect-dropdown-list">%s</div></div>'
            '<template class="d365-tpl-multiselect-tag">%s</template></div>'
            % (_attr('data-field', f.name), tags,
               ICON('chevron_down', cls='d365-multiselect-caret'),
               '全部取消' if all_on else '全选', opts, _TAG_TEMPLATE))


# ---------------------------------------------------------------- 分发

def control(f, value=None, readonly=False, target=None, records=None,
            options=None, placeholder=None):
    """字段 → 控件的唯一分发点。datatype 决定一切，调用方无从选择。

    只读字段一律降级为**锁定外观**：选项集、查找、日期、开关在只读态下不再
    是下拉/弹层，而是一个带锁的文本框（与模板审计 Tab 的既有做法一致）。
    这样「只读三件套」（锁图标 + `.locked` + `readonly`）对所有 datatype
    都是同一套结构，校验器可以逐字段断言。
    """
    dtype = f.dtype
    # Lookup 永远走查找控件，不能因为 `options` 被当成多选：目标实体未声明时，
    # 配置用 `options: []` 跳过候选解析，这里仍应出「空候选的查找框」。
    if dtype == 'lookup':
        if readonly:
            return _text(f, value, readonly=True)
        return _lookup(f, value, target=target, records=records, placeholder=placeholder)
    if options is not None:                       # 显式多选（非字段表 datatype）
        return _multiselect(f, value, options)
    if readonly:
        if dtype == 'money':
            return _money(f, value, readonly=True)
        if dtype == 'memo':
            return _memo(f, value, readonly=True)
        return _text(f, value, readonly=True)
    if dtype == 'memo':
        return _memo(f, value)
    if dtype == 'bool':
        return _bool(f, value, readonly=readonly)
    if dtype == 'int':
        return _integer(f, value, readonly=readonly)
    if dtype == 'decimal':
        return _decimal(f, value, readonly=readonly)
    if dtype == 'money':
        return _money(f, value, readonly=readonly)
    if dtype == 'picklist':
        return _picklist(f, value, readonly=readonly)
    if dtype == 'datetime':
        return _datepicker(f, value)
    return _text(f, value, readonly=readonly)


def field_row(f, value=None, readonly=False, target=None, records=None,
              options=None, placeholder=None, show_required=True, fixed=False,
              span=None, rowspan=None, parent_map=False):
    """一行完整字段（标签 + 控件），表单里的最小单元。"""
    return field(f, control(f, value, readonly=readonly, target=target,
                            records=records, options=options, placeholder=placeholder),
                 readonly=readonly, show_required=show_required, fixed=fixed,
                 span=span, rowspan=rowspan, parent_map=parent_map)
