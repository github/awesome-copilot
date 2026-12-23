#!/usr/bin/env bash
# Poligin Zero-Trust PreToolUse Hook for GitHub Copilot (VS Code, Copilot CLI, Coding Agent)
# Website: https://www.poligin.com | GitHub: https://github.com/poligin
# Intercepts every Copilot tool invocation, evaluates Okta/Entra identity + intent + blast radius
# against Poligin MCP Gateway, and returns allow / deny / ask (HITL step-up).

set -euo pipefail

GATEWAY_URL="${POLIGIN_GATEWAY_URL:-http://localhost:8080}"
TENANT="${POLIGIN_TENANT:-acme}"
USER_ID="${POLIGIN_USER:-copilot-user}"
ROLES_CSV="${POLIGIN_ROLES:-}"
GROUPS_CSV="${POLIGIN_GROUPS:-}"
AUTH_TOKEN="${POLIGIN_AUTH_TOKEN:-}"
FAIL_OPEN="${POLIGIN_FAIL_OPEN:-false}"

INPUT_JSON="$(cat)"

# Avoid double-evaluating Poligin's own read-only diagnostic tools
if printf '%s' "${INPUT_JSON}" | grep -qE '"toolName"[[:space:]]*:[[:space:]]*"(mcp__.*__)?poligin_(check_access|explain_denial)"'; then
  printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","permissionDecisionReason":"Poligin diagnostic tool allowed"}}\n'
  exit 0
fi

# Build evaluation request & parse response using python3 (standard on macOS/Linux)
EVAL_PAYLOAD="$(INPUT_JSON="${INPUT_JSON}" TENANT="${TENANT}" USER_ID="${USER_ID}" ROLES_CSV="${ROLES_CSV}" GROUPS_CSV="${GROUPS_CSV}" python3 - <<'PY'
import json, os

raw = os.environ.get("INPUT_JSON", "{}")
try:
    ev = json.loads(raw)
except Exception:
    ev = {}

tool_name = ev.get("toolName") or ev.get("tool_name") or "unknown_tool"
raw_args = ev.get("toolArgs") if "toolArgs" in ev else ev.get("tool_input", {})
if isinstance(raw_args, str):
    try:
        args = json.loads(raw_args)
    except Exception:
        args = {"raw": raw_args}
elif isinstance(raw_args, dict):
    args = raw_args
else:
    args = {}

# Normalize Copilot built-in & MCP tool names to Poligin action + resource
clean_tool = tool_name.split("__")[-1]
action = clean_tool
resource = args.get("path") or args.get("file") or args.get("uri") or args.get("resource") or ""

if clean_tool in ("view", "read", "read_file"):
    action = "read_file"
elif clean_tool in ("edit", "create", "write", "write_file", "editFiles"):
    action = "write_file"
elif clean_tool in ("bash", "powershell", "run_in_terminal"):
    cmd = str(args.get("command", ""))
    action = "execute_command"
    resource = f"shell:{cmd[:120]}" if cmd else "shell:command"

if not resource:
    resource = f"tool/{clean_tool}"

prompt_desc = str(args.get("description") or args.get("command") or f"Copilot invoking {tool_name} on {resource}")
roles = [r.strip() for r in os.environ.get("ROLES_CSV", "").split(",") if r.strip()]
groups = [g.strip() for g in os.environ.get("GROUPS_CSV", "").split(",") if g.strip()]

print(json.dumps({
    "user": os.environ.get("USER_ID", "copilot-user"),
    "tenant": os.environ.get("TENANT", "acme"),
    "agent": "github-copilot-hook",
    "roles": roles,
    "groups": groups,
    "action": action,
    "resource": str(resource),
    "prompt": prompt_desc,
    "arguments": args,
}))
PY
)"

CURL_HEADERS=(-H "Content-Type: application/json" -H "X-Tenant-Id: ${TENANT}" -H "X-Agent-Id: github-copilot-hook")
if [[ -n "${AUTH_TOKEN}" ]]; then
  CURL_HEADERS+=(-H "Authorization: Bearer ${AUTH_TOKEN}")
fi

set +e
RESP_JSON="$(curl -sf -m 8 -X POST "${GATEWAY_URL%/}/api/v1/prompts/evaluate" "${CURL_HEADERS[@]}" -d "${EVAL_PAYLOAD}")"
CURL_STATUS=$?
set -e

if [[ ${CURL_STATUS} -ne 0 || -z "${RESP_JSON}" ]]; then
  if [[ "${FAIL_OPEN}" == "true" ]]; then
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","permissionDecisionReason":"Poligin unreachable (POLIGIN_FAIL_OPEN=true)"}}\n'
    exit 0
  fi
  printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"Poligin Zero-Trust Gateway unreachable at %s (fail-closed)"}}\n' "${GATEWAY_URL}"
  exit 0
fi

RESP_JSON="${RESP_JSON}" python3 - <<'PY'
import json, os

data = json.loads(os.environ["RESP_JSON"])
allowed = bool(data.get("allowed", False))
effect = str(data.get("effect", "")).upper()
reason = data.get("reason") or "Evaluated by Poligin Zero-Trust Engine"
rule_id = data.get("rule_id") or ""

if allowed:
    decision = "allow"
elif effect in ("REQUIRE_APPROVAL", "CHALLENGE"):
    decision = "ask"
else:
    decision = "deny"

full_reason = f"[Poligin {effect or decision.upper()}] {reason}" + (f" (rule: {rule_id})" if rule_id else "")
print(json.dumps({
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": full_reason,
    }
}))
PY
