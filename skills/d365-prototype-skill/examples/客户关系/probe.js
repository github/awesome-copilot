window.alert = function () {};   /* 无头模式下 alert 会永久阻塞，第一行必须掐掉 */
(function () {
  var out = [], done = false;

  function say(name, ok, extra) {
    out.push('PROBE::' + name + '=' + (ok ? 'OK' : 'FAIL')
             + (extra === undefined ? '' : ' [' + extra + ']'));
    /* 每说一条就落一次 DOM：中途抛错时前面的结论不会丢 */
    var box = document.getElementById('probe-out');
    if (!box) {
      box = document.createElement('div');
      box.id = 'probe-out';
      document.body.appendChild(box);
    }
    /* 换行不能用竖线：PROBE:: 的抓取正则到 `|` 就断，一条结论会被切成两半 */
    box.textContent = out.join('\n');
  }
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) {
    return Array.prototype.slice.call((r || document).querySelectorAll(s));
  }
  function txt(node) { return node ? node.textContent.trim() : '(缺失)'; }
  function hasCls(el, c) { return !!el && el.classList.contains(c); }
  function activeId() { var v = $('.d365-view-content.active'); return v ? v.id : '(无)'; }
  function dbl(el) { el.dispatchEvent(new MouseEvent('dblclick', { bubbles: true })); }
  /* SVG 元素没有 .click()（那是 HTMLElement 的方法），图标一律走事件派发。
     cancelable 必须给：真实点击是可取消的，运行期用 preventDefault 掐掉
     「<label> 把方块上的点击转发给 <input>」那一步——事件不可取消时
     preventDefault 是空操作，测出来的样子与用户看到的不是一回事 */
  function click(el) {
    el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
  }

  /* 样式断言：**类名在 ≠ 样式生效**。凡「显隐 / 颜色」类断言一律读计算样式，
     不看类名——CSS 权重压过类名的坑正是这么漏过去的。 */
  function disp(el) { return el ? getComputedStyle(el).display : '(无)'; }
  function color(el) { return el ? getComputedStyle(el).backgroundColor : '(无)'; }
  /* 按可见性取第一个：BPF 下拉常驻在 DOM 里（display:none），
     字段控件的同名字段在「BPF 下拉 / 页头 / 页签」各有一份，
     不带可见性过滤就会选到隐藏的那一份，断言测的是看不见的东西。 */
  function vis(sel, root) {
    var list = $$(sel, root);
    for (var i = 0; i < list.length; i++) {
      if (list[i].getClientRects().length) { return list[i]; }
    }
    return null;
  }
  function px(el) { return el ? el.getBoundingClientRect().width : 0; }
  function hx(el) { return el ? el.getBoundingClientRect().height : 0; }
  function state(s) {
    return hasCls(s, 'completed') ? 'C' : (hasCls(s, 'active') ? 'A' : '-');
  }
  function states(list) { return list.map(state).join(''); }

  function run() {
    if (done) { return; }
    done = true;

    /* 1. 引导 */
    say('boot', !!window.D365, 'active=' + activeId());

    /* 2. 构建期状态：规则命中的初始记录 → Warning Bar 常显 + 按钮禁用 */
    say('rule-warnbar', hasCls($('#view-accounts-detail .d365-message-bar'), 'show'));
    say('rule-disable', $('#submit-approval').hasAttribute('disabled'),
        'class=' + $('#submit-approval').className);

    /* 3. 列表行双击 → 明细视图回填（含选项集与金额格式） */
    var rows = $$('#view-accounts .d365-grid-table tbody tr');
    say('accounts-rows', rows.length === 7, rows.length + ' 行');
    var want = txt(rows[1].children[1]);
    dbl(rows[1]);
    var detail = $('#view-accounts-detail');
    say('drilldown', activeId() === 'view-accounts-detail', 'active=' + activeId());
    say('fill-title', txt($('.d365-record-title', detail)) === want,
        txt($('.d365-record-title', detail)) + ' / 期望 ' + want);
    say('fill-picklist',
        txt(vis('[data-field="new_geography"] .d365-optionset-value', detail)) === '中国',
        txt(vis('[data-field="new_geography"] .d365-optionset-value', detail)));
    say('fill-money', (vis('input[data-field="new_terminalscale"]', detail) || {}).value === '68,000,000.00',
        (vis('input[data-field="new_terminalscale"]', detail) || {}).value);
    say('warnbar-static', hasCls($('.d365-message-bar', detail), 'show'),
        '构建期快照，运行期不重算');

    /* 4. Tab 切换 */
    var tabs = $$('#view-accounts-detail .d365-tab[data-target]');
    tabs[2].click();
    var ok = $('#tab-accounts-3').classList.contains('active')
      && $$('#view-accounts-detail .d365-form-body.active').length === 1;
    tabs[0].click();
    say('tab-switch', ok, '第三个 Tab');

    /* 5. 选项集：开 → 选 → 关（data-field 在表头 / 控件 / QVF 里各有一处，
       选择器必须带控件类名，否则会选到表头那个 span） */
    var box = $('#view-accounts-detail .d365-control-optionset[data-field="new_geography"]');
    $('.d365-optionset-input', box).click();
    var dd = $('.d365-optionset-dropdown', box);
    say('optionset-open', dd.classList.contains('show'));
    var opts = $$('.d365-optionset-option', dd);
    opts[2].click();
    say('optionset-pick',
        txt($('.d365-optionset-value', box)) === '欧洲'
        && !dd.classList.contains('show')
        && opts[2].classList.contains('selected'),
        txt($('.d365-optionset-value', box)));

    /* 6. 时间线：展开 → 写 → 保存（克隆 <template> 骨架） */
    var tl = $('#view-accounts-detail .d365-timeline');
    var before = $$('.d365-timeline-item', tl).length;
    $('.d365-timeline-input-box', tl).click();
    say('timeline-open', $('.d365-timeline-editor', tl).classList.contains('show'));
    $('.d365-timeline-editor textarea', tl).value = '探针写入的跟进记录';
    $('[data-action="timeline-save"]', tl).click();
    var items = $$('.d365-timeline-item', tl);
    var newest = items[0];               /* 新条目插在最前（与真实 D365 一致） */
    say('timeline-save', items.length === before + 1
        && txt(newest).indexOf('探针写入的跟进记录') >= 0
        && !!$('svg.d365-timeline-icon', newest),
        before + ' -> ' + items.length + ' 条，最新=' + txt($('.d365-timeline-title', newest)));
    say('timeline-collapsed', !$('.d365-timeline-editor', tl).classList.contains('show'));

    /* 7. BPF —— 构建期定「谁已完成、谁的字段锁死」，运行期只切类名。
       三条只有运行时才验得了的性质：对勾常驻靠 CSS 显形、页脚按钮靠类名露脸、
       固定在视口内的下拉面板。 */
    var bpf = $('#view-accounts-detail .d365-bpf');
    var st = $$('.d365-bpf-stage', bpf);
    var labels = $$('.d365-bpf-stage-label', bpf).map(txt);
    say('bpf-shape',
        st.length === 6
        && $$('.d365-bpf-diamond', bpf).length === 6
        && $$('.d365-bpf-diamond .d365-icon', bpf).length === 6
        && txt($('.d365-bpf-process-name', bpf)) === '客户生命周期管理'
        && labels.join('/') === '准入评估/信用评估/合作洽谈/合同签署/持续服务/续约评估',
        st.length + ' 阶段 / ' + labels.join('/'));
    say('bpf-initial',
        states(st) === 'CCA---'
        && $('.d365-bpf-track', bpf).getAttribute('data-active-stage') === '3',
        states(st) + ' 初始阶段=' + $('.d365-bpf-track', bpf).getAttribute('data-active-stage'));
    var check1 = $('.d365-bpf-stage[data-stage="1"] .d365-bpf-diamond .d365-icon', bpf);
    var check3 = $('.d365-bpf-stage[data-stage="3"] .d365-bpf-diamond .d365-icon', bpf);
    say('bpf-check-css', disp(check1) === 'block' && disp(check3) === 'none',
        '已完成=' + disp(check1) + ' 当前=' + disp(check3));
    var lockEl = $('.d365-bpf-stage[data-stage="1"] input[data-field="new_geography"]', bpf);
    var liveEl = $('.d365-bpf-stage[data-stage="3"] input[data-field="new_targetmargin"]', bpf);
    say('bpf-readonly-split',
        !!lockEl && lockEl.readOnly && hasCls(lockEl, 'locked') && !!liveEl && !liveEl.readOnly,
        '已完成阶段 locked=' + (!!lockEl && lockEl.readOnly)
        + ' 当前阶段 locked=' + (!!liveEl && liveEl.readOnly));

    /* 未来阶段的页脚：一个按钮都不露脸（三个按钮仍然常驻 DOM） */
    var s5 = st[4], dd5 = $('.d365-bpf-stage-dropdown', s5);
    click(s5);
    say('bpf-footer-future',
        hasCls(dd5, 'show') && disp($('.d365-bpf-stage-dropdown-footer', s5)) === 'none'
        && $$('button', dd5).length === 3
        && $$('button', dd5).every(function (b) { return disp(b) === 'none'; }),
        '三个常驻按钮全部 display:none');
    click(s5);

    /* 当前阶段的页脚 + 面板定位（position:fixed，必须自己 clamp 进视口） */
    var s3 = st[2], dd3 = $('.d365-bpf-stage-dropdown', s3);
    click(s3);
    var r3 = dd3.getBoundingClientRect();
    say('bpf-dropdown-open',
        hasCls(dd3, 'show') && Math.round(r3.width) === 360
        && r3.top >= 0 && r3.left >= 0
        && r3.right <= window.innerWidth + 1 && r3.bottom <= window.innerHeight + 1,
        Math.round(r3.left) + ',' + Math.round(r3.top) + ' ' + Math.round(r3.width)
        + 'x' + Math.round(r3.height) + ' 视口 ' + window.innerWidth + 'x' + window.innerHeight);
    /* 页脚是 flex 容器，它的子按钮被 blockify：CSS 写 inline-block、算出来是 block。
       断言只能认**算出来的样子**，照抄 CSS 字面值就会在这里挂。 */
    say('bpf-footer-active',
        disp($('.d365-bpf-stage-dropdown-footer', s3)) === 'flex'
        && disp($('.d365-bpf-next-stage-btn', s3)) === 'block'
        && disp($('.d365-bpf-finish-btn', s3)) === 'none'
        && disp($('.d365-bpf-set-active-btn', s3)) === 'none',
        '下一阶段=' + disp($('.d365-bpf-next-stage-btn', s3)));

    /* 进阶：只切类名，新阶段的对勾靠 CSS 显形（运行期一个节点都不新建） */
    click($('.d365-bpf-next-stage-btn', s3));
    say('bpf-advance',
        states(st) === 'CCCA--' && !hasCls(dd3, 'show') && disp(check3) === 'block',
        states(st) + ' 第三阶段对勾=' + disp(check3));
    click(st[3]);
    click($('.d365-bpf-next-stage-btn', st[3]));
    click(st[4]);
    click($('.d365-bpf-next-stage-btn', st[4]));
    say('bpf-to-last', states(st) === 'CCCCCA', states(st));

    /* 最后一阶段：页脚把「下一阶段」换成「完成」 */
    var s6 = st[5], dd6 = $('.d365-bpf-stage-dropdown', s6);
    click(s6);
    say('bpf-footer-last',
        disp($('.d365-bpf-next-stage-btn', s6)) === 'none'
        && disp($('.d365-bpf-finish-btn', s6)) === 'block',
        '下一阶段=' + disp($('.d365-bpf-next-stage-btn', s6))
        + ' 完成=' + disp($('.d365-bpf-finish-btn', s6)));
    click($('.d365-bpf-finish-btn', s6));
    var checks = $$('.d365-bpf-diamond .d365-icon', bpf).map(disp);
    say('bpf-finish',
        states(st) === 'CCCCCC' && !hasCls(dd6, 'show')
        && checks.every(function (d) { return d === 'block'; }),
        states(st) + ' 对勾=' + checks.join(','));

    /* 已完成阶段 → 设为可用：它之前的补勾、之后的退回未开始 */
    var s1 = st[0];
    click(s1);
    say('bpf-setactive-btn', disp($('.d365-bpf-set-active-btn', s1)) === 'block');
    click($('.d365-bpf-set-active-btn', s1));
    say('bpf-setactive', states(st) === 'A-----', states(st));

    /* 8. 自定义页面弹窗：遮罩与 ESC 都不得关闭，只认 X 与页脚按钮；
       打开它的命令栏按钮按 data-custom-page 认领目标。 */
    var page = $('#custompage-customerclass');
    say('dialog-closed', !!page && !hasCls(page, 'show'));
    say('dialog-anchor',
        $('#configure-customerclass').getAttribute('data-custom-page') === 'custompage-customerclass');
    click($('#configure-customerclass'));
    var pr = page.getBoundingClientRect();
    say('dialog-open',
        hasCls(page, 'show') && pr.width > 0 && disp($('.d365-custom-page-dialog', page)) === 'flex',
        Math.round(pr.width) + 'x' + Math.round(pr.height));
    say('dialog-content',
        $$('.d365-custom-page-body .d365-field', page).length === 2
        && $$('.d365-setting-card', page).length === 2
        && $$('.d365-setting-card input[type="checkbox"]', page).every(function (c) {
             return !c.hasAttribute('checked'); }),
        '字段 2 / 设置卡片 2');
    click(page);                                   /* 点遮罩：不得关闭 */
    say('dialog-backdrop-keeps', hasCls(page, 'show'));
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    say('dialog-esc-keeps', hasCls(page, 'show'));
    click($('.d365-custom-page-close', page));
    say('dialog-close-x', !hasCls(page, 'show'));

    var said = [];
    window.alert = function (m) { said.push(m); };
    click($('#configure-customerclass'));
    click($('.d365-custom-page-btn-primary', page));
    say('dialog-confirm',
        !hasCls(page, 'show') && said.length === 1 && said[0] === '客户分类规则已保存！',
        said.join('/'));

    /* 9. 站点地图切视图 + 活动明细的日期选择器 */
    $('.d365-sitemap-item[data-view="view-activities"]').click();
    say('sitemap-nav', activeId() === 'view-activities', activeId());
    dbl($$('#view-activities tbody tr')[0]);
    say('activities-drilldown', activeId() === 'view-activities-detail', activeId());
    var dp = $('#view-activities-detail .d365-control-datepicker');
    var value = txt($('.d365-datepicker-value', dp));
    $('.d365-datepicker-input', dp).click();
    var dpdd = $('.d365-datepicker-dropdown', dp);
    var filled = $$('.d365-datepicker-day', dp)
      .filter(function (c) { return c.textContent.trim() !== ''; }).length;
    say('datepicker-open', dpdd.classList.contains('show'));
    say('datepicker-render',
        txt($('.d365-datepicker-month', dp)) === '2026 年 10 月' && filled === 42,
        txt($('.d365-datepicker-month', dp)) + ' / ' + filled + ' 格');
    var sel = $('.d365-datepicker-day.selected', dp);
    say('datepicker-current', txt(sel) === '20' && sel.getAttribute('data-day') === value.slice(0, 10),
        '选中格=' + txt(sel) + ' 取值=' + value);
    $('.d365-datepicker-day[data-day="2026-10-27"]', dp).click();
    say('datepicker-pick', txt($('.d365-datepicker-value', dp)) === '2026-10-27'
        && !dpdd.classList.contains('show'), txt($('.d365-datepicker-value', dp)));

    /* 9b. 日期面板和查找面板同一套固定件（2026-10-16 用户裁定）：滚的是中间那
           42 格月历（.d365-datepicker-grid），表头的月份/翻月、表尾的「今天」都不跟着跑。
           日期面板天然 246px，900 高的窗口里根本碰不到滚动，所以行内把内容区压到 320px
           逼出压缩——压矮走的是运行期同一条路（行内 max-height 落在面板上，面板是
           flex 纵列，差额由中间那一区吸收），压矮压的也是中间那一区、不是固定件。 */
    var dbody = $('#view-activities-detail .d365-form-body.active');
    var dpp = $('.d365-datepicker-dropdown', dp);
    var dgrid = $('.d365-datepicker-grid', dp);
    var dhdr = $('.d365-datepicker-header', dp);
    var dftr = $('.d365-datepicker-footer', dp);
    var dday = $('.d365-datepicker-day', dp);
    /* 先原样开一次，记下固定件与面板的自然尺寸——压矮之后它们都得原样还在 */
    click($('.d365-datepicker-input', dp));
    var nPanel = dpp.getBoundingClientRect().height;
    var nHead = dhdr.getBoundingClientRect().height;
    var nFoot = dftr.getBoundingClientRect().height;
    click($('.d365-datepicker-input', dp));
    dbody.style.flexGrow = '0';
    dbody.style.height = '320px';
    var dclip = dbody.getBoundingClientRect();
    /* 控件挪到容器底上方 190px：够它压矮（保底加固定件约 150px），不够它原样铺开 246px */
    dbody.scrollTop += dp.getBoundingClientRect().bottom - (dclip.bottom - 190);
    click($('.d365-datepicker-input', dp));
    var dpr = dpp.getBoundingClientRect();
    var dhH = dhdr.getBoundingClientRect().height, dfH = dftr.getBoundingClientRect().height;
    say('datepicker-compressed-keeps-chrome',
        hasCls(dpp, 'show') && dpr.height < nPanel && dpr.height < 250
        && dpr.bottom <= dclip.bottom + 1 && dpr.top >= dclip.top - 1
        && dpp.scrollHeight <= dpp.clientHeight + 1
        && !!dgrid && dgrid.scrollHeight > dgrid.clientHeight + 1
        && dgrid.clientHeight >= 70
        && Math.abs(dhH - nHead) < 0.5 && Math.abs(dfH - nFoot) < 0.5,
        '面板 ' + Math.round(nPanel) + ' → ' + Math.round(dpr.height) + 'px / 面板自身 '
        + dpp.scrollHeight + ':' + dpp.clientHeight + ' / 月历区 '
        + (dgrid ? dgrid.clientHeight + 'px 装 ' + dgrid.scrollHeight + 'px' : '(缺失)')
        + ' / 固定件 ' + Math.round(nHead) + '+' + Math.round(nFoot)
        + ' → ' + Math.round(dhH) + '+' + Math.round(dfH)
        + ' / 下方空间 ' + Math.round(dclip.bottom - dp.getBoundingClientRect().bottom));
    var dh0 = dhdr.getBoundingClientRect(), df0 = dftr.getBoundingClientRect();
    var dd0 = dday.getBoundingClientRect().top;
    if (dgrid) { dgrid.scrollTop = 40; }
    var ddh = dhdr.getBoundingClientRect().top - dh0.top;
    var ddf = dftr.getBoundingClientRect().top - df0.top;
    var ddd = dday.getBoundingClientRect().top - dd0;
    if (dgrid) { dgrid.scrollTop = 0; }
    say('datepicker-chrome-fixed-on-scroll',
        Math.abs(ddh) < 1 && Math.abs(ddf) < 1 && ddd < -10,
        '月历滚 40px：表头挪 ' + Math.round(ddh) + 'px / 表尾挪 ' + Math.round(ddf)
        + 'px / 首格挪 ' + Math.round(ddd) + 'px');
    click($('.d365-datepicker-input', dp));          /* 关掉，别影响后面 */
    dbody.style.height = '';
    dbody.style.flexGrow = '';
    dbody.scrollTop = 0;

    /* 10. 首列复选框 + 返回栈。
       这一节按**用户真能点出来的路径**点：方块是 <span>（<input> 被样式库压成
       0×0，鼠标点不到它），格子空白是 <td>。程序化 input.click() 那条假路径
       测不出「点方块勾不上」这个缺陷——它就是这么漏过去的：
       <label> 会把方块上的点击转发给被标的 <input>，同一个点击被处理两遍。 */
    var tbl = $('#view-activities .d365-grid-table');
    var trs = $$('tbody tr', tbl);
    function rowBox(tr) { return $('input[type="checkbox"]', tr); }
    function rowState(tr) {
      var b = rowBox(tr);
      return 'selected=' + hasCls(tr, 'selected') + ' checked=' + (b ? b.checked : '?');
    }
    function picked() { return $$('tbody tr.selected', tbl).length; }
    function barEl() { return $('#view-activities .d365-grid-status-bar'); }
    function barText() { return txt(barEl()); }
    /* 状态栏形态两条路径一致：构建期写死的「行: 3」常驻，选中时在它后面追加
       一个「已选定: N」，清空后那一个 span 整个消失（不是留个空壳） */
    function barSays(n) {
      var spans = $$('span', barEl());
      if (!/行\s*:\s*\d/.test(barText())) { return false; }
      var seg = spans.length > 1 ? spans[1].textContent.replace(/\s+/g, ' ').trim() : '';
      return n === 0 ? spans.length === 1 && !/已选定/.test(barText())
                     : new RegExp('^已选定:\\s*' + n + '$').test(seg);
    }
    function clearAll() {
      $$('tbody tr.selected', tbl).forEach(function (tr) { click($('.d365-checkmark', tr)); });
    }
    var headMark = $('thead .d365-checkmark', tbl);
    var headBox = $('thead input[type="checkbox"]', tbl);
    click($('.d365-checkmark', trs[0]));
    say('check-mark-selects', hasCls(trs[0], 'selected') && rowBox(trs[0]).checked && barSays(1),
        rowState(trs[0]) + '，' + barText());
    click($('.d365-checkmark', trs[0]));
    say('check-mark-untoggles', !hasCls(trs[0], 'selected') && !rowBox(trs[0]).checked && barSays(0),
        rowState(trs[0]));
    click($('.d365-checkbox-container', trs[1]).parentNode);       /* 格子空白，不是方块 */
    say('check-cell-selects', hasCls(trs[1], 'selected') && rowBox(trs[1]).checked && barSays(1),
        rowState(trs[1]));

    /* 逐行勾选 → 表头「全选」方块同步：全勾上才算勾上（样式库没有半选态） */
    clearAll();
    var partialOk = true;
    $$('tbody .d365-checkmark', tbl).forEach(function (m) {
      click(m);
      if (picked() < trs.length && headBox.checked) { partialOk = false; }
    });
    say('check-head-sync',
        partialOk && picked() === trs.length && headBox.checked,
        '逐行勾完 ' + picked() + '/' + trs.length + '，表头=' + headBox.checked);

    clearAll();
    click(headMark);
    var allOn = picked() === trs.length && headBox.checked;
    click(headMark);
    say('check-head-all-none',
        allOn && picked() === 0 && !headBox.checked && barSays(0),
        '全选后 ' + trs.length + '/' + trs.length + '，再点后选中 ' + picked() + '，' + barText());

    /* 复选框那一列的列头只有方块能点：点它的空白处不许点亮排序指示器、
       也不许改变勾选状态（那一列没有可排序的实体字段） */
    clearAll();
    click($('.d365-checkmark', trs[0]));
    var sortBefore = $$('th.d365-th-sorted', tbl).length;
    click($('thead .d365-checkbox-container', tbl).parentNode);
    say('check-head-nosort',
        $$('th.d365-th-sorted', tbl).length === 0 && sortBefore === 0 && picked() === 1,
        '排序指示器 ' + $$('th.d365-th-sorted', tbl).length + ' 个，选中 ' + picked());
    clearAll();

    $('#view-activities-detail .d365-command-back-btn').click();
    say('back', activeId() === 'view-activities', activeId());

    /* 11. 仪表板（渲染器产出，不再走 rawViews 逃生舱）：
       六类卡片的几何量按数据算出来，所以断言量的是**算出来的样子**。 */
    $('.d365-sitemap-item[data-view="view-dashboard"]').click();
    var dash = $('#view-dashboard .d365-dashboard-container');
    say('dashboard-view', activeId() === 'view-dashboard' && !!dash, activeId());
    say('dashboard-grid',
        hasCls(dash, 'd365-dash-3col')
        && $$('.d365-dashboard-card, .d365-dashboard-stat-card', dash).length === 8
        && $$('.d365-dashboard-stat-card', dash).length === 3
        && $$('[class*="d365-dash-span-"]', dash).length === 8,
        $$('.d365-dashboard-card, .d365-dashboard-stat-card', dash).length + ' 张卡');
    var sv = $$('.d365-dashboard-stat-value', dash).map(txt);
    say('dashboard-stats',
        sv.length === 3 && sv[0] === '7' && /43,200,000/.test(sv[1]) && sv[2] === '6'
        && $$('.d365-dashboard-stat-caption', dash).length === 1,
        sv.join(' / '));

    /* 漏斗 7 阶段：宽度逐位等于规范表 96/84/72/60/48/36/24，色标与阶段同色 */
    var fs = $$('.d365-funnel-stage', dash);
    var fw = px(fs[0].parentNode);
    var want = [96, 84, 72, 60, 48, 36, 24];
    var got = fs.map(function (el) { return px(el) / fw * 100; });
    var dots = $$('.d365-funnel-legend-dot', dash);
    say('dashboard-funnel',
        fs.length === 7 && got.every(function (p, i) { return Math.abs(p - want[i]) < 1.5; })
        && dots.length === 7
        && dots.every(function (d, i) { return color(d) === color(fs[i]); }),
        got.map(function (p) { return Math.round(p); }).join('/'));

    /* 堆叠柱：最高一柱 200px，其余按金额等比；Y 轴 5 刻度取整到 ¥8M */
    var grp = $$('.d365-stacked-bar-group', dash);
    var sums = grp.map(function (g) {
      return $$('.d365-stacked-bar-segment', g).reduce(function (a, s) { return a + hx(s); }, 0);
    });
    var yl = $$('.d365-stacked-bar-yaxis-label', dash);
    say('dashboard-stacked',
        grp.length === 4
        && grp.every(function (g) { return $$('.d365-stacked-bar-segment', g).length === 4; })
        && yl.length === 5 && txt(yl[0]) === '¥8M'
        && Math.abs(sums[0] - 100) <= 2 && Math.abs(sums[3] - 200) <= 2,
        sums.map(function (n) { return Math.round(n); }).join('/') + 'px 轴顶=' + txt(yl[0]));

    /* 饼图：conic-gradient 行内写法 + 末段收在 100%，图例的 (n) 是条数 */
    var pie = $('.d365-mock-pie', dash);
    var bg = pie ? getComputedStyle(pie).backgroundImage : '';
    var lg = $$('.d365-chart-legend .d365-legend-item', dash);
    say('dashboard-pie',
        /conic-gradient/.test(bg) && bg.indexOf('0%') >= 0 && bg.indexOf('100%') >= 0
        && lg.length === 4 && txt(lg[0]) === '中国 (4)' && txt(lg[1]) === '亚太 (1)',
        lg.map(txt).join(' / '));

    /* 条形：最长条 100%，宽度与计数成正比；分类顺序 = 字段表 optionlist 的顺序，
       不是配置里数据行的顺序（扫描插画的坑：按自己写数据的顺序去数就对不上） */
    var bars = $$('.d365-bar', dash);
    var bw = px($('.d365-bar-wrapper', dash));
    var bpc = bars.map(function (b) { return px(b) / bw * 100; });
    say('dashboard-bar',
        bars.length === 5 && Math.abs(bpc[1] - 100) < 1.5 && Math.abs(bpc[0] - 50) < 1.5
        && bpc.every(function (p) { return Math.abs(p - 50) < 1.5 || Math.abs(p - 100) < 1.5; })
        && $$('.d365-bar-label', dash).map(txt).join('/') === '领英/展会/官网/转介绍/其他',
        $$('.d365-bar-label', dash).map(txt).join('/') + ' → '
        + bpc.map(function (p) { return Math.round(p); }).join('/'));

    /* 迷你表格：首列真有蓝链样式（类名在 ≠ 生效）、点得动、且不污染别处的状态栏 */
    var mt = $('.d365-dashboard-mini-table', dash);
    var bar0 = $('#view-accounts .d365-grid-status-bar span');
    var keep = txt(bar0);
    say('dashboard-minitable',
        !!mt && mt.getAttribute('data-entity') === 'accounts'
        && mt.getAttribute('data-form') === 'view-accounts-detail'
        && $$('tbody tr', mt).length === 5
        && $$('td.d365-link-cell', mt).length === 5
        && getComputedStyle($$('td', mt)[0]).color === 'rgb(0, 120, 212)',
        '5 行 / 首列色 ' + (mt ? getComputedStyle($$('td', mt)[0]).color : '(无)'));
    click($$('tbody tr', mt)[1].children[1]);
    say('minitable-nostatus', keep === '行: 7' && txt(bar0) === keep,
        keep + ' -> ' + txt(bar0));
    var mrow = $$('tbody tr', mt)[0];
    var mwant = txt(mrow.children[0]);
    click(mrow.children[0]);
    say('minitable-drilldown',
        activeId() === 'view-accounts-detail'
        && txt($('#view-accounts-detail .d365-record-title')) === mwant,
        activeId() + ' / ' + txt($('#view-accounts-detail .d365-record-title')));

    /* 12. 表单查找字段 + 必填查找 + QVF */
    $('.d365-sitemap-item[data-view="view-leads"]').click();
    dbl($$('#view-leads tbody tr')[0]);
    var ld = $('#view-leads-detail');
    say('leads-drilldown',
        activeId() === 'view-leads-detail'
        && txt($('.d365-record-title', ld)) === '华南益生菌软糖代工意向',
        activeId() + ' / ' + txt($('.d365-record-title', ld)));

    var lkInput = $('input[data-field="new_dealer"]', ld);   /* data-field 在输入框上 */
    var lkdd = $('.d365-lookup-dropdown', lkInput.closest('.d365-control-lookup'));
    say('lookup-value', lkInput.value === '仙乐健康科技股份有限公司', lkInput.value);
    click(lkInput);
    say('lookup-open', lkdd.classList.contains('show'));
    var cands = $$('.d365-lookup-item', lkdd);
    say('lookup-candidates', cands.length >= 2 && !!$('.d365-lookup-item-detail', cands[1])
        && !!$('.d365-lookup-expand-caret', cands[1]),
        cands.length + ' 个候选');
    click($('.d365-lookup-expand-caret', cands[1]));
    say('lookup-expand', cands[1].classList.contains('expanded'));
    click(cands[1]);
    say('lookup-pick',
        lkInput.value === txt($('.d365-lookup-item-title', cands[1]))
        && !lkdd.classList.contains('show'), lkInput.value);

    $('.d365-sitemap-item[data-view="view-opportunities"]').click();
    dbl($$('#view-opportunities tbody tr')[0]);
    var req = $('#view-opportunities-detail [data-field="new_customer"]');
    var reqField = req ? req.closest('.d365-field') : null;
    say('required-lookup', !!reqField && !!$('.d365-field-required', reqField));
    var qvfVals = $$('#view-opportunities-detail .d365-quick-view-field-value');
    say('qvf-filled',
        qvfVals.length > 0 && qvfVals.every(function (v) {
          return txt(v) !== '' && txt(v) !== '-';
        }),
        qvfVals.map(txt).join(' / '));

    /* 13. 数值输入：只收数字 / 小数点 / 前导负号；编辑中也保持标准格式，
           超出精度的小数位直接卡住（第 p+1 位打不进来、光标原地不动）。
           enter/leave 模拟「粘贴 / 敲完一串」与「失焦」：真实用户的每次改动
           都会派 input，收笔派 focusout（blur 不冒泡，运行期只能委托它）。 */
    function enter(el, text) { el.value = text; el.dispatchEvent(new Event('input', { bubbles: true })); }
    function leave(el) { el.dispatchEvent(new Event('focusout', { bubbles: true })); }

    /* 上一步停在商机明细：数值控件要取「可见的那一份」，先切到账号明细 */
    $('.d365-sitemap-item[data-view="view-accounts"]').click();
    dbl($$('#view-accounts tbody tr')[0]);
    var acc = $('#view-accounts-detail');
    var moneyEl = vis('input[data-field="new_terminalscale"]', acc);
    var decEl = vis('input[data-field="new_targetmargin"]', acc);
    var intEl = vis('input[data-field="new_employeecount"]', acc);
    var box = moneyEl && moneyEl.closest('.d365-input-currency');
    var prefix = box && $('.d365-currency-prefix', box);
    var pr = prefix && prefix.getBoundingClientRect();
    var ir = moneyEl && moneyEl.getBoundingClientRect();
    say('money-prefix-left',
        !!prefix && txt(prefix) === '¥' && pr.right <= ir.left + 1
        && pr.left >= box.getBoundingClientRect().left - 1
        && moneyEl.value.indexOf('¥') < 0,
        prefix ? ('¥ 右沿 ' + Math.round(pr.right) + ' / 输入框左沿 ' + Math.round(ir.left))
               : '(没有前缀元素)');

    var numericEls = $$('.d365-input-decimal, .d365-input-integer').concat($$('.d365-input-currency input'));
    say('numeric-decimals-attr',
        numericEls.length >= 10 && numericEls.every(function (el) {
          return el.hasAttribute('data-decimals');
        }),
        numericEls.length + ' 个数值控件');

    enter(moneyEl, 'abc1,234.5.6x');       /* 脏串：字母 + 双小数点 + 千分号 */
    say('numeric-strip-junk', moneyEl.value === '1,234.56', moneyEl.value);
    enter(moneyEl, '-1234.5');
    say('numeric-leading-minus', moneyEl.value === '-1,234.5', moneyEl.value);
    enter(moneyEl, '12-34');               /* 负号只认最前面那一个 */
    say('numeric-minus-only-leading', moneyEl.value === '1,234', moneyEl.value);

    enter(moneyEl, '2999');
    say('numeric-live-group', moneyEl.value === '2,999', moneyEl.value);
    leave(moneyEl);
    say('numeric-blur-precision', moneyEl.value === '2,999.00', moneyEl.value);
    moneyEl.dispatchEvent(new Event('focus'));
    say('numeric-focus-keeps-commas', moneyEl.value === '2,999.00', moneyEl.value);

    enter(decEl, '1234.567');              /* 第 3 位小数超精度：直接卡住，光标停在末尾 */
    say('decimal-live-cap', decEl.value === '1,234.56' && decEl.selectionStart === 8,
        decEl.value + ' 光标 ' + decEl.selectionStart);
    leave(decEl);
    say('decimal-blur-keeps-cap', decEl.value === '1,234.56', decEl.value);
    decEl.value = '1.239';                 /* 逃生舱来源（绕过击键）：收笔仍按精度舍入 */
    leave(decEl);
    say('decimal-commit-rounds-raw', decEl.value === '1.24', decEl.value);

    enter(intEl, '12.5');                  /* 整数眼里小数点与字母同级 */
    say('integer-no-dot', intEl.value === '125', intEl.value);

    enter(moneyEl, '-');
    leave(moneyEl);
    say('numeric-lone-minus-clears', moneyEl.value === '', '[' + moneyEl.value + ']');
    enter(moneyEl, '');
    leave(moneyEl);
    say('numeric-empty-stays-empty', moneyEl.value === '', '[' + moneyEl.value + ']');

    enter(moneyEl, '9999.995');            /* 超精度位打不进来，也就不存在进位 */
    leave(moneyEl);
    say('numeric-cap-no-carry', moneyEl.value === '9,999.99', moneyEl.value);

    /* 光标钉在同一个数字后面：千分号被插入 / 删掉也不带着光标跑 */
    moneyEl.value = '1,9234';
    moneyEl.setSelectionRange(3, 3);
    moneyEl.dispatchEvent(new Event('input', { bubbles: true }));
    say('numeric-caret-stays', moneyEl.value === '19,234' && moneyEl.selectionStart === 2,
        moneyEl.value + ' 光标 ' + moneyEl.selectionStart);

    /* 14. 区域选择器 */
    $('.d365-area-selector').click();
    say('area-dropdown', $('.d365-area-dropdown').classList.contains('show'));

    /* 15. Tab 内容区的外观与下拉面板的落点：
           内容区不画外边框、滚动条位提前预留、下拉最高 250px、下方放不下翻到输入框上方，
           而且**不管翻不翻、放不放得下，面板都得整块落在容器里**（放不下就在面板内滚）；
           查找面板里滚的是中间那一区 items，header/footer 是固定件、不跟着跑。
           断言一律量几何——「声明了 max-height」不算数，量出来的高度才算。
           面板是绝对定位的：它每往下探一像素，滚动容器的可滚动区域就长一像素，
           Tab 区往下扩、右边冒滚动条，正是这么来的。 */
    var body = $('#view-accounts-detail .d365-form-body.active');
    var bs = getComputedStyle(body);
    var bb = body.getBoundingClientRect();
    body.scrollTop = 0;
    say('formbody-no-border',
        bs.borderTopWidth === '0px' && bs.borderLeftWidth === '0px'
        && bs.borderRightWidth === '0px' && bs.borderBottomWidth === '0px',
        '上 ' + bs.borderTopWidth + ' / 左 ' + bs.borderLeftWidth
        + ' / 右 ' + bs.borderRightWidth + ' / 下 ' + bs.borderBottomWidth);
    say('scrollbar-gutter-stable',
        bs.scrollbarGutter === 'stable' && body.offsetWidth - body.clientWidth >= 15,
        'gutter=' + bs.scrollbarGutter + '，右侧预留 '
        + (body.offsetWidth - body.clientWidth) + 'px');

    /* 15a. 上方控件（下方空间够）：往下开，高度封顶 250，整块落在容器里。
           控件一律在**当前激活的 body 里**找：同名字段在别的 Tab 里还有一份，
           从整个视图里 querySelector 会选到隐藏的那份，量出来全是 0。 */
    var geo = $('.d365-control-optionset[data-field="new_geography"]', body);
    click($('.d365-optionset-input', geo));
    var gdd = $('.d365-optionset-dropdown', geo);
    var gr = gdd.getBoundingClientRect(), gh = geo.getBoundingClientRect();
    say('dropdown-down-when-room',
        !gdd.classList.contains('drop-up') && gr.top >= gh.bottom - 1
        && parseFloat(getComputedStyle(gdd).maxHeight) === 250,
        '面板顶 ' + Math.round(gr.top) + ' / 输入框底 ' + Math.round(gh.bottom)
        + ' / 下方空间 ' + Math.round(bb.bottom - gh.bottom)
        + ' / max-height ' + getComputedStyle(gdd).maxHeight);
    say('dropdown-down-stays-in-clip',
        gr.bottom <= bb.bottom + 1 && gr.top >= bb.top - 1,
        '面板底 ' + Math.round(gr.bottom) + ' / 容器底 ' + Math.round(bb.bottom));
    click($('.d365-optionset-input', geo));

    /* 15b. 查找面板天然 563px 高：封顶 250；**滚的是中间那一区 items**
           （.d365-lookup-dropdown-list），header/footer 是固定件，滚起来不许跟着跑
           （2026-10-16 用户裁定）。面板自己不再滚——滚动条只属于 items 那一行。
           断言先拿「面板里的滚动容器」来滚，滚动容器今天是面板自己（表头会跟着跑 40px，
           当场红），改完是 items 区（表头一动不动）。 */
    var lk = $$('.d365-control-lookup', body)[0];
    var lkBefore = body.scrollHeight;
    click($('.d365-lookup-btn', lk));
    var ld = $('.d365-lookup-dropdown', lk);
    var ldr = ld.getBoundingClientRect();
    var llist = $('.d365-lookup-dropdown-list', ld);
    var lhdr = $('.d365-lookup-dropdown-header', ld);
    var lftr = $('.d365-lookup-dropdown-footer', ld);
    say('dropdown-max-height-scrolls',
        ldr.height <= 250.5 && ldr.height >= 200 && ldr.bottom <= bb.bottom + 1
        && ld.scrollHeight <= ld.clientHeight + 1,
        '面板高 ' + Math.round(ldr.height) + ' / 面板自身 ' + ld.scrollHeight + ':' + ld.clientHeight
        + ' / overflow-y ' + getComputedStyle(ld).overflowY);
    say('dropdown-items-only-scroll',
        !!llist && getComputedStyle(llist).overflowY === 'auto'
        && llist.scrollHeight > llist.clientHeight + 1,
        llist ? ('items 区 ' + llist.clientHeight + 'px 装 ' + llist.scrollHeight + 'px')
              : '面板里没有 .d365-lookup-dropdown-list（滚动容器不是 items 区）');
    var lscroller = llist || ld;
    var lit = $('.d365-lookup-item', ld);
    var lh0 = lhdr && lhdr.getBoundingClientRect(), lf0 = lftr && lftr.getBoundingClientRect();
    var lit0 = lit && lit.getBoundingClientRect().top;
    var ldh = NaN, ldf = NaN, ldm = NaN;
    if (lh0 && lf0 && lit) {
      lscroller.scrollTop = 40;
      ldh = lhdr.getBoundingClientRect().top - lh0.top;
      ldf = lftr.getBoundingClientRect().top - lf0.top;
      ldm = lit.getBoundingClientRect().top - lit0;
      lscroller.scrollTop = 0;
    }
    say('dropdown-chrome-fixed-on-scroll',
        !!(lh0 && lf0 && lit) && Math.abs(ldh) < 1 && Math.abs(ldf) < 1 && ldm < -10,
        lh0 ? ('items 滚 40px：表头挪 ' + Math.round(ldh) + 'px / 表尾挪 ' + Math.round(ldf)
               + 'px / 首项挪 ' + Math.round(ldm) + 'px')
            : '面板里缺 header/footer/item 中的某一件');
    say('dropdown-open-no-expand', body.scrollHeight === lkBefore,
        '滚动高度 ' + lkBefore + ' → ' + body.scrollHeight);
    click($('.d365-lookup-btn', lk));

    /* 15c. 贴底控件（面板比下方空间高）：翻到输入框上方开，容器不再被撑高。
           黄金样本里 tab-1 最靠下的下拉控件是「状态原因」，滚动回顶时
           下方只剩 100 出头，连它 144px 的面板都放不下。 */
    var low = $('.d365-control-optionset[data-field="new_statusreason"]', body);
    var lowBefore = body.scrollHeight;
    click($('.d365-optionset-input', low));
    var ldd = $('.d365-optionset-dropdown', low);
    var lr = ldd.getBoundingClientRect(), lb = low.getBoundingClientRect();
    say('dropdown-flips-up',
        ldd.classList.contains('drop-up') && lr.bottom <= lb.top + 1
        && lr.top >= bb.top - 1 && lr.height > 0,
        '面板顶 ' + Math.round(lr.top) + ' / 底 ' + Math.round(lr.bottom)
        + ' / 输入框顶 ' + Math.round(lb.top) + ' / 容器顶 ' + Math.round(bb.top)
        + '（下方空间 ' + Math.round(bb.bottom - lb.bottom) + '，面板需 ' + ldd.scrollHeight + '）');
    say('dropdown-flip-no-expand', body.scrollHeight === lowBefore,
        '滚动高度 ' + lowBefore + ' → ' + body.scrollHeight);
    click($('.d365-optionset-input', low));

    /* 16. 父记录过滤 + uiRules：悦己营养工作室（个人）→ 信用字段隐藏、
           子网格 0 行；切回仙乐（企业）→ 全部恢复。 */
    $('.d365-sitemap-item[data-view="view-accounts"]').click();
    var accRows2 = $$('#view-accounts .d365-grid-table tbody tr');
    var personRow = accRows2.filter(function (tr) {
      return txt(tr).indexOf('悦己营养工作室') >= 0;
    })[0];
    if (!personRow) {
      say('ui-rule-person-row', false, '列表里没找到悦己营养工作室');
      return;
    }
    dbl(personRow);
    var personDetail = $('#view-accounts-detail');
    function fieldRows(root, name) {
      return $$('.d365-field', root).filter(function (row) {
        return !!$('[data-field="' + name + '"]', row);
      });
    }
    var creditRows = fieldRows(personDetail, 'new_creditlimit');
    var holdRows = fieldRows(personDetail, 'new_credithold');
    say('ui-rule-hide-credit',
        creditRows.length > 0 && holdRows.length > 0
        && creditRows.concat(holdRows).every(function (row) {
          return hasCls(row, 'd365-hidden');
        }),
        'credit=' + creditRows.map(function (r) { return hasCls(r, 'd365-hidden'); }).join(',')
        + ' hold=' + holdRows.map(function (r) { return hasCls(r, 'd365-hidden'); }).join(','));
    var psub = $('table[data-parent-field]', personDetail);
    var psubRows = psub ? $$('tbody tr', psub) : [];
    var psubBar = psub ? $('.d365-grid-status-bar span', psub.closest('.d365-subgrid')) : null;
    say('subgrid-parent-field',
        !!psub && psub.getAttribute('data-parent-field') === 'new_company'
        && psubRows.length === 2 && psubRows.every(function (tr) {
          return hasCls(tr, 'd365-hidden');
        }) && txt(psubBar) === '行: 0',
        psub ? ('rows=' + psubRows.map(function (tr) { return hasCls(tr, 'd365-hidden'); }).join(',')
                + ' status=' + txt(psubBar)) : '(没有 parentField 子网格)');

    $('.d365-sitemap-item[data-view="view-accounts"]').click();
    dbl(accRows2[0]);
    var backDetail = $('#view-accounts-detail');
    var backCredit = fieldRows(backDetail, 'new_creditlimit');
    var backSub = $('table[data-parent-field]', backDetail);
    var backRows = backSub ? $$('tbody tr', backSub) : [];
    var backBar = backSub ? $('.d365-grid-status-bar span', backSub.closest('.d365-subgrid')) : null;
    say('ui-rule-restore',
        backCredit.length > 0 && backCredit.every(function (row) {
          return !hasCls(row, 'd365-hidden');
        }),
        backCredit.map(function (r) { return hasCls(r, 'd365-hidden'); }).join(','));
    say('subgrid-restore',
        backRows.length === 2 && backRows.every(function (tr) {
          return !hasCls(tr, 'd365-hidden');
        }) && txt(backBar) === '行: 2',
        'rows=' + backRows.map(function (tr) { return hasCls(tr, 'd365-hidden'); }).join(',')
        + ' status=' + txt(backBar));
  }

  function guarded() {
    try {
      run();
    } catch (err) {
      say('exception', false, (err && err.message ? err.message : String(err)));
    }
  }

  window.addEventListener('load', function () { setTimeout(guarded, 60); });
})();
