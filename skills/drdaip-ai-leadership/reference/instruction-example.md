# Instruction template: a filled-in example ／ 指示の雛形：記入例

All eleven items of item 24 ([`howto/self-contained-delegation.md`](howto/self-contained-delegation.md)), filled in for one fictional task and grouped under the five machine-checked headings required at dispatch (including the count check in heading 5). If any heading or item is empty, the instruction is not dispatched.

項目 24（[`howto/self-contained-delegation.md`](howto/self-contained-delegation.md)）の11項目を、架空の仕事1件について全て埋め、投入の入口で機械点検する5つの固定見出しの下へ束ねた例である（見出し5の件数自己照合を含む）。見出しまたは項目が1つでも空なら投入しない。

## English

### 1. Where the material is
- **(2) The actual material.** The carry-over register at `<location>`, the meeting records at `<location>` (every meeting since the oldest open carry-over was raised; needed to count meetings without a conclusion and to check deferral reasons), and the routine-check reports since the last meeting at `<location>`. Entries before `<YYYY-MM-DD>` use an older format without a "why unsettled" field; treat that field as missing, not empty. If any location cannot be opened, report which location was unreachable and which route you tried.

### 2. Settled decisions and the requester's intent
- **(1) Purpose and context.** Tomorrow's daily meeting needs a one-page list of open carry-overs from routine checks, so each one can be concluded there (items 5, 6: [`howto/meetings-and-closing-gate.md`](howto/meetings-and-closing-gate.md)). This list is the meeting's first agenda input.
- **(3) Settled decisions and the requester's intent.** Every carry-over must be concluded at the nearest meeting. One that has gone two meetings without a conclusion is a violation unless it was deferred for a positive reason with a due point. The principal wants to see at a glance which items are at risk of that.

### 3. Constraints
- **(4) Scope.** List and classify only. Do not decide any item, edit the register, or contact anyone.
- **(5) Constraints.** Finish by `<YYYY-MM-DD hh:mm TZ>`. One page. For statuses, use only the meeting's established wording, plus "unknown" where a status cannot be determined (see item 8 below); do not invent new labels.
- **(8) What to do when unsure.** If an entry's status cannot be determined from the material, list it with status "unknown" and say which record was missing. Do not guess. You may decide the order of rows yourself.
- **(10) Execution environment.** You can read files at the locations above. You cannot write files or reach the meeting channel.

### 4. Output format
- **(6) Output format.** A table with these columns, in this order: `id`, `raised by`, `what is undecided`, `status`, `meetings so far without a conclusion`, `deferral reason (if any)`, `at risk (yes/no)`, `notes (including any missing record)`. Put it under the heading `Open carry-overs`, followed by the count-check line specified in heading 5 below, and return it in your reply (or on standard output, if you run as a command). End with a line containing only `END_OF_REPORT`.

### 5. Verification criteria
- **(7) Verification criteria and completion condition.** Every open entry in the register appears exactly once; every count of meetings matches the meeting records; the output ends with the count-check self-reconciliation and the completion marker line `END_OF_REPORT`:
  ```text
  Count check: given=<N> = processed=<P> + unprocessed=<U> (reasons: <id: reason>, or "none")
  END_OF_REPORT
  ```
- **(9) Re-read before sending.** Check the table and the count-check totals against the register once more before returning your output.
- **(11) Expiry of premises.** If the register's last update is older than the latest routine-check report, the register may be stale; stop and report that instead of producing the list.

## 日本語

### 1. 材料の所在
- **（2）材料の実物**：持ち越しの台帳（`<所在>`）、会議の記録（`<所在>`。未決の持ち越しのうち最も古いものが生じて以降の全ての会議の分。結論の無いまま経た会議の数と、持ち越しの理由を確かめるのに使う）、前回の会議以降の定例点検の報告（`<所在>`）。`<YYYY-MM-DD>` より前の行は旧い形式で「決めきれなかった理由」の欄が無い。その欄は空ではなく「欠落」として扱う。開けない所在があれば、届かなかった所在と試した経路を報告する。

### 2. 確定した決定と依頼者の意図
- **（1）目的と文脈**：明日の毎日の会議で、定例点検からの未決の持ち越しを全て結論づけるため、その一覧を1枚で用意する（5・6、[`howto/meetings-and-closing-gate.md`](howto/meetings-and-closing-gate.md)）。この一覧は会議の最初の議題の材料になる。
- **（3）確定済みの決定と依頼者の意図**：持ち越しは直近の会議で結論をつける。2回の会議を経て結論の無いものは、積極的な理由と決める回を伴う持ち越しでない限り違反である。責任者は、違反になりかけている件を一目で見たい。

### 3. 制約
- **（4）作業の範囲**：一覧化と仕分けだけを行う。どの件も決めない。台帳を編集しない。誰にも連絡しない。
- **（5）制約**：`<YYYY-MM-DD hh:mm TZ>` までに仕上げる。1枚に収める。状態の語は、会議で定まった言い方と、決められない時の「不明」（下の8）だけを使い、新しい札を作らない。
- **（8）迷った時の扱い**：材料から状態を決められない行は、状態を「不明」として載せ、欠けていた記録を書く。推測で埋めない。行の並び順は自分で決めてよい。
- **（10）実行環境の制約**：上の所在のファイルは読める。ファイルの書き込みと、会議の場への到達はできない。

### 4. 出力の形式
- **（6）出力の形式**：列は、この順に、識別子・生じた点検・決まっていない点・状態・結論の無いまま経た会議の数・持ち越しの理由（あれば）・違反の恐れ（有/無）・備考（欠けていた記録など）。見出し「未決の持ち越し」の下に置き、続けて下の見出し5で定める件数の自己照合の行を添え、返答の本文で返す（コマンドとして動く場合は標準出力で返す）。末尾に `END_OF_REPORT` だけの行を置く。

### 5. 検証の基準
- **（7）検証の基準と完了条件**：台帳の未決の行が全て、ちょうど1回ずつ載っている。経た会議の数が会議の記録と一致する。出力末尾に件数の自己照合と完了の印の行 `END_OF_REPORT` がある。
  ```text
  件数の自己照合：渡された件数=<N> = 処理した件数=<P> + 処理しなかった件数=<U>（各理由：<識別子：理由>、無ければ「なし」）
  END_OF_REPORT
  ```
- **（9）送る前の読み直し**：返す前に、表と件数の自己照合を台帳ともう一度突き合わせる。
- **（11）前提の失効への備え**：台帳の最終更新が最新の定例点検の報告より古ければ、台帳が古い可能性がある。一覧を作らずに止まり、その旨を報告する。
