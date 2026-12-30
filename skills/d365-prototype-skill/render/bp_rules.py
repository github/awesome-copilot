# -*- coding: utf-8 -*-
"""业务规则求值 —— 把「Warning Bar 显隐 + 按钮禁用」从手写 JS 变成声明。

配置写法（见 schema/config.md）：

    "rules": [
      { "when": "new_targetmargin < 25 and new_terminalscale < 2000000",
        "warn": "毛利率低于 25% 且终端规模不足 200 万，需上级审批后方可提交。",
        "disable": ["submit-approval"] }
    ]

求值时机：**构建期**，针对该明细视图的初始记录。产物里 Warning Bar 的
`.show` 与按钮的 `disabled` 都是那个初始状态，运行期不再重算——这是核心不变量
（运行期只产生交互）的直接后果。要改成随编辑实时重算，走 M2：
runtime 读 `data-rules` 属性重算，仍然只写已有节点的文本与类名，不生成结构。

表达式是刻意的受限语法：`字段名 比较符 字面量`，用 `and` / `or` 连接。
不用 eval，也不支持括号嵌套——原型里的防呆阈值本来就是「几条与或」，不需要完整的
表达式引擎；一旦需要复杂逻辑，那本身就是该落到真系统里的信号。
"""

import re

from .model import SpecError

_ATOM = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)\s*(<=|>=|==|!=|<|>)\s*(.+)$')
_OPS = {
    '<': lambda a, b: a < b, '<=': lambda a, b: a <= b,
    '>': lambda a, b: a > b, '>=': lambda a, b: a >= b,
    '==': lambda a, b: a == b, '!=': lambda a, b: a != b,
}
_NUMERIC = ('int', 'decimal', 'money')
_TRUTHY = ('是', 'true', 'True', 'TRUE', '1', 'on')


def _as_number(field, value):
    text = re.sub(r'[¥￥,\s]', '', str(value if value is not None else ''))
    if text == '':
        return 0.0
    try:
        return float(text)
    except ValueError:
        raise SpecError('字段 %s 的值 %r 不是数值，无法参与规则比较'
                        % (field.name, value))


def _atom(entity, record, text, where):
    m = _ATOM.match(text.strip())
    if not m:
        raise SpecError(
            '%s：规则条件 %r 不是合法比较式。\n'
            '  合法形式：字段名 比较符 字面量，例如 new_targetmargin < 25；'
            '多个条件用 and / or 相连。' % (where, text))
    name, op, raw = m.groups()
    f = entity.field(name, where=where)
    left_value = record.get(name)

    if f.dtype in _NUMERIC:
        left, right = _as_number(f, left_value), _as_number(f, raw)
    elif f.dtype == 'bool':
        left = 1 if str(left_value).strip() in _TRUTHY else 0
        right = 1 if raw.strip() in _TRUTHY else 0
    else:
        left, right = str(left_value or ''), raw.strip().strip('"\'')
    return _OPS[op](left, right)


def _when(entity, record, expr, where):
    """`A and B or C` → 先按 or 切，再按 and 切（与 Python 的优先级一致）。"""
    for group in re.split(r'\s+or\s+', expr):
        if all(_atom(entity, record, atom, where)
               for atom in re.split(r'\s+and\s+', group)):
            return True
    return False


def evaluate(entity, rules, record, where=None):
    """返回 {'show': bool, 'warn': str, 'disabled': [按钮 id, ...]}。

    多条规则同时命中：Warning Bar 显示**第一条含 warn 的规则**的文案，
    禁用清单取所有命中规则的并集（防呆按钮宁可多拦，不可漏拦）。
    """
    where = where or ('%s 的 rules' % entity.key)
    warn, disabled = None, []
    for rule in (rules or []):
        if not rule.get('when'):
            raise SpecError('%s：有条规则缺 when 条件：%r' % (where, rule))
        if not _when(entity, record, rule['when'], where):
            continue
        if warn is None and rule.get('warn'):
            warn = rule['warn']
        for bid in (rule.get('disable') or []):
            if bid not in disabled:
                disabled.append(bid)
    return {'show': warn is not None, 'warn': warn or '', 'disabled': disabled}
