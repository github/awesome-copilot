# -*- coding: utf-8 -*-
"""CLI 门面：字段表.xlsx + 布局配置 JSON → 渲染 → 校验 → 落盘。

一条命令替代「读规范 + 抄样板 + 逐条自检」：

    python -I -X utf8 build.py 项目配置.json

产物永远是两个文件（同级、file:// 双击即开）：
    输出目录/<app.file>          静态 HTML，头部带 config-hash
    输出目录/d365-fluent-ui-lite.css

**校验不过就不出文件。** 这是本工具最重要的行为：产物存在 ⇒ 全部断言通过。

    --check     只比对（不写盘）：重新渲染一遍与磁盘产物的规范化 DOM 逐节点比，
                非空即失败——用来抓「手改回流」。也可当作 CI 的漂移哨兵。
    --no-validate  只渲染不校验，仅在调试渲染器本身时使用。
"""

import io
import json
import os
import re
import shutil
import sys
import hashlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from render import dashboard as dashboard_mod                      # noqa: E402
from render import model, page as page_mod, view as view_mod      # noqa: E402
from render.model import SpecError                                 # noqa: E402
import validate as validate_mod                                    # noqa: E402

SPEC_DIR = os.path.dirname(os.path.abspath(__file__))
CSS_NAME = 'd365-fluent-ui-lite.css'
DEFAULT_CONFIG = '项目配置.json'
DEFAULT_OUTPUT = 'prototype.html'
DEFAULT_FIELD_TABLE = '实体字段表.xlsx'
RENDER_VERSION = 'm2'

HASH_RE = re.compile(r'config-hash=([0-9a-f]+)')


def read_text(path):
    with io.open(path, encoding='utf-8') as fh:
        return fh.read()


def write_text(path, text):
    """统一 LF 与 UTF-8（无 BOM）：产物要能进 git、能逐行 diff。"""
    with io.open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


# ------------------------------------------------------------------ 载入

def load_config(path):
    if not os.path.isfile(path):
        raise SpecError('配置文件不存在：%s' % path)
    text = read_text(path)
    try:
        config = json.loads(text)
    except ValueError as exc:
        raise SpecError(
            '配置 JSON 语法错误：%s\n  %s\n'
            '  JSON 不许有注释、不许有多余逗号、字符串必须用双引号。'
            % (path, exc))
    if not isinstance(config, dict):
        raise SpecError('%s 的顶层必须是一个对象' % path)
    if not (config.get('entities') or {}):
        raise SpecError('%s 里没有 entities；一个原型至少要声明一个实体' % path)
    return config


def resolve_field_table(config, config_path):
    """字段表路径：配置里的 `fields` 优先，其次配置文件同级目录，再其次 assets/。"""
    name = config.get('fields') or DEFAULT_FIELD_TABLE
    candidates = [os.path.join(os.path.dirname(os.path.abspath(config_path)), name),
                  os.path.join(SPEC_DIR, 'assets', name)]
    for cand in candidates:
        if os.path.isfile(cand):
            return cand
    raise SpecError(
        '找不到字段表 %r。找过：\n  %s\n'
        '  字段表是权威源，渲染器不会凭空造字段。'
        '把项目的字段表放到配置同目录，或用配置顶层的 "fields" 指到别处。'
        % (name, '\n  '.join(candidates)))


