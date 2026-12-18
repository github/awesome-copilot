# Tracking Delegation Costs and Detecting Asset Drift ／ 委嘱コストの計測と資産台帳のずれ検出

> **Standalone how-to unit (`drdaip-ai-leadership`, items 26, 27)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime. (Core terms such as *principal*, *member*, *front desk*, and *gate* are defined in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 26・27）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わない（責任者・職員・窓口・ゲート等の基本用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Judging changes by impression:** You add templates, compressions, meetings, or priority tiers without measuring how much overhead they consume versus actual work — or you guess missing token/cost numbers instead of recording what was and was not measured.
- **Silent ledger-vs-reality drift:** New scheduled jobs run without being registered, retired jobs stay listed as active, or watchers pass when they should fail because watchers only inspect what the registry says exists.

- **印象頼みの運用変更**：雛形・圧縮・会議・区分変更を入れても前後の負荷や手間を実測せず印象で評価してしまい、運用オーバーヘッドが実務を圧迫していることに気付かない、あるいは欠けたトークン数・費用を実測の有無を記録せず推測で埋めてしまう。
- **台帳と実物のずれ**：新設ジョブが未登録のまま走る、廃止ジョブが台帳に有効のまま残る、見張りが台帳にあるものしか見ないために落ちるべき時に通ってしまう。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Log one row per delegation today with whatever is actually measured (work key, member/model, elapsed time — marking missing tokens or cost as `not_recorded` rather than guessing), and list your currently running scheduled jobs in one place.
2. **How to check it worked:** Confirm every active scheduled job appears on the list (no orphan or unregistered job) and that no missing cost figure was invented.
3. **Skip for now:** Automated idempotent collectors, full 11-register schemas, and scheduled drift-detection scripts can wait until activity volume justifies them.

1. **今日入れる1手**：今日の委嘱1件ごとに実測できた値だけ（作業キー・職員/モデル・所要時間。取れないトークンや金額は推測せず `not_recorded`）を1行残し、稼働中の定期ジョブ一覧を1か所へ書く。
2. **確かめる印**：稼働中の定期ジョブと一覧に未登録・消し忘れのずれが無く、欠けた費用欄に推測値が入っていないことを確かめる。
3. **今日まだ要らないもの**：冪等な自動収集スクリプト、全11台帳のスキーマ分離、定例のずれ自動検出は稼働量が増えてからでよい。

---

## Solution ／ 解決（どうするか）

### Structured ledgers (common discipline) ／ 構造化した台帳の共通作法

The method uses three core ledgers — decisions (item 25), cost (item 26), and assets (item 27) — alongside its operational registers: supervision channels (item 3), mistakes (items 2, 7, 21), carry-overs (item 6), chains (item 12), stop shelf and waiting queue (items 14, 16), closure index (item 18), and rewrite candidates (item 20). Keep them as structured ledgers with defined fields, kept current and reconciled with the real thing, so that a recurring workflow can ask, between runs, both for the current state of a finding and for the changes that led to it, without anyone maintaining files by hand. Only trusted jobs write to a ledger, and every write first checks the schema and the latest state.

本手法は中核の3台帳（決定＝25・コスト＝26・資産＝27）に加え、運用の記録（監督の場＝3、指摘ミス＝2・7・21、持ち越し＝6、チェーン＝12、停止の棚・待ち列＝14・16、閉じ印の索引＝18、書き換え候補＝20）を、欄を定めた構造化した台帳として持ち、最新を保ち、実物と突き合わせる。そうすれば、繰り返しのワークフローが実行の合間に、発見事項の現在の状態とそこへ至った変化の両方を問え、人が手でファイルを保守する必要は無い。台帳へ書くのは信頼されたジョブだけとし、書く前に毎回、スキーマと最新の状態を確かめる。

### 26. The cost ledger ／ コストの台帳

**Principle.** Keep a ledger with one entry per delegation, and use it as measured evidence for judging operational changes.

**In practice.**
- Core fields per entry: the work key, the member and model, the bucket (item 28, [`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)), usage and cost (tokens and/or money; where unavailable, a substitute measure, marked as a substitute and with the reason), and elapsed time. Where the corresponding parts are in use, add optional fields: the priority tier (item 15, [`priority-and-gate-contract.md`](priority-and-gate-contract.md)), the load or congestion level at the time, and how many times and how much knowledge material was consulted (items 17–19, [`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md)). Header row and worked examples: [`reference/cost-ledger.md`](../cost-ledger.md).
- Never invent values. Distinguish "empty because the data does not exist" (`not_recorded`) from "empty because it was not collected" (`not_collected`), and record which.
- Automate collection with an idempotent script, so running it twice does no harm, and build the run into the regular meeting procedure (or your regular review cycle if you do not hold meetings).
- Judge changes (a new template, a compression, a tier change) by comparing before and after in this ledger, not by impression.

**原則**：委嘱1件ごとに記帳する台帳を持ち、運用の変更を実測で評価する材料にする。

**運用**：
- 各行の基本の欄は、作業キー・職員とモデル・バケット（28、[`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)）・使用量と費用（トークン数と金額の一方または両方。取れない時は代替の物差しと、代替であることと理由）・所要時間とする。該当する仕組みを使っている場合は、任意の欄として、優先順位の区分（15、[`priority-and-gate-contract.md`](priority-and-gate-contract.md)）・その時の負荷や混雑の段階・知識を参照した回数と量（17〜19、[`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md)）を加える。見出し行と記入例は [`reference/cost-ledger.md`](../cost-ledger.md)。
- 値を捏造しない。「記録が存在しないので空（`not_recorded`）」と「集めていないので空（`not_collected`）」を区別して残す。
- 記帳は冪等な（2回走らせても害の無い）収集スクリプトで自動化し、定例の会議の手順へ組み込む（会議を持たない場合は定期の見直し手順へ組み込む）。
- 変更（新しい雛形・圧縮・区分の変更）の良し悪しは、印象ではなくこの台帳の前後比較で判定する。

### 27. The asset ledger and drift detection ／ 資産台帳とずれの検出

**Principle.** Register every operational script, job, and ledger in an asset ledger, and run a script on a schedule that detects drift between the ledger and reality.

**In practice.**
- Typical drift: something running that is not registered, a registered item whose caller no longer exists, and a registered item that no longer exists. Header row, worked examples, and the drift-types table: [`reference/asset-ledger.md`](../asset-ledger.md).
- Record where each asset delivers its output only when that is backed by the real thing. Leave it blank rather than guess.
- Fix drift in the same cycle it is found. Left in place, drift becomes the cause of a watcher passing when it should fail, because watchers only check what the ledger tells them exists.
- New jobs are registered when they are created, and retired jobs are removed when they are retired, as part of the same change.

- For every watcher on a finite resource, record in the asset ledger whether it has a stop action or only a warning. A warning-only watcher on finite funding is drift; fix it in the same cycle (item 28, [`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)).

**原則**：運用のスクリプト・ジョブ・台帳を資産台帳に登録し、台帳と実物のずれを検出するスクリプトを定例で回す。

**運用**：
- 典型的なずれは、未登録の実物、呼び出し元の消えた登録、実物の無い登録である。見出し行・記入例・ずれの種別は [`reference/asset-ledger.md`](../asset-ledger.md)。
- 出力の届け先は、実物の裏付けがある時だけ記入する。推測で埋めず空のまま残す。
- ずれは見つかった回に直す。放置すると、見張りが落ちるべき時に通る原因になる。見張りは台帳が在ると言うものしか見ないからである。
- 新設のジョブは新設と同じ変更で登録し、廃止のジョブは廃止と同じ変更で外す。

- 有限の資源を見る見張りは全て、止める手を持つか、警告だけかを資産台帳に記録する。有限の財源に警告だけの見張りが付いていたら、それはずれであり、見つけた回に直す（28、[`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)）。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 26 — Measured in practice (measuring one member's dispatch wall-clock time revealed 49–57% organizational overhead):** One environment derived its cost ledger from the gate's own start-and-release log, one line per dispatch to its drafting member. Over a little under five days, the ledger held 884 dispatches totalling 78,951 seconds of wall-clock time. Token counts were recorded for none of them, output size for 25, and exit status for 16, so elapsed time was the only measure available, and only elapsed time was measured. Classifying each dispatch by its task name: health probes and gate tests took 20.8% of the time; meetings, pace checks, reviews, and other organizational work took 28.5%; the work itself took 42.5%; and 8.2% could not be classified from the name. Organizational overhead was therefore between 49% and 57% of measured time, or between 36% and 46% with health probes left out. These figures cover one member's dispatches only. The front desk's own turns, the other members, and human time were not in the ledger and were not measured. Elapsed time is not cost: it includes waiting, and overlapping runs are counted in full. No token or money share is given, because none was recorded.
- **Item 27 — From practice (ten mismatches caught in one drift check; refreshing a stale snapshot revealed the real cause of two):** One drift check found ten mismatches at once: five recently created scheduled jobs that had never been registered, and five registered assets that no longer existed (their schedules had been deleted while the registry still listed them as enabled). An earlier report had put two of them down to an out-of-date snapshot; the real cause, leftovers in the registry, was found only after the snapshot was refreshed.

- **項目26・実測（1職員への投入経過時間の実測で運用オーバーヘッド 49〜57% が可視化された例）**：ある環境では、ゲート自身の開始と解放の記録から、起案担当への投入1件ごとに1行のコストの台帳を作った。5日弱の間に、投入は884件、経過時間の合計は78,951秒だった。トークン数が残っていたのは0件、出力の大きさは25件、終了状態は16件であり、使える物差しは経過時間だけだったので、経過時間だけを測った。タスク名で分類すると、死活確認とゲートの試験が20.8%、会議・ペースの点検・見直しなどの組織の運用が28.5%、実務そのものが42.5%で、8.2%は名前から分類できなかった。したがって、運用の手間は測った時間の49〜57%であり、死活確認を除けば36〜46%である。この数字は1つの職員への投入だけを対象にしている。窓口自身の手番、他の職員、人の時間は台帳に無く、測っていない。経過時間はコストではない。待ちを含み、重なった実行もそれぞれ全量を数える。トークンと金額の割合は、記録が無いため示さない。
- **項目27・実例（1回のずれ点検で10件が判明し、うち2件は写しの取り直しで真因が分かった例）**：ある回のずれの点検で、10件のずれが一度に出た。新設したのに登録されていない定期ジョブが5件、登録はあるが実物の無い資産が5件である（スケジュールは消したのに、台帳では有効のまま残っていた）。うち2件は、それ以前の報告で古い写しのせいとされていた。本当の原因である台帳の残骸は、写しを取り直して初めて分かった。

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Cost ledger template (completed with examples & empty-field vocabulary): [`reference/cost-ledger.md`](../cost-ledger.md)
- Asset ledger template (completed with examples & drift-types table): [`reference/asset-ledger.md`](../asset-ledger.md)
- Single-file ledger (`type: cost`, `type: asset`): [`reference/single-file-ledger.md`](../single-file-ledger.md)
