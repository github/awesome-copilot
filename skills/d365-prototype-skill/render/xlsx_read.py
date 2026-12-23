# -*- coding: utf-8 -*-
"""零依赖 xlsx 读取（只用标准库 zipfile + xml.etree.ElementTree）。

职责单一：把一个 .xlsx 读成 {sheet_name: [[cell, ...], ...]}。
不处理公式、样式、日期序列号——实体字段表里只有文本与数字。

单元格类型：
  t="s"  → sharedStrings 索引
  t="b"  → 布尔（1/0 → 是/否）
  t="inlineStr" / <is> → 内联字符串
  其余   → 原样取 <v> 文本
"""

import re
import zipfile
import xml.etree.ElementTree as ET

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RNS = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'

_CELL_RE = re.compile(r'^([A-Za-z]+)(\d+)$')


def col_index(ref):
    """'C12' -> 2（0 基列号）。用于把稀疏单元格填进整行。"""
    m = _CELL_RE.match(ref)
    letters = m.group(1) if m else ref
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch.upper()) - 64)
    return n - 1


def _shared_strings(z):
    try:
        raw = z.read('xl/sharedStrings.xml')
    except KeyError:
        return []
    out = []
    for si in ET.fromstring(raw).findall(NS + 'si'):
        out.append(''.join(t.text or '' for t in si.iter(NS + 't')))
    return out


def _sheet_paths(z):
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    rmap = {r.get('Id'): (r.get('Target') or '') for r in rels}
    out = []
    for s in wb.iter(NS + 'sheet'):
        tgt = rmap.get(s.get(RNS + 'id'), '').lstrip('/')
        if tgt and not tgt.startswith('xl/'):
            tgt = 'xl/' + tgt
        out.append((s.get('name'), tgt))
    return out


def _cell_value(c, ss):
    t = c.get('t')
    v = c.find(NS + 'v')
    if v is None:
        is_ = c.find(NS + 'is')
        if is_ is not None:
            return ''.join(x.text or '' for x in is_.iter(NS + 't'))
        return ''
    if t == 's':
        return ss[int(v.text)]
    if t == 'b':
        return '否' if (v.text or '0') in ('0', '') else '是'
    return v.text or ''


def read_sheets(path):
    """读取全部工作表 -> {sheet_name: [[cell, ...], ...]}（保留原行序）。"""
    with zipfile.ZipFile(path) as z:
        ss = _shared_strings(z)
        out = {}
        for name, tgt in _sheet_paths(z):
            rows = []
            for row in ET.fromstring(z.read(tgt)).iter(NS + 'row'):
                cells = {}
                for c in row.findall(NS + 'c'):
                    cells[col_index(c.get('r') or '')] = _cell_value(c, ss)
                if cells:
                    rows.append([cells.get(i, '') for i in range(max(cells) + 1)])
            out[name] = rows
        return out


def read_table(path, sheet):
    """读取一个工作表 -> [{'列名': 值, ...}, ...]（首行是表头，跳过全空行）。

    列名按表头逐字比对（12 列契约见 metadata/field-table.md）。
    """
    rows = read_sheets(path).get(sheet)
    if rows is None:
        raise KeyError('字段表里没有名为 %r 的 Sheet' % sheet)
    if not rows:
        return []
    header = [str(h).strip() for h in rows[0]]
    out = []
    for raw in rows[1:]:
        rec = {}
        for i, key in enumerate(header):
            if not key:
                continue
            rec[key] = (raw[i] if i < len(raw) else '').strip()
        if any(rec.values()):
            out.append(rec)
    return out
