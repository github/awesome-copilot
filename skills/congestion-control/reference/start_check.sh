#!/usr/bin/env bash
# start_check.sh — 重い定期ジョブの「開始時チェック」（参照実装）。
#
# 位置付け：
#   スケジューラ（cron 等）が直接起動するジョブは、並行実行の集約点（ワーカー
#   起動のラッパー）を通らないため、同時実行ゲート（concurrency_gate.py）の
#   対象外である。本台本は、そうしたジョブの冒頭で混雑の段階と停止フラグを
#   確かめ、「この回を始めてよいか」だけを判定する。スロットは取らず、
#   プロセスを止めることもしない。見送った回は、その回を静かに飛ばすだけで、
#   次の定期の回で改めて判定する（溜めて一斉に再投入しない）。
#
# 判定（先に当たったものが理由になる）：
#   1. 停止スイッチ（GLOBAL_STOP）がある → 見送り
#      停止スイッチ・停止フラグの有無を確かめられない時も見送る（fail-closed）
#      停止フラグ（SURGE_HOLD）がある → 原則として見送り。ただし区分
#      （START_CHECK_TIER）が渡された時は、同時実行ゲートの通し分けと
#      同じ扱いにする：手動ホールド（release: manual until …）が有効な
#      間は見送り、--heavy が付いた重いジョブも自動ホールドの素通し
#      対象外（ゲートの --load-class heavy と同じ）として見送る。
#      それ以外の自動ホールドでは第1区分と、締め（START_CHECK_DEADLINE）
#      まで2時間以内の第2区分だけを通す（この後の level 判定には従う）。
#      区分が無ければ見送り。
#   2. ブリーフが無い・読めない・level が無い・level が 0〜3 の外・
#      必須のホスト計測が欠けている・updated_at が無い・未来・鮮度切れ
#      → 見送り（fail-closed。見張りが止まった時に古い level を信じない）
#   3. level が開始を許す最大（既定1、--heavy の時は0）を超える → 見送り
#   3b. --heavy の時は、ブリーフの load1（signals.s0_load1）が上限
#       （既定はコア数×2）以上でも見送る。load1 が無い・読めない時も
#       見送る（fail-closed）。害は level 1 の窓でも起きるため、重い
#       ジョブは「静かな時だけ始める」側に倒す。
#   4. START_CHECK_GATE が指定されていれば concurrency_gate.py check を呼び（START_CHECK_TIER があれば --tier と --deadline を、--heavy があれば --load-class heavy も渡す）、
#      その結果（0=許可／3=拒否）に従う。ゲート自体の異常（0・3以外）は
#      START_CHECK_GATE_ERROR（既定 skip＝見送り）に従う。
#   5. ここまで通れば開始してよい。
#
# 終了コード（concurrency_gate.py の check と同じ約束）：
#   0 = 開始してよい（何も出力しない）
#   3 = この回は見送る（理由を標準出力へ1行出す）
#   2 = 使い方の誤り
#
# 使い方（ジョブの冒頭に置く）：
#   重いジョブ（音声合成・大量生成・バックアップ等）は --heavy を付ける：
#     bash /path/to/start_check.sh --key nightly-report --heavy || exit 0
#   シェルで書いたジョブ：
#     bash /path/to/start_check.sh --key nightly-report || exit 0
#     # 見送り（3）の時はジョブを正常終了扱いで抜ける。以降が本体。
#     # 引数の誤り（2）も同じく抜ける。区別したい時は $? で分岐する。
#   エージェントが実行するジョブ（ジョブ本文の最初の指示として書く）：
#     「最初に bash /path/to/start_check.sh --key <作業キー> を実行し、
#       終了コードが0以外なら、出力された1行だけを記録してこの回を終える。
#       本体の作業・サブエージェントの投入・重いローカル実行は一切始めない。」
#   見送りを失敗として通知しないこと（見送りは停止であって障害ではない）。
#   重いジョブ同士は、本台本とは別に、開始時刻そのものを分散させておくこと
#   （本台本は始めるかどうかを決めるだけで、走っているジョブは止めない）。
#
# 環境変数（パスは絶対パスで渡すこと）：
#   CONGESTION_STATE_DIR    状態フォルダ（既定：$XDG_STATE_HOME/congestion-control、
#                           未設定時は ~/.local/state/congestion-control）。
#                           START_CHECK_GATE を使う時は、ゲートと同じ状態フォルダを
#                           指すよう、この変数を明示して渡すこと。
#   BRIEF_DIR               ブリーフの置き場（既定：状態フォルダ）
#   START_CHECK_BRIEF       ブリーフ JSON のパス（既定：$BRIEF_DIR/congestion_brief.json）
#   GATE_SURGE_HOLD         停止フラグのパス（既定：状態フォルダの SURGE_HOLD）
#   GATE_STOP_SWITCH        停止スイッチのパス（既定：状態フォルダの GLOBAL_STOP）
#   GATE_MANUAL_HOLD_MAX_SEC 手動ホールドの打ち切り（秒。ゲートと同じ値を渡すこと。既定7200）
#   GATE_HOLD_STATE         ゲートのホールド状態ファイル（既定：状態フォルダの
#                           surge_hold_auto.json。ゲートと同じ値を渡すこと）。
#                           手動ホールドの初回観測時刻をゲートと共有する（ゲートがまだ記録していなければ、ゲートと同じロックの中で記録する）
#   START_CHECK_MAX_LEVEL   開始を許す最大の level（既定 1。--heavy の時は
#                           この値によらず 0 になる）
#   START_CHECK_HEAVY_LOAD1_MAX
#                           --heavy の時の load1 の上限（既定はコア数×2）
#   START_CHECK_STALE_SEC   ブリーフの鮮度の上限・秒
#                           （既定：GATE_STATE_STALE_SEC、無ければ 600）
#   START_CHECK_GATE        concurrency_gate.py のパス（指定した時だけ check を併用）
#   START_CHECK_GATE_ERROR  ゲート異常時の扱い：skip（既定、見送り）／allow（素通り）。
#                           allow は、導入側が事前に「ゲート異常は素通り」と決めた
#                           場合だけ使う。
#   START_CHECK_TIER        優先順位の区分（1|2|3）。ラッパー
#                           （導入側の起動ラッパー等）が、同時実行ゲートの
#                           tiercheck へ渡したのと同じ区分を渡すための
#                           任意指定。停止フラグの通し分けと、ゲートの check へ渡す区分に使う。
#   START_CHECK_DEADLINE    第2区分の締め（ISO時刻）。START_CHECK_TIER=2
#                           の時に、締めまで2時間以内かを判定する。
#   CONGESTION_TZ           時差の無い時刻（停止フラグの until・締め・ブリーフの
#                           updated_at）を読むタイムゾーンと、見送りログ（skip）の
#                           時刻印を書き出すタイムゾーン（IANA 名。既定は
#                           ホストのローカル時刻。ゲート・見張りと同じ値を渡すこと）
#   START_CHECK_PYTHON      Python の実行ファイル（既定 python3）
#
# 前提：Python 3.11 以上（末尾 Z の ISO 時刻を読める版。同時実行ゲートと
# 同じ前提。ブリーフの JSON と時刻の読み取りに使う。標準ライブラリのみ）。
# 注意：ブリーフの level・updated_at が無い・読めない場合は見送る（ゲートの状態ファイルの扱いと同じ fail-closed）。
set -u

