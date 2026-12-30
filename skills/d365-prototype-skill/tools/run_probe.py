# -*- coding: utf-8 -*-
"""无头浏览器运行时探针（不改产物，只在副本上做断言）。

用法：
    python -I -X utf8 tools/run_probe.py <产物.html> <探针.js> [--wait 6000] [--viewport 1440x900]

做法（沿用既有约定，逐条都是踩过的坑）：

  1. **复制到纯 ASCII 路径再跑**——产物路径里的中文会让 msedge 的命令行
     参数解析出岔子（也可能被当成 URL 的一部分）。
  2. **每次换一个 --user-data-dir**——同一 profile 复用会让 headless
     直接连到上一个实例，得到空的 dump。
  3. 探针脚本第一行必须是 `window.alert = function(){};`——原型的按钮
     多数是 alert，无头模式下 alert 会**永久阻塞**，虚拟时间也救不回来。
  4. 用 --virtual-time-budget 跑虚拟时间，setTimeout 会被快进，
     所以探针里可以放心用 setTimeout 等 DOMContentLoaded 之后。
  5. **样式表按 <link href> 一起搬**（同级找不到就退到包内 assets/）——
     早先只认同级目录的同名文件，模板因此一直在无样式环境下跑，
     对勾显隐/蓝链颜色这类样式断言测不到东西还不报错。

探针把结果打成 `PROBE::<名字>=...` 一行一条，本脚本只负责跑与过滤。
"""

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

EDGE_CANDIDATES = (
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    'msedge',
)


def find_edge():
    for path in EDGE_CANDIDATES:
        if os.path.sep not in path or os.path.isfile(path):
            return path
    return None


def collect_css(html_path, markup, work):
    """把产物引用的样式表一起搬进工作目录，返回（复制成功, 没找到）。

    早先只搬「产物同级目录里的 d365-fluent-ui-lite.css」——模板放在 examples/
    而样式库在 assets/，于是模板在**完全没有样式**的情况下跑了好几轮断言：
    对勾显隐、蓝链颜色、对齐这类样式断言全部失真（不是失败，是根本测不到）。
    现在按 <link href> 解析，同级找不到就退到包内的 assets/。找不到时**大声说**，
    因为「静悄悄没样式」正是这个坑能藏这么久的唯一原因。
    """
    pkg = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html_dir = os.path.dirname(os.path.abspath(html_path))
    copied, missing = [], []
    for href in re.findall(r'<link[^>]+href=["\']([^"\']+\.css)["\']', markup, re.I):
        if re.match(r'^[a-z]+://', href, re.I) or href.startswith('//'):
            continue
        rel = href.replace('/', os.sep)
        base = os.path.basename(href)
        for src in (os.path.join(html_dir, rel),
                    os.path.join(html_dir, base),
                    os.path.join(pkg, 'assets', base)):
            if os.path.isfile(src):
                dst = os.path.join(work, rel)
                folder = os.path.dirname(dst)
                if folder and not os.path.isdir(folder):
                    os.makedirs(folder)
                shutil.copyfile(src, dst)
                copied.append('%s ← %s' % (href, src))
                break
        else:
            missing.append(href)
    return copied, missing


def main(argv):
    if len(argv) < 3:
        print(__doc__.strip().splitlines()[3].strip())
        return 2
    html_path, probe_path = argv[1], argv[2]
    wait, viewport = '6000', '1440x900'
    if '--wait' in argv:
        wait = argv[argv.index('--wait') + 1]
    if '--viewport' in argv:
        viewport = argv[argv.index('--viewport') + 1]

    edge = find_edge()
    if edge is None:
        print('✗ 找不到 Microsoft Edge；请用 --browser 指定的路径，'
              '或改为人工打开产物核对。')
        return 2

    work = tempfile.mkdtemp(prefix='d365probe-')
    prod = os.path.join(work, 'probe.html')
    with io.open(html_path, encoding='utf-8') as fh:
        markup = fh.read()
    with io.open(probe_path, encoding='utf-8') as fh:
        probe = fh.read()

    marker = '</body>'
    if marker not in markup:
        print('✗ 产物里没有 </body>，无法注入探针')
        return 2
    with io.open(prod, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(markup.replace(marker, '<script>\n%s\n</script>\n%s' % (probe, marker), 1))

    copied, missing = collect_css(html_path, markup, work)
    for line in copied:
        print('· 样式表 %s' % line)
    if missing:
        print('✗ 这些样式表没找到：%s —— 样式相关的断言全部失真，先补上再跑'
              % '、'.join(missing))
        return 2
    if not copied:
        print('· 产物没有引用样式表（样式相关断言无从谈起）')

    # 视口要给足：默认 800×600 下三列仪表板会挤成一列宽的、漏斗条被压到
    # min-width，量出来的「占比」与业务方在 1440 宽屏上看到的不是同一回事。
    cmd = [edge, '--headless=new', '--disable-gpu', '--no-first-run',
           '--window-size=' + viewport.replace('x', ','),
           '--user-data-dir=' + os.path.join(work, 'profile'),
           '--virtual-time-budget=' + wait, '--dump-dom',
           'file:///' + prod.replace('\\', '/')]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    dom = proc.stdout.decode('utf-8', 'replace')

    # 只认「PROBE::名字=…」形状：--dump-dom 会把探针脚本源码本身也 dump 出来，
    # 里面的字符串字面量 PROBE::' + name + ' 必须被排除在外。
    lines = re.findall(r'PROBE::([A-Za-z0-9_-]+=[^\n<\'|]*)', dom)
    if not lines:
        print('✗ 探针没有输出（页面脚本可能抛错，或探针没被执行）')
        print('  stderr 尾部：%s' % proc.stderr.decode('utf-8', 'replace')[-400:])
        print('  工作目录：%s' % work)
        return 1
    bad = 0
    for line in lines:
        if 'FAIL' in line:
            bad += 1
            print('✗ %s' % line)
        else:
            print('✓ %s' % line)
    print('%s %d/%d 项运行时断言通过（工作目录 %s）'
          % ('✗' if bad else '✓', len(lines) - bad, len(lines), work))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
