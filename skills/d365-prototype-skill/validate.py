# -*- coding: utf-8 -*-
"""产物断言集（对应计划「② 机械规则 → 校验断言」）。

这一层是渲染器之外的第二道防线：渲染器保证「写不对不可能」，这里保证
「渲染器自己退化了要立刻发现」。所有断言都是机械可判定的，不依赖任何人读规范。

用法：
    from validate import validate
    problems = validate(html, entities, css_path)     # → [str, ...]，空列表即通过
    python -I -X utf8 validate.py <产物.html> [CSS 路径] [--config 配置.json] [--only 组名,组名]
                                                                 # 命令行自检
`--config` 给了才会加载字段表——与字段表比对的那些断言（列名、列宽、必填星号、
lookup 蓝链……）没有它无从判断，全量跑会报出一堆「字段不在字段表里」的假错。
（老写法：config 也可以当第三个位置参数，CSS 在第二个。）默认断言组见 GROUP_NAMES。
"""

import html.parser
import io
import json
import re
import sys

VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link',
        'meta', 'param', 'source', 'track', 'wbr', 'template'}

# 结构性类名：只作运行时的查找锚点，永不参与样式，故可以不在 CSS 里
EXTRA_CLASSES = {'d365-tpl-timeline-item', 'd365-tpl-multiselect-tag'}

# 允许的行内样式（裁定表：只有「算出来的几何量」与「配色」能留在标记里）。
#
# 逐类名放行，不给任何一条宽泛的出口：一旦按「width: …」这种形状放行，
# 手改产物就能随手加一根不在规范里的柱子而断言看不出来。图表把渲染器算出的
# 宽度 / 高度 / 角度写进 style 是**渲染器的输出**，不是手改的口子。
INLINE_STYLE_BY_CLASS = {
    'd365-funnel-legend-dot': r'^background-color:\s*#[0-9a-f]{6};?$',
    # 阶段数超过 5 时渲染器会追加算出来的行高（图表卡高度写死，内容往里收）
    'd365-funnel-stage': r'^width:\s*\d{1,3}%;\s*background-color:\s*#[0-9a-f]{6};'
                         r'(?:\s*height:\s*\d{1,3}px;)?$',
    'd365-bar': r'^width:\s*\d{1,3}%;\s*background-color:\s*#[0-9a-f]{6};?$',
    'd365-stacked-bar-legend-dot': r'^background-color:\s*#[0-9a-f]{6};?$',
    'd365-stacked-bar-segment':
        r'^height:\s*\d+px;\s*background-color:\s*#[0-9a-f]{6};?$',
    'd365-legend-color': r'^background-color:\s*#[0-9a-f]{6};?$',
    # 饼图：CSS 里的 conic-gradient 是占位形状，真实角度必须行内覆盖
    'd365-mock-pie': r'^background:\s*conic-gradient\([^;]*\);?$',
}
# 没有类名可挂的两处：列表列宽（th）与数值列右对齐（td）
INLINE_STYLE_BY_TAG = {
    'th': r'^width:\s*\d+px;?$',
    'td': r'^text-align:\s*right;?$',
}

EMOJI = re.compile('[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF]')
FORBIDDEN_CHARS = '▼▲✕✖✔✓'
CJK = re.compile(r'[一-鿿]')
ENGLISH_WORD = re.compile(r'[A-Za-z]{3,}')
# 允许出现的英文（产品名与专有名词）
ENGLISH_OK = {'Dynamics', 'Excel', 'Word', 'BA', 'D365', 'PLM', 'BOM', 'VIP', 'CRM'}


# ------------------------------------------------------------------ DOM 解析

class Node(object):
    __slots__ = ('tag', 'attrs', 'children', 'parent', 'text')

    def __init__(self, tag, attrs, parent):
        self.tag = tag
        self.attrs = attrs
        self.children = []
        self.parent = parent
        self.text = ''

    def classes(self):
        return (self.attrs.get('class') or '').split()

    def walk(self):
        yield self
        for c in self.children:
            for n in c.walk():
                yield n

    def text_of(self):
        """本节点及其后代的可见文本（图标 SVG 不含文本，自然被排除）。"""
        out = [self.text]
        for c in self.children:
            out.append(c.text_of())
        return ''.join(out)

    def find_all(self, pred):
        return [n for n in self.walk() if n is not self and pred(n)]


class _Builder(html.parser.HTMLParser):
    def __init__(self):
        html.parser.HTMLParser.__init__(self, convert_charrefs=True)
        self.root = Node('#root', {}, None)
        self.stack = [self.root]
        self.errors = []

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if len(self.stack) == 1:
            self.errors.append('多余的开闭标签 </%s>' % tag)
            return
        node = self.stack.pop()
        if node.tag != tag:
            self.errors.append('标签不配平：<%s> 被 </%s> 关闭' % (node.tag, tag))

    def handle_data(self, data):
        self.stack[-1].text += data


def parse(markup):
    b = _Builder()
    b.feed(markup)
    b.close()
    unclosed = [n.tag for n in b.stack[1:]]
    return b.root, b.errors, unclosed


# --------------------------------------------------------------- 工具函数

def has_class(node, cls):
    return cls in node.classes()


def css_classes(css_path):
    with io.open(css_path, encoding='utf-8') as fh:
        css = fh.read()
    return set(re.findall(r'\.([A-Za-z][\w-]*)', css))


def normalize(node, deep=True):
    """DOM 规范化：丢纯空白文本、属性按名排序、class 按字母排序。

    只用于「同一次渲染的两次产物是否一致」这一判断，缩进/属性顺序差异
    在这里被吃掉，结构与文本差异全部保留。
    """
    attrs = []
    for key in sorted(node.attrs):
        value = node.attrs[key]
        if key == 'class':
            value = ' '.join(sorted(value.split()))
        attrs.append((key, value))
    kids = [normalize(c, deep) for c in node.children] if deep else []
    return (node.tag, tuple(attrs), node.text.strip(), tuple(kids))


def tree_of(markup):
    """规范化后的 DOM 元组树（比较与差异定位都用它）。"""
    root, _errors, _unclosed = parse(markup)
    return normalize(root)


def signature(markup):
    """可直接判等的字符串指纹（不需要定位差异时用它）。"""
    return repr(tree_of(markup))


# ------------------------------------------------------------------ 断言

def _all_labels(entities):
    """字段表里出现过的全部 displayname。标签只能从这个集合里取。"""
    return set(f.label for entity in entities.values() for f in entity.fields.values())


def _owner_view(node):
    """向上找到所属的 .d365-view-content 元素。"""
    while node is not None:
        if node.tag and has_class(node, 'd365-view-content'):
            return node
        node = node.parent
    return None


def _entity_key(node):
    """从视图 id 反推实体 key：`view-<key>` / `view-<key>-detail`。

    不能用「字段名 → Field」的全局字典：不同 Sheet 会有同名字段
    （Account.name 是「客户名称」、Activities.name 是「主题」），
    全局字典会把它们混成一个，必填星号与标签就全对错了行。

    弹窗例外：子网格「+ 新建」的快速创建窗体渲染在**父实体视图内**，
    字段却属于另一个实体。弹窗自带 `data-entity`（见 render/custom_page.py），
    据此解析，不能落到外层视图的实体上。
    """
    probe = node
    while probe is not None:
        if has_class(probe, 'd365-custom-page-overlay') and probe.attrs.get('data-entity'):
            return probe.attrs['data-entity']
        if has_class(probe, 'd365-view-content'):
            break
        probe = probe.parent
    view = _owner_view(node)
    if view is None:
        return None
    vid = view.attrs.get('id') or ''
    if not vid.startswith('view-'):
        return None
    key = vid[len('view-'):]
    if key.endswith('-detail'):
        key = key[:-len('-detail')]
    return key


def field_of(entities, entity_key, name):
    entity = entities.get(entity_key)
    if entity is None:
        return None
    return entity.fields.get(name)


def _check_command_bars(root, problems):
    for bar in root.find_all(lambda n: n.tag == 'section' and has_class(n, 'd365-command-bar')):
        backs = [n for n in bar.walk() if has_class(n, 'd365-command-back-btn')]
        if len(backs) != 1:
            problems.append('命令栏里返回按钮有 %d 个（必须恰好 1 个）' % len(backs))
        else:
            back = backs[0]
            if back.text_of().strip():
                problems.append('返回按钮带了文字 %r（只允许图标）' % back.text_of().strip())
            if not (back.attrs.get('title') == '返回'):
                problems.append('返回按钮的 title 必须是「返回」，实际 %r' % back.attrs.get('title'))
        labels = [n.text_of().strip() for n in bar.walk()
                  if has_class(n, 'd365-command-btn')]
        # 标准按钮必须按权威顺序完整出现（自定义按钮只能跟在后面）
        std = ('保存', '保存并关闭', '新建', '删除', '分配', '刷新', 'Word 模板') \
            if '保存' in labels else ('新建', '刷新', '删除', '导出 Excel', '从 Excel 导入')
        seq = [x for x in labels if x in std]
        if seq != list(std):
            problems.append('命令栏标准按钮序列不对：期望 %s，实际 %s'
                            % ('|'.join(std), '|'.join(seq)))
        custom = [x for x in labels if x not in std]
        # 标准序列本身不完整时位置比较没有意义（上面已经报过序列问题；
        # 这里若直接 index 会抛 ValueError，断言器自己崩掉就查不出真问题）
        if custom and all(x in labels for x in std) \
                and labels.index(custom[0]) < labels.index(std[-1]):
            problems.append('自定义按钮 %r 插到了标准按钮中间' % custom[0])
        seps = len(bar.find_all(lambda n: has_class(n, 'd365-command-separator')))
        if seps > 2:
            problems.append('命令栏分隔符 %d 个（最多 2 个：返回后、自定义前）' % seps)


