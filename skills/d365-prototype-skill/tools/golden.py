# -*- coding: utf-8 -*-
"""黄金样本回归：渲染器一改，产物 DOM 是否变了一测便知。

用法（字段表要在配置同目录或 assets/）：

    python -I -X utf8 tools/golden.py examples/客户关系/项目配置.json
    python -I -X utf8 tools/golden.py examples/客户关系/项目配置.json --update

基线是两份文件，都放在配置同目录：
    golden.html   上一次人工确认过的**完整产物**（可直接双击打开比对外观）
    golden.json   元数据：配置指纹 / 字段表指纹 / DOM 指纹

比对方式与 `build --check` 同源：规范化 DOM（缩进、换行、属性顺序、class 顺序
都被规范化吃掉）逐节点比，报出第一条差异的节点路径。

为什么要有它：渲染器是「一次写对、到处复制」的东西，它错了没人会怀疑它
（风险 2：把偏差固化成权威）。基线是唯一能拦住「渲染器悄悄变了」的机制；
`golden.html` 也可以直接看，所以「人工 review 一次」这件事是真正发生的。
"""

import hashlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import build as build_mod              # noqa: E402
import validate as validate_mod        # noqa: E402


def sha1_text(text):
    return hashlib.sha1(text.encode('utf-8')).hexdigest()


def file_sha1(path):
    with open(path, 'rb') as fh:
        return hashlib.sha1(fh.read()).hexdigest()[:12]


def paths_for(config_path):
    base = os.path.dirname(os.path.abspath(config_path))
    return (os.path.join(base, 'golden.html'), os.path.join(base, 'golden.json'))


def build_and_fingerprint(config, config_path):
    built = build_mod.build(config, config_path)
    table = build_mod.resolve_field_table(config, config_path)
    meta = {
        'config_hash': built['hash'],
        'field_table': os.path.basename(table),
        'field_table_sha1': file_sha1(table),
        'dom_sha1': sha1_text(validate_mod.signature(built['html'])),
        'views': built['counts']['views'],
        'entities': built['counts']['entities'],
    }
    return built, meta


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip().splitlines()[3].strip())
        return 2
    config_path = os.path.abspath(argv[1])
    update = '--update' in argv
    golden_html, golden_json = paths_for(config_path)

    try:
        built, meta = build_and_fingerprint(build_mod.load_config(config_path), config_path)
    except Exception as exc:                                  # noqa: BLE001
        print('✗ 构建失败：%s' % exc)
        return 1

    if not os.path.isfile(golden_html) or update:
        build_mod.write_text(golden_html, built['html'])
        with io.open(golden_json, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(json.dumps(meta, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
        print('%s 黄金样本：dom=%s config=%s（%d 个实体 / %d 个视图，%d 行）'
              % ('已更新' if update else '已生成', meta['dom_sha1'][:12],
                 meta['config_hash'], meta['entities'], meta['views'],
                 built['html'].count('\n') + 1))
        print('  请打开 %s 人工确认一遍——它是基准，基准错了后面全错。'
              % os.path.relpath(golden_html))
        return 0

    with io.open(golden_json, encoding='utf-8') as fh:
        golden = json.load(fh)

    if golden.get('field_table_sha1') != meta['field_table_sha1']:
        print('✗ 字段表换了（基线 %s / 现在 %s）：这不叫渲染器回归。'
              '请用同一份字段表回归；字段表确实要变就 --update 重建基线。'
              % (golden.get('field_table_sha1'), meta['field_table_sha1']))
        return 1

    if golden.get('dom_sha1') == meta['dom_sha1']:
        print('✓ 与黄金样本一致（dom=%s，%d 个实体 / %d 个视图）'
              % (meta['dom_sha1'][:12], meta['entities'], meta['views']))
        return 0

    print('✗ 产物 DOM 与黄金样本不一致（基线 %s / 现在 %s）：'
          % (golden.get('dom_sha1')[:12], meta['dom_sha1'][:12]))
    if golden.get('config_hash') != meta['config_hash']:
        print('  · 配置本身变了（config-hash %s → %s）'
              % (golden.get('config_hash'), meta['config_hash']))
    with io.open(golden_html, encoding='utf-8') as fh:
        before = fh.read()
    diffs = build_mod.diff_signatures(validate_mod.tree_of(before),
                                      validate_mod.tree_of(built['html']))
    for line in diffs:
        print('  · %s' % line)
    print('  确认改动是有意的再 --update（并重新人工确认 golden.html）；'
          '否则这是渲染器回归。')
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
