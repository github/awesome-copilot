# -*- coding: utf-8 -*-
"""表单视图：命令栏以下的主体（表头 / BPF 占位 / 选项卡 / 各 Tab 内容）。

历史上最容易出「空卡片事故」的三条规则，在这里变成结构性质：

  1. **每个 `.d365-form-body` 必须长在 `.d365-form-workspace` 里面**——
     本模块只从这一个函数产出 workspace，Tab 体没有第二条路径能离开它。
  2. **`.d365-section-fields` 必须配 `d365-cols-N`（N∈1..3）**——
     两者在同一行代码里成对产出；N=4 会直接抛错（CSS 只支持到 3）。
  3. **时间线只画在活动关联实体上**——
     `entity.activities` 为真则「全表恰有一条时间线」，为假则「一条都不能有」，
     两条都在构建期断言，不再靠人每次现场判断。

Tab 内两栏/单栏布局同样是派生的：有右侧栏（QVF / 时间线）→ `col-8 + col-4`，
否则 → `col-12`；模板里的 `style="display:flex;flex-direction:column;gap:16px;"`
与 `.d365-col-8` 的 CSS 重复，已清零。
"""

from . import grid, qvf as qvf_mod, timeline as timeline_mod, ui_rules
from .controls import esc, field_row
from .icons import ICON
from .model import SpecError

# 「相关」下拉：与实体无关的固定导航层，全部实体一致
# (data-entity 取值, 图标, 标签) —— 键与模板一致，便于把门与既有产物对齐
RELATED_ITEMS = (
    ('activity', 'clock', '活动'),
    ('contact', 'user', '联系人'),
    ('opportunity', 'currency', '商机'),
    ('note', 'file_lines', '备注'),
    ('task', 'doc_check', '任务'),
    ('email', 'mail', '电子邮件'),
    ('appointment', 'calendar', '约会'),
    ('phonecall', 'phone', '电话沟通'),
)

SECTION_TYPES = ('fields', 'subgrid', 'qvf', 'timeline', 'raw')
_ASIDE_TYPES = ('qvf', 'timeline')


# ------------------------------------------------------------------ 提示条

def warning_bar(text=None, show=False):
    """Warning Bar。显示与否由构建期的规则求值决定（见 bp_rules.py）。

    模板用 `style="display:none;"` + `id="warning-text"`；这里改用 `.show` 类
    与无类名的文本节点，产出物里不含任何行内样式与 id。
    """
    return ('<div class="d365-message-bar%s">'
            '<span class="d365-message-bar-icon">%s</span>'
            '<span>%s</span>'
            '<span class="d365-message-bar-close" data-action="dismiss-bar">%s</span>'
            '</div>'
            % (' show' if show else '', ICON('warning'), esc(text or ''), ICON('close12')))


# ------------------------------------------------------------------ 表头

def form_header(entity, cfg, record):
    """表头：实体图标 + 记录主属性 + 实体名 + 关键字段。

    记录标题与关键字段取值带 `data-field`，供 runtime 从列表行回填；
    模板用 `id="title-record-name"` / `id="header-status"`，同名字段多实体时会撞车。
    """
    icon = ICON(cfg.get('icon') or entity.icon)
    title = record.get(entity.primary) or entity.label

    hfs = []
    for spec in (cfg.get('header') or []):
        if isinstance(spec, str):
            f = entity.field(spec, where='%s 的表头' % entity.key)
            label, value, attr = f.label, f.cell_text(record.get(spec)), ' data-field="%s"' % f.name
        else:
            label = spec.get('label') or spec['field']
            if spec.get('value') is not None:
                value, attr = spec['value'], ''
            else:
                f = entity.field(spec['field'], where='%s 的表头' % entity.key)
                value, attr = f.cell_text(record.get(spec['field'])), ' data-field="%s"' % f.name
        hfs.append('<div class="d365-header-field">'
                   '<span class="d365-header-value"%s>%s</span>'
                   '<span class="d365-header-label">%s</span></div>'
                   % (attr, esc(value), esc(label)))

    return ('<div class="d365-form-header">'
            '<div class="d365-form-title-area">'
            '<div class="d365-entity-icon-box">%s</div>'
            '<div><div class="d365-record-title" data-field="%s">%s</div>'
            '<div class="d365-entity-label">%s</div></div>'
            '</div>'
            '<div class="d365-form-header-fields">%s</div>'
            '</div>'
            % (icon, esc(entity.primary), esc(title), esc(entity.label), ''.join(hfs)))


