# -*- coding: utf-8 -*-
"""表单运行期规则 —— 按 D365 业务规则（Business Rule）+ 窗体事件的动作模型。

配置写法（见 schema/config.md 的 `### uiRules`）：

    "uiRules": [
      { "when": "new_policy_category == 特批申请",
        "show": { "fields": ["new_special_limit_ratio"],
                  "sections": ["特批限量限比"] },
        "hide": { "tabs": ["签单返明细"], "buttons": ["submit-approval"] },
        "required": ["new_account_id"],
        "readonly": ["new_total_limit_ratio"],
        "set": { "new_approval_status": "待审批" } }
    ]

允许的动作只有四类（与用户裁定的窗体事件白名单一致）：

  · 设置可见性：show / hide（fields / sections / tabs / buttons）
  · 设置必填性：required / optional（fields）
  · 设置只读：readonly / editable（fields）
  · 设置值：set（fields → 字面量）

与 bp_rules.py 的分工：

  · bp_rules 是**构建期**规则：只对初始记录求值一次，产出 Warning Bar 的显隐与
    按钮 disabled，运行期不重算。
  · 本模块是**运行期**规则：构建期只做校验并把规则 JSON 挂到
    `.d365-form-workspace[data-ui-rules]`；运行期在表单载入 / 下钻回填后、
    以及任一条件字段触发 change 时重算。可见性只切已有节点的 `.d365-hidden`；
    必填只切已有星号的显隐（没有星号时加类名交给共享 CSS）；只读只切类名和
    disabled；赋值只写已有控件的值。运行期不生成 DOM。

语义（与 D365 业务规则一致）：

  · 可见性目标默认可见；必填 / 只读的默认状态取字段元数据（构建期状态）；
  · 规则按声明顺序求值，条件命中的规则执行它的动作；
  · 后面的规则覆盖前面的规则（同一目标以最后一次命中为准）；
  · `set` 是字面量赋值，命中后不会因为条件转假而回滚；复杂计算留在
    OnChange 脚本里调用 `D365.setValue`，不要塞进条件表达式；
  · 条件表达式复用 bp_rules 的受限语法：`字段名 比较符 字面量`，
    用 and / or 连接，不支持括号。字段必须是该表单 Section 里真实存在的字段。
"""

import json
import re

from .bp_rules import _ATOM
from .model import SpecError

GROUPS = ('fields', 'sections', 'tabs', 'buttons')
FIELD_ACTIONS = ('required', 'optional', 'readonly', 'editable')
RULE_KEYS = ('name', 'when', 'show', 'hide') + FIELD_ACTIONS + ('set',)


def _sections_of(tabs, entity):
    out = []
    for tab in tabs or []:
        for sec in (tab.get('sections') or []):
            if sec.get('type', 'fields') == 'raw':
                # raw 的 HTML 由配置自己负责，构建期不知道里面有什么 Section，
                # 因此不能作为 uiRules 的目标（写了会在下面报错）。
                continue
            if sec.get('type', 'fields') == 'fields':
                title = sec.get('title') or entity.label
                # 字段节里的内嵌子网格是二级 Section，按它自己的标题定位显隐。
                sub = sec.get('subgrid')
                if isinstance(sub, dict) and sub.get('title'):
                    out.append(sub['title'])
            elif sec.get('type') == 'timeline':
                title = sec.get('title') or '时间线'
            else:
                # subgrid / qvf：渲染器要求（或配置通常给出）title；
                # qvf 的缺省标题依赖目标实体，构建期不在此处猜，交给显式 title。
                title = sec.get('title')
            if title:
                out.append(title)
    return out


def _form_fields_of(tabs):
    out = []
    for tab in tabs or []:
        for sec in (tab.get('sections') or []):
            if sec.get('type', 'fields') != 'fields':
                continue
            for spec in (sec.get('fields') or []):
                name = spec if isinstance(spec, str) else spec.get('field')
                if name and name not in out:
                    out.append(name)
    return out


