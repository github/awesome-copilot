# -*- coding: utf-8 -*-
"""列表视图与子网格（权威：components/grid.md）。

三条曾经靠自律保证、实测反复漂移的规则，在这里变成结构性质：
  1. **列表列三形态**：主属性列与所有 lookup 列必须是蓝链 `.d365-link-cell`，
     其余列不得标蓝链——由列角色派生，不再逐格手写。
  2. **对齐与格式**：右对齐 / ¥ 千分位 / precision 全部来自 datatype。
  3. **行点击四场景**：单击行=选中、单击蓝链=下钻、双击行=下钻、单击复选框=仅勾选，
     一律由 runtime.js 事件委托承担，标记里不出现内联 onclick。
"""

from . import rowdata
from .controls import esc
from .icons import ICON
from .model import SpecError


def _columns(entity, cols):
    """配置列 → [(Field, width, is_link)]。列宽由 datatype 默认值 + 逐列覆盖决定。"""
    out = []
    for spec in cols:
        if isinstance(spec, str):
            spec = {'field': spec}
        f = entity.field(spec['field'], where='%s 列表列' % entity.key)
        out.append((f, int(spec.get('width') or f.width), bool(spec.get('link'))))
    return out


def _title_row(view_name):
    return (
        '<div class="d365-grid-title-row">'
        '<div class="d365-grid-title-area"><span>%s</span>%s</div>'
        '<div class="d365-grid-action-group">'
        '<div class="d365-grid-action-link">%s<span>编辑列</span></div>'
        '<div class="d365-grid-action-link">%s<span>编辑筛选器</span></div>'
        '<div class="d365-grid-filter-search">'
        '<span class="d365-grid-filter-search-icon">%s</span>'
        '<input type="text" placeholder="按关键字筛选"></div>'
        '</div></div>'
        % (esc(view_name), ICON('caret12_down', cls='d365-caret-12'),
           ICON('columns'), ICON('sort'), ICON('search')))


def _thead(entity, columns):
    ths = ['<th style="width: 40px;">'
           '<label class="d365-checkbox-container"><input type="checkbox">'
           '<span class="d365-checkmark"></span></label></th>']
    for f, width, _ in columns:
        ths.append('<th style="width: %dpx;"><div class="d365-grid-th-inner">%s %s</div></th>'
                   % (width, esc(f.label), ICON('caret8', cls='d365-caret-8')))
    return '<thead><tr>%s</tr></thead>' % ''.join(ths)


def _row(entity, columns, record, ctx):
    """一行数据。蓝链列 = 主属性列 + 所有 lookup 列（列角色的纯派生）。"""
    tds = ['<td class="d365-check-cell"><label class="d365-checkbox-container">'
           '<input type="checkbox"><span class="d365-checkmark"></span></label></td>']
    for f, _w, force_link in columns:
        value = record.get(f.name)
        is_link = force_link or f.name == entity.primary or f.dtype == 'lookup'
        cls = ' class="d365-link-cell"' if is_link else ''
        style = ' style="text-align: right;"' if f.align == 'right' else ''
        tds.append('<td%s%s>%s</td>' % (cls, style, esc(f.cell_text(value))))
    return '<tr class="clickable"%s>%s</tr>' % (rowdata.row_attrs(entity, record, ctx),
                                                ''.join(tds))


def grid(entity, view_cfg, detail_view=None, ctx=None):
    """实体列表视图的主体（不含命令栏，见 view.py）。

    detail_view 给定时，整张表可通过双击 / 点蓝链下钻到该明细视图；
    行的整条记录（以及它引用的关联记录）由构建期格式化成显示文本挂在行上
    （见 rowdata），运行期只把这些文本写回控件（核心不变量）。
    """
    columns = _columns(entity, view_cfg.get('columns') or [])
    if not columns:
        raise ValueError('%s 的列表至少要有 1 列' % entity.key)
    rows = view_cfg.get('rows') or []

    for i, rec in enumerate(rows):
        for f, _w, _l in columns:
            f.check_value(rec.get(f.name), '%s 列表第 %d 行' % (entity.key, i + 1))

    cells = ','.join('%s=%d' % (f.name, i + 1) for i, (f, _w, _l) in enumerate(columns))
    attrs = ' data-entity="%s" data-cells="%s"' % (entity.key, cells)
    if detail_view:
        attrs += ' data-form="%s"' % detail_view
    if entity.primary in [f.name for f, _w, _l in columns]:
        attrs += ' data-primary="%s"' % entity.primary

    return (
        '<div class="d365-grid-container">%s'
        '<div class="d365-grid-wrapper">'
        '<table class="d365-grid-table"%s>%s<tbody>%s</tbody></table>'
        '</div>'
        '<div class="d365-grid-status-bar"><span>行: %d</span></div>'
        '</div>'
        % (_title_row(view_cfg.get('name') or entity.label), attrs,
           _thead(entity, columns),
           ''.join(_row(entity, columns, r, ctx) for r in rows),
           len(rows)))


