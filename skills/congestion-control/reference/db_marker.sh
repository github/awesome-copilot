#!/bin/sh
# db_marker.sh — 基盤枯渇マーカー（S6）を置く最小ヘルパー（参照実装）。
#
# 使い方： db_marker.sh <記録元> [メモ]
#   応答生成の失敗・基盤のタイムアウトを「実際に観測した」時だけ、その場で
#   1回だけ実行する。推測で置かない。再試行のたびに置くと escalate 判定
#   （30分に3回）が歪むため、ループの中で連打しないこと。
# 形式： 状態フォルダの DB_EXHAUSTION_MARKER へ「ISO時刻 記録元 メモ」を
#   1行追記する。24時間より古い行は実行時に掃除する（ファイルは小さいまま）。
# 置き場： 環境変数 MARKER_DB_PATH、無ければ CONGESTION_STATE_DIR、
#   無ければ $XDG_STATE_HOME/congestion-control（未設定時は ~/.local/state/congestion-control）配下の DB_EXHAUSTION_MARKER。
# 時刻： 環境変数 CONGESTION_TZ があればそのタイムゾーン、無ければローカル。
set -eu
_default_state_dir() {
  case "${XDG_STATE_HOME:-}" in
    /*) printf '%s\n' "${XDG_STATE_HOME%/}/congestion-control"; return ;;
  esac
  _home="${HOME:-}"
  if [ -z "$_home" ] && command -v getent >/dev/null 2>&1; then
    _home="$(getent passwd "$(id -u)" 2>/dev/null | cut -d: -f6 || true)"
  fi
  if [ -n "$_home" ]; then
    printf '%s\n' "${_home%/}/.local/state/congestion-control"
  else
    printf '%s\n' "$(dirname "$0")/congestion-state"
  fi
}
STATE_DIR="${CONGESTION_STATE_DIR:-$(_default_state_dir)}"
MARKER="${MARKER_DB_PATH:-$STATE_DIR/DB_EXHAUSTION_MARKER}"
mkdir -p "$(dirname "$MARKER")"
# 時刻印と掃除の切り目は、同じタイムゾーンで作る（片方だけホストの
# 地方時で作ると、行頭の文字列比較で切り目が数時間ずれる）
tzdate() { if [ -n "${CONGESTION_TZ:-}" ]; then TZ="$CONGESTION_TZ" date "$@"; else date "$@"; fi; }
TS=$(tzdate --iso-8601=seconds)
SRC="${1:-unknown}"
MEMO="${2:-}"
# 24時間より古い行の掃除（行頭の ISO 日付で粗く切る。厳密な窓判定は見張り側）
CUTOFF=$(tzdate -d '24 hours ago' +%Y-%m-%dT%H:%M:%S 2>/dev/null || tzdate -v-24H +%Y-%m-%dT%H:%M:%S)
LOCK="$MARKER.lock"
TMP="$MARKER.tmp.$$"
trap 'rm -f "$TMP"' EXIT
update_marker() {
  printf '%s %s %s\n' "$TS" "$SRC" "$MEMO" >> "$MARKER"
  awk -v c="$CUTOFF" '$1 >= c' "$MARKER" > "$TMP" && mv "$TMP" "$MARKER"
}
# ロックファイルは所有者だけが読み書きできる形（0600）で作り、既存の
# ものも締める（他の利用者がロックを握り続けて追記を止める経路を塞ぐ）。
# 締められない時はロック無しで追記する（flock が無い時と同じ扱い）。
if command -v flock >/dev/null 2>&1 \
   && ( umask 077; : >> "$LOCK" ) 2>/dev/null \
   && chmod 600 "$LOCK" 2>/dev/null; then
  (
    flock -x 9
    update_marker
  ) 9>"$LOCK"
else
  update_marker
fi
