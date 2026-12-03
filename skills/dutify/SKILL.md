---
name: dutify
description: 'Create, search and update tasks, wiki pages, feature requests and bug reports in Dutify through its HTTP "lite" API. Discovers the exact endpoints from the public API catalog at https://dutify.ai/mp/api/v1/api-catalog, then calls them with an X-API-Key header. Use when the user wants to read or change anything in a Dutify workspace (tasks, comments, wiki pages, boards, feature requests, bugs), even if they do not mention the API.'
---

# Dutify

Work with a Dutify workspace over HTTP: project-management tasks, wiki pages, and feature requests and bug reports on public boards. The "lite" endpoints accept human-readable names (status, priority, assignee email) instead of internal IDs, which makes them practical to call from an agent.

## When to Use This Skill

- "Create a task called X in the Backlog list and assign it to sam@example.com"
- "Find open tasks tagged `urgent`" / "Move PROJ-42 to In Progress"
- "Write a wiki page from these notes" / "Search the wiki for our deploy runbook"
- "List the feature requests on our roadmap board" / "File a bug report"

## Prerequisites

- A Dutify API key, sent as the `X-API-Key` header. A workspace key (`dk_live_…`) is bound to one workspace. A personal key (`du_live_…`) can reach several workspaces, so pass the workspace identifier explicitly on every data call.
- The workspace **identifier** (not its display name). It is returned as `identifier` by the context endpoint below.
- Read the key from an environment variable (for example `DUTIFY_API_KEY`). Never paste it into code or commit it.

## Step 1: Discover the endpoint in the catalog

The catalog is public and is the deployed contract, so check it rather than guessing an endpoint shape.

```bash
# 1. List services and resource tags
curl -s https://dutify.ai/mp/api/v1/api-catalog

# 2. Full detail for one tag: operations, parameters, request/response schemas
curl -s "https://dutify.ai/mp/api/v1/api-catalog/Tasks%20%28Lite%29"
```

URL-encode tag names (`Tasks (Lite)` → `Tasks%20%28Lite%29`). The catalog spans three services, all on the `dutify.ai` host:

| Service | Useful lite tags |
|---|---|
| Project Management | `Context (Lite)`, `Tasks (Lite)`, `Search (Lite)`, `Comments (Lite)`, `Structure (Lite)`, `Views (Lite)` |
| Wiki (`service: Codexum`) | `Wiki Spaces (Lite)`, `Wiki Pages (Lite)`, `Wiki Search` |
| Feature requests and bugs (`service: Roadmarq`) | `Boards (Lite)`, `Feature Requests (Lite)`, `Bug Reports (Lite)` |

**URL rule:** each operation's `path` is absolute from the host root (for example `/api/wiki/v1/...`). Build the URL as `https://dutify.ai` + `path`. Do not prepend the tag's `baseUrl`, which already contains the same prefix and would double it.

## Step 2: Resolve names to identifiers

Lite endpoints take **names** for enum-like values and **identifiers** for structure:

- Names: status, priority, level, task type, tags, custom-field option values. Assignees are emails.
- Identifiers: workspace, list, sprint. Tasks accept an identifier or a short key such as `PROJ-42`.

One call returns the workspace's spaces, folders, lists, and each list's statuses, priorities, task types and custom fields:

```bash
curl -s -H "X-API-Key: $DUTIFY_API_KEY" \
  "https://dutify.ai/mp/api/v1/workspaces/$DUTIFY_WORKSPACE/lite/context"
```

Lists can sit inside folders, and folders can nest, so walk `spaces[].lists` and `spaces[].folders[]` recursively when looking a list up by name.

## Step 3: Call the endpoint

### Tasks

```bash
# Create (only "title" is required; "list" takes a list identifier)
curl -s -X POST "https://dutify.ai/mp/api/v1/tasks/lite?workspace=$DUTIFY_WORKSPACE" \
  -H "X-API-Key: $DUTIFY_API_KEY" -H "Content-Type: application/json" \
  -d '{"title":"Write Q1 plan","list":"<listIdentifier>","status":"To Do","priority":"High","assignees":["sam@example.com"],"tags":["planning"]}'

# Search (cursor pagination: pass nextCursor back until it is null)
curl -s -H "X-API-Key: $DUTIFY_API_KEY" \
  "https://dutify.ai/mp/api/v1/tasks/lite/search?workspace=$DUTIFY_WORKSPACE&q=plan&status=In%20Progress&limit=50"

# Partial update by short key or identifier
curl -s -X PATCH "https://dutify.ai/mp/api/v1/tasks/lite/PROJ-42?workspace=$DUTIFY_WORKSPACE" \
  -H "X-API-Key: $DUTIFY_API_KEY" -H "Content-Type: application/json" \
  -d '{"status":"In Progress"}'

# Comment
curl -s -X POST "https://dutify.ai/mp/api/v1/tasks/lite/PROJ-42/comments?workspace=$DUTIFY_WORKSPACE" \
  -H "X-API-Key: $DUTIFY_API_KEY" -H "Content-Type: application/json" -d '{"text":"Done, see PR #12"}'
```

