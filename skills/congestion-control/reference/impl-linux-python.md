# Linux＋Python 参照実装ガイド（`congestion-control`）

> **位置づけ**：以下は、**Linux（`/proc`）＋Python 3.11 以上（標準ライブラリのみ）＋既存の軽量資源見張り**という環境における **一つの参照実装例** である。OS や実行環境に依存しない設計原理と運用パターンは [`reference/howto/`](howto/) 配下の各単位に分離しており、macOS・Windows・クラウド実行や別の言語・スケジューラを使う環境では、各 how_to 単位の原則だけを自環境の手段へ当てて使える。本文中で使う基本用語の定義は [`SKILL.md`](../SKILL.md)、S0〜S6・段階（level）は [`howto/early-detection-and-levels.md`](howto/early-detection-and-levels.md)、核・非核・負荷区分は [`howto/concurrency-gate-and-classes.md`](howto/concurrency-gate-and-classes.md)、第1〜第3区分は [`howto/priority-tiered-resume.md`](howto/priority-tiered-resume.md) を参照。

---

## 1. 動作前提

- **Linux ホスト**（`/proc/loadavg`、`/proc/meminfo`、`/proc/vmstat` を読む）。macOS・Windows の手元の機械では、参照実装の見張りはそのままでは信号を取れない。信号の取り方（load、空きメモリ、メモリ不足による強制終了の数え方）を、その OS の手段へ置き換える必要がある。置き換えの実装は本パックに含まれていない。
- **Python 3.11 以上**（`datetime.fromisoformat` が末尾 `Z` の ISO 時刻を読める版）。参照実装は標準ライブラリのみで動き、追加の依存は無い。
- **GNU `date`**（クイックスタートおよび補助シェルスクリプトで利用）。
- **シェル・標準ユーティリティ**：`bash`（`start_check.sh` で利用）、POSIX `sh`・`awk`（`surge_hold.sh`・`db_marker.sh` で利用。`flock` があれば `db_marker.sh` が排他に利用し、無くても動作する）、`ps`（`congestion_watch.py` の S4 常駐プロセス RSS 計測で利用）。
- ホスト上で常時動く軽量な**資源見張り**（load とメモリを見て記録するもの）があることを推奨する（既存の資源見張りや実行ログがまだ無い環境での最小構成は第2節末尾を参照）。インターフェースの要求は第2節にまとめた。
- 定期実行ジョブの実行ログが、第3節のスキーマでローカルに残ること（未整備の場合の最小構成は第2節末尾を参照）。
- 参照実装の台本は `python3 <台本>` の形で呼ぶ（実行ビットは付けていない）。

---

## 2. 資源見張りへの要求仕様

見張りは、既存の資源見張りに相乗りさせる形を推奨する（別系統の見張りを増やさないことが、見張り自身が負荷源にならないための基本方針である。既存の資源見張りが無い環境では本節末尾の単独定期起動による最小構成を使う）。相乗り先の資源見張りに求めるのは、次の4点だけである。

1. 数分に1回の周期で実行され、load とメモリを記録すること（本パックの「N回連続」という持続条件は、この周期を前提に時間へ換算する。周期が違えば、回数の意味する時間を換算し直すこと）。**必須制約として、見張りの実行周期は鮮度上限 `GATE_STATE_STALE_SEC`（既定600秒）未満でなければならない。** 周期がこの上限を超えると（例：15分周期の cron）、毎回 `gap_reset` が成立して持続・降格の数えが蓄積せず、段階が level 2／3 に固定され、温まり中（`warming_up`）も外れない。対処は、実行周期を鮮度上限未満へ短くするか、`GATE_STATE_STALE_SEC` を周期より大きく取ることである（後者では、休止をまたいだ標本の扱いが緩むトレードオフがある）。
2. 末尾から本パックの見張りを、失敗しても本体を止めない形で呼べること。呼び出し行の例：

   ```sh
   timeout 30 python3 /path/to/congestion_watch.py || true
   ```

3. **load 単独フラグ**：メモリ条件と AND にせず、「load5 がコア数×4 以上を2回連続したら立てる／コア数×3 未満へ戻ったら消す」という単独条件のフラグファイル `LOAD_HIGH_ACTIVE` を、見張りと共有する状態フォルダへ置けること。生成と解除の責任は資源見張り側にあり、見張り（本パック）は読むだけである。
4. **状態フォルダを本パックと共有すること**（第5節・導入手順2）。

### 既存の資源見張り・実行ログが無い環境での最小構成（ゼロ導入）

