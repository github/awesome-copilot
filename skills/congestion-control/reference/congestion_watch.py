#!/usr/bin/env python3
# congestion_watch: 基盤混雑の兆候検知と段階判定（参照実装）。
#
# 位置付け：ホスト上で常時動く軽量な資源見張り（load とメモリを見て危険時に
# 重いプロセスを落とす役目。本パックの対象外）に相乗りするモジュールである。
# 別系統の見張りは増やさず、資源見張りの末尾から呼ばれ、同じ状態フォルダに
# 記録する。資源見張り本体が「いま現在のメモリ／負荷」を見るのに対し、
# 本モジュールは「混雑の兆候の履歴と推移」を見る：定期実行ジョブ（フック）の
# 実行ログの増分集計、常駐ブラウザのメモリ、復旧イベントの頻度から、
# 軽い兆候→強い兆候→運用者の対応が要る水準を判定する。
#
# 検出する兆候（全てローカル証跡のみ。外部実行・送信はしない）：
#   S1 復旧イベント頻度 : 復旧用ジョブの起動（wake）件数（1h／24h）
#   S2 定期実行の失敗率 : outcome が failed / wake_failed の割合（1h、最小標本50）
#   S3 起動失敗率       : ワーカー起動が基盤側で拒否された（admission_failed）
#                          割合（30分、最小標本30）。応答生成や DB 読みの失敗は
#                          ローカルに直接の証跡が残らない環境では、その最も近い
#                          代替としてこの信号を主信号にする。
#   S4 常駐ブラウザ肥大 : ブラウザプロセスの RSS 合計（ps）と MemAvailable の併読
#   S5 (参考)           : 資源見張り自身の invocation duration の平均。
#                          段階は上げず、材料へ参考として併記するだけ。
#   S0 load average     : /proc/loadavg の load5。
#                          light = コア数×2、strong = コア数×3 が2回連続、
#                          escalate = コア数×4 が10分持続。
#   S6 基盤枯渇マーカー : 応答生成の失敗・基盤のタイムアウトを実際に観測した
#                          側が置くマーカーファイル（状態フォルダの
#                          DB_EXHAUSTION_MARKER。置く側の最小ヘルパーは
#                          reference/db_marker.sh）。直近15分に1回でもあれば
#                          strong、30分に3回以上で escalate。マーカーは観測の
#                          記録であり、24時間より古い行は数えない。
#   加えて、資源見張り側の「load 単独フラグ」（メモリ条件と AND にならず
#   load だけで立つフラグ）が立っていれば strong として扱う。
# 定期ジョブ（cron）の実行成否そのものはローカルに残らない環境がありうる。
# その場合 S2 はフック側の失敗率であり、ジョブ側は状態ファイルの更新時刻等の
# 間接証跡しかないことを、導入側は前提として明記しておくこと。
#
# 段階と応答：
#   level 0 (normal)  : 何もしない（記録のみ）
#   ブリーフ（配分見直しの会議体への材料ファイル congestion_brief.{json,md}）は
#   段階にかかわらず毎回の判定で書き直し、updated_at を常に新しく保つ
#   （段階が変わらない間に updated_at が古くなると、読み手の鮮度警告が
#   誤警報になるため）。
#   level 1 (light)   : ブリーフに段階と推奨応答を明記する
#   level 2 (strong)  : 加えて CONGESTION_ACTIVE フラグを立て、推奨応答
#                       （一時停止候補・分散候補・並行波の抑制）を明記する。
#                       ジョブの停止・時刻変更はエージェント／運用者側の操作
#                       であり、台本からは実行しない。本モジュールは
#                       「判定・記録・申し送り」までを行う。
#   level 3 (escalate): 運用者の対応が要る水準。CONGESTION_ACTIVE に加えて
#                       CONGESTION_ESCALATE フラグを立て、ブリーフの先頭に
#                       その旨を明記する。個別の escalate 条件に加え、strong
#                       （level 2）が strong_persist_escalate_sec（既定7200秒
#                       ＝2時間）続いた場合も level 3 へ上げる（持続 escalate。
#                       OOM kill の新規発生が light 以上と重なった場合も同様）。
#                       運用者への通知経路は導入側の環境に合わせて接続する
#                       （本参照実装自身は送信しない）。
# 復旧（段階降格の実装仕様）：現在段階を下回る生の判定が連続した回数で降格する。
#   ただし level 3 のとき raw >= 2（強い条件が継続中。持続 escalate 中を含む）なら
#   降格の数えを進めず連続回数を 0 へ戻し、level 3 を維持する。level 2 または
#   level 3 からの降格は raw <= 1（強い条件の消滅）が3回連続した時に限り、その
#   3回目の生の判定に応じて level 1（raw >= 1 のとき）または level 0（raw == 0
#   のとき）へ直接降格する（level 3 からも level 2 を経由せず 1 または 0 へ
#   落ちる）。level が 2 未満（level 1 または 0）へ降格すると、set_flag により
#   CONGESTION_ESCALATE だけでなく CONGESTION_ACTIVE も消え、非核の上限も 0 から
#   N0//2（最低1。level 0 なら N0）へ開く。あわせて開始時チェック（start_check.sh）
#   でも、level 1 への降格で --heavy 以外の定期ジョブの開始が再び許される（level 0
#   なら --heavy も負荷上限未満で開始可）。停止フラグ SURGE_HOLD が残っている間は
#   その保持規則が自動解除まで継続するが、SURGE_HOLD が置かれていない場合は降格直後
#   からその段階の既定上限で新規投入が通る。なお、ゲート自身は acquire/check で
#   resumecheck を参照しないため、待機中の仕事の再開を復旧条件の通過まで待つ規律は
#   呼び出し側が担う。level 1 のとき、raw == 0（軽い条件の
#   消滅）が2回連続すると level 0 へ降格し、ブリーフに復旧を記録する。一時停止した
#   ジョブの再有効化はブリーフの復帰手順に従ってエージェント／運用者側が行う
#   （台本は触らない）。
#
# 停止フラグ（SURGE_HOLD）の自動設置と自動解除：
#   level 2 以上が2標本（見張りの周期が約3分なら約6分）続いたら、見張りが
#   SURGE_HOLD を自動で置く。既に置かれているもの（手作業で置いたものを
#   含む）には触らない。解除は手で消す運用ではなく、各回でゲートの
#   autolift を呼び、再開判定（resumecheck --ignore-hold）の通過で自動で
#   行う（通過したらゲート側が改名と記録を行う）。手動ホールド
#   （release: manual until 付き）はゲート側で解除しない。自動解除が
#   起きた回は、通知の標しファイル（surge_hold_lift_notice.jsonl）へ
#   1行残し、ブリーフへ last_auto_lift として載せる。台本から読み手の
#   場（配分見直しの会議体等）へ直接送る経路は持たないため、標しと
#   ブリーフを材料として残し、中継は読み手側の巡回が担う形を前提とする。
#   導入先の実地では「自動設置→自動解除」の一連を3回観測した（BACKTEST.md
#   1-3 と第3節の測れた範囲）。再設置の窓の倍増と、手動ホールドとの併存時
#   の挙動は、まだ観測していない（同第3節の測れなかった範囲）。
#
# 使い方：
#   python3 congestion_watch.py            通常実行（資源見張りの末尾から）
#   python3 congestion_watch.py --snapshot 現在の信号値だけを表示（状態を書かない）
#   python3 congestion_watch.py --replay ISO8601
#       指定時刻を「現在」として過去のログだけで遡及判定する（検証用。
#       S4・S0・S6 は履歴が無いため unknown として判定から外す。
#       状態・材料は書かない）
#
# 環境変数（導入先に合わせて設定する。一覧は reference/impl-linux-python.md の「環境変数一覧」表が正）：
#   CONGESTION_STATE_DIR  状態・記録・フラグの置き場
#                         （既定はリポジトリ外の $XDG_STATE_HOME/congestion-control、
#                         未設定時は ~/.local/state/congestion-control。絶対パス推奨）
#   HOOK_LOG_DIR          定期実行ジョブの実行ログ（JSONL）の置き場
#   BRIEF_DIR             ブリーフの出力先（既定は状態フォルダ）
#   RECOVERY_HOOK_ID      S1 で数える復旧用ジョブの ID
#   SAMPLER_HOOK_ID       S5 で見る資源見張り自身の ID
#   BROWSER_PROC          S4 で数えるブラウザのプロセス名（部分一致。既定 chrome）
#   CONGESTION_TZ         時刻の基準（IANA名。既定はホストのローカル時刻）
#   WATCH_DRY_RUN         1 でドライラン（状態・ブリーフを書かない）
#   GATE_CAP_L0           level 0 の上限 N0（ゲートと共通。未指定ならコア数）
#   GATE_STATE_STALE_SEC  前回実行からの間隔がこれ（秒）を超えたら持続
#                         条件を数え直す基準（ゲートの鮮度上限と共通、既定600秒）。
#                         制約：実行周期は本値未満とすること（超えると毎回 gap_reset で持続・降格が
#                         蓄積せず level 2/3 固定・温まり継続。周期短縮か本値拡大〔休止またぎ緩む〕で対処）
#   MARKER_DB_PATH        S6 マーカーの置き場（既定は状態フォルダ）
#   GATE_SURGE_HOLD       停止フラグの置き場（既定は状態フォルダの SURGE_HOLD。
#                         ゲート・開始時チェック・surge_hold.sh と同じ値を渡すこと）
#   CONGESTION_GATE_SCRIPT 自動解除で呼ぶゲート台本の経路（既定はこの
#                         台本と同じフォルダの concurrency_gate.py）
#   CONGESTION_LIFT_NOTICE 自動解除の通知の標しファイル（既定は状態
#                         フォルダの surge_hold_lift_notice.jsonl）
#
# 状態：状態フォルダの congestion_state.json
#   実行ログのバイトオフセットと、10分バケット集計（直近25時間）を保持する。
#   初回実行時はオフセットを現在位置に初期化し、集計はそこから温まる
#   （過去分の遡及集計はしない。warming_up 表示は短期集計窓の1時間〔3600秒〕で
#   外れるが、S1 の24時間窓が完全に埋まるには24時間を要する）。
# 記録：状態フォルダの congestion.log（JSONL、1実行1行）

