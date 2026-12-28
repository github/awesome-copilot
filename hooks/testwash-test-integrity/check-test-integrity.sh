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
    git diff --no-index --text --no-textconv --no-ext-diff -- /dev/null "$file" || true
  done < <(git ls-files --others --exclude-standard -z)
}

run_scan() {
  local label="$1"
  local patch="$2"
  if [[ -z "$patch" ]]; then
    return 0
  fi
  if ! printf '%s' "$patch" | testwash "${ARGS[@]}" >&2; then
    echo "testwash hook ($label): findings detected above (advisory at sessionEnd; run testwash in CI or preToolUse to block)." >&2
  fi
}

case "$SCOPE" in
  staged)
    PATCH="$(git diff --cached --text --no-textconv --no-ext-diff)"
    run_scan "staged" "$PATCH"
    ;;
  diff)
    BASELINE=""
    if [[ -n "$BASE_REF" ]]; then
      if ! git rev-parse --verify "$BASE_REF" >/dev/null 2>&1; then
        echo "testwash hook: TESTWASH_BASE='$BASE_REF' could not be resolved; aborting audit." >&2
        exit 2
      fi
      if git rev-parse --verify HEAD >/dev/null 2>&1; then
        if ! BASELINE="$(git merge-base "$BASE_REF" HEAD)"; then
          echo "testwash hook: could not compute merge-base between '$BASE_REF' and HEAD; aborting audit." >&2
          exit 2
        fi
      else
        BASELINE="$EMPTY_TREE"
      fi
    elif git rev-parse --verify HEAD >/dev/null 2>&1; then
      BASELINE="HEAD"
    else
      BASELINE="$EMPTY_TREE"
    fi

    # Scan index vs baseline separately so unstaged reversals cannot hide staged changes.
    STAGED_PATCH="$(git diff --cached --text --no-textconv --no-ext-diff "$BASELINE")"
    run_scan "staged-vs-base" "$STAGED_PATCH"

    PATCH="$(git diff --text --no-textconv --no-ext-diff "$BASELINE")"
    UNTRACKED="$(collect_untracked_diff)"
    if [[ -n "$UNTRACKED" ]]; then
      PATCH="${PATCH}"$'\n'"${UNTRACKED}"
    fi
    run_scan "worktree-vs-base" "$PATCH"
    ;;
  *)
    echo "testwash hook: invalid TESTWASH_SCOPE='$SCOPE' (expected 'diff' or 'staged')" >&2
    exit 2
    ;;
esac