usage() { echo "usage: $0 [--key <作業キー>] [--heavy]" >&2; exit 2; }

KEY="job"
HEAVY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --key) [ $# -ge 2 ] || usage; KEY="$2"; shift 2 ;;
    --heavy) HEAVY=1; shift ;;
    -h|--help) sed -n '2,/^set -u/p' "$0" | sed '$d'; exit 0 ;;
    *) usage ;;
  esac
done
[ -n "$KEY" ] || usage

HERE="$(cd "$(dirname "$0")" && pwd)"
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
    printf '%s\n' "$HERE/congestion-state"
  fi
}
STATE_DIR="${CONGESTION_STATE_DIR:-$(_default_state_dir)}"
BRIEF="${START_CHECK_BRIEF:-${BRIEF_DIR:-$STATE_DIR}/congestion_brief.json}"
HOLD="${GATE_SURGE_HOLD:-$STATE_DIR/SURGE_HOLD}"
STOP="${GATE_STOP_SWITCH:-$STATE_DIR/GLOBAL_STOP}"
HOLD_STATE_PATH="${GATE_HOLD_STATE:-$STATE_DIR/surge_hold_auto.json}"
MAX_LEVEL="${START_CHECK_MAX_LEVEL:-1}"
# --heavy の時は level 0 だけを許す（環境変数より引数を優先する）
if [ "$HEAVY" -eq 1 ]; then MAX_LEVEL=0; fi
HEAVY_LOAD1_MAX="${START_CHECK_HEAVY_LOAD1_MAX:-}"
STALE="${START_CHECK_STALE_SEC:-${GATE_STATE_STALE_SEC:-600}}"
PY="${START_CHECK_PYTHON:-python3}"

