# -*- coding: utf-8 -*-
"""行载荷：把「这一行是哪条记录」整条挂在 `<tr>` 上（`data-record` / `data-refs`）。

背景（台铃价格模块试跑实测的缺陷②）：原来行上只有 `data-cells`，登记的是
**列表列**——运行期只能回填列表里出现过的字段，表单里其余字段留在构建期写进去的
示例记录值上。下钻之后标题是第一行、内容是第二行（静态体检：12 个明细视图、
37 个字段命中），这不是「有点小瑕疵」，是假回填。

现在把记录池里那条**合并后的整条记录**按 cell_text 格式化成显示文本挂在行上，
运行期照着它回填全部字段（`data-cells` 退化成手写 `raw` 表格的兜底）。

`data-refs` 给 QVF 用：本行的查找字段指向的记录（同样格式化后整条带上），
运行期照着它刷新「关联记录只读卡」——否则卡里会一直停着构建期那条记录的取值。

两条载荷都只是**文本**：运行期一个 DOM 都不新建（核心不变量的继续），
且只带非空值（空字段由运行期按表单自己的锚点清空，见 runtime.openDetail）。
"""

import json

from .controls import esc
from .model import SpecError


def _json(value):
    """属性里的 JSON：属性转义（&quot; 等）由浏览器在 getAttribute 时还原。"""
    return esc(json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')))


def _lookup_target_key(entity, f, ctx):
    """查找字段的目标实体 key；目标没在配置里声明时返回 None。

    行载荷是「锦上添花」：列表列引用的目标实体没声明不该让构建失败——同一个
    字段真被表单当查找控件用时，`ctx.lookup_target` 会当面报错。
    """
    try:
        return ctx.lookup_target_key(f.lookup_to, where='%s 的行载荷' % entity.key)
    except SpecError:
        return None


def pool_record(entity, record, ctx):
    """行 → 记录池里那条合并后的完整记录（合并规则见 view.Ctx._collect_pool）。

    池子里按 poolKey（默认主属性）找不到（键为空、或这行是 raw 表格里的）
    就用行本身。
    """
    if not record or ctx is None:
        return record or {}
    key = entity.pool_key(record)
    if any(key):
        for r in ctx.records(entity.key):
            if entity.pool_key(r) == key:
                return r
    return record


def _flat_record(entity, record):
    """整条记录 → {字段名: 显示文本}，**只带非空值**。

    空值不进载荷（省掉一半体积，123 行就少 30 KB）：字段为空时运行期按**表单
    自己的 `data-field` 锚点**清空，表单里没有的字段本来也没人看——不需要在
    每行上重复声明一遍「这条记录里它是空的」。
    """
    out = {}
    for name in entity.order:
        shown = entity.fields[name].cell_text(record.get(name))
        if shown:
            out[name] = shown
    return out


def record_payload(entity, record, ctx):
    """→ (own, refs)。两者都是「字段名 → 显示文本」的平表（只含非空值）。"""
    own = _flat_record(entity, record)
    refs = {}
    for name in entity.order:
        f = entity.fields[name]
        if f.dtype != 'lookup':
            continue
        target_key = _lookup_target_key(entity, f, ctx)
        if target_key is None or target_key not in ctx.qvf_targets:
            # 没声明目标实体，或这个实体没有任何 QVF 卡：带了也没人消费
            continue
        target = ctx.entities[target_key]
        value = str(record.get(name) or '').strip()
        hit = None
        if value:
            for r in ctx.records(target_key):
                if str(r.get(target.primary) or '').strip() == value:
                    hit = r
                    break
        # 找不到目标记录 / 本行该查找为空 → {}：卡里该显示 `-`，不许留着旧记录
        refs[name] = _flat_record(target, hit) if hit else {}
    return own, refs


def row_attrs(entity, record, ctx):
    """`<tr>` 上的额外属性串（含前导空格）；拿不到 ctx / 没有记录时返回空串。"""
    if ctx is None or not record:
        return ''
    own, refs = record_payload(entity, pool_record(entity, record, ctx), ctx)
    out = ' data-record="%s"' % _json(own)
    if refs:
        # 空的 {} 是有意义的：「本行的这个查找是空的」，卡里该显示 `-` 而不是
        # 留着上一条记录的取值。所以 refs 非空就带上，不管里面有没有值。
        out += ' data-refs="%s"' % _json(refs)
    return out
