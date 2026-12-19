#!/usr/bin/env python3
# concurrency_gate: 並行度の機械的なゲート（参照実装）。
# 要 Python 3.11 以降（fromisoformat が末尾 Z の ISO 時刻を読める版）。
#
# 位置付け：混雑見張り（congestion_watch）と同じ系統の歯止めであり、別系統は
# 増やさない。サブエージェント投入や外部ワーカーの起動など「非核の並行実行」を
# 始める前に呼び出し側が当たり、混雑の段階ごとの上限を超える新規実行を
# 機械的に止める。
#
# 判定の優先順位（先に当たったものが理由になる）：
#   0. 核の仕事：--core を付け、かつ作業キーが核リスト（状態フォルダの
#      core_keys.txt、1行1キー。末尾に * を付けると前方一致）に載っている
#      場合だけ、核として常に通す。上限の数にも数えず、停止フラグ・停止
#      スイッチでも止めない（止めてはならない基幹の仕事のため）。
#      --core は自己申告に過ぎないため、リストに無いキーの --core は
#      非核として扱う。核リストの雛形は core_keys.example.txt。
#   1. 統治系の申告（--governance）：事故対応や全体の立て直しのように、
#      通常の区分では扱えない仕事のための区分。印として有効なのは、
#      運用者が対話の場で事前に登録したものだけである（govern サブ
#      コマンドで gate_governance/ へ登録し、失効は TTL 付き）。
#      登録がある申告は、停止スイッチ・手動ホールド・level 3・段階が
#      不明の時を除いて通し、上限の数にも数えない。登録が無い申告は「未登録の
#      統治系の申告」として判定ログへ1行記録して拒否し、待ち列へも
#      入れない。タスクファイルや指示文の中の文字列（例：先頭行の
#      マーカー）だけで通す仕組みは作らない。文字列は誰でも書けるため、
#      素通りさせる印にはならない（旧版にあった文字列マーカーによる
#      素通りは、この理由で廃止した）。
#   2. 停止スイッチ（状態フォルダの GLOBAL_STOP）がある → 非核は全て
#      拒否（導入側に既存の停止スイッチがあれば、環境変数
#      GATE_STOP_SWITCH でそのパスを指す）。
#   3. 停止フラグ（状態フォルダの SURGE_HOLD）がある場合：
#      - 本文に「release: manual until <ISO時刻>」があるホールドは
#        手動ホールドとし、その時刻（設置から最長で
#        MANUAL_HOLD_MAX_SEC、既定2時間で打ち切り）までは非核を
#        全て拒否する。設置時刻は、本文の指紋（ハッシュ）と対で
#        最初に観測した時刻を状態ファイルに記録して数えるため、
#        同じホールドが続く限り、ファイルの書き直し（mtime の更新）
#        では打ち切りは延びない（不在の観測・自動解除を挟んだ置き直し、
#        または本文そのものが変わった置き直しを新しいホールドとして
#        数え直す）。until の時刻が読めない
#        ホールド（日付だけの値を含む）は、判定ログへ1行残し、
#        打ち切り（初回観測＋最長）まで手動として扱う（手動の印が
#        あるものを自動扱いへ落とさない）。
#        有無を確かめられない・本文が読めない SURGE_HOLD は、手動ホールド
#        として扱い、最長の打ち切りを当てない（確かめられるまで止める）。
#      - それ以外のホールドは自動解除の対象であり、保持中は次だけを
#        「追加で」止める。段階の上限そのものは、ホールドの有無に
#        かかわらず常に効く（ホールドがある時だけ上限が外れると、
#        止めたはずの場面で無制限に通る逆転が起きる）：
#        ・負荷の区分が remote のもの: ホールド判定より前に分岐して
#          通す（箱の中の段階では止めない。下記）。
#        ・負荷の区分が heavy のもの: 優先順位の区分より先に判定し、
#          保持中は止める（第1区分や締め2時間以内の第2区分でも
#          heavy なら止める）。
#        ・第1区分と、締めまで2時間以内の第2区分（いずれも heavy 以外）:
#          ホールドの分岐では許可で返さず、通常の判定（段階の上限・
#          上位区分の待ち）へ進める。締めが未指定・読めない・既に
#          期限切れの第2区分は「2時間以内でない」側に倒して止める。
#        ・第3区分・区分の印が無いもの: 保持中は止める（後ろ倒しの
#          負担は重要度の低い側へ寄せる）。
#      解除は手で消す運用ではなく、見張り（congestion_watch）の各回が
#      autolift を呼び、再開判定（resumecheck --ignore-hold）の通過で
#      自動で行う。通過したらフラグは
#      SURGE_HOLD.lifted_<YYMMDD_HHMM>_auto へ改名され、判定ログと
#      イベントログ（gate_events.jsonl）へ記録が残る。
#      再設置の窓：既定は都度評価（窓 0）。前回の自動解除から
#      REINSTALL_WINDOW_SEC（既定は見張りの周期の20倍。周期3分なら60分）
#      以内に再設置されたホールドに限り、次の自動解除に持続の窓を課す
#      （初回は見張りの周期の10倍〔周期3分なら30分〕、以後は再設置が
#      連続するたびに倍にし、上限は見張りの周期の40倍〔周期3分なら
#      120分＝約2時間〕）。間隔が空いた再設置では都度評価（窓 0）へ戻る。
#   4. 混雑の段階（congestion_state.json の level）ごとの上限：
#      通常の区分は level 0 → N0（環境変数 GATE_CAP_L0、未指定なら
#      コア数）、level 1 → N0 の半分（切り捨て、最低1）、level 2 → 0、
#      level 3 → 0（箱の中の非核は全拒否。remote は下記の例外）。
#      この段階は運用者へのエスカレーションが要る段階である。
#      拒否された仕事の再開を resumecheck の通過まで待つ規律は
#      呼び出し側（ドレインの駆動）が担う。ゲートの acquire/check は
#      resumecheck を参照しない。
#      remote 区分は箱の中の段階では止めない。止めるのは停止
#      スイッチと手動ホールドの時だけであり、本数の上限は委嘱先の
#      提供元の同時実行の上限（環境変数 GATE_REMOTE_CAP、未指定なら
#      上限なし）に従う。remote のスロットは箱の中の非核の使用数に
#      数えない（計算が箱の外で走り、箱の側は接続1本だけの委嘱を、
#      箱の中の混雑で巻き添えに止めないための区分）。
#      状態ファイルが無い・壊れている・level か updated_at が無い・updated_at が読めない・鮮度切れ（更新から
#      GATE_STATE_STALE_SEC 秒、既定600秒を超えた）の場合は「段階
#      不明」として、箱の中の非核（local・heavy・区分の印が無いもの）
#      を拒否する（fail-closed）。remote 区分は箱の中の段階に依存
#      しないため、段階不明・level 3 でも、停止スイッチ・手動
#      ホールド・GATE_REMOTE_CAP（設定されている時は remote 同士の
#      上位区分の待ちも含む。未設定なら上位区分の待ちは効かない）だけで
#      判定する（見張りが止まっていても remote は止まらない）。
#      見張りが止まると段階は古くなるため、鮮度を見ずに古い level を
#      信じ続けないための扱いである。
#
# 負荷の区分（--load-class remote|local|heavy）：
#   remote: 計算が箱の外（外部の実行基盤や相手先）で走り、箱の側は
#           接続（SSH・HTTP）だけのもの。箱の中の段階では止めず、
#           止めるのは停止スイッチと手動ホールドの時だけ。本数の
#           上限は GATE_REMOTE_CAP（未指定なら上限なし）に従う。
#   local : 箱の中で計算が走るもの（既定。従来どおりの上限）。
#   heavy : 重い部類。停止フラグ保持中の素通しの対象外とする。
#
# 優先順位の区分（--tier 1|2|3）と待ち列（gate_queue/）：
#   第1区分＝利用者が随時依頼したタスク、第2区分＝期限のある納品物、
#   第3区分＝裏で回るだけの継続生産・定期の重い処理。
#   上位区分（番号の小さい区分）の待ちが待ち列にある間は、スロットが
#   空いていても下位区分を通さない。区分の印が無い仕事（--tier 未指定）も
#   第3区分相当として上位区分（第1・第2区分）の待ちの判定を受ける
#   （自動ホールド中と同じく最下位相当の扱いとし、無印が上位区分の待ちを
#   追い越すのを防ぐ。ただし待ち列への自動登録は --tier 指定時のみ行う）。
#   remote の待ちは remote 同士でのみ数え（GATE_REMOTE_CAP 設定時のみ
#   効く）、箱の中の仕事を塞がない。拒否された --tier つき acquire は
#   待ち列へ自動で登録され（待ちの同一性は --qkey〔省略時は --key〕と区分の組。同じ待ちのキーで区分の違う待ちは別の要求として数え、上位区分の待ちを下位区分の登録で上書きしない）、
#   許可された --tier つき acquire は自分の区分の待ち登録だけを自動で解除する。待ちの失効は
#   --deadline（締めの時刻）優先、無ければ既定の TTL
#   （QUEUE_DEFAULT_TTL_MIN、既定30分）であり、締めを過ぎた待ちが
#   下位を塞ぎ続けることはない。待機するプロセスの PID を専用の
#   指定で記録した待ち（acquire の --wait-pid、enqueue の --pid）は、
#   そのプロセスが死んだ時点で、TTL を待たずに失効させる。acquire の
#   --pid（実行本体の PID）は待ちの生存確認には使わない（拒否された
#   呼び出し元は標準ではその場で終了するため、待ちまで消えてしまう）。
#   check は判定だけで、待ち登録は
#   しない。核と統治系は区分の対象外であり、待ち列にも入れない。
#   tiercheck は停止フラグ・停止スイッチと上位区分の待ちだけを見る
#   判定（上限は見ない）で、定期ジョブの開始時チェックが使う。
#   段階そのものは判定しないが、段階不明と level 3 の時は全区分を
#   止める。停止フラグの扱いは acquire の区分による通し分けと同じ
#   だが、負荷の区分（heavy）は受け取らない。heavy なジョブは
#   tiercheck だけで開始を決めず、start_check.sh --heavy（または
#   acquire --load-class heavy）を併用すること。
#
# 使い方：
#   concurrency_gate.py check   --key <作業キー> [--core] [--tier <1|2|3>]
#       [--qkey <待ちのキー>] [--load-class <remote|local|heavy>]
#       [--governance] [--deadline <ISO時刻>]
#       判定だけを行う（スロットは取らない）。終了コード 0=許可 / 3=拒否。
#       ただし副作用として、滞留スロットの掃除と判定ログへの記録は行う
#       （読み取り専用ではない）。
#   concurrency_gate.py acquire --key <作業キー> [check と同じ印]
#       [--pid <実行本体のPID>] [--ttl-min <待ちの TTL（分）>]
#       [--wait-pid <待機するプロセスのPID>]
#       許可ならスロットを取り（gate_slots/ に記録）、0 で返る。拒否なら 3。
#       実行が終わったら release を必ず呼ぶ。--pid には実行本体の PID を
#       渡すこと。特にコマンド置換（out=$(python3 concurrency_gate.py acquire ...)）
#       で呼ぶ場合は --pid $$ の明示が実質必須である（/bin/sh〔dash〕のコマンド置換や
#       複合コマンド out=$(python3 ...; true) で省略すると、既定の親 PID が一時サブ
#       シェルの PID になり、サブシェル終了直後の次回呼び出しでスロットが即掃除されて
#       上限が効かなくなる。--pid が省略され既定の os.getppid() で推定された場合に限り、
#       stderr へ警告を1行出し、出力 JSON へ "pid_inferred": true を記録する。--pid を
#       明示した場合は警告も記録も出さない。既定の親 PID は、ラッパーが即座に抜ける形や
#       常駐プロセスから呼ぶ形でも実態とずれる。詳細は
#       reference/howto/concurrency-gate-and-classes.md および reference/impl-linux-python.md を参照）。
#   concurrency_gate.py release --key <作業キー> [--run-id <acquire の run_id>] [--pid <PID>]
#       --run-id の指定を基本とする。無指定で同じキーのスロットが複数ある時は解放しない（ambiguous）。
#   concurrency_gate.py tiercheck --tier <1|2|3> [--qkey <待ちのキー>]
#       [--deadline <ISO時刻>]
#       停止フラグ・停止スイッチと上位区分の待ちだけを見る判定。
#       0=開始してよい / 3=待つ。
#   concurrency_gate.py enqueue --key <待ちのキー> --tier <1|2|3>
#       [--deadline <ISO時刻>] [--ttl-min <分>]
#       [--pid <待機するプロセスのPID>] [--load-class <remote|local|heavy>]
#       待ち列へ登録する。
#   concurrency_gate.py dequeue --key <待ちのキー>   待ち列から外す。
#   concurrency_gate.py queuestatus   待ち列の区分ごとの件数と中身。
#   concurrency_gate.py status
#       現在の段階・上限・使用中スロット・フラグの有無・待ち列を表示する。
#   concurrency_gate.py resumecheck [--ignore-hold] [--window-min <分>]
#       並行波の再開条件を判定する。既定は都度評価（--window-min 0）であり、
#       その時点の実測（最新の判定記録の level <= 1、現在の load5 が上限未満、
#       現在の MemAvailable が下限以上）だけで判定し、過去の窓の持続は求めない。
#       --window-min に正の分数を渡した時（または再設置が続いた時の自動解除）は
#       持続の窓を課し、窓の中の全ての判定記録が level <= 1 かつ窓に期待される
#       標本数の半分以上がそろっていること（および現在の load5・MemAvailable）を
#       求める。メモリの条件だけで不合格の時は、level 0 が見張りの周期の20回分
#       （周期3分なら60分、窓が長ければ窓の長さ）続いていれば合格とする救済が
#       あるが、これは安全側を譲る判断であり、--ignore-hold（自動解除の判定）の
#       時だけ有効とする。キューの解禁判定には効かせない。救済を使う場合は、
#       メモリの対処（常駐ブラウザの上限処置など）と対で使うこと。
#       MemAvailable が読めない時は救済の対象にせず不合格とする（読めない計測は実測の低さではない）。
#       --ignore-hold を付けると停止フラグの存在自体は理由に数えない
#       （自動解除の判定用。手動ホールドの有無は manual_hold で返す）。
#       終了コード 0=再開可 / 3=まだ。
#   concurrency_gate.py autolift
#       停止フラグの自動解除（見張りの各回から呼ばれる）。手動ホール
#       ドは解除しない。通過したら改名と記録を行い、終了コードは
#       解除の有無によらず 0。
#   concurrency_gate.py govern --key <キー> [--ttl-min <分>]
#       統治系の登録（運用者の対話の場でのみ行う。既定 TTL 120分）。
#   concurrency_gate.py ungovern --key <キー>   統治系の登録を外す。
#
# 再開の順序について：本ゲートは上限と再開条件に加えて、待ち列と
# 区分の判定を持つ。解禁後は区分の順に流す（上位が空になるまで下位は
# 開始しない）段取りは reference/howto/priority-tiered-resume.md の「再開の優先順位（区分つき再開）」
# にある。待ち列の掃除と区分の判定は本実装が担い、実際にどの待ちから
# 再投入するか（ドレイン）の駆動は呼び出し側の役目である。
#
# スロットの掃除：PID が死んでいるもの、最大滞留時間（環境変数
# GATE_SLOT_MAX_AGE_SEC、既定6時間）を超えたものは呼び出し時に滞留として
# 除く。除いたキーは判定ログへ action=sweep で残る。最大滞留時間を超える
# 正規の仕事は、分割するか、スロットの時刻を更新する延長の運用が要る
# （reference/howto/concurrency-gate-and-classes.md の作法）。掃除の対象は自形式（.json で、key と started_at を
# 持つスロットファイル）だけであり、読めないファイルは消さずに無視する。
# スロットのファイル名はキーから直接は作らず、一意な実行 ID を含む形に
# するため、異なるキーが衝突して潰れることはない。同じキーの二重の
# acquire は2件として数える（同一キーの単一実行の保証は、上限管理とは
# 別の作業キーロックの役目であり、本ゲートの範囲外）。
# acquire は排他ロック（gate_slots/.lock への flock）の中で数え直しから
# 書き込みまでを行うため、同時呼び出しで上限を超えることはない。
# ホールド状態ファイル（surge_hold_auto.json）の「読む→直す→書く」も
# flock で直列化し、一時ファイル名はプロセスごとに一意にする（複数の
# ジョブが同時に始まる時に、初回観測時刻などの記録が競合で失われる
# 窓を塞ぐため）。release は --run-id で1件だけを消す（キーだけの指定で全件を消さない）。
# 時刻の読み：タイムゾーンを持たない時刻文字列（締め・until 等）は、
# 設定したタイムゾーン（CONGESTION_TZ、既定はホストのローカル時刻）
# の時刻として読む。CONGESTION_TZ に不正な値が渡された場合は標準エラーへ
# 警告を出してホストのローカル時刻へ戻る。ゲートと開始時チェックで読みを
# そろえること（片方だけ端末の地方時で読むと、UTC 環境では9時間級の
# ずれになる）。
# 記録：状態フォルダの concurrency_gate.log（JSONL、判定の全件。
# 2000行を超えたら末尾1000行へ切り詰める）。
# 環境変数の一覧は reference/impl-linux-python.md の「環境変数一覧」表を正とする。
# 台本の経路にしか効かない限界は正直に残す：エージェントが道具で直接投げる
# 投入は本ゲートを通らないため、投入の作法（reference/howto/bypass-paths-and-start-check.md・reference/howto/surge-and-local-stop-flag.md）と、配分見直しの場で
# ブリーフを読む運用で縛る。

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import sys
import uuid
from datetime import datetime, timedelta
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