def _targets(rule, key, where, form_fields, section_titles, tab_names, button_ids):
    """校验并归一化 show / hide 的目标清单。"""
    spec = rule.get(key)
    if spec is None:
        return {}
    if not isinstance(spec, dict):
        raise SpecError('%s：%s 必须是对象，形如 {"fields": [...], "sections": [...], '
                        '"tabs": [...], "buttons": [...]}，实际是 %r'
                        % (where, key, spec))
    unknown = [k for k in spec if k not in GROUPS]
    if unknown:
        raise SpecError('%s：%s 里有不认识的键 %s；只支持 %s'
                        % (where, key, '、'.join(unknown), ' / '.join(GROUPS)))
    out = {}
    for group in GROUPS:
        names = spec.get(group)
        if names is None:
            continue
        if not isinstance(names, list) or any(
                not isinstance(n, str) or not n.strip() for n in names):
            raise SpecError('%s：%s.%s 必须是非空字符串数组' % (where, key, group))
        for name in names:
            if group == 'fields' and name not in form_fields:
                raise SpecError(
                    '%s：%s.fields 里的 %r 不在表单字段里。\n'
                    '  可用的表单字段：%s' % (where, key, name, '、'.join(form_fields)))
            if group == 'sections' and name not in section_titles:
                raise SpecError(
                    '%s：%s.sections 里的 %r 不是表单里的 Section 标题。\n'
                    '  可用的 Section 标题：%s'
                    % (where, key, name, '、'.join(section_titles)))
            if group == 'tabs' and name not in tab_names:
                raise SpecError(
                    '%s：%s.tabs 里的 %r 不是表单里的 Tab 名称。\n'
                    '  可用的 Tab：%s' % (where, key, name, '、'.join(tab_names)))
            if group == 'buttons' and name not in button_ids:
                raise SpecError(
                    '%s：%s.buttons 里的 %r 不是表单里的自定义按钮 id。\n'
                    '  可用的按钮 id：%s'
                    % (where, key, name, '、'.join(button_ids) or '（表单没有自定义按钮）'))
        out[group] = list(names)
    if not out:
        raise SpecError('%s：%s 里没有任何目标（fields / sections / tabs / buttons）'
                        % (where, key))
    return out


def _field_action(rule, key, where, form_fields):
    """校验 required / optional / readonly / editable 的字段清单。"""
    names = rule.get(key)
    if names is None:
        return None
    if not isinstance(names, list) or any(
            not isinstance(n, str) or not n.strip() for n in names):
        raise SpecError('%s：%s 必须是非空字符串数组' % (where, key))
    for name in names:
        if name not in form_fields:
            raise SpecError(
                '%s：%s 里的 %r 不在表单字段里。\n'
                '  可用的表单字段：%s' % (where, key, name, '、'.join(form_fields)))
    return list(names)


def _set_values(rule, where, form_fields):
    """校验 set：字段名 → 字面量。复杂计算不进配置，走 OnChange 脚本。"""
    spec = rule.get('set')
    if spec is None:
        return None
    if not isinstance(spec, dict) or not spec:
        raise SpecError('%s：set 必须是非空对象（字段名 → 字面量）' % where)
    out = {}
    for name, value in spec.items():
        if name not in form_fields:
            raise SpecError(
                '%s：set 里的 %r 不在表单字段里。\n'
                '  可用的表单字段：%s' % (where, name, '、'.join(form_fields)))
        if isinstance(value, (dict, list)):
            raise SpecError('%s：set.%s 只能是字符串 / 数字 / 布尔值 / null' % (where, name))
        if value is None:
            out[name] = ''
        elif isinstance(value, bool):
            out[name] = '是' if value else '否'
        else:
            out[name] = str(value)
    return out