既存の資源見張りも、第3節の JSONL 形式の定期実行ログもまだ無い環境では、cron や systemd timer 等のスケジューラから数分周期（参照実装の既定鮮度 `GATE_STATE_STALE_SEC=600` 秒に合わせるなら約3分周期）で `timeout 30 python3 /path/to/congestion_watch.py || true` を単独定期起動する最小構成で立ち上げられる。**この単独定期起動でも、実行周期は必ず `GATE_STATE_STALE_SEC`（既定600秒）未満にすること**（周期15分の cron のように鮮度上限を超えると、`gap_reset` が毎回成立して持続・降格の数えが蓄積せず、段階が level 2／3 に固定され、温まり中も外れない。周期を鮮度上限未満へ短くするか、`GATE_STATE_STALE_SEC` を周期より大きく取る必要があり、後者では休止をまたいだ標本の扱いが緩むトレードオフがある）。この最小構成では、`/proc` 等から取れる **S0（`load5`）・S4（常駐プロセス肥大・`MemAvailable`）・OOM**（および必要に応じ手動設置する S6）が主信号として動く一方、実行ログに依存する **S1（復旧イベント頻度）・S2（定期実行失敗率）・S3（起動失敗率）・S5（資源見張り自身の実行時間）** と、資源見張り側が立てる **`LOAD_HIGH_ACTIVE` フラグ** は未接続になる。導入時はこの未接続・未観測の範囲を設計記録へ明記し（[`howto/rollout-calibration-and-lifecycle.md`](howto/rollout-calibration-and-lifecycle.md)）、将来的に実行ログや資源見張りを整備した段階で順次接続すること。なお、ログ未接続でも初回起動から最長集計窓（約1時間）の温まり表示は出るため、接続確認は手順8の `--snapshot` の OS 実測照合と判定ログ（`$CONGESTION_STATE_DIR/congestion.log`）・ブリーフの2回読みで行う。

---

## 3. 定期実行ジョブの実行ログスキーマ

定期実行ジョブの実行ログは、次の JSONL スキーマで残す（サンプルは [`hook_log.example.jsonl`](hook_log.example.jsonl)）。

| フィールド | 型 | 意味 |
|---|---|---|
| `started_at_ms` | 数値（epoch ミリ秒） | 実行の開始時刻。集計の窓はこの値で切る |
| `hook_id` | 文字列 | ジョブの識別子。S1 は復旧用ジョブの ID、S5 は資源見張り自身の ID を数える |
| `outcome` | 文字列（列挙） | `silent`（変化なし）／`wake`（変化を見て起動）／`failed`・`wake_failed`（失敗）／`admission_failed`（基盤側に起動を拒否された）。S2 は failed 系、S3 は `admission_failed` の割合である |
| `duration_ms` | 数値 | 実行時間。S5（資源見張り自身の平均）でのみ使う |

> **注意（無警告スキップ）**：形式が違うログ（ISO 時刻の文字列、成否の真偽値等）は、警告もエラーもなく全て読み飛ばされ、信号が0のままになる。既存のログ形式が違う場合は、変換して流すか、見張りの読み取り部を自環境の形式に合わせること。

---

## 4. ゲートのコマンド一覧・終了コード・シェル例

```sh
# 判定だけ（スロットは取らない。ただし滞留スロットの掃除と判定ログへの記録は行う）
python3 concurrency_gate.py check   --key <作業キー> [--core] [--tier <1|2|3>] [--qkey <待ちのキー>] [--load-class <remote|local|heavy>] [--governance] [--deadline <ISO時刻>]
# スロットを取って開始（許可なら 0、拒否なら 3 で返る。拒否時は区分つきで待ち列へ自動登録。コマンド置換では --pid $$ を明示すること）
python3 concurrency_gate.py acquire --key <作業キー> [check と同じ印] [--pid <実行本体のPID>] [--ttl-min <待ちのTTL（分）>] [--wait-pid <待機するプロセスのPID>]
# 終了時に必ず解放する（acquire の出力 JSON の run_id を渡すのが基本。--pid で該当 PID のスロット解放も可）
python3 concurrency_gate.py release --key <作業キー> [--run-id <run_id>] [--pid <PID>]
# 定期ジョブの開始時チェック用（停止フラグ・停止スイッチと上位区分の待ちだけを見る）
python3 concurrency_gate.py tiercheck --tier <1|2|3> [--qkey <待ちのキー>] [--deadline <ISO時刻>]
# 待ち列の操作と表示
python3 concurrency_gate.py enqueue --key <待ちのキー> --tier <1|2|3> [--deadline <ISO時刻>] [--ttl-min <分>] [--pid <待機するプロセスのPID>] [--load-class <remote|local|heavy>]
python3 concurrency_gate.py dequeue --key <待ちのキー>
python3 concurrency_gate.py queuestatus
# 現在の段階・上限・使用中スロット・フラグの有無・待ち列
python3 concurrency_gate.py status
# 再開条件の判定（0=再開可 / 3=まだ。既定は都度評価〔--window-min 0〕。--ignore-hold は自動解除の判定用）
python3 concurrency_gate.py resumecheck [--ignore-hold] [--window-min <分>]
# 停止フラグの自動解除（見張りの各回から呼ばれる。通過したら改名して記録する）
python3 concurrency_gate.py autolift
# 統治系の登録と解除（運用者の対話の場でのみ行う）
python3 concurrency_gate.py govern --key <キー> [--ttl-min <分>]
python3 concurrency_gate.py ungovern --key <キー>
```

