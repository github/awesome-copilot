# Cost ledger: header row, worked examples, and empty-field rules ／ コストの台帳：見出し行・記入例・空欄の規約

One line per delegation (item 26, [`howto/cost-and-asset-tracking.md`](howto/cost-and-asset-tracking.md)). Never invent a value. An empty field says why it is empty: `not_recorded` (the data does not exist anywhere), `not_collected` (it exists but was not gathered), or `—` (an optional column not in use). A substitute measure is marked as a substitute with its reason. Collect with an idempotent script, so running it twice does no harm. All times and values below are placeholders.

委嘱1件ごとに1行（26、[`howto/cost-and-asset-tracking.md`](howto/cost-and-asset-tracking.md)）。値を捏造しない。空の欄には空の理由を書く。`not_recorded`（記録がどこにも無い）、`not_collected`（あるが集めていない）、または `—`（任意欄の非該当）である。代替の物差しには代替である印と理由を付ける。収集は冪等なスクリプトで行い、2回走らせても害が無いようにする。以下の時刻・数値は全て差し込み口・架空の例である。

## Header row and worked examples (English)

Columns: core fields (`id`, `work_key`, `member_model`, `bucket`, `usage_tokens`, `usage_money`, `measure_type`, `elapsed_sec`, `source_evidence`, `collected_at`, `status`) are always kept; optional fields (`tier`, `load_level`, `knowledge_pulls`) are included when the corresponding parts (priority tiers / congestion levels / pull design) are in use. `bucket` names the separately metered allowance or rate limit the run drew on (using the same bucket name as in pace reports and stop-shelf entries); pace is judged per bucket (item 28, [`howto/usage-pacing-and-limits.md`](howto/usage-pacing-and-limits.md)), and holds and resumes for a limit name it too. When it is unknown, write `not_recorded` or `not_collected`, never a guess.

| id | work_key | member_model | bucket | usage_tokens | usage_money | measure_type | elapsed_sec | tier (opt) | load_level (opt) | knowledge_pulls (opt) | source_evidence | collected_at | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| K-0001 | `newsletter:draft:<run-id>` | Drafting member (`<model-family-A>`) | `<provider-A>/<bucket-A>` | `14200` (in: 9800, out: 4400) | `<currency> <amount>` | `actual` | `184` | `2` | `0` | `2 pulls / 12 KB` | Provider usage log `<log-id>` | `<YYYY-MM-DD hh:mm TZ>` | `recorded` |
| K-0002 | `meeting:review:<run-id>` | Drafting member (`<model-family-A>`) | `<provider-A>/<bucket-A>` | `not_recorded` | `not_recorded` | `substitute:elapsed_sec` (provider/launcher did not log tokens or money) | `312` | `1` | `1` | `not_collected` | Gate start/release log pair `<log-file>:<lines>` | `<YYYY-MM-DD hh:mm TZ>` | `recorded` |
| K-0003 | `research:summary:<run-id>` | Research member (`<model-family-B>`) | `not_collected` | `not_collected` | `not_collected` | `substitute:elapsed_sec` (token export not wired into collector yet) | `95` | `—` | `—` | `0 pulls / 0 KB` | Dispatcher log `<log-file>:<lines>` | `<YYYY-MM-DD hh:mm TZ>` | `recorded` |

## 見出し行と記入例（日本語）

基本の欄（`id`・作業キー・職員とモデル・バケット・トークン数・金額・物差しの種別・所要時間・根拠の出典・収集日時・状態）は常に持つ。任意の欄（区分・混雑段階・知識の参照）は、該当する仕組み（優先順位の区分・負荷や混雑の段階・引く設計）を使っている環境で加える。バケットの欄には、その実行が使った、別々に計量される枠やレート制限の名を書く（ペース報告や停止の棚と同じバケット名を使う）。ペースはバケット単位で判定し（28、[`howto/usage-pacing-and-limits.md`](howto/usage-pacing-and-limits.md)）、上限による保留・再開の記録にもバケットを書く。分からない時は `not_recorded` か `not_collected` と書き、推測で埋めない。

| id | 作業キー | 職員とモデル | バケット | トークン数 | 金額 | 物差しの種別 | 所要時間（秒） | 区分（任意） | 混雑段階（任意） | 知識の参照（任意） | 根拠の出典 | 収集日時 | 状態 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| K-0001 | `newsletter:draft:<run-id>` | 起案担当（`<モデル系統A>`） | `<提供元A>/<バケットA>` | `14200`（入力 9800・出力 4400） | `<通貨> <金額>` | `actual` | `184` | `2` | `0` | `2回 / 12 KB` | 提供元の使用記録 `<log-id>` | `<YYYY-MM-DD hh:mm TZ>` | `recorded` |
| K-0002 | `meeting:review:<run-id>` | 起案担当（`<モデル系統A>`） | `<提供元A>/<バケットA>` | `not_recorded` | `not_recorded` | `substitute:elapsed_sec`（提供元・起動役にトークンと金額の記録が無い） | `312` | `1` | `1` | `not_collected` | ゲート開始・解放の記録対 `<log-file>:<lines>` | `<YYYY-MM-DD hh:mm TZ>` | `recorded` |
| K-0003 | `research:summary:<run-id>` | 調査担当（`<モデル系統B>`） | `not_collected` | `not_collected` | `not_collected` | `substitute:elapsed_sec`（トークン出力が収集スクリプトに未接続） | `95` | `—` | `—` | `0回 / 0 KB` | 投入記録 `<log-file>:<lines>` | `<YYYY-MM-DD hh:mm TZ>` | `recorded` |

## Fixed vocabulary & collection rules ／ 固定語彙と収集の決め

- **Empty-field markers (fixed English vocabulary ／ 英語の固定語彙)**:
  - `not_recorded` — The data does not exist anywhere in the runtime or logs. ／ 記録がどこにも存在しない。
  - `not_collected` — The data exists upstream, but the collector does not gather it yet. ／ 記録は存在するが、まだ収集していない。
  - `—` — Optional column not applicable because that optional feature is not in use. ／ 任意の仕組みを未使用のため非該当。
- **`measure_type` values**: `actual` (tokens and/or money recorded directly) or `substitute:<metric>` (e.g., `substitute:elapsed_sec`, always paired with the reason). Never present elapsed wall-clock time as if it were token or monetary cost; elapsed time includes waiting and overlapping runs. ／ 経過時間は待ちと重複実行を含むため、トークンや金額の費用そのものとして示さない。
- **`status` values**: `recorded` (fixed English vocabulary, matching [`single-file-ledger.md`](single-file-ledger.md)). Write in English in every language version so scripts can count it. ／ 機械集計のため、どの言語の台帳でも英語で書く。
- **Idempotent collection**: Deduplicate by the unique dispatch/run key (`work_key`, which embeds `<run-id>`), so running the collector twice in the same collection cycle produces zero duplicate rows. ／ 冪等な収集：一意の投入キー（`<run-id>` を含む `work_key`）で重複排除し、同じ収集周期で2回走らせても行が重複しないようにする。
