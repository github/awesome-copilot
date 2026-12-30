# -*- coding: utf-8 -*-
"""时间线（活动时间线）——只画在「活动关联实体」上。

规范要点（本模块内建）：
  - 自身即 Section 的内容，卡片外观与标题由 `.d365-section` 承担，不渲染 `.d365-timeline-header`；
  - 时间线内部**不写任何 id**：交互由 runtime 按 `closest('.d365-timeline')` 定位所属窗体；
  - 输入区每处必备且结构完全一致——它是「这个实体有活动关联」的可见证据；
  - 编辑器默认收起，由类名 `.show` 控制（`.d365-timeline-editor:not(.show)` 在 CSS 里定死）；
  - 隐藏的 file input 一律用 `.d365-hidden`，不写行内样式。

「准入」由 form.py 判定：`entity.activities` 为假时调用本模块直接抛错。
"""

from .controls import esc
from .icons import ICON


def _item(title, date, desc, icon='file_text'):
    return ('<div class="d365-timeline-item">%s'
            '<div class="d365-timeline-content">'
            '<div class="d365-timeline-meta">'
            '<span class="d365-timeline-title">%s</span>'
            '<span class="d365-timeline-date">%s</span></div>'
            '<div class="d365-timeline-desc">%s</div>'
            '</div></div>'
            % (ICON(icon, cls='d365-timeline-icon'), esc(title), esc(date), esc(desc)))


# 运行时「保存」时克隆此骨架填入文字。**图标仍然只由渲染器产出**——
# 运行期一个新图标都不会生成（这是核心不变量的边界：只写文本，不造结构）。
_ITEM_TEMPLATE = _item('', '', '')


def timeline(items, title='时间线'):
    """items = [{'icon', 'title', 'date', 'desc'}, ...]，缺省图标为备注（file_text）。"""
    rows = [_item(it['title'], it.get('date', ''), it.get('desc', ''),
                  it.get('icon', 'file_text')) for it in items]

    return (
        '<div class="d365-section"><div class="d365-section-title">%s</div>'
        '<div class="d365-timeline">'
        '<div class="d365-timeline-input-area">'
        '<div class="d365-timeline-input-box" data-action="timeline-expand">'
        '<input type="text" placeholder="输入内容以添加到时间线..." readonly>'
        '<button class="d365-timeline-attach-btn" title="上传附件" data-action="timeline-attach">%s</button>'
        '<input type="file" class="d365-hidden">'
        '</div>'
        '<div class="d365-timeline-editor">'
        '<textarea placeholder="输入内容..." rows="3"></textarea>'
        '<div class="d365-timeline-editor-actions">'
        '<button class="d365-timeline-btn-save" data-action="timeline-save">保存</button>'
        '<button class="d365-timeline-btn-cancel" data-action="timeline-cancel">取消</button>'
        '</div></div></div>'
        '<div class="d365-timeline-list">%s</div>'
        '<template class="d365-tpl-timeline-item">%s</template>'
        '</div></div>'
        % (esc(title), ICON('paperclip'), ''.join(rows), _ITEM_TEMPLATE))
