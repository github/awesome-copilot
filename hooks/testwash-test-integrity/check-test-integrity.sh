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
BASE_REF="${TESTWASH_BASE:-}"
EMPTY_TREE="4b825dc642cb6eb9a060e54bf8d69288fbee4904"

# Advisory text report printed to stderr (sessionEnd ignores stdout).
ARGS=(--format text --fail-on "$FAIL_ON")
if [[ -n "${TESTWASH_PROFILE:-}" ]]; then
  ARGS+=(--profile "$TESTWASH_PROFILE")
fi

collect_untracked_diff() {
  while IFS= read -r -d '' file; do
    git diff --no-index --text -- /dev/null "$file" || true
  done < <(git ls-files --others --exclude-standard -z)
}

run_scan() {
  local patch="$1"
  if [[ -z "$patch" ]]; then
    exit 0
  fi
  if ! printf '%s' "$patch" | testwash "${ARGS[@]}" >&2; then
    echo "testwash hook: findings detected above (advisory at sessionEnd; run testwash in CI or preToolUse to block)." >&2
  fi
}

case "$SCOPE" in
  staged)
    PATCH="$(git diff --cached --text)"
    run_scan "$PATCH"
    ;;
  diff)
    if [[ -n "$BASE_REF" ]] && git rev-parse --verify "$BASE_REF" >/dev/null 2>&1; then
      # Includes committed changes since BASE_REF plus uncommitted tracked edits.
      PATCH="$(git diff --text "$BASE_REF")"
    elif git rev-parse --verify HEAD >/dev/null 2>&1; then
      PATCH="$(git diff --text HEAD)"
    else
      # Unborn HEAD: diff against the empty tree so staged and unstaged files are scanned.
      PATCH="$(git diff --text "$EMPTY_TREE")"
    fi
    UNTRACKED="$(collect_untracked_diff)"
    if [[ -n "$UNTRACKED" ]]; then
      PATCH="${PATCH}"$'\n'"${UNTRACKED}"
    fi
    run_scan "$PATCH"
    ;;
  *)
    echo "testwash hook: invalid TESTWASH_SCOPE='$SCOPE' (expected 'diff' or 'staged')" >&2
    exit 2
    ;;
esac
