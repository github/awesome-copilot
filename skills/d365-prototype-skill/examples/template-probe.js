/* 手写模板 examples/d365_prototype_template.html 的运行时探针。
 *
 * 跑法（产物路径带中文，务必让 run_probe.py 去复制到纯 ASCII 临时目录）：
 *   python -I -X utf8 tools/run_probe.py examples/d365_prototype_template.html examples/template-probe.js
 *
 * 它守两件事：
 * ① 一个**已发生过**的缺陷：客户列表有 5 行，但只有 2 条记录数据，后 3 行的
 *    onclick/ondblclick 写成无参的 openAccountDetails()，于是点进去什么也不发生
 *    （populateForm(undefined) 直接 return）。断言写成「逐行点击 → 打开的记录名
 *    == 该行蓝链文本」，不依赖具体演示数据，换掉示例数据也照样成立。
 * ② BPF 的交互那一半（结构那一半由 `validate.py <html> --only bpf` 守）：
 *    对勾常驻每个圆点、显隐只由 .completed 决定、页脚按钮由 JS 生成且跟着
 *    当前阶段搬家、推进全过程中运行期一个 SVG 都不许新增或删除。
 * ③ 仪表板/弹窗这两块的交互那一半（结构那一半由 `--only dashboard,custompage` 守）：
 *    迷你表格首列蓝链点得动（与列表共用 openRecordForm）、弹窗「只能点 X 或取消关」
 *    ——点遮罩、按 ESC 都不许关。
 */