# 時刻印は CONGESTION_TZ があればそのタイムゾーン、無ければローカルで書く
# （見張り・ゲート・surge_hold.sh・db_marker.sh と同じ決め方）。
# CONGESTION_TZ が不正な場合は標準エラーへ警告を出してホストのローカル時刻へ戻す。
EFFECTIVE_TZ="${CONGESTION_TZ:-}"
if [ -n "$EFFECTIVE_TZ" ]; then
  _tz_rc=0
  "$PY" -c 'import os, sys
from zoneinfo import ZoneInfo
name = os.environ.get("CONGESTION_TZ", "")
try:
    ZoneInfo(name)
except Exception:
    print(f"警告: CONGESTION_TZ の値 {name!r} が不正なためホストのローカル時刻を使う", file=sys.stderr)
    sys.exit(42)' >/dev/null || _tz_rc=$?
  if [ "$_tz_rc" -eq 42 ]; then
    EFFECTIVE_TZ=""
  fi
fi
tzdate() { if [ -n "$EFFECTIVE_TZ" ]; then TZ="$EFFECTIVE_TZ" date "$@"; else date "$@"; fi; }

skip() {
  # 見送りの1行。時刻・作業キー・理由だけを出す。
  echo "start_check: skip key=$KEY at=$(tzdate --iso-8601=seconds 2>/dev/null || tzdate) reason=$1"
  exit 3
}

# 経路の有無を3値で返す：0=在る／1=無い（不在を確かめた）／その他=確かめられない
# （ゲートの _stop_switch_on・read_hold と同じく、FileNotFoundError だけを
# 「無い」とする。Python を起動できない時も「確かめられない」になる）
path_state() {
  "$PY" -c 'import os, sys
try:
    os.stat(sys.argv[1])
except FileNotFoundError:
    sys.exit(1)
except OSError:
    sys.exit(2)
sys.exit(0)' "$1" 2>/dev/null
}

# 1. 停止スイッチ・停止フラグ（取り消しはローカルのフラグで先に効かせる）
path_state "$STOP"; _stop_rc=$?
case "$_stop_rc" in
  1) : ;;
  0) skip "停止スイッチ（GLOBAL_STOP）あり" ;;
  *) skip "停止スイッチ（GLOBAL_STOP）の有無を確かめられない（fail-closed）" ;;
esac
path_state "$HOLD"; _hold_rc=$?
case "$_hold_rc" in
  0|1) : ;;
  *) skip "停止フラグ（SURGE_HOLD）の有無を確かめられない（fail-closed）" ;;