def _check_inline_styles(root, problems):
    for node in root.walk():
        style = node.attrs.get('style')
        if style is None:
            continue
        allowed = None
        for cls in node.classes():
            if cls in INLINE_STYLE_BY_CLASS:
                allowed = INLINE_STYLE_BY_CLASS[cls]
                break
        if allowed is None:
            allowed = INLINE_STYLE_BY_TAG.get(node.tag)
        if allowed is None or not re.match(allowed, style):
            problems.append('不允许的行内样式：<%s style="%s">' % (node.tag, style))


def _check_classes(root, allowed, problems):
    for node in root.walk():
        for cls in node.classes():
            if cls not in allowed and cls not in EXTRA_CLASSES:
                problems.append('类名 %r 不在 CSS 白名单里（<%s>）' % (cls, node.tag))


def _check_text_hygiene(root, problems):
    for node in root.walk():
        for ch in node.text:
            if ch in FORBIDDEN_CHARS:
                problems.append('禁用字符 %r 出现在文本里' % ch)
            if EMOJI.match(ch):
                problems.append('禁用 Emoji %r 出现在文本里' % ch)
    # 命令栏按钮 / 选项卡 / 区块标题只允许中文（专有名词白名单除外）
    for cls in ('d365-command-btn', 'd365-tab', 'd365-section-title', 'd365-subgrid-btn'):
        for node in root.find_all(lambda n, c=cls: has_class(n, c)):
            label = node.text_of().strip()
            for word in ENGLISH_WORD.findall(label):
                if word not in ENGLISH_OK and not CJK.search(label.replace(word, '')):
                    problems.append('%s 的文案 %r 中英混编（%r）' % (cls, label, word))


def _check_structure(root, problems):
    workspaces = root.find_all(lambda n: has_class(n, 'd365-form-workspace'))
    bodies = root.find_all(lambda n: has_class(n, 'd365-form-body'))
    for body in bodies:
        if not body.parent or not has_class(body.parent, 'd365-form-workspace'):
            problems.append('Tab 体 #%s 不在 .d365-form-workspace 内'
                            % (body.attrs.get('id') or '?'))
    for ws in workspaces:
        inside = [n for n in ws.walk() if has_class(n, 'd365-form-body')]
        if not inside:
            problems.append('有一个 .d365-form-workspace 不含任何 .d365-form-body（空卡片）')
        active = [n for n in inside if has_class(n, 'active')]
        if len(active) != 1:
            problems.append('.d365-form-workspace 里 active 的 Tab 体有 %d 个（应为 1）' % len(active))
    for body in bodies:
        fields = body.find_all(lambda n: has_class(n, 'd365-section-fields'))
        for f in fields:
            cols = [c for c in f.classes() if c.startswith('d365-cols-')]
            if len(cols) != 1 or cols[0] not in ('d365-cols-1', 'd365-cols-2', 'd365-cols-3'):
                problems.append('.d365-section-fields 必须且只能配 d365-cols-1/2/3，实际 %s'
                                % ', '.join(cols))
    for node in root.walk():
        if node.tag == 'style':
            problems.append('产物里出现了 <style> 块（红线①）')
        for attr in node.attrs:
            if attr.startswith('on') and attr != 'on':
                problems.append('<%s> 带了内联事件 %s（交互一律走 runtime 委托）'
                                % (node.tag, attr))
        if node.tag == 'input' and node.attrs.get('type') == 'checkbox' \
                and 'checked' in node.attrs:
            problems.append('复选框预置了 checked（交互态不得预置）')
        if node.tag == 'svg' and 'width' in node.attrs:
            problems.append('SVG 直接写了 width 属性（尺寸一律交给 CSS：<%s>)' % node.tag)


def _check_ids(root, problems):
    seen = {}
    for node in root.walk():
        nid = node.attrs.get('id')
        if not nid:
            continue
        if nid in seen:
            problems.append('id 重复：%s' % nid)
        seen[nid] = node
    for node in root.find_all(lambda n: has_class(n, 'd365-timeline')):
        stray = [n.attrs['id'] for n in node.walk() if n.attrs.get('id')]
        if stray:
            problems.append('时间线内部不得有 id：%s' % '、'.join(stray))
    for node in root.find_all(lambda n: has_class(n, 'd365-view-content')):
        if not node.attrs.get('id'):
            problems.append('.d365-view-content 缺 id（视图切换靠它定位）')


def _check_grids(root, entities, problems):
    for table in root.find_all(lambda n: 'd365-grid-table' in n.classes()):
        entity_key = table.attrs.get('data-entity')
        cells = table.attrs.get('data-cells')
        if not cells:
            problems.append('列表缺 data-cells（列表→表单回填靠它）')
            continue
        names = [pair.split('=')[0] for pair in cells.split(',')]
        columns = [field_of(entities, entity_key, n) for n in names]
        ths = [n for n in table.walk() if n.tag == 'th']
        if len(ths) != len(columns) + 1:
            problems.append('%s 列表表头 %d 个、列 %d 个，对不上'
                            % (entity_key, len(ths), len(columns)))
        else:
            for i, f in enumerate(columns):
                label = ths[i + 1].text_of().strip()
                if f is None:
                    problems.append('%s 列表列 %s 不在字段表里' % (entity_key, names[i]))
                elif label != f.label:
                    problems.append('%s 列表列 %s 的表头是 %r，字段表 displayname 是 %r'
                                    % (entity_key, names[i], label, f.label))
        for tr in table.find_all(lambda n: n.tag == 'tr' and n.parent
                                 and n.parent.tag == 'tbody'):
            tds = [n for n in tr.children if n.tag == 'td']
            if len(tds) != len(columns) + 1:
                problems.append('列表行列数与 data-cells 不符（%d vs %d）'
                                % (len(tds) - 1, len(columns)))
                continue
            # 能下钻的行必须带整条记录的载荷：运行期照着它**按表单自己的
            # data-field 锚点**逐字段回填。只看 data-cells 的话，不在列表列里的
            # 表单字段永远拿不到这一行的值，留着构建期的示例值（台铃试跑实测：
            # 12 个明细视图 / 37 个字段「标题换了、内容没换」）。
            # 手写 raw 表格的行不带 data-record 就走运行期的兜底路——但那种行
            # 也不该套 clickable（那是渲染器给「有载荷的行」的标记）。
            if table.attrs.get('data-form') and has_class(tr, 'clickable') \
                    and not tr.attrs.get('data-record'):
                problems.append('%s 列表行缺 data-record（下钻会留着上一条记录的示例值）'
                                % entity_key)
            for i, f in enumerate(columns):
                td = tds[i + 1]
                want_link = f is not None and (f.dtype == 'lookup' or
                                               names[i] == table.attrs.get('data-primary'))
                if has_class(td, 'd365-link-cell') != want_link:
                    problems.append('列 %s 的蓝链标记错误（应%s蓝链）'
                                    % (names[i], '' if want_link else '不'))
                if f is not None and f.align == 'right':
                    if td.attrs.get('style') != 'text-align: right;':
                        problems.append('数值列 %s 缺少右对齐' % names[i])
                if f is not None and f.dtype == 'money':
                    if not re.match(r'^¥[\d,]+\.\d{2}$', td.text_of().strip()):
                        problems.append('金额列 %s 的显示值 %r 不是「¥ + 千分位 + 2 位小数」'
                                        % (names[i], td.text_of().strip()))