window.alert = function () {};   /* 无头模式下 alert 会永久阻塞，第一行必须掐掉 */
(function () {
  var out = [], done = false;

  function say(name, ok, extra) {
    out.push('PROBE::' + name + '=' + (ok ? 'OK' : 'FAIL')
             + (extra === undefined ? '' : ' [' + extra + ']'));
    var box = document.getElementById('probe-out');
    if (!box) {
      box = document.createElement('div');
      box.id = 'probe-out';
      document.body.appendChild(box);
    }
    /* 用 ' | ' 作分隔：run_probe.py 的 PROBE:: 正则按它切分，逐条计数 */
    box.textContent = out.join(' | ');
  }
  /* 第二参数是作用域根：不给就是整篇文档。**别省**——模板一页里同名控件有好几份
     （每个列表一张表、每张表一个「全选」方块），不限定作用域会静默选到别的表，
     断言就测了另一个控件还往往「看起来对」 */
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  /* cancelable 必须给：真实点击是可取消的（模板里多处 preventDefault 拦默认行为），
     不可取消的事件里 preventDefault 是空操作，测出来的样子与用户看到的不是一回事 */
  function click(el) {
    el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
  }
  function dbl(el) { el.dispatchEvent(new MouseEvent('dblclick', { bubbles: true })); }
  function nameShown() {
    var el = document.getElementById('title-record-name');
    return el ? el.textContent.trim() : '(缺失)';
  }
  function detailOpen() {
    var d = document.getElementById('accounts-detail-panel');
    return !!d && d.style.display !== 'none';
  }
  function listOpen() {
    var d = document.getElementById('accounts-list-panel');
    return !!d && d.style.display !== 'none';
  }
  function back() {
    if (typeof goBackToAccountsList === 'function') { goBackToAccountsList(); }
  }
  function linkCells() {
    return Array.prototype.slice.call(
      document.querySelectorAll('#accounts-list-panel .d365-link-cell'));
  }

  /* 逐行：单击蓝链 / 双击整行，都必须打开本行那条记录 */
  function sweep(mode) {
    var cells = linkCells(), bad = [];
    for (var i = 0; i < cells.length; i++) {
      var want = cells[i].textContent.trim();
      if (mode === 'dbl') { dbl(cells[i].closest('tr') || cells[i]); }
      else { click(cells[i]); }
      if (!detailOpen() || nameShown().indexOf(want) < 0) { bad.push(want); }
      back();
    }
    return { n: cells.length, bad: bad };
  }

  function run() {
    if (done) { return; }
    done = true;

    say('boot', listOpen(), '列表可见=' + listOpen());

    var a = sweep('click');
    say('row-link-opens', a.n > 0 && a.bad.length === 0,
        '行数=' + a.n + (a.bad.length ? ' 打不开=' + a.bad.join('/') : ''));

    var b = sweep('dbl');
    say('row-dblclick-opens', b.n > 0 && b.bad.length === 0,
        '行数=' + b.n + (b.bad.length ? ' 打不开=' + b.bad.join('/') : ''));

    /* 负向断言：不得再出现无参的跳转调用（本轮修复的那个缺陷） */
    var bad = 0, nodes = document.querySelectorAll('[onclick],[ondblclick]');
    for (var i = 0; i < nodes.length; i++) {
      var a2 = (nodes[i].getAttribute('onclick') || '')
             + (nodes[i].getAttribute('ondblclick') || '');
      if (a2.indexOf('openAccountDetails()') >= 0) { bad++; }
    }
    say('no-arg-calls', bad === 0, '坏调用点=' + bad);

    /* ===== 首列复选框：对勾方块 / 格子空白 / 列头空白 / 表头全选 =====
       按**用户真能点出来的路径**点：方块是 <span>（<input> 被样式库压成 0×0，
       鼠标点不到它），格子空白是 <td>。点方块的勾选是走 <label> 转发给
       <input> → change 处理器；点格子空白没有转发可用，靠第 11 节那条捕获阶段
       的 click 处理器补上——两条路径都得能勾上同一个状态。 */
    var tbl = $('#accounts-list-panel .d365-grid-table');
    var trs = $$('tbody tr', tbl);
    function rowBox(tr) { return $('input[type="checkbox"]', tr); }
    function rowState(tr) {
      var b = rowBox(tr);
      return 'selected=' + tr.classList.contains('selected') + ' checked=' + (b ? b.checked : '?');
    }
    function picked() { return $$('tbody tr.selected', tbl).length; }
    function barEl() { return $('#accounts-list-panel .d365-grid-status-bar'); }
    function barText() {
      var b = barEl();
      return b ? b.textContent.replace(/\s+/g, ' ').trim() : '(无)';
    }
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
    say('check-mark-selects', trs[0].classList.contains('selected') && rowBox(trs[0]).checked && barSays(1),
        rowState(trs[0]) + '，' + barText());
    click($('.d365-checkmark', trs[0]));
    say('check-mark-untoggles',
        !trs[0].classList.contains('selected') && !rowBox(trs[0]).checked && barSays(0),
        rowState(trs[0]));
    click($('.d365-checkbox-container', trs[1]).parentNode);       /* 格子空白，不是方块 */
    say('check-cell-selects', trs[1].classList.contains('selected') && rowBox(trs[1]).checked && barSays(1),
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
    click($('thead .d365-checkbox-container', tbl).parentNode);
    say('check-head-nosort',
        $$('th.d365-th-sorted', tbl).length === 0 && picked() === 1,
        '排序指示器 ' + $$('th.d365-th-sorted', tbl).length + ' 个，选中 ' + picked());
    clearAll();

    /* 子网格那一列走的是另一套函数与另一个状态栏（模板里列表/子网格各一份），
       所以单列一节：方块、格子空白、表头全选三个入口都得改到子网格状态栏上 */
    click(linkCells()[0]);                       /* 打开本行记录，子网格在明细页面里 */
    var sub = $('#accounts-detail-panel .d365-subgrid');
    var stable = sub ? $('.d365-subgrid-table', sub) : null;
    var srows = stable ? $$('tbody tr', stable) : [];
    say('subgrid-present', !!sub && srows.length > 0, srows.length + ' 行');
    if (srows.length) {
      function subBarEl() { return $('.d365-grid-status-bar', sub); }
      function subBar() {
        var b = subBarEl();
        return b ? b.textContent.replace(/\s+/g, ' ').trim() : '(无)';
      }
      /* 与顶层列表同一个契约：「行: N」常驻 + 选中时多一个「已选定: N」span */
      function subSays(n) {
        var spans = $$('span', subBarEl());
        var seg = spans.length > 1 ? spans[1].textContent.replace(/\s+/g, ' ').trim() : '';
        return n === 0 ? spans.length === 1 && !/已选定/.test(subBar())
                       : new RegExp('^已选定:\\s*' + n + '$').test(seg);
      }
      var smark = $('thead .d365-checkmark', stable);
      click($('.d365-checkmark', srows[0]));
      say('subgrid-mark-selects',
          srows[0].classList.contains('selected') && subSays(1),
          rowState(srows[0]) + '，' + subBar());
      click($('.d365-checkbox-container', srows[1] || srows[0]).parentNode);
      say('subgrid-cell-selects',
          (srows[1] || srows[0]).classList.contains('selected') && subSays(2),
          '行数=' + srows.length + '，' + subBar());
      click(smark);
      var subOff = $$('tbody tr.selected', stable).length === 0 && subSays(0);
      click(smark);
      say('subgrid-head-all-none',
          subOff && $$('tbody tr.selected', stable).length === srows.length && subSays(2),
          '全不选=' + subOff + '，再全选 ' + $$('tbody tr.selected', stable).length
          + '/' + srows.length + '，' + subBar());
    }

    /* ===== 下拉面板里的固定件：要滚的时候滚的是中间那一区，header/footer 不跟着跑
       （2026-10-16 用户裁定）。渲染器那边由运行期把面板做成「固定件 + 滚动区」的
       flex 纵列；模板这边没有运行期布局，靠的是同一份样式库（补丁 20/23）——
       所以两条路径共用同一组断言，改动一处就能在两处同时红。
       模板里的查找面板都装得下（每个 4 项、天然 216px），滚不起来，所以与日期面板
       一样用行内 max-height 压到 150px 把滚动逼出来：压的机制与运行期同一处
       （面板是 flex 纵列，行内 max-height 落在面板上，差额由中间的滚动区吸收）。 ===== */
    var lk = $('#accounts-detail-panel .d365-control-lookup');
    var lbtn = lk ? $('.d365-lookup-btn', lk) : null;
    if (lbtn) { click(lbtn); }
    var ld = lk ? $('.d365-lookup-dropdown', lk) : null;
    var lnatural = ld && Math.round(ld.getBoundingClientRect().height);
    var llist = ld && $('.d365-lookup-dropdown-list', ld);
    var lhdr = ld && $('.d365-lookup-dropdown-header', ld);
    var lftr = ld && $('.d365-lookup-dropdown-footer', ld);
    var lit = ld && $('.d365-lookup-item', ld);
    say('lookup-panel-capped',
        !!ld && getComputedStyle(ld).display === 'flex' && !!llist
        && lnatural <= 250.5 && lnatural > 0,
        '面板天然 ' + lnatural + 'px（装得下就不滚）/ display '
        + (ld ? getComputedStyle(ld).display : '(无)'));
    if (ld) { ld.style.maxHeight = '150px'; }
    say('lookup-items-only-scroll',
        !!llist && getComputedStyle(llist).overflowY === 'auto'
        && llist.scrollHeight > llist.clientHeight + 1
        && ld.scrollHeight <= ld.clientHeight + 1,
        llist ? ('items 区 ' + llist.clientHeight + 'px 装 ' + llist.scrollHeight + 'px'
                 + ' / 面板自身 ' + ld.scrollHeight + ':' + ld.clientHeight)
              : '面板里没有 .d365-lookup-dropdown-list（滚动容器不是 items 区）');
    var lh0 = lhdr && lhdr.getBoundingClientRect(), lf0 = lftr && lftr.getBoundingClientRect();
    var lit0 = lit && lit.getBoundingClientRect().top;
    var ldScroll = llist || ld;
    if (lh0 && lf0 && lit && ldScroll) { ldScroll.scrollTop = 40; }
    var ldh = lh0 ? lhdr.getBoundingClientRect().top - lh0.top : NaN;
    var ldf = lf0 ? lftr.getBoundingClientRect().top - lf0.top : NaN;
    var ldm = lit0 === undefined ? NaN : lit.getBoundingClientRect().top - lit0;
    if (ldScroll) { ldScroll.scrollTop = 0; }
    say('lookup-chrome-fixed-on-scroll',
        !!(lh0 && lf0 && lit) && Math.abs(ldh) < 1 && Math.abs(ldf) < 1 && ldm < -10,
        lh0 ? ('items 滚 40px：表头挪 ' + Math.round(ldh) + 'px / 表尾挪 ' + Math.round(ldf)
               + 'px / 首项挪 ' + Math.round(ldm) + 'px')
            : '面板里缺 header/footer/item 中的某一件');
    if (ld) { ld.style.maxHeight = ''; }
    if (lbtn) { click(lbtn); }

    /* 日期面板同一套：滚的是中间那 42 格月历。模板的日期面板天然 246px，
       window 不变矮就碰不到滚动，这里用行内 max-height 手工压到 150px——
       压矮的机制与运行期同一处（面板是 flex 纵列，行内 max-height 落在面板上，
       差额由中间的滚动区吸收），压矮压的也是中间那一区、不是固定件。 */
    var dtp = $('#datepicker-contract-expiry');
    var dtpIn = dtp && $('.d365-datepicker-input', dtp);
    if (dtpIn) { click(dtpIn); }
    var ddd = dtp && $('.d365-datepicker-dropdown', dtp);
    if (ddd) { ddd.style.maxHeight = '150px'; }
    var dgrid = ddd && $('.d365-datepicker-grid', ddd);
    var dhdr = ddd && $('.d365-datepicker-header', ddd);
    var dftr = ddd && $('.d365-datepicker-footer', ddd);
    var dcell = dgrid && $('.d365-datepicker-day', dgrid);
    var dpr = ddd && ddd.getBoundingClientRect();
    say('datepicker-compressed-keeps-chrome',
        !!ddd && ddd.classList.contains('show') && !!dpr && dpr.height <= 150.5
        && ddd.scrollHeight <= ddd.clientHeight + 1
        && !!dgrid && dgrid.scrollHeight > dgrid.clientHeight + 1,
        dpr ? ('面板高 ' + Math.round(dpr.height) + ' / 面板自身 '
               + ddd.scrollHeight + ':' + ddd.clientHeight + ' / 月历区 '
               + (dgrid ? dgrid.clientHeight + 'px 装 ' + dgrid.scrollHeight + 'px' : '(缺失)'))
            : '没找到日期面板');
    var dh0 = dhdr && dhdr.getBoundingClientRect(), df0 = dftr && dftr.getBoundingClientRect();
    var dc0 = dcell && dcell.getBoundingClientRect().top;
    if (dgrid) { dgrid.scrollTop = 40; }
    var ddh = dh0 ? dhdr.getBoundingClientRect().top - dh0.top : NaN;
    var ddf = df0 ? dftr.getBoundingClientRect().top - df0.top : NaN;
    var ddc = dc0 === undefined ? NaN : dcell.getBoundingClientRect().top - dc0;
    if (dgrid) { dgrid.scrollTop = 0; }
    say('datepicker-chrome-fixed-on-scroll',
        !!(dh0 && df0 && dcell) && Math.abs(ddh) < 1 && Math.abs(ddf) < 1 && ddc < -10,
        dh0 ? ('月历滚 40px：表头挪 ' + Math.round(ddh) + 'px / 表尾挪 ' + Math.round(ddf)
               + 'px / 首格挪 ' + Math.round(ddc) + 'px')
            : '面板里缺 header/footer/日期格中的某一件');
    if (ddd) { ddd.style.maxHeight = ''; }
    if (dtpIn) { click(dtpIn); }

    /* 多选同一套（2026-10-16 用户裁定「钉住」）：面板里不跟着滚的是列表首行
       「全选」，滚的只有选项那一区——固定件在**头**不在尾，契约与查找/日期
       一模一样，断言也就一模一样。模板的多选面板天然 212px（32 + 5×36）装得下，
       与上面两处同样用行内 max-height 压到 150px 把滚动逼出来。 */
    var ms = $('#accounts-detail-panel .d365-control-multiselect');
    var msIn = ms && $('.d365-multiselect-input', ms);
    if (msIn) { click(msIn); }
    var mdd = ms && $('.d365-multiselect-dropdown', ms);
    var mnatural = mdd && Math.round(mdd.getBoundingClientRect().height);
    var mall = mdd && $('.d365-multiselect-select-all', mdd);
    var mlist = mdd && $('.d365-multiselect-dropdown-list', mdd);
    var mopts = mdd ? $$('.d365-multiselect-option', mdd) : [];
    var mAllNat = mall ? mall.getBoundingClientRect().height : NaN;
    var mInList = !!mlist && mopts.length > 0 && mopts.every(function (o) {
      return mlist.contains(o); });
    say('multiselect-panel-capped',
        !!mdd && mdd.classList.contains('show') && getComputedStyle(mdd).display === 'flex'
        && mnatural > 0 && mnatural <= 250.5 && mInList,
        '面板天然 ' + mnatural + 'px（装得下就不滚）/ display '
        + (mdd ? getComputedStyle(mdd).display : '(无)') + ' / 选项 ' + mopts.length
        + ' 个全在滚动区里=' + mInList);
    if (mdd) { mdd.style.maxHeight = '150px'; }
    /* 压矮压的是选项区：「全选」那行必须原高不动 */
    say('multiselect-select-all-keeps-height',
        mAllNat >= 31.5 && Math.abs(mall.getBoundingClientRect().height - mAllNat) < 1,
        '压到 150px：全选行 ' + Math.round(mAllNat) + 'px → '
        + Math.round(mall.getBoundingClientRect().height) + 'px');
    say('multiselect-options-only-scroll',
        !!mlist && getComputedStyle(mlist).overflowY === 'auto'
        && mlist.scrollHeight > mlist.clientHeight + 1
        && mdd.scrollHeight <= mdd.clientHeight + 1,
        mlist ? ('选项区 ' + mlist.clientHeight + 'px 装 ' + mlist.scrollHeight + 'px'
                 + ' / 面板自身 ' + mdd.scrollHeight + ':' + mdd.clientHeight)
              : '面板里没有 .d365-multiselect-dropdown-list（滚动容器不是选项区）');
    var ma0 = mall && mall.getBoundingClientRect().top;
    var mo0 = mopts.length ? mopts[0].getBoundingClientRect().top : undefined;
    if (mlist) { mlist.scrollTop = 40; }
    var mda = ma0 === undefined ? NaN : mall.getBoundingClientRect().top - ma0;
    var mdo = mo0 === undefined ? NaN : mopts[0].getBoundingClientRect().top - mo0;
    if (mlist) { mlist.scrollTop = 0; }
    say('multiselect-select-all-fixed-on-scroll',
        !!(mall && mopts.length) && Math.abs(mda) < 1 && mdo < -10,
        mall ? ('选项滚 40px：全选挪 ' + Math.round(mda) + 'px / 首项挪 ' + Math.round(mdo) + 'px')
             : '面板里缺「全选」行或选项');
    if (mdd) { mdd.style.maxHeight = ''; }

    /* 选项多包了一层容器，多选自己那套 JS（全选 / 单点选项）必须照旧好使 */
    var mTags = ms ? $$('.d365-multiselect-tag', ms).length : NaN;
    if (mall) { click(mall); }
    var mOn = ms ? $$('.d365-multiselect-tag', ms).length : NaN;
    var mLabel = mall ? mall.textContent.trim() : '(无)';
    var mFirst = mdd && $('.d365-multiselect-option.selected', mdd);
    if (mFirst) { click(mFirst); }
    var mOff = ms ? $$('.d365-multiselect-tag', ms).length : NaN;
    say('multiselect-interaction-intact',
        mTags === 3 && mOn === mopts.length && mLabel === '全部取消'
        && mOff === mopts.length - 1,
        '初始标签 ' + mTags + ' 个 → 全选后 ' + mOn + ' 个（文案「' + mLabel + '」）→ 取消一个 '
        + mOff + ' 个');
    if (mFirst) { click(mFirst); }               /* 还原成全选态，收尾关面板 */
    if (msIn) { click(msIn); }

    back();

    /* ===== 仪表板：迷你表格首列蓝链的下钻（data-form/data-cells 撑起来的那条路） ===== */
    var miniCell = document.querySelector(
      '.d365-dashboard-mini-table[data-form] tbody tr .d365-link-cell');
    var wantName = miniCell ? miniCell.textContent.trim() : '';
    if (miniCell) { click(miniCell); }
    var od = document.getElementById('view-opportunity-detail');
    var odTitle = od ? od.querySelector('.d365-record-title') : null;
    say('dash-mini-table-drilldown',
        !!miniCell && !!od && od.classList.contains('active') && !!odTitle
        && odTitle.textContent.trim() === wantName,
        '点=' + wantName + '，明细=' + (od && od.classList.contains('active'))
        + '，标题=' + (odTitle ? odTitle.textContent.trim() : '(无)'));
    if (typeof closeRecordForm === 'function') { closeRecordForm('opportunity'); }
    if (typeof switchToView === 'function') { switchToView('view-accounts'); }

    /* ===== 自定义页面弹窗：开着的时候点遮罩、按 ESC 都不许关（规范规则 4） ===== */
    function shown(id) {
      var o = document.getElementById(id);
      return !!o && o.classList.contains('show');
    }
    var cfgBtn = document.querySelector('[onclick*="openCustomPage(\'custompage-config\')"]');
    if (cfgBtn) { click(cfgBtn); }
    var overlay = document.getElementById('custompage-config');
    var opened = shown('custompage-config');
    if (overlay) { click(overlay); }
    document.body.dispatchEvent(new KeyboardEvent('keydown',
      { key: 'Escape', bubbles: true, cancelable: true }));
    var kept = shown('custompage-config');
    var cancel = overlay ? overlay.querySelector('.d365-custom-page-btn-secondary') : null;
    if (cancel) { click(cancel); }
    say('custompage-open-close',
        !!cfgBtn && opened && kept && !shown('custompage-config'),
        '能开=' + opened + '，遮罩/ESC 后还开着=' + kept
        + '，取消后关掉=' + !shown('custompage-config'));

    /* 工商查询弹窗的页脚主按钮也要真的能关（页脚是这次补上的） */
    var bizBtn = document.querySelector('[onclick*="openCustomPage(\'custompage-bizquery\')"]');
    if (bizBtn) { click(bizBtn); }
    var bizOpened = shown('custompage-bizquery');
    var bizPrimary = document.querySelector('#custompage-bizquery .d365-custom-page-btn-primary');
    if (bizPrimary) { click(bizPrimary); }
    say('custompage-biz-footer',
        !!bizBtn && bizOpened && !!bizPrimary && !shown('custompage-bizquery'),
        '能开=' + bizOpened + '，主按钮=' + (bizPrimary ? bizPrimary.textContent.trim() : '(无)')
        + '，点后关掉=' + !shown('custompage-bizquery'));
    if (typeof switchToView === 'function') { switchToView('view-dashboard'); }

    /* ===== BPF：结构那一半由 validate.py --only bpf 守，这里守跑起来才看得见的那一半 ===== */
    var track = document.getElementById('bpf-track');
    if (!track) { say('bpf-present', false, '找不到 #bpf-track'); return; }
    var stages = Array.prototype.slice.call(track.querySelectorAll('.d365-bpf-stage'));
    function stagesWith(cls) {
      return stages.filter(function (s) { return s.classList.contains(cls); });
    }
    var actives = stagesWith('active');
    say('bpf-initial',
        stages.length > 0 && actives.length === 1 && stagesWith('completed').length === 2
        && actives[0].getAttribute('data-stage') === '3',
        stages.length + ' 个阶段，active=' + (actives[0] ? actives[0].getAttribute('data-stage') : '无')
        + '，completed=' + stagesWith('completed').length);

    /* 对勾常驻每个圆点；显隐完全由 CSS 按 .completed 决定（类名在 ≠ 样式生效） */
    function checkSvg(stage) { return stage.querySelector('.d365-bpf-diamond svg.d365-icon'); }
    function checkDisplay(stage) {
      var svg = checkSvg(stage);
      return svg ? getComputedStyle(svg).display : '(无 SVG)';
    }
    var svgBefore = stages.filter(checkSvg).length;
    say('bpf-check-resident', svgBefore === stages.length,
        svgBefore + '/' + stages.length + ' 个圆点带对勾');
    var wrongVis = stages.filter(function (s) {
      return checkDisplay(s) !== (s.classList.contains('completed') ? 'block' : 'none');
    });
    say('bpf-check-visibility', wrongVis.length === 0,
        wrongVis.length + ' 个圆点的对勾显隐不对');
    say('bpf-no-connector', document.querySelectorAll('.d365-bpf-connector').length === 0,
        '阶段间横线由 .d365-bpf-track-scroll 的渐变背景画，不该有连接线元素');

    /* 页脚按钮：构建期 HTML 里一个都没有，全部由 JS 生成，且只落在当前/已完成阶段 */
    function footerBtn(stage) {
      var f = stage.querySelector('.d365-bpf-stage-dropdown-footer');
      return f ? f.querySelector('button') : null;
    }
    var wantBtn = stages.filter(function (s) {
      return s.classList.contains('completed') || s.classList.contains('active');
    }).map(function (s) { return s.getAttribute('data-stage'); });
    var haveBtn = stages.filter(footerBtn).map(function (s) { return s.getAttribute('data-stage'); });
    say('bpf-footer-generated', haveBtn.join() === wantBtn.join(),
        '有按钮的阶段 ' + haveBtn.join('/') + '，应为 ' + wantBtn.join('/'));

    /* 当前阶段 → 下一阶段：状态推进、对勾跟上、按钮跟着搬家、运行期一个 SVG 都不许新增或删除。
       给每枚常驻对勾盖个 JS 戳——进阶后还能对上号，才算「原节点没被换掉」；
       光数个数不行：运行期 remove 旧的 + createElementNS 新的，数量一样，链条已经断了 */
    stages.forEach(function (s) { var svg = checkSvg(s); if (svg) { svg.__residentCheck = true; } });
    click(actives[0]);
    var dd = actives[0].querySelector('.d365-bpf-stage-dropdown');
    say('bpf-dropdown-open', !!dd && dd.classList.contains('show'));
    var stage3 = stages[2], stage4 = stages[3];
    var nextBtn = dd ? dd.querySelector('.d365-bpf-next-stage-btn') : null;
    if (nextBtn) { click(nextBtn); }
    var nowActive = stagesWith('active');
    say('bpf-advance',
        nowActive.length === 1 && nowActive[0] === stage4
        && stage3.classList.contains('completed') && !stage3.classList.contains('active')
        && !stage4.classList.contains('completed')
        && checkDisplay(stage3) === 'block' && checkDisplay(stage4) === 'none'
        && !dd.classList.contains('show'),
        'active=' + (nowActive[0] ? nowActive[0].getAttribute('data-stage') : '无')
        + '，阶段3 的勾=' + checkDisplay(stage3) + '，阶段4 的勾=' + checkDisplay(stage4));
    var swapped = stages.filter(function (s) {
      var svg = checkSvg(s);
      return !svg || svg.__residentCheck !== true;
    });
    say('bpf-no-runtime-svg',
        swapped.length === 0 && stages.filter(checkSvg).length === svgBefore,
        '进阶前 ' + svgBefore + ' 枚 → 进阶后 ' + stages.filter(checkSvg).length + ' 枚'
        + (swapped.length ? '；' + swapped.length + ' 个圆点的勾被换成了新节点（运行期生成）' : ''));
    var b3 = footerBtn(stage3), b4 = footerBtn(stage4);
    say('bpf-buttons-follow',
        !!b4 && b4.className === 'd365-bpf-next-stage-btn'
        && !!b3 && b3.className === 'd365-bpf-set-active-btn'
        && !footerBtn(stages[4]),
        '阶段3=' + (b3 ? b3.textContent.trim() : '(无按钮)')
        + '，阶段4=' + (b4 ? b4.textContent.trim() : '(无按钮)')
        + '，阶段5=' + (footerBtn(stages[4]) ? '有按钮' : '无按钮'));
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', run);
  } else {
    setTimeout(run, 0);
  }
})();