def config_hash(config):
    """Marker 用的指纹：只随配置内容变，与文件路径、时间无关。"""
    payload = json.dumps({k: v for k, v in config.items() if not k.startswith('_')},
                         sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha1(('%s|%s' % (RENDER_VERSION, payload)).encode('utf-8')).hexdigest()[:12]


# ------------------------------------------------------------------ 构建

def build(config, config_path):
    """渲染一份完整产物。返回 {'html', 'hash', 'entities', 'counts'}。"""
    field_xlsx = resolve_field_table(config, config_path)
    entities = model.load_entities(field_xlsx, config)
    ctx = view_mod.Ctx(config, entities)

    views, nav = view_mod.build_views(ctx)

    extras, extra_nav = [], {}
    for spec in (config.get('dashboards') or []):
        for key in ('id', 'cards'):
            if not spec.get(key):
                raise SpecError('dashboards 的每一项都要有 id 与 cards：%r' % spec)
        extras.append(view_mod.raw_view(spec['id'], dashboard_mod.dashboard(spec, ctx)))
        extra_nav[spec['id']] = {
            'view': spec['id'],
            'label': spec.get('label') or spec['id'],
            'icon': spec.get('icon', 'dashboard'),
        }
    for spec in (config.get('rawViews') or []):
        for key in ('id', 'html'):
            if not spec.get(key):
                raise SpecError('rawViews 的每一项都要有 id 与 html：%r' % spec)
        extras.append(view_mod.raw_view(spec['id'], spec['html']))
        extra_nav[spec['id']] = {
            'view': spec['id'],
            'label': spec.get('label') or spec['id'],
            'icon': spec.get('icon', 'table_grid'),
        }

    for warning in ctx.warnings:
        print('  · %s' % warning)

    digest = config_hash(config)
    html = page_mod.page(config, nav, views, read_text(os.path.join(SPEC_DIR, 'render', 'runtime.js')),
                         digest, extras=extras, extra_views=extra_nav)
    return {'html': html, 'hash': digest, 'entities': entities,
            'counts': {'views': len(views) + len(extras), 'entities': len(entities)}}


# ------------------------------------------------------------------ 漂移比对

def _first_class(attrs):
    for key, value in attrs:
        if key == 'class':
            return value.split()[0] if value.split() else ''
    return ''


def _path(chain):
    """(标签, class, 序号) 链 → 'div.d365-main-container > span.d365-grid-status-bar'。

    报差异时用，所以要能直接拿去 grep：带首类名比带序号有用得多；
    没有类名的元素退化成 '标签[序号]'。
    """
    parts = []
    for tag, cls, idx in chain:
        if tag.startswith('#') or tag in ('html', 'head', 'body'):
            continue
        if cls:
            parts.append('%s.%s' % (tag, cls))
        elif idx:
            parts.append('%s[%d]' % (tag, idx))
        else:
            parts.append(tag)
    return ' > '.join(parts)


def diff_signatures(a, b, chain=(), out=None, limit=6):
    """逐节点比较两棵规范化树，返回人类可读的差异列表（最多 limit 条）。"""
    if out is None:
        out = []
    if len(out) >= limit:
        return out
    tag_a, attrs_a, text_a, kids_a = a
    tag_b, attrs_b, text_b, kids_b = b
    at = _path(chain + ((tag_a, _first_class(attrs_a), 0),))
    if tag_a != tag_b:
        out.append('%s：标签 %s → %s' % (at, tag_a, tag_b))
        return out
    if attrs_a != attrs_b:
        ka = dict(attrs_a)
        kb = dict(attrs_b)
        for key in sorted(set(ka) | set(kb)):
            if ka.get(key) != kb.get(key):
                out.append('%s：属性 %s  %r → %r' % (at, key, ka.get(key), kb.get(key)))
    if text_a != text_b:
        out.append('%s：文本 %r → %r' % (at, text_a[:60], text_b[:60]))
    if len(kids_a) != len(kids_b):
        out.append('%s：子节点 %d 个 → %d 个' % (at, len(kids_a), len(kids_b)))
    for i in range(min(len(kids_a), len(kids_b))):
        kid = kids_a[i]
        diff_signatures(kid, kids_b[i],
                        chain + ((kid[0], _first_class(kid[1]), i + 1),), out, limit)
        if len(out) >= limit:
            break
    return out


def check_against_disk(built, out_path):
    """重新渲染一遍，与磁盘产物做规范化 DOM 比对（风险 1：手改回流）。"""
    problems = []
    if not os.path.isfile(out_path):
        return ['产物不存在：%s（先跑一次构建，不带 --check）' % out_path]
    on_disk = read_text(out_path)
    marker = HASH_RE.search(on_disk)
    if marker is None:
        problems.append('%s 里没有 config-hash 标记：它不是渲染器产物，或标记被删了'
                        % os.path.basename(out_path))
    elif marker.group(1) != built['hash']:
        problems.append('config-hash 对不上（磁盘 %s / 当前配置 %s）：'
                        '配置改了但产物没重建' % (marker.group(1), built['hash']))
    diffs = diff_signatures(validate_mod.tree_of(on_disk),
                            validate_mod.tree_of(built['html']))
    for d in diffs:
        problems.append('产物与配置渲染结果不一致 → %s' % d)
    if diffs:
        problems.append('磁盘产物被手改过（或渲染器变了）；'
                        '手改会在下一次构建时被覆盖——要表达渲染器做不到的东西，'
                        '请用配置里的 raw 逃生舱。')
    return problems


# ------------------------------------------------------------------ main

def _usage():
    print('用法：python -I -X utf8 build.py [项目配置.json] [-o 输出目录] '
          '[--check] [--no-validate]')


def main(argv):
    args, out_dir, check, do_validate = [], None, False, True
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ('-o', '--out'):
            i += 1
            if i >= len(argv):
                _usage()
                return 2
            out_dir = argv[i]
        elif a == '--check':
            check = True
        elif a == '--no-validate':
            do_validate = False
        elif a in ('-h', '--help'):
            _usage()
            return 0
        elif a.startswith('-'):
            print('未知参数：%s' % a)
            _usage()
            return 2
        else:
            args.append(a)
        i += 1

    config_path = os.path.abspath(args[0] if args else DEFAULT_CONFIG)
    app_dir = os.path.dirname(config_path)
    try:
        config = load_config(config_path)
    except SpecError as exc:
        print('✗ %s' % exc)
        return 2

    out_dir = os.path.abspath(out_dir or os.path.join(app_dir, 'out'))
    out_html = os.path.join(out_dir, config.get('app', {}).get('file') or DEFAULT_OUTPUT)

    try:
        built = build(config, config_path)
    except SpecError as exc:
        print('✗ 配置与字段表打架：\n  %s' % exc)
        return 1
    except KeyError as exc:
        # 渲染器抛的 KeyError 消息本身就是给模型看的（含可用取值清单）
        print('✗ %s' % (exc.args[0] if exc.args else exc))
        return 1

    if check:
        problems = check_against_disk(built, out_html)
        for p in problems:
            print('✗ %s' % p)
        if problems:
            return 1
        print('✓ 产物与配置一致（%s），没有手改痕迹' % os.path.relpath(out_html, app_dir))
        return 0

    if do_validate:
        problems = validate_mod.validate(built['html'],
                                         built['entities'],
                                         os.path.join(SPEC_DIR, 'assets', CSS_NAME))
        if problems:
            print('✗ %d 项断言未通过，产物未写出：' % len(problems))
            for p in problems:
                print('  - %s' % p)
            print('  断言不过就不出文件——修配置（或渲染器），不要绕过去。')
            return 1

    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    write_text(out_html, built['html'])
    css_src = os.path.join(SPEC_DIR, 'assets', CSS_NAME)
    css_dst = os.path.join(out_dir, CSS_NAME)
    if not os.path.isfile(css_dst) or read_text(css_dst) != read_text(css_src):
        shutil.copyfile(css_src, css_dst)

    lines = built['html'].count('\n') + 1
    print('✓ %s' % os.path.relpath(out_html, app_dir))
    print('  %d 个实体 / %d 个视图 / %d 行 / %.1f KB / CSS 同级'
          % (built['counts']['entities'], built['counts']['views'],
             lines, len(built['html'].encode('utf-8')) / 1024.0))
    print('  config-hash=%s；断言%s'
          % (built['hash'], '全部通过' if do_validate else '已跳过（--no-validate）'))
    print('  提示：把产物拖进浏览器看效果；改动请改配置，改完再跑一次本命令。')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