| 終了コード | 意味 | 呼び出し側の扱い |
|---|---|---|
| 0 | 許可（`release` の場合は「処理した」であり、対象が無かった場合も含む） | 開始してよい。`release` の結果の詳細は出力 JSON の `released`／`count`／`ambiguous` を見る（`ambiguous: true` は、同じキーのスロットが複数あり、どれも解放しなかったことを示す） |
| 3 | 明示の拒否 | 開始しない。キューに残し、再開条件で再判定する。再試行で押し切らない |
| その他（`1` を含む） | ゲート自体の異常（環境変数の解釈の失敗、ロックが取れないなど、例外で落ちた場合を含む） | 拒否と同じく開始しない。素通りさせない。拒否とは別に記録し、原因を調べる |

> **呼び出し側の約束：`0` 以外は全て拒否として扱う**：入場判定（`acquire`・`check`・`tiercheck`）で開始してよいのは終了コード `0` の時だけである。`3` は明示の拒否だが、拒否は `3` に限らない。数値を取る環境変数（`GATE_STATE_STALE_SEC`・`GATE_SLOT_MAX_AGE_SEC`・`GATE_MANUAL_HOLD_MAX_SEC`・`GATE_REINSTALL_WINDOW_SEC`・`GATE_QUEUE_TTL_MIN` など）の値が数として読めない時や、スロットのロックが取れない時は、ゲートの参照実装（`concurrency_gate.py`）は例外で落ち、終了コードは `1` になりうる（`GATE_CAP_L0`・`GATE_REMOTE_CAP`・`GATE_WATCH_INTERVAL_SEC` だけは、警告を出して既定へ倒す）。呼び出し側が「`3` なら拒否、それ以外は許可」と書くと、こうした異常の時に素通りする（fail-open）。判定は「`0` なら開始、それ以外は開始しない」と書く。
> あわせて、`CONGESTION_TZ` に読めないタイムゾーン名を入れると、参照実装は標準エラーへ警告を出してホストのローカル時刻へ戻る。全スクリプトで同じ正しい値になっているかを、導入時に確かめる。

> **`acquire` の `--pid` について（コマンド置換では `--pid $$` の明示が実質必須）**：`--pid` には実行本体の PID を渡す。`run_id` を受け取るためにコマンド置換（`out=$(python3 concurrency_gate.py acquire ...)`）で呼ぶ形では、**`--pid $$`（実行本体が別プロセスならその PID）の明示が実質必須**である。`--pid` を省略すると既定の親 PID（`os.getppid()`）が記録されるが、次の具体例のように一時サブシェルが親プロセスになると、コマンド置換の終了と同時にその PID が死に、直後の次回 `acquire`／`check` で `prune_slots()` がスロットを即座に `sweep`（掃除）して上限が効かなくなる（`GATE_CAP_L0=1` でも 2 本目が `allow: true` で無言素通りする）。
> - **踏み抜く具体例 1（`/bin/sh`〔`dash`〕のコマンド置換）**：`bash` の単純な `out=$(python3 ...)` では `exec` 最適化により親シェルの PID が入ることがあるが、`/bin/sh`（`dash`）等のシェル実装や、`set -e` 回避の `out=$(python3 concurrency_gate.py acquire --key K || true)`・パイプ付き `run_id=$(python3 concurrency_gate.py acquire --key K | ...)` では一時サブシェルの PID が記録されて即消滅しうる。
> - **踏み抜く具体例 2（複合コマンドのコマンド置換）**：`bash` を含め、`out=$(python3 concurrency_gate.py acquire --key K; true)` のような複合コマンド内では `exec` 最適化が働かず、必ず一時サブシェルの PID が記録されてコマンド置換終了直後にスロットが消滅する。
>
> ラッパーが即座に抜けて別プロセスを起動する形や常駐プロセスから呼ぶ形でも既定の親 PID は実態とずれる。参照実装では、互換性維持のため既定の親 PID 推定自体は変えず、`acquire` で `--pid` が省略され `os.getppid()` で推定された場合に限り、(1) `stderr` へ警告を 1 行出し、(2) 出力 JSON（およびゲート判定ログ）へ `"pid_inferred": true` を記録する（`--pid` を明示した場合は警告も記録も出さない）。

**シェルでの `acquire` / `release`（`trap` 解放）例（強制適用時）**：

```sh
out=$(python3 concurrency_gate.py acquire --key K --pid $$)
rc=$?
if [ "$rc" -eq 0 ]; then
  run_id=$(printf '%s' "$out" | python3 -c 'import json,sys; print(json.load(sys.stdin)["run_id"])')
  trap 'python3 concurrency_gate.py release --key K --run-id "$run_id"' EXIT
elif [ "$rc" -eq 3 ]; then
  exit 3  # 呼び出し側が見送りを正常終了扱いにするなら exit 0（拒否を偽成功にしないこと）
else
  # ゲート自体の異常終了（1 を含む）：拒否と同じく開始しない（fail-closed）。素通りさせない
  exit "$rc"
fi
```

