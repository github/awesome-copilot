# -*- coding: utf-8 -*-
"""全部 Fluent UI 风格单色线条 Inline SVG 的**唯一**来源（红线④：禁用 Emoji）。

模板里同一个图标平均复制 5 次（422 处 / 82 个唯一），逐个手抄正是「结构不变量
靠示例传递」的漂移温床。这里集中一份，渲染器只按语义名取。

ICONS[name] = (viewBox, inner, 附加类名)

第三个元**只能是类名，不是 style**：渲染器产物里不允许出现行内样式
（校验器只放行 `th[width]` 与 `td[text-align]`）。图标若要改颜色/尺寸，
在 CSS 里写一条 `父选择器 .d365-icon` 规则，从这里带上类名即可。
"""

ICONS = {
    # ---- 折角指示器（红线⑥：细线折角，禁用粗实心三角）----
    'caret8':      ('0 0 8 4', '<polyline points="0 0 4 4 8 0"></polyline>', ''),
    'caret12_down': ('0 0 12 6', '<polyline points="0 0 6 6 12 0"></polyline>', ''),
    'caret12_up':  ('0 0 12 6', '<polyline points="0 6 6 0 12 6"></polyline>', ''),
    'caret16':     ('0 0 16 8', '<polyline points="0 0 8 8 16 0"></polyline>', ''),
    'chevron_down': ('0 0 24 24', '<polyline points="4 8.5 12 16.5 20 8.5"></polyline>', ''),

    # ---- 勾选 / 状态 ----
    'check16':     ('0 0 16 16', '<polyline points="13.5 4.5 6 12 2.5 8.5"></polyline>', ''),
    'check24':     ('0 0 24 24', '<polyline points="20 6 9 17 4 12"></polyline>', ''),
    'check_circle': ('0 0 24 24', '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline>', ''),
    'ban':         ('0 0 24 24', '<circle cx="12" cy="12" r="10"></circle><line x1="4.93" y1="4.93" x2="19.07" y2="19.07"></line>', ''),
    'close_circle': ('0 0 24 24', '<circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line>', ''),

    # ---- 关闭（小）----
    'close8':      ('0 0 12 12', '<line x1="1" y1="1" x2="11" y2="11"></line><line x1="11" y1="1" x2="1" y2="11"></line>', ''),
    'close12':     ('0 0 12 12', '<line x1="1" y1="1" x2="11" y2="11"></line><line x1="11" y1="1" x2="1" y2="11"></line>', ''),
    'close24':     ('0 0 24 24', '<line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line>', ''),

    # ---- 命令栏标准按钮 ----
    'back':        ('0 0 24 24', '<line x1="19" y1="12" x2="5" y2="12"></line><polyline points="12 19 5 12 12 5"></polyline>', ''),
    'save':        ('0 0 24 24', '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"></path><polyline points="17 21 17 13 7 13 7 21"></polyline><polyline points="7 3 7 8 15 8"></polyline>', ''),
    'save_close':  ('0 0 24 24', '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"></path><polyline points="17 21 17 13 7 13 7 21"></polyline><polyline points="7 3 7 8 15 8"></polyline><path d="M9 21v-8h6v8"></path><line x1="15" y1="9" x2="9" y2="15"></line><line x1="15" y1="15" x2="9" y2="9"></line>', ''),
    'plus':        ('0 0 24 24', '<line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line>', ''),
    'trash':       ('0 0 24 24', '<polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>', ''),
    'refresh':     ('0 0 24 24', '<polyline points="23 4 23 10 17 10"></polyline><polyline points="1 20 1 14 7 14"></polyline><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path>', ''),
    'assign':      ('0 0 24 24', '<path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="8.5" cy="7" r="4"></circle><polyline points="18 10 21 13 18 16"></polyline><line x1="12" y1="13" x2="21" y2="13"></line>', ''),
    'word':        ('0 0 24 24', '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path><line x1="8" y1="7" x2="16" y2="7"></line><line x1="8" y1="11" x2="16" y2="11"></line><line x1="8" y1="15" x2="12" y2="15"></line>', ''),

    # ---- 列表命令栏 ----
    'download':    ('0 0 24 24', '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line>', ''),
    'upload':      ('0 0 24 24', '<path d="M21 15v4a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2v-4"></path><polyline points="17 8 12 3 7 8"></polyline><line x1="12" y1="3" x2="12" y2="15"></line>', ''),
    'columns':     ('0 0 24 24', '<rect x="3" y="3" width="18" height="18" rx="2"></rect><line x1="9" y1="3" x2="9" y2="21"></line><line x1="15" y1="3" x2="15" y2="21"></line>', ''),
    'table_grid':  ('0 0 24 24', '<rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><line x1="3" y1="9" x2="21" y2="9"></line><line x1="9" y1="21" x2="9" y2="9"></line>', ''),
    'sort':        ('0 0 24 24', '<polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"></polygon>', ''),
    'grid_search': ('0 0 24 24', '<rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><line x1="3" y1="9" x2="21" y2="9"></line><line x1="9" y1="21" x2="9" y2="9"></line><circle cx="16" cy="16" r="3"></circle><line x1="18" y1="18" x2="21" y2="21"></line>', ''),

    # ---- 字段控件 ----
    'lock':        ('0 0 24 24', '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path>', ''),
    'search':      ('0 0 24 24', '<circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line>', ''),
    'folder':      ('0 0 24 24', '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path>', ''),
    'calendar':    ('0 0 24 24', '<rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line>', ''),
    'paperclip':   ('0 0 24 24', '<path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"></path>', ''),

    # ---- 头部区 ----
    'bell':        ('0 0 24 24', '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9M13.73 21a2 2 0 0 1-3.46 0"></path>', ''),
    'gear':        ('0 0 24 24', '<circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path>', ''),
    'question':    ('0 0 24 24', '<path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"></path><line x1="12" y1="17" x2="12.01" y2="17"></line>', ''),
    'menu':        ('0 0 24 24', '<line x1="3" y1="12" x2="21" y2="12"></line><line x1="3" y1="6" x2="21" y2="6"></line><line x1="3" y1="18" x2="21" y2="18"></line>', ''),
    'home':        ('0 0 24 24', '<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path><polyline points="9 22 9 12 15 12 15 22"></polyline>', ''),
    'clock':       ('0 0 24 24', '<circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline>', ''),
    'dashboard':   ('0 0 24 24', '<rect x="3" y="3" width="7" height="9"></rect><rect x="14" y="3" width="7" height="5"></rect><rect x="14" y="12" width="7" height="9"></rect><rect x="3" y="16" width="7" height="5"></rect>', ''),

    # ---- 实体 / 业务图标 ----
    'users':       ('0 0 24 24', '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path>', ''),
    'user':        ('0 0 24 24', '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle>', ''),
    'briefcase':   ('0 0 24 24', '<rect x="2" y="7" width="20" height="14" rx="2" ry="2"></rect><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"></path>', ''),
    'building':    ('0 0 24 24', '<rect x="4" y="2" width="16" height="20" rx="2" ry="2"></rect><line x1="9" y1="22" x2="9" y2="16"></line><line x1="15" y1="22" x2="15" y2="16"></line><line x1="9" y1="16" x2="15" y2="16"></line><path d="M8 6h2v2H8V6zm0 4h2v2H8v-2zm8-4h-2v2h2V6zm-2 4h2v2h-2v-2z"></path>', ''),
    'location':    ('0 0 24 24', '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path><circle cx="12" cy="10" r="3"></circle>', ''),
    'globe':       ('0 0 24 24', '<circle cx="12" cy="12" r="10"></circle><path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"></path>', ''),
    'shield':      ('0 0 24 24', '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path>', ''),
    'box':         ('0 0 24 24', '<path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"></path>', ''),
    'currency':    ('0 0 24 24', '<line x1="12" y1="1" x2="12" y2="23"></line><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"></path>', ''),
    'award':       ('0 0 24 24', '<path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"></path><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"></path><path d="M4 22h16"></path><path d="M10 14.66V17c0 .55.45 1 1 1h2c.55 0 1-.45 1-1v-2.34"></path><path d="M12 2a7 7 0 0 0-7 7c0 2.58 1.37 4.83 3.42 6.08a7 7 0 0 0 7.16 0A7.78 7.78 0 0 0 19 9a7 7 0 0 0-7-7z"></path>', ''),
    'trophy':      ('0 0 24 24', '<path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"></path><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"></path><path d="M4 22h16"></path><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"></path><path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"></path><path d="M18 2H6v7a6 6 0 0 0 12 0V2z"></path>', ''),

    # ---- 时间线 ----
    'phone':       ('0 0 24 24', '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"></path>', ''),
    'mail':        ('0 0 24 24', '<path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"></path><polyline points="22,6 12,13 2,6"></polyline>', ''),
    'doc_check':   ('0 0 24 24', '<path d="M9 11l3 3L22 4"></path><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"></path>', ''),
    'file_text':   ('0 0 24 24', '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline>', ''),
    'file_lines':  ('0 0 24 24', '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line>', ''),
    'send':        ('0 0 24 24', '<polyline points="22 2 11 13"></polyline><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>', ''),

    # ---- 警告 ----
    'warning':     ('0 0 24 24', '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line>', ''),
}


def ICON(name, cls='', **attrs):
    """按语义名取一个 Inline SVG。

    cls  追加的类名（不含 d365-icon），外观一律交给 CSS。
    本函数**不产出 style 属性**——标题里的所有图标都只有 class，没有外观。
    """
    try:
        viewbox, inner, own_class = ICONS[name]
    except KeyError:
        raise KeyError('未登记的图标名 %r；icons.py 里现有：%s'
                       % (name, '、'.join(sorted(ICONS))))
    css = ' '.join(x for x in ('d365-icon', own_class, cls) if x)
    parts = ['<svg class="%s"' % css, ' viewBox="%s"' % viewbox]
    for k, v in sorted(attrs.items()):
        parts.append(' %s="%s"' % (k.replace('_', '-'), v))
    return ''.join(parts) + '>' + inner + '</svg>'