esac
if [ "$_hold_rc" -eq 0 ]; then
  # 停止フラグの通し分け（区分が渡された時だけ。同時実行ゲートの
  # evaluate_gate と同じ扱いに揃える）：手動ホールド（release: manual
  # until …）が有効な間は見送り、--heavy が付いた重いジョブも自動ホールドの
  # 素通し対象外（ゲートの --load-class heavy と同じ）として見送る。
  # それ以外の自動ホールドは、第1区分と、締めまで2時間以内の第2区分だけを
  # 通す（この後の level 判定には従う）。区分が渡されなければ従来どおり
  # 見送る。判定に失敗したら見送る（fail-closed）。
  HOLD_VERDICT="$("$PY" - "$HOLD" "${START_CHECK_TIER:-}" "${START_CHECK_DEADLINE:-}" "$HEAVY" "$HOLD_STATE_PATH" 2>/dev/null <<'PYEOF'
import fcntl, hashlib, json, os, re, sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


def _tz():
    # 時差の無い時刻を読むタイムゾーン。同時実行ゲート・見張りの _tz() と
    # 同じ決め方（CONGESTION_TZ、未指定・不正ならホストのローカル時刻）。
    name = os.environ.get("CONGESTION_TZ")
    if name:
        try:
            return ZoneInfo(name)
        except Exception:
            pass
    return datetime.now().astimezone().tzinfo
path, tier, deadline, heavy = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] == "1"
hold_state = sys.argv[5]
try:
    with open(path, encoding="utf-8") as f:
        text = f.read()
except Exception:
    print("SKIP 停止フラグ（SURGE_HOLD）あり（読み取り失敗）"); sys.exit(0)
m = re.search(r"release:\s*manual\s+until\s+(\S+)", text)
if m:
    # 手動扱いの打ち切り（設置＋GATE_MANUAL_HOLD_MAX_SEC 秒、既定 7200。
    # ゲートと同じ値を渡すこと）。不正な値は既定へ戻す（ゲートは不正値で
    # 起動時に異常終了するが、開始時チェックは止める側へ倒す）。
    try:
        cap_sec = int(os.environ.get("GATE_MANUAL_HOLD_MAX_SEC", "7200"))
    except ValueError:
        cap_sec = 7200
    raw = m.group(1)
    until = None
    if re.search(r"[T ]\d{2}:\d{2}", raw):
        try:
            until = datetime.fromisoformat(raw)
            if until.tzinfo is None:
                # 時差の無い表記は、設定したタイムゾーン（CONGESTION_TZ、
                # 未指定ならホストのローカル時刻）の時刻として読む。同時
                # 実行ゲートの _parse_ts と同じ読みである。
                until = until.replace(tzinfo=_tz())
        except ValueError:
            until = None
    # until の時刻が読めない印（日付だけの値を明示的に含む）は、ゲートの
    # manual_hold_until と同じく、打ち切りまで手動として扱う。
    # 設置時刻は、ゲートの hold_installed_at と同じ記録（HOLD_STATE の
    # manual_first_seen。本文の指紋ごとの初回観測時刻）だけを使う。記録が
    # 無ければ、ゲートと同じロック（HOLD_STATE + ".lock"、0600）の中で現在
    # 時刻を初回観測として書き込み、以後はその時刻を使う（ゲートとどちらが
    # 先に観測しても、同じ1つの時刻になる）。ファイルの mtime は置き方で
    # 動くので使わない。同じ本文の書き直しでも、開始時チェックだけが動く
    # 環境でも、打ち切りは延びない。ロックが取れない・書けない時に限り、
    # 現在時刻を設置時刻とみなす（閉じる側）。
    fp = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    now_l = datetime.now(_tz())
    first_seen = None
    lock_fd = None
    try:
        os.makedirs(os.path.dirname(hold_state) or ".", exist_ok=True)
        lock_fd = os.open(hold_state + ".lock", os.O_CREAT | os.O_RDWR, 0o600)
        try:
            os.fchmod(lock_fd, 0o600)
        except OSError:
            if os.fstat(lock_fd).st_mode & 0o077:
                raise
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
    except OSError:
        if lock_fd is not None:
            os.close(lock_fd)
        lock_fd = None
    try:
        try:
            with open(hold_state, encoding="utf-8") as f:
                hs = json.load(f)
            if not isinstance(hs, dict):
                hs = None
        except FileNotFoundError:
            hs = {}
        except Exception:
            hs = None  # 読めない・壊れた状態ファイルは上書きしない
        seen = hs.get("manual_first_seen") if hs is not None else None
        if not isinstance(seen, dict):
            seen = {}
        if seen.get(fp):
            try:
                first_seen = datetime.fromisoformat(seen[fp])
                if first_seen.tzinfo is None:
                    first_seen = first_seen.replace(tzinfo=_tz())
            except ValueError:
                first_seen = None
        if first_seen is None:
            first_seen = now_l
            if hs is not None and lock_fd is not None:
                seen[fp] = now_l.isoformat(timespec="seconds")
                if len(seen) > 8:
                    for k in list(seen.keys())[:-8]:
                        del seen[k]
                hs["manual_first_seen"] = seen
                tmp = hold_state + ".tmp.%d" % os.getpid()
                try:
                    with open(tmp, "w", encoding="utf-8") as f:
                        json.dump(hs, f, ensure_ascii=False)
                    os.replace(tmp, hold_state)
                except OSError:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
    cap_at = first_seen + timedelta(seconds=cap_sec)
    eff = min(until, cap_at) if until is not None else cap_at
    if eff > datetime.now(timezone.utc):
        print("SKIP 停止フラグ（SURGE_HOLD・手動ホールド）あり"); sys.exit(0)
