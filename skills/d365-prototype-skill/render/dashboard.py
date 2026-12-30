# -*- coding: utf-8 -*-
"""仪表板——对应 components/dashboard.md（M2：从 raw 逃生舱平移进渲染器）。

渲染器接手的是**算**的那一半。手写时漏斗每层宽度、堆叠柱每个像素高度、饼图每个
角度都是手算的字面值（模板里一组 12 月 × 5 区域的堆叠柱就有 60 个高度数）；
这里全部按数据算：

    漏斗宽度   查规范「阶段数量与色彩扩展规则」的表（5~8 阶段逐字照抄，
               表外用同斜率递减兜底）——宽度是业务口径，不是可以算个差不多的东西；
    堆叠柱高   按「最高一柱 = 200px」等比换算，Y 轴 5 个刻度取整到 1/2/4/5/6/8×10ⁿ；
    饼图角度   按占比累加，最后一段强制收在 100%；
    条形宽度   占最大值的百分比。

数据同样分两路，两路都遵守「配置只写字段名，永不写标签」：

    从记录池聚合   `count` / `sum` / `groupBy`——分类与图例标签取自字段表 optionlist
                   （没有 optionlist 时退回记录里的实际取值），数值取自记录池；
    配置显式矩阵   堆叠柱这种「月度 × 区域」交叉口径，记录池里通常没有那么多行，
                   矩阵由配置给出——但几何量仍由渲染器算。

六类卡片：stat / funnel / bar / stacked / pie / table。
"""

import math
import re

from . import rowdata
from .controls import esc
from .model import SpecError

# 图表调色板（components/dashboard.md「阶段数量与色彩扩展规则」的并集）
PALETTE = ('#0078d4', '#038387', '#107c41', '#c19c00',
           '#d83b01', '#c43b00', '#a80000', '#8b0000')

# 漏斗：阶段数 →（宽度递减表，色彩顺序）。**逐字照抄规范的两张表**，不在这里
# 重新推导——换一张表就是换一条业务口径，要让 diff 看得见。
FUNNEL = {
    5: ((96, 78, 60, 44, 28),
        ('#0078d4', '#107c41', '#c19c00', '#d83b01', '#a80000')),
    6: ((96, 82, 68, 54, 40, 26),
        ('#0078d4', '#038387', '#107c41', '#c19c00', '#d83b01', '#a80000')),
    7: ((96, 84, 72, 60, 48, 36, 24),
        ('#0078d4', '#038387', '#107c41', '#c19c00', '#d83b01', '#c43b00', '#a80000')),
    8: ((96, 86, 76, 66, 56, 46, 36, 26),
        ('#0078d4', '#038387', '#107c41', '#c19c00', '#d83b01', '#c43b00',
         '#a80000', '#8b0000')),
}

STACKED_MAX_PX = 200     # 最高一柱的像素高度（规范建议的基准值）
YAXIS_TICKS = 5          # 与 .d365-stacked-bar-body 的 4 条网格线对齐

# 图表卡的几何口径（CSS 是 .d365-dashboard-card.chart { height: 340px } 写死的）。
# 340 = 上下 padding 32 + 卡头（标题 22 + 下边距 24）+ 内容区 261（探针实测）。
CARD_CHROME_PX = 79      # 卡片总高 − 内容区高
DASH_CARD_CONTENT_PX = 261
FUNNEL_LEGEND_PX = 37    # 图例一行 + .d365-funnel-chart 的上下 padding
STAGE_DEFAULT_PX = 38    # .d365-funnel-stage 的 CSS 高度
STAGE_MIN_PX = 16        # 再矮就看不出是色块了：到这个下限就报错，不许静默裁掉阶段

TYPES = ('stat', 'funnel', 'bar', 'stacked', 'pie', 'table')


# ------------------------------------------------------------------ 小工具

def _number(value):
    """'¥7,500,000.00' / '45' → float；非数值一律当 0（与列表单元格同一宽容度）。"""
    text = re.sub(r'[¥￥,\s]', '', str(value if value is not None else ''))
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def _trim(value):
    text = '%.2f' % value
    return text.rstrip('0').rstrip('.') if '.' in text else text