# ------------------------------------------------------------------ 选项卡

def _tab_bar(tabs, tab_ids, related=RELATED_ITEMS):
    items = []
    for i, tab in enumerate(tabs):
        cls = 'd365-tab' + (' active' if i == 0 else '')
        items.append('<div class="%s" data-target="%s" data-tab-name="%s">%s</div>'
                     % (cls, tab_ids[i], esc(tab['name']), esc(tab['name'])))
    items.append('<div class="d365-tab d365-tab-related" data-related="1">相关 %s</div>'
                 % ICON('caret12_down', cls='d365-caret-12'))
    rel = ''.join('<div class="d365-related-item" data-entity="%s">%s<span>%s</span></div>'
                  % (key, ICON(icon), esc(label))
                  for key, icon, label in related)
    return '<div class="d365-tab-bar">%s<div class="d365-related-dropdown">%s</div></div>' \
        % (''.join(items), rel)


# ------------------------------------------------------------------ Section

def section(title, body, showlabel=True):
    head = '<div class="d365-section-title">%s</div>' % esc(title) if showlabel else ''
    return '<div class="d365-section">%s%s</div>' % (head, body)


def _subgrid_dialog_id(entity):
    dialog = (entity.cfg.get('form') or {}).get('dialog') or {}
    return dialog.get('id') if isinstance(dialog, dict) else None


def _check_subgrid_action_dialogs(entity, cfg, where):
    """子网格按钮的 `dialog` 必须认领本表单声明的那个弹窗 id。

    弹窗挂在声明它的实体视图里，子网格按钮也在同一个视图内，运行期按
    `data-custom-page` 找节点。指向不存在的弹窗点击后不会有任何反应，
    因此在构建期拦下。
    """
    page_id = _subgrid_dialog_id(entity)
    for act in (cfg.get('actions') or []):
        ref = act.get('dialog')
        if ref and ref != page_id:
            raise SpecError('%s 的按钮「%s」指向弹窗 %r，但本表单的 form.dialog '
                            '没声明它（当前：%s）'
                            % (where, act.get('label'), ref,
                               page_id or '无 form.dialog'))


def fields_section(entity, cfg, record, ctx):
    """字段区：`d365-section-fields` 与 `d365-cols-N` 永远成对出现。

    `showlabel: false` 对应 FormXML 的 section showlabel=false（D365 里只画
    卡片、不画标题）。标题隐藏后，uiRules 的 `sections` 目标自然匹配不到
    这一节——这是真实窗体的行为，不是缺陷。

    `subgrid` 可选：在同一张字段卡片的字段下方嵌一张相关实体表。它仍渲染成
    一个二级 `.d365-section`，因此 uiRules 可以按子网格标题单独显隐，而不必
    把整张字段卡一起藏掉。
    """
    cols = int(cfg.get('cols', 2))
    if cols not in (1, 2, 3):
        raise SpecError('%s 的 Section「%s」cols=%d 不合法；'
                        'CSS 只定义到 .d365-cols-3，可选 1 / 2 / 3。'
                        % (entity.key, cfg.get('title'), cols))
    labelwidth = int(cfg.get('labelwidth', 150))
    if labelwidth not in (150, 180, 220):
        raise SpecError('%s 的 Section「%s」labelwidth=%d 不合法；可选 150 / 180 / 220'
                        % (entity.key, cfg.get('title'), labelwidth))
    readonly_all = bool(cfg.get('readonly'))
    rows = ''.join(_section_field_item(entity, cfg, spec, record, ctx, readonly_all, cols)
                   for spec in (cfg.get('fields') or []))
    classes = 'd365-section-fields d365-cols-%d' % cols
    if labelwidth != 150:
        classes += ' d365-labelw-%d' % labelwidth
    body = '<div class="%s">%s</div>' % (classes, rows)
    sub = cfg.get('subgrid')
    if sub is not None:
        if not isinstance(sub, dict) or not sub.get('entity'):
            raise SpecError('%s 的 Section「%s」subgrid 必须是带 entity 的对象'
                            % (entity.key, cfg.get('title')))
        key = ctx.lookup_target_key(
            sub['entity'], where='%s 的 Section「%s」子网格'
            % (entity.key, cfg.get('title')))
        _check_subgrid_action_dialogs(
            entity, sub, '%s 的 Section「%s」子网格' % (entity.key, cfg.get('title')))
        body += grid.subgrid(ctx.entities[key], sub,
                             detail_view=ctx.detail_view_id(key), ctx=ctx,
                             embedded=True)
    return section(cfg.get('title') or entity.label, body,
                   showlabel=cfg.get('showlabel', True))