if heavy:
    print("SKIP 停止フラグ（SURGE_HOLD）あり（--heavy は保持中見送り）"); sys.exit(0)
if tier == "1":
    print("PASS"); sys.exit(0)
if tier == "2" and deadline:
    try:
        dl = datetime.fromisoformat(deadline)
        if dl.tzinfo is None:
            # 時差の無い表記は設定したタイムゾーンの時刻として読む（上記と同じ）
            dl = dl.replace(tzinfo=_tz())
        rem = (dl - datetime.now(timezone.utc)).total_seconds()
        if 0 < rem <= 2 * 3600:
            print("PASS"); sys.exit(0)
    except ValueError:
        pass
print("SKIP 停止フラグ（SURGE_HOLD）あり")
PYEOF
)" || HOLD_VERDICT=""
  case "$HOLD_VERDICT" in
    PASS) : ;;
    SKIP*) skip "${HOLD_VERDICT#SKIP }" ;;
    *) skip "停止フラグ（SURGE_HOLD）あり" ;;
  esac
fi

# 2〜3・3b. ブリーフの level・鮮度と、--heavy の時の load1（読めない・古い時は fail-closed）
VERDICT="$("$PY" - "$BRIEF" "$STALE" "$MAX_LEVEL" "$HEAVY" "$HEAVY_LOAD1_MAX" 2>/dev/null <<'PYEOF'
import json, os, sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


def _tz():
    # 時差の無い時刻を読むタイムゾーン。同時実行ゲート・見張りの _tz() と
    # 同じ決め方（CONGESTION_TZ、未指定・不正ならホストのローカル時刻）。
    name = os.environ.get("CONGESTION_TZ")
    if name:
        try:
            return ZoneInfo(name)
        except Exception:
            pass
    return datetime.now().astimezone().tzinfo
path, stale, max_level = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
heavy = sys.argv[4] == "1"
try:
    with open(path, encoding="utf-8") as f:
        b = json.load(f)
except Exception:
    print("SKIP ブリーフが無い・読めない"); sys.exit(0)
lv, upd = b.get("level"), b.get("updated_at")
if not isinstance(lv, int) or isinstance(lv, bool):
    print("SKIP ブリーフに level が無い"); sys.exit(0)
