#!/bin/sh
# surge_hold.sh — 取り消しの即時化フラグ（SURGE_HOLD）の作成・解除（参照実装）。
#
# 使い方：
#   surge_hold.sh on  "理由"                フラグを置く（自動解除の対象）
#   surge_hold.sh on-manual "<ISO時刻>" "理由"
#                                           手動ホールドとして置く。その時刻
#                                           （設置から最長で打ち切り。最長は
#                                           GATE_MANUAL_HOLD_MAX_SEC、既定
#                                           2時間）まで自動解除されず、非核
#                                           は全て止まる
#   surge_hold.sh off                       フラグを消す（手作業の解除）
#   surge_hold.sh status                    有無と中身を表示
# 形式： 1行目に置いた時刻、2行目以降に理由。手動ホールドは理由の中に
#   「release: manual until <ISO時刻>」の行を含める（ゲートがこの印を
#   読んで手動扱いにする）。効力はこのファイルが持ち、チャット等の
#   送信は通知に回す（送信自体が混雑で届かないことがあるため）。
# 解除の原則： 通常の（自動解除の対象の）フラグは、見張りが各回で
#   ゲートの autolift を呼び、再開判定の通過で自動で解除する。off は
#   手作業で即時に消したい場合の非常用であり、再開の可否はゲートの
#   resumecheck で判定してから使うこと。
# 置き場： 環境変数 GATE_SURGE_HOLD、無ければ CONGESTION_STATE_DIR、
#   無ければ $XDG_STATE_HOME/congestion-control（未設定時は ~/.local/state/congestion-control）配下の SURGE_HOLD。
# 時刻： 1行目の時刻は CONGESTION_TZ（無ければローカル）で書く記録用である。
#   ゲートの判定は、ファイルの更新時刻（手動ホールドでは初回観測時刻）で
#   行う。on-manual の時刻に時差を付けない時は、ゲートが CONGESTION_TZ の
#   時刻として読む。
set -eu
# 時刻印は CONGESTION_TZ があればそのタイムゾーン、無ければローカルで書く
# （見張り・ゲート・db_marker.sh と同じ決め方）
tzdate() { if [ -n "${CONGESTION_TZ:-}" ]; then TZ="$CONGESTION_TZ" date "$@"; else date "$@"; fi; }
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
FLAG="${GATE_SURGE_HOLD:-$STATE_DIR/SURGE_HOLD}"
case "${1:-status}" in
  on)
    # 既存の手動ホールドを、自動解除の対象へ無警告で格下げしない。手動
    # ホールドを置き換えたい時は、先に off で消してから置くこと。
    if [ -f "$FLAG" ] && grep -q "release: manual until" "$FLAG"; then
      echo "既存の手動ホールドがあるため置き換えない。先に off で解除すること: $FLAG" >&2; exit 1
    fi
    mkdir -p "$(dirname "$FLAG")"
    TMP="$FLAG.tmp.$$"
    trap 'rm -f "$TMP"' EXIT
    { tzdate --iso-8601=seconds; printf '%s\n' "${2:-理由の記載なし}"; } > "$TMP" && mv "$TMP" "$FLAG"
    echo "SURGE_HOLD を置いた（自動解除の対象）: $FLAG"
    ;;
  on-manual)
    mkdir -p "$(dirname "$FLAG")"
    TMP="$FLAG.tmp.$$"
    trap 'rm -f "$TMP"' EXIT
    # 既に手動ホールドがある時は、1行目（置いた時刻）を既存のままにする。
    # ゲートは本文そのものでホールドを識別して初回観測を数えるため、1行目
    # を書き直すと別のホールドとして数え直され、打ち切りが延びてしまう。
    # 打ち切りを延ばしたい時は、先に off で消してから置き直すこと。
    FIRST="$(tzdate --iso-8601=seconds)"
    if [ -f "$FLAG" ] && grep -q "release: manual until" "$FLAG"; then
      FIRST="$(head -n 1 "$FLAG")"
    fi
    { printf '%s\n' "$FIRST"; printf 'release: manual until %s\n' "${2:?手動ホールドの終了時刻（ISO）が必要}"; printf '%s\n' "${3:-理由の記載なし}"; } > "$TMP" && mv "$TMP" "$FLAG"
    echo "SURGE_HOLD を手動ホールドとして置いた（最長は GATE_MANUAL_HOLD_MAX_SEC・既定2時間で打ち切り）: $FLAG"
    ;;
  off)
    rm -f "$FLAG"
    echo "SURGE_HOLD を解除した（再開の可否は concurrency_gate.py resumecheck で判定すること）"
    ;;
  status)
    if [ -f "$FLAG" ]; then echo "あり:"; cat "$FLAG"; else echo "なし"; fi
    ;;
  *)
    echo "usage: $0 {on \"理由\"|on-manual \"<ISO時刻>\" \"理由\"|off|status}" >&2; exit 2
    ;;
esac