**影運用（警告モード）のラッパー例**：`concurrency_gate.py` には専用の警告モードフラグが無いため（`WATCH_DRY_RUN` は見張り側で状態・ブリーフ自体を書かなくなる別用途）、ラッパー側で終了コード `3` を記録だけして通過させる。違いは次の2パターンである。

1. **`acquire` の拒否（`3`）を記録だけして通す形（推奨）**：許可時は実スロットを取って `EXIT` で解放するため、段階上限の到達（`used >= cap`）も含めて実運用の誤発動を観測できる。強制移行時は `rc -eq 3` の分岐を `exit 3`（または呼び出し側契約に応じた見送り終了）へ切り替えるだけでよい。
   ```sh
   out=$(python3 concurrency_gate.py acquire --key "$KEY" --load-class local --pid $$)
   rc=$?
   if [ "$rc" -eq 0 ]; then
     run_id=$(printf '%s' "$out" | python3 -c 'import json,sys; print(json.load(sys.stdin)["run_id"])')
     trap 'python3 concurrency_gate.py release --key "$KEY" --run-id "$run_id"' EXIT
   elif [ "$rc" -eq 3 ]; then
     echo "shadow-warn: gate would refuse key=$KEY" >&2
   else
     echo "shadow-error: gate exited with rc=$rc key=$KEY" >&2
     # 影運用では実処理を止めない観測用の例外として続行する（強制適用時は 0 以外を全て開始しない fail-closed とし、exit "$rc" で止める）
   fi
   # 影運用中は rc=3 でも実処理を止めずに続行する
   ```
   ※`acquire` に `--tier` を付けた拒否は待ち列（`gate_queue/`）へ自動登録されるため、既に強制モードで動く別経路と混在している間は、影運用経路に `--tier` を付けないか、影響が交わらない1経路に絞って行うこと。
2. **`check` だけを使う最小の影運用**：新規スロットも待ち列も書かずに判定ログ（`GATE_LOG`）へ記録する（滞留スロットの掃除は行う）。段階 level 2/3・鮮度切れ・停止フラグによる誤発動の確認には使えるが、スロットを占有しないため「上限到達（`used >= cap`）」は測れない。
   ```sh
   python3 concurrency_gate.py check --key "$KEY" --load-class local >/dev/null
   [ $? -eq 3 ] && echo "shadow-warn: gate would refuse key=$KEY" >&2
   # スロットを取っていないため release は不要
   ```

### 障害切り分け：軽い仕事まで軒並み止まる時の 4 手診断

設定を変えた覚えが無いのに、ある日を境に軽い仕事まで軒並み拒否されるようになった時は、次の4手で一次切り分けを行う。見張り側の判定ログの正確なパスは **`$CONGESTION_STATE_DIR/congestion.log`**（JSONL 形式・1実行1行。既定は `$XDG_STATE_HOME/congestion-control/congestion.log`、未設定時は `~/.local/state/congestion-control/congestion.log`）、状態ファイルは `$CONGESTION_STATE_DIR/congestion_state.json`、ゲート判定ログは `$GATE_LOG`（既定 `$CONGESTION_STATE_DIR/concurrency_gate.log`）である。

1. **1手目（ゲート状態の俯瞰）**：`python3 reference/concurrency_gate.py status` を実行し、現在の `level`・非核上限・使用中スロット・フラグ（`SURGE_HOLD`／`GLOBAL_STOP`）・待ち列（必要に応じ `queuestatus`）を確認する。
2. **2手目（拒否理由の直読）**：ゲート判定ログ（`$GATE_LOG`、既定 `$CONGESTION_STATE_DIR/concurrency_gate.log`）の末尾行の `reason` を読む。これで「状態欠損・鮮度切れ（fail-closed）」「level 2/3 張り付き（S4 肥大・`LOAD_HIGH_ACTIVE` 残留等）」「`GLOBAL_STOP` または手動ホールド」「自動 `SURGE_HOLD`（無印・第3区分・`heavy`）」「上限到達（`release` 漏れ・親 PID 誤指定によるスロット滞留）」「上位区分の待ち詰まり」のどれかに当たりが付く。
3. **3手目（見張りの生存と信号の実態照合）**：`python3 reference/congestion_watch.py --snapshot` の値（`load5`・空きメモリ比率・S0〜S6・段階）を同時刻の OS 実測およびブリーフ（`$BRIEF_DIR/congestion_brief.json`／`.md`）と突き合わせる。あわせて**見張り側の判定ログ（`$CONGESTION_STATE_DIR/congestion.log`）**とブリーフを1周期以上あけて2回読み、行数と `updated_at` が前進しているか（見張りが止まっていないか）、全スクリプトで `CONGESTION_STATE_DIR`・`CONGESTION_TZ`・`GATE_SURGE_HOLD` が一致しているかを確かめる。
4. **4手目（再開・解除を阻む条件の特定）**：停止フラグが絡む時は `python3 reference/concurrency_gate.py resumecheck --ignore-hold`（およびオプション無し）を実行し、解除・再開を阻んでいる欠落理由の一覧（最新の段階が level 2 以上、`load5`、空きメモリ比率の下限割れ、停止スイッチ等）を確かめ、原因に応じて復旧・較正・不要待ちの `dequeue` 等へ進む。

