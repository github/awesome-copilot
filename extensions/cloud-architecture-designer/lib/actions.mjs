// The canvas actions: for each one, the CanvasInstance method that runs it and
// which clients may call it. The agent is Copilot (through the SDK); the panel
// is the browser page (through the loopback server). This is the only list:
// instance.mjs runs actions from it and canvas.mjs registers the agent's.

/** Every action: the CanvasInstance method that runs it, and which clients may call it. */
export const ACTIONS = Object.freeze({
    submit_manifests:   { method: "ingest",            agent: true,  panel: false },
    inspect_graph:      { method: "inspectGraph",      agent: true,  panel: true },
    set_view:           { method: "setView",           agent: true,  panel: true },
    compare_snapshots:  { method: "compareSnapshots",  agent: true,  panel: true },
    publish_diagram:    { method: "publishDiagram",    agent: true,  panel: true },
    save_view:          { method: "saveView",          agent: true,  panel: true },
    // Only the panel creates and dismisses requests: an agent must never create a user-authority request.
    get_change_request: { method: "getChangeRequest",  agent: true,  panel: false },
    report_interaction: { method: "reportInteraction", agent: true,  panel: false },
    clear_selection:    { method: "clearSelection",    agent: false, panel: true },
    create_request:     { method: "createRequest",     agent: false, panel: true },
    dismiss_request:    { method: "dismissRequest",    agent: false, panel: true },
    request_agent:      { method: "requestAgent",      agent: false, panel: true },
    // Going back to a request's render, and choosing a new commit as its baseline.
    show_render:        { method: "showRender",        agent: false, panel: true },
    use_new_baseline:   { method: "useNewBaseline",    agent: false, panel: true },
});

/** Actions registered with Copilot. */
export const AGENT_ACTIONS = new Set(Object.keys(ACTIONS).filter((name) => ACTIONS[name].agent));
/** Actions the panel may call through the loopback server. Submissions come from the agent only. */
export const PANEL_ACTIONS = new Set(Object.keys(ACTIONS).filter((name) => ACTIONS[name].panel));
