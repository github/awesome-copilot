# -*- coding: utf-8 -*-
"""字段 / 实体的规范化模型 —— datatype → 呈现的**唯一**派生点。

设计要点（对应计划「三层归位」的 ①）：

- 配置里只出现**字段名**，永不出现标签文字。标签一律从字段表 displayname 查，
  于是「标签必须来自字段表」不再是纪律，而是类型系统的性质。
- 对齐、千分位、精度、默认列宽、必填星号、字段标题（title）全部纯派生，
  没有任何一处由配置或模型手写。
"""

import re

from . import xlsx_read

DATATYPES = ('string', 'memo', 'int', 'decimal', 'money',
             'picklist', 'lookup', 'datetime', 'bool')

# 列表单元格对齐：只有数值类右对齐（metadata/field-table.md「字段 → 列表列的映射规则」）
RIGHT_ALIGN = {'int', 'decimal', 'money'}

# 列宽默认值（规范给区间，这里取区间中值；配置可逐列覆盖）
DEFAULT_WIDTH = {
    'string': 200, 'memo': 220, 'int': 120, 'decimal': 140, 'money': 160,
    'picklist': 120, 'lookup': 220, 'datetime': 150, 'bool': 90,
}

# 精度默认（metadata/field-table.md「精度规则」）
DEFAULT_PRECISION = {'money': 2, 'decimal': 2, 'int': 0}

_REQUIRED_VALUES = ('applicationrequired', 'businessrequired', 'systemrequired', 'required')


class SpecError(Exception):
    """配置与字段表打架时抛出。消息必须能直接指导修正。"""


def parse_options(raw):
    """'1=中国;2=亚太;' -> ['中国', '亚太']；无 `=` 时按纯标签切分。"""
    out = []
    for part in (raw or '').split(';'):
        part = part.strip()
        if not part:
            continue
        out.append(part.split('=', 1)[1].strip() if '=' in part else part)
    return out


def _num_text(text, precision):
    """'50000000' / '50,000,000' / '¥50000000.5' -> '50,000,000.00'。"""
    s = re.sub(r'[¥￥,\s]', '', str(text))
    if not s:
        return ''
    try:
        val = float(s)
    except ValueError:
        return str(text)
    if precision <= 0:
        return '{:,.0f}'.format(val)
    return '{:,.{p}f}'.format(val, p=precision)


def _truthy(value):
    if isinstance(value, bool):
        return value
    return str(value).strip() in ('是', 'true', 'True', 'TRUE', '1', 'on')


class Field(object):
    """一行字段表。所有呈现属性都由 datatype + 12 列元数据派生。"""

    def __init__(self, row):
        self.name = (row.get('schemaname') or '').strip()
        self.label = (row.get('displayname') or '').strip()
        self.dtype = (row.get('datatype') or '').strip().lower()
        self.desc = (row.get('decription') or '').strip()
        self.lookup_to = (row.get('lookupto') or '').strip()
        self.raw = row

        if not self.name:
            raise SpecError('字段表里有一行缺 schemaname：%r' % (row,))
        if self.dtype not in DATATYPES:
            raise SpecError('字段 %s 的 datatype=%r 不在 %s 之内'
                            % (self.name, self.dtype, '/'.join(DATATYPES)))

        self.options = parse_options(row.get('optionlist'))
        self.required = (row.get('requiredlevel') or '').strip().lower() in _REQUIRED_VALUES

        prec = (row.get('precision') or '').strip()
        if prec:
            self.precision = int(float(prec))
        else:
            self.precision = DEFAULT_PRECISION.get(self.dtype, 0)

        self.maxlength = (row.get('maxlength') or '').strip()

    # ---- 派生属性 ----
    @property
    def align(self):
        return 'right' if self.dtype in RIGHT_ALIGN else 'left'

    @property
    def width(self):
        return DEFAULT_WIDTH.get(self.dtype, 160)

    @property
    def input_id(self):
        """稳定的控件 id：new_targetmargin -> field-targetmargin。"""
        key = self.name
        if key.startswith('new_'):
            key = key[4:]
        return 'field-' + key.replace('_', '-')

    @property
    def is_primary_like(self):
        """列表里必须渲染成蓝链的列：主属性列，以及所有 lookup 列。"""
        return self.dtype == 'lookup'

    def cell_text(self, value):
        """列表单元格 / 只读 span 的显示文本（千分位与精度在此一次定死）。"""
        if value is None:
            return ''
        value = str(value).strip()
        if value == '':
            return ''
        if self.dtype == 'money':
            return '¥' + _num_text(value, self.precision)
        if self.dtype in ('decimal', 'int'):
            return _num_text(value, self.precision)
        if self.dtype == 'bool':
            return '是' if _truthy(value) else '否'
        return value

    def input_text(self, value):
        """输入类控件的 value：**带千分位、不带货币符号**（`2,999.00`），
        与 cell_text 只差一个 `¥`（货币前缀由控件里的独立元素承担）。

        所以这个字符串只能交给 `type="text"` 的控件：`type="number"` 会把
        带千分位的字面值整条丢掉（见 controls.py `_decimal` 的注释）。
        """
        if value is None:
            return ''
        value = str(value).strip()
        if self.dtype in ('money', 'decimal', 'int'):
            return _num_text(value, self.precision) if value else ''
        if self.dtype == 'bool':
            return '是' if _truthy(value) else '否'
        return value

    def check_value(self, value, where):
        """选项集值必须落在 optionlist 内；缺失时给出可执行的报错。"""
        if self.dtype != 'picklist' or value in (None, ''):
            return
        if str(value) not in self.options:
            raise SpecError(
                '%s：字段 %s（%s）的值 %r 不是合法选项。\n  合法选项：%s\n'
                '  选项集内容以字段表 optionlist 为准，不许在配置里另造标签。'
                % (where, self.name, self.label, value, '、'.join(self.options)))