Search returns `{"items": [...], "nextCursor": "..."}`. There is no total count or offset. Tasks in a `CLOSED`-type status are hidden unless you add `includeClosed=true`.

Before sending any other body, read its schema in the tag detail.

### Wiki pages

```bash
W=https://dutify.ai/api/wiki/v1/workspaces/$DUTIFY_WORKSPACE/wiki

curl -s -H "X-API-Key: $DUTIFY_API_KEY" "$W/spaces/lite"                    # list spaces (gives space keys)
curl -s -H "X-API-Key: $DUTIFY_API_KEY" "$W/spaces/ENG/pages/lite"          # list pages in a space

# Create a page from Markdown (only "title" is required)
curl -s -X POST "$W/spaces/ENG/pages/lite" \
  -H "X-API-Key: $DUTIFY_API_KEY" -H "Content-Type: application/json" \
  -d '{"title":"Deploy runbook","markdown":"# Deploy\n\n1. Tag the release\n2. Run the pipeline"}'

# Search: mode = keyword | semantic | hybrid (default hybrid)
curl -s -H "X-API-Key: $DUTIFY_API_KEY" "$W/search/lite?q=deploy%20runbook&mode=hybrid&limit=10"
```

Pages are addressed by `slug` inside a space (`.../pages/lite/{slug}`) for get, update (`PUT`) and move. For answers grounded in the wiki, `POST $W/search/retrieve/lite` returns citable passages; check its body schema in the `Wiki Search` tag first.

### Feature requests and bug reports

These endpoints take the workspace as the `workspaceIdentifier` query parameter.

```bash
R=https://dutify.ai/api/roadmarq/v1

curl -s -H "X-API-Key: $DUTIFY_API_KEY" "$R/boards/lite?workspaceIdentifier=$DUTIFY_WORKSPACE"   # boards (gives slugs)

curl -s -X POST "$R/boards/roadmap/requests/lite?workspaceIdentifier=$DUTIFY_WORKSPACE" \
  -H "X-API-Key: $DUTIFY_API_KEY" -H "Content-Type: application/json" \
  -d '{"title":"Dark mode","description":"Requested by three customers"}'

curl -s -X POST "$R/boards/roadmap/bugs/lite?workspaceIdentifier=$DUTIFY_WORKSPACE" \
  -H "X-API-Key: $DUTIFY_API_KEY" -H "Content-Type: application/json" \
  -d '{"title":"Export fails on large lists","stepsToReproduce":"1. Open a list with 5k tasks\n2. Export CSV","expectedResult":"CSV downloads","actualResult":"Spinner never ends"}'
```

Single items are addressed by short ID: `$R/requests/lite/{shortId}` and `$R/bugs/lite/{shortId}`, with sub-resources such as `/status` (change by status name) and `/comments`; requests also take `/votes`, bugs take `/affected` and `/assignee`.

## Guidelines

1. **Catalog first.** Field names and required parameters come from the tag detail, not from memory. The examples above match the catalog at the time of writing.
2. **Names are matched against the configured options.** If a status, priority or option name does not resolve, the error response lists `validOptions`. Retry once with one of those values verbatim, then surface the error.
3. **Use identifiers in paths.** Pass the workspace identifier, not its display name. An API key is checked against its bound workspace before any name lookup, so a name in that slot fails with 403.
4. **Confirm destructive calls.** Ask the user before `DELETE` on tasks, pages, requests or bugs.
5. **Send `Content-Type: application/json`** on every write.

## Troubleshooting

- `401`: missing or invalid `X-API-Key`.
- `403`: wrong workspace for this key, or the key lacks the scope for this resource.
- `404` on a path that the catalog lists: you probably concatenated `baseUrl` and `path`. Use `https://dutify.ai` + `path`.

## References

- API catalog (tag list): https://dutify.ai/mp/api/v1/api-catalog
- All endpoints with method, path and summary: https://dutify.ai/mp/api/v1/api-catalog/detailed
- Remote MCP server, if your client prefers MCP tools over raw HTTP: `https://mcp.dutify.ai` (same API key, `X-API-Key` header)
