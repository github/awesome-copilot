#!/usr/bin/env bash
set -euo pipefail

# Allow users to temporarily opt out via environment variable.
if [[ "${SKIP_TESTWASH_CHECK:-false}" == "true" ]]; then
  exit 0
fi

if ! command -v testwash >/dev/null 2>&1; then
  echo "testwash hook: 'testwash' binary not found on PATH; skipping check." >&2
  echo "Install: brew install Echolonius/tap/testwash  OR  cargo binstall testwash" >&2
  exit 0
fi

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  exit 0
fi

SCOPE="${TESTWASH_SCOPE:-diff}"
FAIL_ON="${TESTWASH_FAIL_ON:-error}"

ARGS=(--format hook --hook-target copilot --fail-on "$FAIL_ON")
if [[ -n "${TESTWASH_PROFILE:-}" ]]; then
  ARGS+=(--profile "$TESTWASH_PROFILE")
fi

case "$SCOPE" in
  staged)
    exec testwash --staged "${ARGS[@]}"
    ;;
  diff)
    if git rev-parse --verify HEAD >/dev/null 2>&1; then
      git diff HEAD | testwash "${ARGS[@]}"
    else
      git diff | testwash "${ARGS[@]}"
    fi
    ;;
  *)
    echo "testwash hook: invalid TESTWASH_SCOPE='$SCOPE' (expected 'diff' or 'staged')" >&2
    exit 2
    ;;
esac