def _section_field_item(entity, cfg, spec, record, ctx, readonly_all, cols):
    """Section fields 数组里的一项：普通字段行、内嵌 QVF，或跨列 Web 资源占位。

    Web 资源（真实 D365 窗体里放在字段旁边的自定义控件）不属于字段表，
    因此用 `{"raw": "<div>…</div>", "span": 2}` 表达；span 省略时占满整行。
    它与 `type:"raw"` 的整节逃生舱不同：仍嵌在标准 Section 的网格里。

    内嵌 QVF 用 `{"qvf": {...}, "span": 1}` 表达：QVF 卡与字段同为网格里的
    平级组件（不再套 Section），按字段网格顺序排，放在哪个字段后面就显示在
    哪个字段下面（两列网格里两个字段、两张卡依次排列即「各卡在各字段正下方」）。
    span 省略时占满整行。

    普通字段也可以写 `{"field": "...", "span": 2}`：同一套跨列类，用于备注等
    长文本在 Section 网格里占满整行。
    """
    if isinstance(spec, dict) and 'qvf' in spec:
        qcfg = spec['qvf']
        if not isinstance(qcfg, dict) or not qcfg.get('target'):
            raise SpecError('%s 的 Section「%s」qvf 项必须是带 target 的对象'
                            % (entity.key, cfg.get('title')))
        span = spec.get('span', cols)
        if not isinstance(span, int) or isinstance(span, bool) or not 1 <= span <= cols:
            raise SpecError('%s 的 Section「%s」qvf 项 span=%r 不合法；可选 1..%d'
                            % (entity.key, cfg.get('title'), span, cols))
        card = _qvf_card(entity, qcfg, record, ctx,
                         where='%s 的 Section「%s」QVF'
                         % (entity.key, cfg.get('title')), section=False)
        return ('<div class="d365-field-raw d365-field-qvf d365-field-span-%d">%s</div>'
                % (span, card))
    if isinstance(spec, dict) and 'raw' in spec:
        span = spec.get('span', cols)
        if not isinstance(span, int) or isinstance(span, bool) or not 1 <= span <= cols:
            raise SpecError('%s 的 Section「%s」raw 项 span=%r 不合法；可选 1..%d'
                            % (entity.key, cfg.get('title'), span, cols))
        return ('<div class="d365-field-raw d365-field-span-%d">%s</div>'
                % (span, spec['raw']))
    span = spec.get('span') if isinstance(spec, dict) else None
    if span is not None:
        if not isinstance(span, int) or isinstance(span, bool) or not 1 <= span <= cols:
            raise SpecError('%s 的 Section「%s」字段 %r 的 span=%r 不合法；可选 1..%d'
                            % (entity.key, cfg.get('title'),
                               spec.get('field'), span, cols))
    rowspan = spec.get('rowspan') if isinstance(spec, dict) else None
    if rowspan is not None:
        if not isinstance(rowspan, int) or isinstance(rowspan, bool) or not 1 <= rowspan <= 6:
            raise SpecError('%s 的 Section「%s」字段 %r 的 rowspan=%r 不合法；'
                            'CSS 只定义到 6，可选 1..6'
                            % (entity.key, cfg.get('title'),
                               spec.get('field'), rowspan))
    return field_spec_row(entity, spec, record, ctx, readonly_all, span=span)


