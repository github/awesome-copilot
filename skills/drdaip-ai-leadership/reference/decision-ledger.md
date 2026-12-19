# Decision ledger: header row and one example ／ 決定台帳：見出し行と記入例

One decision per line (items 8, 25: [`howto/meetings-and-closing-gate.md`](howto/meetings-and-closing-gate.md)). `applied_to` is required. Every row also records, in `agenda_id`, the agenda item the decision came from (`—` when it did not come from an agenda item), so that each decision points back to its agenda item (item 8). A row is marked `verified` only when `applied_to` is filled and `evidence` carries the four fields (location; fingerprint; observed time with zone; read-back — item 22); otherwise its status stays `open`, `delegated`, or `applied` (item 25). A row disposed of as text-only (item 25) is the exception: it closes with status `text-only` and its reason in the evidence column. Supersession is recorded in both directions. Times carry their time zone.

1件1行で記入する（8・25：[`howto/meetings-and-closing-gate.md`](howto/meetings-and-closing-gate.md)）。`applied_to` は必須である。各行は、その決定が出た議題を `agenda_id` にも記録する（議題から出たものでない時は `—`）。これにより、各決定から元の議題へ辿れる（8）。行が `verified` になるのは、`applied_to` が埋まり、`evidence` に4欄（所在・指紋・ゾーン付きの観測時刻・読み戻し、22）が揃った時だけであり、それ以外は状態を `open`・`delegated`・`applied` のいずれかに留める（25）。文章だけで残すと処分した行（25）は例外であり、状態 `text-only` で、その理由を証跡の欄へ記録して閉じる。上書きの関係は双方向に記録する。時刻にはタイムゾーンを付ける。

| id | agenda_id | decision | decided_by | decided_at | owner | deadline | applied_to | evidence | verified_at | supersedes | superseded_by | status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D-0001 | AG-0001 | Carry-overs from routine checks are placed automatically on the agenda of the next meeting to open | Regular meeting | `<YYYY-MM-DD hh:mm TZ>` | Front desk | `<YYYY-MM-DD hh:mm TZ>` | Meeting procedure, "Inputs" section; agenda-building script | location: `<agenda file>`, `<line>`; fingerprint: `<content hash or run id>`; observed_at: `<YYYY-MM-DD hh:mm TZ>`; read-back: a test carry-over registered at a routine check, re-read under "Carry-overs" in the next meeting's agenda | `<YYYY-MM-DD hh:mm TZ>` | — | — | verified |

| id | 議題ID | 決定 | 決めた者 | 日時 | 担い手 | 期限 | 適用先 | 検証の証跡 | 検証日時 | 置き換えたもの | 置き換えられた先 | 状態 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D-0001 | AG-0001 | 定例点検からの持ち越しは、次に開く会議の議題表へ自動で載せる | 定例の会議 | `<YYYY-MM-DD hh:mm TZ>` | 窓口 | `<YYYY-MM-DD hh:mm TZ>` | 会議の手順「入力」の節、議題表を作るスクリプト | location: `<議題表のファイル>`、`<行>`; fingerprint: `<内容のハッシュか実行の識別子>`; observed_at: `<YYYY-MM-DD hh:mm TZ>`; read-back: 定例点検で試しに登録した持ち越しを、次の会議の議題表の「持ち越し」欄で読み直した | `<YYYY-MM-DD hh:mm TZ>` | — | — | verified |

Status values ／ 状態の値: `open`（未着手）→ `delegated`（担い手・期限・見張りを登録済み、期限前）または `applied`（適用済み・実地未検証）→ `verified`（検証済み）; `superseded`（置き換え済み）; `text-only`（文章だけで残すと処分し、理由を証跡に記録して閉じた）.

The status column always holds one of these six values, in English, in every language version of the ledger, so that scripts can count it. The Japanese in parentheses is a gloss only. ／ 状態の欄は、どの言語の台帳でも、上の6つの英語の値のいずれかで書く。機械で数えられるようにするためである。括弧内の日本語は対訳であり、欄には書かない。

Closing gate ／ 閉会ゲート: which rows are closed, which rows pass until a deadline or occurrence, and on what recorded conditions, is item 25's closing-gate treatment. ／ どの行が閉じたものか、どの行がどの条件で期限または予定の回まで通るかは、25の閉会ゲートの扱いによる。

Disposal verbs for a backlog ／ 未適用の山の処分語彙: `apply` → `applied`/`verified`; `close-done` → `verified`; `close-duplicate-or-premise-lapsed` → `superseded`; `merge` → `superseded`; `raise` → stays `open`; `wait` → stays `open`/`delegated`. The verbs are defined, with the records each one requires, in item 25 of the how-to; whether a `raise`/`wait` row passes the closing gate, and until when, is also item 25's closing-gate treatment. Record the verb in the evidence field; when the row closes as `verified`, write the verb together with the four evidence fields. "Carry over" is not a disposal. ／ 処分の語は証跡の欄に書く。行が `verified` で閉じる時は、処分の語と4欄を併記する。状態の欄は上の6つの値のままとする。処分語の定義（それぞれに要る記録を含む）と、「判断者へ出す／待つ」の行が閉会ゲートを通る条件と期限は、ハウツーの25による。「持ち越し」は処分ではない。