TZ = _tz()  # 導入先のタイムゾーン（CONGESTION_TZ、既定はホストのローカル時刻）
OPS = _default_state_dir()
STATE_DIR = os.environ.get("CONGESTION_STATE_DIR") or OPS
CONGESTION_STATE = os.path.join(STATE_DIR, "congestion_state.json")
CONGESTION_LOG = os.path.join(STATE_DIR, "congestion.log")
SURGE_HOLD = os.environ.get("GATE_SURGE_HOLD", os.path.join(STATE_DIR, "SURGE_HOLD"))
# SURGE_HOLD を書き換える側（surge_hold.sh・autolift）が共有する flock
HOLD_LOCK = SURGE_HOLD + ".lock"
STOP_SWITCH = os.environ.get("GATE_STOP_SWITCH", os.path.join(STATE_DIR, "GLOBAL_STOP"))


def _stop_switch_on():
    """停止スイッチの有無。有無を確かめられない場合（参照の失敗）は
    「在る」として扱う（不在に倒すと、止めたはずの場面で通る）。"""
    try:
        os.stat(STOP_SWITCH)
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return True
SLOTS_DIR = os.environ.get("GATE_SLOTS_DIR", os.path.join(STATE_DIR, "gate_slots"))
QUEUE_DIR = os.environ.get("GATE_QUEUE_DIR", os.path.join(STATE_DIR, "gate_queue"))
GATE_LOG = os.environ.get("GATE_LOG", os.path.join(STATE_DIR, "concurrency_gate.log"))
CORE_KEYS_FILE = os.environ.get("GATE_CORE_KEYS", os.path.join(STATE_DIR, "core_keys.txt"))
GOV_DIR = os.environ.get("GATE_GOVERNANCE_DIR", os.path.join(STATE_DIR, "gate_governance"))
HOLD_STATE = os.environ.get("GATE_HOLD_STATE", os.path.join(STATE_DIR, "surge_hold_auto.json"))
EVENT_LOG = os.environ.get("GATE_EVENT_LOG", os.path.join(STATE_DIR, "gate_events.jsonl"))
CORES = max(1, os.cpu_count() or 4)
# ---- 上限の表（設定値。level 0 の上限 N0 は導入先で安定と実測した
# 本数であり、環境変数 GATE_CAP_L0 で渡す。既定値の根拠は開発側環境
# の実測：level 0 ではコア数と同じ本数までが安定域だったため、未指定
# ならコア数を使う。level 1 は N0 の半分（切り捨て、最低1）） ----
def _cap_l0():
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


