# Asset ledger: header row, worked examples, and drift types ／ 資産台帳：見出し行・記入例・ずれの型

Every operational script, job, and ledger is registered here (item 27, [`howto/cost-and-asset-tracking.md`](howto/cost-and-asset-tracking.md)). A scheduled drift check compares the ledger with what actually exists. Register at creation and remove or retire at retirement, in the same change. Never guess `delivers_to`: fill it only when backed by primary material, otherwise leave it blank. All times, paths, and names below are placeholders.

運用のスクリプト・ジョブ・台帳は、全てここへ登録する（27、[`howto/cost-and-asset-tracking.md`](howto/cost-and-asset-tracking.md)）。定例のずれの点検が、台帳と実物を突き合わせる。新設と同じ変更で登録し、廃止と同じ変更で外す（または `retired` に改める）。出力の届け先（`delivers_to`）は実物の裏付けがある時だけ記入し、推測で埋めず空のまま残す。以下の時刻・パス・名前は全て差し込み口・架空の例である。

## Header row and worked examples (English)

| id | asset_name | kind | location | caller_or_schedule | owner | delivers_to | registered_at | last_verified_at | status | stop_action |
|---|---|---|---|---|---|---|---|---|---|---|
| A-0001 | `weekly-digest` | `job` | `<scheduler-config>/<weekly-digest>` | Scheduler: weekly `<day hh:mm TZ>` | Front desk | Principal's morning summary (confirmed in `<output-log>`) | `<YYYY-MM-DD hh:mm TZ>` | `<YYYY-MM-DD hh:mm TZ>` | `active` | `—` |
| A-0002 | `decision-ledger` | `ledger` | `<repo-or-host>/ledgers/decisions.md` | Meeting closing gate; daily review | Front desk | Meeting agenda input & closing gate (confirmed in `<procedure-file>`) | `<YYYY-MM-DD hh:mm TZ>` | `<YYYY-MM-DD hh:mm TZ>` | `active` | `—` |
| A-0003 | `cost-collector` | `script` | `<repo-or-host>/scripts/collect_cost.<ext>` | Called by meeting prep script | Drafting member | *(blank — output destination not yet confirmed in primary material)* | `<YYYY-MM-DD hh:mm TZ>` | `<YYYY-MM-DD hh:mm TZ>` | `active` | `—` |
| A-0004 | `legacy-sync` | `job` | `<scheduler-config>/<legacy-sync>` | Removed from scheduler (`D-0042`) | Front desk | — | `<YYYY-MM-DD hh:mm TZ>` | `<YYYY-MM-DD hh:mm TZ>` | `retired` | `—` |

## 見出し行と記入例（日本語）

| id | 資産名 | 種別 | 所在 | 呼び出し元・予定 | 担い手 | 出力の届け先 | 登録日時 | 最終照合日時 | 状態 | 停止の手 |
|---|---|---|---|---|---|---|---|---|---|---|
| A-0001 | `weekly-digest` | `job` | `<スケジューラ設定>/<weekly-digest>` | スケジューラ：毎週 `<曜日 hh:mm TZ>` | 窓口 | 責任者への朝のまとめ（`<出力ログ>` で確認済み） | `<YYYY-MM-DD hh:mm TZ>` | `<YYYY-MM-DD hh:mm TZ>` | `active` | `—` |
| A-0002 | `decision-ledger` | `ledger` | `<保管先>/ledgers/decisions.md` | 会議の閉会ゲート・日次見直し | 窓口 | 会議の議題入力と閉会ゲート（`<手順書>` で確認済み） | `<YYYY-MM-DD hh:mm TZ>` | `<YYYY-MM-DD hh:mm TZ>` | `active` | `—` |
| A-0003 | `cost-collector` | `script` | `<保管先>/scripts/collect_cost.<ext>` | 会議準備スクリプトから呼び出し | 起案担当 | *（空欄 — 届け先が一次資料で未確認のため推測で埋めない）* | `<YYYY-MM-DD hh:mm TZ>` | `<YYYY-MM-DD hh:mm TZ>` | `active` | `—` |
| A-0004 | `legacy-sync` | `job` | `<スケジューラ設定>/<legacy-sync>` | スケジューラから削除済み（`D-0042`） | 窓口 | — | `<YYYY-MM-DD hh:mm TZ>` | `<YYYY-MM-DD hh:mm TZ>` | `retired` | `—` |

Fixed English vocabulary ／ 英語の固定語彙（機械集計のため全言語で英語表記。[`single-file-ledger.md`](single-file-ledger.md) と共通）:
- `kind`: `script`（スクリプト）| `job`（ジョブ）| `ledger`（台帳）
- `status`: `active`（稼働中）| `disabled`（一時無効・停止の棚と対で管理）| `retired`（廃止済み）
- `stop_action`: `stop`（止める手を持つ）| `warn-only`（警告だけ）| `—`（有限の財源の見張りではない）

