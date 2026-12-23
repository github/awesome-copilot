# -*- coding: utf-8 -*-
"""命令栏 —— 逐按钮 HTML 由代码唯一产出（权威：command-bar/command-bar.md）。

这是 Agent 最高频偏离项：少一个按钮、顺序颠倒、标准按钮之间插分隔符、
返回按钮带文字、标签被改写。写在这里之后，**违反在结构上不可能发生**——
没有第二个地方能产出命令栏。

CMD-CHECK 自检注释由本模块顺带生成：它从「每次生成后手抄的待办」
变成渲染器产物。
"""

from .icons import ICON

# (图标, 标签, data-msg)  —— 顺序即权威顺序，不得重排
LIST_STANDARD = (
    ('plus', '新建', '即将打开新建%(label)s向导...'),
    ('refresh', '刷新', None),
    ('trash', '删除', '请选择要删除的记录'),
    ('download', '导出 Excel', '即将导出Excel...'),
    ('upload', '从 Excel 导入', '即将从Excel导入...'),
)

FORM_STANDARD = (
    ('save', '保存', '表单已成功保存！'),
    ('save_close', '保存并关闭', '表单已保存！'),
    ('plus', '新建', '即将打开新建%(label)s向导...'),
    ('trash', '删除', '确定要删除此记录吗？'),
    ('assign', '分配', '即将打开分配对话框...'),
    ('refresh', '刷新', None),
    ('word', 'Word 模板', '即将生成 Word 模板...'),
)


def _button(icon, label, msg=None, action=None, extra=''):
    attrs = ''
    if msg:
        attrs += ' data-msg="%s"' % msg.replace('"', '&quot;')
    if action:
        attrs += ' data-action="%s"' % action
    return ('<button class="d365-command-btn"%s%s>'
            '<span class="d365-command-btn-icon">%s</span><span>%s</span></button>'
            % (attrs, extra, ICON(icon), label))


def _custom_button(spec, disabled=()):
    """自定义按钮。id 由配置给出，规则（bp_rules）可以按 id 禁用某个自定义按钮。

    禁用是**构建期**状态：初始记录命中规则时才会出现，且只加 `.disabled` 类 +
    原生 `disabled` 属性——不预置任何交互态。
    """
    label = spec['label']
    icon = spec.get('icon', 'send')
    off = spec.get('id') in disabled
    attrs = ''
    if spec.get('id'):
        attrs += ' id="%s"' % spec['id']
    if spec.get('bind'):
        attrs += ' data-bind="%s"' % spec['bind']
    if spec.get('dialog'):
        # 打开自定义页面弹窗：目标 id 写在按钮上，运行期只切 .show 类
        attrs += ' data-custom-page="%s"' % spec['dialog']
    if off:
        attrs += ' disabled'
    return ('<button class="d365-command-btn%s"%s>'
            '<span class="d365-command-btn-icon">%s</span><span>%s</span></button>'
            % (' disabled' if off else '', attrs, ICON(icon), label))


def _check_comment(kind, custom):
    std = ('返回(仅图标)|新建|刷新|删除|导出Excel|从Excel导入' if kind == 'list'
           else '返回(仅图标)|保存|保存并关闭|新建|删除|分配|刷新|Word模板')
    tail = ''
    if custom:
        tail = ' [自定义:%s]' % '|'.join(c['label'] for c in custom)
    return '<!-- CMD-CHECK: %s%s -->' % (std, tail)


def command_bar(kind, entity_label, custom=(), return_to=None, disabled=()):
    """kind='list' → 6 标准按钮；kind='form' → 7 标准按钮。

    custom     自定义按钮（标准按钮之后，以分隔符分隔）
    return_to  返回按钮的目标视图 id（明细视图指向列表视图）
    disabled   规则命中的自定义按钮 id 列表（见 bp_rules.py）
    """
    if kind not in ('list', 'form'):
        raise ValueError('命令栏只有 list / form 两种，收到 %r' % kind)
    std = LIST_STANDARD if kind == 'list' else FORM_STANDARD

    out = [_check_comment(kind, custom)]
    out.append('<section class="d365-command-bar"><div class="d365-command-group">')
    # 返回（仅图标，无文字）—— 红线：class 只能是 d365-command-back-btn
    back_attrs = ' data-action="back"'
    if return_to:
        back_attrs += ' data-return="%s"' % return_to
    out.append('<button class="d365-command-back-btn" title="返回"%s>%s</button>'
               % (back_attrs, ICON('back')))
    out.append('<div class="d365-command-separator"></div>')

    for icon, label, msg in std:
        action = 'reload' if label == '刷新' else (
            'save-close' if label == '保存并关闭' else None)
        if msg and '%(label)s' in msg:
            msg = msg % {'label': entity_label}
        # 「保存并关闭」既提示又跳转，返回目标与返回按钮一致
        extra = ' data-return="%s"' % return_to if (action == 'save-close' and return_to) else ''
        out.append(_button(icon, label, msg=msg, action=action, extra=extra))

    if custom:
        out.append('<div class="d365-command-separator"></div>')
        for spec in custom:
            out.append(_custom_button(spec, disabled))

    out.append('</div></section>')
    return ''.join(out)
