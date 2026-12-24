---
name: blazor-component-preview
description: Visualize an existing Blazor WebAssembly Razor component, page, MudBlazor dialog, form, table, data grid, dashboard, or custom component before running the application. Use when asked to preview, visualize, inspect the appearance of, mock up, or understand the layout of a .razor file without launching the application. Generate an offline browser-viewable static HTML preview with synthetic data and source-informed styling.
---

# Blazor component preview

## Goal

Create a faithful, clearly labeled visual approximation of a selected Razor component so a developer or reviewer can understand its appearance before running the application. Default to a static, offline HTML document. Never present an inferred mock as an actual rendered Blazor component.

## 1. Resolve the component and scope

- Use the component named in the prompt, selected in the editor, or supplied by the user. Resolve the exact file path and containing project. If ambiguous, ask which component.
- Read repository instructions applicable to the component. In a multi-repository solution, inspect only available repositories relevant to the frontend.
- Use the component's actual source as the authority; do not invent widgets or redesign it.
- Preview the component itself by default. Include surrounding page layout only if requested or necessary to understand the appearance (for example, a dialog overlay or layout-dependent width). Mark inferred surroundings.
- If the user specifies a viewport, theme, locale, data state, permission, or parameters, preserve them. Otherwise use the project's evidenced default theme and direction and a representative desktop viewport (1440x900).

## 2. Inspect the source (read-only)

Locate and read, as relevant:

1. The target `.razor` file, its `.razor.cs`, base class, partial classes, and nearby `.razor.css`.
2. Parent usages, routes, layouts, nested child components, render fragments, and applicable `_Imports.razor` files.
3. The project file, central package versions, and local package metadata to identify the .NET and MudBlazor versions. Never assume the latest package version.
4. `wwwroot/index.html`, relevant stylesheets, CSS variables, font and icon definitions, layout styles, and theme configuration (including `MudThemeProvider`, palettes, typography, and dark mode).
5. Parameters, DTO shapes, template contexts, flags, lifecycle state, permission checks, localization, validation, conditional rendering, and repeaters. Inspect service contracts only; do not invoke production services.
6. Custom wrappers and shared UI libraries, including ABP components when present. Recursively inspect visual children within the requested scope. Avoid expanding unrelated dependencies.

Record the evidence for every substantial region: component source, parameter or conditional, CSS/theme source, and any unresolved dependencies. Do not claim to have read a file that is unavailable.

## 3. Choose a safe representative state

- Use deterministic fictional values matching parameter types, DTO fields, column formats, and known localization keys. Prefer a few representative rows or values rather than copying production records.
- Respect default parameter values and initial conditions. If data is asynchronously loaded, distinguish initial loading from the representative populated state.
- Show only controls permitted in the chosen hypothetical authorization state; clearly label any assumed permissions. Do not infer what an actual user can access.
- For conditional UI, show the requested state first. If useful, offer separate clearly labeled views of states actually present in source: populated, empty, loading, error, disabled, read-only, validation, dialog open/closed, or dark mode. Do not add unsupported states.
- For missing values or localizations, use explicit sample text. Keep source-derived labels, format, direction (RTL/LTR), and ordering where known.
- A dialog preview should show the open dialog in its intended container, and acknowledge that open state is simulated if it normally requires a dialog service.

## 4. Translate source to the visual document

Map Razor structure and component parameters to semantic HTML and source-informed CSS. Preserve hierarchy, dimensions, breakpoints, spacing, theme, labels, icons, visible conditions, and order.

| MudBlazor source | Preview requirements |
| --- | --- |
| MudGrid / MudItem | Responsive 12-column layout; honor xs/sm/md/lg/xl/xxl spans where specified and source spacing. |
| MudStack | Direction, wrapping, alignment, justification, spacing. |
| MudPaper / MudCard | Padding, elevation, outlined/square states, title and body hierarchy. |
| MudText / MudDivider | Typography, alignment, wrapping and divider orientation. |
| MudTable / MudDataGrid | Exact known column order, headers, representative rows, formatting, dense/striped/bordered states, and only evidenced toolbar/filter/pager/actions. Distinguish table cells from templated content. |
| MudForm / MudTextField / MudNumericField / MudSelect / MudAutocomplete / MudDatePicker | Field label, variant, size, order, width, adornments, required/disabled/read-only/error state and representative values. |
| MudButton / MudIconButton / MudFab / MudChip / MudSwitch / MudCheckBox / MudRadio | Correct labels, colors, variants, sizes, icons, selection and disabled state. |
| MudDialog / MudPopover / MudMenu | Overlay, placement, dimensions, title, content, actions; explicitly simulate open state. |
| MudTabs / MudExpansionPanels / MudDrawer | Correct tabs/panels/drawer positions and initial selected or expanded state. |
| MudProgressCircular / MudProgressLinear / MudSkeleton / MudAlert | Actual known loading, feedback and message placement. |