def _check_fields(root, entities, problems):
    labels = _all_labels(entities)
    # 「构建期写进去的值 = 浏览器里显示的值」的可判定形式：`type="number"` 的
    # 字面值只接受 `^-?\d*\.?\d*$`，带千分位（2,999.00）或货币符号时浏览器
    # **静默丢弃整个 value**——产物结构完全合法、断言全绿，控件却是空白的，
    # 只有跑起来才看得见（台铃价格模块试跑实测）。金额一律走 type="text"。
    for node in root.walk():
        if node.tag != 'input' or node.attrs.get('type') != 'number':
            continue
        raw = node.attrs.get('value')
        if raw is not None and not re.match(r'^-?\d*\.?\d*$', raw):
            problems.append('input[type="number"] 的 value=%r 会被浏览器丢弃'
                            '（带千分位 / 货币符号的值必须用 type="text"）' % raw)
    # 数值控件的「编辑契约」三件套——运行期的千分位与精度全由 data-decimals 驱动，
    # 缺一条就是「控件在、格式化不在」的静默退化：值看着对，一编辑就露馅。
    #   ① 控件带 data-decimals，且与字段表 precision 一致（int 恒 0）；
    #   ② 构建期写进去的 value 已经是标准文本：千分位 + **恰好** p 位小数；
    #   ③ 货币控件的 ¥ 是输入框**左边**的独立元素，且值里不再带货币符号。
    for node in root.find_all(lambda n: n.tag == 'input'):
        classes = node.classes()
        money = node.parent is not None and has_class(node.parent, 'd365-input-currency')
        if not money and 'd365-input-integer' not in classes and 'd365-input-decimal' not in classes:
            continue
        name = node.attrs.get('data-field') or '?'
        raw = node.attrs.get('data-decimals')
        if raw is None:
            problems.append('数值控件 %s 缺 data-decimals（运行期不做千分位与精度）' % name)
            continue
        f = field_of(entities, _entity_key(node), node.attrs.get('data-field'))
        prec = None if f is None else (0 if f.dtype == 'int' else f.precision)
        if prec is not None and raw != str(prec):
            problems.append('数值控件 %s 的 data-decimals=%s 与字段表 precision=%s 不一致'
                            % (name, raw, prec))
        value = node.attrs.get('value') or ''
        if value and not re.match(r'^-?\d{1,3}(,\d{3})*' + (r'\.\d{%s}$' % raw if raw.isdigit()
                                                           and int(raw) > 0 else '$'), value):
            problems.append('数值控件 %s 的值 %r 不是标准文本（千分位 + 恰好 %s 位小数）'
                            % (name, value, raw))
        if money:
            kids = node.parent.children
            prefix = kids[0] if kids else None
            if prefix is None or not has_class(prefix, 'd365-currency-prefix') \
                    or prefix.text_of().strip() != '¥':
                problems.append('货币控件 %s 的 ¥ 必须是输入框左侧的 .d365-currency-prefix' % name)
            if re.search(r'[¥￥]', value):
                problems.append('货币控件 %s 的 value=%r 里带了货币符号（符号由前缀元素承担）'
                                % (name, value))
    for cls in ('d365-field-label', 'd365-quick-view-field-label'):
        for label in root.find_all(lambda n, c=cls: has_class(n, c)):
            name = label.text_of().strip()
            if name not in labels:
                problems.append('字段标签 %r 不在字段表 displayname 里' % name)
    for field in root.find_all(lambda n: has_class(n, 'd365-field')):
        marks = field.find_all(lambda n: has_class(n, 'd365-field-required'))
        anchors = [n for n in field.walk() if n.attrs.get('data-field')]
        if not anchors:
            problems.append('.d365-field 里没有 data-field 锚点')
            continue
        name = anchors[0].attrs['data-field']
        f = field_of(entities, _entity_key(field), name)
        if f is None:
            problems.append('.d365-field 的 data-field=%r 不在 %s 的字段表里'
                            % (name, _entity_key(field)))
            continue
        locked = field.find_all(
            lambda n: n.tag in ('input', 'textarea') and has_class(n, 'locked')
            and (has_class(n, 'd365-input') or has_class(n, 'd365-input-textarea')))
        if bool(marks) != (f.required and not locked):
            problems.append('字段 %s 的必填星号与 requiredlevel 不一致' % f.name)
        read_only_mark = field.find_all(lambda n: has_class(n, 'd365-field-readonly'))
        if bool(locked) != bool(read_only_mark):
            problems.append('字段 %s 的只读三件套不齐（锁图标与 locked 控件必须成对）' % f.name)
        for node in locked:
            if 'readonly' not in node.attrs:
                problems.append('字段 %s 的只读控件缺 readonly 属性' % f.name)
    for item in root.find_all(lambda n: has_class(n, 'd365-lookup-item')):
        icons = item.find_all(lambda n: has_class(n, 'd365-lookup-item-icon'))
        details = item.find_all(lambda n: has_class(n, 'd365-lookup-item-details'))
        carets = item.find_all(lambda n: has_class(n, 'd365-lookup-expand-caret'))
        if len(icons) != 1 or len(details) != len(carets):
            problems.append('查找明细行结构不对：图标 %d 个、明细 %d 组、折角 %d 个'
                            % (len(icons), len(details), len(carets)))
    # 面板的三段结构：header / list / footer，items 一律装在 list 里
    # （2026-10-16 用户裁定：要滚动时只有 items 滚，表头表尾是固定件）。
    # 没有这层容器，250px 封顶之后跟着滚的就是整个面板——表头表尾一起跑掉，
    # footer 里的「+ 新建」还得下滚才够得着。这条是结构，所以构建期就得拦住。
    for panel in root.find_all(lambda n: has_class(n, 'd365-lookup-dropdown')):
        parts = ('d365-lookup-dropdown-header', 'd365-lookup-dropdown-list',
                 'd365-lookup-dropdown-footer')
        order = []
        for child in panel.children:
            for name in parts:
                if has_class(child, name):
                    order.append(name)
                    break
        if list(order) != list(parts):
            problems.append('查找面板的三段不对：%s（应为 header / list / footer 各一层）'
                            % ('、'.join(n.replace('d365-lookup-dropdown-', '')
                                         for n in order) or '什么都没有'))
            continue
        for item in panel.find_all(lambda n: has_class(n, 'd365-lookup-item')):
            node, inside = item.parent, False
            while node is not None and node is not panel:
                if has_class(node, 'd365-lookup-dropdown-list'):
                    inside = True
                    break
                node = node.parent
            if not inside:
                problems.append('查找面板里有 item 不在滚动区（.d365-lookup-dropdown-list）里：'
                                '它会跟着表头表尾一起滚')
                break
    # 多选面板同一套：首行「全选」是固定件，选项一律装在 list 里
    # （2026-10-16 用户裁定「钉住」——要滚的只有选项）。
    for panel in root.find_all(lambda n: has_class(n, 'd365-multiselect-dropdown')):
        parts = ('d365-multiselect-select-all', 'd365-multiselect-dropdown-list')
        order = []
        for child in panel.children:
            for name in parts:
                if has_class(child, name):
                    order.append(name)
                    break
        if list(order) != list(parts):
            problems.append('多选面板的两段不对：%s（应为 select-all / list 各一层）'
                            % ('、'.join(n.replace('d365-multiselect-', '')
                                         for n in order) or '什么都没有'))
            continue
        for option in panel.find_all(lambda n: has_class(n, 'd365-multiselect-option')):
            node, inside = option.parent, False
            while node is not None and node is not panel:
                if has_class(node, 'd365-multiselect-dropdown-list'):
                    inside = True
                    break
                node = node.parent
            if not inside:
                problems.append('多选面板里有选项不在滚动区'
                                '（.d365-multiselect-dropdown-list）里：'
                                '它会跟着「全选」那行一起滚')
                break


def _check_datepickers(root, problems):
    """日历骨架（42 格 / 7 个星期标题 / 翻月箭头）必须是构建期产出且初始为空。

    「格子为空」是核心不变量的可判定形式：运行期只往既有格子里写数字与类名，
    所以产物里一个预填的日期数字都不该有。
    """
    for picker in root.find_all(lambda n: has_class(n, 'd365-control-datepicker')):
        heads = picker.find_all(lambda n: has_class(n, 'd365-datepicker-day-header'))
        cells = picker.find_all(lambda n: has_class(n, 'd365-datepicker-day'))
        navs = picker.find_all(lambda n: has_class(n, 'd365-datepicker-nav'))
        months = picker.find_all(lambda n: has_class(n, 'd365-datepicker-month'))
        if (len(heads), len(cells), len(navs), len(months)) != (7, 42, 2, 1):
            problems.append('日历骨架不对：星期 %d 个 / 日期格 %d 个 / 翻月 %d 个 / 月份 %d 个'
                            '（应为 7 / 42 / 2 / 1）'
                            % (len(heads), len(cells), len(navs), len(months)))
        for cell in cells:
            if cell.text_of().strip():
                problems.append('日历格子预填了内容 %r（应当留空，由运行时填）'
                                % cell.text_of().strip())
                break


def _check_links(root, problems):
    """下钻与返回的目标视图必须真实存在（模板里 6 处漏参那类缺陷的接线层版本）。"""
    ids = set(n.attrs['id'] for n in root.walk() if n.attrs.get('id'))
    for attr in ('data-form', 'data-return', 'data-view', 'data-custom-page'):
        for node in root.walk():
            target = node.attrs.get(attr)
            if target and target not in ids:
                problems.append('<%s %s="%s"> 指向的视图不存在'
                                % (node.tag, attr, target))
    for table in root.find_all(lambda n: 'd365-grid-table' in n.classes()):
        # 状态栏与 .d365-grid-wrapper 同级，都在 .d365-grid-container 里
        holder = table.parent.parent if table.parent.parent else table
        bars = holder.find_all(lambda n: has_class(n, 'd365-grid-status-bar'))
        rows = table.find_all(lambda n: n.tag == 'tr' and n.parent
                              and n.parent.tag == 'tbody')
        if len(bars) != 1:
            problems.append('列表的状态栏有 %d 个（应为 1）' % len(bars))
        elif '行: %d' % len(rows) not in bars[0].text_of():
            problems.append('列表状态栏行数 %r 与实际行数 %d 不符'
                            % (bars[0].text_of().strip(), len(rows)))


UI_GROUPS = ('fields', 'sections', 'tabs', 'buttons')
UI_FIELD_ACTIONS = ('required', 'optional', 'readonly', 'editable')
UI_RULE_KEYS = {'name', 'when', 'show', 'hide', 'set'} | set(UI_FIELD_ACTIONS)


