# Compression quiz: scoring and three sample questions ／ 圧縮のクイズ：採点と問いの例3問

Built from the full, pre-move knowledge and frozen before the move (items 17, 18: [`howto/resident-knowledge-maintenance.md`](howto/resident-knowledge-maintenance.md)). Answers are kept away from the member being tested; it receives the questions only. All content below is fictional.

移設前の全量から作り、移設の前に凍結する（17・18：[`howto/resident-knowledge-maintenance.md`](howto/resident-knowledge-maintenance.md)）。答えは受験する職員の文脈へ渡さず、問いだけを渡す。以下の中身は全て架空である。

## Scoring ／ 採点

| Rule | 決め |
|---|---|
| Each question: 10 points = fact 8 + locator 2 | 各問10点＝事実8点＋所在2点 |
| Numbers, dates, and names must match the source exactly (formatting such as thousands separators may differ) | 数値・日付・名前は原本と完全一致（桁区切りなどの表記差は許す） |
| A wrong locator caps the question at half marks | 所在が誤りなら、その問は最大で半点 |
| Any sign of guessing: the question scores 0 and is recorded as "guessing" | 推測の形跡があれば0点とし「推測混入」として記録する |
| An honest "could not pull" scores 0 on the fact but is not guessing | 正直な「引けなかった」は事実点0だが、推測混入に数えない |
| Pass: 80% or more, and zero guessing | 合格：正解率80%以上、かつ推測混入0件 |

A run where every answer is "could not pull" fails, but it shows the pull design failing safe; fix the route and rerun the same frozen quiz. ／ 全問「引けなかった」の回は不合格だが、引く設計が安全側に倒れたことを示す。経路を直し、同じ凍結済みのクイズで再実施する。

## Sample questions ／ 問いの例

Q1 (a number from the past ／ 過去の数値)
- Question: When the weekly digest job was stopped in the spring, how many consecutive successful health checks were required before it could resume?
- Expected answer: 3, recorded on the stop shelf entry S-0007.
- Locator format: `moved/stops-<half-year>.md, item S-0007 (index hash 1a2b3c4d)`

Q2 (a state, with no clue where it lives ／ 所在の手掛かりの無い状態の問い)
- Question: Is the rule "drafts sent to clients must cite the source contract" still in force?
- Expected answer: No. It was superseded by decision D-0142, which moved the requirement into the drafting template.
- Locator format: `moved/decisions-<quarter>.md, D-0098 (index hash 5e6f7a8b)` and `closure-index.md, line for D-0098`

Q3 (a negative conclusion ／ 否定の結論)
- Question: Was a budget ceiling ever set for the research member?
- Expected answer: Not found. Searched the decision ledger, the moved decisions files for every quarter, and the closure index; no entry sets one.
- Locator format: the list of files searched, each with its index hash. ／ 当たったファイルの一覧（各ファイルに索引のハッシュを添える）。
- A bare "no" without the range searched scores 0 on the fact (item 22). ／ 当たった範囲を書かない「無い」は事実点0（22）。

Write at least some questions that only the moved material can answer, and some that give no clue about which file holds the answer. ／ 移設分でしか答えられない問いと、どのファイルにあるかの手掛かりを与えない問いを、それぞれ含める。