class Entity(object):
    """一个实体 = 字段表里的一个 Sheet + 配置里的一段声明。"""

    def __init__(self, key, cfg, field_rows):
        self.key = key
        self.cfg = cfg
        self.label = cfg.get('label') or key
        self.activities = bool(cfg.get('activities', False))
        self.sheet = cfg.get('sheet', key)
        # 实体级图标是侧栏与表头的共同默认值（list.icon / form.icon 可各自覆盖）——
        # 只有一处可写，避免「写了 icon 却没生效」这种静默失效。
        self.icon = cfg.get('icon') or 'table_grid'

        self.fields = {}
        self.order = []
        for row in field_rows:
            f = Field(row)
            if f.name in self.fields:
                raise SpecError('Sheet %s 里字段 %s 重复定义' % (self.sheet, f.name))
            self.fields[f.name] = f
            self.order.append(f.name)

        primary = cfg.get('primary')
        if primary:
            if primary not in self.fields:
                raise SpecError('%s.primary=%r 不在 Sheet %s 里' % (key, primary, self.sheet))
            self.primary = primary
        else:
            self.primary = self.order[0] if self.order else 'name'

        # 记录池去重键。主属性默认唯一；当主属性允许重复（例如只存业务名称、
        # 真正唯一的是两个查找字段的组合）时，用 poolKey 指定组合键。
        pool_key = cfg.get('poolKey')
        if pool_key:
            if isinstance(pool_key, str):
                pool_key = [pool_key]
            self.pool_key_fields = list(pool_key)
            self.check_fields(self.pool_key_fields, '%s.poolKey' % key)
        else:
            self.pool_key_fields = [self.primary]

    def pool_key(self, record):
        """记录在记录池里的去重键（默认为主属性取值，可配置 poolKey 组合键）。"""
        return tuple(str(record.get(name) or '').strip()
                     for name in self.pool_key_fields)

    def field(self, name, where=None):
        f = self.fields.get(name)
        if f is None:
            raise SpecError(
                '%s：字段 %r 不在 Sheet %s 的字段表里。\n  可用字段：%s\n'
                '  字段表查不到 = 这个字段不存在 = 不能画。'
                % (where or self.key, name, self.sheet, '、'.join(self.order)))
        return f

    def check_fields(self, names, where):
        for n in names:
            self.field(n, where)


def load_entities(field_xlsx, config):
    """把 (字段表.xlsx, 布局配置) 归一化成 {key: Entity}。

    只有配置 entities 里声明过的实体才会加载——没声明的 Sheet 视为本原型不涉及。
    """
    sheets = xlsx_read.read_sheets(field_xlsx)
    out = {}
    for key, cfg in (config.get('entities') or {}).items():
        sheet = cfg.get('sheet', key)
        if sheet not in sheets:
            raise SpecError(
                '实体 %s 声明的 sheet=%r 在字段表 %s 里不存在。\n  现有 Sheet：%s'
                % (key, sheet, field_xlsx, '、'.join(sheets.keys())))
        rows = xlsx_read.read_table(field_xlsx, sheet)
        out[key] = Entity(key, cfg, rows)
    return out