def _check_ui_rules(root, problems):
    """form.uiRules 的产物侧断言（运行期联动规则）。

    构建期 ui_rules.normalize 已经校验过配置；这里查的是产物里「规则还活着」：
    `data-ui-rules` 是合法 JSON、目标字段 / Section / Tab 在表单里真的存在、
    Tab 头带 `data-tab-name` 且指向真实 Tab 体。渲染器哪天漏挂属性、或者
    产物被手改坏了，都会在这里报出来。
    """
    for ws in root.find_all(lambda n: has_class(n, 'd365-form-workspace')
                            and n.attrs.get('data-ui-rules')):
        raw = ws.attrs.get('data-ui-rules')
        try:
            rules = json.loads(raw)
        except ValueError as exc:
            problems.append('data-ui-rules 不是合法 JSON：%s' % exc)
            continue
        if not isinstance(rules, list) or not rules:
            problems.append('data-ui-rules 必须是非空数组')
            continue

        tabs = [n for n in ws.walk()
                if has_class(n, 'd365-tab') and n.attrs.get('data-tab-name')]
        tab_names = [n.attrs.get('data-tab-name') for n in tabs]
        dup = sorted({name for name in tab_names if tab_names.count(name) > 1})
        if dup:
            problems.append('表单 Tab 名称重复：%s（uiRules 无法定位）' % '、'.join(dup))
        body_ids = {n.attrs.get('id') for n in ws.walk()
                    if has_class(n, 'd365-form-body')}
        for tab in tabs:
            if tab.attrs.get('data-target') not in body_ids:
                problems.append('Tab「%s」的 data-target 指向不存在的 Tab 体'
                                % tab.attrs.get('data-tab-name'))
        for tab in ws.walk():
            if (has_class(tab, 'd365-tab') and not tab.attrs.get('data-related')
                    and not tab.attrs.get('data-tab-name')):
                problems.append('Tab 头缺 data-tab-name（uiRules 无法定位 Tab）')

        fields = set()
        for row in ws.walk():
            if has_class(row, 'd365-field'):
                fields.update(n.attrs['data-field'] for n in row.walk()
                              if n.attrs.get('data-field'))
        sections = set()
        for sec in ws.walk():
            if not has_class(sec, 'd365-section'):
                continue
            title = next((c for c in sec.children
                          if has_class(c, 'd365-section-title')), None)
            if title is not None:
                sections.add(title.text_of().strip())

        buttons = {n.attrs.get('id') for n in root.walk()
                   if n.attrs.get('id') and has_class(n, 'd365-command-btn')}

        for i, rule in enumerate(rules):
            at = 'data-ui-rules[%d]' % i
            if not isinstance(rule, dict):
                problems.append('%s 不是对象' % at)
                continue
            unknown = sorted(set(rule) - UI_RULE_KEYS)
            if unknown:
                problems.append('%s 有不认识的键 %s' % (at, '、'.join(unknown)))
            if not isinstance(rule.get('when'), str) or not rule['when'].strip():
                problems.append('%s 缺 when 条件' % at)
            has_target = False
            for action in ('show', 'hide'):
                spec = rule.get(action)
                if spec is None:
                    continue
                if not isinstance(spec, dict):
                    problems.append('%s.%s 不是对象' % (at, action))
                    continue
                extra = sorted(set(spec) - set(UI_GROUPS))
                if extra:
                    problems.append('%s.%s 有不认识的组 %s'
                                    % (at, action, '、'.join(extra)))
                for group in UI_GROUPS:
                    names = spec.get(group)
                    if names is None:
                        continue
                    if (not isinstance(names, list)
                            or any(not isinstance(x, str) or not x for x in names)):
                        problems.append('%s.%s.%s 必须是非空字符串数组'
                                        % (at, action, group))
                        continue
                    has_target = has_target or bool(names)
                    if group == 'fields':
                        pool = fields
                    elif group == 'sections':
                        pool = sections
                    elif group == 'tabs':
                        pool = set(tab_names)
                    else:
                        pool = buttons
                    for name in names:
                        if name not in pool:
                            problems.append('%s.%s.%s 的目标 %r 不在表单里'
                                            % (at, action, group, name))
            for key in UI_FIELD_ACTIONS:
                names = rule.get(key)
                if names is None:
                    continue
                if (not isinstance(names, list)
                        or any(not isinstance(x, str) or not x for x in names)):
                    problems.append('%s.%s 必须是非空字符串数组' % (at, key))
                    continue
                has_target = has_target or bool(names)
                for name in names:
                    if name not in fields:
                        problems.append('%s.%s 的字段 %r 不在表单里'
                                        % (at, key, name))
            sets = rule.get('set')
            if sets is not None:
                if not isinstance(sets, dict) or not sets:
                    problems.append('%s.set 必须是非空对象' % at)
                else:
                    has_target = True
                    for name, value in sets.items():
                        if name not in fields:
                            problems.append('%s.set 的字段 %r 不在表单里'
                                            % (at, name))
                        if isinstance(value, (dict, list)):
                            problems.append('%s.set.%s 只能是字面量'
                                            % (at, name))
            if not has_target:
                problems.append('%s 没有任何动作目标' % at)


RAW_SCRIPT_FORBIDDEN = (
    ('document.createElement', '动态创建 DOM'),
    ('insertAdjacentHTML', '动态创建 DOM'),
    ('innerHTML', '动态创建 DOM'),
    ('.style.', '行内样式'),
    ('Blob', '客户端导出'),
    ('URL.createObjectURL', '客户端导出'),
    ('.download', '客户端导出'),
    ('MutationObserver', '全表单 DOM 监听'),
)

# 全局 change / input 委托不在窗体事件白名单里：字段联动一律用
# D365.onChange(viewId, field, handler)，避免一个字段变化触发整页重算。
GLOBAL_FIELD_LISTENER = re.compile(
    r'(?:document|window)\s*\.\s*addEventListener\s*\(\s*[\'"](?:change|input)[\'"]')


def _check_raw_scripts(root, problems):
    """表单 raw 脚本的白名单守卫。

    窗体事件只允许：可见性 / 必填 / 赋值 / 只读；此外只允许自定义弹窗与提醒。
    动态 DOM、行内样式、客户端导出、全表单 MutationObserver 都在这里被拦下。
    """
    for script in root.walk():
        if script.tag != 'script':
            continue
        node, inside_form = script, False
        while node is not None:
            if has_class(node, 'd365-form-workspace'):
                inside_form = True
                break
            node = node.parent
        if not inside_form:
            continue
        text = script.text
        for needle, label in RAW_SCRIPT_FORBIDDEN:
            if needle in text:
                problems.append(
                    '表单 raw 脚本使用了%s（%s）；窗体事件只允许可见性 / 必填 / '
                    '赋值 / 只读，自定义弹窗与提醒除外' % (label, needle))
        if GLOBAL_FIELD_LISTENER.search(text):
            problems.append(
                '表单 raw 脚本使用了全表单 change / input 监听；字段联动请用 '
                'D365.onChange(viewId, field, handler)')


def _check_misc(root, problems):
    for cls, limit in (('d365-timeline-header', 0), ('d365-th-sorted', 1)):
        found = root.find_all(lambda n, c=cls: has_class(n, c))
        if len(found) > limit:
            problems.append('%s 出现 %d 次（上限 %d）' % (cls, len(found), limit))
    timelines = root.find_all(lambda n: has_class(n, 'd365-timeline'))
    areas = root.find_all(lambda n: has_class(n, 'd365-timeline-input-area'))
    if len(timelines) != len(areas):
        problems.append('时间线 %d 条、输入区 %d 个（必须一一对应）' % (len(timelines), len(areas)))
    if not root.find_all(lambda n: has_class(n, 'd365-message-bar')):
        problems.append('产物里没有 Warning Bar 占位（每个表单都必须有）')
    # QVF 卡同理：不声明 data-qvf-ref 的卡下钻时不会跟着换记录——标题换了、
    # 卡里还是上一条记录的取值。渲染器只要有查找字段就推得出这个引用。
    for card in root.find_all(lambda n: has_class(n, 'd365-quick-view-form')):
        if not card.attrs.get('data-qvf-ref'):
            problems.append('QVF 卡没有 data-qvf-ref（下钻时不会跟着换记录）')


# 页脚三个按钮的类名与顺序：运行时、CSS 与这里的三方契约（渲染器侧的同名常量）
BPF_FOOTER_BUTTONS = ('d365-bpf-next-stage-btn', 'd365-bpf-set-active-btn',
                      'd365-bpf-finish-btn')