def normalize(entity, cfg, tabs, where=None):
    """校验 form.uiRules 并返回 {'rules': [...], 'triggers': [...]}。

    triggers 是全部条件里出现过的字段名（按首次出现顺序），运行期用来挂 change；
    这里返回它主要是给文档 / 探针一个可读的构建期产物。
    """
    where = where or ('%s 的 form.uiRules' % entity.key)
    rules = cfg.get('uiRules')
    if not rules:
        return {'rules': [], 'triggers': []}
    if not isinstance(rules, list):
        raise SpecError('%s 必须是数组' % where)

    form_fields = _form_fields_of(tabs)
    section_titles = _sections_of(tabs, entity)
    tab_names = [t.get('name') for t in (tabs or []) if t.get('name')]
    button_ids = [b.get('id') for b in (cfg.get('buttons') or [])
                  if isinstance(b, dict) and b.get('id')]

    for group, label, pool in (('sections', 'Section 标题', section_titles),
                               ('tabs', 'Tab 名称', tab_names),
                               ('buttons', '按钮 id', button_ids)):
        dup = sorted({n for n in pool if pool.count(n) > 1})
        if dup:
            raise SpecError(
                '%s：表单里的 %s有重复（%s）。uiRules 按标题 / 名称定位目标，'
                '重复时无法确定要隐藏哪一个；请先给它们改成唯一名称。'
                % (where, label, '、'.join(dup)))

    out, triggers = [], []
    for i, rule in enumerate(rules):
        w = '%s[%d]' % (where, i)
        if not isinstance(rule, dict):
            raise SpecError('%s 必须是对象' % w)
        unknown = [k for k in rule if k not in RULE_KEYS]
        if unknown:
            raise SpecError('%s 里有不认识的键 %s；只支持 %s'
                            % (w, '、'.join(unknown), ' / '.join(RULE_KEYS)))
        if rule.get('name'):
            w = '%s（%s）' % (w, rule['name'])

        expr = rule.get('when')
        if not isinstance(expr, str) or not expr.strip():
            raise SpecError('%s：缺 when 条件' % w)
        for atom in re.split(r'\s+or\s+', expr):
            for piece in re.split(r'\s+and\s+', atom):
                m = _ATOM.match(piece.strip())
                if not m:
                    raise SpecError(
                        '%s：条件 %r 不是合法比较式。\n'
                        '  合法形式：字段名 比较符 字面量，例如 new_policy_category == 特批申请；'
                        '多个条件用 and / or 相连。' % (w, piece))
                name = m.group(1)
                entity.field(name, where=w)
                if name not in form_fields:
                    raise SpecError(
                        '%s：条件字段 %r 不在表单字段里（uiRules 只能被表单上真实存在的'
                        '字段触发）。可用的表单字段：%s'
                        % (w, name, '、'.join(form_fields)))
                if name not in triggers:
                    triggers.append(name)

        show = _targets(rule, 'show', w, form_fields, section_titles,
                        tab_names, button_ids)
        hide = _targets(rule, 'hide', w, form_fields, section_titles,
                        tab_names, button_ids)
        item = {'when': expr.strip()}
        if rule.get('name'):
            item['name'] = rule['name']
        if show:
            item['show'] = show
        if hide:
            item['hide'] = hide
        for key in FIELD_ACTIONS:
            names = _field_action(rule, key, w, form_fields)
            if names:
                item[key] = names
        sets = _set_values(rule, w, form_fields)
        if sets:
            item['set'] = sets
        if not any(k in item for k in ('show', 'hide', 'set') + FIELD_ACTIONS):
            raise SpecError(
                '%s：规则没有任何动作；至少要写 show / hide / required / optional / '
                'readonly / editable / set 之一。' % w)
        out.append(item)

    return {'rules': out, 'triggers': triggers}


def to_json(normalized):
    """挂到 data-ui-rules 的紧凑 JSON（中文不转义，便于在产物里读）。"""
    return json.dumps(normalized['rules'], ensure_ascii=False, separators=(',', ':'))