def _axis_text(value):
    """Y 轴刻度：¥15M / ¥750K / ¥900（紧凑写法，2 位小数内**精确可回读**）。"""
    if value >= 1e6:
        return '¥%sM' % _trim(value / 1e6)
    if value >= 1e3:
        return '¥%sK' % _trim(value / 1e3)
    return '¥%s' % _trim(value)


def _nice_max(value):
    """把最大值抬到一个「整齐」的轴顶：1/2/4/5/6/8 × 10ⁿ（4 等分后仍是有限小数）。"""
    if value <= 0:
        return 1.0
    base = 10.0 ** math.floor(math.log10(value))
    for m in (1, 2, 4, 5, 6, 8, 10):
        if value <= m * base + 1e-9:
            return m * base
    return 10 * base


def _funnel_shape(count):
    """阶段数 →（宽度表，色彩表）。规范只给了 5~8 阶段，其余按同斜率递减兜底。"""
    if count in FUNNEL:
        return FUNNEL[count]
    if count <= 1:
        return (96,), (PALETTE[0],)
    widths = tuple(int(round(96 - (96 - 26) * i / float(count - 1)))
                   for i in range(count))
    return widths, tuple(PALETTE[i % len(PALETTE)] for i in range(count))


def _funnel_stage_height(count):
    """阶段数 → 色块的行内高度（够了返回 None，交给 CSS 的 38px）。

    图表卡的高度是**写死的 340px**（板式口径，不随内容变）——内容多的卡片
    就必须自己往卡片里收。卡片内容区 ≈ 261px，扣掉图例与上下留白 ≈ 37px，
    留给阶段的预算 ≈ 224px；8 级漏斗按默认的 42px 行距要 336px，最后三级
    会被卡片裁掉（台铃试跑实测越界 28/70/112px）。所以行距按阶段数摊：
    行距 = 预算 // 阶段数，色块高 = 行距 - 4（CSS 的 margin-bottom）。
    """
    budget = DASH_CARD_CONTENT_PX - FUNNEL_LEGEND_PX
    pitch = budget // count
    if pitch - 4 >= STAGE_DEFAULT_PX:
        return None
    height = pitch - 4
    if height < STAGE_MIN_PX:
        raise SpecError(
            '漏斗有 %d 个阶段，%dpx 高的卡片最多放得下 %d 级；'
            '拆成两张卡片，或把阶段并到 8 级以内。'
            % (count, DASH_CARD_CONTENT_PX + CARD_CHROME_PX,
               (budget // STAGE_MIN_PX)))
    return height


def _span(card, where):
    span = card.get('span', 1)
    if span not in (1, 2, 3, 4):
        raise SpecError('%s 的 span=%r 不合法；卡片只能跨 1~4 列。' % (where, span))
    return 'd365-dash-span-%d' % span


def _chart_card(title, span, body):
    if not title:
        raise SpecError('图表卡片缺 title（卡片标题是必填的）')
    return ('<div class="d365-dashboard-card chart %s">'
            '<div class="d365-dashboard-card-title">%s</div>'
            '<div class="d365-dashboard-card-content">%s</div></div>'
            % (span, esc(title), body))


def _distinct(records, name):
    """分组字段没有 optionlist 时的兜底：记录里实际出现过的取值（保持出现顺序）。"""
    out = []
    for rec in records:
        value = str(rec.get(name) or '').strip()
        if value and value not in out:
            out.append(value)
    return out


# ------------------------------------------------------------------ 数据来源

def _entity_of(card, ctx, where):
    if not card.get('entity'):
        raise SpecError('%s 缺 entity（图表的数据必须来自某个实体的字段表）' % where)
    return ctx.lookup_target_key(card['entity'], where=where)


def _category_rows(card, ctx, where):
    """分组 → [(标签, 数值, 显示文本)]；零值分类一律剔除（不许画空条）。"""
    key = _entity_of(card, ctx, where)
    entity = ctx.entities[key]
    group_name = card.get('groupBy')
    if not group_name:
        raise SpecError('%s 缺 groupBy（分组字段名，标签与分类顺序都从它来）' % where)
    group_f = entity.field(group_name, where=where)

    records = ctx.records(key)
    labels = card.get('stages') or group_f.options or _distinct(records, group_name)
    if not labels:
        raise SpecError('%s：记录池里没有 %s 的记录，图表没数据可画。'
                        '先在配置里声明几条记录。' % (where, key))

    value_name = card.get('value')
    value_f = entity.field(value_name, where=where) if value_name else None

    rows = []
    for label in labels:
        picked = [r for r in records
                  if str(r.get(group_name) or '').strip() == label]
        if not picked:
            continue
        if value_f is None:
            total, shown = float(len(picked)), '%d' % len(picked)
        else:
            total = sum(_number(r.get(value_name)) for r in picked)
            shown = value_f.cell_text(total)
        rows.append((label, total, shown))
    if not rows:
        raise SpecError('%s：分组字段 %s 在记录池里一个取值都没匹配上；'
                        '分组的取值必须来自字段表 optionlist。' % (where, group_name))
    return rows


def _measure(card, ctx, where):
    """统计卡的数值来源：`value` / `count` / `sum` 三者写且只写一个。"""
    given = [key for key in ('value', 'count', 'sum') if card.get(key) is not None]
    if len(given) != 1:
        raise SpecError('%s 要写且只写一个数值来源：value（写死）/ count（计数）'
                        '/ sum（按字段求和），实际写了 %s'
                        % (where, '、'.join(given) or '一个都没有'))
    key = given[0]
    if key == 'value':
        return str(card['value'])
    ref = card[key]
    ref = {'entity': ref} if isinstance(ref, str) else ref
    target = _entity_of(ref, ctx, where)
    if key == 'count':
        return '%d' % len(ctx.records(target))
    entity = ctx.entities[target]
    if not ref.get('field'):
        raise SpecError('%s 的 sum 缺 field' % where)
    value_f = entity.field(ref['field'], where=where)
    total = sum(_number(r.get(ref['field'])) for r in ctx.records(target))
    return value_f.cell_text(total)


# ------------------------------------------------------------------ 六类卡片

def _stat(card, ctx, where):
    label = card.get('label')
    if not label:
        raise SpecError('%s 缺 label（统计卡必须有指标名）' % where)
    parts = ['<span class="d365-dashboard-stat-value">%s</span>'
             % esc(_measure(card, ctx, where)),
             '<span class="d365-dashboard-stat-label">%s</span>' % esc(label)]
    if card.get('trend'):
        direction = card.get('dir') or ''
        if direction not in ('up', 'down', ''):
            raise SpecError('%s 的 dir=%r 不合法；只能是 up / down / 不写'
                            % (where, direction))
        arrow = '↑ ' if direction == 'up' else ('↓ ' if direction == 'down' else '')
        caption = ('<span class="d365-dashboard-stat-caption">%s</span>'
                   % esc(card['caption'])) if card.get('caption') else ''
        parts.append('<span class="d365-dashboard-stat-trend%s">%s%s %s</span>'
                     % (' ' + direction if direction else '', arrow,
                        esc(card['trend']), caption))
    return ('<div class="d365-dashboard-stat-card %s">%s</div>'
            % (_span(card, where), ''.join(parts)))


def _funnel(card, ctx, where):
    rows = _category_rows(card, ctx, where)
    widths, colors = _funnel_shape(len(rows))
    height = _funnel_stage_height(len(rows))
    legend = ''.join(
        '<span class="d365-funnel-legend-item">'
        '<span class="d365-funnel-legend-dot" style="background-color:%s;"></span>%s</span>'
        % (colors[i], esc(label)) for i, (label, _v, _t) in enumerate(rows))
    stages = ''.join(
        '<div class="d365-funnel-stage-row">'
        '<div class="d365-funnel-stage" style="width:%d%%; background-color:%s;%s"></div>'
        '<span class="d365-funnel-stage-value">%s</span></div>'
        % (widths[i], colors[i],
           ' height:%dpx;' % height if height else '',
           esc(shown)) for i, (_l, _v, shown) in enumerate(rows))
    return _chart_card(card.get('title'), _span(card, where),
                       '<div class="d365-funnel-chart">'
                       '<div class="d365-funnel-legend">%s</div>%s</div>' % (legend, stages))


def _bar(card, ctx, where):
    rows = _category_rows(card, ctx, where)
    top = max(value for _l, value, _t in rows)
    bars = []
    for i, (label, value, shown) in enumerate(rows):
        bars.append(
            '<div class="d365-bar-row"><div class="d365-bar-label">%s</div>'
            '<div class="d365-bar-wrapper">'
            '<div class="d365-bar" style="width:%d%%; background-color:%s;">%s</div>'
            '</div></div>'
            % (esc(label), int(round(value * 100.0 / top)),
               PALETTE[i % len(PALETTE)], esc(shown)))
    return _chart_card(card.get('title'), _span(card, where),
                       '<div class="d365-bar-chart">%s</div>' % ''.join(bars))


def _stacked(card, ctx, where):
    """显式矩阵（categories × series）→ 像素高度全部由渲染器算。"""
    categories = card.get('categories') or []
    series = card.get('series') or []
    if not categories or not series:
        raise SpecError('%s 的 stacked 需要 categories（X 轴分组名）与 '
                        'series（每个系列一组数值，如 [{"label":"中国","values":[...]}]）'
                        % where)
    if len(series) > len(PALETTE):
        raise SpecError('%s 的 stacked 有 %d 个系列；调色板只有 %d 色'
                        % (where, len(series), len(PALETTE)))
    for item in series:
        values = item.get('values') or []
        if len(values) != len(categories) or not item.get('label'):
            raise SpecError('%s 的 stacked：系列 %r 写了 %d 个值，categories 有 %d 个；'
                            '每个系列的取值个数必须与分组数一致。'
                            % (where, item.get('label'), len(values), len(categories)))

    totals = [sum(_number(s['values'][i]) for s in series)
              for i in range(len(categories))]
    top = _nice_max(max(totals))
    scale = STACKED_MAX_PX / top

    groups, drawn = [], 0
    for i, name in enumerate(categories):
        segs = []
        for j, item in enumerate(series):
            value = _number(item['values'][i])
            if value <= 0:
                continue                       # 0 值不画段（画出来是一根看不见的线）
            px = max(2, int(round(value * scale)))
            drawn += 1
            segs.append(
                '<div class="d365-stacked-bar-segment" '
                'style="height:%dpx; background-color:%s;" title="%s-¥%s"></div>'
                % (px, PALETTE[j], esc(item['label']), '{:,.0f}'.format(value)))
        groups.append('<div class="d365-stacked-bar-group">'
                      '<div class="d365-stacked-bar">%s</div></div>' % ''.join(segs))
    if not drawn:
        raise SpecError('%s 的 stacked：所有分组的取值都是 0，图表没数据可画' % where)

    legend = ''.join(
        '<span class="d365-stacked-bar-legend-item">'
        '<span class="d365-stacked-bar-legend-dot" style="background-color:%s;"></span>%s</span>'
        % (PALETTE[j], esc(item['label'])) for j, item in enumerate(series))
    ticks = ''.join('<span class="d365-stacked-bar-yaxis-label">%s</span>'
                    % _axis_text(top * (YAXIS_TICKS - 1 - i) / (YAXIS_TICKS - 1))
                    for i in range(YAXIS_TICKS))
    xaxis = ''.join('<span class="d365-stacked-bar-xaxis-label">%s</span>' % esc(name)
                    for name in categories)

    return _chart_card(
        card.get('title'), _span(card, where),
        '<div class="d365-stacked-bar-chart">'
        '<div class="d365-stacked-bar-legend">%s</div>'
        '<div class="d365-stacked-bar-canvas">'
        '<div class="d365-stacked-bar-yaxis">%s</div>'
        '<div class="d365-stacked-bar-area">'
        '<div class="d365-stacked-bar-body">%s</div>'
        '<div class="d365-stacked-bar-xaxis">%s</div>'
        '</div></div></div>' % (legend, ticks, ''.join(groups), xaxis))


def _pie(card, ctx, where):
    rows = _category_rows(card, ctx, where)
    if card.get('value'):
        raise SpecError('%s 的 pie 不接 value：饼图分的是记录条数，'
                        '要分金额请改用 funnel / bar。' % where)
    total = sum(value for _l, value, _t in rows)
    stops, acc = [], 0.0
    for i, (label, value, _t) in enumerate(rows):
        start = acc
        acc = 100.0 if i == len(rows) - 1 else acc + value * 100.0 / total
        stops.append('%s %.1f%% %.1f%%' % (PALETTE[i % len(PALETTE)], start, acc))
    legend = ''.join(
        '<div class="d365-legend-item">'
        '<div class="d365-legend-color" style="background-color:%s;"></div>'
        '<span>%s (%d)</span></div>'
        % (PALETTE[i % len(PALETTE)], esc(label), int(value))
        for i, (label, value, _t) in enumerate(rows))
    return _chart_card(
        card.get('title'), _span(card, where),
        '<div class="d365-chart-pie-container">'
        '<div class="d365-mock-pie" style="background: conic-gradient(%s);"></div>'
        '<div class="d365-chart-legend">%s</div></div>'
        % (', '.join(stops), legend))


def _table(card, ctx, where):
    """迷你表格：行来自记录池，排序 / 截断由配置给，格式仍由字段表派生。"""
    key = _entity_of(card, ctx, where)
    entity = ctx.entities[key]
    columns = card.get('columns') or []
    if not columns:
        raise SpecError('%s 缺 columns（迷你表格要画哪些列）' % where)
    fields = [(name, entity.field(name, where=where)) for name in columns]

    rows = list(ctx.records(key))
    sort = card.get('sort')
    if sort:
        order = card.get('order', 'desc')
        if order not in ('asc', 'desc'):
            raise SpecError('%s 的 order=%r 不合法；只能是 asc / desc' % (where, order))
        entity.field(sort, where=where)      # 排序字段也必须在字段表里
        rows.sort(key=lambda r: _number(r.get(sort)), reverse=(order == 'desc'))
    limit = card.get('limit')
    if limit is not None:
        if not isinstance(limit, int) or limit < 1:
            raise SpecError('%s 的 limit=%r 不合法；必须是 ≥1 的整数' % (where, limit))
        rows = rows[:limit]

    # 首列蓝链 ⇔ 点得动：目标实体有明细视图才给 data-form（否则蓝链是死的，
    # 「类名在 ≠ 有效交互」正是这套工具要杜绝的那类缺陷）
    target = ctx.detail_view_id(key)
    head = ''.join('<th%s>%s</th>' % (' class="text-right"' if f.align == 'right' else '',
                                      esc(f.label)) for _n, f in fields)
    body = []
    for rec in rows:
        cells = []
        for i, (name, f) in enumerate(fields):
            cls = []
            if i == 0 and target:
                cls.append('d365-link-cell')
            if f.align == 'right':
                cls.append('text-right')
            cells.append('<td%s>%s</td>'
                         % (' class="%s"' % ' '.join(cls) if cls else '',
                            esc(f.cell_text(rec.get(name)))))
        body.append('<tr%s>%s</tr>' % (rowdata.row_attrs(entity, rec, ctx),
                                       ''.join(cells)))

    attrs = ['data-entity="%s"' % esc(key)]
    if target:
        attrs.append('data-form="%s"' % esc(target))
        attrs.append('data-cells="%s"'
                     % esc(','.join('%s=%d' % (name, i)
                                    for i, (name, _f) in enumerate(fields))))
    return _chart_card(
        card.get('title'), _span(card, where),
        '<table class="d365-dashboard-mini-table" %s>'
        '<thead><tr>%s</tr></thead><tbody>%s</tbody></table>'
        % (' '.join(attrs), head, ''.join(body)))


_CARDS = {'stat': _stat, 'funnel': _funnel, 'bar': _bar,
          'stacked': _stacked, 'pie': _pie, 'table': _table}


# ------------------------------------------------------------------ 入口

def dashboard(spec, ctx):
    """`dashboards[]` 的一项 → 一个 `.d365-view-content` 的内容。"""
    cards = spec.get('cards') or []
    if not cards:
        raise SpecError('仪表板 %r 一张卡片都没有' % spec.get('id'))
    cols = spec.get('cols', 3)
    if cols not in (2, 3, 4):
        raise SpecError('仪表板 %r 的 cols=%r 不合法；等分列只支持 2 / 3 / 4'
                        % (spec.get('id'), cols))
    body = []
    for i, card in enumerate(cards):
        kind = card.get('type')
        where = '%s 的第 %d 张卡片' % (spec.get('id'), i + 1)
        if kind not in TYPES:
            raise SpecError('%s 的 type=%r 不合法；可选 %s'
                            % (where, kind, ' / '.join(TYPES)))
        body.append(_CARDS[kind](card, ctx, where))
    return ('<div class="d365-dashboard-container d365-dash-%dcol">%s</div>'
            % (cols, ''.join(body)))