**閾値・上限の変更箇所**：
- 見張り側：`reference/congestion_watch.py` の `TH` 辞書（および推奨応答は `RECOMMENDATIONS` 定数）。
- ゲート側：`reference/concurrency_gate.py` の上限導出（または環境変数 `GATE_CAP_L0`・`GATE_REMOTE_CAP`）。値を変えたら較正の根拠と一緒に記録に残す。

---

## 5. 導入手順（8ステップ）

1. **前提の確認**：資源見張りが第2節「資源見張りへの要求仕様」を満たし、定期実行ジョブの実行ログが第3節のスキーマで残ること（どちらもまだ無い環境では、第2節末尾「既存の資源見張り・実行ログが無い環境での最小構成」で立ち上げる）。
2. **置き場の決定**：状態フォルダ（状態 `congestion_state.json`・見張り判定ログ `congestion.log`・ゲート判定ログ `concurrency_gate.log`・フラグ・スロット・核リスト）を1か所に決め、見張りとゲートで共有する（既定はリポジトリ外の `$XDG_STATE_HOME/congestion-control`、未設定時は `~/.local/state/congestion-control`。旧版のようにリポジトリ内へ置く場合や、cron 等で環境が異なる場合は `CONGESTION_STATE_DIR` で明示する）。このフォルダは本パック専用にすること（他系統のファイルと混ぜると、フラグやスロットの掃除の対象範囲が曖昧になる）。既存の同名ファイル（`SURGE_HOLD`、`CONGESTION_ACTIVE` 等）が無いことも確かめる。環境変数で参照実装へ渡す（第7節）。パスは絶対パスで渡すこと（相対パスは、見張りとゲートの作業ディレクトリの差で別フォルダを指しうる）。
3. **信号の接続**：実行ログの中で、復旧用ジョブの ID（S1）と資源見張り自身の ID（S5）を特定し、環境変数で渡す。常駐ブラウザのプロセス名（S4）は `BROWSER_PROC` で渡す（部分一致で数えるため、同名を含む補助プロセスも合算されうる点に注意）。基盤枯渇のマーカー（S6）を使う場合は、ファイル名 `DB_EXHAUSTION_MARKER`（状態フォルダ内）、行形式「ISO時刻 記録元 メモ」で、失敗を実際に観測した側が置く。最小ヘルパーは [`db_marker.sh`](db_marker.sh)。推測で置かないこと、再試行のたびに置くと判定が歪むため観測1回につき1行に限ること。
4. **見張りの相乗り（または単独定期起動）**：資源見張りの末尾から、失敗しても本体を止めない形（`timeout` 付き・エラー無視）で見張りを呼ぶ（既存の資源見張りが無い場合は第2節末尾の単独定期起動を使う）。見張りの初回実行では集計のオフセットが現在位置に初期化され、過去分は数え直さない（遡及は `--replay` の役目）。判定が安定するまで最長の集計窓（参照実装では約1時間）の温まりが要る。ログの置き場が無い・読めない場合、見張りはエラーを出さず level 0 のブリーフを出し続けるため、手順8の能動的な接続確認を必ず行うこと。
5. **核と非核の線引き**：止めてはならない仕事の一覧（核）と、一時停止の候補・分散の候補の一覧を、導入側で事前に決めて文書化する。核は状態フォルダの `core_keys.txt` へも転記する（雛形：[`core_keys.example.txt`](core_keys.example.txt)）。推奨応答への反映は、見張りの `RECOMMENDATIONS` 定数を自環境の候補に書き換える形で行う。あわせて、一時停止候補の一覧ファイルはブリーフと同じフォルダに置き、ブリーフと対で読む運用にする（混雑の最中に別文書を探す往復を避けるため）。
6. **ゲートの接続**：並行実行の集約点に `acquire` / `release` を組み込む。見張りが先に動いていないと、ゲートは状態ファイル不在のため非核を拒否する（fail-closed）。導入の順序は「見張り→ブリーフの読み手→ゲート」とする。スケジューラが直接起動する重い定期ジョブには、集約点への接続とは別に、開始時チェック（[`start_check.sh`](start_check.sh)）を冒頭に置く。ゲートを導入したら、重い仕事の経路を一覧にし、それぞれがゲートか開始時チェックのどちらを通るかを確かめる。どちらも通らない経路は「縛れていない経路」として、設計記録に明記する。
7. **ブリーフの読み手**：配分の見直しを行う場（定期の会議体、巡回、エージェントの通常ターン）の手順に、ブリーフを読むこと、停止フラグを最優先で確認すること、段階別の投入上限に従うこと、温まり中は段階を根拠に増強しないことを組み込む。材料を用意しても読む側が無ければ、仕組みは完成しない。
8. **検証（能動的な接続確認と注入試験）**：
   - 平常時に `--snapshot` で信号値が取れること。サンプルレコードを1行、実行ログへ追記し、次回の見張り実行で標本数（例：`s2_n_1h`）が増えることを見て、接続が生きていることを能動的に確かめる（信号が0であることと、接続できていないことは、見た目では区別できないため）。
   - ゲートは `check` / `acquire` / `release` / `status` が動くこと、疑似フラグで非核が拒否され核リストの核が通ること、核リストに無い `--core` が非核として扱われることを確かめる。あわせて、疑似フラグと回復した標本の記録を用意し、`autolift` でフラグが改名されて記録が残ること、未登録の `--governance` が記録つきで拒否され、登録した後は通ることを確かめる。
   - これらの試験は、検証用の状態フォルダで行うか、`GATE_LOG` を別の置き場に向けて行い、実運用の判定ログ（運用後の見直しで拒否の集中や件数を見る材料）に混ぜない（[`howto/rollout-calibration-and-lifecycle.md`](howto/rollout-calibration-and-lifecycle.md)）。
   - 過去の事故日のログがあれば `--replay` で遡及判定し、段階の移りと実態が整合するかを見る（本パックの [`BACKTEST.md`](../BACKTEST.md) が実施例。ただし入力ログは同梱していないため、利用者側での追試は自環境のログで行う）。
   - **稼働後の実例における代替能動確認（[`REVIEW.md`](../REVIEW.md) 第3回）**：サンプル行の追記に代えて、(1) `--snapshot` の単発判定の値（`load5`、メモリ比率、段階、S6 の件数）を同時刻の OS 実測・ブリーフ・見張り側判定ログ（`$CONGESTION_STATE_DIR/congestion.log`）と突き合わせて一致を確かめ、(2) 判定ログ（`$CONGESTION_STATE_DIR/congestion.log`）とブリーフを時間をおいて2回読み、判定ログの行数とブリーフの `updated_at` が判定周期どおりに前進していることを観測する（あわせて実流量で `s2_n_1h` 等の標本数が増えることも確認する）。平常時に実行ログがほとんど流れず、標本数が実際の流量で増えない環境では、サンプル行の追記で確かめること。

