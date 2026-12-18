# GitHub Workflows

A repository-aware GitHub Copilot canvas for browsing, dispatching, monitoring, cancelling, and re-running GitHub Actions workflows.

## Installation

Install the matching marketplace plugin:

```bash
copilot plugin install gh-workflows@awesome-copilot
```

Or ask Copilot to install the reusable extension directly:

```text
Install this extension: https://github.com/github/awesome-copilot/tree/main/extensions/gh-workflows
```

For a manual install, copy this folder to `~/.copilot/extensions/gh-workflows/` for the current user or `.github/extensions/gh-workflows/` for a workspace. Reload extensions, then open the `gh-workflows` canvas.

## Features

- Browse active and disabled workflows for the current repository or an explicit `owner/name`.
- Generate dispatch forms from `workflow_dispatch` input definitions in workflow YAML.
- Dispatch runs on the current branch, default branch, or another repository branch.
- Monitor recent runs and inspect jobs, steps, logs, and available reports.
- Read report artifacts from bounded ZIP metadata without extracting arbitrary
  artifact contents to disk.
- Cancel active runs, re-run completed runs, and re-run only failed jobs.
- Send failed runs to Copilot chat for diagnosis.
- Remember the most recently used dispatch inputs for each repository and workflow.

The extension uses the authenticated `gh` and `git` command-line tools. GitHub and repository permissions apply to every operation.

## How this differs from Repo Actions Hub

Both `gh-workflows` and [`repo-actions-hub`](../repo-actions-hub/) can list workflows and dispatch `workflow_dispatch` runs with generated input forms. `gh-workflows` also provides operational follow-through for a run: cancellation, full or failed-job re-runs, failed-step logs, Markdown/HTML artifact reports, and failed-run diagnosis in Copilot chat. Choose `repo-actions-hub` for its broader repository actions workspace, or `gh-workflows` when detailed run operations and report inspection are the primary workflow.

## Files

- [extension.mjs](extension.mjs) - Copilot SDK registration, local canvas server, durable preferences, and run actions.
- [extension.json](extension.json) - canonical request-driven canvas/action metadata used by both the harness and runtime registration.
- [lib/gh.mjs](lib/gh.mjs) - repository-aware wrappers around `gh` and `git`.
- [lib/canvas-server.mjs](lib/canvas-server.mjs) - trusted canvas host URL construction and fail-closed port rebinding.
- [lib/artifact-zip.mjs](lib/artifact-zip.mjs) - bounded ZIP indexing and report reads.
- [lib/private-state.mjs](lib/private-state.mjs) - cross-process locked, atomic private state updates.
- [lib/yaml-dispatch.mjs](lib/yaml-dispatch.mjs) - dependency-free extraction of `workflow_dispatch` inputs.
- [ui/index.html](ui/index.html) - canvas UI.
- [assets/preview.png](assets/preview.png) - gallery preview.
- [lib/artifact-zip.test.mjs](lib/artifact-zip.test.mjs),
  [extension-manifest.test.mjs](extension-manifest.test.mjs),
  [lib/canvas-server.test.mjs](lib/canvas-server.test.mjs),
  [lib/gh.test.mjs](lib/gh.test.mjs), and
  [lib/private-state.test.mjs](lib/private-state.test.mjs),
  [lib/yaml-dispatch.test.mjs](lib/yaml-dispatch.test.mjs), and
  [ui/ui-state.test.mjs](ui/ui-state.test.mjs) - archive-safety, dispatch
  attribution, state concurrency, workflow parsing, and UI state tests.

## Canvas actions

Canvas ID: `gh-workflows`.

| Action | Input | Behavior |
| --- | --- | --- |
| `list_workflows` | None | Lists workflows and their dispatch inputs. |
| `list_runs` | `{ "workflow"?, "branch"?, "limit"? }` | Lists recent workflow runs. |
| `run_workflow` | `{ "workflow", "ref"?, "inputs"? }` | Dispatches a manually runnable workflow. |
| `get_run` | `{ "runId" }` | Returns a run's jobs and steps. |
| `get_run_summary` | `{ "runId" }` | Lists artifacts and renders report files found in them. |
| `get_failed_log` | `{ "runId" }` | Returns truncated failed-step logs. |
| `cancel_run` | `{ "runId" }` | Requests cancellation of an active run. |
| `rerun` | `{ "runId", "failedOnly"? }` | Re-runs all jobs or only failed jobs. |

## Storage

Last-used dispatch inputs and canvas server bindings are stored below `~/.copilot/extensions/gh-workflows/artifacts/`, or the corresponding `COPILOT_HOME` directory when configured.

## Validation

```bash
node --check extensions/gh-workflows/extension.mjs
node --check extensions/gh-workflows/lib/gh.mjs
node --check extensions/gh-workflows/lib/artifact-zip.mjs
node --check extensions/gh-workflows/lib/yaml-dispatch.mjs
node --test extensions/gh-workflows/lib/*.test.mjs extensions/gh-workflows/ui/*.test.mjs
npm run plugin:validate
npm run build
npm run website:data
```

## License

MIT