def field_spec_row(entity, spec, record, ctx, readonly_all=False, where=None, span=None,
                   fixed=False):
    """一条字段行。spec 是字段名，或 {'field', 'readonly', 'options', 'placeholder'}。

    Section 与 BPF 阶段**共用这一处解析**（bpf.py 也调它）——同一个 spec 在
    两个地方不可能解析成两种结果：查找字段的候选、选项集的取值来源、
    只读三件套都在这里一次定死。

    fixed=True 用于弹窗里的「独立窗体」字段（如快速创建另一实体的记录）：
    一律打 `data-fixed`，不参与本视图的下钻回填。
    """
    if isinstance(spec, str):
        spec = {'field': spec}
    name = spec['field']
    f = entity.field(name, where=where or ('%s 的表单字段' % entity.key))
    readonly = bool(spec.get('readonly', readonly_all))
    value = spec.get('value', record.get(name))

    target = records = None
    if f.dtype == 'lookup' and spec.get('options') is None:
        target = ctx.lookup_target(f, where='%s 的字段 %s' % (where or entity.key, name))
        records = ctx.records(target.key)

    return field_row(f, value, readonly=readonly, target=target, records=records,
                     options=spec.get('options'), placeholder=spec.get('placeholder'),
                     # 配置写死的值不参与下钻回填（否则换个记录就被清掉）
                     fixed=('value' in spec) or fixed, span=span,
                     rowspan=spec.get('rowspan'),
                     # 快速创建窗体的父记录映射（打开时按多对一关系带入）
                     parent_map=bool(spec.get('mapFromParent')))


def _qvf_ref(entity, target_key, record, card_record, ctx):
    """QVF 卡的「跟随字段」：本实体里指向该关联实体的查找字段名。

    卡里展示的是**某一条**关联记录，下钻换记录时它也得跟着换——跟随的依据就是
    本行那个查找字段的取值。候选有多个（同一实体被两个查找字段指向）时按确定性
    顺序挑：优先「本记录的值 == 卡里那条记录的主属性」（复现的正是构建期这张卡
    展示的那条关系），其次记录里第一个非空的，再次第一个。找不到候选就返回
    None（卡不跟随，与改动前同一行为）。
    """
    candidates = []
    for name in entity.order:
        f = entity.fields[name]
        if f.dtype != 'lookup':
            continue
        try:
            hit = ctx.lookup_target_key(f.lookup_to, where='%s 的 QVF' % entity.key)
        except SpecError:
            continue
        if hit == target_key:
            candidates.append(name)
    if not candidates:
        return None
    card_primary = str(card_record.get(ctx.entities[target_key].primary) or '').strip()
    for name in candidates:
        if card_primary and str(record.get(name) or '').strip() == card_primary:
            return name
    for name in candidates:
        if str(record.get(name) or '').strip():
            return name
    return candidates[0]


