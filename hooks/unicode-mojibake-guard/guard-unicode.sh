#!/bin/bash

# Unicode & Mojibake Guard Hook for GitHub Copilot coding agent
# Blocks literal \uXXXX escape leaks, U+FFFD, UTF-8/CP1252 mojibake, and
# Trojan Source BiDi override controls in newly written tool payloads.
#
# Environment variables:
#   UNICODE_GUARD_MODE - "block" (exit 2 on findings, default) or "warn" (exit 0)
#   SKIP_UNICODE_GUARD - "true" to disable the check temporarily

set -euo pipefail

if [[ "${SKIP_UNICODE_GUARD:-}" == "true" ]]; then
  exit 0
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "unicode-mojibake-guard: python3 not found; skipping check" >&2
  exit 0
fi

exec python3 "${SCRIPT_DIR}/check-unicode.py"