## Drift types ／ ずれの型の一覧

A scheduled drift check compares a **fresh live snapshot** of running jobs, scripts, and ledgers against this table. Fix every drift in the same cycle it is found; never leave leftovers in the registry. ／ 定例のずれの点検は、**最新の実物のスナップショット**（稼働中のジョブ・スクリプト・台帳）とこの表を突き合わせる。ずれは見つかった回に直し、台帳に残骸を残さない。

| Drift type ／ ずれの型 | What is wrong ／ 何がずれているか | Why it is dangerous ／ 放置の害 | Action in the same cycle ／ 見つかった回の処置 |
|---|---|---|---|
| `unregistered_live`<br>未登録の実物 | A script, scheduled job, or ledger exists and runs in reality, but has no row in the asset ledger.<br>実物（スクリプト・定期ジョブ・台帳）が動いているのに台帳に無い。 | Watchers only check what the ledger lists, so failures or stalls in unregistered assets go completely unseen.<br>見張りは台帳にあるものしか見ないため、障害や停滞が完全に見逃される。 | Confirm who created it; either register it in the same cycle with owner & verified `delivers_to`, or stop and remove it if unauthorized.<br>作成元を確かめ、正規なら同じ回で登録（担い手と実物裏付けの届け先付き）、不要なら停止・撤去する。 |
| `orphaned_caller`<br>呼び出し元の消えた登録 | The asset exists and is listed as `active`, but its registered caller, hook, or schedule no longer exists or no longer invokes it.<br>資産は実在し `active` だが、登録された呼び出し元・フック・予定が消えている。 | Looks active on paper while running zero times; silent stall disguised as healthy.<br>台帳上は稼働中に見えながら一度も実行されず、無言の停滞が隠れる。 | Re-wire the caller and confirm a live run, or mark the asset `retired` (or `disabled` on the stop shelf) in the same cycle.<br>呼び出し元を再接続して実実行を確かめるか、同じ回で `retired`（一時停止なら停止の棚＋`disabled`）へ改める。 |
| `missing_artifact`<br>実物の無い登録 | Listed as `active` (or `disabled`) in the ledger, but the underlying job, script, or file has been deleted.<br>台帳には残っているが、元のジョブ・スクリプト・ファイルが既に削除されている。 | Pollutes health checks and masks real missing assets as "known noise" or "stale snapshot."<br>点検に雑音が混ざり、本当の欠損まで「古い写しのせい」と見誤る原因になる。 | Refresh the live snapshot first to rule out stale cache, then mark `retired` (with decision/change reference) or remove in the same cycle.<br>まず実物の写しを取り直してキャッシュ古さを切り分け、同じ回で `retired`（根拠付き）または削除に直す。 |
| `state_or_delivery_mismatch`<br>状態・届け先の食い違い | The asset exists, but its live enabled/disabled state, schedule, or actual output destination disagrees with the ledger row.<br>実物はあるが、有効/無効・予定・実際の届け先が台帳の記述と一致しない。 | Downstream watchers and operators rely on wrong expectations (e.g., watching an output path no longer written to).<br>下流の見張りや運用者が誤った前提（もう書かれない出力先等）で判定する。 | Reconcile against live primary material; if `delivers_to` cannot be confirmed in the real thing, clear it to blank rather than leaving a guess.<br>実物と突き合わせて台帳を正す。届け先に実物の裏付けが無ければ推測を残さず空欄へ戻す。 |
| `warn_only_finite_watcher`<br>有限財源への警告だけの見張り | A watcher on a finite resource (purchased credit, a grant that does not refill) is recorded as `warn-only`: it notifies but cannot stop dispatch ／ 有限の財源（買い切りのクレジット、自然に補充されない付与）を見る見張りが `warn-only` と記録され、知らせるだけで投入を止められない | Consumption runs to zero before anyone acts ／ 誰かが動く前に消費が0まで進む | Give the watcher a stop action, or record the exception together with its decider ／ 見張りに止める手を持たせるか、判断者を添えて例外として記録する |

### Note on stale snapshots ／ 古い写しの罠に注意

Never dismiss a detected mismatch as "just a stale snapshot" without refreshing the live listing first. Refresh the live inventory from reality, then re-run the diff; leftovers in the registry are often hidden behind stale-snapshot assumptions (item 27, From practice).

検出されたずれを、実環境の一覧を取り直さずに「古い写しのせい」と片付けない。実物から一覧を取り直して再照合する。台帳の残骸は「古い写しのせい」という思い込みの陰に隠れやすい（27・実例）。
