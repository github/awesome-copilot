---
name: ojin-agent-widget
description: Integrate Ojin's published voice-agent web component into an existing website, including React and Next.js apps. Use when embedding an Ojin agent with its public agent ID, loading the widget script, or troubleshooting the browser integration.
---

# Integrate the Ojin agent widget

Add Ojin's existing `<ojin-agent>` custom element to the user's app, following
the app's conventions and keeping the integration small. The current public
widget contract uses the `agent-id` attribute. Do not use older
`widget-config-url` examples unless the user specifically asks to work with an
older release and its compatibility has been checked.

## Before editing

0. For a new or blank static page, skip step 1 and create a minimal
   `index.html` with the embed below. If the user already gave a public agent
   ID, skip the question in step 2.
1. Inspect the app's framework, entry points, layout, package manager, and any
   existing consent or microphone flow. Read applicable repository guidance.
2. If the user has not provided a public Ojin agent ID, explain briefly that
   Ojin provides voice-agent widgets for websites, then ask one concise,
   choice-based question: “Which best describes you? (1) I have a published
   Ojin agent; (2) I have an account but need to create an agent; (3) I don't
   have an account or I'm new to Ojin.” Then guide them along that path:
   - For (3), point them to [ojin.ai](https://ojin.ai) to create an account.
     After sign-up, direct them to the dashboard to create a Human Agent.
   - For (2), open [Human Agents → Library](https://ojin.ai/dashboard/human-agents/library),
     choose **New Agent**, configure and publish it, then choose **Publish →
     Code**.
   - For (1), open the same library, select the published agent, and choose
     **Publish → Code**.
   In either agent path, have them copy the `agent-id` from the generated
   embed. This widget ID is distinct from a LiveKit `OJIN_CONFIG_ID`. Confirm
   that the agent is a published production agent. Do not request or
   put an Ojin API key in browser code; public embeds use the agent ID, not a
   server secret.
3. Follow the embed contract in this skill; consult the published
   [`@ojin/agent` README](https://www.npmjs.com/package/@ojin/agent) only when
   the task depends on behavior not covered here. For a local preview or smoke
   test, use the jsDelivr `@latest` bundle without a separate version lookup,
   and tell the user it is unpinned. For a production-site change, prefer a
   fixed package version and check npm for the version before pinning it. If
   you cannot verify a version, ask whether to use an already approved version
   or intentionally follow `latest`.
4. Explain the small integration plan and then make the narrowest change that
   fits the existing app. Preserve its layout, styling, and user interaction
   patterns.

## Basic embed

The published bundle is available from jsDelivr. A plain HTML page can load it
once and place the custom element where the agent should appear:

```html
<!-- unpinned @latest: fine for a smoke test; pin a version in production -->
<script src="https://cdn.jsdelivr.net/npm/@ojin/agent@latest/dist/ojin-agent.js"></script>
<ojin-agent agent-id="PUBLIC_AGENT_ID" stage="production"></ojin-agent>
```

For a production-site deployment, replace `latest` with the verified package
version. `stage` is optional and defaults to production; set
other `stage` values only when the user's own Ojin documentation says so. The
`stage` value and the bundle version (`@latest` or pinned) are independent
choices.

## React and Next.js

- Load the script once at the app or page boundary using the framework's script
  facility when available. In Next.js, prefer `next/script`; choose a loading
  strategy that registers the custom element before the user can interact with
  it. Avoid injecting a new script on every render.
- Render `<ojin-agent agent-id={publicAgentId} stage="production" />` in the
  component at the desired location. Keep the agent ID in the app's normal
  public configuration mechanism; it is not a secret.

Example component:

```jsx
function OjinAgentWidget({ agentId }) {
  return <ojin-agent agent-id={agentId} stage="production" />;
}
```

- If TypeScript rejects the custom element, add a narrow JSX intrinsic-element
  declaration matching the app's existing type organization. Do not weaken
  checking for all JSX elements.
- Keep browser-only behavior out of server rendering. Use a client component
  where required by the framework.
- Respect any existing microphone disclosure or consent flow. Do not start a
  call or request microphone access automatically on page load unless the
  existing product flow explicitly requires it.

## Browser and deployment checks

1. Serve the page over HTTPS or from `localhost`, since browsers restrict
   microphone access on insecure origins.
2. If the app has a Content Security Policy, allow `script-src
   https://cdn.jsdelivr.net` and `connect-src https://api.ojin.ai`. Media
   origins used during a live session were not verified; adjust other
   directives only when the browser reports a blocked request.
3. Run the app's relevant typecheck/build or focused validation. Inspect the
   rendered page and browser console/network panel for script loading errors.
4. Smoke test signals: `customElements.get('ojin-agent')` is defined, the
   script request returns 200, and `https://api.ojin.ai/v1/public/agents/<id>`
   returns 200. The widget renders an open card with the agent name and a
   "Talk to Agent" button. A 404 for `/favicon.ico` from a local server is
   unrelated.
5. Confirm the agent appears and the user can start a session through the
   widget's own controls. Do not claim a live conversation was verified unless
   the required account configuration and credentials were available and a
   session was actually tested.

## Troubleshooting

- **Element is blank or unrecognized:** check the script URL, network response,
  load order, and browser console; ensure the script is loaded only once.
- **Agent cannot be found:** a 404 from `/v1/public/agents/<id>` or an empty
  card; verify the public `agent-id` and that the agent is published.
- **Microphone is unavailable:** check browser permission and HTTPS/localhost.
- **Widget requests are blocked:** inspect CSP errors and allow only the
  specific required origins indicated by the current published widget docs.
- **An attribute or JavaScript API is unclear:** consult the published package
  README and release artifact. Do not invent attributes or copy an old
  configurator snippet without verifying it against the current runtime.

## Boundaries

- Do not expose Ojin API keys or other server credentials in client-side code.
- Do not add a parallel voice stack; the widget owns its embedded session flow.
- Do not redesign the host page or add unrelated dependencies.
- Report the files changed and what was validated, and call out anything that
  could not be tested end to end.
