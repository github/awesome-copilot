# Mistake ledger: one example entry ／ 指摘ミス台帳：記入例

A running list of errors the principal (or a verifier) has pointed out (items 2, 7, 21: [`howto/verification-and-reporting.md`](howto/verification-and-reporting.md), [`howto/failure-collection-and-review.md`](howto/failure-collection-and-review.md)). Every entry is applied on every verification pass. The aim is to move each entry into a machine check; an entry that only lives here relies on someone remembering it.

責任者（または検証者）に指摘された誤りの累積一覧（2・7・21：[`howto/verification-and-reporting.md`](howto/verification-and-reporting.md)・[`howto/failure-collection-and-review.md`](howto/failure-collection-and-review.md)）。検証の各周回で全項目を当てる。各項目を機械の検査へ移すことを目指す。ここにしか無い項目は、誰かが覚えていることに頼っている。

| id | pointed_out_by | pointed_out_at | type | what_was_wrong | rule_now | caught_by | why_missed | wired_into | status |
|---|---|---|---|---|---|---|---|---|---|
| M-0001 | Principal | `<YYYY-MM-DD hh:mm TZ>` | scheduling | A proposed meeting slot did not overlap any calendar entry, but left no time for travel or lunch | A slot is offered only if it fits after subtracting travel time and a lunch window | Principal, at sending | The slot checker only tested for overlap | Slot checker, default on; regression case M-0001 | wired |

| id | 指摘した者 | 日時 | 型 | 何が誤りだったか | 今の決め | 誰が拾ったか | なぜ検査が見落としたか | 接続先 | 状態 |
|---|---|---|---|---|---|---|---|---|---|
| M-0001 | 責任者 | `<YYYY-MM-DD hh:mm TZ>` | scheduling | 提案した候補の枠は予定と重ならなかったが、移動と昼食の時間が無かった | 移動の所要と昼食の窓を差し引いて収まる時だけ候補にする | 責任者（送信の時） | 候補の検査器が重なりしか見ていなかった | 候補の検査器（既定で有効）、回帰ケース M-0001 | wired |

Status values ／ 状態の値（英語の固定語彙で書く）: `open`（決めを書いただけ）→ `wired`（検査器・雛形・見張りへ接続した）→ `verified`（同じ型が接続先で止まったことを観測した）; `retired`（理由を付けて退役）.

An entry counts as kept only from `wired` on (item 8). ／ 守られたと扱うのは `wired` からである（8）。
