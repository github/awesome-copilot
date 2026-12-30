# -*- coding: utf-8 -*-
"""业务过程流（Business Process Flow）——对应 components/form.md §5。

M2：BPF 从 `raw` 逃生舱**平移**进渲染器。两种路径只差页脚一种东西：

  手写路径   页脚在 HTML 里一个按钮都没有，由 JS 按当前阶段动态生成
             （validate 的 bpf 组只认这两种形状：0 个按钮，或恰 3 个且类名
             与顺序齐全）；
  渲染器路径 每个阶段**常驻**三个按钮（下一阶段 / 设为可用 / 完成），
             由 CSS 按 `.completed` / `.active` 显隐，运行期只切类名。

两条路径合起来就是「页脚按钮 0 个或恰 3 个，别的一律报错」。

其余结构两条路径完全一致，都是这份文件产出的样子：

  · 对勾 SVG **常驻每个圆点**，CSS 默认 `display:none`、仅 `.completed` 显形，
    运行期一律不生成 SVG（推进后新阶段补不出勾，正是漏掉这条的后果）；
  · 阶段之间**没有连接线元素**——横线是 `.d365-bpf-track-scroll` 的渐变背景；
  · 已完成阶段的字段控件由**构建期**派生只读三件套（`readonly` + `.locked`
    + 锁图标）。运行期进阶只切阶段类名，不回填字段、不改控件形态。
"""

from . import form as form_mod
from .controls import esc
from .icons import ICON
from .model import SpecError

# 页脚三个按钮：类名与顺序是运行时与 CSS 的共同契约（只此一处定义）
FOOTER_BUTTONS = (
    ('d365-bpf-next-stage-btn', '下一阶段'),
    ('d365-bpf-set-active-btn', '设为可用'),
    ('d365-bpf-finish-btn', '完成'),
)


def _footer():
    """三个按钮常驻页脚，显隐全交给 CSS（`.d365-bpf-*` 的三条 display 规则）。"""
    return ('<div class="d365-bpf-stage-dropdown-footer">%s</div>'
            % ''.join('<button class="%s">%s</button>' % (cls, esc(label))
                      for cls, label in FOOTER_BUTTONS))


def _stage(entity, cfg, record, ctx, number, cls, readonly):
    label = cfg.get('label')
    if not label:
        raise SpecError('%s 的 BPF 第 %d 个阶段缺 label' % (entity.key, number))
    where = '%s 的 BPF 阶段「%s」' % (entity.key, label)
    rows = ''.join(form_mod.field_spec_row(entity, spec, record, ctx, readonly,
                                           where=where)
                   for spec in (cfg.get('fields') or []))
    return ('<div class="d365-bpf-stage%s" data-stage="%d">'
            '<div class="d365-bpf-diamond">%s</div>'
            '<span class="d365-bpf-stage-label">%s</span>'
            '<div class="d365-bpf-stage-dropdown">'
            '<div class="d365-bpf-stage-dropdown-header">%s</div>'
            '<div class="d365-bpf-stage-dropdown-fields">%s</div>%s'
            '</div></div>'
            % (' ' + cls if cls else '', number, ICON('check24'), esc(label),
               esc(label), rows, _footer()))


def bpf(entity, cfg, record, ctx):
    """`form.bpf` → 一段 `.d365-bpf`；没配就返回空串（表单里那一格就此消失）。"""
    if not cfg:
        return ''
    name = cfg.get('name')
    if not name:
        raise SpecError('%s 的 bpf 缺 name（左侧流程名不允许留空）' % entity.key)
    stages = cfg.get('stages') or []
    if not stages:
        raise SpecError('%s 的 bpf 至少要有 1 个阶段' % entity.key)

    active = cfg.get('activeStage', 1)
    if not isinstance(active, int) or not 1 <= active <= len(stages):
        raise SpecError(
            '%s 的 bpf.activeStage=%r 不合法；阶段 %d 个，应写 1..%d。'
            '（初始阶段写在配置里，`data-active-stage` 由渲染器产出，'
            '运行期不猜。）' % (entity.key, active, len(stages), len(stages)))

    left = ['<span class="d365-bpf-process-name">%s</span>' % esc(name)]
    if cfg.get('duration'):
        left.append('<span class="d365-bpf-duration">%s</span>' % esc(cfg['duration']))

    body = []
    for i, stage in enumerate(stages):
        number = i + 1
        # 已完成阶段 → 只读三件套；当前与未来阶段可编辑
        readonly = number < active
        cls = 'completed' if number < active else ('active' if number == active else '')
        body.append(_stage(entity, stage, record, ctx, number, cls, readonly))

    return ('<div class="d365-bpf">'
            '<div class="d365-bpf-left">%s</div>'
            '<div class="d365-bpf-track" data-active-stage="%d">'
            '<div class="d365-bpf-track-scroll">%s</div>'
            '</div></div>'
            % (''.join(left), active, ''.join(body)))