def subgrid(target, cfg, detail_view=None, ctx=None, embedded=False):
    """子网格（含自己的 Section 外壳）：Section 内的一张相关实体表。

    cfg = {'title': '关键联系人', 'columns': [...], 'rows': [...],
           'actions': [{'label': '新建联系人', 'icon': 'plus'}, ...]}

    按钮三种写法：只写 label（纯装饰）、`msg`（点击提示）、`dialog`（打开本表单
    声明的 `form.dialog` 弹窗，对齐 D365 子网格「+ 新建」弹出的快速创建窗体）。

    主属性列一律用 `.d365-link-cell`（模板里子网格用 `<a href="#">`、
    顶层列表用 span，两套并存，这里统一成后者）。

    embedded=True 时输出成字段节内的二级 Section：仍保留
    `.d365-section` / `.d365-section-title`，供 uiRules 按标题定位；
    共享 CSS 会去掉重复的卡片外观与标题，看起来仍是同一张卡。
    """
    columns = _columns(target, cfg.get('columns') or [])
    rows = cfg.get('rows') or []
    title = cfg.get('title') or target.label

    ths = ['<th style="width: 40px;">'
           '<label class="d365-checkbox-container"><input type="checkbox">'
           '<span class="d365-checkmark"></span></label></th>']
    for f, _w, _l in columns:
        ths.append('<th>%s</th>' % esc(f.label))

    trs = []
    for rec in rows:
        tds = ['<td class="d365-check-cell"><label class="d365-checkbox-container">'
               '<input type="checkbox"><span class="d365-checkmark"></span></label></td>']
        for f, _w, force_link in columns:
            is_link = force_link or f.name == target.primary or f.dtype == 'lookup'
            cls = ' class="d365-link-cell"' if is_link else ''
            style = ' style="text-align: right;"' if f.align == 'right' else ''
            tds.append('<td%s%s>%s</td>' % (cls, style, esc(f.cell_text(rec.get(f.name)))))
        trs.append('<tr class="clickable"%s>%s</tr>'
                   % (rowdata.row_attrs(target, rec, ctx), ''.join(tds)))

    actions = []
    for act in (cfg.get('actions') or []):
        icon = ICON(act.get('icon', 'plus'))
        if act.get('dialog') and act.get('msg'):
            raise SpecError('子网格「%s」的按钮「%s」同时写了 dialog 与 msg；'
                            '两种点击行为只能选一个'
                            % (title, act.get('label')))
        attrs = ''
        if act.get('dialog'):
            attrs = ' data-custom-page="%s"' % esc(act['dialog'])
        elif act.get('msg'):
            attrs = ' data-msg="%s"' % esc(act['msg'])
        actions.append('<button class="d365-subgrid-btn"%s>%s<span>%s</span></button>'
                       % (attrs, icon, esc(act['label'])))

    attrs = ' data-entity="%s"' % target.key
    if detail_view:
        attrs += ' data-form="%s"' % detail_view
    parent_field = cfg.get('parentField')
    if parent_field:
        target.field(parent_field, where='%s 的子网格 parentField' % target.key)
        attrs += ' data-parent-field="%s"' % esc(parent_field)
    if cfg.get('hideWhenEmpty'):
        if not parent_field:
            raise SpecError('%s 的子网格「%s」配了 hideWhenEmpty，但没有 parentField；'
                            '空判断只能按父记录过滤结果做' % (target.key, title))
        attrs += ' data-hide-when-empty="1"'

    return (
        '<div class="%s"><div class="d365-section-title">%s</div>'
        '<div class="d365-subgrid">'
        '<div class="d365-subgrid-header">'
        '<span class="d365-subgrid-title">%s (相关网格)</span>'
        '<div class="d365-subgrid-actions">%s</div></div>'
        '<div class="d365-subgrid-table-container">'
        '<table class="d365-subgrid-table"%s><thead><tr>%s</tr></thead>'
        '<tbody>%s</tbody></table></div>'
        '<div class="d365-grid-status-bar"><span>行: %d</span></div>'
        '</div></div>'
        % ('d365-section d365-section-embedded' if embedded else 'd365-section',
           esc(title), esc(title), ''.join(actions), attrs,
           ''.join(ths), ''.join(trs), len(rows)))
