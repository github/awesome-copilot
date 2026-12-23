# -*- coding: utf-8 -*-
"""视图编排层：一个视图 = 命令栏 + 主体。

视图 id 的派生规则（唯一一处）：
    列表视图 `view-<实体key>` ／ 明细视图 `view-<实体key>-detail`

客户实体的「列表与明细挤在同一个 view 里、靠 display:none 切换」是模板里
唯一一处特例（还配了 `#accounts-list-panel` / `#accounts-detail-panel` 两个
行内样式 hack 与 `view-accounts` 特判）。这里一律拆成两个独立视图，与其他
实体一致——特例消失，返回按钮的 `data-return` 也就有了统一目标。

`Ctx` 负责把配置里的名字解析成实体、并汇总「哪些记录已被声明过」：
查找候选、子网格、QVF 取值全部从这份池子里取，模型因此不需要为同一个实体
写第二遍数据。
"""

from . import bp_rules, bpf as bpf_mod, cmdbar, custom_page as page_mod, form as form_mod, grid
from .model import SpecError


def list_view_id(key):
    return 'view-%s' % key


def detail_view_id(key):
    return 'view-%s-detail' % key


class Ctx(object):
    """一次构建的解析上下文：实体表 + 记录池 + 视图 id 解析。"""

    def __init__(self, config, entities):
        self.config = config
        self.entities = entities
        self.pool = self._collect_pool()
        self.qvf_targets = self._collect_qvf_targets()
        self.warnings = []

    def _collect_qvf_targets(self):
        """被当作 QVF 目标的实体集合——行载荷只给这些实体带关联记录。

        `data-refs` 的唯一消费者是 QVF 卡（下钻时跟着本行的查找字段走）。
        给每个查找字段都带一份目标记录的文本是白花的体积：台铃试跑 80 行多出
        32 KB，而真正用得上的是两张卡。
        """
        out = set()
        for key, entity in self.entities.items():
            for tab in ((entity.cfg.get('form') or {}).get('tabs') or []):
                for sec in (tab.get('sections') or []):
                    if sec.get('type') == 'qvf':
                        out.add(self.lookup_target_key(sec['target'],
                                                       where='%s 的 QVF' % key))
        return out

    # ---------------------------------------------------------- 记录池
    def _collect_pool(self):
        """把配置里出现过的所有记录按实体汇总去重（键 = poolKey，默认主属性）。

        同一个键在多处出现时**合并**而不是丢弃：列表行只写 5 个列字段、
        表单 record 写全字段，两处说的是同一条记录，池子里必须合成一条，
        否则 QVF / 查找候选会拿到「只填了一半」的那一份。主属性不唯一时
        实体可配置 poolKey（如两个查找字段的组合）保证记录仍是分开的。
        """
        pool = {}

        def add(key, rows):
            if not rows:
                return
            bucket = pool.setdefault(key, [])
            entity = self.entities[key]
            index = dict((entity.pool_key(r), i) for i, r in enumerate(bucket))
            for r in rows:
                if not r:
                    continue
                tag = entity.pool_key(r)
                if tag in index:
                    base = bucket[index[tag]]
                    for name, value in r.items():
                        if value not in (None, '') and base.get(name) in (None, ''):
                            base[name] = value
                else:
                    index[tag] = len(bucket)
                    bucket.append(dict(r))

        for key, entity in self.entities.items():
            add(key, (entity.cfg.get('list') or {}).get('rows'))
            form_cfg = entity.cfg.get('form') or {}
            add(key, [form_cfg['record']] if form_cfg.get('record') else [])
            for tab in ((entity.cfg.get('form') or {}).get('tabs') or []):
                for sec in (tab.get('sections') or []):
                    kind = sec.get('type', 'fields')
                    if kind == 'subgrid' and sec.get('rows'):
                        add(self.lookup_target_key(sec['entity'], where='%s 的子网格' % key),
                            sec['rows'])
                    elif kind == 'qvf' and sec.get('record'):
                        add(self.lookup_target_key(sec['target'], where='%s 的 QVF' % key),
                            [sec['record']])
        return pool

    def records(self, key):
        return self.pool.get(key, [])

    # ---------------------------------------------------------- 实体解析
    def lookup_target_key(self, name, where=None):
        """按实体 key、字段表 Sheet 名、或实体声明的 `aliases` 解析（一律忽略大小写）。

        `aliases` 是给字段表 `lookupto` 的逃生舱：D365 导出的元数据里 lookupto
        偶尔写**逻辑名**（`opportunity`），而 Sheet 名是 `Opportunities`，
        两者对不上就是构建期错误——在目标实体上加一条 aliases 先兜住，
        等字段表维护时改回 Sheet 名（字段表是正解，逃生舱是过渡）。
        """
        if name in self.entities:
            return name
        low = str(name).lower()
        for key, entity in self.entities.items():
            if key.lower() == low or entity.sheet.lower() == low:
                return key
        for key, entity in self.entities.items():
            if low in [str(a).lower() for a in (entity.cfg.get('aliases') or [])]:
                return key
        raise SpecError(
            '%s：找不到实体 %r。\n'
            '  目标实体要么写实体 key，要么写字段表 Sheet 名；字段表的 lookupto\n'
            '  写的是 D365 逻辑名（如 opportunity）时，在目标实体上加 '
            '"aliases": ["opportunity"]。\n'
            '  现已有：%s' % (where or '配置', name, '、'.join(self.entities)))

    def lookup_target(self, f, where=None):
        return self.entities[self.lookup_target_key(f.lookup_to, where)]

    def detail_view_id(self, key):
        """目标实体若没有表单，则没有明细视图，下钻目标为空。"""
        entity = self.entities[key]
        return detail_view_id(key) if entity.cfg.get('form') else None


