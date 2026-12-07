(() => {
  "use strict";

  const TOKEN = new URLSearchParams(location.search).get("t") || "";
  const $ = (s, r = document) => r.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const clip = (s, n) => {
    const t = String(s || "").replace(/\s+/g, " ").trim();
    return t.length > n ? `${t.slice(0, n - 1)}…` : t;
  };
  const post = (path, body) =>
    fetch(`${path}?t=${encodeURIComponent(TOKEN)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    })
      .then((r) => r.json())
      .catch(() => ({}));

  const TYPES = {
    topic: "Topic", idea: "Idea", option: "Option", decision: "Decision", question: "Question",
    action: "Action", risk: "Risk", insight: "Insight", fact: "Fact", note: "Note",
  };
  const TYPE_ORDER = ["idea", "option", "decision", "question", "action", "risk", "insight", "fact", "note"];
  const STATUS = ["open", "resolved", "decided", "parked", "rejected", "done"];
  const EDGE_TEXT = {
    relates: "", leads_to: "leads to", supports: "supports", contradicts: "contradicts", depends_on: "depends on",
    answers: "answers", alternative: "alternative", refines: "refines", part_of: "part of",
  };
  const ZONE_HUES = ["#6b7cff", "#14a38f", "#d9468f", "#d08a00", "#1f8fd6", "#7a9a12", "#e0662c", "#8b5cf6"];

  // Lanes layout: one horizontal lane per topic in story order, two time-aligned rows per lane.
  const COL = 262;
  const ROW_GAP = 56;
  const BAND_GAP = 64;
  const LANE_GAP = 130;
  const NEST_INDENT = 40;
  // Zoom thresholds: below FAR card titles switch to labels held at a constant screen size.
  const FAR = 0.68;
  const READABLE = 0.72;
  const MIN_FAR = 0.29;
  const INSET = { top: 50, bottom: 64, side: 44 };

  const root = document.documentElement;
  const cssVar = (n) => getComputedStyle(root).getPropertyValue(n).trim();
  const hueOf = (id) => ZONE_HUES[[...id].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7) % ZONE_HUES.length];

  let S = null;
  let view = { vNodes: new Map(), vEdges: new Map() };
  let collapsed = new Set();
  const hiddenTypes = new Set();
  let follow = true;
  let firstRender = true;
  let lastFocusAt = 0;
  let lastLayoutRev = 0;
  let focusIds = [];
  let suppressSelect = false;
  let searchTerm = "";
  let noteMode = null;
  let chatMode = false;
  let chatSig = "";
  let PREVIEW = null;
  let SETTINGS = null;
  let facTab = "chat";
  let lastCols = null;
  let drawerSig = "";
  let pendingSelect = null;
  let story = [];
  let storyById = new Map();
  let storyIdx = -1;
  let insertIndex = new Map();
  let newCount = 0;
  let updCount = 0;

  const cards = new Map();
  const tapes = new Map();
  const layer = $("#cards");
  const stage = $("#stage");
  const drawer = $("#drawer");
  const tip = $("#tip");

  // ---------- model helpers ----------

  const topicOf = (id) => {
    const n = S.nodes[id];
    return n?.group && S.nodes[n.group]?.type === "topic" ? n.group : null;
  };
  const laneKey = (id) => (S.nodes[id]?.type === "topic" ? id : topicOf(id));
  const laneRow = (type) => (type === "option" || type === "decision" || type === "action" ? 1 : 0);
  const byStory = (a, b) => (a.createdTurn || 0) - (b.createdTurn || 0) || (insertIndex.get(a.id) ?? 0) - (insertIndex.get(b.id) ?? 0);
  const spanText = (t) => (t.first === t.last ? `T${t.first}` : `T${t.first}–${t.last}`);
  const isKey = (n) => n.type === "decision" || n.type === "question" || n.type === "risk" || (n.importance || 2) >= 3;

  function computeStory() {
    const nodes = Object.values(S.nodes);
    const span = (tid) => {
      let first = Infinity;
      let last = 0;
      const walk = (gid) => {
        for (const n of nodes) {
          if (n.group !== gid) continue;
          if (n.type === "topic") walk(n.id);
          else {
            first = Math.min(first, n.createdTurn || 0);
            last = Math.max(last, n.createdTurn || 0);
          }
        }
      };
      walk(tid);
      if (first === Infinity) first = last = S.nodes[tid].createdTurn || 0;
      return { first, last };
    };
    const out = [];
    const visit = (gid, depth) => {
      nodes
        .filter((n) => n.type === "topic" && (n.group || null) === gid)
        .map((t) => ({ id: t.id, depth, start: t.createdTurn || 0, ...span(t.id) }))
        .sort((a, b) => a.start - b.start || a.first - b.first || (insertIndex.get(a.id) ?? 0) - (insertIndex.get(b.id) ?? 0))
        .forEach((t) => {
          out.push(t);
          visit(t.id, depth + 1);
        });
    };
    visit(null, 0);
    out.forEach((t, i) => (t.order = i + 1));
    return out;
  }

  function topicInfo(topicId) {
    const kids = [];
    const walk = (gid) => {
      for (const n of Object.values(S.nodes)) {
        if (n.group !== gid) continue;
        if (n.type === "topic") walk(n.id);
        else kids.push(n);
      }
    };
    walk(topicId);
    kids.sort(byStory);
    const decisions = kids.filter((k) => k.type === "decision" && k.status !== "rejected");
    return {
      kids,
      count: kids.length,
      decision: decisions[decisions.length - 1] || null,
      openQ: kids.filter((k) => k.type === "question" && k.status === "open").length,
      openR: kids.filter((k) => k.type === "risk" && k.status === "open").length,
      fresh: kids.filter((k) => k.createdTurn === S.turn).length,
    };
  }

  // ---------- cytoscape ----------

  function buildStyle() {
    const edge = cssVar("--edge");
    const wall = cssVar("--wall");
    const ink2 = cssVar("--ink-2");
    const ink3 = cssVar("--ink-3");
    const zoneFill = Number(cssVar("--zone-fill")) || 0.06;
    const font = cssVar("--font") || "Segoe UI, sans-serif";
    return [
      { selector: "node", style: { "overlay-opacity": 0, "font-family": font } },
      {
        selector: "node.card, node.stack",
        style: { shape: "round-rectangle", width: "data(w)", height: "data(h)", "background-opacity": 0, "border-width": 0, label: "" },
      },
      {
        selector: "node.zone",
        style: {
          shape: "round-rectangle", "corner-radius": 16, "background-color": "data(hue)", "background-opacity": zoneFill,
          "border-width": 1.5, "border-style": "dashed", "border-dash-pattern": [7, 6], "border-color": "data(hue)", "border-opacity": 0.6,
          padding: "26px", label: "",
        },
      },
      { selector: "node.zone:selected", style: { "border-style": "solid", "border-width": 2.5, "border-opacity": 0.95, "background-opacity": zoneFill * 1.8 } },
      { selector: "node.zone.dim", style: { opacity: 0.35 } },
      {
        selector: "edge",
        style: {
          width: 2, "line-color": edge, "target-arrow-color": edge, "target-arrow-shape": "triangle", "arrow-scale": 0.8,
          "curve-style": "bezier", "line-cap": "round", opacity: 0.85, label: "data(text)", "font-size": 10.5, "font-weight": 600,
          color: ink3, "text-background-color": wall, "text-background-opacity": 1, "text-background-padding": "2px",
          "text-background-shape": "roundrectangle", "text-rotation": "none", "min-zoomed-font-size": 8,
          "font-family": font, "overlay-opacity": 0,
        },
      },
      { selector: 'edge[kind="contradicts"]', style: { "line-color": cssVar("--k-risk"), "target-arrow-color": cssVar("--k-risk"), "line-style": "dashed", "line-dash-pattern": [6, 5] } },
      { selector: 'edge[kind="supports"]', style: { "line-color": cssVar("--k-decision"), "target-arrow-color": cssVar("--k-decision") } },
      { selector: 'edge[kind="alternative"]', style: { "line-color": cssVar("--k-option"), "line-style": "dashed", "line-dash-pattern": [6, 5], "target-arrow-shape": "none" } },
      { selector: 'edge[kind="depends_on"]', style: { "line-style": "dotted" } },
      { selector: 'edge[kind="answers"]', style: { "line-color": cssVar("--k-question"), "target-arrow-color": cssVar("--k-question") } },
      { selector: 'edge[kind="refines"]', style: { "line-color": cssVar("--k-insight"), "target-arrow-color": cssVar("--k-insight") } },
      { selector: 'edge[kind="relates"]', style: { width: 1.2, opacity: 0.45, "target-arrow-shape": "none" } },
      {
        selector: "edge.spine",
        style: { width: 3, "line-color": ink2, "target-arrow-color": ink2, opacity: 1, "arrow-scale": 1, "font-size": 11.5, color: ink2, "z-index": 5 },
      },
      { selector: "edge.agg", style: { "line-style": "dashed", "line-dash-pattern": [2, 5], width: 1.6, label: "" } },
      { selector: "edge.hl", style: { width: 3.2, opacity: 1, "z-index": 9 } },
      { selector: "edge.dim", style: { opacity: 0.1 } },
    ];
  }

  const cy = cytoscape({
    container: $("#cy"),
    minZoom: 0.15,
    maxZoom: 2.2,
    boxSelectionEnabled: true,
    selectionType: "single",
    style: buildStyle(),
  });

  // ---------- overlay placement ----------

  function syncViewport() {
    const p = cy.pan();
    const z = cy.zoom();
    layer.style.transform = `translate(${p.x}px, ${p.y}px) scale(${z})`;
    layer.style.setProperty("--inv", Math.min(3, Math.max(1, 0.9 / z)).toFixed(3));
    layer.style.setProperty("--finv", Math.min(1 / MIN_FAR, 1 / z).toFixed(3));
    layer.classList.toggle("far", z < FAR);
    stage.style.backgroundSize = `${24 * z}px ${24 * z}px`;
    stage.style.backgroundPosition = `${p.x}px ${p.y}px`;
    hideTip();
  }
  cy.on("viewport", syncViewport);

  const dirty = new Set();
  let raf = 0;
  function markDirty(id) {
    dirty.add(id);
    if (!raf) raf = requestAnimationFrame(flush);
  }
  function flush() {
    raf = 0;
    const zones = new Set();
    for (const id of dirty) {
      const n = cy.getElementById(id);
      if (n.empty()) continue;
      if (n.hasClass("zone")) zones.add(id);
      else placeCard(n);
      n.ancestors().forEach((a) => zones.add(a.id()));
    }
    dirty.clear();
    zones.forEach(placeTape);
  }
  function placeCard(n) {
    const el = cards.get(n.id());
    if (!el) return;
    const p = n.position();
    el.style.transform = `translate(${p.x}px, ${p.y}px) translate(-50%, -50%)`;
  }
  function placeTape(id) {
    const t = tapes.get(id);
    const n = cy.getElementById(id);
    if (!t || n.empty()) return;
    const bb = n.boundingBox({ includeLabels: false, includeOverlays: false });
    t.style.transform = `translate(${bb.x1 + 18}px, ${bb.y1}px) translate(0, -50%)`;
  }
  cy.on("position", "node", (e) => markDirty(e.target.id()));
  cy.on("drag", "node.zone", (e) => e.target.descendants().forEach((d) => markDirty(d.id())));

  // ---------- view model ----------

  function computeView() {
    const nodes = S.nodes;
    const typeHidden = (n) => n.type !== "topic" && hiddenTypes.has(n.type);
    const parentOf = (n) => (n.group && nodes[n.group]?.type === "topic" ? n.group : null);
    const repOf = (id) => {
      let rep = id;
      let cur = nodes[id];
      let guard = 0;
      while (cur && parentOf(cur) && guard++ < 20) {
        if (collapsed.has(parentOf(cur))) rep = parentOf(cur);
        cur = nodes[parentOf(cur)];
      }
      return rep;
    };
    const depthOf = (n) => {
      let d = 0;
      let cur = n;
      while (cur && parentOf(cur) && d < 20) {
        cur = nodes[parentOf(cur)];
        d++;
      }
      return d;
    };
    const vNodes = new Map();
    for (const n of Object.values(nodes)) {
      if (typeHidden(n) || repOf(n.id) !== n.id) continue;
      vNodes.set(n.id, { n, parent: parentOf(n), depth: depthOf(n), kind: "card" });
    }
    const hasChild = new Set();
    for (const v of vNodes.values()) if (v.parent) hasChild.add(v.parent);
    for (const v of vNodes.values()) {
      if (v.n.type === "topic") v.kind = hasChild.has(v.n.id) && !collapsed.has(v.n.id) ? "zone" : "stack";
    }
    const vEdges = new Map();
    for (const e of Object.values(S.edges)) {
      const a0 = nodes[e.source];
      const b0 = nodes[e.target];
      if (!a0 || !b0 || typeHidden(a0) || typeHidden(b0)) continue;
      const a = repOf(e.source);
      const b = repOf(e.target);
      if (a === b || !vNodes.has(a) || !vNodes.has(b)) continue;
      const agg = a !== e.source || b !== e.target;
      const id = agg ? `agg:${a}__${b}` : e.id;
      if (vEdges.has(id)) continue;
      const spine = !agg && e.kind === "leads_to" && laneKey(e.source) !== laneKey(e.target);
      vEdges.set(id, { id, source: a, target: b, kind: agg ? "relates" : e.kind, text: agg ? "" : e.label || EDGE_TEXT[e.kind] || "", agg, spine });
    }
    return { vNodes, vEdges, repOf };
  }

  const visibleRep = (id) => (view.repOf ? view.repOf(id) : id);

  // ---------- overlays ----------

  function cardHtml(n) {
    const isNew = S.turn > 0 && n.createdTurn === S.turn && newCount <= 5;
    const isUpd = !isNew && S.turn > 0 && n.updatedTurn === S.turn && n.createdTurn !== S.turn && updCount <= 5;
    const defaultStatus = n.type === "decision" ? "decided" : "open";
    const status = n.status && n.status !== defaultStatus ? `<span class="pill s-${esc(n.status)}">${esc(n.status)}</span>` : "";
    const by = n.createdBy === "user" ? `<span class="by">yours</span>` : "";
    const flag = isNew ? '<span class="new">New</span>' : isUpd ? '<span class="new upd">Updated</span>' : "";
    const turn = n.createdTurn ? `<i class="tn">T${n.createdTurn}</i>` : "";
    return `<span class="tab">${TYPES[n.type] || "Idea"}${turn}</span>${flag}<div class="title"><span class="hl">${esc(n.label)}</span></div><div class="meta">${status}${by}</div><div class="far-label">${esc(n.label)}</div>`;
  }

  function stackHtml(n) {
    const info = topicInfo(n.id);
    const t = storyById.get(n.id);
    const ord = t ? `<b class="ord">${t.order}</b>` : "";
    const span = t ? `<span class="tr">${spanText(t)}</span>` : "";
    const outcome = info.decision
      ? `<div class="outcome"><span class="ok" aria-hidden="true">✓</span>${esc(info.decision.label)}</div>`
      : n.summary
        ? `<div class="outcome plain">${esc(clip(n.summary, 110))}</div>`
        : "";
    const flags = [
      info.openQ ? `<span class="fq">${info.openQ} open question${info.openQ === 1 ? "" : "s"}</span>` : "",
      info.openR ? `<span class="fr">${info.openR} open risk${info.openR === 1 ? "" : "s"}</span>` : "",
    ].join("");
    const count = info.count ? `${info.count} item${info.count === 1 ? "" : "s"}` : "Empty topic";
    const far = `${t ? `${t.order} · ` : ""}${n.label}${info.decision ? ` — ✓ ${info.decision.label}` : n.summary ? ` — ${clip(n.summary.replace(/^T[\d–-]+\s*·\s*/, ""), 70)}` : ""}`;
    return `<span class="tape">${ord}${esc(n.label)}${span}</span>${outcome}<div class="count">${count}${flags ? ` ${flags}` : ""}</div><div class="far-label">${esc(far)}</div>`;
  }

  function ensureOverlay(v) {
    const { n, kind } = v;
    let el = cards.get(n.id);
    if (el && el.dataset.kind !== kind) {
      el.remove();
      cards.delete(n.id);
      el = null;
    }
    if (!el) {
      el = document.createElement("div");
      el.dataset.kind = kind;
      layer.appendChild(el);
      cards.set(n.id, el);
      if (!firstRender) {
        el.classList.add("enter");
        setTimeout(() => el.classList.remove("enter"), 800);
      }
    }
    const keep = ["sel", "dim", "match", "focus", "enter"].filter((c) => el.classList.contains(c));
    const base = kind === "stack" ? "stack key" : `card t-${n.type} s-${n.status} imp-${n.importance || 2}${isKey(n) ? " key" : ""}`;
    el.className = `${base} ${keep.join(" ")}`.trim();
    el.style.setProperty("--k", `var(--k-${n.type})`);
    const html = kind === "stack" ? stackHtml(n) : cardHtml(n);
    if (el._html !== html) {
      el.innerHTML = html;
      el._html = html;
    }
    v.w = el.offsetWidth;
    v.h = el.offsetHeight;
  }

  function ensureTape(v) {
    let t = tapes.get(v.n.id);
    if (!t) {
      t = document.createElement("div");
      t.className = "zone-tape";
      t.dataset.id = v.n.id;
      t.addEventListener("click", (e) => {
        e.stopPropagation();
        toggleCollapse(t.dataset.id);
      });
      layer.appendChild(t);
      tapes.set(v.n.id, t);
    }
    const st = storyById.get(v.n.id);
    const info = newCount > 5 ? topicInfo(v.n.id) : null;
    const fresh = info?.fresh ? `<span class="nw">${info.fresh} new</span>` : "";
    const html = `<button class="tape" title="Collapse this topic">${st ? `<b class="ord">${st.order}</b>` : ""}${esc(v.n.label)}${st ? `<span class="tr">${spanText(st)}</span>` : ""}${fresh}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 15 6-6 6 6"/></svg></button>`;
    if (t._html !== html) {
      t.innerHTML = html;
      t._html = html;
    }
  }

  function dropOverlay(id) {
    cards.get(id)?.remove();
    cards.delete(id);
  }
  function dropTape(id) {
    tapes.get(id)?.remove();
    tapes.delete(id);
  }

  // ---------- placement (lanes) ----------
  // The canvas arranges itself: one lane per topic in story order (top to bottom); inside a lane,
  // cards follow turn order left to right and wrap into rows sized to the panel, so the map grows
  // downward. Order never changes, so a card only moves when a lane above it grows or it changes
  // topic. Cards the user drags are pinned and stay put until Tidy.

  function sizeOf(id) {
    const el = cards.get(id);
    if (el && el.offsetWidth) return { w: el.offsetWidth, h: el.offsetHeight };
    return { w: (S.nodes[id]?.importance || 2) >= 3 ? 236 : 208, h: 86 };
  }
  function isWithin(topicId, laneId) {
    let cur = laneId;
    let guard = 0;
    while (cur && guard++ < 20) {
      if (cur === topicId) return true;
      cur = topicOf(cur);
    }
    return false;
  }

  // Cards per lane row: the user's/facilitator's choice, or as many as stay readable in this panel.
  function autoColumns() {
    const w = Math.max(320, cy.width() || 760);
    return Math.max(3, Math.min(6, Math.floor((w / 0.62 - 80) / COL)));
  }
  // Cards per row: this map's own choice, else the facilitator settings' default, else fit the panel.
  function fixedColumns() {
    const own = Number(S?.view?.cols);
    if (own >= 1) return Math.min(8, Math.round(own));
    const def = Number(SETTINGS?.cols);
    return def >= 1 ? Math.min(8, Math.round(def)) : 0;
  }
  function columns() {
    return fixedColumns() || autoColumns();
  }

  function lanesLayout() {
    const cols = columns();
    const pos = {};
    const vis = view.vNodes;
    const pinned = (id) => !!S.nodes[id]?.pinned;
    let y = 0;
    const lanes = [...story.map((t) => ({ id: t.id, depth: t.depth })), { id: null, depth: 0 }];
    for (const lane of lanes) {
      if (lane.id && !vis.has(lane.id)) continue;
      const x0 = lane.depth * NEST_INDENT;
      const v = lane.id ? vis.get(lane.id) : null;
      if (v && v.kind === "stack") {
        const sz = sizeOf(lane.id);
        if (!pinned(lane.id)) pos[lane.id] = { x: x0 + sz.w / 2, y: y + sz.h / 2 };
        y += sz.h + LANE_GAP;
        continue;
      }
      const items = Object.values(S.nodes)
        .filter((n) => n.type !== "topic" && topicOf(n.id) === lane.id && vis.has(n.id) && !pinned(n.id))
        .sort(byStory);
      if (!items.length) {
        if (lane.id) y += 48;
        continue;
      }
      const slots = [];
      const rowNext = [0, 0];
      let lastCol = 0;
      for (const n of items) {
        const r = laneRow(n.type);
        const c = Math.max(rowNext[r], lastCol);
        rowNext[r] = c + 1;
        lastCol = c;
        slots.push({ n, r, c, sz: sizeOf(n.id) });
      }
      const bands = new Map();
      for (const s of slots) {
        const b = Math.floor(s.c / cols);
        if (!bands.has(b)) bands.set(b, []);
        bands.get(b).push(s);
      }
      const bandKeys = [...bands.keys()].sort((a, b) => a - b);
      bandKeys.forEach((b, bi) => {
        const band = bands.get(b);
        const h0 = Math.max(0, ...band.filter((s) => s.r === 0).map((s) => s.sz.h));
        const h1 = Math.max(0, ...band.filter((s) => s.r === 1).map((s) => s.sz.h));
        const y0 = y + h0 / 2;
        const y1 = y + (h0 ? h0 + ROW_GAP : 0) + h1 / 2;
        for (const s of band) pos[s.n.id] = { x: x0 + (s.c % cols) * COL + s.sz.w / 2, y: s.r === 0 ? y0 : y1 };
        y += h0 + (h0 && h1 ? ROW_GAP : 0) + h1 + (bi < bandKeys.length - 1 ? BAND_GAP : 0);
      });
      y += LANE_GAP;
    }
    return pos;
  }

  let saveT = 0;
  function arrange({ animate = true, fresh = new Set() } = {}) {
    const pos = lanesLayout();
    let moved = false;
    cy.nodes().forEach((n) => {
      if (n.isParent()) return;
      const p = pos[n.id()];
      if (!p) return;
      const cur = n.position();
      if (Math.abs(cur.x - p.x) < 1 && Math.abs(cur.y - p.y) < 1) return;
      moved = true;
      n.stop();
      if (!animate || fresh.has(n.id())) n.position(p);
      else n.animate({ position: p }, { duration: 550, easing: "ease-out-cubic" });
    });
    if (moved) {
      clearTimeout(saveT);
      saveT = setTimeout(savePositions, 700);
    }
    const auto = autoColumns();
    if (S.view?.autoCols !== auto) {
      S.view = { ...(S.view || {}), autoCols: auto };
      post("/api/view", { autoCols: auto });
    }
  }

  async function tidy() {
    for (const n of Object.values(S.nodes)) n.pinned = false;
    await post("/api/pin", { id: "*", pinned: false });
    arrange({ animate: true });
  }

  // ---------- reconcile ----------

  function rebuild({ animate = true } = {}) {
    view = computeView();
    const v = view;

    for (const x of v.vNodes.values()) {
      if (x.kind === "zone") {
        dropOverlay(x.n.id);
        ensureTape(x);
      } else {
        dropTape(x.n.id);
        ensureOverlay(x);
      }
    }
    for (const id of [...cards.keys()]) if (!v.vNodes.has(id)) dropOverlay(id);
    for (const id of [...tapes.keys()]) if (!v.vNodes.has(id)) dropTape(id);

    const fresh = new Set();
    const order = [...v.vNodes.values()].sort((a, b) => a.depth - b.depth);
    cy.batch(() => {
      for (const x of order) {
        const n = x.n;
        let ele = cy.getElementById(n.id);
        if (ele.nonempty() && ele.hasClass("zone") !== (x.kind === "zone")) {
          ele.remove();
          ele = cy.collection();
        }
        if (ele.empty()) {
          const p = x.kind !== "zone" && n.pos ? { x: n.pos.x, y: n.pos.y } : { x: 0, y: 0 };
          cy.add({ group: "nodes", data: { id: n.id, parent: x.parent || undefined, w: x.w, h: x.h, hue: hueOf(n.id) }, classes: x.kind, position: p });
          if (!n.pos || firstRender) fresh.add(n.id);
        } else {
          const cur = ele.parent().nonempty() ? ele.parent().id() : null;
          if (cur !== (x.parent || null)) {
            const wasSel = ele.selected();
            ele = ele.move({ parent: x.parent || null });
            if (wasSel) ele.select();
          }
          if (!ele.hasClass(x.kind) || ele.classes().length !== 1) ele.classes(x.kind);
          ele.data({ w: x.w, h: x.h, hue: hueOf(n.id) });
        }
      }
      cy.nodes().forEach((ele) => {
        if (ele.inside() && !v.vNodes.has(ele.id())) ele.remove();
      });
      cy.edges().forEach((e) => {
        if (!v.vEdges.has(e.id())) e.remove();
      });
      for (const e of v.vEdges.values()) {
        const cls = e.agg ? "agg" : e.spine ? "spine" : "";
        const ex = cy.getElementById(e.id);
        if (ex.empty()) cy.add({ group: "edges", data: { id: e.id, source: e.source, target: e.target, kind: e.kind, text: e.text }, classes: cls, selectable: false });
        else {
          ex.data({ kind: e.kind, text: e.text });
          ex.classes(cls);
        }
      }
    });

    arrange({ animate: animate && !firstRender, fresh });
    cy.nodes().forEach((n) => markDirty(n.id()));
    decorate();
  }

  function savePositions() {
    const positions = {};
    cy.nodes().forEach((n) => {
      if (n.isParent()) return;
      const p = n.position();
      positions[n.id()] = { x: p.x, y: p.y };
      if (S.nodes[n.id()]) S.nodes[n.id()].pos = { x: Math.round(p.x), y: Math.round(p.y) };
    });
    post("/api/positions", { positions });
  }
  // ---------- camera ----------

  function sheetWidth() {
    return drawer.classList.contains("closed") ? 0 : drawer.offsetWidth + 24;
  }

  function viewBox() {
    const W = Math.max(200, cy.width() - sheetWidth());
    const H = cy.height();
    return { w: Math.max(120, W - 2 * INSET.side), h: Math.max(120, H - INSET.top - INSET.bottom), x: INSET.side, y: INSET.top };
  }

  function fitZoom(coll) {
    const bb = coll.boundingBox();
    const vb = viewBox();
    return Math.min(vb.w / Math.max(bb.w, 1), vb.h / Math.max(bb.h, 1), 1);
  }

  function frame(coll, { maxZoom = 1, zoomIn = false, minZoom = 0, animate = true, alignStart = false } = {}) {
    if (!coll || coll.empty()) return;
    const bb = coll.boundingBox();
    const vb = viewBox();
    const fit = Math.min(vb.w / Math.max(bb.w, 1), vb.h / Math.max(bb.h, 1), maxZoom);
    let z = fit;
    if (!zoomIn) z = Math.min(z, cy.zoom());
    z = Math.max(cy.minZoom(), minZoom, z);
    const pan = { x: vb.x + vb.w / 2 - z * (bb.x1 + bb.w / 2), y: vb.y + vb.h / 2 - z * (bb.y1 + bb.h / 2) };
    // Too big to fit at this zoom: show its beginning (top-left) rather than its middle.
    if (alignStart && bb.w * z > vb.w) pan.x = vb.x - z * bb.x1;
    if (alignStart && bb.h * z > vb.h) pan.y = vb.y + 14 - z * bb.y1;
    cy.stop();
    if (animate) cy.animate({ zoom: z, pan }, { duration: 600, easing: "ease-in-out-cubic" });
    else cy.viewport({ zoom: z, pan });
  }

  function fitAll(animate = true) {
    frame(cy.elements(), { maxZoom: 1, zoomIn: true, animate });
  }

  function openingCamera() {
    if (cy.elements().empty()) return;
    const all = fitZoom(cy.elements());
    const returning = !S.focus?.at || Date.now() - S.focus.at > 10 * 60 * 1000;
    if (all >= READABLE) return fitAll(false);
    if (returning) {
      if (all >= MIN_FAR) return fitAll(false);
      return goStory(0, { animate: false });
    }
    const recent = Object.values(S.nodes).filter((n) => n.updatedTurn >= S.turn).map((n) => n.id);
    const ids = focusIds.length ? focusIds : recent;
    const core = cy.collection();
    for (const id of ids) {
      const e = cy.getElementById(visibleRep(id));
      if (e.nonempty()) core.merge(e);
    }
    if (core.empty()) return fitAll(false);
    const around = core.union(core.closedNeighborhood("node"));
    const target = fitZoom(around) >= READABLE ? around : fitZoom(core) >= READABLE ? core : core.first();
    frame(target, { maxZoom: 1, zoomIn: true, minZoom: READABLE, animate: false });
    if (!sessionStorage.getItem("tm-open-tip")) {
      sessionStorage.setItem("tm-open-tip", "1");
      setTimeout(() => toast("Showing what Copilot is discussing. F fits the whole map; → walks the story."), 600);
    }
  }

  function reveal(ids, { force = false } = {}) {
    const coll = cy.collection();
    for (const id of ids) {
      const e = cy.getElementById(visibleRep(id));
      if (e.nonempty()) coll.merge(e);
    }
    if (coll.empty()) return;
    if (!force) {
      const bb = coll.boundingBox();
      const ext = cy.extent();
      const z = cy.zoom();
      const inView =
        bb.x1 >= ext.x1 + INSET.side / z && bb.x2 <= ext.x2 - (sheetWidth() + INSET.side) / z && bb.y1 >= ext.y1 + INSET.top / z && bb.y2 <= ext.y2 - INSET.bottom / z;
      if (inView && z >= READABLE) return;
    }
    frame(coll, { maxZoom: 1.1, zoomIn: force || cy.zoom() < READABLE, minZoom: READABLE });
  }

  // ---------- story navigation ----------

  function storyMembers(topicId) {
    const ids = new Set([topicId]);
    for (const k of topicInfo(topicId).kids) ids.add(visibleRep(k.id));
    for (const t of story) if (isWithin(topicId, t.id)) ids.add(t.id);
    return ids;
  }

  function renderStory() {
    const bar = $("#story");
    if (!story.length) {
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");
    const label = bar.querySelector(".st-label");
    if (storyIdx < 0) {
      label.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>Walk through ${story.length} topic${story.length === 1 ? "" : "s"}`;
      label.title = "Start at the first topic (→)";
    } else {
      const t = story[storyIdx];
      label.innerHTML = `<b>${t.order}/${story.length}</b><span class="st-name">${esc(S.nodes[t.id]?.label)}</span><span class="st-t">${spanText(t)}</span>`;
      label.title = "Frame this topic again";
    }
    bar.querySelector(".st-prev").disabled = storyIdx < 0;
    bar.querySelector(".st-next").disabled = storyIdx >= story.length - 1;
    bar.classList.toggle("active", storyIdx >= 0);
  }

  function goStory(i, { animate = true } = {}) {
    storyIdx = Math.max(-1, Math.min(story.length - 1, i));
    renderStory();
    decorate();
    if (storyIdx < 0) return fitAll(animate);
    const t = story[storyIdx];
    const ele = cy.getElementById(visibleRep(t.id));
    if (ele.empty()) return;
    frame(ele, { maxZoom: 1, zoomIn: true, minZoom: READABLE, alignStart: true, animate });
  }

  $("#story .st-prev").addEventListener("click", () => goStory(storyIdx - 1));
  $("#story .st-next").addEventListener("click", () => goStory(storyIdx + 1));
  $("#story .st-label").addEventListener("click", () => goStory(storyIdx < 0 ? 0 : storyIdx));

  // ---------- decoration ----------

  const selectedIds = () => cy.$("node:selected").map((n) => n.id()).filter((id) => S?.nodes[id]);

  function matchesSearch(id) {
    const n = S.nodes[id];
    if (!n || !searchTerm) return false;
    const t = searchTerm.toLowerCase();
    return n.label.toLowerCase().includes(t) || (n.summary || "").toLowerCase().includes(t);
  }

  function decorate() {
    const sel = new Set(cy.$("node:selected").map((n) => n.id()));
    const focus = new Set(focusIds.map(visibleRep));
    const inStory = storyIdx >= 0 && story[storyIdx] ? storyMembers(story[storyIdx].id) : null;
    const dimmed = (id) => (searchTerm ? !matchesSearch(id) : inStory ? !inStory.has(id) : false);
    for (const [id, el] of cards) {
      el.classList.toggle("sel", sel.has(id));
      el.classList.toggle("focus", focus.has(id));
      el.classList.toggle("match", !!searchTerm && matchesSearch(id));
      el.classList.toggle("dim", dimmed(id));
    }
    for (const [id, t] of tapes) t.classList.toggle("dim", dimmed(id));
    cy.nodes(".zone").forEach((z) => z.toggleClass("dim", !!inStory && !inStory.has(z.id()) && !searchTerm));
    cy.edges().removeClass("hl");
    cy.$("node:selected").connectedEdges().addClass("hl");
    cy.edges().forEach((e) => e.toggleClass("dim", searchTerm ? true : inStory ? !(inStory.has(e.source().id()) || inStory.has(e.target().id())) : false));
  }

  function dimAround(n) {
    if (searchTerm) return;
    const keep = n.closedNeighborhood().union(n.ancestors());
    const keepIds = new Set(keep.map((x) => x.id()));
    for (const [id, el] of cards) el.classList.toggle("dim", !keepIds.has(id));
    for (const [id, t] of tapes) t.classList.toggle("dim", !keepIds.has(id));
    cy.edges().forEach((e) => e.toggleClass("dim", !keep.contains(e)));
  }

  // ---------- hover tip ----------

  let hoverT = 0;
  let tipT = 0;
  function hideTip() {
    clearTimeout(tipT);
    tip.classList.remove("show");
  }
  function showTip(n) {
    const d = S.nodes[n.id()];
    if (!d) return;
    let body = "";
    if (n.hasClass("stack")) {
      const kids = topicInfo(d.id).kids.slice(0, 8);
      const list = kids.length ? kids.map((k) => `• ${esc(k.label)}`).join("<br>") : "Empty topic";
      body = d.summary ? `${esc(d.summary)}<br><br>${list}` : list;
    } else {
      if (!d.summary) return;
      body = esc(d.summary);
    }
    tip.innerHTML = `<b>${esc(d.label)}</b>${body}`;
    const rect = stage.getBoundingClientRect();
    const bb = n.renderedBoundingBox();
    const left = Math.min(Math.max(8, rect.left + bb.x1), window.innerWidth - 316);
    let top = rect.top + bb.y2 + 10;
    if (top + 140 > window.innerHeight) top = Math.max(8, rect.top + bb.y1 - 10 - tip.offsetHeight);
    tip.style.left = `${left}px`;
    tip.style.top = `${top}px`;
    tip.classList.add("show");
  }
  cy.on("mouseover", "node", (e) => {
    const n = e.target;
    if (n.hasClass("zone")) return;
    $("#cy").style.cursor = "pointer";
    clearTimeout(hoverT);
    hoverT = setTimeout(() => dimAround(n), 140);
    clearTimeout(tipT);
    tipT = setTimeout(() => showTip(n), 550);
  });
  cy.on("mouseout", "node", () => {
    $("#cy").style.cursor = "";
    clearTimeout(hoverT);
    decorate();
    hideTip();
  });
  cy.on("grab pan zoom", hideTip);

  // ---------- selection ----------

  let selTimer = 0;
  cy.on("select unselect", "node", () => {
    decorate();
    clearTimeout(selTimer);
    selTimer = setTimeout(() => {
      noteMode = null;
      renderDrawer(true);
      if (!suppressSelect) post("/api/select", { ids: selectedIds() });
    }, 90);
  });

  // A card the user drags stays where they put it (until Tidy); dragging a topic moves its cards.
  cy.on("dragfree", "node", (e) => {
    const t = e.target;
    const moved = t.isParent() ? t.descendants().filter((d) => !d.isParent()) : t;
    moved.forEach((d) => {
      const n = S.nodes[d.id()];
      if (!n || n.pinned) return;
      n.pinned = true;
      post("/api/pin", { id: d.id(), pinned: true });
    });
    savePositions();
  });

  let resizeT = 0;
  window.addEventListener("resize", () => {
    clearTimeout(resizeT);
    resizeT = setTimeout(() => S && !fixedColumns() && arrange({ animate: true }), 400);
  });

  cy.on("dbltap", (e) => {
    if (e.target === cy) openNote(e.position);
    else if (e.target.hasClass("stack")) toggleCollapse(e.target.id());
  });

  function selectOnly(id) {
    const rep = visibleRep(id);
    const ele = cy.getElementById(rep);
    if (ele.empty()) return;
    cy.$(":selected").unselect();
    ele.select();
    reveal([rep]);
  }

  function toggleCollapse(id) {
    if (collapsed.has(id)) collapsed.delete(id);
    else collapsed.add(id);
    post("/api/view", { collapsed: [...collapsed] });
    hideTip();
    rebuild();
    renderDrawer(true);
  }

  // ---------- side sheet ----------

  function linksOf(id) {
    const out = [];
    for (const e of Object.values(S.edges)) {
      const verb = EDGE_TEXT[e.kind] || "relates to";
      if (e.source === id && S.nodes[e.target]) out.push({ node: S.nodes[e.target], text: `${e.label || verb} →` });
      else if (e.target === id && S.nodes[e.source]) out.push({ node: S.nodes[e.source], text: `← ${e.label || verb}` });
    }
    return out;
  }

  const linkBtn = (node, text) =>
    `<button class="d-link" data-id="${esc(node.id)}" style="--k:var(--k-${node.type})"><i></i>${text ? `<em>${esc(text)}</em>` : ""}<span>${esc(node.label)}</span></button>`;

  function turnHtml(t) {
    const tr = S.turns[t] || {};
    const you = tr.user ? `<p><b>You</b>${esc(tr.user)}</p>` : "";
    const cop = tr.assistant ? `<details><summary>Copilot's reply</summary><p>${esc(tr.assistant)}</p></details>` : "";
    return `<div class="turn"><div class="tn">Turn ${t}</div>${you}${cop || (!you ? "<p>No excerpt recorded.</p>" : "")}</div>`;
  }

  const closeIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  const askBlock = (quick) => `
    <div class="d-ask">
      <div class="quick">${quick.map(([label, q]) => `<button data-q="${esc(q)}">${esc(label)}</button>`).join("")}</div>
      <div class="ask-row"><textarea class="ask" rows="1" placeholder="Ask Copilot about this…" aria-label="Ask Copilot"></textarea><button class="send" disabled>Send</button></div>
    </div>`;

  // Exactly what reaches Copilot with the next message: a short pointer (Copilot already has the
  // conversation), plus a briefing only when the item's turns were compacted out of its context.
  function previewHtml(ids) {
    const key = [...new Set(ids)].sort().join(",");
    const p = PREVIEW && PREVIEW.key === key ? PREVIEW : null;
    if (!p) return "";
    let brief = "";
    if (p.briefing) {
      if (p.briefStatus === "ready" && p.briefText) brief = `<p class="b-note">Plus the facilitator's briefing, because these turns were compacted out of Copilot's memory:</p><p class="b-text">${esc(p.briefText)}</p>`;
      else if (p.briefStatus === "error") brief = "<p class=\"b-note\">These turns were compacted out of Copilot's memory; the facilitator couldn't brief, so Copilot gets the map's notes instead.</p>";
      else brief = '<p class="b-wait"><i class="spin" aria-hidden="true"></i>These turns were compacted out of Copilot\'s memory, so the facilitator is preparing a briefing…</p>';
    }
    const edits = p.edits?.length ? `<p class="b-note">Plus your map edits since the last reply:</p><ul class="b-edits">${p.edits.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : "";
    return `<div class="d-sec d-brief"><h4>What Copilot will be told</h4><p class="b-text b-pointer">${esc(p.text)}</p>${brief}${edits}</div>`;
  }

  const seenText = (many) => `Copilot gets a pointer to ${many ? "these" : "this"} with your next message. It already has the conversation, so nothing is repeated.`;

  function singleHtml(n) {
    const links = linksOf(n.id);
    const kids = n.type === "topic" ? topicInfo(n.id).kids : [];
    const turns = [...(n.turns || [])].sort((a, b) => a - b);
    const l = n.label;
    const st = storyById.get(n.id);
    const status = n.type !== "topic"
      ? `<select class="d-status" aria-label="Status">${STATUS.map((s) => `<option value="${s}" ${s === n.status ? "selected" : ""}>${s}</option>`).join("")}</select>`
      : `<span class="d-order">Topic ${st ? `${st.order} of ${story.length} · ${spanText(st)}` : ""}</span>`;
    return `
      <div class="d-scroll">
        <div class="d-head"><span class="d-kind" style="--k:var(--k-${n.type})">${TYPES[n.type]}</span>${status}<button class="d-close" aria-label="Close" title="Close (Esc)">${closeIcon}</button></div>
        <div class="d-title" contenteditable="plaintext-only" spellcheck="false" data-field="label">${esc(l)}</div>
        <div class="d-sum" contenteditable="plaintext-only" data-field="summary" data-ph="${n.type === "topic" ? "Outcome so far…" : "Add a short description…"}">${esc(n.summary)}</div>
        <div class="d-seen"><span class="mark">Selected</span>${seenText(false)}</div>
        ${previewHtml([n.id])}
        ${kids.length ? `<div class="d-sec"><h4>In this topic · ${kids.length}</h4><div class="d-links">${kids.map((c) => linkBtn(c, `T${c.createdTurn}`)).join("")}</div></div>` : ""}
        ${links.length ? `<div class="d-sec"><h4>Connections</h4><div class="d-links">${links.map((x) => linkBtn(x.node, x.text)).join("")}</div></div>` : ""}
        ${turns.length ? `<div class="d-sec"><h4>Where it came up</h4>${turns.map(turnHtml).join("")}</div>` : ""}
        <div class="d-foot">
          ${n.type === "topic" ? `<button class="sbtn" data-act="collapse">${collapsed.has(n.id) ? "Expand topic" : "Collapse topic"}</button>` : ""}
          <button class="sbtn danger" data-act="remove">Remove</button>
          <code title="Item id">${esc(n.id)}</code>
        </div>
      </div>
      ${askBlock([
        ["Go deeper", `Let's go deeper on “${l}”.`],
        ["Challenge it", `Challenge “${l}”: what are its weaknesses, risks or counter-arguments?`],
        ["Next steps", `What are the concrete next steps for “${l}”?`],
      ])}`;
  }

  function multiHtml(nodes) {
    const names = nodes.map((n) => `“${n.label}”`).join(", ");
    return `
      <div class="d-scroll">
        <div class="d-head"><span class="d-kind" style="--k:var(--k-topic)">${nodes.length} selected</span><button class="d-close" aria-label="Close" title="Close (Esc)">${closeIcon}</button></div>
        <div class="d-seen"><span class="mark">Selected</span>${seenText(true)}</div>
        ${previewHtml(nodes.map((n) => n.id))}
        <div class="d-sec"><div class="d-links">${nodes.map((n) => linkBtn(n, TYPES[n.type])).join("")}</div></div>
      </div>
      ${askBlock([
        ["Compare", `Compare ${names}.`],
        ["How do they connect?", `How do ${names} relate to each other?`],
        ["Which first?", `Of ${names}, which should we tackle first and why?`],
      ])}`;
  }

  function renderDrawer(force) {
    if (!S) return;
    if (chatMode) return renderChat();
    if (noteMode) return;
    const ids = selectedIds();
    if (!ids.length) {
      drawer.classList.add("closed");
      drawerSig = "";
      return;
    }
    const sig = JSON.stringify([ids, ids.map((id) => S.nodes[id]), S.turn, collapsed.has(ids[0]), PREVIEW]);
    if (sig === drawerSig && !force) return;
    const active = document.activeElement;
    if (!force && drawer.contains(active) && active.matches("[contenteditable], select")) return;
    const sameItems = drawer.dataset.ids === ids.join(",");
    const draft = sameItems ? drawer.querySelector("textarea.ask")?.value || "" : "";
    const hadFocus = sameItems && active?.classList?.contains("ask");
    drawerSig = sig;
    drawer.dataset.ids = ids.join(",");
    drawer.innerHTML = ids.length === 1 ? singleHtml(S.nodes[ids[0]]) : multiHtml(ids.map((id) => S.nodes[id]));
    drawer.classList.remove("closed");
    wireDrawer(ids);
    const ta = drawer.querySelector("textarea.ask");
    if (ta) {
      ta.value = draft;
      autosize(ta);
      ta.nextElementSibling.disabled = !draft.trim();
      if (hadFocus) ta.focus();
    }
  }

  function autosize(ta) {
    ta.style.height = "auto";
    ta.style.height = `${Math.min(120, ta.scrollHeight + 2)}px`;
  }

  async function ask(text, ids) {
    const t = text.trim();
    if (!t) return;
    await post("/api/ask", { text: t, ids });
    toast("Sent to Copilot. The reply appears in the chat.");
  }

  function wireDrawer(ids) {
    drawer.querySelector(".d-close")?.addEventListener("click", () => {
      cy.$(":selected").unselect();
      noteMode = null;
      drawer.classList.add("closed");
    });
    drawer.querySelectorAll("[data-field]").forEach((el) => {
      const original = el.textContent;
      el.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && el.dataset.field === "label") {
          e.preventDefault();
          el.blur();
        } else if (e.key === "Escape") {
          el.textContent = original;
          el.blur();
        }
      });
      el.addEventListener("blur", () => {
        const val = el.textContent.trim();
        if (val === original.trim() || (el.dataset.field === "label" && !val)) {
          if (!val) el.textContent = original;
          return;
        }
        post("/api/edit", { id: ids[0], patch: { [el.dataset.field]: val } });
      });
    });
    drawer.querySelector(".d-status")?.addEventListener("change", (e) => post("/api/edit", { id: ids[0], patch: { status: e.target.value } }));
    drawer.querySelectorAll(".d-link").forEach((b) => b.addEventListener("click", () => selectOnly(b.dataset.id)));
    drawer.querySelector('[data-act="collapse"]')?.addEventListener("click", () => toggleCollapse(ids[0]));
    const rm = drawer.querySelector('[data-act="remove"]');
    rm?.addEventListener("click", () => {
      if (!rm.classList.contains("armed")) {
        rm.classList.add("armed");
        rm.textContent = "Click again to remove";
        setTimeout(() => {
          rm.classList.remove("armed");
          rm.textContent = "Remove";
        }, 3000);
        return;
      }
      post("/api/remove", { id: ids[0] });
      cy.$(":selected").unselect();
    });
    drawer.querySelectorAll(".quick button").forEach((b) => b.addEventListener("click", () => ask(b.dataset.q, ids)));
    const ta = drawer.querySelector("textarea.ask");
    const send = drawer.querySelector(".send");
    if (ta) {
      const submit = () => {
        if (!ta.value.trim()) return;
        ask(ta.value, ids);
        ta.value = "";
        autosize(ta);
        send.disabled = true;
      };
      ta.addEventListener("input", () => {
        autosize(ta);
        send.disabled = !ta.value.trim();
      });
      ta.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          submit();
        }
      });
      send.addEventListener("click", submit);
    }
  }

  // ---------- notes ----------

  function openNote(pos) {
    chatMode = false;
    const sel = selectedIds();
    noteMode = { pos: pos || null, linkTo: sel.length === 1 ? sel[0] : null };
    const linkTo = noteMode.linkTo ? S.nodes[noteMode.linkTo] : null;
    drawer.dataset.ids = "";
    drawerSig = "";
    drawer.innerHTML = `
      <div class="d-scroll">
        <div class="d-head"><span class="d-kind" style="--k:var(--k-note)">New note</span><button class="d-close" aria-label="Close" title="Close (Esc)">${closeIcon}</button></div>
        <label class="n-field"><span>Title</span><input class="n-title" maxlength="120" placeholder="What should the map remember?" /></label>
        <label class="n-field"><span>Details</span><textarea class="n-sum" rows="3" placeholder="Optional"></textarea></label>
        <label class="n-field"><span>Kind</span><select class="n-type">${["note", "idea", "question", "action", "risk", "decision"].map((t) => `<option value="${t}">${TYPES[t]}</option>`).join("")}</select></label>
        ${linkTo ? `<label class="n-check"><input type="checkbox" class="n-link" checked /> Link to “${esc(linkTo.label)}”</label>` : ""}
        <button class="send n-add" disabled>Add to map</button>
      </div>`;
    drawer.classList.remove("closed");
    const title = drawer.querySelector(".n-title");
    const add = drawer.querySelector(".n-add");
    title.addEventListener("input", () => (add.disabled = !title.value.trim()));
    title.addEventListener("keydown", (e) => e.key === "Enter" && !add.disabled && add.click());
    drawer.querySelector(".d-close").addEventListener("click", closeNote);
    add.addEventListener("click", async () => {
      const linkId = drawer.querySelector(".n-link")?.checked ? noteMode.linkTo : undefined;
      const r = await post("/api/note", {
        label: title.value.trim(),
        summary: drawer.querySelector(".n-sum").value.trim(),
        type: drawer.querySelector(".n-type").value,
        group: linkId ? topicOf(linkId) || undefined : undefined,
        pos: noteMode.pos || undefined,
        linkTo: linkId,
      });
      pendingSelect = r?.added?.[0] || null;
      closeNote();
      if (pendingSelect && S.nodes[pendingSelect]) selectPending();
    });
    setTimeout(() => title.focus(), 50);
  }
  function closeNote() {
    noteMode = null;
    drawer.classList.add("closed");
    renderDrawer(true);
  }
  function selectPending() {
    const id = pendingSelect;
    pendingSelect = null;
    setTimeout(() => selectOnly(id), 60);
  }

  // ---------- private chat with the facilitator (never shown to Copilot) ----------

  function openChat(tab) {
    noteMode = null;
    chatMode = true;
    if (tab) facTab = tab;
    chatSig = "";
    drawer.dataset.ids = "";
    drawerSig = "";
    renderChat(true);
    setTimeout(() => drawer.querySelector(facTab === "chat" ? ".fc-input" : ".fs-model")?.focus(), 60);
  }

  function closeChat() {
    chatMode = false;
    chatSig = "";
    drawer.classList.add("closed");
    renderDrawer(true);
  }

  // Header shared by the facilitator's Chat and Settings tabs, plus the "not mapped yet" banner.
  function facHead() {
    const pending = S.facilitator?.pending || 0;
    const busy = S.facilitator?.status === "syncing";
    const banner = pending && !busy
      ? `<div class="fc-banner"><span>${pending} turn${pending === 1 ? "" : "s"} not mapped yet</span><button class="sbtn fc-sync">Update now</button></div>`
      : "";
    return `
      <div class="d-head">
        <div class="fc-tabs" role="tablist">
          <button role="tab" data-tab="chat" class="${facTab === "chat" ? "on" : ""}" aria-selected="${facTab === "chat"}">Facilitator</button>
          <button role="tab" data-tab="settings" class="${facTab === "settings" ? "on" : ""}" aria-selected="${facTab === "settings"}">Settings</button>
        </div>
        <button class="d-close" aria-label="Close" title="Close (Esc)">${closeIcon}</button>
      </div>
      ${banner}`;
  }

  function wireFacHead() {
    drawer.querySelector(".d-close").addEventListener("click", closeChat);
    drawer.querySelectorAll(".fc-tabs button").forEach((b) =>
      b.addEventListener("click", () => {
        if (facTab === b.dataset.tab) return;
        facTab = b.dataset.tab;
        renderChat(true);
      }),
    );
    drawer.querySelector(".fc-sync")?.addEventListener("click", () => {
      post("/api/sync-now");
      toast("The facilitator is updating the map.");
    });
  }

  function renderChat(force) {
    if (facTab === "settings") return renderSettings(force);
    const msgs = S.facChat || [];
    const notes = S.facNotes || [];
    const sel = selectedIds();
    const sig = JSON.stringify([msgs.length, msgs[msgs.length - 1]?.at, notes, S.facChatBusy, sel, S.facilitator?.pending, S.facilitator?.status]);
    if (sig === chatSig && !force) return;
    chatSig = sig;
    const box = drawer.querySelector(".fc-input");
    const draft = box?.value || "";
    const hadFocus = document.activeElement === box;
    const selText = sel.length
      ? `<div class="fc-sel"><span class="mark">Selected</span>${sel.map((id) => esc(S.nodes[id]?.label)).join(", ")} <span class="fc-hint">(“this” in your message)</span></div>`
      : "";
    const notesHtml = notes.length
      ? `<div class="d-sec fc-notes"><h4>Standing instructions</h4>${notes
          .map((n) => `<div class="fc-note"><span>${esc(n.text)}</span><button data-note="${esc(n.id)}" aria-label="Remove instruction" title="Remove">${closeIcon}</button></div>`)
          .join("")}</div>`
      : "";
    const list = msgs.length
      ? msgs
          .map((m) => {
            const meta = m.role === "facilitator" ? [m.changes ? `${m.changes} map change${m.changes === 1 ? "" : "s"}` : "", m.layout?.length ? "layout updated" : "", m.remembered ? "saved as a standing instruction" : ""].filter(Boolean).join(" · ") : "";
            return `<div class="fc-msg ${m.role === "user" ? "you" : "fac"}${m.error ? " err" : ""}"><p>${esc(m.text)}</p>${meta ? `<span class="fc-meta">${meta}</span>` : ""}</div>`;
          })
          .join("")
      : `<div class="fc-empty"><p>Talk to the facilitator directly. Copilot never sees this chat.</p><p>Try: “merge the two sync options”, “this decision is wrong: we picked B”, “always skip small talk”, or “what's still open?”</p></div>`;
    const busy = S.facChatBusy ? '<div class="fc-msg fac busy"><p><i class="spin" aria-hidden="true"></i>Thinking…</p></div>' : "";
    drawer.innerHTML = `
      <div class="d-scroll fc-scroll">
        ${facHead()}
        <p class="fc-private">Private · Copilot doesn't see this chat</p>
        ${notesHtml}
        <div class="fc-list">${list}${busy}</div>
      </div>
      <div class="d-ask">
        ${selText}
        <div class="ask-row"><textarea class="fc-input" rows="1" placeholder="Message the facilitator…" aria-label="Message the facilitator"></textarea><button class="send fc-send" disabled>Send</button></div>
      </div>`;
    drawer.classList.remove("closed");
    const scroll = drawer.querySelector(".fc-scroll");
    scroll.scrollTop = scroll.scrollHeight;
    wireFacHead();
    drawer.querySelectorAll("[data-note]").forEach((b) => b.addEventListener("click", () => post("/api/fac-note-remove", { id: b.dataset.note })));
    const ta = drawer.querySelector(".fc-input");
    const send = drawer.querySelector(".fc-send");
    ta.value = draft;
    autosize(ta);
    send.disabled = !draft.trim();
    if (hadFocus) ta.focus();
    const submit = () => {
      const text = ta.value.trim();
      if (!text) return;
      ta.value = "";
      autosize(ta);
      send.disabled = true;
      post("/api/fac-chat", { text });
    };
    ta.addEventListener("input", () => {
      autosize(ta);
      send.disabled = !ta.value.trim();
    });
    ta.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        submit();
      } else if (e.key === "Escape") closeChat();
    });
    send.addEventListener("click", submit);
  }

  // ---------- facilitator settings (shared by every chat) ----------

  let MODELS = null;
  let modelsError = "";
  let modelsLoading = false;
  function loadModels() {
    if (MODELS || modelsLoading) return;
    modelsLoading = true;
    post("/api/models").then((r) => {
      modelsLoading = false;
      MODELS = Array.isArray(r?.models) ? r.models : [];
      modelsError = r?.error || (MODELS.length ? "" : "Couldn't load the model list.");
      if (chatMode && facTab === "settings") renderSettings(true);
    });
  }

  const EFFORT_NAMES = { none: "None", minimal: "Minimal", low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Max" };
  const PRICE_NAMES = { low: "low cost", medium: "medium cost", high: "high cost", very_high: "very high cost" };

  function saveSetting(patch) {
    SETTINGS = { ...(SETTINGS || {}), ...patch };
    post("/api/settings", patch).then((r) => {
      if (r?.settings) SETTINGS = { ...SETTINGS, ...r.settings };
      const el = drawer.querySelector(".fs-saved");
      if (el) {
        el.classList.add("show");
        clearTimeout(el._t);
        el._t = setTimeout(() => el.classList.remove("show"), 1600);
      }
    });
  }

  function renderSettings(force) {
    loadModels();
    const cfg = SETTINGS || {};
    const sig = JSON.stringify([cfg, !!MODELS, modelsError, S.facilitator?.pending, S.facilitator?.status, S.facilitator?.warning]);
    if (sig === chatSig && !force) return;
    const active = document.activeElement;
    if (!force && drawer.contains(active) && active.matches(".fs-instr, select")) return;
    chatSig = sig;
    const models = MODELS || [];
    const current = models.find((m) => m.id === cfg.model);
    const modelOpts = [
      ...(!current && cfg.model ? [`<option value="${esc(cfg.model)}" selected>${esc(cfg.model)}${MODELS ? " (not available)" : ""}</option>`] : []),
      ...models.map((m) => `<option value="${esc(m.id)}" ${m.id === cfg.model ? "selected" : ""}>${esc(m.name)}${PRICE_NAMES[m.price] ? ` · ${PRICE_NAMES[m.price]}` : ""}</option>`),
    ].join("");
    const efforts = current ? current.efforts : [];
    const effortList = efforts.length ? efforts : cfg.effort && !current ? [cfg.effort] : [];
    const effortOpts = [`<option value="" ${!cfg.effort ? "selected" : ""}>Model default${current?.defaultEffort ? ` (${EFFORT_NAMES[current.defaultEffort] || current.defaultEffort})` : ""}</option>`]
      .concat(effortList.map((e) => `<option value="${e}" ${e === cfg.effort ? "selected" : ""}>${EFFORT_NAMES[e] || e}</option>`))
      .join("");
    const opt = (v, label, cur) => `<option value="${v}" ${String(v) === String(cur) ? "selected" : ""}>${label}</option>`;
    const seg = (name, items, cur) =>
      `<div class="fs-seg" role="radiogroup" aria-label="${name}">${items.map(([v, label, hint]) => `<button role="radio" data-set="${name}" data-val="${v}" aria-checked="${v === cur}" class="${v === cur ? "on" : ""}" title="${esc(hint)}">${label}</button>`).join("")}</div>`;
    const warn = S.facilitator?.warning ? `<p class="fs-warn">${esc(S.facilitator.warning)}</p>` : "";
    drawer.innerHTML = `
      <div class="d-scroll fc-scroll">
        ${facHead()}
        ${warn}
        <div class="fs-form">
          <label class="fs-row"><span>Model</span>
            <select class="fs-model">${modelOpts || `<option>${esc(cfg.model || "")}</option>`}</select>
            <small>${modelsError ? esc(modelsError) : MODELS ? "Runs in the background. A faster model keeps the map closer to live." : "Loading models…"}</small>
          </label>
          <label class="fs-row"><span>Reasoning</span>
            <select class="fs-effort" ${current && !efforts.length ? "disabled" : ""}>${effortOpts}</select>
            <small>${current && !efforts.length ? "This model has no reasoning levels." : "Higher is more careful and slower."}</small>
          </label>
          <label class="fs-row"><span>Update the map</span>
            <select class="fs-every">${opt(1, "After every turn", cfg.updateEvery)}${opt(2, "After every 2 turns", cfg.updateEvery)}${opt(3, "After every 3 turns", cfg.updateEvery)}${opt(5, "After every 5 turns", cfg.updateEvery)}${opt(0, "Only when I ask", cfg.updateEvery)}</select>
            <small>Less often costs less. Waiting turns are mapped together.</small>
          </label>
          <div class="fs-row"><span>Detail</span>
            ${seg("detail", [["concise", "Concise", "Up to 2 new cards per turn: questions, decisions, key insights"], ["balanced", "Balanced", "Up to 4 new cards per turn"], ["detailed", "Detailed", "Up to 6 new cards per turn, including options and supporting facts"]], cfg.detail)}
          </div>
          <label class="fs-row"><span>Briefing for Copilot</span>
            <select class="fs-brief">${opt("compaction", "Only when Copilot has lost those turns", cfg.briefings)}${opt("always", "Every time I select something", cfg.briefings)}${opt("never", "Never, just point at the item", cfg.briefings)}</select>
            <small>Copilot already has the conversation. Briefings help once older turns are compacted.</small>
          </label>
          <label class="fs-row"><span>Cards per row</span>
            <select class="fs-cols">${opt(0, "Fit the panel", cfg.cols)}${[2, 3, 4, 5, 6, 8].map((n) => opt(n, String(n), cfg.cols)).join("")}</select>
            <small>Default for every map. A map's own choice, made through its facilitator, wins.</small>
          </label>
          <label class="fs-row"><span>Instructions for every map</span>
            <textarea class="fs-instr" rows="3" placeholder="One per line, e.g. Write labels in plain English">${esc(cfg.instructions || "")}</textarea>
            <small>Instructions for just this map come from its facilitator chat.</small>
          </label>
        </div>
        <p class="fs-foot"><span class="fs-saved">Saved</span>Applies to every chat${cfg.file ? ` · <span title="${esc(cfg.file)}">settings.json</span>` : ""}</p>
      </div>`;
    drawer.classList.remove("closed");
    wireFacHead();
    const q = (s) => drawer.querySelector(s);
    q(".fs-model").addEventListener("change", (e) => {
      const m = models.find((x) => x.id === e.target.value);
      const patch = { model: e.target.value };
      if (m && cfg.effort && !m.efforts.includes(cfg.effort)) patch.effort = m.efforts.includes("high") ? "high" : m.defaultEffort || "";
      saveSetting(patch);
      renderSettings(true);
    });
    q(".fs-effort").addEventListener("change", (e) => saveSetting({ effort: e.target.value }));
    q(".fs-every").addEventListener("change", (e) => saveSetting({ updateEvery: Number(e.target.value) }));
    q(".fs-brief").addEventListener("change", (e) => saveSetting({ briefings: e.target.value }));
    q(".fs-cols").addEventListener("change", (e) => saveSetting({ cols: Number(e.target.value) }));
    const instr = q(".fs-instr");
    instr.addEventListener("blur", () => instr.value !== (cfg.instructions || "") && saveSetting({ instructions: instr.value }));
    drawer.querySelectorAll(".fs-seg button").forEach((b) =>
      b.addEventListener("click", () => {
        saveSetting({ [b.dataset.set]: b.dataset.val });
        renderSettings(true);
      }),
    );
  }
  // ---------- chrome ----------

  function renderLegend() {
    const counts = {};
    for (const n of Object.values(S.nodes)) if (n.type !== "topic") counts[n.type] = (counts[n.type] || 0) + 1;
    $("#legend").innerHTML = TYPE_ORDER.filter((t) => counts[t] || hiddenTypes.has(t))
      .map(
        (t) =>
          `<button class="lg ${hiddenTypes.has(t) ? "off" : ""}" data-t="${t}" style="--k:var(--k-${t})" title="${hiddenTypes.has(t) ? "Show" : "Hide"} ${TYPES[t].toLowerCase()} items"><i></i>${TYPES[t]}<b>${counts[t] || 0}</b></button>`,
      )
      .join("");
  }
  $("#legend").addEventListener("click", (e) => {
    const b = e.target.closest(".lg");
    if (!b) return;
    const t = b.dataset.t;
    if (hiddenTypes.has(t)) hiddenTypes.delete(t);
    else hiddenTypes.add(t);
    renderLegend();
    rebuild();
  });

  const ago = (iso) => {
    if (!iso) return "";
    const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
    if (s < 45) return "just now";
    if (s < 3600) return `${Math.round(s / 60)} min ago`;
    return `${Math.round(s / 3600)} h ago`;
  };
  function renderMeta() {
    if (!S) return;
    const items = Object.values(S.nodes).filter((n) => n.type !== "topic").length;
    const links = Object.keys(S.edges).length;
    const parts = [`Turn ${S.turn}`, `${items} item${items === 1 ? "" : "s"}`, `${links} link${links === 1 ? "" : "s"}`];
    if (S.updatedAt) parts.push(`updated ${ago(S.updatedAt)}`);
    if (!S.active) parts.push("sync paused");
    $("#meta-text").textContent = parts.join(" · ");
  }
  setInterval(renderMeta, 20000);

  function renderButtons() {
    $("#btn-follow").classList.toggle("on", follow);
    const s = $("#btn-sync");
    s.classList.toggle("on", !!S?.active);
    s.classList.toggle("off-state", !S?.active);
    s.querySelector("span").textContent = S?.active ? "Sync" : "Paused";
    s.title = S?.active ? "The map is kept in sync every turn. Click to pause." : "Sync is paused. Click to resume map updates.";
    renderMode();
  }

  function renderMode() {
    const mode = S?.mode || "facilitator";
    const sw = $(".mb-switch");
    sw.classList.toggle("hidden", !(S?.modes?.length > 1));
    document.querySelectorAll(".mb-switch button").forEach((b) => {
      const on = b.dataset.mode === mode;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    const box = $("#fac-status");
    if (mode !== "facilitator") {
      box.classList.add("hidden");
      return;
    }
    const f = S.facilitator || {};
    let text;
    let title = f.detail || "";
    const pending = f.pending || 0;
    box.classList.toggle("busy", f.status === "syncing");
    box.classList.toggle("err", f.status === "error");
    box.classList.toggle("warn", f.status !== "error" && !!f.warning);
    if (!S.active) text = "Facilitator paused";
    else if (f.status === "syncing") text = f.detail || "Updating the map…";
    else if (f.status === "error") {
      text = "Facilitator error";
      title = f.error || "";
    } else if (pending) {
      text = `${pending} turn${pending === 1 ? "" : "s"} not mapped yet`;
      title = SETTINGS?.updateEvery ? `The map updates every ${SETTINGS.updateEvery} turns.` : "The map updates when you ask. Open the facilitator to update it now.";
    } else text = f.lastSyncedTurn ? `Up to date through turn ${f.lastSyncedTurn}` : "Watching the conversation";
    if (f.warning) title = `${title ? `${title}\n\n` : ""}${f.warning}`;
    box.querySelector("span").textContent = text;
    box.title = title;
    box.classList.remove("hidden");
  }

  document.querySelectorAll(".mb-switch button").forEach((b) =>
    b.addEventListener("click", async () => {
      const mode = b.dataset.mode;
      if (!S || S.mode === mode) return;
      const r = await post("/api/mode", { mode });
      if (r?.ok)
        toast(
          mode === "facilitator"
            ? "The facilitator now keeps the map. Copilot only gets a briefing when you select something."
            : "Copilot now keeps the map itself, every turn.",
        );
    }),
  );

  let nowT = 0;
  function renderNow(show) {
    const btn = $("#now");
    const ids = focusIds.filter((id) => S.nodes[id]);
    if (!ids.length) {
      btn.classList.add("hidden");
      return;
    }
    const first = S.nodes[ids[0]].label;
    btn.innerHTML = `Copilot is discussing <span class="mark">${esc(first)}</span>${ids.length > 1 ? ` +${ids.length - 1} more` : ""}`;
    if (!show) return;
    btn.classList.remove("hidden");
    clearTimeout(nowT);
    nowT = setTimeout(() => btn.classList.add("hidden"), 6000);
  }
  $("#now").addEventListener("click", () => reveal(focusIds, { force: true }));

  let toastT = 0;
  function toast(msg) {
    const t = $("#toast");
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(toastT);
    toastT = setTimeout(() => t.classList.remove("show"), 3200);
  }

  setTimeout(() => $("#hint").classList.add("gone"), 12000);

  $("#btn-follow").addEventListener("click", () => {
    follow = !follow;
    renderButtons();
    toast(follow ? "Following Copilot: new items are brought into view." : "Not following: the view stays where you put it.");
  });
  $("#btn-fit").addEventListener("click", () => {
    storyIdx = -1;
    renderStory();
    decorate();
    fitAll();
  });
  $("#btn-tidy").addEventListener("click", async () => {
    await tidy();
    setTimeout(() => fitAll(), 600);
  });
  $("#btn-sync").addEventListener("click", () => post("/api/active", { active: !S?.active }));
  $("#btn-note").addEventListener("click", () => openNote());
  $("#btn-fac").addEventListener("click", () => (chatMode ? closeChat() : openChat()));
  $("#fac-status").addEventListener("click", () => openChat());

  const search = $("#search");
  search.addEventListener("input", () => {
    searchTerm = search.value.trim();
    decorate();
  });
  search.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      const ids = Object.keys(S.nodes).filter(matchesSearch);
      if (ids.length) reveal(ids, { force: true });
    } else if (e.key === "Escape") {
      search.value = "";
      searchTerm = "";
      decorate();
      search.blur();
    }
  });

  document.addEventListener("keydown", (e) => {
    const typing = e.target.closest("input, textarea, select, [contenteditable]");
    if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Escape") {
      if (chatMode) closeChat();
      else if (noteMode) closeNote();
      else if (selectedIds().length) cy.$(":selected").unselect();
      else if (storyIdx >= 0) {
        storyIdx = -1;
        renderStory();
        decorate();
      }
    } else if (e.key === "f" || e.key === "F") {
      $("#btn-fit").click();
    } else if (e.key === "/") {
      e.preventDefault();
      search.focus();
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      goStory(storyIdx + 1);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      goStory(storyIdx - 1);
    } else if (e.key === "Home") {
      goStory(0);
    }
  });

  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => cy.style(buildStyle()));

  // ---------- state ----------

  async function applyState(next, preview, settings) {
    const prev = S;
    S = next;
    PREVIEW = preview || null;
    if (settings) SETTINGS = settings;
    insertIndex = new Map(Object.keys(S.nodes).map((k, i) => [k, i]));
    story = computeStory();
    storyById = new Map(story.map((t) => [t.id, t]));
    if (storyIdx >= story.length) storyIdx = story.length - 1;
    const items = Object.values(S.nodes).filter((n) => n.type !== "topic");
    newCount = items.filter((n) => n.createdTurn === S.turn).length;
    updCount = items.filter((n) => n.updatedTurn === S.turn && n.createdTurn !== S.turn).length;
    // Layout settings the facilitator changed (collapse/expand, row width) replace the local view.
    const layoutRev = S.view?.layoutRev || 0;
    const layoutChanged = !firstRender && layoutRev !== lastLayoutRev;
    if (firstRender || layoutChanged) collapsed = new Set(S.view?.collapsed || []);
    lastLayoutRev = layoutRev;
    for (const id of [...collapsed]) if (S.nodes[id]?.type !== "topic") collapsed.delete(id);

    $("#title").textContent = S.title || "Thought Map";
    document.title = `${S.title || "Thought Map"} · Thought Map`;
    $("#empty").classList.toggle("hidden", Object.keys(S.nodes).length > 0);
    renderButtons();
    renderLegend();
    renderMeta();

    const focusChanged = !!S.focus?.at && S.focus.at !== lastFocusAt;
    if (focusChanged) {
      lastFocusAt = S.focus.at;
      focusIds = (S.focus.ids || []).slice();
    }
    const added = prev ? Object.keys(S.nodes).filter((id) => !prev.nodes[id]) : [];
    const wasFirst = firstRender;

    rebuild();

    if (wasFirst) {
      firstRender = false;
      const sel = (S.selection?.ids || []).filter((id) => cy.getElementById(id).nonempty());
      if (sel.length) {
        suppressSelect = true;
        sel.forEach((id) => cy.getElementById(id).select());
        setTimeout(() => (suppressSelect = false), 400);
      }
      openingCamera();
    } else if (layoutChanged || (lastCols !== null && columns() !== lastCols)) {
      setTimeout(() => fitAll(), 600);
    } else if (follow && (added.length || focusChanged)) {
      reveal([...added, ...(focusChanged ? focusIds : [])]);
    }
    if (prev) {
      const byAgent = added.filter((id) => S.nodes[id]?.createdBy !== "user");
      if (byAgent.length) toast(`${S.mode === "facilitator" ? "The facilitator" : "Copilot"} added ${byAgent.length} item${byAgent.length === 1 ? "" : "s"} to the map.`);
    }
    if (pendingSelect && S.nodes[pendingSelect]) selectPending();
    decorate();
    renderStory();
    renderNow(focusChanged && !wasFirst);
    renderDrawer(false);
    lastCols = columns();
  }

  let queue = Promise.resolve();
  function connect() {
    const es = new EventSource(`/api/events?t=${encodeURIComponent(TOKEN)}`);
    es.onopen = () => $("#live").classList.add("on");
    es.onerror = () => {
      $("#live").classList.remove("on");
      $("#meta-text").textContent = "Reconnecting…";
    };
    es.onmessage = (e) => {
      let msg;
      try {
        msg = JSON.parse(e.data);
      } catch {
        return;
      }
      if (msg.type === "state") queue = queue.then(() => applyState(msg.state, msg.preview, msg.settings)).catch((err) => console.error(err));
    };
  }

  syncViewport();
  connect();
})();