---

## 6. クイックスタート（動作確認、5分程度）

Linux 専用（見張りが `/proc` を読む）で、Python 3.11 以上と GNU の `date` が要る。本スキル（`congestion-control`）のフォルダ直下で実行する。ここではサブシェルの中で、経路を上書きする環境変数（`GATE_SURGE_HOLD`・`GATE_STOP_SWITCH`・`GATE_LOG` など）と `WATCH_DRY_RUN` を先に消し、`CONGESTION_STATE_DIR` を使い捨てのフォルダへ向けており、既定の状態フォルダ（`$XDG_STATE_HOME/congestion-control`、未設定時は `~/.local/state/congestion-control`）や実運用の状態・リポジトリ内には一切書き込まない。

```sh
(
  # 継いだ経路の上書きとドライランを消し、実運用の状態に触れないようにする
  unset BRIEF_DIR MARKER_DB_PATH GATE_SURGE_HOLD GATE_STOP_SWITCH GATE_SLOTS_DIR \
    GATE_QUEUE_DIR GATE_GOVERNANCE_DIR GATE_HOLD_STATE GATE_EVENT_LOG GATE_LOG \
    GATE_CORE_KEYS CONGESTION_GATE_SCRIPT CONGESTION_LIFT_NOTICE \
    START_CHECK_BRIEF START_CHECK_GATE WATCH_DRY_RUN
  export CONGESTION_STATE_DIR="$(mktemp -d)/state" HOOK_LOG_DIR="$(mktemp -d)"
  mkdir -p "$CONGESTION_STATE_DIR"
  python3 reference/congestion_watch.py && cat "$CONGESTION_STATE_DIR/congestion_brief.md"
  python3 reference/concurrency_gate.py check --key smoke; echo "exit=$?"
  sh reference/surge_hold.sh on "smoke test"
  python3 reference/concurrency_gate.py check --key smoke --tier 3; echo "exit=$?"
  sh reference/surge_hold.sh off
  bash reference/start_check.sh --key smoke; echo "exit=$?"
)
```

アイドルのホストでの期待値：ブリーフは level 0 で「温まり中」と出る（見張りの段階が意味を持つまで、最長の集計窓〔参照実装では約1時間〕分のログが要る）。最初の `check` は終了コード 0 になる。停止フラグを置いた状態では、第3区分の `check` が終了コード 3 になり、理由が JSON に出る。`start_check.sh` は終了コード 0 になる。負荷の高いホストでは、level 1 以上が出ても誤りではない。この手順で確かめられるのは部品のつながりだけであり、実際の導入は影運用（[`howto/rollout-calibration-and-lifecycle.md`](howto/rollout-calibration-and-lifecycle.md)）から始める。