import argparse
import contextlib
import fcntl
import glob
import hashlib
import json
import math
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo


def _tz():
    name = os.environ.get("CONGESTION_TZ")
    if name:
        try:
            return ZoneInfo(name)
        except Exception:
            print(f"警告: CONGESTION_TZ の値 {name!r} が不正なためホストのローカル時刻を使う",
                  file=sys.stderr)
    return datetime.now().astimezone().tzinfo


JST = _tz()  # 変数名は互換のため残すが、実体は導入先のタイムゾーン
def _default_state_dir():
    """既定の状態フォルダ（リポジトリ外）。
    $XDG_STATE_HOME（絶対パス時）または ~/.local/state 配下の congestion-control を使う。"""
    xdg = os.environ.get("XDG_STATE_HOME", "")
    if xdg and os.path.isabs(xdg):
        return os.path.join(xdg, "congestion-control")
    home = os.path.expanduser("~")
    if home and home != "~":
        return os.path.join(home, ".local", "state", "congestion-control")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "congestion-state")


HOME = os.path.expanduser("~")
LOG_DIR = os.environ.get("HOOK_LOG_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "hook-logs"))
STATE_DIR = os.environ.get("CONGESTION_STATE_DIR") or _default_state_dir()
STATE_FILE = os.path.join(STATE_DIR, "congestion_state.json")
LOG_FILE = os.path.join(STATE_DIR, "congestion.log")
BRIEF_DIR = os.environ.get("BRIEF_DIR", STATE_DIR)
BRIEF_JSON = os.path.join(BRIEF_DIR, "congestion_brief.json")
BRIEF_MD = os.path.join(BRIEF_DIR, "congestion_brief.md")
FLAG_ACTIVE = os.path.join(STATE_DIR, "CONGESTION_ACTIVE")
FLAG_ESCALATE = os.path.join(STATE_DIR, "CONGESTION_ESCALATE")
FLAG_LOAD_HIGH = os.path.join(STATE_DIR, "LOAD_HIGH_ACTIVE")
MARKER_DB = os.environ.get("MARKER_DB_PATH", os.path.join(STATE_DIR, "DB_EXHAUSTION_MARKER"))
SURGE_HOLD = os.environ.get("GATE_SURGE_HOLD", os.path.join(STATE_DIR, "SURGE_HOLD"))  # ゲート・開始時チェック・surge_hold.sh と同じ置き場
GATE_SCRIPT = os.environ.get(
    "CONGESTION_GATE_SCRIPT",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "concurrency_gate.py"))
# 自動解除の通知の標し。自動解除が起きた回に1行ずつ追記する。台本から
# 読み手の場へ直接送る経路は持たないため、標しファイルとブリーフ
# （last_auto_lift）を材料として残し、中継は読み手側の巡回が担う。
LIFT_NOTICE = os.environ.get(
    "CONGESTION_LIFT_NOTICE",
    os.path.join(STATE_DIR, "surge_hold_lift_notice.jsonl"))
CORES = max(1, os.cpu_count() or 4)


def _cap_l0():
    """level 0 の上限 N0（ゲートと共通。環境変数 GATE_CAP_L0、未指定ならコア数）。"""
    raw = os.environ.get("GATE_CAP_L0", "")
    try:
        n = int(raw or 0)
    except ValueError:
        print(f"警告: GATE_CAP_L0 の値 {raw!r} が読めないためコア数を使う",
              file=sys.stderr)
        n = 0
    if raw and n <= 0:
        print(f"警告: GATE_CAP_L0 の値 {raw!r} が正の整数でないためコア数を使う",
              file=sys.stderr)
    return n if n > 0 else CORES