# remote 区分の本数の上限 R（委嘱先の提供元が公表する同時実行の上限）。
# 環境変数 GATE_REMOTE_CAP で渡す。未指定・不正なら上限を置かない。
def _remote_cap():
    raw = os.environ.get("GATE_REMOTE_CAP", "")
    try:
        n = int(raw or 0)
    except ValueError:
        print(f"警告: GATE_REMOTE_CAP の値 {raw!r} が読めないため上限なしとして扱う",
              file=sys.stderr)
        n = 0
    if raw and n <= 0:
        print(f"警告: GATE_REMOTE_CAP の値 {raw!r} が正の整数でないため上限なしとして扱う",
              file=sys.stderr)
    return n if n > 0 else None


REMOTE_CAP = _remote_cap()
def _watch_interval_sec():
    """見張りの実行周期（秒）。環境変数 GATE_WATCH_INTERVAL_SEC、既定 180 秒（3分）。"""
    raw = os.environ.get("GATE_WATCH_INTERVAL_SEC", "")
    try:
        n = int(raw or 0)
    except ValueError:
        print(f"警告: GATE_WATCH_INTERVAL_SEC の値 {raw!r} が読めないため既定 180 秒を使う",
              file=sys.stderr)
        n = 0
    if raw and n <= 0:
        print(f"警告: GATE_WATCH_INTERVAL_SEC の値 {raw!r} が正の整数でないため既定 180 秒を使う",
              file=sys.stderr)
    return n if n > 0 else 180


WATCH_INTERVAL_SEC = _watch_interval_sec()
MEM_FALLBACK_CYCLES = 20     # メモリ単独救済の level 0 持続：見張りの周期の20回分（周期3分なら60分）
STATE_STALE_SEC = int(os.environ.get("GATE_STATE_STALE_SEC", "600"))
SLOT_MAX_AGE_SEC = int(os.environ.get("GATE_SLOT_MAX_AGE_SEC", str(6 * 3600)))
QUEUE_DEFAULT_TTL_MIN = float(os.environ.get("GATE_QUEUE_TTL_MIN", "30"))
GOV_DEFAULT_TTL_MIN = float(os.environ.get("GATE_GOVERNANCE_TTL_MIN", "120"))
MANUAL_HOLD_MAX_SEC = int(os.environ.get("GATE_MANUAL_HOLD_MAX_SEC", str(2 * 3600)))
REINSTALL_WINDOW_SEC = int(os.environ.get("GATE_REINSTALL_WINDOW_SEC", str(WATCH_INTERVAL_SEC * 20)))
REINSTALL_BASE_CYCLES = 10   # 再設置1回目の持続窓：見張りの周期の10倍（周期3分なら30分）
REINSTALL_MAX_CYCLES = 40    # 再設置の窓の上限：見張りの周期の40倍（周期3分なら120分＝約2時間）
# 再開判定の閾値（既定値の根拠は開発側環境の実測：load5 の light 閾値は
# コア数×2、MemAvailable の下限は 15%）
RESUME_LOAD5_MAX = float(os.environ.get("GATE_RESUME_LOAD5_MAX", str(CORES * 2)))
RESUME_MEM_MIN_PCT = float(os.environ.get("GATE_RESUME_MEM_MIN_PCT", "15"))
TIER2_DEADLINE_SEC = 2 * 3600  # ホールド保持中に第2区分を通す締めの間際

_MANUAL_RE = re.compile(r"release:\s*manual\s+until\s+(\S+)")


def now_local():
    return datetime.now(TZ)


def _parse_ts(s):
    """ISO時刻を読む。タイムゾーンが無ければ設定タイムゾーンとして読む。"""
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt


def _open_lock_fd(lock_path):
    """ロックファイルを所有者だけが読み書きできる形で開く。新規作成は
    0o600 とし、既存のファイルも fchmod で 0o600 へ締める（他の利用者が
    読み取り専用で開いて flock を握り続け、取得と解放を止める経路を
    塞ぐ）。締められず、かつ所有者以外の権限が残る時は OSError を上げる。"""
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            os.fchmod(fd, 0o600)
        except OSError:
            if os.fstat(fd).st_mode & 0o077:
                raise
    except OSError:
        os.close(fd)
        raise
    return fd


@contextlib.contextmanager
def _file_lock(lock_path):
    """ファイル単位の排他ロック（flock）。ロックが取れない環境では
    ロック無しで続ける（判定そのものは止めない）。"""
    fd = None
    try:
        os.makedirs(os.path.dirname(os.path.abspath(lock_path)), exist_ok=True)
        fd = _open_lock_fd(lock_path)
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