---

## 7. 環境変数一覧（全40変数）

| 名前 | 対象 | 既定値 | 意味 |
|---|---|---|---|
| `CONGESTION_STATE_DIR` | 見張り・ゲート・開始時チェック・surge_hold.sh・db_marker.sh | `$XDG_STATE_HOME/congestion-control`（未設定・相対パス時は `~/.local/state/congestion-control`） | 状態フォルダ（リポジトリ外が既定。cron 等で環境が異なる場合は絶対パスで明示推奨） |
| `HOOK_LOG_DIR` | 見張り | 台本のあるフォルダの `hook-logs` | 実行ログ（JSONL）の置き場 |
| `BRIEF_DIR` | 見張り・開始時チェック | 状態フォルダ | ブリーフの出力先 |
| `RECOVERY_HOOK_ID` | 見張り | `recovery-hook` | S1 で数える復旧用ジョブの ID |
| `SAMPLER_HOOK_ID` | 見張り | `resource-sampler` | S5 で見る資源見張り自身の ID |
| `BROWSER_PROC` | 見張り | `chrome` | S4 で数えるブラウザのプロセス名（部分一致） |
| `CONGESTION_TZ` | 見張り・ゲート・開始時チェック・補助の台本（surge_hold.sh・db_marker.sh） | ホストのローカル時刻 | 時刻の基準（IANA 名）。時差の無い時刻の読みと、時刻印の書き出しの両方に使う。全ての台本へ同じ値を渡すこと |
| `MARKER_DB_PATH` | 見張り・db_marker.sh | 状態フォルダの `DB_EXHAUSTION_MARKER` | S6 マーカーの置き場 |
| `WATCH_DRY_RUN` | 見張り | ― | `1` でドライラン（状態・材料を書かない） |
| `GATE_SURGE_HOLD` | 見張り・ゲート・開始時チェック・surge_hold.sh | 状態フォルダの `SURGE_HOLD` | 停止フラグの置き場の上書き。見張り（自動設置・自動解除）とゲートで別の場所を指すと止める仕組みが分かれるため、指定する時は全てに同じ値を渡す |
| `GATE_STOP_SWITCH` | ゲート・開始時チェック | 状態フォルダの `GLOBAL_STOP` | 停止スイッチの置き場（既存スイッチのパスを指せる。ファイルの存在のみで効き、自動打ち切りなし） |
| `GATE_SLOTS_DIR` | ゲート | 状態フォルダの `gate_slots` | スロットの置き場の上書き |
| `GATE_QUEUE_DIR` | ゲート | 状態フォルダの `gate_queue` | 待ち列の置き場の上書き |
| `GATE_GOVERNANCE_DIR` | ゲート | 状態フォルダの `gate_governance` | 統治系の登録先の上書き |
| `GATE_HOLD_STATE` | ゲート・開始時チェック（start_check.sh） | 状態フォルダの `surge_hold_auto.json` | ホールド状態（自動解除の履歴・手動ホールドの初回観測時刻）の置き場の上書き |
| `GATE_EVENT_LOG` | ゲート | 状態フォルダの `gate_events.jsonl` | イベントログ（自動解除の記録）の置き場の上書き |
| `GATE_LOG` | ゲート | 状態フォルダの `concurrency_gate.log` | ゲート判定ログの置き場の上書き |
| `GATE_CORE_KEYS` | ゲート | 状態フォルダの `core_keys.txt` | 核リストの置き場の上書き |
| `GATE_CAP_L0` | 見張り・ゲート | コア数 | level 0 の非核の同時実行の上限 N0（導入先で安定と実測した本数）。level 1 の上限はその半分（切り捨て、最低1） |
| `GATE_REMOTE_CAP` | ゲート | ―（上限なし） | remote 区分の同時実行の上限 R（委嘱先の提供元が公表する上限）。未指定なら remote に本数の上限を置かない |
| `GATE_STATE_STALE_SEC` | ゲート・見張り（開始時チェックの既定値にも使う。見張りでは間隔リセットの基準） | `600` | 状態の鮮度の上限（秒）。見張りの実行周期は本値未満でなければならない（超えると毎回 `gap_reset` が成立し、持続・降格が蓄積せず level 2／3 固定・温まり継続。周期を短くするか、休止をまたいだ標本の扱いが緩むトレードオフを踏まえて本値を周期より大きく取る） |
| `GATE_SLOT_MAX_AGE_SEC` | ゲート | `21600`（6時間） | スロットの最大滞留時間（秒） |
| `GATE_QUEUE_TTL_MIN` | ゲート | `30` | 待ち列の既定の失効（分。締めがある待ちは締め優先） |
| `GATE_GOVERNANCE_TTL_MIN` | ゲート | `120` | 統治系の登録の既定の失効（分） |
| `GATE_MANUAL_HOLD_MAX_SEC` | ゲート・開始時チェック（start_check.sh） | `7200`（2時間） | 手動ホールドの最長（秒。until が先なら until まで） |
| `GATE_WATCH_INTERVAL_SEC` | ゲート | `180`（3分） | 見張りの実行周期（秒）。再設置とみなす間隔（既定20倍）・再設置時の持続窓（初回10倍、連続するたびに倍、上限40倍）・メモリ単独救済（20回分）の周期換算に使う |
| `GATE_REINSTALL_WINDOW_SEC` | ゲート | 見張りの周期の20倍（周期3分なら `3600`＝60分） | 再設置とみなす間隔（秒）。この間隔以内の再設置に限り、次の自動解除に持続の窓を課す（既定は都度評価） |
| `GATE_RESUME_LOAD5_MAX` | ゲート | コア数×2 | 再開判定で見る load5 の上限 |
| `GATE_RESUME_MEM_MIN_PCT` | ゲート | `15` | 再開判定で見る MemAvailable の下限（%） |
| `CONGESTION_GATE_SCRIPT` | 見張り | 見張りと同じフォルダの `concurrency_gate.py` | 自動解除で呼ぶゲート台本の経路 |
| `CONGESTION_LIFT_NOTICE` | 見張り | 状態フォルダの `surge_hold_lift_notice.jsonl` | 自動解除の通知の標しファイル |
| `START_CHECK_BRIEF` | 開始時チェック | `$BRIEF_DIR/congestion_brief.json` | 読むブリーフ JSON のパス |
| `START_CHECK_MAX_LEVEL` | 開始時チェック | `1` | 開始を許す最大の level（`--heavy` の時は、この値によらず 0） |
| `START_CHECK_HEAVY_LOAD1_MAX` | 開始時チェック | コア数×2 | `--heavy` の時の load1 の上限 |
| `START_CHECK_STALE_SEC` | 開始時チェック | `GATE_STATE_STALE_SEC`、無ければ `600` | ブリーフの鮮度の上限（秒） |
| `START_CHECK_GATE` | 開始時チェック | ― | `concurrency_gate.py` のパス。指定した時だけ `check` を併用する |
| `START_CHECK_GATE_ERROR` | 開始時チェック | `skip` | ゲート異常の時の扱い。`skip`＝見送り（既定・強制適用時の原則である「`0` 以外は開始しない」に一致）、`allow`＝素通り（実装上の互換選択肢だが、強制適用時の fail-closed 原則に反するため通常は使わない） |
| `START_CHECK_TIER` | 開始時チェック | ― | 優先順位の区分（1／2／3）。停止フラグの通し分けと、ゲートの check へ渡す --tier に使う |
| `START_CHECK_DEADLINE` | 開始時チェック | ― | 第2区分の締め（ISO 時刻）。締めまで2時間以内かの判定と、ゲートの check へ渡す --deadline に使う。時差を付けない時は CONGESTION_TZ の時刻として読む |
| `START_CHECK_PYTHON` | 開始時チェック | `python3` | Python の実行ファイル |

