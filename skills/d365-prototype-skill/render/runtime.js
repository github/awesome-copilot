/* =============================================================================
   D365 原型运行时（固定资产，不逐项目生成；构建时原样内联进产物）
   -----------------------------------------------------------------------------
   核心不变量：**构建期只产生结构，运行期只产生交互。**
   因此本文件里没有任何一处拼 HTML 字符串（除了写入文字），具体来说：

     · 列表行 → 表单的回填：行的整条记录 / 关联记录由构建期格式化成显示文本
       挂在 `<tr>` 的 data-record / data-refs 上（见 render/rowdata.py），
       运行期只把这些字符串写成 value / textContent，不查询、不推算、不造数据
     · 日历：42 个格子、星期标题、翻月箭头全部是构建期产出的空骨架，
       运行期只填数字与类名
     · 时间线条目、多选标签：克隆产物里已有的 <template> 骨架再填文字，
       连图标都不在运行期生成
     · 选项集 / 查找 / 多选 / 日期弹层：只切 .show 类
     · BPF：对勾对每个阶段常驻、页脚三个按钮也常驻，谁露脸交给类名与 CSS；
       进阶只换类名，不回填字段（只读态是构建期按初始阶段派生的）

   唯一的例外是与实体数据无关的固定控件层（日期弹层、查找明细展开层），
   它们本来就不含实体内容；即便在这里，结构也仍然来自构建期。

   file:// 下直接 <script> 内联执行（不用 ES modules、不用 fetch）。
   ========================================================================== */
