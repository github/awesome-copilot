/*!
 * scorm-runtime.js - tiny, defensive SCORM 1.2 / 2004 wrapper for HTML learning content.
 * Part of the scorm-packager skill by Mini Course Generator. MIT License.
 *
 * Exposes ONE global: window.ScormRT. It never declares or assigns window.API or
 * window.API_1484_11, because some hosts inject their own API object there and a
 * global with that name would overwrite it.
 *
 * Every LMS call is wrapped in try/catch, so content keeps working when it is opened
 * outside an LMS (a plain browser tab) or when the LMS frame is cross-origin.
 *
 * Configure with data-* attributes on the script tag:
 *   data-scorm-version  "1.2" | "2004"      preferred API (default: whichever is found)
 *   data-completion     "launch" | "manual"  launch = completed as soon as it opens (default)
 *   data-mastery        0-100                passing score; enables passed/failed
 *   data-storage-key    string               localStorage key for the save() fallback
 *   data-local-save     "on"                 inside an LMS, also keep save() state in localStorage
 *   data-description    "off"                SCORM 1.2: never send question text (see interaction())
 *   data-debug          present              log every LMS call to the console
 */
(function () {
  'use strict';
  if (window.ScormRT) return;

  var script = document.currentScript || (function () {
    var s = document.getElementsByTagName('script');
    return s[s.length - 1];
  })();
  function attr(name, dflt) {
    var v = script && script.getAttribute('data-' + name);
    return v === null || v === undefined || v === '' ? dflt : v;
  }

  var PREFERRED = attr('scorm-version', '');
  var COMPLETION = attr('completion', 'launch');
  var MASTERY = attr('mastery', '') === '' ? null : Number(attr('mastery', ''));
  var STORE_BASE = 'scormrt:' + attr('storage-key', location.pathname);
  var STORE_KEY = STORE_BASE;  // scoped to the learner once the LMS says who that is
  var DEBUG = script && script.hasAttribute('data-debug');
  // Inside an LMS, state stays with the LMS unless the author opts in: other courses served from
  // the same origin could read a localStorage copy.
  var LOCAL_SAVE = attr('local-save', '') === 'on';

  var lms = null;        // the LMS API object
  var ver = null;        // '1.2' or '2004'
  var started = false, finished = false;
  var t0 = Date.now();
  var nextIx = 0;        // interaction slot; some hosts report _count = 0 forever
  var lastStatus = null;
  // SCORM 1.2: does this LMS accept interaction descriptions? null = not tried yet.
  var desc12 = attr('description', '') === 'off' ? false : null;

  function log() {
    if (!DEBUG) return;
    try { console.debug.apply(console, ['[ScormRT]'].concat([].slice.call(arguments))); } catch (e) {}
  }

  /* ---------- discovery: every hop guarded, cross-origin frames throw ---------- */
  function probe(win) {
    var a12 = null, a04 = null;
    try { a04 = win.API_1484_11 || null; } catch (e) {}
    try { a12 = win.API || null; } catch (e) {}
    if (!a12 && !a04) return null;
    if (PREFERRED === '1.2' && a12) return { api: a12, ver: '1.2' };
    if (PREFERRED === '2004' && a04) return { api: a04, ver: '2004' };
    return a04 ? { api: a04, ver: '2004' } : { api: a12, ver: '1.2' };
  }
  function walk(start) {
    var win = start, hops = 0;
    while (win && hops++ < 15) {
      var found = probe(win);
      if (found) return found;
      var parent = null;
      try { parent = win.parent; } catch (e) { parent = null; }
      if (!parent || parent === win) break;
      win = parent;
    }
    return null;
  }
  function discover() {
    var found = walk(window);
    if (!found) { try { if (window.opener) found = walk(window.opener); } catch (e) {} }
    return found;
  }

  /* ---------- low-level calls ---------- */
  function call(m12, m04, args) {
    if (!lms || finished) return '';  // nothing is valid after Terminate/LMSFinish
    var m = ver === '2004' ? m04 : m12;
    try {
      var r = lms[m].apply(lms, args);
      log(m, args.join(' = '), '->', r);
      return r;
    } catch (e) { log(m, 'threw', e && e.message); return ''; }
  }
  function get(k) { return call('LMSGetValue', 'GetValue', [k]); }
  function set(k, v) { return call('LMSSetValue', 'SetValue', [k, String(v)]); }
  function commit() { return call('LMSCommit', 'Commit', ['']); }

  /* ---------- data model mapping ---------- */
  var K = {
    '1.2': { status: 'cmi.core.lesson_status', raw: 'cmi.core.score.raw', min: 'cmi.core.score.min',
             max: 'cmi.core.score.max', time: 'cmi.core.session_time', exit: 'cmi.core.exit',
             entry: 'cmi.core.entry', location: 'cmi.core.lesson_location', name: 'cmi.core.student_name',
             id: 'cmi.core.student_id', suspend: 'cmi.suspend_data' },
    '2004': { completion: 'cmi.completion_status', success: 'cmi.success_status', raw: 'cmi.score.raw',
              min: 'cmi.score.min', max: 'cmi.score.max', scaled: 'cmi.score.scaled',
              time: 'cmi.session_time', exit: 'cmi.exit', entry: 'cmi.entry', location: 'cmi.location',
              name: 'cmi.learner_name', id: 'cmi.learner_id', suspend: 'cmi.suspend_data' }
  };
  function k(name) { return K[ver][name]; }

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function time12(ms) {
    var s = Math.max(0, Math.round(ms / 1000));
    return pad(Math.floor(s / 3600)) + ':' + pad(Math.floor(s % 3600 / 60)) + ':' + pad(s % 60);
  }
  function time04(ms) { return 'PT' + (Math.max(0, ms) / 1000).toFixed(2) + 'S'; }
  function timestamp12() {
    var d = new Date();
    return pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
  }
  // SCORM 2004 allows a time zone only after fractional seconds (1 or 2 digits): 12:00:03.25Z.
  // Without them, strict LMSs reject the value (SCORM Cloud: 406).
  function timestamp04() { return new Date().toISOString().replace(/(\.\d{2})\d*Z$/, '$1Z'); }

  /* status: 'incomplete' | 'completed' | 'passed' | 'failed' */
  function setStatus(s) {
    if (!lms) { lastStatus = s; return; }
    if (ver === '1.2') {
      set(k('status'), s);
    } else {
      set(k('completion'), s === 'incomplete' ? 'incomplete' : 'completed');
      if (s === 'passed' || s === 'failed') set(k('success'), s);
    }
    lastStatus = s;
    commit();
  }

  /* ---------- public API ---------- */
  var RT = {
    /** True when an LMS API was found. */
    get connected() { return !!lms; },
    /** '1.2', '2004', or null outside an LMS. */
    get version() { return ver; },

    start: function () {
      if (started) return RT.connected;
      started = true;
      var found = discover();
      if (!found) { log('no LMS API found, running standalone'); return false; }
      lms = found.api; ver = found.ver;
      var ok = call('LMSInitialize', 'Initialize', ['']);
      if (String(ok) !== 'true' && ok !== true) log('Initialize returned', ok);
      var current = ver === '1.2' ? get(k('status')) : get(k('completion'));
      // Never downgrade a finished attempt (resume after passing, review mode).
      var done = /^(completed|passed|failed)$/.test(current);
      if (!done) setStatus(COMPLETION === 'launch' ? 'completed' : 'incomplete');
      // Remember a saved pass or fail, so a later complete() does not overwrite it.
      var success = ver === '1.2' ? current : get(k('success'));
      if (/^(passed|failed)$/.test(success)) lastStatus = success;
      else if (done) lastStatus = 'completed';
      // Keep the localStorage fallback apart for each learner sharing a browser.
      var who = get(k('id'));
      if (who) STORE_KEY = STORE_BASE + ':' + who;
      try {
        var c = parseInt(get('cmi.interactions._count'), 10);
        if (c > 0) nextIx = c;
      } catch (e) {}
      set(k('exit'), ver === '1.2' ? '' : 'normal');
      commit();
      return true;
    },

    /** Mark the content completed (use with data-completion="manual"). */
    complete: function () {
      ensure();
      if (lastStatus === 'passed' || lastStatus === 'failed') return;
      setStatus('completed');
    },
    pass: function () { ensure(); setStatus('passed'); },
    fail: function () { ensure(); setStatus('failed'); },

    /**
     * Report a score. raw is clamped to [min, max]. When data-mastery is set,
     * the score also decides passed/failed. Mastery is a percentage of the range.
     */
    score: function (raw, min, max) {
      ensure();
      min = min === undefined ? 0 : Number(min);
      max = max === undefined ? 100 : Number(max);
      raw = Math.min(max, Math.max(min, Number(raw)));
      var pct = max > min ? (raw - min) / (max - min) * 100 : 0;
      if (lms) {
        // Always report a 0-100 percentage, whatever range the content counts in.
        // SCORM 1.2 LMSs compare score.raw directly with the manifest's masteryscore (0-100),
        // and Moodle grades SCORM 2004 from score.raw out of 100 too (1 of 2 would show as 1%).
        set(k('min'), 0); set(k('max'), 100); set(k('raw'), Math.round(pct * 100) / 100);
        // Same precision as raw, so 8 of 11 (72.73%) against a mastery of 73 stays a fail in both.
        if (ver === '2004') set(k('scaled'), String(Math.round(pct * 100) / 10000));
      }
      if (MASTERY !== null) setStatus(pct >= MASTERY ? 'passed' : 'failed');
      // A score is the end-of-activity call too: complete the attempt unless it already has a result.
      else if (lastStatus !== 'passed' && lastStatus !== 'failed' && lastStatus !== 'completed') setStatus('completed');
      else if (lms) commit();
      return pct;
    },

    /**
     * Record one question or task.
     * { id, type: 'choice'|'true-false'|'fill-in'|'matching'|'sequencing'|'numeric'|'performance'|'likert'|'other',
     *   description, response, correct, result: true|false|'correct'|'incorrect'|'neutral', latencyMs }
     * Arrays are joined with the SCORM separator for the version in use.
     */
    interaction: function (q) {
      ensure();
      if (!lms || !q) return -1;
      var n = nextIx++, p = 'cmi.interactions.' + n + '.';
      var type = q.type || 'other';
      if (ver === '1.2' && (type === 'other' || type === 'long-fill-in')) type = type === 'other' ? 'performance' : 'fill-in';
      var sep = ver === '1.2' ? ',' : '[,]';
      function fmt(v) { return Array.isArray(v) ? v.join(sep) : String(v === undefined ? '' : v); }
      function clip(s) { return ver === '1.2' && type === 'fill-in' ? s.slice(0, 255) : s; }
      function tf(v) {
        if (v === undefined) return undefined;
        var s = String(v).toLowerCase();
        if (v === true || /^(true|t|yes|y|1)$/.test(s)) return ver === '1.2' ? 't' : 'true';
        if (v === false || /^(false|f|no|n|0)$/.test(s)) return ver === '1.2' ? 'f' : 'false';
        return null;
      }
      function perf04(v) {  // 'found' -> '[.]found'
        if (v === undefined) return v;
        var a = (Array.isArray(v) ? v : [v]).map(function (x) { x = String(x); return x.indexOf('[.]') < 0 ? '[.]' + x : x; });
        return Array.isArray(v) ? a : a[0];
      }
      function pairs04(v) {  // 'a.1' -> 'a[.]1'
        if (v === undefined) return v;
        var conv = function (x) { x = String(x); return x.indexOf('[.]') < 0 ? x.replace('.', '[.]') : x; };
        return Array.isArray(v) ? v.map(conv) : conv(v);
      }
      function fits(t, v) {
        if (v === undefined) return true;
        var vals = (Array.isArray(v) ? v : [v]).map(String);
        var id12 = /^[0-9a-z]$/, id04 = /^[\w.:\/-]{1,250}$/, num = /^-?\d+(\.\d+)?$/;
        var re = ver === '1.2'
          ? { 'choice': id12, 'sequencing': id12, 'likert': id12, 'true-false': /^[01tf]$/,
              'matching': /^[0-9a-z]\.[0-9a-z]$/, 'numeric': num }[t]
          : { 'choice': id04, 'sequencing': id04, 'likert': id04, 'true-false': /^(true|false)$/,
              'matching': /^[\w.:\/-]+\[\.\][\w.:\/-]+$/, 'numeric': /^(-?\d+(\.\d+)?)?(\[:\](-?\d+(\.\d+)?)?)?$/ }[t];
        if (!re) return true;  // fill-in, performance, long-fill-in: any text
        if ((t === 'true-false' || t === 'numeric' || t === 'likert') && vals.length > 1) return false;
        for (var i = 0; i < vals.length; i++) if (!re.test(vals[i])) return false;
        return vals.length > 0;
      }
      var res = q.result;
      if (res === true) res = 'correct';
      if (res === false) res = ver === '1.2' ? 'wrong' : 'incorrect';
      if (ver === '1.2' && res === 'incorrect') res = 'wrong';
      if (ver === '2004' && res === 'wrong') res = 'incorrect';

      // Answers must match the format of the interaction type, or strict LMSs (SCORM Cloud
      // among them) reject them with error 405 and the question drops out of their reports.
      // True/false answers are converted; anything else that does not fit is sent as fill-in,
      // which takes any text, so the answer is still recorded.
      var resp = q.response === '' ? undefined : q.response, corr = q.correct;  // '' = not answered
      if (type === 'true-false') {
        var r2 = tf(resp), c2 = tf(corr);
        if (r2 === null || c2 === null) type = 'fill-in';
        else { resp = r2; corr = c2; }
      }
      if (ver === '2004' && type === 'matching') { resp = pairs04(resp); corr = pairs04(corr); }
      // A SCORM 2004 performance answer is step_name[.]step_answer; the name may be empty, the [.] may not.
      if (ver === '2004' && type === 'performance') { resp = perf04(resp); corr = perf04(corr); }
      // A SCORM 2004 numeric key is a range, min[:]max; a single number means an exact answer.
      if (ver === '2004' && type === 'numeric' && corr !== undefined && String(corr).indexOf('[:]') < 0) corr = corr + '[:]' + corr;
      if (!fits(type, resp) || !fits(type, corr)) {
        log('interaction', q.id, ': answers do not fit type "' + type + '", sending as fill-in');
        type = 'fill-in';
      }

      set(p + 'id', String(q.id || 'q' + (n + 1)).replace(/[^\w.:-]/g, '_').slice(0, 250));
      set(p + 'type', type);
      if (ver === '2004') set(p + 'timestamp', timestamp04());
      else set(p + 'time', timestamp12());
      if (corr !== undefined) set(p + 'correct_responses.0.pattern', clip(fmt(corr)));
      if (resp !== undefined) set(p + (ver === '1.2' ? 'student_response' : 'learner_response'), clip(fmt(resp)));
      // The question text goes between the response and the result on purpose. Some hosts
      // (Mini Course Generator among them) record one answer row each time a response or a
      // result is set, holding the values from before that call. In this order the response
      // row has neither question nor answer and is dropped, and the result row carries the
      // question, the answer, and the key. SCORM 1.2 has no description element: it is still
      // offered once for those hosts, and dropped for the session if the LMS rejects it.
      // data-description="off" never sends it in 1.2, for LMSs that log the rejection.
      if (q.description && (ver === '2004' || desc12 !== false)) {
        var ok = set(p + 'description', String(q.description).slice(0, 250));
        if (ver === '1.2') desc12 = String(ok) === 'true' || ok === true;
      }
      if (res) set(p + 'result', res);
      if (q.latencyMs !== undefined) set(p + 'latency', ver === '1.2' ? time12(q.latencyMs) : time04(q.latencyMs));
      commit();
      return n;
    },

    /** Bookmark a position (slide number, section id). Suspends on exit so the LMS keeps it. */
    bookmark: function (where) { ensure(); if (lms) { set(k('location'), String(where)); set(k('exit'), 'suspend'); commit(); } },
    resumeLocation: function () { ensure(); return lms ? get(k('location')) : ''; },

    /**
     * Save resumable state. Goes to cmi.suspend_data (4,096 chars in SCORM 1.2,
     * 64,000 in 2004). Without an LMS it goes to localStorage; inside one only with
     * data-local-save="on", for hosts that do not persist suspend_data.
     */
    save: function (state) {
      ensure();
      var s = JSON.stringify(state);
      if (!lms || LOCAL_SAVE) { try { localStorage.setItem(STORE_KEY, s); } catch (e) {} }
      if (!lms) return;
      var limit = ver === '1.2' ? 4096 : 64000;
      if (s.length > limit) { log('suspend_data too long (' + s.length + ' > ' + limit + '), LMS copy skipped'); return; }
      set(k('suspend'), s);
      set(k('exit'), 'suspend');
      commit();
    },
    load: function () {
      ensure();
      var raw = lms ? get(k('suspend')) : '';
      if (!raw && (!lms || LOCAL_SAVE)) { try { raw = localStorage.getItem(STORE_KEY) || ''; } catch (e) {} }
      try { return raw ? JSON.parse(raw) : null; } catch (e) { return null; }
    },

    learner: function () { ensure(); return lms ? { id: get(k('id')), name: get(k('name')) } : null; },

    /** Raw access for anything not covered above. */
    get: function (key) { ensure(); return get(key); },
    set: function (key, value) { ensure(); return set(key, value); },
    commit: function () { ensure(); return commit(); },

    /** Send session time and close the session. Called automatically on pagehide. */
    finish: function () {
      if (!lms || finished) return;
      set(k('time'), ver === '1.2' ? time12(Date.now() - t0) : time04(Date.now() - t0));
      commit();
      call('LMSFinish', 'Terminate', ['']);
      finished = true;
    }
  };

  // Methods that read or write LMS data connect first when called before the automatic start,
  // so content can call load() or resumeLocation() while it sets itself up.
  function ensure() { if (!started) { try { RT.start(); } catch (e) { log('start failed', e); } } }

  window.ScormRT = RT;

  // Otherwise start after the page has rendered, so content shows even if the LMS handshake fails.
  function boot() { setTimeout(function () { try { RT.start(); } catch (e) { log('start failed', e); } }, 0); }
  if (document.readyState === 'complete') boot(); else window.addEventListener('load', boot);

  window.addEventListener('pagehide', function () { try { RT.finish(); } catch (e) {} });
  // beforeunload can still be canceled (a "leave site?" prompt), so it only saves; pagehide closes.
  window.addEventListener('beforeunload', function () { try { commit(); } catch (e) {} });
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') { try { commit(); } catch (e) {} }
  });
})();