CAP_L0 = _cap_l0()
CAPS = {0: CAP_L0, 1: max(1, CAP_L0 // 2), 2: 0, 3: 0}
# 前回実行からの間隔がこれを超えたら、持続条件を数え直す（ゲートの
# 鮮度上限と同じ値を使う）
GAP_RESET_SEC = int(os.environ.get("GATE_STATE_STALE_SEC", "600"))
RECOVERY_HOOK_ID = os.environ.get("RECOVERY_HOOK_ID", "recovery-hook")
SAMPLER_HOOK_ID = os.environ.get("SAMPLER_HOOK_ID", "resource-sampler")

BUCKET_SEC = 600           # 10分バケット
KEEP_BUCKETS = 150         # 25時間分
INGEST_READ_BYTES = 1 << 20        # 取り込みで一度に読む塊（1 MiB）
INGEST_MAX_RECORD_BYTES = 1 << 20  # 改行の来ない部分をこれ以上は持たない。超えた行は数えずに捨てる

# ---- 閾値（いずれも調整可能な既定値。較正の考え方は reference/howto/early-detection-and-levels.md） ----
TH = {
    # S1 復旧 wake（既定値は調整可能。較正の考え方は reference/howto/early-detection-and-levels.md の「閾値の較正」）
    "s1_light_24h": 25,    # 24h に25回以上（平常日の実測上限を上回る水準に置く）
    "s1_light_1h": 2,      # 1h に2回以上
    "s1_strong_1h": 3,     # 1h に3回以上
    "s1_strong_24h": 35,   # 24h に35回以上
    "s1_escalate_1h": 5,   # 1h に5回以上は基盤そのものの異常とみなす
    # S2 フック失敗率（1h。平常日の実測分布の上限を十分に上回る水準に置く）
    "s2_min_n": 50,
    "s2_light": 0.01,
    "s2_strong": 0.03,
    # S3 admission_failed 率（30分）
    "s3_min_n": 30,
    "s3_light": 0.05,
    "s3_strong": 0.15,
    "s3_escalate": 0.30,
    # S4 ブラウザ RSS 合計（MB）。物理メモリ比（light 70%／strong 90%）で
    # 算出する。MemTotal が取れない時は S4 を判定から外し、固定の量では
    # 判定しない
    "s4_light_frac": 0.70,
    "s4_strong_frac": 0.90,
    "s4_memavail_pct": 12, # light 以上 かつ MemAvailable がこれ未満なら strong 側
    # S5 参考信号（資源見張り duration 平均、ms）
    "s5_info_ms": 3000,
    # S0 load5（コア数連動）
    "s0_light": CORES * 2,     # コア数×2
    "s0_strong": CORES * 3,    # コア数×3。2回連続で strong
    "s0_escalate": CORES * 4,  # コア数×4。10分持続で escalate
    "s0_escalate_hold_sec": 600,
    # S6 DB枯渇マーカー
    "s6_escalate_30m": 3,      # 30分に3回以上で escalate（15分に1回で strong）
    # 段階の持続条件
    "strong_persist_escalate_sec": 7200,  # strong が2時間続けば escalate
}

LEVEL_NAMES = {0: "normal", 1: "light", 2: "strong", 3: "escalate"}


def now_jst():
    return datetime.now(JST)


def bucket_key(ts_ms):
    return int(ts_ms // 1000 // BUCKET_SEC)


def empty_bucket():
    return {"n": 0, "fail": 0, "adm": 0, "rec": 0, "rg_dur_sum": 0, "rg_dur_n": 0}


def _finite_num(v):
    """JSON の値が、float として有限に扱える数かを返す。bool、有限でない
    値（1e309＝inf、NaN）と、float へ変換できない巨大な整数（math.isfinite
    が OverflowError を上げる）を退ける。"""
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:
        return False


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            st = json.load(f)
        if isinstance(st, dict) and "buckets" in st and "offsets" in st:
            return st
    except Exception:
        pass
    return {"offsets": {}, "buckets": {}, "level": 0, "level_since": None,
            "clean_streak": 0, "strong_streak_clean": 0, "prev_oom": None,
            "runs_at_level": 0, "initialized": False,
            "initialized_at": None, "updated_at": None}


@contextlib.contextmanager
def _watch_lock():
    """見張り実行（状態・ブリーフ・判定ログの読み書き）を直列化する flock。
    ロックが取れない環境ではロック無しで続ける。"""
    fd = None
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        # 所有者だけが読み書きできる形で開き、既存のものも締める（他の
        # 利用者がロックを握り続けて見張り全体を止める経路を塞ぐ）。締め
        # られず他者の権限が残る時は OSError とし、下の except で従来どおり
        # ロック無しで続ける。
        fd = os.open(os.path.join(STATE_DIR, ".watch.lock"), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            os.fchmod(fd, 0o600)
        except OSError:
            if os.fstat(fd).st_mode & 0o077:
                raise
        fcntl.flock(fd, fcntl.LOCK_EX)
    except OSError:
        if fd is not None:
            os.close(fd)
        fd = None
    try:
        yield
    finally:
        if fd is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(fd)


def _atomic_write(path, text):
    """プロセス・呼び出しごとに一意な一時ファイルへ書き、原子的に置き換える。"""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}.{uuid.uuid4().hex[:6]}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def save_state(st):
    os.makedirs(STATE_DIR, exist_ok=True)
    _atomic_write(STATE_FILE, json.dumps(st, ensure_ascii=False))


def _tail_mark(f, end):
    """end の直前（最大64バイト）の指紋。同じ inode のまま切り詰められて
    再び伸びたファイルを見分けるため、読み終えた位置の直前を記録する。"""
    start = max(0, end - 64)
    f.seek(start)
    return hashlib.sha256(f.read(end - start)).hexdigest()[:16]


def _count_records(st, chunk):
    """改行で終わる塊の各レコードをバケットへ数える。"""
    for raw in chunk.splitlines():
        try:
            rec = json.loads(raw)
        except Exception:
            continue
        if not isinstance(rec, dict):
            continue
        ms = rec.get("started_at_ms")
        # 有限でない値（1e309＝inf、NaN）と float にできない巨大な整数は
        # バケットの鍵にできない。例外で見張りの回ごと落とさず、その行だけ飛ばす。
        if not _finite_num(ms):
            continue
        bk = st["buckets"].setdefault(str(bucket_key(ms)), empty_bucket())
        bk["n"] += 1
        outcome = rec.get("outcome")
        if outcome in ("failed", "wake_failed"):
            bk["fail"] += 1
        elif outcome == "admission_failed":
            bk["adm"] += 1
        if rec.get("hook_id") == RECOVERY_HOOK_ID and outcome == "wake":
            bk["rec"] += 1
        if rec.get("hook_id") == SAMPLER_HOOK_ID:
            dur = rec.get("duration_ms")
            if _finite_num(dur):
                bk["rg_dur_sum"] += dur
                bk["rg_dur_n"] += 1


def ingest(st):
    """フックログの増分をバケットへ集計する。初回はオフセットを EOF に置く。
    オフセットはファイル名ごとに持ち、ファイルの同一性（st_dev・st_ino）と
    読み終えた位置の直前の指紋も併せて持つ。同じ名前への置き換えと、同じ
    ファイルの切り詰め後の再成長を見分けたら、先頭から読み直す。"""
    first = not st.get("initialized")
    ids = st.setdefault("file_ids", {})
    marks = st.setdefault("file_marks", {})
    paths = sorted(glob.glob(os.path.join(LOG_DIR, "*.jsonl")))
    present = {os.path.basename(p) for p in paths}
    for path in paths:
        name = os.path.basename(path)
        try:
            f = open(path, "rb")
        except OSError:
            continue
        with f:
            try:
                fst = os.fstat(f.fileno())
            except OSError:
                continue
            size = fst.st_size
            ident = [fst.st_dev, fst.st_ino]
            if first:
                st["offsets"][name] = size
                ids[name] = ident
                marks[name] = _tail_mark(f, size)
                continue
            off = int(st["offsets"].get(name, 0))
            prev = ids.get(name)
            if prev is not None and list(prev) != ident:
                off = 0  # 同じ名前に別のファイルが置かれた
            elif off > size:
                off = 0  # 切り詰められた
            elif off > 0 and name in marks and _tail_mark(f, off) != marks[name]:
                off = 0  # 切り詰められた後、元の位置以上まで再び伸びた
            ids[name] = ident
            if off == size:
                st["offsets"][name] = off
                marks[name] = _tail_mark(f, off)
                continue
            f.seek(off)
            pos = off         # 完全なレコードの直後まで進めた位置（保存するカーソル）
            pending = b""     # pos から始まる、まだ改行の来ていない部分
            skipping = False  # 上限を超えた行を、次の改行まで読み捨てている
            dropped = 0
            while True:
                buf = f.read(INGEST_READ_BYTES)
                if not buf:
                    break
                if skipping:
                    i = buf.find(b"\n")
                    if i < 0:
                        continue
                    # 捨てた行の終わり。カーソルはその直後へ進める
                    pos = f.tell() - len(buf) + i + 1
                    buf = buf[i + 1:]
                    skipping = False
                    dropped += 1
                data = pending + buf
                nl = data.rfind(b"\n")
                if nl >= 0:
                    _count_records(st, data[: nl + 1])
                    pos += nl + 1
                    pending = data[nl + 1:]
                else:
                    pending = data
                if len(pending) > INGEST_MAX_RECORD_BYTES:
                    # 1行が上限を超えた。持たずに捨て、次の改行まで読み捨てる。
                    # カーソルは完全なレコードの位置に留める。
                    pending = b""
                    skipping = True
            st["offsets"][name] = pos
            marks[name] = _tail_mark(f, pos)
            if dropped or skipping:
                print(f"警告: {name} で上限（{INGEST_MAX_RECORD_BYTES} バイト）を超える行を"
                      f"{dropped} 件捨てた"
                      + ("。末尾に改行の来ていない長すぎる行があり、改行が来た回に捨てる"
                         if skipping else ""),
                      file=sys.stderr)
    if first:
        st["initialized"] = True
        if not st.get("initialized_at"):
            st["initialized_at"] = now_jst().isoformat(timespec="seconds")
    now_bk = bucket_key(now_jst().timestamp() * 1000)
    cutoff = now_bk - KEEP_BUCKETS
    # 保持するのは保持窓の中のバケットだけ。現在より先のバケット（時計の
    # 進んだ記録・壊れたタイムスタンプ）は窓の集計に入らず溜まり続けるため
    # 消す。時計の小さなずれは許すため、現在の次のバケットまでは残す。
    for k in list(st["buckets"].keys()):
        if int(k) < cutoff or int(k) > now_bk + 1:
            del st["buckets"][k]
    # 既に存在しない古いログファイルのオフセット・同一性・指紋を掃除する（無制限蓄積の防止）
    if os.path.isdir(LOG_DIR):
        for d in (st["offsets"], ids, marks):
            for name in list(d.keys()):
                if name not in present:
                    del d[name]


def window_stats(st, end_dt, span_sec):
    """end_dt から span_sec 秒さかのぼる窓の集計を返す（現在進行中のバケットを
    含む span_sec // BUCKET_SEC 個のバケットを合算。30分窓の実カバー幅は20〜30分）。"""
    end_bk = bucket_key(end_dt.timestamp() * 1000)
    span_bk = max(1, span_sec // BUCKET_SEC)
    tot = empty_bucket()
    for i in range(span_bk):
        bk = st["buckets"].get(str(end_bk - i))
        if bk:
            for k in tot:
                tot[k] += bk.get(k, 0)
    return tot


BROWSER_PROC = os.environ.get("BROWSER_PROC", "chrome")


def browser_rss_mb():
    try:
        res = subprocess.run(["ps", "-eo", "comm,rss"], capture_output=True,
                             text=True, timeout=10)
    except Exception:
        return None
    if res.returncode != 0 or not res.stdout.strip():
        return None
    total_kb = 0
    for line in res.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) == 2 and BROWSER_PROC in parts[0]:
            try:
                total_kb += int(parts[1])
            except ValueError:
                continue
    return total_kb // 1024


def memavail_pct():
    try:
        total = avail = None
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    total = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    avail = int(line.split()[1])
        if total and avail is not None:
            return avail * 100 // total
    except Exception:
        pass
    return None


def loadavg():
    """(load1, load5, load15) を返す。取れなければ (None, None, None)。"""
    try:
        with open("/proc/loadavg") as f:
            p = f.read().split()
        return float(p[0]), float(p[1]), float(p[2])
    except Exception:
        return None, None, None


def db_marker_stats(at_dt):
    """DB_EXHAUSTION_MARKER の直近の観測回数。行形式は「ISO時刻 記録元 メモ」。
    24時間より古い行は数えない（鮮度の扱い：判定窓は 15分／30分のみ）。"""
    n15 = n30 = 0
    latest = None
    try:
        with open(MARKER_DB, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return {"n15": 0, "n30": 0, "latest": None}
    for line in lines:
        tok = line.split(None, 1)
        if not tok:
            continue
        try:
            ts = datetime.fromisoformat(tok[0])
        except ValueError:
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=JST)
        age = (at_dt - ts).total_seconds()
        if age < -60 or age > 86400:
            continue
        if age <= 900:
            n15 += 1
        if age <= 1800:
            n30 += 1
        if latest is None or ts > latest:
            latest = ts
    return {"n15": n15, "n30": n30,
            "latest": None if latest is None else latest.isoformat(timespec="seconds")}


def surge_hold_info():
    """取り消しの即時化フラグ（SURGE_HOLD。置き場は GATE_SURGE_HOLD）。中身をそのまま返す。"""
    try:
        with open(SURGE_HOLD, encoding="utf-8") as f:
            return f.read().strip()[:500]
    except OSError:
        return None


def update_level2_streak(st, level):
    """level 2 以上の連続標本数を状態へ数える（自動設置の持続条件）。"""
    streak = int(st.get("level2_streak") or 0)
    streak = streak + 1 if level >= 2 else 0
    st["level2_streak"] = streak
    return streak


def maybe_auto_surge_hold(level, streak, at_dt):
    """level 2 以上が2標本（周期が約3分なら約6分）続いたら SURGE_HOLD を
    自動で置く。ローカルのファイルであり戻せる。既に置かれているもの
    （手作業で置いたものを含む）には触らない。解除は
    maybe_auto_lift_hold（自動解除）が担う。自動で置いたら True を返す。"""
    if level < 2 or streak < 2:
        return False
    if os.path.exists(SURGE_HOLD):
        return False
    text = (f"{at_dt.isoformat(timespec='seconds')} congestion_watch が自動設置\n"
            "level 2 が2標本続いたため自動で置いた。"
            "解除は resumecheck --ignore-hold の通過で自動で行う。\n")
    parent = os.path.dirname(os.path.abspath(SURGE_HOLD))
    os.makedirs(parent, exist_ok=True)
    tmp = f"{SURGE_HOLD}.tmp.{os.getpid()}.{uuid.uuid4().hex[:6]}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        try:
            # 既存ファイル（並行作成された手動ホールド等）を絶対に上書きしない原子的作成
            os.link(tmp, SURGE_HOLD)
            return True
        except FileExistsError:
            return False
        except OSError:
            # ハードリンク不可のファイルシステム向けフォールバック（O_CREAT | O_EXCL）
            try:
                fd = os.open(SURGE_HOLD, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            except FileExistsError:
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            return True
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def maybe_auto_lift_hold(at_dt):
    """SURGE_HOLD の自動解除。ゲートの autolift を呼び、再開判定
    （resumecheck --ignore-hold）の通過で解除（改名）させる。手動
    ホールド（release: manual until 付き）はゲート側で解除しない。
    判定と記録はゲート側（判定ログ・イベントログ）が正本であり、
    本関数は congestion.log へ載せる要約だけを返す。失敗しても
    見張り本体は止めない。"""
    if not os.path.exists(SURGE_HOLD):
        return None
    try:
        out = subprocess.run(
            [sys.executable, GATE_SCRIPT, "autolift"],
            capture_output=True, text=True, timeout=30).stdout
        rec = json.loads(out.strip().splitlines()[-1])
        return {"lifted": bool(rec.get("lifted")),
                "lifted_to": rec.get("lifted_to"),
                "required_window_min": rec.get("required_window_min"),
                "manual_until": rec.get("manual_until"),
                "reason": rec.get("reason")}
    except Exception as e:
        return {"lifted": False, "error": type(e).__name__}


def s0_context(st, at_dt, loads):
    """load5 の持続条件（strong 2回連続／escalate 10分）を状態と突き合わせる。
    返り値: (evaluate へ渡す ctx, 保存すべき新しい streak 状態)"""
    l1, l5, l15 = loads
    streak = int(st.get("s0_strong_streak") or 0)
    high_since = st.get("s0_high_since")
    if l5 is None:
        # 標本が欠けた回は持続の数えを途切れさせる。欠けを挟んだ前後を
        # 「連続」と数えず、確かめられなかった区間を持続へ算入しない
        # （前回から間隔が空いた時の gap_reset と同じ扱い）。
        return None, {"s0_strong_streak": 0, "s0_high_since": None}
    streak = streak + 1 if l5 >= TH["s0_strong"] else 0
    esc_ok = False
    if l5 >= TH["s0_escalate"]:
        if not high_since:
            high_since = at_dt.isoformat(timespec="seconds")
        try:
            esc_ok = (at_dt - datetime.fromisoformat(high_since)).total_seconds() >= TH["s0_escalate_hold_sec"]
        except Exception:
            esc_ok = False
    else:
        high_since = None
    ctx = {"load1": l1, "load5": l5, "load15": l15,
           "strong_ok": streak >= 2, "escalate_ok": esc_ok}
    return ctx, {"s0_strong_streak": streak, "s0_high_since": high_since}


def oom_kill_total():
    try:
        with open("/proc/vmstat") as f:
            for line in f:
                if line.startswith("oom_kill"):
                    return int(line.split()[1])
    except Exception:
        pass
    return None


def memtotal_mb():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except Exception:
        pass
    return None


def evaluate(st, at_dt, chrome_mb, mem_pct, oom_now, s0=None, s6=None, load_flag=False):
    """信号値と段階（生の判定。ヒステリシスは呼び出し側）を返す。"""
    w30 = window_stats(st, at_dt, 1800)
    w1h = window_stats(st, at_dt, 3600)
    w24 = window_stats(st, at_dt, 86400)

    s3_rate = (w30["adm"] / w30["n"]) if w30["n"] >= TH["s3_min_n"] else None
    s2_rate = (w1h["fail"] / w1h["n"]) if w1h["n"] >= TH["s2_min_n"] else None
    # S5 は参考信号（段階を上げない）。個々の値が有限でも、合計が溢れて
    # 有限でない平均になれば利用不可（None）として扱い、丸めで落とさない。
    s5_avg = None
    if w1h["rg_dur_n"] >= 5:
        try:
            s5_avg = w1h["rg_dur_sum"] / w1h["rg_dur_n"]
        except (OverflowError, ZeroDivisionError):
            s5_avg = None
        if s5_avg is not None and not math.isfinite(s5_avg):
            s5_avg = None

    signals = {
        "s1_recovery_wakes_1h": w1h["rec"],
        "s1_recovery_wakes_24h": w24["rec"],
        "s2_hook_fail_rate_1h": None if s2_rate is None else round(s2_rate, 4),
        "s2_n_1h": w1h["n"],
        "s3_admission_rate_30m": None if s3_rate is None else round(s3_rate, 4),
        "s3_n_30m": w30["n"],
        "s4_chrome_rss_mb": chrome_mb,
        "mem_available_pct": mem_pct,
        "s5_sampler_avg_ms_1h": None if s5_avg is None else round(s5_avg),
        "oom_kill_total": oom_now,
        "s0_load1": None if s0 is None else s0.get("load1"),
        "s0_load5": None if s0 is None else s0.get("load5"),
        "s0_load15": None if s0 is None else s0.get("load15"),
        "s6_db_marker_15m": None if s6 is None else s6["n15"],
        "s6_db_marker_30m": None if s6 is None else s6["n30"],
        "s6_db_marker_latest": None if s6 is None else s6["latest"],
        "load_high_flag": load_flag,
    }

    light = []
    strong = []
    escalate = []

    # S1 復旧 wake
    if w1h["rec"] >= TH["s1_escalate_1h"]:
        escalate.append(("s1", f"復旧イベント（wake）が1hに{w1h['rec']}回（>={TH['s1_escalate_1h']}）"))
    elif w1h["rec"] >= TH["s1_strong_1h"]:
        strong.append(("s1", f"復旧イベント（wake）が1hに{w1h['rec']}回（>={TH['s1_strong_1h']}）"))
    elif w24["rec"] >= TH["s1_strong_24h"]:
        strong.append(("s1", f"復旧イベント（wake）が24hに{w24['rec']}回（>={TH['s1_strong_24h']}）"))
    elif w24["rec"] >= TH["s1_light_24h"] or w1h["rec"] >= TH["s1_light_1h"]:
        light.append(("s1", f"復旧イベント（wake） 1h={w1h['rec']}回 / 24h={w24['rec']}回"))
    # S2 フック失敗率
    if s2_rate is not None:
        if s2_rate >= TH["s2_strong"]:
            strong.append(("s2", f"フック失敗率(1h) {s2_rate:.1%}（>={TH['s2_strong']:.0%}、n={w1h['n']}）"))
        elif s2_rate >= TH["s2_light"]:
            light.append(("s2", f"フック失敗率(1h) {s2_rate:.1%}（>={TH['s2_light']:.0%}、n={w1h['n']}）"))
    # S3 admission_failed 率
    if s3_rate is not None:
        if s3_rate >= TH["s3_escalate"]:
            escalate.append(("s3", f"admission_failed率(30分) {s3_rate:.1%}（>={TH['s3_escalate']:.0%}、n={w30['n']}）"))
        elif s3_rate >= TH["s3_strong"]:
            strong.append(("s3", f"admission_failed率(30分) {s3_rate:.1%}（>={TH['s3_strong']:.0%}、n={w30['n']}）"))
        elif s3_rate >= TH["s3_light"]:
            light.append(("s3", f"admission_failed率(30分) {s3_rate:.1%}（>={TH['s3_light']:.0%}、n={w30['n']}）"))
    # S4 ブラウザメモリ（閾値は物理メモリ比から算出。MemTotal が取れない
    # 時は S4 を判定から外し、固定の量では判定しない）
    if chrome_mb is not None:
        total_mb = memtotal_mb()
        if total_mb:
            s4_light = int(total_mb * TH["s4_light_frac"])
            s4_strong = int(total_mb * TH["s4_strong_frac"])
            if chrome_mb >= s4_strong or (
                chrome_mb >= s4_light and mem_pct is not None and mem_pct < TH["s4_memavail_pct"]
            ):
                strong.append(("s4", f"ブラウザ RSS 合計 {chrome_mb}MB、MemAvailable {mem_pct}%"))
            elif chrome_mb >= s4_light:
                light.append(("s4", f"ブラウザ RSS 合計 {chrome_mb}MB（>={s4_light}MB）"))
    # S0 load average（load5。持続条件は s0_context で解決済みの ok フラグで受ける）
    if s0 is not None and s0.get("load5") is not None:
        l5 = s0["load5"]
        if l5 >= TH["s0_escalate"]:
            if s0.get("escalate_ok"):
                escalate.append(("s0", f"load5 {l5:.2f} が {TH['s0_escalate']} 以上を10分持続"))
            elif s0.get("strong_ok"):
                strong.append(("s0", f"load5 {l5:.2f}（>={TH['s0_escalate']}、escalate の持続確認中）"))
            else:
                light.append(("s0", f"load5 {l5:.2f}（>={TH['s0_escalate']}、strong の持続確認中）"))
        elif l5 >= TH["s0_strong"]:
            if s0.get("strong_ok"):
                strong.append(("s0", f"load5 {l5:.2f} が {TH['s0_strong']} 以上を2回連続"))
            else:
                light.append(("s0", f"load5 {l5:.2f}（>={TH['s0_strong']}、持続確認中）"))
        elif l5 >= TH["s0_light"]:
            light.append(("s0", f"load5 {l5:.2f}（>={TH['s0_light']}）"))
    # S6 DB枯渇マーカー
    if s6 is not None:
        if s6["n30"] >= TH["s6_escalate_30m"]:
            escalate.append(("s6", f"DB枯渇マーカーが30分に{s6['n30']}回（>={TH['s6_escalate_30m']}）"))
        elif s6["n15"] >= 1:
            strong.append(("s6", f"DB枯渇マーカーが直近15分に{s6['n15']}回観測"))
    # 資源見張りの load 単独フラグ（AND の穴への手当て）
    if load_flag:
        strong.append(("s0flag", "資源見張りの load 単独フラグ（LOAD_HIGH_ACTIVE）が立っている"))
    # S5 は参考情報のみ（段階を上げない）
    info = []
    if s5_avg is not None and s5_avg >= TH["s5_info_ms"]:
        info.append(f"参考: 資源見張り実行時間の平均(1h) {s5_avg:.0f}ms")

    families = {f for f, _ in light}
    raw = 0
    if escalate:
        raw = 3
    elif strong:
        raw = 2
    elif len(families) >= 2:
        raw = 2
        strong.append(("mix", f"軽い兆候が{len(families)}系統で同時発生: {sorted(families)}"))
    elif light:
        raw = 1
    strong_families = {f for f, _ in strong}
    return {"signals": signals, "light": light, "strong": strong,
            "escalate": escalate, "info": info, "raw_level": raw,
            "s4_only_strong": raw == 2 and strong_families == {"s4"}}


RECOMMENDATIONS = {
    1: ["配分見直しの材料として扱う。追加の自動応答はしない。",
        "兆候が続く場合は、重い生成・調査系の新規投入を次回の見直しまで控えめにする。"],
    2: ["【一時停止候補（エージェント／運用者側で判断・実行）】本筋でない重いジョブから順に、次回分を止める:"
        " 導入側で事前に線引きした「止めても実害の小さい日次以下のジョブ」の一覧から選ぶ。",
        "【分散候補】特定の時間帯に集中する日次ジョブのうち核でないものを +30〜60分へずらす。",
        "【並行波の抑制】サブエージェント等への新規の並行投入波を、復旧判定まで見合わせる。"
        "並行度ゲート（concurrency_gate.py）の箱の中の非核の上限は 0 になる（remote は提供元の上限に従う）。",
        "【絶対に触れない】導入側で事前に線引きした核の基盤（応答・定期連絡・"
        "安全装置・見張り類そのもの）。"],
    3: ["運用者の対応が要る水準。通常の経路で運用者の判断を仰ぐ。",
        "それまでは level 2 の応答を継続し、核の基盤には触れない。"],
}

RECOVERY_NOTE = ("復旧時：一時停止したジョブの再有効化は、再開判定（resumecheck）が"
                 "通った時に限る。再開判定の条件は priority-tiered-resume の"
                 "「復旧と再開の条件」による（段階が 0 に戻るだけでは通らない）。"
                 "ずらした開始時刻は、再開直後の一斉再投入を避けるため、原則として"
                 "元へ戻さず分散したままにする。戻した事実は当日ログへ1行残す。")


_MANUAL_MARK = "release: manual until"


def surge_hold_label(text, auto_lift):
    """ブリーフに出す停止フラグの状態の文言。手動か自動かの判定と、手動
    ホールドの期限の判定はゲートが正本である（初回観測時刻を持つのは
    ゲートだけ）。見張りは autolift の応答（manual_until）を写すだけにする。"""
    if not text:
        return "なし"
    until = (auto_lift or {}).get("manual_until")
    if until:
        return (f"あり（手動ホールド。{until} まで自動解除しない。"
                "保持中は非核を全て止める（統治系を含む））")
    if _MANUAL_MARK in text:
        if auto_lift is None or auto_lift.get("error"):
            return ("あり（手動ホールドの印あり。期限の判定はゲートが行うが、"
                    "この回はゲートの応答が得られなかった。status で確かめる）")
        return ("あり（手動ホールドの印はあるが、手動扱いの打ち切りを過ぎた"
                "ため、自動解除の対象として扱われている）")
    return ("あり（自動解除の対象。保持中は第3区分・区分の印が無いもの・heavy "
            "を追加で止め、段階の上限は常に効く）")


def write_brief(result, level, at_dt, recovered=False, warming_up=False,
                last_auto_lift=None, auto_lift=None, gap_reset=False,
                sensors_missing=None):
    os.makedirs(BRIEF_DIR, exist_ok=True)
    brief = {
        "updated_at": at_dt.isoformat(timespec="seconds"),
        "level": level,
        "level_name": LEVEL_NAMES[level],
        "recovered": recovered,
        "gap_reset": gap_reset,
        "warming_up": warming_up,
        "last_auto_lift": last_auto_lift,
        "signals": result["signals"],
        "conditions": {
            "light": [m for _, m in result["light"]],
            "strong": [m for _, m in result["strong"]],
            "escalate": [m for _, m in result["escalate"]],
            "info": result["info"],
        },
        "recommendations": RECOMMENDATIONS.get(level, []) if level else [],
        "recovery_note": RECOVERY_NOTE,
        "surge_hold": surge_hold_info(),
        "surge_hold_state": surge_hold_label(surge_hold_info(), auto_lift),
        "noncore_cap": CAPS.get(level),
        "host_sensors_missing": list(sensors_missing or []),
        "source": "congestion_watch（資源見張り相乗り）。判定はローカル証跡のみ。",
    }
    _atomic_write(BRIEF_JSON, json.dumps(brief, ensure_ascii=False, indent=1))

    lines = ["# 基盤混雑の兆候（congestion brief）",
             "",
             f"- 更新: {brief['updated_at']}（{at_dt.strftime('%Z')}）",
             f"- 段階: {level} ({LEVEL_NAMES[level]})" + ("／復旧" if recovered else "") + ("／前回から間隔が空いたため持続条件を数え直した" if gap_reset else "") + ("／温まり中（短期の集計窓は約1時間で埋まるが、S1 の24時間窓が埋まるには24時間かかる。それまで段階を根拠に投入を増やさない）" if warming_up else ""),
             *([f"- 必須のホスト計測が読めない: {', '.join(sensors_missing)}（読み手は段階不明として扱う）"] if sensors_missing else []),
             "",
             "## 信号値",
             f"- 復旧イベント（wake）: 1h {result['signals']['s1_recovery_wakes_1h']}回 / 24h {result['signals']['s1_recovery_wakes_24h']}回",
             f"- フック失敗率(1h): {result['signals']['s2_hook_fail_rate_1h']}（n={result['signals']['s2_n_1h']}）",
             f"- admission_failed率(30分): {result['signals']['s3_admission_rate_30m']}（n={result['signals']['s3_n_30m']}）",
             f"- ブラウザ RSS 合計: {result['signals']['s4_chrome_rss_mb']} MB / MemAvailable {result['signals']['mem_available_pct']}%",
             f"- load: 1分 {result['signals']['s0_load1']} / 5分 {result['signals']['s0_load5']} / 15分 {result['signals']['s0_load15']}",
             f"- DB枯渇マーカー: 15分 {result['signals']['s6_db_marker_15m']}回 / 30分 {result['signals']['s6_db_marker_30m']}回",
             f"- 非核の同時実行の上限（ゲート）: {brief['noncore_cap']} / SURGE_HOLD: {brief['surge_hold_state']}",
             f"- 参考: 資源見張り平均実行時間(1h) {result['signals']['s5_sampler_avg_ms_1h']} ms",
             "",
             "## 当たっている条件"]
    for kind in ("escalate", "strong", "light"):
        for m in brief["conditions"][kind]:
            lines.append(f"- [{kind}] {m}")
    for m in brief["conditions"]["info"]:
        lines.append(f"- {m}")
    if level:
        lines += ["", "## 推奨応答"] + [f"- {r}" for r in brief["recommendations"]]
    lines += ["", "## 復帰手順", f"- {RECOVERY_NOTE}", ""]
    _atomic_write(BRIEF_MD, "\n".join(lines))


def append_log(record):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    try:
        with open(LOG_FILE, encoding="utf-8") as f:
            lines = f.readlines()
        if len(lines) > 2000:
            _atomic_write(LOG_FILE, "".join(lines[-1000:]))
    except Exception:
        pass


def _update_last_log(record):
    """直前に追記した末尾行を原子的に差し替える（自動解除結果の要約を反映する用）。"""
    try:
        with open(LOG_FILE, encoding="utf-8") as f:
            lines = f.readlines()
        if lines:
            lines[-1] = json.dumps(record, ensure_ascii=False) + "\n"
            _atomic_write(LOG_FILE, "".join(lines))
    except Exception:
        pass


def _remove_own_flag(path):
    """自ら書いた形式（since= で始まる）の時だけ消す。他系統が同名で置いた
    物を、段階が下がった拍子に消さないためである。状態フォルダは本パック
    専用にするのが前提（reference/impl-linux-python.md の導入手順）だが、その上での安全側の扱い。"""
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(16)
        if head.startswith("since="):
            os.remove(path)
    except OSError:
        pass


def set_flag(level, at_dt):
    if level >= 2:
        _atomic_write(FLAG_ACTIVE, f"since={at_dt.isoformat(timespec='seconds')} level={level}\n")
    else:
        _remove_own_flag(FLAG_ACTIVE)
    if level >= 3:
        _atomic_write(FLAG_ESCALATE, f"since={at_dt.isoformat(timespec='seconds')} level={level}\n")
    else:
        _remove_own_flag(FLAG_ESCALATE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", action="store_true")
    ap.add_argument("--replay", default=None, help="ISO8601。その時刻で遡及判定（読み取りのみ）")
    args = ap.parse_args()

    if args.replay:
        # 遡及判定：全フックログを走査して窓集計を作り直す（重いので確認専用）
        at_dt = datetime.fromisoformat(args.replay)
        if at_dt.tzinfo is None:
            at_dt = at_dt.replace(tzinfo=JST)
        st = {"buckets": {}}
        end_ms = at_dt.timestamp() * 1000
        start_ms = end_ms - 86400 * 1000
        for path in sorted(glob.glob(os.path.join(LOG_DIR, "*.jsonl"))):
            with open(path, "rb") as f:
                for raw in f:
                    try:
                        rec = json.loads(raw)
                    except Exception:
                        continue
                    if not isinstance(rec, dict):
                        continue
                    ms = rec.get("started_at_ms")
                    if not isinstance(ms, (int, float)) or not (start_ms <= ms <= end_ms):
                        continue
                    bk = st["buckets"].setdefault(str(bucket_key(ms)), empty_bucket())
                    bk["n"] += 1
                    outcome = rec.get("outcome")
                    if outcome in ("failed", "wake_failed"):
                        bk["fail"] += 1
                    elif outcome == "admission_failed":
                        bk["adm"] += 1
                    if rec.get("hook_id") == RECOVERY_HOOK_ID and outcome == "wake":
                        bk["rec"] += 1
                    if rec.get("hook_id") == SAMPLER_HOOK_ID:
                        dur = rec.get("duration_ms")
                        if _finite_num(dur):
                            bk["rg_dur_sum"] += dur
                            bk["rg_dur_n"] += 1
        result = evaluate(st, at_dt, None, None, None)
        print(json.dumps({"replay_at": at_dt.isoformat(), **result,
                          "note": "S4(ブラウザ)・S0(load)・S6(基盤枯渇マーカー)は履歴が無いため unknown。状態・材料は書いていない。"},
                         ensure_ascii=False, indent=1))
        return 0

    if os.environ.get("WATCH_DRY_RUN") == "1" and not args.snapshot:
        # ドライランでは状態・材料を書かない（snapshot 相当の表示のみ）
        args.snapshot = True

    if args.snapshot:
        st = load_state()
        ingest(st)
        at_dt = now_jst()
        if st.get("updated_at"):
            try:
                gap_sec = (at_dt - datetime.fromisoformat(st["updated_at"])).total_seconds()
            except Exception:
                gap_sec = 0
            if gap_sec > GAP_RESET_SEC:
                st["s0_strong_streak"] = 0
                st["s0_high_since"] = None
        chrome_mb = browser_rss_mb()
        mem_pct = memavail_pct()
        oom_now = oom_kill_total()
        s0_ctx, _ = s0_context(st, at_dt, loadavg())
        s6 = db_marker_stats(at_dt)
        load_flag = os.path.exists(FLAG_LOAD_HIGH)
        result = evaluate(st, at_dt, chrome_mb, mem_pct, oom_now,
                          s0=s0_ctx, s6=s6, load_flag=load_flag)
        print(json.dumps({"at": at_dt.isoformat(), **result}, ensure_ascii=False, indent=1))
        return 0

    with _watch_lock():
        return _run_normal(now_jst)


def _run_normal(now_fn):
    st = load_state()
    gap_reset = False
    ingest(st)
    at_dt = now_fn()
    # 前回実行からの間隔が鮮度上限を超えていたら（休止・停止をまたいだ）、
    # 持続条件を数え直す。休止前の標本と復帰後の標本を「連続」と数えたり、
    # 実経過時間だけで持続を満たしたと判定したりしない。
    if st.get("updated_at"):
        try:
            gap_sec = (at_dt - datetime.fromisoformat(st["updated_at"])).total_seconds()
        except Exception:
            gap_sec = 0
        if gap_sec > GAP_RESET_SEC:
            st["s0_strong_streak"] = 0
            st["s0_high_since"] = None
            st["level_since"] = at_dt.isoformat(timespec="seconds")
            st["clean_streak"] = 0
            st["strong_streak_clean"] = 0
            st["s4_streak"] = 0
            st["level2_streak"] = 0
            st["initialized_at"] = at_dt.isoformat(timespec="seconds")
            gap_reset = True
    chrome_mb = browser_rss_mb()
    mem_pct = memavail_pct()
    oom_now = oom_kill_total()
    s0_ctx, s0_new = s0_context(st, at_dt, loadavg())
    s6 = db_marker_stats(at_dt)
    load_flag = os.path.exists(FLAG_LOAD_HIGH)
    result = evaluate(st, at_dt, chrome_mb, mem_pct, oom_now,
                      s0=s0_ctx, s6=s6, load_flag=load_flag)

    st.update(s0_new)
    # 必須のホスト計測（load5・MemAvailable）が読めない回は、段階 0 を
    # 健全として公開しない。欠けた計測の名前を状態とブリーフへ載せ、
    # 読み手（ゲート・開始時チェック）はこれを段階不明として拒否する
    # （fail-closed）。欠けている間は段階を下げる数えも進めない。
    sensors_missing = [name for name, v in (
        ("load5", None if s0_ctx is None else s0_ctx.get("load5")),
        ("mem_available_pct", mem_pct)) if v is None]
    st["host_sensors_missing"] = sensors_missing

    # ---- ヒステリシス付きの段階遷移 ----
    raw_prev_level = st.get("level")
    if (isinstance(raw_prev_level, int) and not isinstance(raw_prev_level, bool)
            and raw_prev_level in LEVEL_NAMES):
        prev_level = raw_prev_level
    else:
        prev_level = 0
        result["info"].append(
            f"状態ファイルの前回 level が欠損または不正（{raw_prev_level!r}）のため 0 として継続"
        )
    raw = result["raw_level"]
    prev_oom = st.get("prev_oom")
    oom_delta = 0
    if oom_now is not None and prev_oom is not None:
        oom_delta = max(0, oom_now - prev_oom)
    if oom_delta > 0 and raw >= 1:
        raw = 3
        result["escalate"].append(("oom", f"OOM kill が新規に {oom_delta} 件発生"))
    st["prev_oom"] = oom_now

    # S4 単独の strong は単発では上げない（Chrome の常態的な大きさとの切り分け）。
    # 2回連続（約6分）当たって初めて level 2 へ上げる。それまでは level 1 止まり。
    eff_raw = raw
    if raw == 2 and result.get("s4_only_strong"):
        streak = int(st.get("s4_streak") or 0) + 1
        st["s4_streak"] = streak
        if streak < 2:
            eff_raw = 1
            result["info"].append("S4単独の strong のため1回目は level 1 止まり（持続確認中）")
    else:
        st["s4_streak"] = 0

    level = prev_level
    if eff_raw > level:
        raw = eff_raw
        level = eff_raw
        st["level_since"] = at_dt.isoformat(timespec="seconds")
        st["clean_streak"] = 0
        st["strong_streak_clean"] = 0
    elif raw < level and not sensors_missing and not (level == 3 and raw >= 2):
        if level >= 2:
            st["strong_streak_clean"] = int(st.get("strong_streak_clean") or 0) + 1
            if st["strong_streak_clean"] >= 3:
                level = 1 if raw >= 1 else 0
                st["level_since"] = at_dt.isoformat(timespec="seconds")
                st["strong_streak_clean"] = 0
                st["clean_streak"] = 0
        if level == 1 and raw == 0:
            st["clean_streak"] = int(st.get("clean_streak") or 0) + 1
            if st["clean_streak"] >= 2:
                level = 0
                st["level_since"] = at_dt.isoformat(timespec="seconds")
                st["clean_streak"] = 0
    else:
        st["clean_streak"] = 0
        st["strong_streak_clean"] = 0

    # strong の持続が2時間を超えたら escalate（強い条件が継続中〔raw >= 2〕の時のみ）
    if level == 2 and raw >= 2 and st.get("level_since"):
        try:
            since = datetime.fromisoformat(st["level_since"])
            if (at_dt - since).total_seconds() >= TH["strong_persist_escalate_sec"]:
                level = 3
                st["level_since"] = at_dt.isoformat(timespec="seconds")
                st["clean_streak"] = 0
                st["strong_streak_clean"] = 0
                result["escalate"].append(("persist", "strong の持続が2時間以上"))
        except Exception:
            pass

    # level 2 の持続（2標本）で SURGE_HOLD を自動設置する
    streak2 = update_level2_streak(st, level)
    auto_hold = maybe_auto_surge_hold(level, streak2, at_dt)

    st["level"] = level
    st["updated_at"] = at_dt.isoformat(timespec="seconds")
    if level == prev_level:
        st["runs_at_level"] = int(st.get("runs_at_level") or 0) + 1
    else:
        st["runs_at_level"] = 1
    save_state(st)
    set_flag(level, at_dt)

    # 今回の標本を先に congestion.log へ追記してから autolift を呼ぶ。
    # ゲート側の resume_check は congestion.log を読むため、追記前に呼ぶと
    # 回復条件を満たした回に解除されず1周期遅れ、鮮度判定とも食い違う。
    log_record = {
        "ts": at_dt.isoformat(timespec="seconds"),
        "level": level, "raw_level": raw, "prev_level": prev_level,
        "gap_reset": gap_reset,
        "signals": result["signals"],
        "conditions": {"light": [m for _, m in result["light"]],
                       "strong": [m for _, m in result["strong"]],
                       "escalate": [m for _, m in result["escalate"]],
                       "info": result["info"]},
        "oom_delta": oom_delta,
        "level2_streak": streak2,
        "surge_hold_auto": auto_hold,
        "surge_hold_auto_lift": None,
    }
    append_log(log_record)

    # SURGE_HOLD の自動解除を各回で試す（通過したらゲート側が改名と
    # 記録を行う）。ブリーフより前に行い、解除された回はブリーフにも
    # 「なし」で出るようにする。直前の save_state・append_log で今回の
    # 標本を書き出し済みであるため、今回の標本を含めて判定でき、かつ
    # level 2/3 へ上がった回に誤解除されることもない。
    auto_lift = maybe_auto_lift_hold(at_dt)
    if auto_lift is not None:
        log_record["surge_hold_auto_lift"] = auto_lift
        _update_last_log(log_record)

    # 自動解除が起きた回は、通知の標しファイルへ1行残し、ブリーフの
    # last_auto_lift にも載せる（読み手側の巡回が中継する材料）。
    if auto_lift and auto_lift.get("lifted"):
        notice = {"ts": at_dt.isoformat(timespec="seconds"),
                  "lifted_to": auto_lift.get("lifted_to"),
                  "required_window_min": auto_lift.get("required_window_min")}
        st["last_auto_lift"] = notice
        save_state(st)
        try:
            os.makedirs(os.path.dirname(LIFT_NOTICE), exist_ok=True)
            with open(LIFT_NOTICE, "a", encoding="utf-8") as f:
                f.write(json.dumps(notice, ensure_ascii=False) + "\n")
        except OSError:
            pass

    recovered = prev_level > 0 and level == 0
    # ブリーフは段階が変わらない間も毎回の判定で書き直す。段階が変わった
    # 時だけ書く作りだと updated_at が古くなり、読み手の鮮度警告が誤警報に
    # なる。recovered は「この回で 0 へ戻った」時だけ True にする（復旧時の
    # 書き出しが次の遷移まで残り、True が居座る形にしない）。
    warming = False
    if st.get("initialized_at"):
        try:
            warming = (at_dt - datetime.fromisoformat(st["initialized_at"])).total_seconds() < 3600
        except Exception:
            warming = False
    write_brief(result, level, at_dt, recovered=recovered, warming_up=warming,
                last_auto_lift=st.get("last_auto_lift"), auto_lift=auto_lift,
                gap_reset=gap_reset, sensors_missing=sensors_missing)
    return 0


if __name__ == "__main__":
    sys.exit(main())