def _atomic_write_text(path, text):
    """プロセス・呼び出しごとに一意な一時ファイルへ書き、原子的に置き換える。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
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


def log_gate(rec):
    rec = {"ts": now_local().isoformat(timespec="seconds"), **rec}
    try:
        os.makedirs(os.path.dirname(os.path.abspath(GATE_LOG)), exist_ok=True)
        with _file_lock(GATE_LOG + ".lock"):
            with open(GATE_LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            with open(GATE_LOG, encoding="utf-8") as f:
                lines = f.readlines()
            if len(lines) > 2000:
                _atomic_write_text(GATE_LOG, "".join(lines[-1000:]))
    except OSError:
        pass
    return rec


def congestion_level():
    """(level, 状態の説明) を返す。読めない・level か updated_at が無い・
    updated_at が読めない・鮮度切れの時は level=None（段階不明。呼び出し
    側は非核を拒否する＝fail-closed）。鮮度を確かめられない状態の level
    を信じない。"""
    try:
        with open(CONGESTION_STATE, encoding="utf-8") as f:
            st = json.load(f)
    except Exception:
        return None, "状態ファイルが読めない"
    if not isinstance(st, dict):
        return None, "状態ファイルの形式が違う"
    level = st.get("level")
    if not isinstance(level, int) or isinstance(level, bool) or level not in CAPS:
        return None, "状態ファイルに level が無い・読めない"
    upd = st.get("updated_at")
    if not upd:
        return None, "状態ファイルに updated_at が無い（鮮度を確かめられない）"
    try:
        age = (now_local() - _parse_ts(upd)).total_seconds()
    except Exception:
        return None, "状態ファイルの updated_at が読めない（鮮度を確かめられない）"
    if age < -60:
        return None, f"状態の updated_at が未来（{int(-age)} 秒先。時計の後退の疑い）のため段階不明として扱う"
    if age > STATE_STALE_SEC:
        return None, f"状態が鮮度切れ（更新から {int(age)} 秒、見張り停止の疑い）"
    missing = st.get("host_sensors_missing")
    if missing:
        return None, f"見張りが必須のホスト計測を読めていない（{missing}）"
    return level, "ok"


def is_core_key(key):
    """--core の照合：核リストに載っているキーだけを核として認める。"""
    try:
        with open(CORE_KEYS_FILE, encoding="utf-8") as f:
            entries = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    except OSError:
        return False
    for e in entries:
        if e.endswith("*"):
            if key.startswith(e[:-1]):
                return True
        elif key == e:
            return True
    return False


# ---------------------------------------------------------------- スロット

def _slot_files():
    if not os.path.isdir(SLOTS_DIR):
        return []
    return [os.path.join(SLOTS_DIR, n) for n in sorted(os.listdir(SLOTS_DIR))
            if n.endswith(".json")]


def _read_slot(path):
    """自形式のスロットだけを読む。読めない・形式が違うファイルは None
    （＝掃除の対象にせず、数えもしない）。"""
    try:
        with open(path, encoding="utf-8") as f:
            slot = json.load(f)
        if not isinstance(slot, dict) or "key" not in slot or "started_at" not in slot:
            return None
        return slot
    except Exception:
        return None


def _pid_alive(pid):
    """PID の生存を返す。ESRCH（ProcessLookupError）のみ死亡確定とし、
    他利用者所有の EPERM や想定外の OSError は生存扱い（fail-closed：
    最大滞留時間／TTL に委ねる）で prune_slots と prune_queue を揃える。"""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True


def prune_slots():
    """死んだ PID・最大滞留時間超のスロットを除き、生きているスロット
    一覧を返す。除いたキーは action=sweep で判定ログへ残す。"""
    live = []
    for path in _slot_files():
        slot = _read_slot(path)
        if slot is None:
            continue
        try:
            pid = int(slot.get("pid") or 0)
            started = _parse_ts(slot["started_at"])
            alive = _pid_alive(pid)
            age = (now_local() - started).total_seconds()
        except Exception:
            continue
        if alive and age <= SLOT_MAX_AGE_SEC:
            live.append(slot)
            continue
        try:
            os.remove(path)
            log_gate({"action": "sweep", "key": slot.get("key"),
                      "reason": "pid が死んでいるか最大滞留時間を超過"})
        except OSError:
            pass
    return live


def slot_lock():
    """acquire の直列化（数え直し→書き込みを1つの臨界区間にする）。"""
    os.makedirs(SLOTS_DIR, exist_ok=True)
    fd = _open_lock_fd(os.path.join(SLOTS_DIR, ".lock"))
    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


# ---------------------------------------------------------------- 待ち列

def _key_fname(key):
    """キーからファイル名を作る。読める形の部分は人が眺めるためだけの
    もので、一意性は元のキーの SHA256 の先頭12桁が担う（スロットと
    同じ方式。置き換えだけだと a/b と a_b が同じ名前になる）。"""
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in key)[:64]
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return f"{safe}-{digest}.json"


def _legacy_fname(key):
    """旧版のファイル名（移行の間の後始末にだけ使う）。"""
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in key) + ".json"


def _remove_legacy(dirpath, key):
    """旧版の名前のファイルが、中身のキーまで一致する時だけ消す（同じ
    旧名を持つ別キーのものは消さない）。"""
    path = os.path.join(dirpath, _legacy_fname(key))
    try:
        with open(path, encoding="utf-8") as f:
            if json.load(f).get("key") == key:
                os.remove(path)
                return True
    except Exception:
        pass
    return False


def _queue_fname(qkey):
    return _key_fname(qkey)


def _gov_fname(key):
    return _key_fname(key)


def prune_queue():
    """失効した待ちを除き、生きている待ち列の一覧を返す。読みと消去は
    enqueue_wait・dequeue_wait と同じロックの中で行う（消す直前に同じ名前へ
    書き込まれた新しい待ちを消さないため）。"""
    live = []
    if not os.path.isdir(QUEUE_DIR):
        return live
    with _file_lock(os.path.join(QUEUE_DIR, ".lock")):
        for name in sorted(os.listdir(QUEUE_DIR)):
            if not name.endswith(".json"):
                continue
            path = os.path.join(QUEUE_DIR, name)
            try:
                with open(path, encoding="utf-8") as f:
                    ent = json.load(f)
                pid = ent.get("pid")
                if pid:
                    try:
                        pid_int = int(pid)
                    except (TypeError, ValueError):
                        pid_int = 0
                    if pid_int > 0 and not _pid_alive(pid_int):
                        # 依頼したプロセスが死んだ待ちは、TTL を待たずに失効
                        os.remove(path)
                        log_gate({"action": "sweep_queue", "key": ent.get("key"),
                                  "reason": "待ちの PID が死んでいる"})
                        continue
                exp = _parse_ts(ent["expires_at"])
                if exp > now_local() and int(ent.get("tier") or 0) in (1, 2, 3):
                    live.append(ent)
                    continue
                # 消す直前に読み直し、expires_at が変わっていたら（同じ名前へ
                # 新しい待ちが書き込まれていたら）消さない。読み直せない時も消さない。
                try:
                    with open(path, encoding="utf-8") as f:
                        ent2 = json.load(f)
                    if ent2.get("expires_at") != ent.get("expires_at"):
                        continue
                except Exception:
                    continue
                os.remove(path)
            except Exception:
                continue
    return live


def queue_counts(entries=None):
    counts = {1: 0, 2: 0, 3: 0}
    for ent in (entries if entries is not None else prune_queue()):
        tier = ent.get("tier")
        if tier in counts:
            counts[tier] += 1
    return counts


def higher_wait(tier, exclude_qkey=None, remote=False):
    """自分より上位（番号の小さい）区分の待ちを (件数, 最上位の区分) で返す。
    remote の待ちは remote 同士でのみ数え、箱の中の待ちは箱の中同士で
    数える（箱の外の上限待ちが、箱の中の仕事を塞がない）。"""
    if tier is None:
        return 0, None
    hits = [e for e in prune_queue()
            if isinstance(e.get("tier"), int) and e["tier"] < tier
            # 除くのは、この要求自身の待ち（同じ待ちのキーで、同じ区分）だけ。
            # 同じ待ちのキーでも区分の違う項目は別の要求の待ちであり、数える
            # （作業キーを共有した下位区分が、上位区分の待ちを飛ばさないため）。
            and not (e.get("key") == exclude_qkey and e.get("tier") == tier)
            and (e.get("load_class") == "remote") == remote]
    if not hits:
        return 0, None
    return len(hits), min(e["tier"] for e in hits)


def enqueue_wait(qkey, tier, deadline=None, ttl_min=None, pid=None, load_class=None):
    """待ち列へ登録する（同じキーは上書きで更新。ただし上位区分の生きている待ちは格下げしない）。失効は deadline 優先。"""
    os.makedirs(QUEUE_DIR, exist_ok=True)
    with _file_lock(os.path.join(QUEUE_DIR, ".lock")):
        _remove_legacy(QUEUE_DIR, qkey)
        at = now_local()
        # 同じ待ちのキーに、より上位（番号の小さい）区分の生きている待ちが
        # あれば上書きしない。下位区分の登録で、別の要求の上位区分の待ちを
        # 格下げしないためである（待ちの同一性は、待ちのキーと区分の組で見る）。
        cur_path = os.path.join(QUEUE_DIR, _queue_fname(qkey))
        try:
            with open(cur_path, encoding="utf-8") as f:
                cur = json.load(f)
            if (isinstance(cur.get("tier"), int) and cur["tier"] < tier
                    and _parse_ts(cur["expires_at"]) > at):
                log_gate({"action": "enqueue", "key": qkey, "tier": tier,
                          "reason": f"同じ待ちのキーに第{cur['tier']}区分の待ちがあるため上書きしない"})
                return dict(cur, kept_existing=True)
        except Exception:
            pass
        if deadline:
            try:
                exp = _parse_ts(deadline)
            except Exception:
                # 締めが読めない時は落とさず、TTL へ倒して登録し、記録を残す
                ttl = ttl_min if ttl_min is not None else QUEUE_DEFAULT_TTL_MIN
                exp = at + timedelta(minutes=ttl)
                log_gate({"action": "enqueue", "key": qkey,
                          "reason": "締めの時刻が読めないため TTL で登録した"})
        else:
            ttl = ttl_min if ttl_min is not None else QUEUE_DEFAULT_TTL_MIN
            exp = at + timedelta(minutes=ttl)
        ent = {"key": qkey, "tier": tier,
               "enqueued_at": at.isoformat(timespec="seconds"),
               "expires_at": exp.isoformat(timespec="seconds")}
        if pid:
            ent["pid"] = int(pid)
        ent["load_class"] = load_class or "local"
        path = os.path.join(QUEUE_DIR, _queue_fname(qkey))
        _atomic_write_text(path, json.dumps(ent, ensure_ascii=False))
        return ent


def dequeue_wait(qkey, tier=None):
    """待ち列から qkey の待ちを外す。tier を渡した時は、その区分の待ちだけを
    外す（許可された acquire が、同じ待ちのキーで並ぶ別の区分の要求、とくに
    上位区分の待ちを消さないため）。tier が無い時（dequeue コマンド）は、
    区分を問わず外す。"""
    with _file_lock(os.path.join(QUEUE_DIR, ".lock")):
        path = os.path.join(QUEUE_DIR, _queue_fname(qkey))
        existed = os.path.exists(path)
        if existed and tier is not None:
            try:
                with open(path, encoding="utf-8") as f:
                    existed = json.load(f).get("tier") == tier
            except Exception:
                existed = False
        if existed:
            try:
                os.remove(path)
            except OSError:
                existed = False
        if tier is None and _remove_legacy(QUEUE_DIR, qkey):
            existed = True
        return existed


# ------------------------------------------------------- ホールドと統治系

# read_hold が「有無・本文を確かめられない」時に合成する本文の印。
# この印のあるホールドには最長の打ち切りを当てない（確かめられるまで止める）。
_UNVERIFIED_HOLD_MARK = "gate_unverified_hold: yes"

def read_hold():
    """SURGE_HOLD の (有無, 本文, mtime) を返す。ファイルが在るのに本文が
    読めない場合は「ホールド無し」にせず、手動ホールドとして扱う本文を
    返す（fail-closed。存在が分かっているホールドを無いと読むと、手動
    ホールドが全ての判定で無視されてしまうため）。"""
    try:
        st = os.stat(SURGE_HOLD)
    except FileNotFoundError:
        # ホールドの不在を観測したら、初回観測の記録と読めない until の
        # 警告済み記録を空にする。同じ本文のホールドを後日に置き直した時、
        # 過去の初回観測を引き継いで置いた時点で既に打ち切り済みになる
        # （手動ホールドが黙って無効になる）こと、および「判定ログへ1行
        # 残す」警告が再び出なくなることを防ぐためである。
        with _hold_state_lock():
            stt = load_hold_state()
            changed = False
            if stt.get("manual_first_seen"):
                stt["manual_first_seen"] = {}
                changed = True
            if stt.get("manual_unparseable_warned"):
                stt["manual_unparseable_warned"] = []
                changed = True
            if changed:
                save_hold_state(stt)
        return False, "", None
    except OSError as e:
        # 有無を確かめられない場合（参照の失敗・経路異常等）は不在に倒さず、
        # 手動ホールドとして扱う（_stop_switch_on と同じ fail-closed）。
        # 不在を観測したわけではないため manual_first_seen および
        # manual_unparseable_warned も消さない。
        text = ("release: manual until 9999-12-31T23:59:59+00:00\n"
                f"stat_error: errno={e.errno}\n"
                f"{_UNVERIFIED_HOLD_MARK}\n"
                "状態を確認できないため、手動ホールドとして扱う（fail-closed）")
        return True, text, now_local()
    at = datetime.fromtimestamp(st.st_mtime, TZ)
    try:
        with open(SURGE_HOLD, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        # ファイルの同一性（inode と mtime）を本文に含め、別の機会に置かれた
        # 読めないホールドが、過去の初回観測時刻を引き継がないようにする。
        text = ("release: manual until 9999-12-31T23:59:59+00:00\n"
                f"file: ino={st.st_ino} mtime_ns={st.st_mtime_ns}\n"
                f"{_UNVERIFIED_HOLD_MARK}\n"
                "本文が読めないため、手動ホールドとして扱う（fail-closed）")
    return True, text, at


def _hold_fingerprint(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def load_hold_state():
    try:
        with open(HOLD_STATE, encoding="utf-8") as f:
            st = json.load(f)
        if isinstance(st, dict):
            return st
    except Exception:
        pass
    return {"last_auto_lift_at": None, "reinstall_streak": 0}


def save_hold_state(st):
    try:
        os.makedirs(os.path.dirname(HOLD_STATE), exist_ok=True)
        # 一時ファイル名はプロセスごとに一意にする（固定名だと同時書き
        # 込みで衝突する）
        tmp = HOLD_STATE + ".tmp.%d" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False)
        os.replace(tmp, HOLD_STATE)
    except OSError:
        pass


@contextlib.contextmanager
def _hold_state_lock():
    """HOLD_STATE の「読む→直す→書く」を直列化する flock。ロックが
    取れない環境ではロック無しで続ける（判定そのものは止めない）。"""
    fd = None
    try:
        os.makedirs(os.path.dirname(HOLD_STATE), exist_ok=True)
        fd = _open_lock_fd(HOLD_STATE + ".lock")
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


def hold_installed_at(text, mtime):
    """ホールドの設置時刻を返す。手動ホールド（manual until の印がある
    もの）については、ファイルの mtime ではなく「最初に観測した時刻」
    を、本文の指紋と対で状態ファイル（HOLD_STATE）へ記録して以後は
    そちらを使う。同じ本文のままファイルを書き直しても（mtime が
    変わっても）設置時刻は動かないため、打ち切り前・打ち切り後を問わず
    書き直しで延長されることはない。本文そのものが変われば別の指紋と
    して数え直す。ホールドの不在が観測された時、または自動解除
    （autolift）で改名された時に記録は空になり、その後の置き直しは
    新しいホールドとして数え直す。手動の印が無いホールドは mtime を
    返す。"""
    if mtime is None:
        return None
    if not _MANUAL_RE.search(text or ""):
        return mtime
    fp = _hold_fingerprint(text)
    with _hold_state_lock():
        st = load_hold_state()
        seen = st.get("manual_first_seen")
        if not isinstance(seen, dict):
            seen = {}
        if fp in seen:
            try:
                return _parse_ts(seen[fp])
            except Exception:
                pass
        # 記録するのは観測した現在時刻であり、ファイルの mtime ではない。
        # mtime は書き直し・置き方（touch・mv・cp -p 等）で動くため、
        # 手動ホールドの設置時刻や再観測の判定には使わない。
        obs = now_local()
        seen[fp] = obs.isoformat(timespec="seconds")
        if len(seen) > 8:
            for k in list(seen.keys())[:-8]:
                del seen[k]
        st["manual_first_seen"] = seen
        save_hold_state(st)
        return obs
    return mtime


def _warn_unparseable_manual_until(text):
    """manual until の時刻が読めないホールドを、指紋ごとに1回だけ
    判定ログへ残す（黙って自動解除の対象へ倒さないための記録）。"""
    fp = _hold_fingerprint(text)
    with _hold_state_lock():
        st = load_hold_state()
        warned = st.get("manual_unparseable_warned")
        if not isinstance(warned, list):
            warned = []
        if fp in warned:
            return
        warned.append(fp)
        st["manual_unparseable_warned"] = warned[-8:]
        save_hold_state(st)
    log_gate({"action": "manual_hold_unparseable_until",
              "fingerprint": fp,
              "note": "SURGE_HOLD の release: manual until の時刻が読めない"
                      "ため、打ち切り（初回観測＋最長）まで手動ホールド"
                      "として扱う"})


def manual_hold_until(text, installed_at):
    """本文に「release: manual until <ISO>」があるホールドの手動扱いの
    終了時刻を返す（設置から最長 MANUAL_HOLD_MAX_SEC で打ち切る。
    設置時刻は hold_installed_at が返す初回観測時刻であり、書き直し
    では延びない）。手動扱いでなければ None、期限を過ぎていれば過去
    の時刻を返す（呼び出し側で現在と比較）。until の時刻が読めない
    時（日付だけの値を含む）は、判定ログへ1行残し、打ち切りまで
    手動扱いとして返す（手動の印があるのに自動扱いへ落とさない）。"""
    if installed_at is None:
        return None
    m = _MANUAL_RE.search(text or "")
    if not m:
        return None
    if _UNVERIFIED_HOLD_MARK in (text or "").splitlines():
        # 有無・本文を確かめられないホールド（read_hold の合成本文）には
        # 最長の打ち切りを当てない。確かめられるようになるまで手動
        # ホールドとして止め続ける（fail-closed）。
        return _parse_ts("9999-12-31T23:59:59+00:00")
    cap = installed_at + timedelta(seconds=MANUAL_HOLD_MAX_SEC)
    token = m.group(1)
    if "T" not in token:
        # 日付だけの値は当日0時として読めてしまい、手動扱いが黙って早く
        # 終わる。読めない値として扱い、打ち切りまで手動として倒す。
        _warn_unparseable_manual_until(text)
        return cap
    try:
        until = _parse_ts(token)
    except Exception:
        _warn_unparseable_manual_until(text)
        return cap
    return min(until, cap)


def _deadline_within(deadline, sec):
    """締め（ISO時刻）が未来で、かつ残り sec 秒以内かを返す。
    締めが無い・読めない・既に期限切れの時は False（通し分けでは
    「間際ではない」側に倒す）。"""
    if not deadline:
        return False
    try:
        dl = _parse_ts(deadline)
    except Exception:
        return False
    rem = (dl - now_local()).total_seconds()
    return 0 < rem <= sec


def governance_registered(key):
    """統治系の登録先に、作業キー key そのものの生きている登録があるかを
    返す。待ちのキー（qkey）は呼び出し側が自由に渡せる値のため照合に
    使わない（未登録の作業キーが、登録済みのキーを qkey として借りて
    免除を得る経路を塞ぐ）。統治系は待ち列に入らないため、qkey で照合
    する用途は無い。読みと失効した登録の消去は、登録・解除（cmd_govern・
    cmd_ungovern）と同じロックの中で行う（消す直前に更新された登録を
    消さないため）。"""
    if not key or not os.path.isdir(GOV_DIR):
        return False
    with _file_lock(os.path.join(GOV_DIR, ".lock")):
        for name in os.listdir(GOV_DIR):
            if not name.endswith(".json"):
                continue  # .lock や一時ファイルは登録ではない
            path = os.path.join(GOV_DIR, name)
            try:
                with open(path, encoding="utf-8") as f:
                    ent = json.load(f)
                exp = _parse_ts(ent["expires_at"])
                if exp <= now_local():
                    os.remove(path)
                    continue
                if ent.get("key") == key:
                    return True
            except Exception:
                continue
    return False


def required_window_min(hold_installed):
    """このホールドの自動解除に要する回復窓（分）を返す。
    既定は都度評価（窓 0）。前回の自動解除から REINSTALL_WINDOW_SEC
    （既定は見張りの周期の20倍。周期3分なら60分）以内に再設置された
    ホールドに限り持続の窓を課す：初回は見張りの周期の10倍（周期3分
    なら30分）、以後は連続するたびに倍にし、上限は見張りの周期の40倍
    （周期3分なら120分＝約2時間）。間隔が空いた再設置では都度評価
    （窓 0）へ戻る。(窓, 連続回数) を返す。"""
    st = load_hold_state()
    last = st.get("last_auto_lift_at")
    if not last or hold_installed is None:
        return 0, 0
    try:
        last_dt = _parse_ts(last)
    except Exception:
        return 0, 0
    gap = (hold_installed - last_dt).total_seconds()
    if gap < 0 or gap > REINSTALL_WINDOW_SEC:
        return 0, 0
    streak = int(st.get("reinstall_streak") or 0) + 1
    cycles = min(REINSTALL_BASE_CYCLES * (2 ** (streak - 1)), REINSTALL_MAX_CYCLES)
    win_min = max(1, round(WATCH_INTERVAL_SEC * cycles / 60))
    return win_min, streak


# ---------------------------------------------------------------- 判定

def evaluate_gate(core=False, key="", tier=None, qkey=None, load_class=None,
                  governance=False, deadline=None):
    """(許可か, 理由, 段階, 上限, 非核の使用中数, 追加情報) を返す。
    判定順序はファイル冒頭のコメントが正本。"""
    level, level_note = congestion_level()
    slots = prune_slots()
    used = sum(1 for s in slots if not s.get("core") and not s.get("governance")
               and s.get("load_class") != "remote")
    used_remote = sum(1 for s in slots
                      if not s.get("core") and not s.get("governance")
                      and s.get("load_class") == "remote")
    extra = {"load_class": load_class, "governance": False}
    if core and is_core_key(key):
        return True, "核リストに載っている核の仕事（常に通す）", level, None, used, extra
    # リストに無い --core は自己申告として扱わず、以下は非核として進む
    hold_exists, hold_text, hold_at = read_hold()
    hold_installed = hold_installed_at(hold_text, hold_at) if hold_exists else None
    manual_until = manual_hold_until(hold_text, hold_installed) if hold_exists else None
    manual_active = manual_until is not None and manual_until > now_local()
    extra["manual_hold"] = bool(manual_active)
    if governance:
        if not governance_registered(key):
            extra["unregistered_governance_claim"] = True
            return (False,
                    "未登録の統治系の申告（登録が無い）ため拒否",
                    level, 0, used, extra)
        extra["governance"] = True
        if _stop_switch_on():
            return False, "停止スイッチ（GLOBAL_STOP）がある", level, 0, used, extra
        if manual_active:
            return False, "手動ホールドが有効なため統治系も止める", level, 0, used, extra
        if level is None:
            return False, f"混雑の段階が不明（{level_note}）。安全側に倒して拒否", level, 0, used, extra
        if level >= 3:
            return False, "統治系でも level 3 では止める", level, 0, used, extra
        return True, "統治系（登録済み）は停止スイッチ・手動ホールド・level 3・段階不明の時を除いて通す", level, None, used, extra
    if _stop_switch_on():
        return False, "停止スイッチ（GLOBAL_STOP）がある", level, 0, used, extra
    if load_class == "remote":
        # remote は箱の中の段階では止めない。段階が不明（見張りの停止・
        # 状態の鮮度切れ）の時も、箱の中の事情では止めない。止めるのは
        # 停止スイッチ（上で判定済み）と手動ホールドだけであり、本数の
        # 上限は提供元の同時実行の上限（GATE_REMOTE_CAP）に従う。
        # 上限がある時は、remote 同士で上位区分の待ちを効かせる。
        if manual_active:
            return (False,
                    f"SURGE_HOLD が手動ホールドとして置かれている（manual until {manual_until.isoformat(timespec='seconds')}）",
                    level, 0, used, extra)
        if REMOTE_CAP is not None:
            eff_tier = tier if tier is not None else 3
            n, top = higher_wait(eff_tier, exclude_qkey=qkey, remote=True)
            if n:
                self_label = f"第{tier}区分" if tier is not None else "区分の印が無い仕事（第3区分相当）"
                return (False,
                        f"上位区分（第{top}区分）の remote の待ちが {n} 件あるため、{self_label}は開始しない",
                        level, REMOTE_CAP, used, extra)
        if REMOTE_CAP is not None and used_remote >= REMOTE_CAP:
            return (False,
                    f"remote 区分の上限 {REMOTE_CAP}（提供元の同時実行の上限）に達している（使用中 {used_remote}）",
                    level, REMOTE_CAP, used, extra)
        return (True,
                f"remote 区分は箱の中の段階では止めない（提供元の上限 {REMOTE_CAP if REMOTE_CAP is not None else 'なし'}、使用中 {used_remote}）",
                level, REMOTE_CAP, used, extra)
    if level is None:
        return False, f"混雑の段階が不明（{level_note}）。安全側に倒して拒否", level, 0, used, extra
    if hold_exists:
        if manual_active:
            return (False,
                    f"SURGE_HOLD が手動ホールドとして置かれている（manual until {manual_until.isoformat(timespec='seconds')}）",
                    level, 0, used, extra)
        # 自動解除の対象のホールド：保持中でも区分によって通す
        # （remote は上の早期分岐で判定済み）
        if load_class == "heavy":
            return False, "heavy 区分は SURGE_HOLD の保持中は通さない", level, 0, used, extra
        if tier == 2:
            if not _deadline_within(deadline, TIER2_DEADLINE_SEC):
                return False, "第2区分は締めまで2時間以内でない（未指定・読めない・2時間超または期限切れ）ため SURGE_HOLD の保持中は止める", level, 0, used, extra
        elif tier != 1:
            return False, "SURGE_HOLD が置かれている（自動解除の対象。第3区分と無印は保持中は止める）", level, 0, used, extra
        # 第1区分と、締めまで2時間以内の第2区分は、ホールドの分岐では
        # 許可で返さず、このまま通常の判定（段階の上限・上位区分の
        # 待ち）へ進める。ホールドがある時だけ上限が外れる逆転
        # （ホールドが無い時より緩くなる）を防ぐためであり、通し分け
        # の対象であることは追加情報へ残す。
        extra["hold_pass_through"] = True
    cap = CAPS.get(level, 0)
    eff_tier = tier if tier is not None else 3
    n, top = higher_wait(eff_tier, exclude_qkey=qkey)
    if n:
        self_label = f"第{tier}区分" if tier is not None else "区分の印が無い仕事（第3区分相当）"
        return False, f"上位区分（第{top}区分）の待ちが {n} 件あるため、{self_label}は開始しない", level, cap, used, extra
    if used >= cap:
        return False, f"混雑 level {level} の非核上限 {cap} に達している（使用中 {used}）", level, cap, used, extra
    return True, f"level {level} の上限 {cap} の内側（使用中 {used}）", level, cap, used, extra


def _gate_kwargs(args):
    return {"core": args.core, "key": args.key, "tier": args.tier,
            "qkey": args.qkey or args.key, "load_class": args.load_class,
            "governance": args.governance, "deadline": args.deadline}


def cmd_check(args):
    ok, reason, level, cap, used, extra = evaluate_gate(**_gate_kwargs(args))
    out = {"action": "check", "key": args.key,
           "core": args.core and is_core_key(args.key), "tier": args.tier,
           "qkey": args.qkey or args.key, "allow": ok,
           "reason": reason, "level": level, "cap": cap,
           "noncore_running": used, **extra}
    log_gate(out)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if ok else 3


def cmd_acquire(args):
    qkey = args.qkey or args.key
    pid_inferred = False
    inferred_pid = None
    lock_fd = slot_lock()
    try:
        ok, reason, level, cap, used, extra = evaluate_gate(**_gate_kwargs(args))
        eff_core = args.core and is_core_key(args.key)
        out = {"action": "acquire", "key": args.key, "core": eff_core,
               "tier": args.tier, "qkey": qkey, "allow": ok,
               "reason": reason, "level": level, "cap": cap,
               "noncore_running": used, **extra}
        if ok:
            run_id = uuid.uuid4().hex[:12]
            digest = hashlib.sha256(args.key.encode("utf-8")).hexdigest()[:12]
            fname = f"{digest}-{run_id}.json"
            if args.pid:
                slot_pid = args.pid
            else:
                slot_pid = os.getppid()
                pid_inferred = True
                inferred_pid = slot_pid
            slot = {"key": args.key, "core": eff_core, "tier": args.tier,
                    "load_class": args.load_class,
                    "governance": bool(extra.get("governance")),
                    "run_id": run_id,
                    "pid": slot_pid,
                    "started_at": now_local().isoformat(timespec="seconds")}
            _atomic_write_text(os.path.join(SLOTS_DIR, fname), json.dumps(slot, ensure_ascii=False))
            out["slot"] = fname
            out["run_id"] = run_id
            if pid_inferred:
                out["pid_inferred"] = True
            if not eff_core and args.tier is not None:
                out["dequeued"] = dequeue_wait(qkey, tier=args.tier)
        elif (not eff_core and args.tier is not None
              and not extra.get("unregistered_governance_claim")
              and not extra.get("governance")):
            out["queued"] = enqueue_wait(qkey, args.tier,
                                         deadline=args.deadline,
                                         ttl_min=args.ttl_min,
                                         pid=args.wait_pid,
                                         load_class=args.load_class)
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)
    log_gate(out)
    if pid_inferred:
        print(
            f"警告: acquire で --pid が省略されたため親 PID ({inferred_pid}) を推定して記録した。"
            "コマンド置換で呼ぶと一時サブシェルの PID になりスロットが即消滅しうるため --pid $$ を明示すること",
            file=sys.stderr,
        )
    print(json.dumps(out, ensure_ascii=False))
    return 0 if ok else 3


def cmd_release(args):
    """スロットの解放。--run-id があればその1件だけを、--pid があれば
    そのキーとその PID のものだけを消す。どちらも無い時は、そのキーの
    スロットが1件だけの時に限って消す。2件以上ある時は、どれが自分の
    ものか決められないため消さず、ambiguous を返す（消し過ぎると上限を
    超えて通る。消さなかった分は、実行本体の終了後に PID の掃除で
    除かれる）。数え直しと消去は acquire と同じロックの中で行う。"""
    lock_fd = slot_lock()
    try:
        mine = []
        for path in _slot_files():
            slot = _read_slot(path)
            if slot is None or slot.get("key") != args.key:
                continue
            if args.run_id and slot.get("run_id") != args.run_id:
                continue
            if args.pid and int(slot.get("pid") or 0) != args.pid:
                continue
            mine.append(path)
        ambiguous = (not args.run_id and not args.pid and len(mine) > 1)
        removed = 0
        if not ambiguous:
            for path in mine:
                try:
                    os.remove(path)
                    removed += 1
                except OSError:
                    pass
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)
    out = {"action": "release", "key": args.key, "run_id": args.run_id,
           "pid": args.pid, "released": removed > 0, "count": removed,
           "ambiguous": ambiguous}
    if ambiguous:
        out["note"] = ("同じキーのスロットが複数あるため解放しなかった。"
                       "--run-id（acquire の出力）で解放すること")
    log_gate(out)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_tiercheck(args):
    """停止フラグ・停止スイッチと上位区分の待ちだけを見る判定
    （上限は見ない）。手動ホールドは全区分を止める。自動
    ホールドは第3区分を止め、第2区分は締め（--deadline）まで
    2時間以内でなければ止める。第1区分はホールドでは止めない。
    段階そのものは判定しないが、段階不明と level 3 の時は全区分を
    止める（fail-closed と全拒否の段階を、開始時チェック単独でも
    すり抜けさせないため）。"""
    level, level_note = congestion_level()
    if level is None:
        ok, reason = False, f"混雑の段階が不明（{level_note}）。安全側に倒して拒否"
    elif level >= 3:
        ok, reason = False, "level 3 のため全区分を止める"
    elif _stop_switch_on():
        ok, reason = False, "停止スイッチ（GLOBAL_STOP）がある"
    else:
        hold_reason = None
        hold_exists, hold_text, hold_at = read_hold()
        if hold_exists:
            installed = hold_installed_at(hold_text, hold_at)
            manual_until = manual_hold_until(hold_text, installed)
            if manual_until is not None and manual_until > now_local():
                hold_reason = (f"SURGE_HOLD が手動ホールドとして置かれている"
                               f"（manual until {manual_until.isoformat(timespec='seconds')}）")
            elif args.tier == 3:
                hold_reason = "SURGE_HOLD（自動解除の対象）の保持中は第3区分を止める"
            elif args.tier == 2 and not _deadline_within(args.deadline, TIER2_DEADLINE_SEC):
                hold_reason = "第2区分は締めまで2時間以内でない（未指定・読めない・2時間超または期限切れ）ため SURGE_HOLD の保持中は止める"
        if hold_reason is not None:
            ok, reason = False, hold_reason
        else:
            n, top = higher_wait(args.tier, exclude_qkey=args.qkey)
            if n:
                ok, reason = False, f"上位区分（第{top}区分）の待ちが {n} 件あるため、第{args.tier}区分は開始しない"
            else:
                ok, reason = True, f"第{args.tier}区分より上位の待ちはない"
    out = {"action": "tiercheck", "tier": args.tier, "qkey": args.qkey,
           "allow": ok, "reason": reason}
    log_gate(out)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if ok else 3


def cmd_enqueue(args):
    ent = enqueue_wait(args.key, args.tier, deadline=args.deadline,
                       ttl_min=args.ttl_min, pid=args.pid,
                       load_class=args.load_class)
    out = {"action": "enqueue", "queued": ent}
    log_gate(out)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_dequeue(args):
    out = {"action": "dequeue", "key": args.key, "dequeued": dequeue_wait(args.key)}
    log_gate(out)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_queuestatus(args):
    entries = prune_queue()
    out = {"queue_counts": {str(k): v for k, v in queue_counts(entries).items()},
           "queue": entries}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def cmd_status(args):
    level, level_note = congestion_level()
    slots = prune_slots()
    entries = prune_queue()
    hold_exists, hold_text, hold_at = read_hold()
    hold_installed = hold_installed_at(hold_text, hold_at) if hold_exists else None
    manual_until = (manual_hold_until(hold_text, hold_installed)
                    if hold_exists else None)
    out = {"level": level, "level_note": level_note,
           "cap": CAPS.get(level) if level is not None else None,
           "remote_cap": REMOTE_CAP,
           "surge_hold": hold_exists,
           "manual_hold": bool(manual_until and manual_until > now_local()),
           "manual_until": (manual_until.isoformat(timespec="seconds")
                            if manual_until else None),
           "stop_switch": _stop_switch_on(),
           "slots": slots,
           "noncore_running": sum(1 for s in slots
                                  if not s.get("core") and not s.get("governance")
                                  and s.get("load_class") != "remote"),
           "remote_running": sum(1 for s in slots
                                 if not s.get("core") and not s.get("governance")
                                 and s.get("load_class") == "remote"),
           "queue_counts": {str(k): v for k, v in queue_counts(entries).items()},
           "queue": entries}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


# ---------------------------------------------------------------- 再開判定

def _current_load5():
    try:
        with open("/proc/loadavg") as f:
            return float(f.read().split()[1])
    except Exception:
        return None


def _current_mem_pct():
    try:
        total = avail = None
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    total = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    avail = int(line.split()[1])
        return avail * 100 // total if total and avail is not None else None
    except Exception:
        return None


def _congestion_entries():
    """congestion.log の全記録を時刻つきで返す（古い順）。"""
    entries = []
    try:
        with open(CONGESTION_LOG, encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                    rec["_ts"] = _parse_ts(rec["ts"])
                except Exception:
                    continue
                entries.append(rec)
    except OSError:
        pass
    return entries


def resume_check(ignore_hold=False, window_min=0):
    """再開条件の判定（標本の扱いは冒頭のコメントが正本）。
    window_min <= 0 の時は都度評価（既定：最新の判定記録の level <= 1、
    現在の load5、現在の MemAvailable で判定し、過去の窓の持続は求めない）。
    window_min > 0 の時は、窓の中の全ての判定記録が level <= 1 で、窓に
    期待される標本数の半分以上がそろっていること（および現在の load5・
    MemAvailable）を求める。
    返り値: (合格か, 理由のリスト, 追加情報)。"""
    at = now_local()
    reasons = []
    mem_reasons = []
    # 現在状態（congestion_state.json）の段階と鮮度も必ず確認する。
    # 見張りが congestion.log 追記前に autolift を呼んだ回（level 2/3 昇格直後）や、
    # 見張り停止・状態欠損時に fail-open させないため。
    cur_level, cur_level_note = congestion_level()
    if cur_level is None:
        reasons.append(f"現在の混雑段階が不明（{cur_level_note}）")
    elif cur_level > 1:
        reasons.append(f"現在の混雑段階が level {cur_level}（>1）")
    entries = _congestion_entries()
    # 判定ログ直近標本の不在・鮮度切れは見張り停止の疑いであり、メモリ救済の対象外
    if not entries:
        reasons.append("congestion.log の記録が無い")
    else:
        if (at - entries[-1]["_ts"]).total_seconds() > STATE_STALE_SEC:
            reasons.append(f"congestion.log の直近の標本が {STATE_STALE_SEC} 秒より古い（見張り停止の疑い）")
        if (entries[-1]["_ts"] - at).total_seconds() > 60:
            reasons.append("congestion.log の直近の標本が未来の時刻で記録されている（時計の後退の疑い）")
    win = []
    point_in_time = window_min <= 0
    if point_in_time:
        if entries:
            latest = entries[-1]
            lv = latest.get("level")
            if not isinstance(lv, int) or isinstance(lv, bool) or lv not in CAPS:
                reasons.append(f"最新の記録（{latest.get('ts')}）に有効な level が無い（{lv!r}）")
            elif lv > 1:
                reasons.append(f"最新の記録（{latest.get('ts')}）が level {lv}（>1）")
    else:
        win = [r for r in entries if (at - r["_ts"]).total_seconds() <= window_min * 60]
        expected = max(1, (window_min * 60) // WATCH_INTERVAL_SEC)
        min_samples = max(1, (expected + 1) // 2)
        if len(win) < min_samples:
            reasons.append(
                f"直近{window_min}分の congestion 記録が {len(win)} 件しかない"
                f"（期待標本数 {expected} の半分以上＝{min_samples} 件以上で持続とみなす）"
            )
        else:
            span = (at - win[0]["_ts"]).total_seconds()
            if min_samples >= 2 and span < window_min * 60 * 0.8:
                reasons.append(f"記録の覆う範囲が {span:.0f} 秒で、{window_min}分の持続を確認できない")
            for rec in win:
                lv = rec.get("level")
                if not isinstance(lv, int) or isinstance(lv, bool) or lv not in CAPS:
                    reasons.append(f"{rec['ts']} の記録に有効な level が無い（{lv!r}）")
                    break
                if lv > 1:
                    reasons.append(f"{rec['ts']} の記録が level {lv}（>1）")
                    break
    # load5 は現在の実測で見る
    cur5 = _current_load5()
    if cur5 is None or cur5 >= RESUME_LOAD5_MAX:
        reasons.append(f"現在の load5 が {cur5}（>={RESUME_LOAD5_MAX} または不明）")
    # MemAvailable は現在の実測で見る。読めない計測は「低い」の実測ではない
    # ので、メモリだけの救済の対象にせず、免除できない理由にする（計測が
    # 読めない回は閉じる側。見張りの host_sensors_missing と同じ扱い）。
    cur_pct = _current_mem_pct()
    if cur_pct is None:
        reasons.append(f"現在の MemAvailable が読めない（下限 {RESUME_MEM_MIN_PCT}% 以上かを確かめられない）")
    elif cur_pct < RESUME_MEM_MIN_PCT:
        mem_reasons.append(f"現在の MemAvailable が {cur_pct}%（<{RESUME_MEM_MIN_PCT}%）")
    info = {"entries_in_window": 0 if point_in_time else len(win),
            "window_min": 0 if point_in_time else window_min,
            "point_in_time": point_in_time,
            "ignore_hold": ignore_hold}
    if mem_reasons and not reasons:
        # メモリだけが理由なら、level 0 が見張りの周期の20回分（周期3分なら60分。
        # 課された窓が長ければ窓の長さ）続いていれば救済する。ただし救済は
        # 停止フラグの自動解除の判定（ignore_hold=True）の時だけ有効とする。
        # キューの解禁判定には効かせない（メモリの対処と対で使う前提の判断）。
        if not ignore_hold:
            info["memory_only_fallback"] = False
            info["memory_fallback_scope"] = ("救済は resumecheck "
                                             "--ignore-hold（自動解除の"
                                             "判定）でのみ有効")
        else:
            fallback_min = max(1, round(WATCH_INTERVAL_SEC * MEM_FALLBACK_CYCLES / 60))
            need = max(fallback_min, 0 if point_in_time else window_min)
            win0 = [r for r in entries if (at - r["_ts"]).total_seconds() <= need * 60]
            expected0 = max(1, (need * 60) // WATCH_INTERVAL_SEC)
            min_samples0 = max(1, (expected0 + 1) // 2)
            span0 = (at - win0[0]["_ts"]).total_seconds() if win0 else 0
            if (cur_level == 0 and len(win0) >= min_samples0
                    and (min_samples0 < 2 or span0 >= need * 60 * 0.8)
                    and all(isinstance(r.get("level"), int)
                            and not isinstance(r.get("level"), bool)
                            and r.get("level") == 0 for r in win0)):
                info["memory_only_fallback"] = True
                info["memory_reasons_waived"] = mem_reasons
                mem_reasons = []
            else:
                info["memory_only_fallback"] = False
    reasons += mem_reasons
    hold_exists, hold_text, hold_at = read_hold()
    hold_installed = hold_installed_at(hold_text, hold_at) if hold_exists else None
    manual_until = manual_hold_until(hold_text, hold_installed) if hold_exists else None
    info["manual_hold"] = bool(manual_until and manual_until > at)
    info["manual_until"] = (manual_until.isoformat(timespec="seconds")
                            if manual_until else None)
    if hold_exists and not ignore_hold:
        reasons.append("SURGE_HOLD が置かれている（解除が先）")
    if _stop_switch_on():
        reasons.append("停止スイッチ（GLOBAL_STOP）がある（再開してもゲートは拒否する）")
    return not reasons, reasons, info


def cmd_resumecheck(args):
    win = 0 if args.window_min is None else max(0, args.window_min)
    ok, reasons, info = resume_check(ignore_hold=args.ignore_hold,
                                     window_min=win)
    out = {"action": "resumecheck", "resume_ok": ok, "reasons": reasons,
           **info,
           "note": "再開しても level 1 の上限までの範囲で、点検を付けながら再投入する（reference/howto/priority-tiered-resume.md・reference/howto/surge-and-local-stop-flag.md の作法）"}
    log_gate(out)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if ok else 3


# ------------------------------------------------------- 統治系の登録・解除

def cmd_govern(args):
    os.makedirs(GOV_DIR, exist_ok=True)
    with _file_lock(os.path.join(GOV_DIR, ".lock")):
        _remove_legacy(GOV_DIR, args.key)
        at = now_local()
        ttl = args.ttl_min if args.ttl_min is not None else GOV_DEFAULT_TTL_MIN
        ent = {"key": args.key,
               "registered_at": at.isoformat(timespec="seconds"),
               "expires_at": (at + timedelta(minutes=ttl)).isoformat(timespec="seconds")}
        path = os.path.join(GOV_DIR, _gov_fname(args.key))
        _atomic_write_text(path, json.dumps(ent, ensure_ascii=False))
    out = {"action": "govern", "registered": ent}
    log_gate(out)
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_ungovern(args):
    with _file_lock(os.path.join(GOV_DIR, ".lock")):
        path = os.path.join(GOV_DIR, _gov_fname(args.key))
        existed = os.path.exists(path)
        if existed:
            try:
                os.remove(path)
            except OSError:
                existed = False
        if _remove_legacy(GOV_DIR, args.key):
            existed = True
    out = {"action": "ungovern", "key": args.key, "removed": existed}
    log_gate(out)
    print(json.dumps(out, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------- 自動解除

def cmd_autolift(args):
    """SURGE_HOLD の自動解除（見張りの各回から呼ばれる）。手動ホールド
    は解除しない。通過したら改名して記録する。終了コードは解除の
    有無によらず 0。"""
    at = now_local()
    hold_exists, hold_text, hold_at = read_hold()
    out = {"action": "autolift", "lifted": False}
    if not hold_exists:
        out["reason"] = "SURGE_HOLD は無い"
        print(json.dumps(out, ensure_ascii=False))
        return 0
    manual_until = manual_hold_until(
        hold_text, hold_installed_at(hold_text, hold_at))
    if manual_until is not None and manual_until > at:
        out["reason"] = (f"手動ホールド（manual until "
                         f"{manual_until.isoformat(timespec='seconds')}）のため解除しない")
        out["manual_until"] = manual_until.isoformat(timespec="seconds")
        log_gate(out)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    window_min, streak = required_window_min(hold_at)
    out["required_window_min"] = window_min
    out["reinstall_streak"] = streak
    ok, reasons, info = resume_check(ignore_hold=True, window_min=window_min)
    out["resume_ok"] = ok
    out["reasons"] = reasons
    out.update({k: v for k, v in info.items()
                if k not in ("ignore_hold", "manual_hold", "manual_until")})
    if not ok:
        out["reason"] = "再開条件を満たさないため解除しない"
        log_gate(out)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    dest = SURGE_HOLD + at.strftime(".lifted_%y%m%d_%H%M_auto")
    if os.path.exists(dest):
        dest = SURGE_HOLD + at.strftime(".lifted_%y%m%d_%H%M%S_auto")
    # 読み直し・照合・改名を、ホールドを書き換える側（surge_hold.sh の
    # on・on-manual・off）と同じロックの中で行う。判定に使った本文と
    # 改名直前の本文が違えば（手動ホールド等へ置き換わっていれば）改名
    # しない。ロックを守る書き手の置き換えを改名で動かすことが無くなり、
    # 戻すまでの間にホールドが無く見える隙間も生じない。
    replaced = False
    rename_err = None
    with _file_lock(HOLD_LOCK):
        try:
            with open(SURGE_HOLD, encoding="utf-8") as f:
                current = f.read()
        except OSError:
            current = None
        if current is None or _hold_fingerprint(current) != _hold_fingerprint(hold_text):
            replaced = True
        else:
            try:
                os.rename(SURGE_HOLD, dest)
            except OSError as e:
                rename_err = e
    if replaced:
        out["reason"] = "判定中にホールドが置き換わった（または読み直せない）ため解除しない"
        log_gate(out)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if rename_err is not None:
        out["reason"] = f"改名に失敗した: {rename_err}"
        log_gate(out)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    # ロックを通らずに直接書き換えられた場合の保険として、改名した中身を
    # 確かめ、判定した本文と違えば戻す。
    try:
        with open(dest, encoding="utf-8") as f:
            moved = f.read()
    except OSError:
        moved = hold_text
    if _hold_fingerprint(moved) != _hold_fingerprint(hold_text):
        try:
            os.link(dest, SURGE_HOLD)  # 既存を上書きしない形で戻す
            os.remove(dest)
        except OSError:
            pass
        out["reason"] = "判定中にホールドが置き換わったため解除しない"
        log_gate(out)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    out["lifted"] = True
    out["lifted_to"] = dest
    with _hold_state_lock():
        st = load_hold_state()
        st["last_auto_lift_at"] = at.isoformat(timespec="seconds")
        st["reinstall_streak"] = streak
        # 自動解除で SURGE_HOLD を改名した時点で、手動ホールドの初回観測記録と
        # 読めない until の警告済み記録も空にする（次の不在観測前に同一本文で
        # 再設置されても旧記録を引き継がない）。
        st["manual_first_seen"] = {}
        st["manual_unparseable_warned"] = []
        save_hold_state(st)
    log_gate(out)
    try:
        os.makedirs(os.path.dirname(EVENT_LOG), exist_ok=True)
        with open(EVENT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(
                {"ts": at.isoformat(timespec="seconds"),
                 "event": "surge_hold_auto_lifted",
                 "note": (f"SURGE_HOLD を自動解除した（resumecheck --ignore-hold 通過、"
                          f"{'都度評価' if window_min == 0 else f'窓 {window_min} 分'}）。"
                          f"改名先: {os.path.basename(dest)}")},
                ensure_ascii=False) + "\n")
    except OSError:
        pass
    print(json.dumps(out, ensure_ascii=False))
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "acquire"):
        p = sub.add_parser(name)
        p.add_argument("--key", required=True)
        p.add_argument("--core", action="store_true")
        p.add_argument("--tier", type=int, choices=[1, 2, 3], default=None)
        p.add_argument("--qkey", default=None)
        p.add_argument("--load-class", choices=["remote", "local", "heavy"],
                       default=None)
        p.add_argument("--governance", action="store_true")
        p.add_argument("--deadline", default=None)
        if name == "acquire":
            p.add_argument(
                "--pid", type=int, default=None,
                help="実行本体の PID（コマンド置換で呼ぶ場合は --pid $$ の明示が実質必須。"
                     "省略時は親 PID を推定し stderr 警告と出力 JSON の pid_inferred: true を出す）",
            )
            p.add_argument("--ttl-min", type=float, default=None)
            p.add_argument("--wait-pid", type=int, default=None)
    p = sub.add_parser("release")
    p.add_argument("--key", required=True)
    p.add_argument("--run-id", default=None)
    p.add_argument("--pid", type=int, default=None)
    p = sub.add_parser("tiercheck")
    p.add_argument("--tier", type=int, choices=[1, 2, 3], required=True)
    p.add_argument("--qkey", default=None)
    p.add_argument("--deadline", default=None)
    p = sub.add_parser("enqueue")
    p.add_argument("--key", required=True)
    p.add_argument("--tier", type=int, choices=[1, 2, 3], required=True)
    p.add_argument("--deadline", default=None)
    p.add_argument("--ttl-min", type=float, default=None)
    p.add_argument("--pid", type=int, default=None)
    p.add_argument("--load-class", choices=["remote", "local", "heavy"],
                   default=None)
    p = sub.add_parser("dequeue")
    p.add_argument("--key", required=True)
    sub.add_parser("queuestatus")
    sub.add_parser("status")
    p = sub.add_parser("resumecheck")
    p.add_argument("--ignore-hold", action="store_true")
    p.add_argument("--window-min", type=int, default=None)
    sub.add_parser("autolift")
    p = sub.add_parser("govern")
    p.add_argument("--key", required=True)
    p.add_argument("--ttl-min", type=float, default=None)
    p = sub.add_parser("ungovern")
    p.add_argument("--key", required=True)
    args = ap.parse_args()
    return {"check": cmd_check, "acquire": cmd_acquire, "release": cmd_release,
            "tiercheck": cmd_tiercheck, "enqueue": cmd_enqueue,
            "dequeue": cmd_dequeue, "queuestatus": cmd_queuestatus,
            "status": cmd_status, "resumecheck": cmd_resumecheck,
            "autolift": cmd_autolift, "govern": cmd_govern,
            "ungovern": cmd_ungovern}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