if lv not in (0, 1, 2, 3):
    print("SKIP ブリーフの level %d が定義の範囲（0〜3）の外" % lv); sys.exit(0)
if b.get("host_sensors_missing"):
    print("SKIP 見張りが必須のホスト計測を読めていない（%s）" % b.get("host_sensors_missing")); sys.exit(0)
try:
    t = datetime.fromisoformat(upd)
    if t.tzinfo is None:
        # 時差の無い表記は設定したタイムゾーンの時刻として読む（ゲートと同じ）
        t = t.replace(tzinfo=_tz())
    age = (datetime.now(timezone.utc) - t).total_seconds()
except Exception:
    print("SKIP ブリーフの updated_at が無い・読めない"); sys.exit(0)
if age < -60:
    print("SKIP ブリーフの updated_at が未来（%d秒先、時計の後退の疑い）" % int(-age)); sys.exit(0)
if age > stale:
    print("SKIP ブリーフが鮮度切れ（更新から%d秒、見張り停止の疑い）" % int(age)); sys.exit(0)
if lv > max_level:
    print("SKIP level %d（開始を許すのは level %d まで）" % (lv, max_level)); sys.exit(0)
if heavy:
    # 重いジョブは load1 も見る。上限は既定でコア数×2。
    lim_raw = sys.argv[5]
    if lim_raw:
        try:
            lim = float(lim_raw)
        except ValueError:
            print("SKIP load1 の上限の指定が読めない"); sys.exit(0)
    else:
        lim = float((os.cpu_count() or 4) * 2)
    sig = b.get("signals") or {}
    l1 = sig.get("s0_load1")
    if not isinstance(l1, (int, float)) or isinstance(l1, bool):
        print("SKIP ブリーフに load1 が無い（重いジョブは fail-closed）"); sys.exit(0)
    if l1 >= lim:
        print("SKIP load1 %s（重いジョブの上限 %s 以上）" % (l1, lim)); sys.exit(0)
    print("OK level %d load1 %s" % (lv, l1))
else:
    print("OK level %d" % lv)
PYEOF
)" || VERDICT=""
case "$VERDICT" in
  OK*) : ;;
  SKIP*) skip "${VERDICT#SKIP }" ;;
  *) skip "ブリーフの判定ができない（Python の実行に失敗）" ;;
esac

# 4. ゲートが使える環境では check を併用する（スロットは取らない）。
#    区分（START_CHECK_TIER）が渡されていれば、ゲートにも同じ区分と締めを
#    渡す。--heavy が付いていれば --load-class heavy も渡す（ゲート側の
#    負荷区分判定・自動ホールドでの heavy 拒否と揃えるため）。
#    区分を渡さないと、ゲート側では「区分の印が無いもの」として扱われ、
#    停止フラグの保持中は手前の通し分けで通した第1区分まで拒否される。
#    区分を渡すと、ゲート側で上位区分の待ちも見るようになる。
if [ -n "${START_CHECK_GATE:-}" ]; then
  set -- check --key "$KEY"
  if [ "$HEAVY" -eq 1 ]; then
    set -- "$@" --load-class heavy
  fi
  case "${START_CHECK_TIER:-}" in
    1|2|3)
      set -- "$@" --tier "$START_CHECK_TIER"
      if [ -n "${START_CHECK_DEADLINE:-}" ]; then
        set -- "$@" --deadline "$START_CHECK_DEADLINE"
      fi ;;
  esac
  "$PY" "$START_CHECK_GATE" "$@" >/dev/null 2>&1
  rc=$?
  case "$rc" in
    0) : ;;
    3) skip "同時実行ゲートが拒否（concurrency_gate.py check）" ;;
    *) if [ "${START_CHECK_GATE_ERROR:-skip}" = "allow" ]; then
         :  # 導入側が「ゲート異常は素通り」と事前に決めた場合だけ
       else
         skip "同時実行ゲートの異常（終了コード $rc）"
       fi ;;
  esac
fi

# 5. 開始してよい
exit 0