- Resolve `@if`, `@switch`, loops, bindings, `RenderFragment` and templates from available source; choose safe sample inputs rather than executing expressions or C#.
- Prioritize the project's styles over generic MudBlazor approximations. Use trustworthy locally available assets; do not assume generated CSS class names or that referencing MudBlazor CSS alone reproduces component rendering.
- Use the real project breakpoints when known; otherwise state the approximation. Avoid approximating a custom grid/form with a generic card when its source is available.
- Where local icons, fonts, CSS or child implementations are missing, use the closest labeled fallback and state the resulting limitation. Do not invent business functionality.
- Never include sensitive data, customer content, secrets, real authentication tokens, or external API endpoints in the preview.

## 5. Produce an offline HTML preview

- Create one self-contained `index.html` for the requested component with HTML, scoped CSS and only optional locally defined JavaScript for explicitly simulated UI interactions.
- Write it into a project-local preview folder so it is directly accessible in the editor/explorer: `<project-dir>/.blazor-previews/<component>/<unique-id>/index.html` (or `<project-dir>/obj/blazor-component-previews/<component>/<unique-id>/index.html` if you prefer build-ignored output). If that directory cannot be created or written, fall back to a user-authorized workspace path and note it. Never overwrite an existing artifact unintentionally.
- Do not edit the original Razor files, project files, DI configuration, package references, launch settings, or application source. Do not edit `.gitignore` or commit generated previews unless explicitly requested; if the chosen folder is tracked or unignored, remind the user in the handoff report.
- Use safe semantic HTML and a viewport meta tag. Escape all source-derived text and attribute values; do not inject raw executable source or untrusted markup.
- Bundle only trusted local CSS or assets needed for fidelity; make the preview work without servers or network access. Do not use CDNs, remote fonts, remote images, forms that submit, API calls, external scripts, telemetry, or runtime C# execution.
- Keep preview chrome minimal. Add a small unobtrusive label outside the component: "Static preview · simulated data". Show assumptions and unsupported behaviors outside the component or in the report, not as invented product UI.
- Optional simulated tabs, dialog toggles, filters, or viewports must change the preview as advertised, stay entirely local, preserve the source layout, and never pretend to execute application logic. Omit decorative or inert preview controls.
- Include a short source-evidence comment in the generated HTML, listing relative file paths, key state assumptions, and missing dependencies. Do not copy private code or data into the comment.

## 6. Verify and hand off

- Confirm the exact generated file exists and contains a complete self-contained HTML document.
- Check that it matches the source-derived component type, visible controls, titles, regions, columns, order, dependencies, and chosen state.
- Check that no network requests or real service integrations are present. Check at desktop width and, when responsive behavior matters, a narrow viewport (e.g., 390px) or the user's requested widths.
- If a supported browser/screenshot tool is available, open the generated file locally, inspect the actual preview, check for clipping, overflow, or missing styling, and correct issues. Do not start a web server or build the project in static mode. If browser or screenshot tools are unavailable, report that visual validation was not performed and provide the HTML path for manual opening.
- Use an IDE/browser opening action only if supported and appropriate. Otherwise give the project-relative and absolute output paths and a platform-appropriate way to open it locally.
- Report: component type, inspected source files/theme, preview artifact path (project-relative and absolute), git-ignore status/reminder, selected state/viewport, assumptions, and fidelity limitations. Separate source-confirmed details from inferred examples and state whether visual verification occurred.

## Optional higher-fidelity rendering (explicit opt-in only)

Use only when the user explicitly requests real component rendering and agrees to compiling/running a separate preview host. This is not the default no-execution workflow.

- Do not run the main application. Inspect the dependency graph, local SDK and exact package references. A Razor component may run substantial C# during rendering; this mode is execution.
- Propose an isolated, disposable preview project, referencing or copying the minimum safe sources; use version-pinned MudBlazor and project-matching styling. Mock all application service, authentication, localization, navigation and JS interop dependencies as appropriate; register MudBlazor services and required providers for the identified version.
- Avoid running unknown lifecycle code, project build hooks, or repository scripts without inspecting them; do not use production config, database, identity, API or network endpoints. If safe isolation cannot be established, stop and use static mode instead.
- Static `HtmlRenderer` can produce real HTML from compatible compiled components, but does not support normal interactive events or all JS-dependent MudBlazor behaviors; do not promise exact rendering. For true browser interactivity, an isolated local Blazor host may be needed.
- Never silently switch to this mode when static preview fidelity is limited. Explain what would need to be compiled/executed and get explicit authorization before doing it. Report which mode was used and which mocks or adaptations affect fidelity.

## Request examples

- "Visualize the selected Razor component without running the app."
- "Preview EngagementList.razor with four synthetic rows and our actual theme."
- "Show this MudDialog open at desktop and mobile widths."
- "Preview the populated and empty states of this MudDataGrid."
- "Show me this component as a read-only user using Arabic RTL."

For a request to modify the actual component, follow the applicable repository instructions; this preview skill itself is read-only with respect to application source.
