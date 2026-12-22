#!/bin/bash

# Governance Audit: Log session end with summary statistics

set -euo pipefail

if [[ "${SKIP_GOVERNANCE_AUDIT:-}" == "true" ]]; then
  exit 0
fi

INPUT=$(cat)

mkdir -p logs/copilot/governance

TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
LOG_FILE="logs/copilot/governance/audit.log"

# Count events from this session: everything since the last session_start record. Records are parsed
# as JSON and only their event field is compared, so text elsewhere in a record (a cwd such as
# /work/threat_detected) is never counted as a threat. Lines that are not JSON are skipped.
TOTAL=0
THREATS=0
if [[ -f "$LOG_FILE" ]]; then
  COUNTS=$(jq -Rrn '
    [inputs | fromjson? | objects] as $all
    | ([$all[] | select(.event == "session_start") | .timestamp] | last) as $start
    | [$all[] | select($start == null or ((.timestamp // "") >= $start))] as $session
    | "\($session | length) \([$session[] | select(.event == "threat_detected")] | length)"
  ' "$LOG_FILE" 2>/dev/null || true)
  read -r TOTAL THREATS <<< "$COUNTS" || true
fi
# A read error (an unreadable log, a rotation in progress) must not stop the session_end record.
[[ "$TOTAL" =~ ^[0-9]+$ ]] || TOTAL=0
[[ "$THREATS" =~ ^[0-9]+$ ]] || THREATS=0

jq -cn \
  --arg timestamp "$TIMESTAMP" \
  --argjson total "$TOTAL" \
  --argjson threats "$THREATS" \
  '{"timestamp":$timestamp,"event":"session_end","total_events":$total,"threats_detected":$threats}' \
  >> "$LOG_FILE"

if [[ "$THREATS" -gt 0 ]]; then
  echo "⚠️ Session ended: $THREATS threat(s) detected in $TOTAL events"
else
  echo "✅ Session ended: $TOTAL events, no threats"
fi

exit 0