(function () {
  'use strict';

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(sel));
  }
  function up(el, sel) { return el && el.closest ? el.closest(sel) : null; }
  function text(el) { return el ? (el.textContent || '').replace(/\s+/g, ' ').trim() : ''; }
  /* 输入类元素必须读 .value：<textarea> 的 textContent 是「默认值」，
     用户敲进去的字只体现在 .value 上（此处踩过坑：时间线保存永远读到空串）。 */
  function valueOf(el) {
    if (!el) { return ''; }
    var raw = (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') ? el.value : el.textContent;
    return (raw || '').replace(/\s+/g, ' ').trim();
  }
  function hasClass(el, cls) { return !!el && el.classList.contains(cls); }

  /* --------------------------------------------------------------- 视图切换 */

  var history = [];                       // 返回按钮的导航栈

  function activeView() { return $('.d365-view-content.active'); }

  function showView(id, remember) {
    var target = document.getElementById(id);
    if (!target) { return false; }
    var from = activeView();
    if (from && remember !== false && from.id !== id) { history.push(from.id); }
    $$('.d365-view-content').forEach(function (v) {
      v.classList.toggle('active', v === target);
    });
    $$('.d365-sitemap-item').forEach(function (i) {
      i.classList.toggle('active', i.getAttribute('data-view') === id);
    });
    return true;
  }

  function goBack(fallbackId) {
    var id = history.pop() || fallbackId;
    if (id) { showView(id, false); }
  }

  /* ------------------------------------------------------------- 各种弹层 */

  var DROPDOWN_ZONES = '.d365-control-optionset, .d365-control-lookup, '
    + '.d365-control-multiselect, .d365-control-datepicker, '
    + '.d365-related-dropdown, .d365-tab-related, .d365-area-wrapper, '
    + '.d365-bpf-stage';

  function closeAllDropdowns(except) {
    $$('.d365-optionset-dropdown.show, .d365-multiselect-dropdown.show, '
      + '.d365-lookup-dropdown.show, .d365-datepicker-dropdown.show, '
      + '.d365-related-dropdown.show, .d365-area-dropdown.show, '
      + '.d365-bpf-stage-dropdown.show').forEach(function (d) {
      if (d !== except) { d.classList.remove('show'); }
    });
    $$('.d365-tab-related.open').forEach(function (t) { t.classList.remove('open'); });
  }

  function toggleDropdown(dropdown) {
    var open = hasClass(dropdown, 'show');
    closeAllDropdowns(dropdown);
    dropdown.classList.toggle('show', !open);
    if (!open) { placeDropdown(dropdown); }        /* 刚展开：量一次落点 */
  }

  /* 下拉面板的落点：下方放不下（面板实际高度，或 250px 上限）且上方更宽裕，
     就翻到输入框上方（CSS 里 .drop-up 改 top/bottom）。
     不这么做的话：面板是绝对定位，展开会把滚动容器的可滚动区域撑大——
     Tab 区往下长、右边冒滚动条，用户得下滚才看得全。 */
  var DROPDOWN_MAX_H = 250;                        /* 与 CSS 的 max-height 一致 */
  var DROPDOWN_GAP = 4;
  var DROPDOWN_MIN_H = 80;                         /* 内容区再挤也得留出能选的高度 */
  /* 面板里的「内容区」：查找是 items 那一区、日期是月历格、多选是选项那一区。
     带固定件的面板里只有它是滚动容器（2026-10-16 用户裁定：要滚动时只滚 items /
     选项，header/footer（多选是「全选」那行）是固定的） */
  var DROPDOWN_CONTENT_SEL = '.d365-lookup-dropdown-list, .d365-datepicker-grid,'
    + ' .d365-multiselect-dropdown-list';

  /* 面板的可见范围 = 最近的可滚动祖先的框（找不到就退到视口） */
  function clipRect(el) {
    for (var n = el.parentNode; n && n.nodeType === 1; n = n.parentNode) {
      if (/(auto|scroll|hidden)/.test(getComputedStyle(n).overflowY)) {
        return n.getBoundingClientRect();
      }
    }
    return { top: 0, bottom: window.innerHeight };
  }

  function placeDropdown(dropdown) {
    var host = dropdown.offsetParent || dropdown.parentNode;
    var box = host.getBoundingClientRect();
    var clip = clipRect(dropdown);
    var need = Math.min(dropdown.scrollHeight || 0, DROPDOWN_MAX_H) + DROPDOWN_GAP;
    var below = clip.bottom - box.bottom;
    var above = box.top - clip.top;
    var up = below < need && above > below;
    /* 落点选定后，面板高度一律收进**那一侧的空间**里，多出来的自己滚。
       两侧都不够宽裕时（控件卡在容器中段、面板又高）这条才是关键：
       往下探出容器底边会撑大可滚动区域（Tab 区变长、冒滚动条、要下滚才看得全），
       往上探出容器上沿会被**裁掉且滚不回来**（可滚动区域只从内容起点往下算，
       用户在 Tab 里怎么滚都够不着）。
       这一侧装得下 250 就清掉行内高度交回 CSS；装不下就压矮到「余量 − 4」。 */
    var room = (up ? above : below) - DROPDOWN_GAP;
    /* 保底的 80px 是留给**内容区**的：查找/日期面板把 header/footer 钉在两头，
       压矮压的是中间那一区、固定件不参与——所以面板的保底要加上固定件的高度，
       否则 80px 的面板里只剩几个像素能选。 */
    var content = $(DROPDOWN_CONTENT_SEL, dropdown);
    var fixedH = content ? dropdown.clientHeight - content.clientHeight : 0;
    dropdown.style.maxHeight = (room < DROPDOWN_MAX_H)
      ? Math.max(room, DROPDOWN_MIN_H + fixedH) + 'px' : '';
    dropdown.classList.toggle('drop-up', up);
  }

  function closeDropdown(dropdown) {
    if (dropdown) { dropdown.classList.remove('show'); }
  }

  /* ------------------------------------------------------------- 列表 / 子网格 */

  var TABLE_SEL = '.d365-grid-table, .d365-subgrid-table, .d365-dashboard-mini-table';

  function tableOf(el) { return up(el, TABLE_SEL); }

  function updateStatus(table) {
    if (!table) { return; }
    var holder = up(table, '.d365-grid-container, .d365-subgrid');
    if (!holder) { return; }        /* 迷你表格没有状态栏：别去别处找一个来改 */
    var wrap = $('.d365-grid-status-bar', holder);
    if (!wrap) { return; }
    /* 状态栏是两个 span：构建期写死的「行: N」常驻不动，选中数追加成它后面的
       「已选定: N」——与手写模板同一个形态（总数一直在，选中段才出现）。
       第二个 span 按位置取：它是本函数自己加的，状态栏里没有别的兄弟。 */
    var picked = $$('tr.selected', table).length;
    var sel = wrap.children.length > 1 ? wrap.children[1] : null;
    if (!picked) {
      if (sel) { wrap.removeChild(sel); }
      return;
    }
    if (!sel) { sel = wrap.appendChild(document.createElement('span')); }
    sel.textContent = '已选定: ' + picked;
  }

  function setRowSelected(tr, on) {
    tr.classList.toggle('selected', on);
    var box = $('input[type="checkbox"]', tr);
    if (box) { box.checked = on; }
    var table = tableOf(tr);
    if (!table) { return; }
    updateStatus(table);
    /* 逐行勾选时，表头那个「全选」方块要跟着走：全勾上才算勾上。
       样式库没有半选态（对勾只有 checked / 未 checked 两种样子），
       所以「部分选中」只能表现为未勾选。 */
    var head = $('thead input[type="checkbox"]', table);
    if (head) {
      var all = $$('tbody tr', table);
      head.checked = all.length > 0 && $$('tbody tr.selected', table).length === all.length;
    }
  }

  function selectedRow(tr) { return hasClass(tr, 'selected'); }

  function readJson(raw) {
    if (!raw) { return null; }
    try { return JSON.parse(raw); } catch (err) { return null; }
  }

  /* --------------------------------------------------------- 表单联动规则

     form.uiRules（校验见 render/ui_rules.py）：构建期只把规则 JSON 挂在
     `.d365-form-workspace[data-ui-rules]` 上；运行期在表单载入 / 下钻回填后、
     以及条件字段触发 change 时重算。所有目标默认可见，规则按声明顺序执行
     show / hide，后面的命中覆盖前面的。这里只切已有节点的 `.d365-hidden`，
     不生成 DOM——与文件开头的核心不变量一致。 */

  /* 单个控件的当前值。uiValue 负责挑锚点，这里只负责读调用方给的那个；
     同字段多份控件（BPF / Section / 页头）同步时按元素取值，不能再挑第一份。 */
  function uiReadEl(el) {
    if (!el) { return ''; }
    if (hasClass(el, 'd365-control-optionset')) {
      return text($('.d365-optionset-value', el));
    }
    if (hasClass(el, 'd365-control-datepicker')) {
      return text($('.d365-datepicker-value', el));
    }
    if (hasClass(el, 'd365-control-toggle')) {
      return hasClass(el, 'on') ? '是' : '否';
    }
    if (hasClass(el, 'd365-control-multiselect')) {
      return $$('.d365-multiselect-tag', el).map(function (tag) {
        return tag.getAttribute('data-value') || '';
      }).join(',');
    }
    if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
      return el.value || '';
    }
    return text(el);
  }

  function uiValue(ws, name) {
    var els = $$('[data-field="' + name + '"]', ws);
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      /* QVF 是关联记录、表头是构建期的静态摘要：都不是本表单控件的当前值。
         表头尤其不能读——用户改选项集时运行期只更新控件，表头停在旧值。 */
      if (up(el, '.d365-quick-view-form') || up(el, '.d365-form-header')) { continue; }
      return uiReadEl(el);
    }
    return '';
  }

  /* 与 bp_rules._as_number 同一口径：去掉货币符号、千分位与空白；
     空值在数值比较里当 0。 */
  function uiNumber(raw) {
    var s = String(raw == null ? '' : raw).replace(/[¥￥,\s]/g, '');
    if (s === '') { return null; }
    var n = Number(s);
    return isFinite(n) ? n : null;
  }

  function uiCompare(left, op, rawRight) {
    var right = String(rawRight).trim().replace(/^["']|["']$/g, '');
    var ln = uiNumber(left), rn = uiNumber(right);
    var a, b;
    if (rn !== null && (ln !== null || String(left == null ? '' : left).trim() === '')) {
      a = ln === null ? 0 : ln;
      b = rn;
    } else {
      a = String(left == null ? '' : left).trim();
      b = right;
    }
    if (op === '<') { return a < b; }
    if (op === '<=') { return a <= b; }
    if (op === '>') { return a > b; }
    if (op === '>=') { return a >= b; }
    if (op === '==') { return a === b; }
    return a !== b;
  }

  function uiWhen(ws, expr) {
    var groups = String(expr).split(/\s+or\s+/);
    for (var i = 0; i < groups.length; i++) {
      var atoms = groups[i].split(/\s+and\s+/);
      var ok = true;
      for (var j = 0; j < atoms.length; j++) {
        var m = /^([A-Za-z_][A-Za-z0-9_]*)\s*(<=|>=|==|!=|<|>)\s*(.+)$/.exec(atoms[j].trim());
        if (!m || !uiCompare(uiValue(ws, m[1]), m[2], m[3])) { ok = false; break; }
      }
      if (ok) { return true; }
    }
    return false;
  }

  function uiRuleKeys(rule) {
    var keys = [];
    ['fields', 'sections', 'tabs', 'buttons'].forEach(function (group) {
      ['show', 'hide'].forEach(function (action) {
        ((rule[action] || {})[group] || []).forEach(function (name) {
          var key = group + '::' + name;
          if (keys.indexOf(key) < 0) { keys.push(key); }
        });
      });
    });
    ['required', 'optional'].forEach(function (action) {
      (rule[action] || []).forEach(function (name) {
        var key = 'required::' + name;
        if (keys.indexOf(key) < 0) { keys.push(key); }
      });
    });
    ['readonly', 'editable'].forEach(function (action) {
      (rule[action] || []).forEach(function (name) {
        var key = 'readonly::' + name;
        if (keys.indexOf(key) < 0) { keys.push(key); }
      });
    });
    return keys;
  }

  function uiSetHidden(el, hidden) {
    if (el) { el.classList.toggle('d365-hidden', hidden); }
  }

  /* 同一字段在 BPF / Section 里各有一份 .d365-field 行；必填与只读
     必须按「所有锚点」处理，不能只看第一份（BPF 那份常常是已完成阶段）。 */
  function uiFieldRows(ws, name) {
    return $$('.d365-field', ws).filter(function (row) {
      return $('[data-field="' + name + '"]', row)
        && !up(row, '.d365-quick-view-form');
    });
  }

  /* 构建期就锁定的那份锚点（BPF 已完成阶段 / 只读 Section）。 */
  function uiBuildReadonly(row) {
    return row.getAttribute('data-readonly') === '1'
           || !!$('.d365-field-readonly', row);
  }

  function uiDefaultRequired(ws, name) {
    return uiFieldRows(ws, name).some(function (row) {
      if (row.getAttribute('data-required') === '1') { return true; }
      var mark = $('.d365-field-required', row);
      return !!mark && !hasClass(mark, 'd365-hidden');
    });
  }

  /* 只要还有一份可编辑锚点，默认就不是只读——不能拿 BPF 那份当全表单。 */
  function uiDefaultReadonly(ws, name) {
    var rows = uiFieldRows(ws, name);
    return rows.length > 0 && rows.every(uiBuildReadonly);
  }

  function uiSetRequired(ws, name, on) {
    uiFieldRows(ws, name).forEach(function (row) {
      var mark = $('.d365-field-required', row);
      if (mark) {
        mark.classList.toggle('d365-hidden', !on);
      }
      /* 构建期就锁定的那份（BPF 已完成阶段）本来不标星；规则要求必填时
         也不给它补星，只给真正可编辑的锚点补。 */
      row.classList.toggle('d365-field-required-runtime',
                           !!on && !mark && !uiBuildReadonly(row));
    });
  }

  /* 运行期只读：只加类名 + disabled，外观由共享 CSS 的
     `.d365-field.d365-runtime-readonly` 负责，不写行内样式。 */
  function setReadOnly(view, name, on) {
    var root = typeof view === 'string' ? document.getElementById(view) : view;
    if (!root) { return; }
    $$('[data-field="' + name + '"]', root).forEach(function (el) {
      if (up(el, '.d365-quick-view-form')) { return; }
      var row = up(el, '.d365-field');
      if (!row) { return; }
      /* editable 只解开运行期锁，不碰构建期锁（BPF 已完成阶段不可回写）。 */
      var buildReadonly = uiBuildReadonly(row);
      var locked = !!on || buildReadonly;
      row.classList.toggle('d365-runtime-readonly', !!on && !buildReadonly);
      if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
        el.disabled = locked;
      } else {
        el.setAttribute('aria-disabled', locked ? 'true' : 'false');
      }
    });
  }

  function applyUiRules(ws) {
    if (!ws) { return; }
    if (typeof ws === 'string') { ws = document.getElementById(ws); }
    if (!ws) { return; }
    if (!hasClass(ws, 'd365-form-workspace')) {
      /* 入参可能是明细视图容器（下钻回填后调用），workspace 在它里面；
         change 委托传的是控件，workspace 在它外面。两种都接住。 */
      ws = $('.d365-form-workspace', ws) || up(ws, '.d365-form-workspace');
    }
    if (!ws) { return; }
    var rules = readJson(ws.getAttribute('data-ui-rules')) || [];
    if (!rules.length) { return; }

    /* 可见性默认可见；必填 / 只读默认取构建期状态。 */
    var state = {};
    rules.forEach(function (rule) {
      uiRuleKeys(rule).forEach(function (key) {
        if (key.indexOf('required::') === 0) {
          state[key] = uiDefaultRequired(ws, key.slice('required::'.length));
        } else if (key.indexOf('readonly::') === 0) {
          state[key] = uiDefaultReadonly(ws, key.slice('readonly::'.length));
        } else {
          state[key] = false;
        }
      });
    });
    rules.forEach(function (rule) {
      if (!uiWhen(ws, rule.when)) { return; }
      /* 先赋值，后面的规则读到的就是新值；set 不回滚。 */
      var sets = rule.set || {};
      Object.keys(sets).forEach(function (name) {
        fillField(ws, name, String(sets[name] == null ? '' : sets[name]));
      });
      ['show', 'hide'].forEach(function (action) {
        var spec = rule[action] || {};
        ['fields', 'sections', 'tabs', 'buttons'].forEach(function (group) {
          (spec[group] || []).forEach(function (name) {
            state[group + '::' + name] = action === 'hide';
          });
        });
      });
      (rule.required || []).forEach(function (name) {
        state['required::' + name] = true;
      });
      (rule.optional || []).forEach(function (name) {
        state['required::' + name] = false;
      });
      (rule.readonly || []).forEach(function (name) {
        state['readonly::' + name] = true;
      });
      (rule.editable || []).forEach(function (name) {
        state['readonly::' + name] = false;
      });
    });

    Object.keys(state).forEach(function (key) {
      var at = key.indexOf('::');
      var group = key.slice(0, at);
      var name = key.slice(at + 2);
      var on = state[key];
      if (group === 'fields') {
        $$('.d365-field', ws).forEach(function (row) {
          if ($('[data-field="' + name + '"]', row)) { uiSetHidden(row, on); }
        });
      } else if (group === 'sections') {
        $$('.d365-section', ws).forEach(function (sec) {
          var title = $('.d365-section-title', sec);
          if (title && text(title) === name) { uiSetHidden(sec, on); }
        });
      } else if (group === 'tabs') {
        $$('.d365-tab[data-tab-name]', ws).forEach(function (tab) {
          if (tab.getAttribute('data-tab-name') !== name) { return; }
          uiSetHidden(tab, on);
          uiSetHidden(document.getElementById(tab.getAttribute('data-target')), on);
        });
      } else if (group === 'buttons') {
        uiSetHidden(document.getElementById(name), on);
      } else if (group === 'required') {
        uiSetRequired(ws, name, on);
      } else if (group === 'readonly') {
        setReadOnly(ws, name, on);
      }
    });

    /* 当前 Tab 被规则藏掉时切到第一个仍可见的 Tab，避免停在空白 Tab 上。 */
    var active = $('.d365-form-body.active', ws);
    if (active && hasClass(active, 'd365-hidden')) {
      var first = $$('.d365-tab[data-tab-name]', ws).filter(function (tab) {
        return !hasClass(tab, 'd365-hidden');
      })[0];
      if (first) {
        $$('.d365-tab', ws).forEach(function (tab) {
          if (!tab.hasAttribute('data-related')) {
            tab.classList.toggle('active', tab === first);
          }
        });
        $$('.d365-form-body', ws).forEach(function (body) {
          body.classList.toggle('active',
            body.id === first.getAttribute('data-target'));
        });
      }
    }
  }

  /* 自定义控件改值后派发 change，让 uiRules 与 raw 里的监听逻辑都能收到；
     text/number 输入框的 change 由浏览器在失焦时原生触发。 */
  function fireChange(el) {
    if (el) { el.dispatchEvent(new Event('change', { bubbles: true })); }
  }

  /* 写一个锚点；fillField 与同字段多锚点同步共用。 */
  function fillFieldEl(el, value) {
    value = value == null ? '' : String(value);
    // QVF 的取值来自关联记录（走 fillQuickView），不参与「列表行 → 本记录」回填
    if (up(el, '.d365-quick-view-form')) { return; }
    // 取值由配置写死的字段（data-fixed）不参与回填，否则换个记录就被清掉
    if (up(el, '[data-fixed]')) { return; }
    if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
      // 金额控件的「¥」是独立的 .d365-currency-prefix 元素，输入框里只放数字
      el.value = up(el, '.d365-input-currency') ? value.replace(/^[¥￥]\s*/, '') : value;
    } else if (hasClass(el, 'd365-control-optionset')) {
      var shown = $('.d365-optionset-value', el);
      if (shown) { shown.textContent = value; }
      $$('.d365-optionset-option', el).forEach(function (o) {
        o.classList.toggle('selected', o.getAttribute('data-value') === value);
      });
    } else if (hasClass(el, 'd365-control-datepicker')) {
      var date = $('.d365-datepicker-value', el);
      if (date) { date.textContent = value; }
    } else if (hasClass(el, 'd365-control-toggle')) {
      setToggle(el, value === '是');
    } else if (hasClass(el, 'd365-control-multiselect')) {
      /* 多选不做单值回填 */
    } else {
      el.textContent = value;
    }
  }

  function fillField(view, name, value) {
    $$('[data-field="' + name + '"]', view).forEach(function (el) {
      fillFieldEl(el, value);
    });
  }

  /* 标准赋值：与下钻回填共用 fillField 的控件适配；需要联动时再派发 change。 */
  function setValue(view, name, value, fire) {
    var root = typeof view === 'string' ? document.getElementById(view) : view;
    if (!root) { return; }
    fillField(root, name, value == null ? '' : String(value));
    if (fire) {
      $$('[data-field="' + name + '"]', root).forEach(function (el) {
        if (!up(el, '.d365-quick-view-form')) { fireChange(el); }
      });
    }
  }

  /* 声明式 OnChange 绑定：只挂到指定字段的控件，不做全表单监听。 */
  function onChange(view, name, handler) {
    var root = typeof view === 'string' ? document.getElementById(view) : view;
    if (!root) { return; }
    $$('[data-field="' + name + '"]', root).forEach(function (el) {
      if (!up(el, '.d365-quick-view-form')) {
        el.addEventListener('change', handler);
      }
    });
  }

  /* 记录下钻回填完成后触发，等价于 D365 的 OnLoad（记录切换）。 */
  function onRecordLoad(view, handler) {
    var root = typeof view === 'string' ? document.getElementById(view) : view;
    if (!root) { return; }
    root.addEventListener('d365:recordloaded', function (e) {
      handler(e.detail && e.detail.record, e.detail && e.detail.row);
    });
  }

  /* QVF 卡逐字段写值：下钻换记录与现场改查找字段共用同一套写法。 */
  function fillQuickViewCard(card, rec) {
    $$('[data-field]', card).forEach(function (el) {
      el.textContent = rec[el.getAttribute('data-field')] || '-';
    });
  }

  /* QVF 卡刷新：按本行的查找字段取值，把卡里的字段整条换成那条关联记录的值
     （构建期把关联记录格式化成显示文本挂在行的 data-refs 上）。本行这个查找
     是空的（refs 里是 {}）就全填 `-`——与构建期 QVF 的缺值口径一致，
     不许留着上一条记录的取值。弹窗里的卡属于独立窗体，只随它自己的字段变。 */
  function fillQuickView(view, refs) {
    if (!refs) { return; }
    $$('.d365-quick-view-form[data-qvf-ref]', view).forEach(function (card) {
      if (up(card, '.d365-custom-page-overlay')) { return; }
      var rec = refs[card.getAttribute('data-qvf-ref')];
      if (!rec) { return; }
      fillQuickViewCard(card, rec);
    });
  }

  /* 现场改查找字段 → 刷新绑定它的 QVF 卡（cfg.live）。卡上带着候选记录池
     `data-qvf-records`（主属性 → 字段文本），按控件当前值整条换上；找不到
     记录就全填 `-`。只在卡内改文字，不新建节点。 */
  function refreshQuickViews(control) {
    var anchor = $('[data-field]', control) || control;
    var name = anchor.getAttribute('data-field');
    var scope = up(control, '.d365-custom-page-dialog') ||
                up(control, '.d365-form-workspace');
    if (!name || !scope) { return; }
    var input = $('input', control);
    var value = input ? input.value : '';
    $$('.d365-quick-view-form[data-qvf-ref="' + name + '"]', scope).forEach(function (card) {
      var pool = readJson(card.getAttribute('data-qvf-records'));
      if (!pool) { return; }
      fillQuickViewCard(card, pool[value] || {});
    });
  }

  /* 快速创建窗体的父记录映射：D365 按多对一关系把父记录的值自动带进窗体
     （映射字段在窗体上只读）。原型里父记录就是当前明细视图的标题，打开弹窗
     时写进带 data-parent-map 的控件，不推算其他数据。 */
  function mapParentFields(page) {
    var rows = $$('[data-parent-map]', page);
    if (!rows.length) { return; }
    var view = activeView();
    var title = view ? $('.d365-record-title', view) : null;
    var value = title ? text(title) : '';
    rows.forEach(function (row) {
      var el = $('[data-field]', row);
      if (el) { el.value = value; }
    });
  }

  /* 子网格行按父记录过滤：只有配置了 `parentField` 的子网格才参与。
     行载荷里的父查找值在构建期已经格式化成显示文本，这里拿记录标题（主属性）
     与之比对；只是切换已有行的 `.d365-hidden`，不新建 DOM。 */
  function filterSubgrids(view) {
    var primary = text($('.d365-record-title', view));
    if (!primary) { return; }
    $$('table[data-parent-field]', view).forEach(function (table) {
      var name = table.getAttribute('data-parent-field');
      var shown = 0;
      $$('tbody tr', table).forEach(function (tr) {
        var rec = readJson(tr.getAttribute('data-record'));
        var match = !!rec && String(rec[name] || '') === primary;
        tr.classList.toggle('d365-hidden', !match);
        if (match) { shown++; }
      });
      var status = $('.d365-grid-status-bar span', up(table, '.d365-subgrid'));
      if (status) { status.textContent = '行: ' + shown; }
      /* hideWhenEmpty：当前父记录下一条关系都找不到时，整节（含标题）
         一起隐藏；切到有关系的记录时再显示。 */
      if (table.getAttribute('data-hide-when-empty') === '1') {
        var sec = up(table, '.d365-section');
        if (sec) { sec.classList.toggle('d365-hidden', shown === 0); }
      }
    });
  }

  function openDetail(table, tr) {
    var formId = table.getAttribute('data-form');
    if (!formId) { return; }
    var view = document.getElementById(formId);
    if (!view) { return; }
    /* 1. 整条记录：构建期把记录池里合并后的那条记录（只带非空值）格式化后挂在
          行上。**回填的字段清单从表单自己身上取**（它的 data-field 锚点）——
          记录里没有的字段按空值回填，这样表单里每一个字段都是这条记录的值，
          不会留着上一条示例记录的内容（原来是：只回填列表列，其余「换个标题、
          内容没换」）。配置写死的字段（data-fixed）与 QVF 不在此列。 */
    var record = readJson(tr.getAttribute('data-record'));
    if (record) {
      var names = {};
      $$('[data-field]', view).forEach(function (el) {
        if (up(el, '.d365-quick-view-form')) { return; }
        if (up(el, '[data-fixed]')) { return; }
        names[el.getAttribute('data-field')] = 1;
      });
      Object.keys(names).forEach(function (name) {
        fillField(view, name, record[name] || '');
      });
    } else {
      /* 2. 兜底：手写 raw 表格里的行没有载荷，退回按单元格文本回填
            （构建期 data-cells 登记的表头列号，顶层列表含复选框列）。 */
      var map = (table.getAttribute('data-cells') || '').split(',');
      var tds = tr.children;
      map.forEach(function (pair) {
        var at = pair.indexOf('=');
        if (at < 0) { return; }
        var col = pair.slice(0, at);
        var td = tds[parseInt(pair.slice(at + 1), 10)];
        if (col && td) { fillField(view, col, text(td)); }
      });
    }
    /* 3. 关联记录：QVF 卡跟着本行的查找字段走 */
    fillQuickView(view, readJson(tr.getAttribute('data-refs')));
    /* 3b. 子网格行跟着父记录过滤（只有声明 parentField 的子网格参与） */
    filterSubgrids(view);
    /* 4. 记录回填完成后再算联动规则：条件字段读的就是刚写进去的值。 */
    applyUiRules(view);
    /* 5. 通知 raw OnChange 脚本：记录已切换，等价于 D365 的 OnLoad。 */
    if (typeof CustomEvent === 'function') {
      view.dispatchEvent(new CustomEvent('d365:recordloaded',
        { bubbles: true, detail: { record: record, row: tr } }));
    }
    showView(formId);
  }

  function toggleSet(toggle, on) {
    toggle.classList.toggle('on', on);
    var label = $('.d365-control-toggle-label', toggle);
    if (label) { label.textContent = on ? '是' : '否'; }
  }

  function setToggle(toggle, on) {
    if (hasClass(toggle, 'on') !== on) { toggleSet(toggle, on); }
  }

  /* ---------------------------------------------------------------- 日历 */

  var WEEK = 7, CELLS = 42;

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function iso(d) { return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }

  function renderCalendar(ctrl, year, month) {
    var grid = $('.d365-datepicker-grid', ctrl);
    if (!grid) { return; }
    var cells = $$('.d365-datepicker-day', grid);
    var monthLabel = $('.d365-datepicker-month', ctrl);
    if (monthLabel) { monthLabel.textContent = year + ' 年 ' + (month + 1) + ' 月'; }

    var first = new Date(year, month, 1);
    var start = new Date(year, month, 1 - first.getDay());
    var today = iso(new Date());
    // datetime 字段的值是 'YYYY-MM-DD HH:mm'，比较与定位只取日期部分
    var current = text($('.d365-datepicker-value', ctrl)).slice(0, 10);

    for (var i = 0; i < CELLS && i < cells.length; i++) {
      var d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
      var cell = cells[i];
      cell.textContent = String(d.getDate());
      cell.setAttribute('data-day', iso(d));
      cell.classList.toggle('other-month', d.getMonth() !== month);
      cell.classList.toggle('today', iso(d) === today);
      cell.classList.toggle('selected', iso(d) === current);
    }
  }

  function openCalendar(ctrl) {
    var value = text($('.d365-datepicker-value', ctrl)).slice(0, 10);
    var base = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(value + 'T00:00:00') : new Date();
    ctrl.setAttribute('data-year', base.getFullYear());
    ctrl.setAttribute('data-month', base.getMonth());
    renderCalendar(ctrl, base.getFullYear(), base.getMonth());
    toggleDropdown($('.d365-datepicker-dropdown', ctrl));
  }

  function shiftCalendar(ctrl, delta) {
    var year = parseInt(ctrl.getAttribute('data-year'), 10);
    var month = parseInt(ctrl.getAttribute('data-month'), 10) + delta;
    var d = new Date(year, month, 1);
    ctrl.setAttribute('data-year', d.getFullYear());
    ctrl.setAttribute('data-month', d.getMonth());
    renderCalendar(ctrl, d.getFullYear(), d.getMonth());
  }

  /* ------------------------------------------------------------ 多选标签 */

  function addTag(control, value) {
    var tags = $('.d365-multiselect-tags', control);
    var tpl = $('.d365-tpl-multiselect-tag', control);
    if (!tags || !tpl) { return; }
    var node = tpl.content.firstElementChild.cloneNode(true);
    node.setAttribute('data-value', value);
    node.firstElementChild.textContent = value;
    tags.appendChild(node);
  }

  function removeTag(control, value) {
    $$('.d365-multiselect-tag', control).forEach(function (tag) {
      if (tag.getAttribute('data-value') === value) { tag.remove(); }
    });
  }

  function syncSelectAll(control) {
    var options = $$('.d365-multiselect-option', control);
    var all = options.length > 0 && options.every(function (o) { return hasClass(o, 'selected'); });
    var label = $('.d365-multiselect-select-all', control);
    if (label) { label.textContent = all ? '全部取消' : '全选'; }
  }

  /* ------------------------------------------------------------ 时间线 */

  function timelineOf(el) { return up(el, '.d365-timeline'); }

  function saveTimelineNote(timeline) {
    var box = $('.d365-timeline-editor textarea', timeline);
    var body = valueOf(box);
    if (!body) { return; }
    var tpl = $('.d365-tpl-timeline-item', timeline);
    var list = $('.d365-timeline-list', timeline);
    if (!tpl || !list) { return; }
    var node = tpl.content.firstElementChild.cloneNode(true);
    var parts = body.split(/[。！？\n]/);
    $('.d365-timeline-title', node).textContent = parts[0].slice(0, 30) || body.slice(0, 30);
    $('.d365-timeline-date', node).textContent = '刚刚';
    $('.d365-timeline-desc', node).textContent = body;
    list.insertBefore(node, list.firstChild);
    if (box) { box.value = ''; }
    $('.d365-timeline-editor', timeline).classList.remove('show');
  }

  /* -------------------------------------------------------------- 数值输入

     货币 / 整数 / 小数三种控件的输入框都带 `data-decimals`（构建期按字段表
     精度写死，控件由 render/controls.py 唯一产出）。这一层只改 value 字符串，
     一个节点都不新建——核心不变量在输入类控件上的落点。

       · 编辑中（input）：只留数字、至多一个小数点、至多一个**前导**负号，
         其余字符（字母、空格、`¥`、粘贴进来的千分号）一律丢；整数部分**实时**
         补千分位——「编辑的时候也是标准格式」落在这里。小数位**不补、也不许超**：
         补了用户就删不掉小数（退格删一位、当场补回一位）；超出精度的位直接
         **卡住**——第 p+1 位小数的击键不落（粘贴同样截到 p 位），光标原地不动。
       · 收笔（focusout / 回车）：按 data-decimals 四舍五入 + 补齐精度 +
         千分位，得到与构建期 `Field.input_text` 同一口径的标准文本。
         空值仍是空值；只剩一个负号（负号后面没跟数字）按空处理。
         四舍五入只对**非击键来源**的值生效（逃生舱 `raw` 里写死的超精度值）：
         击键根本进不了超精度位，收笔时也就没什么可舍的。

     过滤与舍入全程走字符串、不经过 parseFloat：超长数字不掉精度，四舍五入
     也不撞二进制表示（1.005 → 1.00 那种经典错位）。 */

  function decimalsOf(el) { return parseInt(el.getAttribute('data-decimals'), 10) || 0; }

  function isNumeric(el) {
    return !!(el && el.getAttribute && el.hasAttribute && el.hasAttribute('data-decimals'));
  }

  /* 能不能敲小数点看**控件种类**，不看精度：整数控件收小数点没有意义
     （`12.5` → `125`，小数点与字母同级），小数 / 货币即使字段表给的精度是 0
     也照收——小数点本身是个未完成的击键，只是后面一个数字都落不进来
     （精度 0 时编辑中的 `24.` 收笔成 `24`）。 */
  function allowsDot(el) { return !hasClass(el, 'd365-input-integer'); }

  function groupInt(s) { return s.replace(/\B(?=(\d{3})+(?!\d))/g, ','); }

  /* '¥-12,345.67' → { neg:true, head:'12345', tail:'67', dot:true }
     head 剥前导零（007 → 7；空则补 '0'），tail 原样留着（编辑中不补位）。 */
  function splitNumeric(raw, p, dotOk) {
    var neg = /^\s*-/.test(raw);
    var s = raw.replace(/[^\d.]/g, '');
    /* 整数眼里小数点与字母同级：当没敲过，后面的数字照收
       （敲 '12.5' 得 '125'，不是把它后面一位一起吞掉） */
    if (!dotOk) { s = s.replace(/\./g, ''); }
    var at = s.indexOf('.');
    if (at >= 0) { s = s.slice(0, at + 1) + s.slice(at + 1).replace(/\./g, ''); }
    var head = at < 0 ? s : s.slice(0, at);
    var tail = at < 0 ? '' : s.slice(at + 1);
    head = head.replace(/^0+(?=\d)/, '');
    if (head === '' && tail !== '') { head = '0'; }        // '.5' → '0.5'
    return { neg: neg, head: head, tail: tail, dot: at >= 0 };
  }

  /* 编辑中的文本：千分位归位，精度不补（超出的位由 applyNumericEdit 先截住） */
  function numericText(parts) {
    return (parts.neg ? '-' : '') + groupInt(parts.head) +
           (parts.dot ? '.' + parts.tail : '');
  }

  /* 收笔的文本：四舍五入到 p 位 + 补齐 p 位 + 千分位（口径同 input_text） */
  function roundedText(parts, p) {
    var tail = (parts.tail + '00000000000000000000').slice(0, p + 1);
    var digits = (parts.head + tail.slice(0, p)).split('');
    if (digits.length && tail.charAt(p) >= '5') {
      var i = digits.length - 1;
      for (; i >= 0; i--) {
        if (digits[i] === '9') { digits[i] = '0'; }
        else { digits[i] = String(+digits[i] + 1); break; }
      }
      if (i < 0) { digits.unshift('1'); }
    }
    var all = digits.join('');
    var head = all.slice(0, all.length - p) || '0';
    var frac = all.slice(all.length - p);
    /* -0.4 → 0：全零不留负号，否则收笔会写出 '-0.00' 这种不在口径里的文本 */
    var neg = parts.neg && /[1-9]/.test(all);
    return (neg ? '-' : '') + groupInt(head.replace(/^0+(?=\d)/, '')) +
           (p > 0 ? '.' + frac : '');
  }

  function applyNumericEdit(el) {
    var p = decimalsOf(el);
    var raw = el.value;
    var parts = splitNumeric(raw, p, allowsDot(el));
    if (parts.tail.length > p) {                 // 超出精度的位直接卡住：击键不落
      parts.tail = parts.tail.slice(0, p);       // （粘贴也截到 p 位，不四舍五入）
    }
    var out = numericText(parts);
    if (out === raw) { return; }                 // 多数敲键（含中间插数字）本就不用重写
    var caret = el.selectionStart;
    if (caret === null || caret === undefined) { caret = raw.length; }
    var before = raw.slice(0, caret);
    var want = (before.match(/\d/g) || []).length;      // 光标前面有几个数字
    var afterDot = before.charAt(before.length - 1) === '.';
    el.value = out;
    /* 光标钉在第 want 个数字后面：千分号被插入 / 删掉都不带着光标跑 */
    var at = out.charAt(0) === '-' ? 1 : 0, seen = 0, i;
    for (i = 0; i < out.length; i++) {
      if (out.charAt(i) >= '0' && out.charAt(i) <= '9') {
        seen++;
        at = i + 1;
        if (seen === want) { break; }
      }
    }
    if (afterDot) {                              // 光标本来贴着小数点（含 '.5' → '0.|5'）
      var di = out.indexOf('.');
      if (di >= 0) { at = di + 1; }
    }
    el.setSelectionRange(at, at);
  }

  function commitNumeric(el) {
    var p = decimalsOf(el);
    if (!/\d/.test(el.value)) {                  // 空着 / 只剩一个负号：清空，不补 0
      if (el.value !== '') { el.value = ''; }
      return;
    }
    var out = roundedText(splitNumeric(el.value, p, allowsDot(el)), p);
    if (el.value !== out) { el.value = out; }
  }

  document.addEventListener('input', function (e) {
    if (!isNumeric(e.target) || e.target.readOnly || e.isComposing) { return; }
    applyNumericEdit(e.target);
  });

  /* blur 不冒泡，委托必须挂在 focusout 上（与「点别处」同义） */
  document.addEventListener('focusout', function (e) {
    if (!isNumeric(e.target) || e.target.readOnly) { return; }
    commitNumeric(e.target);
  });

  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' || !isNumeric(e.target) || e.target.readOnly) { return; }
    commitNumeric(e.target);
  });

  /* ------------------------------------------------------------ 事件委托 */

  document.addEventListener('click', function (e) {
    var t = e.target;

    /* 1. 站点地图 / 全局项 */
    var sitemapItem = up(t, '.d365-sitemap-item');
    if (sitemapItem) {
      var view = sitemapItem.getAttribute('data-view');
      if (view) { showView(view); } else if (sitemapItem.getAttribute('data-msg')) {
        alert(sitemapItem.getAttribute('data-msg'));
      }
      return;
    }

    /* 2. 站点地图分组折叠 */
    var groupHeader = up(t, '.d365-sitemap-group-header');
    if (groupHeader) {
      groupHeader.parentNode.classList.toggle('collapsed');
      return;
    }

    /* 3. 区域选择器 */
    if (up(t, '[data-action="toggle-area"]')) {
      toggleDropdown($('.d365-area-dropdown'));
      return;
    }
    var areaItem = up(t, '.d365-area-dropdown-item');
    if (areaItem) {
      var key = areaItem.getAttribute('data-area');
      $$('.d365-area-dropdown-item').forEach(function (i) {
        i.classList.toggle('active', i === areaItem);
      });
      $$('.sitemap-area-group-container').forEach(function (g) {
        g.classList.toggle('active', g.getAttribute('data-area') === key);
      });
      var badge = $('.d365-area-badge');
      var areaLabel = text($$('span', areaItem)[1]);
      if (badge) {
        badge.className = 'd365-area-badge area-' + key;
        badge.textContent = areaLabel.slice(0, 2);
        var selectorText = $('.d365-area-selector-text');
        if (selectorText) { selectorText.textContent = areaLabel; }
      }
      closeAllDropdowns();
      // 换区域 = 换导航根：滚动位置回到新区域顶部，避免沿用上一区域的滚动位置
      var sitemapNav = $('.d365-sitemap');
      if (sitemapNav) { sitemapNav.scrollTop = 0; }
      // 当前视图若不属于新区域，就落到新区域的第一个视图
      var now = activeView();
      var visible = $$('.sitemap-area-group-container.active .d365-sitemap-item[data-view]');
      var stay = visible.filter(function (i) {
        return now && i.getAttribute('data-view') === now.id;
      })[0] || visible[0];
      history = [];
      if (stay) { showView(stay.getAttribute('data-view'), false); }
      return;
    }

    /* 4a. 自定义页面弹窗：打开 / 关闭都只切 .show 类。
       遮罩点击与 ESC 都不关闭——只认这两个 action（规范点名对齐 D365 平台行为）。 */
    var opener = up(t, '[data-custom-page]');
    if (opener) {
      if (opener.disabled) { return; }
      var page = document.getElementById(opener.getAttribute('data-custom-page'));
      if (page) {
        mapParentFields(page);
        page.classList.add('show');
      }
      return;
    }
    var closer = up(t, '[data-action="close-page"]');
    if (closer) {
      var overlay = up(closer, '.d365-custom-page-overlay');
      if (overlay) { overlay.classList.remove('show'); }
      var said = closer.getAttribute('data-msg');
      if (said) { alert(said); }
      return;
    }

    /* 3b. 提示条的关闭 ×：它是个裸 <span>，不属命令栏——原来这一支挂在
       `if (cmd)` 里（要求先匹配到 .d365-command-btn），永远走不到；
       找横幅也必须从**点击目标**往上，从按钮往上找永远找不到。 */
    var dismiss = up(t, '[data-action="dismiss-bar"]');
    if (dismiss) {
      var bar = up(dismiss, '.d365-message-bar');
      if (bar) { bar.classList.remove('show'); }
      return;
    }

    /* 4. 命令栏 */
    var cmd = up(t, '.d365-command-btn, .d365-command-back-btn');
    if (cmd) {
      if (cmd.disabled) { return; }
      var action = cmd.getAttribute('data-action');
      if (action === 'reload') { location.reload(); return; }
      if (action === 'back') { goBack(cmd.getAttribute('data-return')); return; }
      var msg = cmd.getAttribute('data-msg');
      if (msg) { alert(msg); }
      if (action === 'save-close') { goBack(cmd.getAttribute('data-return')); }
      return;
    }

    /* 4b. 其他带 data-msg 的元素（子网格操作按钮、raw 块里的按钮） */
    var sayer = up(t, '[data-msg]');
    if (sayer) {
      alert(sayer.getAttribute('data-msg'));
      return;
    }

    /* 5. 选项卡 */
    var tab = up(t, '.d365-tab');
    if (tab) {
      var bar2 = up(tab, '.d365-tab-bar');
      if (tab.hasAttribute('data-related')) {
        var panel = $('.d365-related-dropdown', bar2);
        toggleDropdown(panel);
        tab.classList.toggle('open', hasClass(panel, 'show'));
        return;
      }
      var workspace = up(bar2, '.d365-form-workspace');
      var target = tab.getAttribute('data-target');
      $$('.d365-tab', bar2).forEach(function (x) {
        if (!x.hasAttribute('data-related')) { x.classList.toggle('active', x === tab); }
      });
      $$('.d365-form-body', workspace).forEach(function (b) {
        b.classList.toggle('active', b.id === target);
      });
      closeAllDropdowns();
      return;
    }

    /* 6. 相关下拉项 */
    var related = up(t, '.d365-related-item');
    if (related) {
      alert('即将查看相关记录：' + text(related));
      closeAllDropdowns();
      return;
    }

    /* 7. 列表 / 子网格 */
    var table = tableOf(t);
    if (table) {
      /* 7a. 首列复选框。必须防住「一个点击生效两次」：鼠标点的是标签里的
         `.d365-checkmark`（input 自己 0×0，鼠标点不到），而标签会把这次点击
         再转发给被标的 input，转发出来的那次会再冒泡回本处理器——同一个点击
         被处理两遍，勾选翻两次＝勾不上。这正是「点对勾方块没反应、点格子空白
         却好使」的成因（td 不在标签里，不触发转发）。
         所以：点在标签/方块上 → preventDefault 掐掉转发，勾选状态由这里唯一决定；
         点在 input 本身（键盘空格、程序化 input.click()）→ 原生翻转已生效，
         只把行的状态对齐过去，不能再翻一次。
         表头走同一条路：表头复选框也坐在标签里，原来还会顺带把那一列的排序
         指示器点亮（点复选框不该排序）。 */
      var holder = up(t, '.d365-checkbox-container');
      if (holder) {
        var box = $('input[type="checkbox"]', holder);
        if (t !== box) { e.preventDefault(); }
        var on = (t === box) ? box.checked : !box.checked;
        box.checked = on;
        if (up(holder, 'thead')) {
          $$('tbody tr', table).forEach(function (r) { setRowSelected(r, on); });
        } else {
          var picked = up(holder, 'tbody tr');
          if (picked) { setRowSelected(picked, on); }
        }
        return;
      }
      var row = up(t, 'tbody tr');
      if (row) {
        if (up(t, '.d365-link-cell')) { openDetail(table, row); return; }
        setRowSelected(row, !selectedRow(row));
        return;
      }
      var th = up(t, 'thead th');
      if (th) {
        /* 复选框那一列的列头只有方块能点：点它的空白处不许点亮排序指示器
           （那一列没有可排序的实体字段，灯亮起来是在说假话） */
        if ($('.d365-checkbox-container', th)) { return; }
        $$('th.d365-th-sorted', table).forEach(function (x) {
          if (x !== th) { x.classList.remove('d365-th-sorted'); }
        });
        th.classList.toggle('d365-th-sorted');
        return;
      }
      return;
    }

    /* 8. 选项集 */
    var optionset = up(t, '.d365-control-optionset');
    if (optionset) {
      if (up(t, '.d365-optionset-input')) {
        toggleDropdown($('.d365-optionset-dropdown', optionset));
        return;
      }
      var option = up(t, '.d365-optionset-option');
      if (option) {
        var value = option.getAttribute('data-value');
        $('.d365-optionset-value', optionset).textContent = value;
        $$('.d365-optionset-option', optionset).forEach(function (o) {
          o.classList.toggle('selected', o === option);
        });
        closeAllDropdowns();
        fireChange(optionset);
        return;
      }
      return;
    }

    /* 9. 查找 */
    var lookup = up(t, '.d365-control-lookup');
    if (lookup) {
      var caret = up(t, '.d365-lookup-expand-caret');
      if (caret) {
        var item = up(caret, '.d365-lookup-item');
        item.classList.toggle('expanded');
        return;
      }
      var pick = up(t, '.d365-lookup-item');
      if (pick) {
        var box2 = $('input', lookup);
        var title = $('.d365-lookup-item-title', pick);
        box2.value = title ? text(title) : '';
        closeAllDropdowns();
        fireChange(lookup);
        refreshQuickViews(lookup);
        return;
      }
      if (up(t, '.d365-lookup-new-btn')) {
        alert('即将打开新建向导...');
        closeAllDropdowns();
        return;
      }
      toggleDropdown($('.d365-lookup-dropdown', lookup));
      return;
    }

    /* 10. 多选 */
    var multi = up(t, '.d365-control-multiselect');
    if (multi) {
      var remove = up(t, '.d365-multiselect-tag-remove');
      if (remove) {
        var tag = up(remove, '.d365-multiselect-tag');
        var gone = tag.getAttribute('data-value');
        tag.remove();
        $$('.d365-multiselect-option', multi).forEach(function (o) {
          if (o.getAttribute('data-value') === gone) { o.classList.remove('selected'); }
        });
        syncSelectAll(multi);
        fireChange(multi);
        return;
      }
      var opt = up(t, '.d365-multiselect-option');
      if (opt) {
        var val = opt.getAttribute('data-value');
        var picked = hasClass(opt, 'selected');
        opt.classList.toggle('selected', !picked);
        if (picked) { removeTag(multi, val); } else { addTag(multi, val); }
        syncSelectAll(multi);
        fireChange(multi);
        return;
      }
      if (up(t, '.d365-multiselect-select-all')) {
        var all = $$('.d365-multiselect-option', multi);
        var turnOn = !all.every(function (o) { return hasClass(o, 'selected'); });
        all.forEach(function (o) {
          var v = o.getAttribute('data-value');
          o.classList.toggle('selected', turnOn);
          if (turnOn) { if (!$$('.d365-multiselect-tag[data-value="' + v + '"]', multi).length) { addTag(multi, v); } }
          else { removeTag(multi, v); }
        });
        syncSelectAll(multi);
        fireChange(multi);
        return;
      }
      toggleDropdown($('.d365-multiselect-dropdown', multi));
      return;
    }

    /* 11. 日期 */
    var date = up(t, '.d365-control-datepicker');
    if (date) {
      var nav = up(t, '.d365-datepicker-nav');
      if (nav) { shiftCalendar(date, parseInt(nav.getAttribute('data-nav'), 10)); return; }
      var cell = up(t, '.d365-datepicker-day');
      if (cell) {
        $('.d365-datepicker-value', date).textContent = cell.getAttribute('data-day');
        closeAllDropdowns();
        fireChange(date);
        return;
      }
      if (up(t, '.d365-datepicker-today')) {
        var now = new Date();
        $('.d365-datepicker-value', date).textContent = iso(now);
        closeAllDropdowns();
        fireChange(date);
        return;
      }
      openCalendar(date);
      return;
    }

    /* 12. 开关 */
    var toggle = up(t, '.d365-control-toggle');
    if (toggle) {
      toggleSet(toggle, !hasClass(toggle, 'on'));
      fireChange(toggle);
      return;
    }

    /* 13. 时间线 */
    var timeline = timelineOf(t);
    if (timeline) {
      var attach = up(t, '.d365-timeline-attach-btn');
      if (attach) {
        var file = $('input[type="file"]', timeline);
        if (file) { file.click(); }
        return;
      }
      if (up(t, '.d365-timeline-btn-save')) { saveTimelineNote(timeline); return; }
      if (up(t, '.d365-timeline-btn-cancel')) {
        var area = $('.d365-timeline-editor', timeline);
        var box3 = $('textarea', area);
        if (box3) { box3.value = ''; }
        area.classList.remove('show');
        return;
      }
      if (up(t, '.d365-timeline-input-box') || up(t, '.d365-timeline-input-area')) {
        var editor = $('.d365-timeline-editor', timeline);
        editor.classList.add('show');
        var ta = $('textarea', editor);
        if (ta) { ta.focus(); }
        return;
      }
      return;
    }

    /* 14. BPF 阶段：三个页脚按钮常驻（渲染器路径），显隐由 CSS 按阶段状态决定，
       这里只切类名；手写路径的按钮是它自己的 JS 生成的，走不到这里 */
    var stage = up(t, '.d365-bpf-stage');
    if (stage) {
      if (up(t, '.d365-bpf-next-stage-btn')) { advanceBpf(stage); return; }
      if (up(t, '.d365-bpf-set-active-btn')) { setActiveBpf(stage); return; }
      if (up(t, '.d365-bpf-finish-btn')) { finishBpf(stage); return; }
      toggleBpfDropdown(stage);
      return;
    }

    /* 15. 点空白处收起弹层 */
    if (!up(t, DROPDOWN_ZONES)) { closeAllDropdowns(); }
  });

  /* 双击列表行 = 下钻（行点击四场景的第 3 条：单击行选中、单击蓝链下钻、
     双击行下钻、单击复选框仅勾选）。双击会先派发两次 click，于是行会被选中
     再下钻——与真实 D365 一致；复选框上的双击不下钻。 */
  document.addEventListener('dblclick', function (e) {
    var t = e.target;
    var table = tableOf(t);
    if (!table || up(t, '.d365-checkbox-container')) { return; }
    var row = up(t, 'tbody tr');
    if (row) { openDetail(table, row); }
  });

  /* change 委托：既驱动 uiRules 重算，也接时间线的附件选择。
     同一字段在 BPF / Section 各有一份控件（data-field 相同）；用户点其中
     一份后先把值同步到其余锚点，规则读第一份时看到的才是刚改的值。 */
  document.addEventListener('change', function (e) {
    var ws = up(e.target, '.d365-form-workspace');
    if (ws) {
      var field = e.target.getAttribute && e.target.getAttribute('data-field');
      if (field) {
        var value = uiReadEl(e.target);
        $$('[data-field="' + field + '"]', ws).forEach(function (el) {
          if (el !== e.target) { fillFieldEl(el, value); }
        });
      }
      applyUiRules(ws);
    }
    if (!e.target.matches('.d365-timeline input[type="file"]')) { return; }
    var names = Array.prototype.map.call(e.target.files, function (f) { return f.name; });
    if (names.length) { alert('已选择文件：' + names.join(', ')); }
    e.target.value = '';
  });

  /* -------------------------------------------------------------------- BPF

     对勾 SVG 常驻每个圆点（构建期产出），显隐由 `.completed` 交给 CSS；
     页脚三个按钮同样常驻，同样由类名决定谁露脸。运行期这一层因此只剩
     「切类名 + 摆位置」两件事——一个节点都不新建、不删除、不改内容。

     字段的只读态是**构建期**按初始阶段派生的（已完成阶段的控件早就带上了
     locked / readonly / 锁图标），进阶不会、也不该回写控件：要回写就得
     重建 DOM，那正是核心不变量禁止的事。 */

  function bpfStagesOf(stage) { return $$('.d365-bpf-stage', up(stage, '.d365-bpf')); }

  /* 当前阶段 → 下一阶段（对勾随后由 CSS 显形） */
  function advanceBpf(stage) {
    var stages = bpfStagesOf(stage);
    var index = stages.indexOf(stage);
    if (index < 0 || index >= stages.length - 1) { return; }
    stage.classList.remove('active');
    stage.classList.add('completed');
    var next = stages[index + 1];
    next.classList.remove('completed');
    next.classList.add('active');
    closeAllDropdowns();
  }

  /* 已完成阶段 → 设为可用：它成为当前阶段，它之前的补对勾，之后的退回未开始 */
  function setActiveBpf(stage) {
    var stages = bpfStagesOf(stage);
    var index = stages.indexOf(stage);
    if (index < 0) { return; }
    stages.forEach(function (s, i) {
      s.classList.toggle('completed', i < index);
      s.classList.toggle('active', i === index);
    });
    closeAllDropdowns();
  }

  /* 最后一阶段 → 完成：全部打勾，没有当前阶段 */
  function finishBpf(stage) {
    bpfStagesOf(stage).forEach(function (s) {
      s.classList.remove('active');
      s.classList.add('completed');
    });
    closeAllDropdowns();
  }

  /* 下拉面板：先挪到屏幕外量一次尺寸，再按视口 clamp / 翻转定位。
     面板是 position: fixed（不随轨道滚动跑偏），所以定位要走行内 left/top。 */
  function toggleBpfDropdown(stage) {
    var dropdown = $('.d365-bpf-stage-dropdown', stage);
    if (!dropdown) { return; }
    var wasOpen = hasClass(dropdown, 'show');
    closeAllDropdowns(dropdown);
    if (wasOpen) { dropdown.classList.remove('show'); return; }

    dropdown.style.left = '-9999px';
    dropdown.style.top = '-9999px';
    dropdown.classList.add('show');
    var width = dropdown.offsetWidth, height = dropdown.offsetHeight;
    dropdown.classList.remove('show');

    var rect = stage.getBoundingClientRect();
    var left = Math.max(12, Math.min(rect.left, window.innerWidth - width - 12));
    var top = rect.bottom + 4;
    if (top + height > window.innerHeight - 12) {
      top = Math.max(12, rect.top - height - 4);
    }
    dropdown.style.left = left + 'px';
    dropdown.style.top = top + 'px';
    dropdown.classList.add('show');
  }

  /* ------------------------------------------------------- 表头列宽拖拽 */

  var drag = null;
  document.addEventListener('mousedown', function (e) {
    var th = up(e.target, '.d365-grid-table thead th, .d365-subgrid-table thead th');
    if (!th || th.cellIndex === 0) { return; }
    var rect = th.getBoundingClientRect();
    if (rect.right - e.clientX > 6) { return; }
    drag = { th: th, x: e.clientX, width: rect.width };
    e.preventDefault();
  });
  document.addEventListener('mousemove', function (e) {
    if (!drag) { return; }
    var width = Math.max(50, drag.width + (e.clientX - drag.x));
    drag.th.style.width = width + 'px';
  });
  document.addEventListener('mouseup', function () { drag = null; });

  /* ------------------------------------------------------------- 初始化 */

  /* 初始记录同样要触发一次 OnLoad：raw 脚本的 D365.onRecordLoad 不能等到
     第一次下钻才拿到记录。record 从窗体当前锚点回读，与回填口径一致。 */
  function fireInitialRecord(view) {
    var ws = $('.d365-form-workspace', view);
    if (!ws) { return; }
    var record = {};
    $$('[data-field]', ws).forEach(function (el) {
      if (up(el, '.d365-quick-view-form')) { return; }
      var name = el.getAttribute('data-field');
      if (!name || record[name] !== undefined) { return; }
      record[name] = uiValue(ws, name);
    });
    if (typeof CustomEvent === 'function') {
      view.dispatchEvent(new CustomEvent('d365:recordloaded',
        { bubbles: true, detail: { record: record, row: null } }));
    }
  }

  function init(root) {
    root = root || document;
    var first = $('.d365-view-content.active', root) || $('.d365-view-content', root);
    if (first) { first.classList.add('active'); }
    $$('.d365-grid-table, .d365-subgrid-table', root).forEach(updateStatus);
    // 单元格被截断时用原生 title 提示，不额外生成元素
    // （迷你表格也在内：它的列宽是固定的，窄屏下最容易截断）
    $$('.d365-grid-table td, .d365-subgrid-table td, .d365-dashboard-mini-table td',
       root).forEach(function (td) {
      if (td.scrollWidth > td.clientWidth + 1 && !td.title) { td.title = text(td); }
    });
    /* 初始记录同样要先过一遍联动规则：构建期只写规则，不写隐藏态。 */
    $$('.d365-form-workspace[data-ui-rules]', root).forEach(applyUiRules);
    /* 子网格初始行同样按父记录过滤，避免默认窗体显示别的记录的明细。 */
    $$('.d365-view-content', root).forEach(filterSubgrids);
    /* 初始窗体同样触发一次 OnLoad（raw 脚本的 D365.onRecordLoad）。 */
    $$('.d365-view-content', root).forEach(fireInitialRecord);
  }

  /* 视图里的 raw 脚本在解析期就会执行，那时真实实现还没内联到页面末尾。
     页面头部先装一个排队占位（window.D365.__queue），这里把真实函数换上去，
     再把解析期排队的调用补放——raw 脚本裸写 D365.* 不再依赖 DOMContentLoaded。 */
  var api = window.D365 || {};
  var impl = { init: init, showView: showView, closeAllDropdowns: closeAllDropdowns,
               fillField: fillField, applyUiRules: applyUiRules,
               setValue: setValue, setReadOnly: setReadOnly,
               onChange: onChange, onRecordLoad: onRecordLoad };
  Object.keys(impl).forEach(function (name) { api[name] = impl[name]; });
  window.D365 = api;
  var queued = api.__queue || [];
  api.__queue = [];
  queued.forEach(function (call) {
    var fn = api[call[0]];
    if (typeof fn === 'function') { fn.apply(null, call[1]); }
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { init(); });
  } else {
    init();
  }
})();