def _qvf_card(entity, cfg, record, ctx, where, section=True):
    """QVF 卡：解析目标实体、绑定查找字段与候选记录。

    独立成节（aside）与字段网格内直接摆放两种摆法共用同一套绑定逻辑，避免
    「卡片位置不同、跟随字段却解析成另一个」。section=False 时只产卡片本身，
    不包 `.d365-section`——QVF 与字段是同级组件。
    """
    key = ctx.lookup_target_key(cfg['target'], where=where)
    # 配置没给 record 时，取记录池里该实体的第一条（与明细视图的默认一致）——
    # 原型里 QVF 展示的就是「已声明过的某条记录」，不需要再抄一遍数据。
    if cfg.get('record') is None:
        recs = ctx.records(key)
        cfg = dict(cfg, record=recs[0] if recs else {})
    ref = _qvf_ref(entity, key, record, cfg.get('record') or {}, ctx)
    # live：把候选记录按主属性整份挂在卡上，运行期改查找字段时即时换卡
    records = ctx.records(key) if cfg.get('live') else None
    return qvf_mod.qvf(ctx.entities[key], cfg, ref=ref, records=records,
                       section=section)


def _section(entity, cfg, record, ctx):
    kind = cfg.get('type', 'fields')
    if kind not in SECTION_TYPES:
        raise SpecError('%s 的 Section「%s」type=%r 不合法；可选 %s'
                        % (entity.key, cfg.get('title'), kind, ' / '.join(SECTION_TYPES)))
    if kind == 'fields':
        return fields_section(entity, cfg, record, ctx), None
    if kind == 'subgrid':
        key = ctx.lookup_target_key(cfg['entity'], where='%s 的子网格' % entity.key)
        _check_subgrid_action_dialogs(entity, cfg, '%s 的子网格' % entity.key)
        return grid.subgrid(ctx.entities[key], cfg,
                            detail_view=ctx.detail_view_id(key), ctx=ctx), None
    if kind == 'qvf':
        return None, _qvf_card(entity, cfg, record, ctx,
                               where='%s 的 QVF' % entity.key)
    if kind == 'timeline':
        return None, timeline_mod.timeline(cfg.get('items') or [], cfg.get('title', '时间线'))
    return cfg['html'], None                                     # raw 逃生舱


# ------------------------------------------------------------------ 主体

def form_workspace(entity, cfg, record, ctx, bpf=''):
    """命令栏以下、Warning Bar 以下的全部内容。"""
    tabs = cfg.get('tabs') or []
    if not tabs:
        raise SpecError('%s 的表单至少要有 1 个 Tab' % entity.key)
    tab_ids = ['tab-%s-%d' % (entity.key, i + 1) for i in range(len(tabs))]
    ui = ui_rules.normalize(entity, cfg, tabs,
                            where='%s 的 form.uiRules' % entity.key)
    ui_attr = (' data-ui-rules="%s"' % esc(ui_rules.to_json(ui))
               if ui['rules'] else '')

    timelines = 0
    bodies = []
    for i, tab in enumerate(tabs):
        main, aside = [], []
        for sec_cfg in (tab.get('sections') or []):
            if sec_cfg.get('type') == 'timeline':
                timelines += 1
            head, side = _section(entity, sec_cfg, record, ctx)
            (aside if sec_cfg.get('type') in _ASIDE_TYPES else main).append(head or side)

        cols = ('<div class="d365-col-8">%s</div><div class="d365-col-4">%s</div>'
                % (''.join(main), ''.join(aside))) if aside \
            else '<div class="d365-col-12">%s</div>' % ''.join(main)
        bodies.append('<div class="d365-form-body%s" id="%s">%s</div>'
                      % (' active' if i == 0 else '', tab_ids[i], cols))

    if entity.activities and timelines != 1:
        raise SpecError(
            '%s 标了 activities（活动关联实体），但表单里有 %d 条时间线；'
            '活动关联实体必须且只能有一条时间线。' % (entity.key, timelines))
    if not entity.activities and timelines:
        raise SpecError(
            '%s 未标 activities（非活动关联实体），却画了 %d 条时间线；'
            '时间线只能画在活动关联实体上。' % (entity.key, timelines))

    return ('<div class="d365-form-workspace"%s>%s%s%s%s</div>'
            % (ui_attr, form_header(entity, cfg, record), bpf, _tab_bar(tabs, tab_ids),
               ''.join(bodies)))
