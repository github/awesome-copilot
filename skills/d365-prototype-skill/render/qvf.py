# -*- coding: utf-8 -*-
"""快捷视图窗体（Quick View Form）——只读展示「关联记录」的关键字段。

规范要点（本模块全部内建，调用方无从违反）：
  - QVF 只读：不出现 input，不出现任何编辑入口；
  - 单列排布，自身不带标题；Section 内嵌时标题由所属 .d365-section-title 承担，
    快速创建弹窗里不包节、直接排在字段之后（section=False）；
  - 数值型取值右对齐，靠类名 `.d365-align-right` 而非行内样式；
  - 主属性 / lookup 字段取值带 `.d365-link-cell`，缺值一律显示 `-`。
"""

import json

from .controls import esc
from .rowdata import _flat_record


def _records_json(target, records):
    """候选记录 → {主属性: {字段名: 显示文本}}，只带非空值（与行载荷同口径）。"""
    pool = {}
    for rec in records:
        tag = str(rec.get(target.primary) or '').strip()
        if tag:
            pool[tag] = _flat_record(target, rec)
    return esc(json.dumps(pool, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')))


def qvf(target, cfg, ref=None, records=None, section=True):
    """target: 关联实体（Entity）；cfg: {'title', 'fields', 'record', 'live'}。

    fields 只写字段名；标签由渲染器从字段表取，取值从 cfg['record'] 取（缺省即 `-`）。

    ref 给定时（本实体指向该关联实体的查找字段名，见 form._qvf_ref），卡上带
    `data-qvf-ref`：下钻换记录时运行期按**本行的取值**刷新这张卡，否则卡会一直
    停着构建期那条记录的取值（标题换了、卡里还是旧记录）。

    records 给定时（cfg.live=true 时调用方传记录池）卡上再带
    `data-qvf-records`：运行期在**本窗体里**改绑定的查找字段时，按控件当前值
    从这份池子里换记录（快速创建窗体选物料 → 名称卡立即显示物料名称）。

    section=False 时只产卡片本身，不包 `.d365-section`、不显示标题：快速创建
    窗体不允许节，`dialog.qvf` 用这种形态把卡直接排在字段之后。
    """
    record = cfg.get('record') or {}
    fields = cfg.get('fields') or []
    if not fields:
        raise ValueError('QVF 至少要有一个字段：%r' % (cfg,))

    rows = []
    for name in fields:
        f = target.field(name, where='%s 的 QVF' % target.key)
        value = f.cell_text(record.get(name)) or '-'
        is_link = name == target.primary or f.dtype == 'lookup'
        cls = 'd365-quick-view-field-value'
        if is_link:
            cls += ' d365-link-cell'
        elif f.align == 'right':
            cls += ' d365-align-right'
        rows.append('<div class="d365-quick-view-field">'
                    '<span class="d365-quick-view-field-label">%s</span>'
                    '<span class="%s" data-field="%s">%s</span></div>'
                    % (esc(f.label), cls, esc(f.name), esc(value)))

    title = cfg.get('title') or ('关联%s' % target.label)
    attrs = ' data-qvf-ref="%s"' % esc(ref) if ref else ''
    if records is not None:
        attrs += ' data-qvf-records="%s"' % _records_json(target, records)
    card = ('<div class="d365-quick-view-form"%s>%s</div>'
            % (attrs, ''.join(rows)))
    if not section:
        return card
    return ('<div class="d365-section"><div class="d365-section-title">%s</div>%s</div>'
            % (esc(title), card))