def _check_bpf(root, problems):
    """BPF 的构建期硬规则（components/form.md §5 的规则总表与自检清单）。

    只查「HTML 里能看出来的那一半」：对勾是否**常驻**每个圆点、三态是否互斥、
    页脚形状是否合法、阶段序号是否连续、只读态是否与初始阶段一致。另一半
    （点「下一阶段」后对勾跟着 `.completed` 显形、按钮按状态显隐、运行期不得
    新增 SVG）只有跑起来才看得见，由 examples 的探针在无头 Edge 里断言——
    只查结构查不出「按钮点了没反应」，只跑交互又看不见初始 HTML 长什么样。

    （阶段间的横线不是元素：它是 `.d365-bpf-track-scroll` 的渐变背景，
      所以这里不去找 `.d365-bpf-connector`——它若真出现，会先在类名白名单里报错。）

    **页脚按钮两种合法形状**（M2 收口，两条路径互斥）：
        0 个      手写路径（raw 逃生舱）——按钮由那一块自己的 JS 生成
        恰 3 个   渲染器路径——类名与顺序固定为 下一阶段 / 设为可用 / 完成，
                  由 CSS 按阶段状态显隐，运行期只切类名
    其余一律报错：这样无论渲染器哪天退回「只给当前阶段生成按钮」，还是有人往
    产物里手塞第四个按钮，都会当场被抓住。
    """
    for bar in root.find_all(lambda n: has_class(n, 'd365-bpf')):
        if len(bar.find_all(lambda n: has_class(n, 'd365-bpf-left'))) != 1:
            problems.append('BPF 缺左侧流程信息面板 .d365-bpf-left（或不止一个）')
        track = bar.find_all(lambda n: has_class(n, 'd365-bpf-track'))
        if len(track) != 1:
            problems.append('BPF 的 .d365-bpf-track 有 %d 个（必须恰好 1 个）' % len(track))
            continue
        track = track[0]
        if len(track.find_all(lambda n: has_class(n, 'd365-bpf-track-scroll'))) != 1:
            problems.append('BPF 的轨道必须恰好一个 .d365-bpf-track-scroll'
                            '（阶段间横线是它画的）')
        stages = track.find_all(lambda n: has_class(n, 'd365-bpf-stage'))
        if not stages:
            problems.append('BPF 轨道里一个 .d365-bpf-stage 都没有')
            continue

        nums = []
        for stage in stages:
            raw = stage.attrs.get('data-stage')
            try:
                nums.append(int(raw))
            except (TypeError, ValueError):
                problems.append('BPF 阶段缺合法的 data-stage（实际 %r）' % raw)
            diamonds = [n for n in stage.walk() if has_class(n, 'd365-bpf-diamond')]
            if len(diamonds) != 1:
                problems.append('BPF 阶段 %s 的圆点数不是 1' % raw)
            else:
                # 只数圆点里的：下拉面板的只读字段锁图标也是 .d365-icon
                marks = [n for n in diamonds[0].walk()
                         if n.tag == 'svg' and has_class(n, 'd365-icon')]
                if len(marks) != 1:
                    problems.append(
                        'BPF 阶段 %s 的对勾 SVG 有 %d 个（必须每个圆点常驻 1 个——'
                        '只给已完成阶段写，推进后就补不出勾了）' % (raw, len(marks)))
            if len(stage.find_all(lambda n: has_class(n, 'd365-bpf-stage-label'))) != 1:
                problems.append('BPF 阶段 %s 的阶段名 .d365-bpf-stage-label 不是 1 个' % raw)
            dropdowns = stage.find_all(lambda n: has_class(n, 'd365-bpf-stage-dropdown'))
            if len(dropdowns) != 1:
                problems.append('BPF 阶段 %s 的下拉面板不唯一' % raw)
            cls = stage.classes()
            if 'completed' in cls and 'active' in cls:
                problems.append('BPF 阶段 %s 同时是 completed 与 active' % raw)

            # 只读三件套由**构建期**按初始阶段派生：completed ⇒ 锁定，其余 ⇒ 可编辑。
            # 这条断言有牙：渲染器哪天退化成「永远只读」或「永远可编辑」都会当场报错。
            readonly = 'completed' in cls
            for dropdown in dropdowns:
                for field in dropdown.find_all(lambda n: has_class(n, 'd365-field')):
                    locks = field.find_all(lambda n: has_class(n, 'd365-field-readonly'))
                    if bool(locks) != readonly:
                        problems.append(
                            'BPF 阶段 %s 的字段只读态与阶段状态不符（%s 阶段应%s只读）'
                            % (raw, cls and '已完成' or '未完成', '' if readonly else '不'))

            footer_btns = [n for f in stage.walk()
                           if has_class(f, 'd365-bpf-stage-dropdown-footer')
                           for n in f.walk() if n.tag == 'button']
            if footer_btns:
                got = [c for b in footer_btns for c in b.classes()
                       if c in BPF_FOOTER_BUTTONS]
                if len(footer_btns) != len(BPF_FOOTER_BUTTONS) or got != list(BPF_FOOTER_BUTTONS):
                    problems.append(
                        'BPF 阶段 %s 的页脚按钮形状不对：%d 个、类名 %s。'
                        '页脚只能 0 个（手写路径，按钮由那段 JS 生成）或恰 3 个'
                        '（渲染器路径，顺序必须是 %s）'
                        % (raw, len(footer_btns), '、'.join(got) or '（无）',
                           ' → '.join(BPF_FOOTER_BUTTONS)))

        if nums != list(range(1, len(stages) + 1)):
            problems.append('BPF 阶段序号必须是从 1 开始、按轨道顺序递增的整数，实际 %s'
                            % (nums or '（无）'))
        actives = [n for n in stages if 'active' in n.classes()]
        if len(actives) > 1:
            problems.append('BPF 有 %d 个 active 阶段（至多 1 个）' % len(actives))
        raw_active = track.attrs.get('data-active-stage')
        try:
            initial = int(raw_active)
        except (TypeError, ValueError):
            problems.append('bpf-track 缺 data-active-stage（初始阶段无处声明，实际 %r）'
                            % raw_active)
        else:
            if not 1 <= initial <= len(stages):
                problems.append('data-active-stage=%d 超出阶段数 1..%d'
                                % (initial, len(stages)))
            if actives and actives[0] is not stages[initial - 1]:
                problems.append('active 的阶段不是 data-active-stage=%d 指定的那一个'
                                % initial)


# 仪表板的几何口径。这里**故意与 render/dashboard.py 各存一份**：断言的价值就在
# 「两边独立」，改了渲染器的表却没同步规范，这一份会当场报错。照抄渲染器的常量
# 等于把断言写成同义反复，一条都查不出来。
DASH_FUNNEL_WIDTHS = {
    5: (96, 78, 60, 44, 28),
    6: (96, 82, 68, 54, 40, 26),
    7: (96, 84, 72, 60, 48, 36, 24),
    8: (96, 86, 76, 66, 56, 46, 36, 26),
}
DASH_PALETTE = ('#0078d4', '#038387', '#107c41', '#c19c00',
                '#d83b01', '#c43b00', '#a80000', '#8b0000')
DASH_STACKED_MAX_PX = 200
DASH_YAXIS_TICKS = 5
# 漏斗卡的内容预算：卡片写死 340px，减去卡头 / padding 后内容区约 261px，
# 再扣图例与上下留白 37px。与渲染器各存一份（同 DASH_FUNNEL_WIDTHS 的理由）。
DASH_CARD_CONTENT_PX = 261
DASH_FUNNEL_LEGEND_PX = 37
DASH_STAGE_DEFAULT_PX = 38
DASH_STAGE_GAP_PX = 4
CARD_SPAN_RE = re.compile(r'^d365-dash-span-(\d)$')
CONIC_STOP_RE = re.compile(r'(#[0-9a-f]{6})\s+([\d.]+)%\s+([\d.]+)%')


def _style_props(node):
    """'width:96%; background-color:#0078d4;' → {'width': '96%', …}。"""
    out = {}
    for part in (node.attrs.get('style') or '').split(';'):
        if ':' in part:
            key, value = part.split(':', 1)
            out[key.strip()] = value.strip()
    return out


def _amount(text):
    """'¥1,200.00' / '¥15M' / '45' → float；解析不了返回 None。

    轴刻度的紧凑写法是「2 位小数内精确可回读」的（`¥15M` ⇔ 15000000），
    所以这里能拿轴顶反推比例，再去核对每根柱子 / 每个色块的像素量。
    """
    m = re.match(r'^[¥￥]?(-?\d+(?:\.\d+)?)([MK])?$',
                 re.sub(r'[\s,]', '', str(text or '')))
    if not m:
        return None
    value = float(m.group(1))
    return value * {'M': 1e6, 'K': 1e3}.get(m.group(2), 1)


def _one(node, cls, where, problems, what=''):
    found = [n for n in node.walk() if has_class(n, cls)]
    if len(found) != 1:
        problems.append('%s：%s 有 %d 个（必须恰好 1 个）'
                        % (where, what or cls, len(found)))
        return None
    return found[0]


