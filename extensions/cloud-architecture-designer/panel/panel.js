// Panel: polls this instance's state and redraws when its event counter moves.
// All URLs are relative, so they stay under this instance's /s/<token>/ path.
//
// Inspection and view changes go to actions/<name> on the loopback server,
// which calls the same handlers as Copilot's inspect_graph and set_view.

const POLL_MS = 700;
/** Waits between attempts after a failed refresh; when they run out, the panel offers a Reconnect button. */
const RETRY_DELAYS_MS = [1000, 2000, 4000, 8000, 16000];
/** Deadline for one state request, including reading its body; a request still pending then counts as failed. */
const REQUEST_TIMEOUT_MS = 5000;
const $ = (id) => document.getElementById(id);
let lastEvents = -1;
/** True after a failed request: the next answer is drawn even if its events number is the one already shown. */
let redrawNeeded = false;
let current = null;
/** Consecutive failed refreshes. */
let failures = 0;
/** True once every retry failed; only the Reconnect button starts polling again. */
let stopped = false;
/** Identifies the running poll loop, so a Reconnect can never leave two loops running. */
let pollLoop = 0;
/** Aborts the state request in flight, if any. */
let abortRequest = null;

const STATUS_TEXT = {
    idle: "Waiting for a render.",
    rendering: "Rendering…",
    ready: "Ready.",
    failed: "The last request failed.",
};

// --- Small DOM helpers ---------------------------------------------------------

function el(tag, { className, text, attrs } = {}, children = []) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    for (const [k, v] of Object.entries(attrs ?? {})) node.setAttribute(k, v);
    node.append(...children);
    return node;
}

function fact(term, value) {
    return el("div", {}, [el("dt", { text: term }), el("dd", { text: value ?? "unknown" })]);
}

function setStatus(state, text) {
    const status = $("status");
    status.dataset.state = state;
    status.textContent = text;
}

function listItem(text, className) {
    return el("li", { text, className });
}

function describeDiagnostic(d) {
    const where = [
        d.objectId,
        d.pointer,
        d.document ? `document ${d.document}` : null,
        d.line ? `line ${d.line}, column ${d.column}` : null,
    ].filter(Boolean).join(" · ");
    return `${d.severity.toUpperCase()} ${d.code}: ${d.message}${where ? ` (${where})` : ""}`;
}

function modeText(p) {
    if (p.producer === "helm" && p.mode === "client") {
        return "Declared, client-rendered configuration (helm template). It shows what the chart declares, not what is running in a cluster.";
    }
    if (p.mode === "client") return "Declared, client-rendered configuration. It shows what was declared, not what is running in a cluster.";
    return "Declared configuration; the producer did not say how it was rendered.";
}

// --- Actions (same handlers as Copilot) --------------------------------------------

