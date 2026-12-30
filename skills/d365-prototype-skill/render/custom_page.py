# -*- coding: utf-8 -*-
"""自定义页面弹窗——对应 components/custom-page.md §1（M2 的第三块）。

规范给的模板靠 `onclick="closeCustomPage('…')"` 调全局函数；这里换成同一套
运行期委托：关闭按钮带 `data-action="close-page"`、打开它的命令栏按钮带
`data-custom-page="<id>"`，运行期只切 `.show` 类，**不新增节点**。

三条规范点名的行为因此成为结构性质：

  · 遮罩点击**不关闭**——遮罩上没有挂任何 action，想关只能点 X 或取消；
  · ESC **不关闭**——运行期没有全局 keydown 监听；
  · 内容只能用标准组件——Body 里的字段走 `form.field_spec_row`（与 Section、
    BPF 阶段同一处解析），配置卡片走 `setting_card()`，两者都产不出一行手写样式。
"""

from . import form as form_mod, qvf as qvf_mod
from .controls import esc
from .icons import ICON
from .model import SpecError

# 弹窗页脚固定两个按钮：次按钮在左、主按钮在右（规范对齐 D365 提交容器）
FOOTER_ACTIONS = (('d365-custom-page-btn-secondary', 'cancel', '取消'),
                  ('d365-custom-page-btn-primary', 'confirm', '保存'))

# 弹窗的两种呈现方式：
#   dialog      —— 居中模态卡片（缺省，普通配置弹窗）
#   quickcreate —— 贴右缘的整高快速创建面板（D365 子网格「+ 新建」的形态）
PRESENTATIONS = ('dialog', 'quickcreate')


def setting_card(spec, where):
    """一条设置项：复选框 + 标题 + 说明。复选框**不预置 checked**（交互态不预置）。"""
    title = spec.get('title')
    if not title:
        raise SpecError('%s 的设置卡片缺 title' % where)
    return ('<div class="d365-setting-card">'
            '<input type="checkbox">'
            '<div><div class="d365-setting-card-title">%s</div>'
            '<div class="d365-setting-card-desc">%s</div></div></div>'
            % (esc(title), esc(spec.get('desc') or '')))


def custom_page(entity, cfg, record, ctx):
    """`form.dialog` → 一个 `.d365-custom-page-overlay`；没配就返回空串。

    `dialog.entity` 可选：写另一个实体的 key / Sheet 名时，弹窗字段按该实体
    解析（标签、类型、查找候选都来自它），record 缺省为空对象——对应 D365
    子网格「+ 新建」弹出的快速创建窗体（新建一条**关联实体**的记录）。
    此时字段一律打 `data-fixed`：弹窗是独立窗体，不参与本视图的下钻回填
    （两个实体同名字段不少，如 `new_name`，回填会把弹窗内容冲掉）。

    `dialog.presentation` 可选：`dialog`（缺省，居中模态卡片）或
    `quickcreate`（贴右缘、整高的快速创建面板，对齐 D365 快速创建窗体）。
    两种呈现共用同一套结构、断言与打开/关闭行为，只是外壳定位与留白不同。
    """
    if not cfg:
        return ''
    page_id = cfg.get('id')
    if not page_id:
        raise SpecError('%s 的 dialog 缺 id（命令栏按钮靠它认领弹窗）' % entity.key)
    title = cfg.get('title')
    if not title:
        raise SpecError('%s 的 dialog 缺 title（弹窗标题不允许留空）' % entity.key)
    presentation = cfg.get('presentation') or 'dialog'
    if presentation not in PRESENTATIONS:
        raise SpecError('%s 的 dialog 的 presentation=%r 不认识；可选 %s'
                        % (entity.key, presentation, ' / '.join(PRESENTATIONS)))

    target, target_record = entity, record
    if cfg.get('entity'):
        key = ctx.lookup_target_key(cfg['entity'], where='%s 的 dialog' % entity.key)
        target = ctx.entities[key]
        target_record = cfg.get('record') or {}

    rows = ''.join(
        form_mod.field_spec_row(target, spec, target_record, ctx,
                                where='%s 的 dialog 字段' % entity.key,
                                fixed=target is not entity)
        for spec in (cfg.get('fields') or []))
    # 弹窗内的快速视图窗体：只读展示该弹窗所指实体的关联记录（如选购包 → 物料）。
    # 快速创建窗体不允许节，卡也不另起标题——直接排在字段之后（物料编码下面）。
    # 卡同样要认领本实体的一个查找字段（data-qvf-ref），否则下钻 / 改字段时不会换值。
    qvf_cfg = cfg.get('qvf')
    qvf_html = ''
    if qvf_cfg:
        if not isinstance(qvf_cfg, dict) or not qvf_cfg.get('target'):
            raise SpecError('%s 的 dialog.qvf 必须是带 target 的对象' % entity.key)
        if not qvf_cfg.get('fields'):
            raise SpecError('%s 的 dialog.qvf 至少要有一个字段' % entity.key)
        qvf_key = ctx.lookup_target_key(
            qvf_cfg['target'], where='%s 的 dialog QVF' % entity.key)
        ref = form_mod._qvf_ref(target, qvf_key, target_record,
                                qvf_cfg.get('record') or {}, ctx)
        qvf_html = qvf_mod.qvf(
            ctx.entities[qvf_key], qvf_cfg, ref=ref,
            records=ctx.records(qvf_key) if qvf_cfg.get('live') else None,
            section=False)

    body = []
    if rows:
        body.append('<div class="d365-section-fields d365-cols-1">%s%s</div>'
                    % (rows, qvf_html))
    elif qvf_html:
        body.append(qvf_html)
    body += [setting_card(card, '%s 的 dialog' % entity.key)
             for card in (cfg.get('cards') or [])]
    if not body:
        raise SpecError('%s 的 dialog 里没有任何内容；fields / cards / qvf 至少写一个'
                        % entity.key)

    buttons = []
    for cls, key, default in FOOTER_ACTIONS:
        msg = cfg.get(key + 'Msg') if key == 'confirm' else None
        buttons.append('<button class="d365-custom-page-btn %s" data-action="close-page"%s>%s</button>'
                       % (cls, ' data-msg="%s"' % esc(msg) if msg else '',
                          esc(cfg.get(key) or default)))

    # 只有跨实体的快速创建窗体才需要 data-entity：断言与运行期都靠它分辨
    # 「这个字段属于谁」。同实体的弹窗不加，避免无谓地改动黄金样本的 DOM。
    entity_attr = (' data-entity="%s"' % esc(target.key)
                   if target is not entity else '')
    overlay_cls = 'd365-custom-page-overlay'
    if presentation == 'quickcreate':
        overlay_cls += ' d365-custom-page-quickcreate'

    return ('<div class="%s" id="%s"%s>'
            '<div class="d365-custom-page-dialog">'
            '<div class="d365-custom-page-header">'
            '<span class="d365-custom-page-title">%s</span>'
            '<button class="d365-custom-page-close" data-action="close-page" title="关闭">%s</button>'
            '</div>'
            '<div class="d365-custom-page-body">%s</div>'
            '<div class="d365-custom-page-footer">%s</div>'
            '</div></div>'
            % (overlay_cls, esc(page_id), entity_attr, esc(title), ICON('close12'),
               ''.join(body), ''.join(buttons)))