def _check_funnel(content, where, problems):
    rows = [n for n in content.walk() if has_class(n, 'd365-funnel-stage-row')]
    legend = [n for n in content.walk() if has_class(n, 'd365-funnel-legend-item')]
    if not rows:
        problems.append('%s：漏斗一个阶段行都没有' % where)
        return
    if len(legend) != len(rows):
        problems.append('%s：漏斗图例 %d 项、阶段 %d 行（必须一一对应）'
                        % (where, len(legend), len(rows)))
    colors, widths = [], []
    for i, row in enumerate(rows):
        stage = _one(row, 'd365-funnel-stage', where, problems, '第 %d 层的色块' % (i + 1))
        shown = _one(row, 'd365-funnel-stage-value', where, problems,
                     '第 %d 层的数值' % (i + 1))
        if stage is None:
            continue
        props = _style_props(stage)
        raw = props.get('width', '')
        if not re.match(r'^\d{1,3}%$', raw):
            problems.append('%s：第 %d 层的宽度 %r 不是百分比' % (where, i + 1, raw))
        else:
            widths.append(int(raw[:-1]))
        bg = props.get('background-color')
        if bg not in DASH_PALETTE:
            problems.append('%s：第 %d 层的颜色 %r 不在规范调色板里' % (where, i + 1, bg))
        colors.append(bg)
        if shown is not None:
            value = _amount(shown.text_of())
            if value is None or value <= 0:
                problems.append('%s：第 %d 层显示的 %r 不是正数'
                                '（零值分类不许画出来）' % (where, i + 1, shown.text_of().strip()))
    # 宽度是业务口径：阶段数命中规范表就必须逐位相符，表外才允许同斜率兜底
    want = DASH_FUNNEL_WIDTHS.get(len(rows))
    if want is not None:
        if tuple(widths) != want:
            problems.append('%s：%d 阶段漏斗的宽度 %s 与规范表 %s 不符'
                            % (where, len(rows), widths, list(want)))
    elif any(widths[i] <= widths[i + 1] for i in range(len(widths) - 1)):
        problems.append('%s：漏斗宽度必须逐层递减，实际 %s' % (where, widths))
    # 阶段高：图表卡高度写死（.d365-dashboard-card.chart），阶段多了必须往里收。
    # 这里**独立于渲染器**重算一遍预算——渲染器改了行高表而没同步，这条会响。
    heights = set()
    for i, row in enumerate(rows):
        stage = _one(row, 'd365-funnel-stage', where, problems, '第 %d 层的色块' % (i + 1))
        if stage is None:
            continue
        raw = _style_props(stage).get('height')
        if raw is None:
            heights.add(DASH_STAGE_DEFAULT_PX)
            continue
        if not re.match(r'^\d{1,3}px$', raw):
            problems.append('%s：第 %d 层的行高 %r 不是像素值' % (where, i + 1, raw))
            continue
        heights.add(int(raw[:-2]))
    if len(heights) > 1:
        problems.append('%s：漏斗各阶段的行高不一致（%s）'
                        % (where, '、'.join(str(h) for h in sorted(heights))))
    elif heights:
        used = len(rows) * (heights.pop() + DASH_STAGE_GAP_PX) + DASH_FUNNEL_LEGEND_PX
        if used > DASH_CARD_CONTENT_PX:
            problems.append('%s：%d 级漏斗要 %dpx，卡片内容区只有 %dpx'
                            '（阶段会被裁掉）' % (where, len(rows), used, DASH_CARD_CONTENT_PX))
    for i, item in enumerate(legend):
        dot = _one(item, 'd365-funnel-legend-dot', where, problems,
                   '第 %d 项图例的色标' % (i + 1))
        if dot is not None and i < len(colors) \
                and _style_props(dot).get('background-color') != colors[i]:
            problems.append('%s：第 %d 项图例色标与对应阶段的颜色不一致' % (where, i + 1))


def _check_bar(content, where, problems):
    rows = [n for n in content.walk() if has_class(n, 'd365-bar-row')]
    if not rows:
        problems.append('%s：条形图一行都没有' % where)
        return
    widths, values = [], []
    for i, row in enumerate(rows):
        _one(row, 'd365-bar-label', where, problems, '第 %d 行的标签' % (i + 1))
        wrapper = _one(row, 'd365-bar-wrapper', where, problems, '第 %d 行的槽' % (i + 1))
        bar = _one(row, 'd365-bar', where, problems, '第 %d 行的条' % (i + 1))
        if bar is None:
            continue
        props = _style_props(bar)
        raw = props.get('width', '')
        widths.append(int(raw[:-1]) if re.match(r'^\d{1,3}%$', raw) else None)
        if props.get('background-color') not in DASH_PALETTE:
            problems.append('%s：第 %d 行的颜色 %r 不在规范调色板里'
                            % (where, i + 1, props.get('background-color')))
        if widths[-1] is None:
            problems.append('%s：第 %d 行的宽度 %r 不是百分比' % (where, i + 1, raw))
        value = _amount(bar.text_of())
        values.append(value)
        if value is None or value <= 0:
            problems.append('%s：第 %d 行的数值 %r 不是正数'
                            '（零值分类不许画出来）' % (where, i + 1, bar.text_of().strip()))
        if wrapper is not None and wrapper.find_all(lambda n: has_class(n, 'd365-bar')) != [bar]:
            problems.append('%s：第 %d 行的条不在 .d365-bar-wrapper 里' % (where, i + 1))
    if any(v is None for v in values) or any(w is None for w in widths):
        return
    top = max(values)
    if max(widths) != 100:
        problems.append('%s：最长的一条宽度是 %d%%（最长的必须是 100%%）' % (where, max(widths)))
    # 条长与数值成正比——手算像素值时最常错的就是这一条
    for i, (width, value) in enumerate(zip(widths, values)):
        want = value * 100.0 / top
        if abs(width - want) > 1:
            problems.append('%s：第 %d 行的条长 %d%% 与数值 %s 不成比例（应约 %.1f%%）'
                            % (where, i + 1, width, _trim_num(value), want))


def _trim_num(value):
    text = '%.2f' % value
    return text.rstrip('0').rstrip('.') if '.' in text else text


def _check_stacked(content, where, problems):
    legend = [n for n in content.walk() if has_class(n, 'd365-stacked-bar-legend-item')]
    groups = [n for n in content.walk() if has_class(n, 'd365-stacked-bar-group')]
    xlabels = [n for n in content.walk() if has_class(n, 'd365-stacked-bar-xaxis-label')]
    ylabels = [n for n in content.walk() if has_class(n, 'd365-stacked-bar-yaxis-label')]
    for cls, name in (('d365-stacked-bar-canvas', '画布'), ('d365-stacked-bar-yaxis', 'Y 轴'),
                      ('d365-stacked-bar-area', '绘图区'), ('d365-stacked-bar-body', '柱区'),
                      ('d365-stacked-bar-xaxis', 'X 轴')):
        _one(content, cls, where, problems, name)
    if not legend or not groups:
        problems.append('%s：堆叠柱缺图例或一根柱子都没有' % where)
        return
    if len(ylabels) != DASH_YAXIS_TICKS:
        problems.append('%s：Y 轴刻度 %d 个（应为 %d 个，与 4 条网格线对齐）'
                        % (where, len(ylabels), DASH_YAXIS_TICKS))
    if len(xlabels) != len(groups):
        problems.append('%s：X 轴标签 %d 个、柱子 %d 根（必须一一对应）'
                        % (where, len(xlabels), len(groups)))

    series = []
    for i, item in enumerate(legend):
        dot = _one(item, 'd365-stacked-bar-legend-dot', where, problems,
                   '第 %d 项图例的色标' % (i + 1))
        if dot is not None and _style_props(dot).get('background-color') \
                not in DASH_PALETTE:
            problems.append('%s：第 %d 项图例的颜色不在规范调色板里' % (where, i + 1))
        series.append(item.text_of().strip())

    top = _amount(ylabels[0].text_of()) if ylabels else None
    if top is None or top <= 0:
        problems.append('%s：Y 轴顶端的刻度 %r 读不出数值'
                        % (where, ylabels[0].text_of().strip() if ylabels else '（无）'))
    scale = (DASH_STACKED_MAX_PX / top) if top else 0

    for i, group in enumerate(groups):
        bars = _one(group, 'd365-stacked-bar', where, problems, '第 %d 根柱子' % (i + 1))
        if bars is None:
            continue
        segs = [n for n in bars.walk() if has_class(n, 'd365-stacked-bar-segment')]
        if len(segs) > len(series):
            problems.append('%s：第 %d 根柱子有 %d 段，比系列数 %d 还多'
                            % (where, i + 1, len(segs), len(series)))
        total = 0.0
        for seg in segs:
            props = _style_props(seg)
            raw = props.get('height', '')
            height = int(raw[:-2]) if re.match(r'^\d+px$', raw) else None
            if height is None:
                problems.append('%s：第 %d 根柱子里的段高 %r 不是像素值'
                                % (where, i + 1, raw))
                continue
            bg = props.get('background-color')
            if bg not in DASH_PALETTE:
                problems.append('%s：第 %d 根柱子里有一段颜色 %r 不在规范调色板里'
                                % (where, i + 1, bg))
            # 段的 title 自报「哪个系列、多少钱」——像素高与这个金额成正比
            title = seg.attrs.get('title') or ''
            m = re.match(r'^(.+)-¥([\d,]+)$', title)
            if not m or m.group(1) not in series:
                problems.append('%s：第 %d 根柱子里有一段 title=%r 不是「系列-¥金额」'
                                % (where, i + 1, title))
                continue
            value = float(m.group(2).replace(',', ''))
            total += value
            if not scale:
                continue
            want = value * scale
            if abs(height - want) > 1 and not (height == 2 and want <= 2):
                problems.append('%s：第 %d 根柱子的段高 %dpx 与金额 %s 不成比例'
                                '（应约 %.1fpx）'
                                % (where, i + 1, height, m.group(2), want))
            if bg != DASH_PALETTE[series.index(m.group(1))]:
                problems.append('%s：第 %d 根柱子里 %s 的段色与图例色标不一致'
                                % (where, i + 1, m.group(1)))
        if scale and total * scale > DASH_STACKED_MAX_PX + 1:
            problems.append('%s：第 %d 根柱子总高 %.1fpx 超过了轴顶 %dpx'
                            % (where, i + 1, total * scale, DASH_STACKED_MAX_PX))