async function act(name, input) {
    let body = null;
    try {
        const res = await fetch(`actions/${name}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(input),
            cache: "no-store",
        });
        body = await res.json();
    } catch {
        body = { ok: false, code: "DISCONNECTED", message: "The panel's server did not answer." };
    }
    await refresh();
    return body;
}

function selectElement(id) {
    if (!current?.renderId) return;
    act("inspect_graph", { renderId: current.renderId, id });
}

// --- Snapshot ----------------------------------------------------------------------

function renderSnapshot(s) {
    const snap = s.snapshot;
    $("snapshot-body").hidden = !snap;
    if (!snap) {
        $("snapshot-note").textContent = "No manifests received yet.";
        return;
    }
    const p = snap.provenance;
    // A failed or in-progress submission never makes an older snapshot look current.
    $("snapshot-note").textContent = s.status === "ready"
        ? `Active since revision ${snap.activatedAtRevision}.`
        : `Showing the last snapshot that was received successfully (revision ${snap.activatedAtRevision}). `
            + "It describes the chart as it was submitted then, not its current state.";
    $("snapshot-mode").textContent = modeText(p);
    $("snapshot-facts").replaceChildren(
        fact("Release / profile", `${p.release} / ${p.profile}`),
        fact("Namespace (default)", p.namespace),
        fact("Producer", p.producerVersion ? `${p.producer} ${p.producerVersion}` : p.producer),
        fact("Mode", p.mode),
        fact("Generated (producer clock)", p.generatedAt),
        fact("Received (this extension)", snap.receivedAt),
        fact("Source revision", p.sourceRevision ?? "not supplied"),
        fact("Chart", p.chart ?? "not supplied"),
        fact("Values (in order)", p.values?.length ? p.values.join(", ") : "not supplied"),
        fact("Render ID", snap.renderId),
        fact("Contract", snap.contractPath),
    );
    const prompt = s.refreshPrompt ?? "";
    if ($("refresh-prompt").value !== prompt) {
        $("refresh-prompt").value = prompt;
        // Feedback belongs to the prompt it was about; a new prompt has not been copied yet.
        $("copy-message").textContent = "";
    }
    $("resources-summary").textContent = `Resources (${snap.resources.length})`;
    $("resources").replaceChildren(...snap.resources.map((r) => listItem(
        `${r.id}${r.hook ? `  [hook: ${r.hook.join(", ")}]` : ""}${r.template ? `  ← ${r.template}` : ""}`,
    )));
    const total = snap.diagnosticTotal ?? snap.diagnostics.length;
    $("diagnostics-summary").textContent = `Diagnostics (${total})`;
    $("diagnostics").replaceChildren(
        ...snap.diagnostics.map((d) => listItem(describeDiagnostic(d), `sev-${d.severity}`)),
        ...(total > snap.diagnostics.length
            ? [listItem(`… and ${total - snap.diagnostics.length} more that were not kept (only the first ${snap.diagnostics.length} are).`, "muted")]
            : []),
    );
}

$("copy-setup").addEventListener("click", async () => {
    const box = $("setup-command");
    try {
        await navigator.clipboard.writeText(box.value);
        $("setup-message").textContent = "Copied.";
    } catch {
        // Clipboard access can be blocked inside the host; leave the text selected instead.
        box.focus();
        box.select();
        $("setup-message").textContent = "Selected. Press Ctrl+C (or Cmd+C) to copy.";
    }
});

$("copy-prompt").addEventListener("click", async () => {
    const box = $("refresh-prompt");
    const text = box.value;
    try {
        await navigator.clipboard.writeText(text);
        // A refresh while the clipboard call ran replaced the prompt; this one was not copied.
        if (box.value === text) $("copy-message").textContent = "Copied.";
    } catch {
        if (box.value !== text) return;
        // Clipboard access can be blocked inside the host; leave the text selected instead.
        box.focus();
        box.select();
        $("copy-message").textContent = "Selected. Press Ctrl+C (or Cmd+C) to copy.";
    }
});

// --- Diagram -------------------------------------------------------------------------

const LINE_TEXT = { solid: "Solid line", dashed: "Dashed line", dotted: "Dotted line" };

/** Shown while a change or refresh request waits for its working-tree render. */
function renderStaleBadge(s) {
    const waiting = (s.requests ?? []).filter((r) => r.lifecycle?.stale);
    const badge = $("stale-badge");
    badge.hidden = !waiting.length;
    if (!waiting.length) return;
    const which = waiting.map((r) => r.requestId).join(" and ");
    badge.textContent = `Potentially stale: Copilot may be changing the chart for request ${which}. `
        + "This diagram is the last render received. It is updated when Copilot submits the working-tree render for that request.";
}

function renderDiagram(s) {
    renderStaleBadge(s);
    const img = $("diagram");
    const d = s.diagram;
    const good = s.lastGood;
    $("diagram-tools").hidden = !good;
    if (!good) return;

    const src = `diagram.svg?rev=${good.revision}`;
    if (img.getAttribute("src") !== src) img.src = src;
    img.hidden = false;
    if (d) {
        img.alt = d.alt;
        const p = s.snapshot?.provenance;
        const stale = s.status !== "ready" ? " This image is from before the latest request." : "";
        $("diagram-note").textContent = `Revision ${d.revision}${p ? ` · ${p.release} / ${p.profile}` : ""} · `
            + `${d.visible.nodes} resources, ${d.visible.edges} relationships shown`
            + (d.hidden.nodes ? ` · ${d.hidden.nodes} resources and ${d.hidden.edges} relationships hidden` : "")
            + `.${stale}`;
    }

    const legend = $("legend");
    legend.hidden = !d;
    if (!d) return;
    legend.replaceChildren(
        ...d.legend.entries.map((x) => listItem(`${LINE_TEXT[x.line]}: ${x.labels.join(", ")}`, `line-${x.line}`)),
        ...(d.legend.hidden ? [listItem(d.legend.hidden)] : []),
    );
}

// Fit-to-width by default; the button shows the image at its native size in a scrollable frame.
$("zoom").addEventListener("click", () => {
    const native = $("diagram-frame").classList.toggle("native");
    $("zoom").setAttribute("aria-pressed", String(native));
    $("zoom").textContent = native ? "Fit to width" : "Show at native size";
});

// --- View controls ---------------------------------------------------------------------

let kindKey = "";

function renderView(s) {
    const d = s.diagram;
    $("view-section").hidden = !d || !s.snapshot;
    if (!d || !s.snapshot) return;
    const ready = s.status === "ready";
    $("view-controls").disabled = !ready;
    $("view-group").value = s.view.groupBy;
    $("view-direction").value = s.view.direction;

    // Every kind in the snapshot, plus hidden kinds it does not contain.
    const kinds = [...new Set([...Object.keys(s.snapshot.counts.byKind), ...s.view.hiddenKinds])].sort();
    const key = kinds.join(",");
    if (key !== kindKey) {
        kindKey = key;
        $("view-kinds").replaceChildren(...kinds.map((kind) => {
            const box = el("input", { attrs: { type: "checkbox", value: kind } });
            box.addEventListener("change", () => changeView({ hiddenKinds: checkedKinds() }));
            return el("label", { className: "kind" }, [box, document.createTextNode("")]);
        }));
    }
    // Counts can change while the kinds stay the same; update the text only, so focus stays put.
    for (const label of $("view-kinds").querySelectorAll("label")) {
        const kind = label.firstChild.value;
        const counts = s.snapshot.counts.byKind;
        const text = ` ${kind} (${Object.hasOwn(counts, kind) ? counts[kind] : 0})`; // own keys only: kinds can be named "constructor"
        if (label.lastChild.textContent !== text) label.lastChild.textContent = text;
    }
    for (const box of $("view-kinds").querySelectorAll("input")) box.checked = s.view.hiddenKinds.includes(box.value);
    const message = $("view-message");
    if (!ready) {
        message.textContent = "The view can change once a submission is ready.";
        message.dataset.kind = "wait";
    } else if (message.dataset.kind === "wait") {
        message.textContent = "";
        message.dataset.kind = "";
    }
}

const checkedKinds = () => [...$("view-kinds").querySelectorAll("input:checked")].map((b) => b.value);

async function changeView(changes) {
    if (!current) return;
    const message = $("view-message");
    message.textContent = "Updating the view…";
    const res = await act("set_view", { expectedRevision: current.revision, changes });
    if (res.ok) {
        message.textContent = res.changed ? `View updated: revision ${res.revision}.` : "The view already looks like that.";
    } else if (res.code === "STALE_REVISION") {
        message.textContent = "The diagram changed meanwhile (perhaps from Copilot), so this change was not applied. The controls now show the current view; try again.";
    } else {
        message.textContent = `${res.code}: ${res.message}`;
    }
    message.dataset.kind = "";
    render(current); // put the controls back in line with the actual view
}

$("view-group").addEventListener("change", (e) => changeView({ groupBy: e.target.value }));
$("view-direction").addEventListener("change", (e) => changeView({ direction: e.target.value }));

// --- Saved view file -------------------------------------------------------------------

/** The status line: never claims more than the state says. */
function viewFileStatus(f) {
    // The file belongs to another release and profile with the same file name: its message says what happens.
    if (f.problem?.action === "loaded") return f.problem.message;
    const done = {
        loaded: (n) => `Loaded from this file at revision ${n}.`,
        saved: (n) => `Saved at revision ${n}.`,
        published: (n) => `Saved with the published image at revision ${n}.`,
    };
    let text = f.last
        ? done[f.last.action](f.last.revision)
        : f.exists
            ? "A saved view exists for this diagram, but it was not applied: the view kept from earlier in this session is shown. Save to replace the file."
        : f.source === "default"
            ? "No saved view for this diagram yet. Showing the default view."
            : "No saved view for this diagram yet. Showing the view kept from earlier in this session.";
    if (f.problem) text += ` The last save did not complete: ${f.problem.message}`;
    return text;
}

function renderViewFile(s) {
    const f = s.viewFile;
    const show = Boolean(s.diagram && s.snapshot && f?.path);
    $("view-file-section").hidden = !show;
    if (!show) return;
    $("view-file-path").textContent = f.path;
    $("view-file-status").textContent = viewFileStatus(f);
    $("view-file-unsaved").hidden = !f.unsaved;
    $("view-file-save").disabled = s.status !== "ready";
}

$("view-file-save").addEventListener("click", async () => {
    if (!current) return;
    const message = $("view-file-message");
    message.textContent = "Saving…";
    const res = await act("save_view", { expectedRevision: current.revision });
    message.textContent = res.ok
        ? (res.viewFileStatus === "unchanged" ? "Already up to date." : "Saved.")
        : `${res.code}: ${res.message}${res.hint ? ` ${res.hint}` : ""}`;
});

// --- Outline ---------------------------------------------------------------------------

function elementButton(text, id, className) {
    const button = el("button", { className: `link ${className ?? ""}`.trim(), text, attrs: { type: "button", "data-id": id } });
    button.addEventListener("click", () => selectElement(id));
    return button;
}

function matches(r, query) {
    if (!query) return true;
    const hay = [r.kind, r.name, r.namespace ?? "", r.id,
        ...r.outgoing.map((e) => `${e.label} ${e.name}`), ...r.incoming.map((e) => `${e.label} ${e.name}`)].join(" ").toLowerCase();
    return query.split(/\s+/).every((word) => hay.includes(word));
}

function outlineEntry(r) {
    const li = el("li", { attrs: { "data-resource": r.id } });
    li.append(elementButton(`${r.kind} ${r.name}${r.hook ? ` (hook: ${r.hook.join(", ")})` : ""}`, r.id, "outline-node"));
    const rels = [
        ...r.outgoing.map((e) => elementButton(`${e.label} → ${e.name}`, e.edgeId)),
        ...r.incoming.map((e) => elementButton(`← ${e.label} from ${e.name}`, e.edgeId)),
    ];
    if (rels.length) li.append(el("ul", {}, rels.map((b) => el("li", {}, [b]))));
    return li;
}

function renderOutline(s) {
    const d = s.diagram;
    $("outline-section").hidden = !d;
    if (!d) return;
    const query = $("outline-search").value.trim().toLowerCase();
    const parts = [];
    let total = 0;
    let shown = 0;
    for (const group of d.outline.groups) {
        const sections = [["", group.resources], ["Helm hooks", group.hooks]];
        const groupParts = [];
        for (const [title, list] of sections) {
            total += list.length;
            const visible = list.filter((r) => matches(r, query));
            shown += visible.length;
            if (!visible.length) continue;
            if (title) groupParts.push(el("h4", { text: title }));
            groupParts.push(el("ul", { className: "list" }, visible.map(outlineEntry)));
        }
        if (groupParts.length) parts.push(el("h3", { text: group.label }), ...groupParts);
    }
    keepFocus($("outline"), () => $("outline").replaceChildren(...parts));
    $("outline-count").textContent = query
        ? `${shown} of ${total} resources match.`
        : `${total} resources, the same as the image.`;
    markSelected(s);
}

function markSelected(s) {
    const id = s.selection?.detail?.id ?? null;
    for (const b of $("outline").querySelectorAll("button[data-id]")) {
        const on = b.dataset.id === id;
        b.classList.toggle("selected", on);
        if (on) b.setAttribute("aria-current", "true");
        else b.removeAttribute("aria-current");
    }
}

$("outline-search").addEventListener("input", () => current && renderOutline(current));

// --- Selection -------------------------------------------------------------------------

const mono = (text) => el("code", { text });

function evidenceItem(ev, byId) {
    const owner = byId(ev.objectId);
    return el("li", {}, [
        el("span", { text: `${ev.field}${ev.value !== undefined ? ` = ${ev.value}` : ""}` }),
        el("br"),
        mono(ev.pointer),
        el("span", { className: "muted", text: ` in ${owner}${ev.template ? ` · template ${ev.template}` : ""}` }),
    ]);
}

function pairsList(entries, basePointer, token) {
    return el("ul", { className: "list" }, entries.map(([k, v]) => el("li", {}, [
        el("span", { text: `${k} = ${v}  ` }), mono(`${basePointer}/${token(k)}`),
    ])));
}

const pointerToken = (k) => String(k).replace(/~/g, "~0").replace(/\//g, "~1");

function resourceDetail(d) {
    const parts = [];
    const a = d.attributes ?? {};
    parts.push(el("dl", { className: "facts" }, [
        fact("ID", d.id),
        fact("Namespace", d.namespace ?? "none (cluster-scoped or unknown)"),
        fact("API", `${d.group === "core" ? "" : `${d.group}/`}${d.version ?? ""}`),
        fact("Template", d.sources?.[0]?.template ?? "not recorded"),
        ...(d.hook ? [fact("Helm hook", d.hook.join(", ") || "(no events)")] : []),
        ...(a.replicas ? [fact("Replicas", `${a.replicas.value} (${a.replicas.pointer})`)] : []),
    ]));
    if (a.selector) {
        const pairs = Object.entries(a.selector.matchLabels);
        parts.push(el("h4", { text: `Selector (${a.selector.pointer})` }),
            pairs.length ? pairsList(pairs, a.selector.pointer, pointerToken) : el("p", { className: "muted", text: "Empty: no Pods are inferred." }));
    }
    if (a.podTemplate) {
        const pairs = Object.entries(a.podTemplate.labels);
        parts.push(el("h4", { text: `Pod template labels (${a.podTemplate.labelsPointer})` }),
            pairs.length ? pairsList(pairs, a.podTemplate.labelsPointer, pointerToken) : el("p", { className: "muted", text: "None kept." }),
            el("p", { className: "muted small", text: a.podTemplate.labelsNote }));
    }
    if (a.ports?.length) {
        parts.push(el("h4", { text: "Ports" }), el("ul", { className: "list" }, a.ports.map((p) => el("li", {}, [
            el("span", { text: `${p.name ?? "(unnamed)"} ${p.port ?? "?"} → ${p.targetPort ?? "?"} ${p.protocol ?? ""}  ` }), mono(p.pointer),
        ]))));
    }
    if (a.backends?.length) {
        parts.push(el("h4", { text: "Backends" }), el("ul", { className: "list" }, a.backends.map((b) => el("li", {}, [
            el("span", { text: `Service ${b.service}${b.port ? ` port ${b.port.number ?? b.port.name}` : ""}  ` }), mono(b.pointer),
        ]))));
    }
    if (a.references?.length) {
        const kind = { configMap: "ConfigMap", secret: "Secret", persistentVolumeClaim: "PersistentVolumeClaim" };
        parts.push(el("h4", { text: "References" }), el("ul", { className: "list" }, a.references.map((r) => el("li", {}, [
            el("span", { text: `${kind[r.type] ?? r.type} ${r.name}  ` }), mono(r.pointer),
        ]))));
    }
    const rels = [
        ...d.outgoing.map((e) => elementButton(`${e.label} → ${e.resource.kind ?? ""} ${e.resource.name ?? e.resource.id}${e.visible ? "" : " (hidden)"}`, e.id)),
        ...d.incoming.map((e) => elementButton(`← ${e.label} from ${e.resource.kind ?? ""} ${e.resource.name ?? e.resource.id}${e.visible ? "" : " (hidden)"}`, e.id)),
    ];
    parts.push(el("h4", { text: `Relationships (${rels.length})` }),
        rels.length ? el("ul", { className: "list" }, rels.map((b) => el("li", {}, [b]))) : el("p", { className: "muted", text: "None." }));
    if (d.diagnostics?.length) {
        parts.push(el("h4", { text: "Diagnostics" }), el("ul", { className: "list" }, d.diagnostics.map((x) => listItem(describeDiagnostic(x), `sev-${x.severity}`))));
    }
    return parts;
}

function edgeDetail(d, byId) {
    return [
        el("p", { text: d.meaning }),
        el("ul", { className: "list" }, [
            el("li", {}, [el("span", { text: "From " }), elementButton(`${d.from.kind} ${d.from.name}`, d.from.id)]),
            el("li", {}, [el("span", { text: "To " }), elementButton(`${d.to.kind} ${d.to.name}`, d.to.id)]),
        ]),
        el("h4", { text: `Evidence (${d.evidence.length})` }),
        el("ul", { className: "list evidence" }, d.evidence.map((ev) => evidenceItem(ev, byId))),
    ];
}

function renderSelection(s) {
    const sel = s.selection;
    $("selection-section").hidden = !sel;
    if (!sel) {
        $("selection").replaceChildren();
        return;
    }
    const d = sel.detail;
    const names = new Map((s.snapshot?.resources ?? []).map((r) => [r.id, `${r.kind} ${r.name}`]));
    const byId = (id) => names.get(id) ?? id;
    keepFocus($("selection"), () => $("selection").replaceChildren(
        el("h3", { text: elementTitle(d) }),
        ...(d.visible ? [] : [el("p", { className: "note", text: "Hidden in the current view. Shown here because it was selected explicitly." })]),
        ...(d.entry === "resource" ? resourceDetail(d) : edgeDetail(d, byId)),
    ));
}

/** How an outline item is named, for example "Service checkout". Matches the server's request labels. */
function elementTitle(d) {
    return d.entry === "resource" ? `${d.kind} ${d.name}` : `${d.from.kind} ${d.from.name} ${d.label} ${d.to.kind} ${d.to.name}`;
}

/**
 * Rebuilds `container` with `rebuild` and, when keyboard focus was on one of
 * its item buttons, puts the focus back on the same item.
 */
function keepFocus(container, rebuild) {
    const active = document.activeElement;
    const was = active && container.contains(active) && active.dataset?.id !== undefined
        ? { id: active.dataset.id, text: active.textContent }
        : null;
    rebuild();
    if (!was) return;
    const buttons = [...container.querySelectorAll("button[data-id]")].filter((b) => b.dataset.id === was.id);
    (buttons.find((b) => b.textContent === was.text) ?? buttons[0])?.focus({ preventScroll: true });
}

$("clear-selection").addEventListener("click", () => act("clear_selection", {}));

// --- Requests to Copilot -------------------------------------------------------------
//
// The draft lives only in this panel. Its target is frozen when the composer
// opens: later selection changes, including Copilot's inspections, never move
// it. Redraws only update the composer's text and buttons; the
// text box itself is never rebuilt, so typing, the caret and focus survive.
// The request is created on the server only when the user copies it.

const MAX_REQUEST_TEXT_BYTES = 4096;
const INTENT_TITLE = { ask: "Ask Copilot", change: "Suggest a change", refresh: "Refresh" };
const INTENT_LABEL = { ask: "Your question", change: "The change you want", refresh: "Anything to add (optional)" };
const REPORTED_TEXT = {
    in_progress: "it is working on it.",
    user_input_required: "it needs your answer in chat.",
    finished: "it finished its turn. This does not mean the problem is fixed.",
};
const COPIED_TEXT = "Copied. Paste it into Copilot chat. Copying does not mean Copilot received it.";
/** Direct-send progress, as the server reports it (delivery.state, and reason when it failed). */
const DELIVERY_TEXT = {
    sending: "Sending…",
    queued: "Queued, waiting for Copilot. It takes the message when it finishes what it is doing.",
    sent: "Sent: Copilot picked it up. It answers in chat.",
    busy: "Failed: Copilot is busy and did not take the message. Copy the request instead, or send it again when Copilot is idle.",
    refused: "Failed: Copilot did not take the message. Copy the request instead, or send it again.",
    delivery_unknown: "Not sure it arrived: Copilot did not confirm it. Check the chat before sending it yourself. "
        + "This panel will not send it again.",
};
const deliveryText = (d) => (d.state === "failed" ? DELIVERY_TEXT[d.reason] ?? DELIVERY_TEXT.refused : DELIVERY_TEXT[d.state] ?? d.state);
const encoder = new TextEncoder();
const slotOf = (intent) => (intent === "change" ? "change" : "readOnly");

/** The open composer: { intent, renderId, elementId, label, opener }, or null. */
let draft = null;
/** requestId -> chat text, for requests copied from this panel since it loaded. */
const chatTexts = new Map();
/** requestId -> "copied" | "blocked": what happened when this panel copied it. */
const copyOutcomes = new Map();
/** requestId -> why request_agent refused to send (for example RATE_LIMITED). */
const sendErrors = new Map();
let noticeOpen = false;
let requestsKey = null;
let copying = false;

function openComposer(intent, opener) {
    const sel = current?.selection;
    if (!sel) return;
    draft = { intent, renderId: sel.renderId, elementId: sel.detail.id, label: elementTitle(sel.detail), opener };
    $("composer-message").textContent = "";
    renderComposer(current);
    $("composer-text").focus();
}

function closeComposer({ clear = true } = {}) {
    const opener = draft?.opener;
    draft = null;
    if (clear) $("composer-text").value = "";
    $("composer-message").textContent = "";
    renderComposer(current);
    return opener;
}

function retainedIds(s) {
    return new Set((s?.retained ?? []).map((r) => r.renderId));
}

/** Updates the composer around the text box; never touches the text box's value or focus. */
function renderComposer(s) {
    const section = $("composer-section");
    section.hidden = !draft;
    if (!draft) return;
    $("composer-heading").textContent = INTENT_TITLE[draft.intent];
    $("composer-label").textContent = INTENT_LABEL[draft.intent];
    $("composer-target").textContent = `About: ${draft.label}`;

    const sel = s?.selection;
    const moved = sel && (sel.renderId !== draft.renderId || sel.detail.id !== draft.elementId);
    $("composer-retarget-note").hidden = !moved;
    if (moved) $("composer-retarget-text").textContent = `The outline selection is now ${elementTitle(sel.detail)}. `;

    const stale = !retainedIds(s).has(draft.renderId);
    // The shown render changed under the draft. The target stays; the user can go back to its render.
    const elsewhere = !stale && Boolean(s?.renderId) && draft.renderId !== s.renderId;
    $("composer-elsewhere").hidden = !elsewhere;
    $("composer-elsewhere-text").textContent = elsewhere
        ? `The diagram now shows another render. Your request is about ${draft.label} in render ${draft.renderId}. `
        : "";
    const taken = (s?.requests ?? []).find((r) => slotOf(r.intent) === slotOf(draft.intent));
    const problem = stale
        ? "The diagram this was about is no longer kept, so its item is stale and this request cannot be copied or sent. "
          + "Select an item again and use it instead, or cancel."
        : taken
            ? `${draft.intent === "change" ? "A change request is already open." : "A question or refresh request is already open."} `
              + "Dismiss it under Requests before copying another."
            : "";
    $("composer-problem").hidden = !problem;
    $("composer-problem").textContent = problem;
    // Send appears only when this Copilot session can receive messages; Copy always stays.
    $("composer-send").hidden = !s?.directSend?.available;
    updateCount(Boolean(problem));
}

/** The byte counter and the Copy button's state. */
function updateCount(blocked = !$("composer-problem").hidden) {
    const text = $("composer-text").value;
    const used = encoder.encode(text).length;
    const over = used - MAX_REQUEST_TEXT_BYTES;
    const count = $("composer-count");
    count.textContent = `${used} of ${MAX_REQUEST_TEXT_BYTES} bytes${over > 0 ? `: ${over} byte${over === 1 ? "" : "s"} too long` : ""}`;
    count.classList.toggle("sev-error", over > 0);
    const empty = !text.trim() && draft?.intent !== "refresh";
    const disabled = !draft || blocked || over > 0 || empty || copying;
    $("composer-copy").disabled = disabled;
    $("composer-send").disabled = disabled;
}

async function writeClipboard(text) {
    try {
        await navigator.clipboard.writeText(text);
        return true;
    } catch {
        return false;
    }
}

/** Creates the request on the server from the open composer. Returns the response, or null after showing an error. */
async function createFromDraft() {
    if (!draft || $("composer-copy").disabled) return null;
    copying = true;
    updateCount();
    const started = draft;
    const { intent, renderId, elementId } = draft;
    $("composer-message").textContent = "Creating the request…";
    const res = await act("create_request", { intent, text: $("composer-text").value, renderId, elementId });
    copying = false;
    if (!res.ok) {
        // The user may have opened a new composer meanwhile; the error belongs to the old one.
        if (draft === started) $("composer-message").textContent = `${res.code}: ${res.message}${res.hint ? ` ${res.hint}` : ""}`;
        updateCount();
        return null;
    }
    chatTexts.set(res.requestId, res.chatText);
    return res;
}

/** Asks the server to send an open request to Copilot. Progress then arrives through state.json. */
async function sendToCopilot(requestId) {
    const res = await act("request_agent", { requestId });
    if (res.ok) sendErrors.delete(requestId);
    else sendErrors.set(requestId, `${res.code}: ${res.message}${res.hint ? ` ${res.hint}` : ""}`);
    return res;
}

/**
 * Copy and Send wait for the server and the clipboard. If the user opens a new composer
 * meanwhile (an intent button), that composer is theirs: only the one that was copied or
 * sent is closed, and the focus is left where the user put it.
 */
function closeComposerIfStill(started) {
    if (draft === started) closeComposer();
}

async function sendRequest() {
    if ($("composer-send").hidden) return;
    const started = draft;
    const res = await createFromDraft();
    if (!res) return;
    closeComposerIfStill(started);
    noticeOpen = true;
    await sendToCopilot(res.requestId);
    renderRequests(current, { force: true });
    if (!draft) $("continue-notice").focus();
}

async function copyRequest() {
    const started = draft;
    const res = await createFromDraft();
    if (!res) return;
    const copied = await writeClipboard(res.chatText);
    copyOutcomes.set(res.requestId, copied ? "copied" : "blocked");
    closeComposerIfStill(started);
    noticeOpen = true;
    renderRequests(current, { force: true });
    if (draft) return;
    if (copied) $("continue-notice").focus();
    else {
        const fallback = $(`fallback-${res.requestId}`);
        fallback?.focus();
        fallback?.select();
    }
}

// --- The before/after workflow ---------------------------------------------------------------

const UNAVAILABLE_TEXT = {
    no_workspace: "there is no workspace folder",
    git_missing: "git is not installed or not on the PATH",
    not_a_repository: "the workspace is not a git repository",
    no_commit: "the repository has no commit yet",
    git_failed: "git could not read the last commit",
};
const COMPARISON_TITLE = { last_commit: "Last-commit comparison", chosen_baseline: "Comparison with a chosen baseline" };
/** requestId -> "copied" | "blocked": what happened when this panel copied the baseline request. */
const followUpOutcomes = new Map();
/** requestId -> an error from show_render or use_new_baseline, shown in that request. */
const lifecycleErrors = new Map();
const errorText = (res) => `${res.code}: ${res.message}${res.hint ? ` ${res.hint}` : ""}`;

function button(text, onClick) {
    const b = el("button", { text, attrs: { type: "button" } });
    b.addEventListener("click", onClick);
    return b;
}

/** show_render: back to a request's render, with its item selected. Focus then goes to the selection. */
async function showRequestRender(renderId, elementId, requestId = null) {
    const res = await act("show_render", { renderId, elementId });
    if (requestId) {
        if (res.ok) lifecycleErrors.delete(requestId);
        else lifecycleErrors.set(requestId, errorText(res));
        renderRequests(current, { force: true });
    } else if (!res.ok) {
        $("composer-message").textContent = errorText(res);
    }
    if (res.ok) $("selection-heading").focus();
    return res;
}

/** The comparison the canvas ran itself. */
function comparisonParts(c) {
    const t = c.totals;
    const parts = [el("h5", { text: COMPARISON_TITLE[c.label] ?? c.label })];
    if (c.inconclusive.length) {
        parts.push(el("p", { className: "note warn", text: "Inconclusive: the two renders were not made the same way, so differences may come from that." }),
            el("ul", { className: "list" }, c.inconclusive.map((d) => listItem(d.message))));
    }
    parts.push(el("p", {
        text: c.changes.length
            ? `Resources: ${t.resources.added} added, ${t.resources.removed} removed, ${t.resources.changed} changed. `
              + `Relationships: ${t.relationships.added} added, ${t.relationships.removed} removed, ${t.relationships.changed} with changed evidence.`
            : "No changes in the compared fields.",
    }));
    if (c.changes.length) parts.push(el("ul", { className: "list changes" }, c.changes.map(changeItem)));
    parts.push(el("p", { className: "muted small", text: c.coverage }));
    return parts;
}

/**
 * What the canvas itself received and checked for a change or refresh request.
 * Copilot renders the baseline: the canvas checks the commit ID it is labelled
 * with, not how it was rendered, so the box says "checked", never "verified".
 */
function checkedBox(r, s) {
    const life = r.lifecycle;
    const box = el("div", { className: "box checked", attrs: { role: "group", "aria-labelledby": `checked-${r.requestId}` } });
    box.append(el("h4", { text: "Checked by the canvas", attrs: { id: `checked-${r.requestId}` } }));
    const b = life.baseline;
    box.append(el("p", {
        text: b.status === "captured"
            ? `Last commit: ${b.shortCommit} (read with git when the request was made).`
            : `Last-commit comparison is unavailable: ${UNAVAILABLE_TEXT[b.reason] ?? b.reason}. `
              + "A baseline Copilot submits anyway is labeled a chosen baseline, not the last commit.",
    }));
    if (life.headChanged) {
        box.append(
            el("p", { className: "note", text: `The last commit is now ${life.headChanged.shortCommit}. This request still compares with ${b.shortCommit}.` }),
            el("div", { className: "tools" }, [button("Use the new commit as baseline", async () => {
                const res = await act("use_new_baseline", { requestId: r.requestId });
                if (res.ok) lifecycleErrors.delete(r.requestId);
                else lifecycleErrors.set(r.requestId, errorText(res));
                renderRequests(current, { force: true });
            })]),
        );
    }
    const base = life.slots.baseline;
    if (!base) {
        box.append(el("p", { text: "Baseline: not received yet." }));
    } else if (!base.retained) {
        box.append(el("p", { className: "note warn", text: `The baseline render ${base.renderId} is no longer kept (this canvas keeps the last 10 renders).` }));
    } else {
        const what = base.chosen ? `chosen by Copilot${base.shortRevision ? `: ${base.shortRevision}` : ""}` : `commit ${b.shortCommit}`;
        box.append(el("p", {
            text: `Baseline received (${what}).${base.renderId === s?.renderId ? "" : " Not shown."} `
                + `Render ${base.renderId}, submitted by Copilot as the baseline for this request.`,
        }));
    }
    if (base) {
        box.append(el("p", {
            className: "muted small provenance",
            text: base.chosen
                ? "The baseline render and its revision are supplied by Copilot; the canvas has not checked them."
                : "The baseline render is supplied by Copilot; the canvas checks its commit ID, not how it was rendered.",
        }));
    }
    if (life.baselineNeeded && life.followUpText) {
        box.append(el("p", {
            className: "note",
            text: life.baselineNeeded === "evicted"
                ? "To compare again, ask Copilot to render the same commit again."
                : `Ask Copilot to render the new baseline, commit ${b.shortCommit}.`,
        }));
        const outcome = followUpOutcomes.get(r.requestId);
        if (outcome === "copied") box.append(el("p", { text: COPIED_TEXT }));
        if (outcome === "blocked") {
            const id = `followup-${r.requestId}`;
            const area = el("textarea", { attrs: { id, rows: "4", readonly: "" } });
            area.value = life.followUpText;
            box.append(el("label", { text: "Copying is blocked here. Select this text, copy it with Ctrl+C, and paste it into Copilot chat:", attrs: { for: id } }), area);
        }
        box.append(el("div", { className: "tools" }, [button("Copy baseline request", async () => {
            const copied = await writeClipboard(life.followUpText);
            followUpOutcomes.set(r.requestId, copied ? "copied" : "blocked");
            renderRequests(current, { force: true });
        })]));
    }
    const wt = life.slots.workingTree;
    box.append(el("p", {
        text: life.stale
            ? "Potentially stale: no working-tree render for this request yet."
            : `Working tree received: render ${wt.renderId}${wt.retained ? "" : " (no longer kept)"}, submitted by Copilot as the working tree for this request.`,
    }));
    if (life.comparison) box.append(...comparisonParts(life.comparison));
    if (lifecycleErrors.has(r.requestId)) box.append(el("p", { className: "note warn", text: lifecycleErrors.get(r.requestId) }));
    return box;
}

/** Only Copilot's own statements (report_interaction), never anything the canvas checked. */
function reportedBox(r) {
    const box = el("div", { className: "box claims", attrs: { role: "group", "aria-labelledby": `reported-${r.requestId}` } });
    box.append(
        el("h4", { text: "Reported by Copilot", attrs: { id: `reported-${r.requestId}` } }),
        r.reported
            ? el("p", { className: "reported", text: `Reported by Copilot: ${REPORTED_TEXT[r.reported.status] ?? r.reported.status}` })
            : el("p", { className: "muted", text: "Nothing reported yet." }),
    );
    return box;
}

function requestItem(r, retained) {
    const parts = [
        el("h3", { text: `${INTENT_TITLE[r.intent]}: ${r.target.label}` }),
        el("p", { className: "muted small", text: `Request ${r.requestId}` }),
    ];
    const outcome = copyOutcomes.get(r.requestId);
    if (r.delivery) {
        parts.push(el("p", { className: `delivery delivery-${r.delivery.state}`, text: deliveryText(r.delivery) }));
        if (r.delivery.attention) parts.push(el("p", { className: "note", text: "Copilot needs your input in chat." }));
    }
    if (sendErrors.has(r.requestId)) parts.push(el("p", { className: "note warn", text: sendErrors.get(r.requestId) }));
    if (outcome === "copied") {
        parts.push(el("p", { text: COPIED_TEXT }));
    } else if (outcome === "blocked") {
        const id = `fallback-${r.requestId}`;
        const box = el("textarea", { attrs: { id, rows: "6", readonly: "" } });
        box.value = chatTexts.get(r.requestId) ?? "";
        parts.push(
            el("label", { text: "Copying is blocked here. Select this text, copy it with Ctrl+C, and paste it into Copilot chat:", attrs: { for: id } }),
            box,
        );
    } else if (!r.delivery && !sendErrors.has(r.requestId)) {
        parts.push(el("p", { className: "muted", text: "Created earlier. This panel cannot tell whether it was pasted into chat." }));
    }
    if (!retained.has(r.target.renderId)) {
        parts.push(el("p", { className: "note warn", text: "The diagram this request is about is no longer kept. Copilot will be told it is unavailable." }));
    } else if (current?.renderId && r.target.renderId !== current.renderId) {
        parts.push(el("p", { className: "note", text: `The diagram now shows another render. This request is about ${r.target.label} in render ${r.target.renderId}.` }));
    }
    if (r.lifecycle) parts.push(checkedBox(r, current));
    parts.push(reportedBox(r));
    const tools = el("div", { className: "tools" });
    if (retained.has(r.target.renderId) && current?.renderId && r.target.renderId !== current.renderId) {
        tools.append(button("Show the request's render again", () => showRequestRender(r.target.renderId, r.target.elementId, r.requestId)));
    }
    if (chatTexts.has(r.requestId)) {
        const again = el("button", { text: "Copy again", attrs: { type: "button" } });
        again.addEventListener("click", async () => {
            const ok = await writeClipboard(chatTexts.get(r.requestId));
            copyOutcomes.set(r.requestId, ok ? "copied" : "blocked");
            renderRequests(current, { force: true });
        });
        tools.append(again);
    }
    // Only after a failure, or a refusal such as RATE_LIMITED, and only when the user asks: an unknown delivery is never resent.
    const canRetry = r.delivery ? r.delivery.state === "failed" : sendErrors.has(r.requestId);
    if (current?.directSend?.available && canRetry) {
        const resend = el("button", { text: "Send again", attrs: { type: "button" } });
        resend.addEventListener("click", async () => {
            await sendToCopilot(r.requestId);
            renderRequests(current, { force: true });
        });
        tools.append(resend);
    }
    const dismiss = el("button", { text: "Dismiss request", attrs: { type: "button" } });
    dismiss.addEventListener("click", async () => {
        const res = await act("dismiss_request", { requestId: r.requestId });
        if (res.ok || res.code === "REQUEST_NOT_FOUND") {
            chatTexts.delete(r.requestId);
            copyOutcomes.delete(r.requestId);
            sendErrors.delete(r.requestId);
            followUpOutcomes.delete(r.requestId);
            lifecycleErrors.delete(r.requestId);
        }
        renderRequests(current, { force: true });
    });
    tools.append(dismiss);
    parts.push(tools);
    return el("li", { attrs: { "data-request": r.requestId } }, parts);
}

/** Open requests and the Continue in Copilot chat notice. Rebuilt only when their content changes. */
function renderRequests(s, { force = false } = {}) {
    const list = s?.requests ?? [];
    const retained = retainedIds(s);
    const key = JSON.stringify([list, [...retained], [...copyOutcomes], [...sendErrors], [...followUpOutcomes], [...lifecycleErrors],
        Boolean(s?.directSend?.available), s?.renderId ?? null]);
    if (force || key !== requestsKey) {
        requestsKey = key;
        $("requests-section").hidden = !list.length;
        $("requests").replaceChildren(...list.map((r) => requestItem(r, retained)));
    }
    if (!list.length) noticeOpen = false;
    $("continue-notice").hidden = !noticeOpen;
    const reported = list.some((r) => r.reported?.status === "user_input_required");
    const asking = list.some((r) => r.delivery?.attention);
    $("continue-text").textContent = asking ? "Copilot needs your input in chat."
        : reported ? "Copilot reported that it needs your answer in chat." : "";
}

$("intents").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-intent]");
    if (button) openComposer(button.dataset.intent, button);
});
$("composer-text").addEventListener("input", () => updateCount());
$("composer-copy").addEventListener("click", copyRequest);
$("composer-send").addEventListener("click", sendRequest);
$("composer-retarget").addEventListener("click", () => {
    const sel = current?.selection;
    if (!draft || !sel) return;
    Object.assign(draft, { renderId: sel.renderId, elementId: sel.detail.id, label: elementTitle(sel.detail) });
    renderComposer(current);
    $("composer-text").focus();
});

function cancelComposer() {
    const opener = closeComposer();
    (opener?.isConnected && !opener.closest("[hidden]") ? opener : $("outline-search")).focus();
}
$("composer-cancel").addEventListener("click", cancelComposer);
$("composer-show").addEventListener("click", () => draft && showRequestRender(draft.renderId, draft.elementId));
$("composer-section").addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
        event.preventDefault();
        cancelComposer();
    }
});
$("continue-dismiss").addEventListener("click", () => {
    noticeOpen = false;
    renderRequests(current);
    $("requests-heading").focus();
});

// --- Publish ---------------------------------------------------------------------------

function renderPublish(s) {
    const show = Boolean(s.diagram && s.snapshot);
    $("publish-section").hidden = !show;
    if (!show) return;
    const ready = s.status === "ready";
    $("publish-target").placeholder = s.publish.defaultTarget ?? "";
    $("publish-run").disabled = !ready;
    $("publish-run").textContent = `Publish revision ${s.revision}`;
    const message = $("publish-message");
    if (!ready) {
        message.textContent = "Publishing is possible once a submission is ready.";
        message.dataset.kind = "wait";
    } else if (message.dataset.kind === "wait") {
        message.textContent = "";
        message.dataset.kind = "";
    }

    const last = s.publish.last;
    $("publish-result").hidden = !last;
    if (!last) return;
    $("publish-facts").replaceChildren(
        fact("Published", `revision ${last.revision}${last.revision === s.revision ? " (current)" : ""}`),
        fact("File", last.imagePath),
        fact("SHA-256", last.svgSha256),
        fact("Docs", last.docsStatus.replace(/_/g, " ") + (last.docsMessage ? `: ${last.docsMessage}` : "")),
    );
    if ($("publish-markdown").value !== last.markdown) $("publish-markdown").value = last.markdown;
}

$("publish-run").addEventListener("click", async () => {
    if (!current) return;
    const message = $("publish-message");
    message.dataset.kind = "";
    message.textContent = "Publishing…";
    const target = $("publish-target").value.trim();
    const res = await act("publish_diagram", {
        expectedRevision: current.revision,
        ...(target ? { target } : {}),
        updateDocs: $("publish-docs").checked,
    });
    message.textContent = res.ok
        ? `Wrote ${res.imagePath} from revision ${res.revision}.`
        : `${res.code}: ${res.message}${res.hint ? ` ${res.hint}` : ""}`;
});

// --- Compare ---------------------------------------------------------------------------

function formatValue(field, value) {
    if (value === null || value === undefined) return "none";
    if (field === "ports") {
        return value.length ? value.map((p) => `${p.name ?? "(unnamed)"} ${p.port ?? "?"}→${p.targetPort ?? "?"}${p.protocol ? ` ${p.protocol}` : ""}`).join("; ") : "none";
    }
    return Array.isArray(value) ? value.join(", ") || "none" : String(value);
}

function changeItem(c) {
    if (c.entry === "resource") {
        const who = `${c.kind} ${c.name}`;
        if (c.change === "added") return listItem(`Added ${who}`, "change-added");
        if (c.change === "removed") return listItem(`Removed ${who}`, "change-removed");
        return listItem(`${who}: ${c.field} ${formatValue(c.field, c.before)} → ${formatValue(c.field, c.after)}`, "change-changed");
    }
    // The server sends the display text with each relationship change (compare.mjs).
    const what = `${c.fromLabel} ${c.label} ${c.toLabel}`;
    if (c.change === "added") return listItem(`Added relationship: ${what}`, "change-added");
    if (c.change === "removed") return listItem(`Removed relationship: ${what}`, "change-removed");
    const li = listItem(`Evidence changed: ${what}`, "change-changed");
    li.append(el("ul", {}, [
        ...c.added.map((e) => el("li", {}, [el("span", { text: `+ ${e.field}${e.value !== undefined ? ` = ${e.value}` : ""} ` }), mono(e.pointer)])),
        ...c.removed.map((e) => el("li", {}, [el("span", { text: `− ${e.field}${e.value !== undefined ? ` = ${e.value}` : ""} ` }), mono(e.pointer)])),
    ]));
    return li;
}

let retainedKey = "";

function snapshotLabel(r) {
    const time = r.receivedAt.replace("T", " ").replace(/\.\d+Z$/, "Z");
    return `${r.release} / ${r.profile} · ${time} · ${r.renderId}${r.active ? " (active)" : ""}`;
}

function renderCompare(s) {
    const retained = s.retained ?? [];
    $("compare-section").hidden = !retained.length;
    if (!retained.length) return;

    const key = retained.map((r) => `${r.renderId}${r.active ? "*" : ""}`).join(",");
    if (key !== retainedKey) {
        retainedKey = key;
        const keep = { base: $("compare-base").value, target: $("compare-target").value };
        for (const which of ["base", "target"]) {
            $(`compare-${which}`).replaceChildren(...retained.map((r) => el("option", { text: snapshotLabel(r), attrs: { value: r.renderId } })));
        }
        const ids = retained.map((r) => r.renderId);
        const active = retained.find((r) => r.active)?.renderId ?? ids.at(-1);
        const before = ids[Math.max(0, ids.indexOf(active) - 1)];
        $("compare-base").value = ids.includes(keep.base) ? keep.base : before;
        $("compare-target").value = ids.includes(keep.target) ? keep.target : active;
    }

    const cmp = s.comparison;
    if (!cmp) {
        $("comparison").replaceChildren();
        return;
    }
    const side = (x) => `${x.provenance.release} / ${x.provenance.profile} (${x.renderId})`;
    const t = cmp.totals;
    $("comparison").replaceChildren(
        el("h3", { text: `${side(cmp.base)} → ${side(cmp.target)}` }),
        el("p", { text: cmp.identical ? "No differences in the compared fields."
            : `Resources: ${t.resources.added} added, ${t.resources.removed} removed, ${t.resources.changed} changed. `
                + `Relationships: ${t.relationships.added} added, ${t.relationships.removed} removed, ${t.relationships.changed} with changed evidence.` }),
        el("ul", { className: "list changes" }, cmp.changes.map(changeItem)),
        el("p", { className: "muted small", text: cmp.note }),
    );
}

$("compare-run").addEventListener("click", async () => {
    const message = $("compare-message");
    message.textContent = "Comparing…";
    const res = await act("compare_snapshots", { baseRenderId: $("compare-base").value, targetRenderId: $("compare-target").value });
    message.textContent = res.ok ? `${res.changeCount} change${res.changeCount === 1 ? "" : "s"}.` : `${res.code}: ${res.message}`;
});

// --- Whole panel -----------------------------------------------------------------------

function render(s) {
    current = s;
    let text = STATUS_TEXT[s.status] ?? s.status;
    if (s.status === "ready") text = `Ready at revision ${s.revision}.`;
    if (s.status === "failed" && s.snapshot) text += ` The snapshot below is from revision ${s.snapshot.activatedAtRevision}, before the failure.`;
    else if (s.status === "failed" && s.lastGood) text += ` Showing revision ${s.lastGood.revision} from before the failure.`;
    setStatus(s.status, text);

    renderSnapshot(s);
    const errorDiagnostics = s.errorDiagnostics ?? [];
    $("error-diagnostics-section").hidden = !(s.status === "failed" && errorDiagnostics.length);
    $("error-diagnostics").replaceChildren(
        ...errorDiagnostics.map((d) => listItem(describeDiagnostic(d), `sev-${d.severity}`)),
        ...((s.errorDiagnosticTotal ?? 0) > errorDiagnostics.length
            ? [listItem(`… and ${s.errorDiagnosticTotal - errorDiagnostics.length} more that were not kept.`, "muted")]
            : []),
        ...(s.errorDetailsPath ? [listItem(`Full list: ${s.errorDetailsPath}`, "muted")] : []),
    );

    // Missing dependencies: the setup box shows the install command, or only the folder when its path is
    // unusual (no command is built then); the error line keeps only the code and message.
    const command = s.error?.command ?? null;
    const folder = command ? null : s.error?.folder ?? null;
    const setupText = command ?? folder;
    $("setup").hidden = !setupText;
    $("setup-run-command").hidden = !command;
    $("setup-run-folder").hidden = !folder;
    $("copy-setup").textContent = folder ? "Copy folder path" : "Copy command";
    $("setup-command").setAttribute("aria-label", folder ? "Extension folder" : "Install command");
    if ($("setup-command").value !== (setupText ?? "")) {
        $("setup-command").value = setupText ?? "";
        $("setup-message").textContent = "";
    }
    const error = $("error");
    error.hidden = !s.error;
    error.textContent = s.error ? `${s.error.code}: ${s.error.message}${s.error.hint && !setupText ? " " + s.error.hint : ""}` : "";

    $("version").textContent = s.version ? `Version ${s.version}` : "";
    $("revision").textContent = String(s.revision);
    $("renderer").textContent = s.renderer.ok
        ? `Viz.js ${s.renderer.vizVersion}` + (s.renderer.graphvizVersion ? ` · Graphviz ${s.renderer.graphvizVersion}` : "")
        : "Missing";

    renderDiagram(s);
    renderView(s);
    renderViewFile(s);
    renderOutline(s);
    renderSelection(s);
    renderComposer(s);
    renderRequests(s);
    renderPublish(s);
    renderCompare(s);
}

/** Fetches the state as JSON, failing after REQUEST_TIMEOUT_MS or when aborted. */
async function fetchState() {
    const controller = new AbortController();
    let expire;
    // Rejects on abort, whatever the request is waiting for: the answer or the rest of its body.
    const aborted = new Promise((_, reject) => {
        expire = () => {
            controller.abort();
            reject(new Error("timeout"));
        };
    });
    aborted.catch(() => {}); // only observed through the races below
    abortRequest = expire;
    const timer = setTimeout(expire, REQUEST_TIMEOUT_MS);
    try {
        const res = await Promise.race([fetch("state.json", { cache: "no-store", signal: controller.signal }), aborted]);
        if (!res.ok) throw new Error(String(res.status));
        return await Promise.race([res.json(), aborted]);
    } finally {
        clearTimeout(timer);
        if (abortRequest === expire) abortRequest = null;
    }
}

async function refresh(loop) {
    if (stopped) return;
    try {
        const state = await fetchState();
        // A poll from a loop that a Reconnect replaced is stale: the new loop's request is newer.
        // A refresh after the panel's own action (no loop) is drawn at once, not on the next poll.
        if (loop !== undefined && loop !== pollLoop) return;
        // events only goes up, so a smaller number is an older answer that arrived late: never drawn.
        if (state.events > lastEvents || (redrawNeeded && state.events === lastEvents)) {
            lastEvents = state.events;
            redrawNeeded = false;
            render(state);
        }
        failures = 0;
    } catch {
        if (loop !== pollLoop) return; // aborted by a Reconnect, not a failure of the new loop
        // One failed or stalled request is not proof that the server stopped: retry, waiting longer each time.
        failures++;
        redrawNeeded = true; // redraw everything once the server answers again, without letting an older answer in
        $("view-controls").disabled = true;
        if (failures > RETRY_DELAYS_MS.length) {
            stopped = true;
            $("reconnect-tools").hidden = false;
            setStatus("disconnected", "Disconnected: this panel's server is not answering. "
                + "Press Reconnect to try again, or close and reopen the canvas.");
        } else {
            setStatus("disconnected", `Disconnected: retrying (attempt ${failures} of ${RETRY_DELAYS_MS.length})…`);
        }
    }
}

async function poll(loop) {
    if (loop !== pollLoop) return; // a newer loop took over
    await refresh(loop);
    if (!stopped && loop === pollLoop) setTimeout(() => poll(loop), failures ? RETRY_DELAYS_MS[failures - 1] : POLL_MS);
}

function startPolling() {
    abortRequest?.(); // a late answer from the old loop must not overwrite newer state
    stopped = false;
    failures = 0;
    $("reconnect-tools").hidden = true;
    poll(++pollLoop);
}

$("reconnect").addEventListener("click", () => {
    setStatus("disconnected", "Reconnecting…");
    startPolling();
});

startPolling();