---

## 8. 参照実装ファイル一覧

- [`congestion_watch.py`](congestion_watch.py)：見張り（信号の集計、段階判定、ブリーフとフラグと判定ログの出力、`--snapshot` と `--replay`）。
- [`concurrency_gate.py`](concurrency_gate.py)：同時実行ゲート（`check` / `acquire` / `release` / `tiercheck` / `enqueue` / `dequeue` / `queuestatus` / `status` / `resumecheck` / `autolift` / `govern` / `ungovern`）。
- [`db_marker.sh`](db_marker.sh)：基盤枯渇マーカー（S6）を置く最小ヘルパー。
- [`surge_hold.sh`](surge_hold.sh)：停止フラグ（`SURGE_HOLD`）の作成・解除の最小ヘルパー（手動ホールドの印を付ける `on-manual` を含む）。
- [`start_check.sh`](start_check.sh)：重い定期ジョブの冒頭で呼ぶ開始時チェック（停止フラグ・ブリーフの level と鮮度・任意でゲートの check。`0`=開始してよい／`3`=見送り）。`--heavy` を付けると重いジョブ用の判定になり、level 0 で、かつ最新ブリーフの `load1`（`signals.s0_load1`、最大で鮮度上限 `START_CHECK_STALE_SEC`〔既定600秒〕ぶん前の値）が上限（既定はコア数×2。`START_CHECK_HEAVY_LOAD1_MAX` で変更できる）未満の時だけ開始を許す（`load1` が読めない時は見送る）。また `--heavy` はゲートの `--load-class heavy` と同じく自動 `SURGE_HOLD` の素通し対象外（保持中は見送り）であり、`START_CHECK_GATE` 併用時も `--load-class heavy` をゲートへ渡す。
- [`core_keys.example.txt`](core_keys.example.txt)：核リストの雛形。
- [`hook_log.example.jsonl`](hook_log.example.jsonl)：実行ログのサンプル（スキーマの実例）。
- [`brief.example.json`](brief.example.json)／[`brief.example.md`](brief.example.md)：ブリーフの出力例（値は全て4コア環境を想定した架空の作例）。