def _check_pie(content, where, problems):
    pie = _one(content, 'd365-mock-pie', where, problems, '饼图盘子')
    items = [n for n in content.walk() if has_class(n, 'd365-legend-item')]
    if pie is None:
        return
    stops = CONIC_STOP_RE.findall(_style_props(pie).get('background', ''))
    if not stops:
        problems.append('%s：饼图的 conic-gradient 里读不出任何色段' % where)
        return
    if len(stops) != len(items):
        problems.append('%s：饼图 %d 段、图例 %d 项（必须一一对应）'
                        % (where, len(stops), len(items)))
    if abs(float(stops[0][1])) > 0.05:
        problems.append('%s：饼图第一段从 %.1f%% 起（必须 0%%）' % (where, float(stops[0][1])))
    if abs(float(stops[-1][2]) - 100.0) > 0.05:
        problems.append('%s：饼图最后一段收在 %.1f%%（必须 100%%，缺口会露出底色）'
                        % (where, float(stops[-1][2])))
    counts = []
    for i, item in enumerate(items):
        m = re.match(r'^(.+?)\s*\((\d+)\)$', item.text_of().strip())
        counts.append(int(m.group(2)) if m else None)
    total = sum(c for c in counts if c) if all(c is not None for c in counts) else None
    prev_end = 0.0
    for i, (color, start, end) in enumerate(stops):
        start, end = float(start), float(end)
        label = stops[i][0]
        if color not in DASH_PALETTE:
            problems.append('%s：饼图第 %d 段的颜色 %r 不在规范调色板里' % (where, i + 1, color))
        if end <= start:
            problems.append('%s：饼图第 %d 段的跨度是 %.1f%%（零值分类不许画出来）'
                            % (where, i + 1, end - start))
        if abs(start - prev_end) > 0.05:
            problems.append('%s：饼图第 %d 段从 %.1f%% 起，上一段停在 %.1f%%（有空隙）'
                            % (where, i + 1, start, prev_end))
        prev_end = end
        if i < len(items):
            _one(items[i], 'd365-legend-color', where, problems,
                 '第 %d 项图例的色块' % (i + 1))
            color_node = [n for n in items[i].walk() if has_class(n, 'd365-legend-color')]
            if color_node and _style_props(color_node[0]).get('background-color') != color:
                problems.append('%s：饼图第 %d 段的颜色与图例色块不一致' % (where, i + 1))
            # 角度必须与图例括号里的条数成正比
            if total and counts[i] is not None:
                want = counts[i] * 100.0 / total
                if abs((end - start) - want) > 0.2:
                    problems.append('%s：饼图第 %d 段占 %.1f%%，但图例说 %d/%d 条'
                                    '（应约 %.1f%%）'
                                    % (where, i + 1, end - start, counts[i], total, want))


def _check_mini_table(table, entities, where, problems):
    key = table.attrs.get('data-entity')
    if not key:
        problems.append('%s：迷你表格缺 data-entity（视图 id 是 view-dashboard，'
                        '反推不出实体，必须自报家门）' % where)
        return
    cells = table.attrs.get('data-cells')
    ths = [n.text_of().strip() for n in table.walk() if n.tag == 'th']
    names = [pair.split('=')[0] for pair in (cells or '').split(',') if pair]
    if not cells:
        problems.append('%s：迷你表格缺 data-cells（下钻回填靠它）' % where)
    if len(ths) != len(names):
        problems.append('%s：迷你表格表头 %d 个、data-cells %d 项，对不上'
                        % (where, len(ths), len(names)))
    for i, pair in enumerate((cells or '').split(',')):
        if not pair:
            continue
        at = pair.find('=')
        # 迷你表格没有复选框列，索引从 0 起（顶层列表因为有复选框是从 1 起）
        if at < 0 or pair[at + 1:] != str(i):
            problems.append('%s：data-cells 的 %r 索引应为 %d（迷你表格没有复选框列）'
                            % (where, pair, i))
    has_detail = bool(table.attrs.get('data-form'))
    rows = [tr for tr in table.find_all(lambda n: n.tag == 'tr' and n.parent
                                        and n.parent.tag == 'tbody')]
    entity = entities.get(key) if entities else None
    if entity is None:
        # 单跑断言器（不传配置）时只查结构，字段口径留给带配置的那一次
        return
    for i, name in enumerate(names):
        f = entity.fields.get(name)
        if f is None:
            problems.append('%s：迷你表格的列 %s 不在 %s 的字段表里' % (where, name, key))
        elif i < len(ths) and ths[i] != f.label:
            problems.append('%s：迷你表格列 %s 的表头是 %r，字段表 displayname 是 %r'
                            % (where, name, ths[i], f.label))
    for tr in rows:
        tds = [n for n in tr.children if n.tag == 'td']
        if len(tds) != len(names):
            problems.append('%s：迷你表格行的列数 %d 与 data-cells %d 项不符'
                            % (where, len(tds), len(names)))
            continue
        for i, td in enumerate(tds):
            f = entity.fields.get(names[i]) if i < len(names) else None
            if f is None:
                continue
            if has_class(td, 'text-right') != (f.align == 'right'):
                problems.append('%s：迷你表格列 %s 的右对齐与字段表不符' % (where, names[i]))
            if i == 0 and has_class(td, 'd365-link-cell') != has_detail:
                problems.append('%s：迷你表格首列的蓝链与 data-form 不配套'
                                '（蓝链必须点得动）' % where)


def _check_dashboard(root, entities, problems):
    """仪表板：容器 / 卡片栅格 / 六类图表各自的几何口径。

    查的是「渲染器算出来的东西」与规范表是否一致——宽度表、调色板、轴顶 200px、
    饼图角度收口。这类量手写时代全是硬编码数字（一组 12 月 × 5 区域就 60 个），
    所以每一条都必须机械可判定，否则渲染器哪天算歪了没人看得出来。
    """
    for box in root.find_all(lambda n: has_class(n, 'd365-dashboard-container')):
        cols = [c for c in box.classes() if re.match(r'^d365-dash-\dcol$', c)]
        if len(cols) != 1 or cols[0] not in ('d365-dash-2col', 'd365-dash-3col',
                                             'd365-dash-4col'):
            problems.append('仪表板容器必须恰好带一个 d365-dash-2col/3col/4col，实际 %s'
                            % ('、'.join(cols) or '（一个都没有）'))
            continue
        ncol = int(cols[0][len('d365-dash-'):-3])
        cards = [n for n in box.children if n.tag == 'div'
                 and (has_class(n, 'd365-dashboard-card')
                      or has_class(n, 'd365-dashboard-stat-card'))]
        if not cards:
            problems.append('仪表板一张卡片都没有')
            continue
        for i, card in enumerate(cards):
            where = '仪表板第 %d 张卡片' % (i + 1)
            spans = [CARD_SPAN_RE.match(c).group(1) for c in card.classes()
                     if CARD_SPAN_RE.match(c)]
            if len(spans) != 1:
                problems.append('%s 必须恰好带一个 d365-dash-span-N，实际 %s'
                                % (where, '、'.join(spans) or '（没有）'))
            elif int(spans[0]) > ncol:
                problems.append('%s 跨 %s 列，容器只有 %d 列' % (where, spans[0], ncol))

            if has_class(card, 'd365-dashboard-stat-card'):
                _one(card, 'd365-dashboard-stat-value', where, problems, '指标值')
                _one(card, 'd365-dashboard-stat-label', where, problems, '指标名')
                trends = card.find_all(lambda n: has_class(n, 'd365-dashboard-stat-trend'))
                caps = card.find_all(lambda n: has_class(n, 'd365-dashboard-stat-caption'))
                if len(caps) > len(trends):
                    problems.append('%s 的补充说明没有挂在趋势里' % where)
                continue

            _one(card, 'd365-dashboard-card-title', where, problems, '卡片标题')
            content = _one(card, 'd365-dashboard-card-content', where, problems, '卡片内容')
            if content is None:
                continue
            for cls, check in (('d365-funnel-chart', _check_funnel),
                               ('d365-bar-chart', _check_bar),
                               ('d365-stacked-bar-chart', _check_stacked),
                               ('d365-chart-pie-container', _check_pie)):
                if content.find_all(lambda n, c=cls: has_class(n, c)):
                    check(content, where, problems)
                    break
            else:
                tables = content.find_all(lambda n: has_class(n, 'd365-dashboard-mini-table'))
                if tables:
                    for table in tables:
                        _check_mini_table(table, entities, where, problems)
                else:
                    problems.append('%s 的内容区不是六类图表里的任何一种' % where)