# ------------------------------------------------------------------ 视图

def list_view(entity, ctx):
    detail = ctx.detail_view_id(entity.key)
    cfg = entity.cfg.get('list') or {}
    return ('<div class="d365-view-content" id="%s">%s%s</div>'
            % (list_view_id(entity.key),
               cmdbar.command_bar('list', entity.label, custom=cfg.get('buttons') or ()),
               grid.grid(entity, cfg, detail_view=detail, ctx=ctx)))


def detail_view(entity, ctx):
    cfg = entity.cfg.get('form') or {}
    record = cfg.get('record') or (ctx.records(entity.key) or [{}])[0]
    result = bp_rules.evaluate(entity, cfg.get('rules'), record,
                               where='%s 的 rules' % entity.key)
    if result['show']:
        ctx.warnings.append('%s：初始记录命中规则，Warning Bar 常显' % entity.key)

    return ('<div class="d365-view-content" id="%s">%s%s%s%s</div>'
            % (detail_view_id(entity.key),
               cmdbar.command_bar('form', entity.label, custom=cfg.get('buttons') or (),
                                  return_to=list_view_id(entity.key),
                                  disabled=result['disabled']),
               form_mod.warning_bar(text=result['warn'], show=result['show']),
               form_mod.form_workspace(
                   entity, cfg, record, ctx,
                   bpf=bpf_mod.bpf(entity, cfg.get('bpf'), record, ctx)),
               # 弹窗挂在视图内：它 position:fixed，视觉上覆盖全屏，但只有本视图
               # 活着时才在渲染树里——跟着视图一起进出，不会跨视图串台。
               page_mod.custom_page(entity, cfg.get('dialog'), record, ctx)))


def raw_view(view_id, html):
    """逃生舱：渲染器暂时表达不了的块（M2 之后是自定义弹窗这类一次性页面）。

    它必须在 M1 就存在且好用——没有它，客户提了渲染器表达不了的需求时，
    唯一出路就是手改产物，那正是「双真相」死亡路径的起点。
    """
    return '<div class="d365-view-content" id="%s">%s</div>' % (view_id, html)


def build_views(ctx):
    """产出全部视图，顺序＝配置里 entities 的声明顺序（列表在前，明细紧随）。

    返回值同时给出站点地图要用的元数据：视图在前端出现的次序决定侧栏顺序。
    """
    out, nav = [], []
    for key, entity in ctx.entities.items():
        out.append(list_view(entity, ctx))
        nav.append({'view': list_view_id(key), 'label': entity.label,
                    'icon': (entity.cfg.get('list') or {}).get('icon') or entity.icon})
        if entity.cfg.get('form'):
            out.append(detail_view(entity, ctx))
    return out, nav