# 开关弹窗有两种**同样合法**的写法，断言只该管「有没有通路」，不该管写法：
#   · 渲染器产出的 data-* 委托： opener 带 data-custom-page="<id>"，
#     关闭按钮带 data-action="close-page"（运行期一处委托认领，见 runtime.js）；
#   · 规范文档化的全局函数：onclick="openCustomPage('<id>')" /
#     onclick="closeCustomPage('<id>')"（可以和 alert(...) 拼在同一行）。
# 早先只认前者，于是把按文档写的手写产物判成「没有任何按钮能打开它」——
# 那是断言不认识规范，不是产物有毛病。
OPEN_PAGE_RE = re.compile(r"openCustomPage\(\s*'([^']+)'\s*\)")
CLOSE_PAGE_RE = re.compile(r"closeCustomPage\(\s*'([^']+)'\s*\)")

# 内容区的「标准组件」判据：节点带着 CSS 里有定义的组件族类名（弹窗里不许
# 出现裸 div 拼版）。字段、设置卡片与快速视图窗体是常规三样，工商查询面板 /
# Web 资源容器的类族也在样式库里，同样算标准件——判据是「有没有样式」而不是
# 「是不是我认识的那三个类名」。
BODY_COMPONENTS = ('d365-field', 'd365-setting-card', 'd365-quick-view-form')
BODY_COMPONENT_PREFIXES = ('d365-biz-', 'd365-webresource-')


def _opens(node):
    """这个节点能打开哪些弹窗（data-* 与 onclick 两种写法取并集）。"""
    ids = set()
    if node.attrs.get('data-custom-page'):
        ids.add(node.attrs['data-custom-page'])
    ids.update(OPEN_PAGE_RE.findall(node.attrs.get('onclick') or ''))
    return ids


def _closes(node):
    """这个节点是不是「关闭」钩子（同样是两种写法）。"""
    if node.attrs.get('data-action') == 'close-page':
        return True
    return bool(CLOSE_PAGE_RE.search(node.attrs.get('onclick') or ''))


def _is_body_component(node):
    for cls in node.classes():
        if cls in BODY_COMPONENTS:
            return True
        if cls.startswith(BODY_COMPONENT_PREFIXES):
            return True
    return False


def _check_custom_pages(root, problems):
    """自定义页面弹窗（components/custom-page.md §1 的规则总表）。

    查的是「只能点 X 或取消关闭」这条在结构上的形态：遮罩上没有 action、
    弹窗里没有一个节点带 ESC/遮罩关闭的钩子——要关，只能落在页脚那两个按钮
    或头部的 X 上。默认态必须是关着的（`.show` 由运行期加）。
    """
    overlays = root.find_all(lambda n: has_class(n, 'd365-custom-page-overlay'))
    opened = set()
    for node in root.walk():
        opened |= _opens(node)
    for box in overlays:
        page_id = box.attrs.get('id') or '?'
        if 'show' in box.classes():
            problems.append('弹窗 %s 带着 .show 出现在产物里（初始态必须关闭）' % page_id)
        if page_id not in opened:
            problems.append('弹窗 %s 没有任何按钮能打开它（命令栏按钮要写 '
                            '"dialog": "%s"）' % (page_id, page_id))
        dialog = _one(box, 'd365-custom-page-dialog', '弹窗 %s' % page_id, problems, '卡片')
        if dialog is None:
            continue
        for cls, name in (('d365-custom-page-header', '头部'),
                          ('d365-custom-page-title', '标题'),
                          ('d365-custom-page-body', '内容区'),
                          ('d365-custom-page-footer', '页脚')):
            _one(dialog, cls, '弹窗 %s' % page_id, problems, name)
        close = _one(dialog, 'd365-custom-page-close', '弹窗 %s' % page_id, problems, '关闭按钮')
        if close is not None:
            if close.text_of().strip():
                problems.append('弹窗 %s 的关闭按钮带了文字（只允许图标）' % page_id)
            if not _closes(close):
                problems.append('弹窗 %s 的关闭按钮没法关闭弹窗（要么 '
                                'data-action="close-page"，要么 '
                                "onclick=\"closeCustomPage('%s')\"）" % (page_id, page_id))
        footer = dialog.find_all(lambda n: has_class(n, 'd365-custom-page-footer'))
        if footer:
            bts = [n for n in footer[0].walk() if n.tag == 'button']
            shape = [c for b in bts for c in b.classes()
                     if c in ('d365-custom-page-btn-secondary', 'd365-custom-page-btn-primary')]
            if shape != ['d365-custom-page-btn-secondary', 'd365-custom-page-btn-primary']:
                problems.append('弹窗 %s 的页脚按钮形状不对：%d 个、次序 %s'
                                '（必须「次按钮 → 主按钮」各一个）'
                                % (page_id, len(bts), '、'.join(shape) or '（无）'))
            for b in bts:
                if not _closes(b):
                    problems.append('弹窗 %s 的页脚按钮没法关闭弹窗（要么 '
                                    'data-action="close-page"，要么 '
                                    "onclick=\"closeCustomPage('%s')\"）" % (page_id, page_id))
        body = dialog.find_all(lambda n: has_class(n, 'd365-custom-page-body'))
        if body:
            standard = body[0].find_all(_is_body_component)
            if not standard:
                problems.append('弹窗 %s 的内容区里没有标准组件'
                                '（字段 .d365-field、设置卡片 .d365-setting-card、'
                                '快速视图窗体 .d365-quick-view-form，或样式库里的面板类族 '
                                '.d365-biz-* / .d365-webresource-*）'
                                % page_id)
            for card in body[0].find_all(lambda n: has_class(n, 'd365-setting-card')):
                boxes = [n for n in card.walk() if n.tag == 'input'
                         and n.attrs.get('type') == 'checkbox']
                if len(boxes) != 1:
                    problems.append('弹窗 %s 的设置卡片里有 %d 个复选框（应为 1 个）'
                                    % (page_id, len(boxes)))


# ------------------------------------------------------------------ 入口

# 断言分组：名字用于 --only 过滤（手写产物带着历史包袱时，只查关心的那一组）
GROUP_NAMES = ('structure', 'ids', 'cmdbar', 'inline-style', 'classes', 'text',
               'grids', 'fields', 'datepickers', 'links', 'bpf', 'dashboard',
               'custompage', 'ui-rules', 'raw-script', 'misc')

def validate(markup, entities, css_path, only=None):
    root, errors, unclosed = parse(markup)
    problems = list(errors)
    if unclosed:
        problems.append('未闭合的标签：%s' % '、'.join(unclosed))
    allowed = css_classes(css_path)
    groups = (
        ('structure', lambda: _check_structure(root, problems)),
        ('ids', lambda: _check_ids(root, problems)),
        ('cmdbar', lambda: _check_command_bars(root, problems)),
        ('inline-style', lambda: _check_inline_styles(root, problems)),
        ('classes', lambda: _check_classes(root, allowed, problems)),
        ('text', lambda: _check_text_hygiene(root, problems)),
        ('grids', lambda: _check_grids(root, entities, problems)),
        ('fields', lambda: _check_fields(root, entities, problems)),
        ('datepickers', lambda: _check_datepickers(root, problems)),
        ('links', lambda: _check_links(root, problems)),
        ('bpf', lambda: _check_bpf(root, problems)),
        ('dashboard', lambda: _check_dashboard(root, entities, problems)),
        ('custompage', lambda: _check_custom_pages(root, problems)),
        ('ui-rules', lambda: _check_ui_rules(root, problems)),
        ('raw-script', lambda: _check_raw_scripts(root, problems)),
        ('misc', lambda: _check_misc(root, problems)),
    )
    if only:
        unknown = [n for n in only if n not in GROUP_NAMES]
        if unknown:
            problems.append('未知的断言组 %s（可选：%s）'
                            % ('、'.join(unknown), '、'.join(GROUP_NAMES)))
    for name, run in groups:
        if only and name not in only:
            continue
        run()
    return problems


def main(argv):
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    args, only, config_arg = [], None, None
    rest = list(argv[1:])
    while rest:
        arg = rest.pop(0)
        if arg == '--only':
            only = [x.strip() for x in (rest.pop(0) if rest else '').split(',') if x.strip()]
        elif arg.startswith('--only='):
            only = [x.strip() for x in arg.split('=', 1)[1].split(',') if x.strip()]
        elif arg == '--config':
            config_arg = rest.pop(0) if rest else None
        elif arg.startswith('--config='):
            config_arg = arg.split('=', 1)[1]
        else:
            args.append(arg)
    if not args:
        print('用法：python -I -X utf8 validate.py <产物.html> [CSS 路径] [--config config.json] [--only 组名,组名]')
        print('断言组：%s' % '、'.join(GROUP_NAMES))
        return 2
    with io.open(args[0], encoding='utf-8') as fh:
        markup = fh.read()
    css = args[1] if len(args) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'assets', 'd365-fluent-ui-lite.css')
    entities = {}
    config_path = config_arg or (args[2] if len(args) > 2 else None)
    if config_path:
        import json
        import os as _os
        sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
        from build import resolve_field_table
        from render import model
        with io.open(config_path, encoding='utf-8') as fh:
            config = json.load(fh)
        entities = model.load_entities(resolve_field_table(config, config_path), config)
    problems = validate(markup, entities, css, only=only)
    if problems:
        print('✗ %d 项断言未通过：' % len(problems))
        for p in problems:
            print('  - %s' % p)
        return 1
    print('✓ 全部断言通过%s' % ('（只看 %s 组）' % '、'.join(only) if only else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
