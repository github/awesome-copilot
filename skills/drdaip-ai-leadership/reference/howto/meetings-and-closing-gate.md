# Meetings, Closing Gate, and Decision Ledger ／ 会議の決定・閉会ゲート・決定台帳

> **Standalone how-to unit (`drdaip-ai-leadership`, items 5, 6, 8, 10, 25)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime. (Core terms such as *principal*, *member*, *meeting*, and *routine check* are defined in [`SKILL.md`](../../SKILL.md).) In this unit, every gathering that decides — regular or ad hoc — is a *meeting*, and the *decider* is whoever holds the decision on a ledger row (for a matter reserved to the principal, the principal).
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 5・6・8・10・25）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わない（責任者・職員・会議・定例点検等の基本用語は [`SKILL.md`](../../SKILL.md) を参照）。本単位では、決める場は定例・臨時を問わず「会議」（その回を「決める回」）と呼ぶ。台帳の行の決定を持つ者を「決める者」と呼び、「判断者へ出す」の判断者も同じ者を指す（責任者に留保された事項なら責任者）。

---

## Problem you are facing ／ 直面する課題

- **Endless deferral:** Agenda items roll from meeting to meeting on the team's own lack of preparation, with excuses like "no draft yet" or "not confirmed yet" — even though AI discussion does not deepen with waiting — and unresolved findings from routine checks bounce endlessly without ever hitting a meeting agenda.
- **Decisions that exist only in text:** A decision is agreed upon and written in notes, or a tool prints "success," yet the decision is never wired into a gate, checker, watcher, or template — so the same failure happens again.
- **Stacked meetings on stale state:** A new meeting opens before the previous meeting's decisions were applied, so the premises drift from the real state of things, creating conflicting or duplicate decisions and the same change applied twice.

- **終わらない先送り**：AI同士の議論は時間を置いても深まらないのに、「文案が無い」「確認中」といったチーム自身の準備不足を理由に持ち越しが続き、定例点検で出た未決も点検から点検へ転がり続ける。
- **文書止まりの決定**：会議で決めたことや道具の「成功」表示を完了とみなし、検査器・ゲート・見張り・雛形へ接続しないまま閉じて同じ失敗を繰り返す。
- **未適用の上に重なる会議**：前回の決定が実物へ適用されないまま次の会議を開き、前提と実物がずれて二重決定や二重適用が起きる。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Record every decision from today's review as one numbered row with an explicit enforcement target (which template, check, or script changes), and do not mark it closed until the real change is observed (`verified`) or assigned with an owner, deadline, and check.
2. **How to check it worked:** Count how many decisions ended as "text-only" (no enforcement target) and confirm none rolled over without a positive reason and due date.
3. **Skip for now:** Formal daily meetings, non-stacking meeting locks, and the full six-verb backlog-disposal workflow can wait until recurring meetings exist.

1. **今日入れる1手**：今日の見直しで決めたことを1件1行の番号付きで書き、必ず「どの雛形・検査・台本へ効かせるか（適用先）」を対にし、実物で確かめるまで完了にしない。
2. **確かめる印**：適用先の無い「文章だけの決め」が何件残っているかを数え、積極的な理由と期限の無い持ち越しが0件であることを確かめる。
3. **今日まだ要らないもの**：毎日の定例会議体、会議を重ねないロック運用、未適用山の6語処分フローは定期会議を回すようになってからでよい。

---

## Solution ／ 解決（どうするか）

### 5. Decide in the meeting ／ 議題はその回で決める

**Principle.** An agenda item is decided in the meeting where it comes up. "Let's discuss it again next time" is not a reason to defer: discussion among AI members does not deepen with waiting, and postponing it only reaches the same conclusion later. If the principal takes part and needs time to consider, that falls under the principal-judgment reason below, with a due point, not an open-ended postponement.

**In practice.**
- Deferral is allowed only for a positive reason to wait: the item is tied to an external date, it is technically impossible before a certain time, it needs a judgment only the principal can give, or the material physically cannot be had yet. Preparation that is the team's own work is never a reason.
- Every deferral records which reason applies and the meeting (or date) at which the item will be decided.
- A deferral with no reason or no due point counts as newly created backlog.
- Before setting any due point, first write when the work would finish if started now at full effort. A due point later than that needs one of the positive reasons above, stated in one line. Where items are registered in a ledger, registration refuses a due point later than the full-effort estimate when no reason is given. An estimate of how long the work takes is never itself permission to defer it, and a list of staged deadlines is no substitute for starting.
- If the team uses a motto or theme for its meetings, do not fix one for good. Decide at each meeting whether to have one at all, and which, and check it for staleness like any other rule.
- Where the team keeps its own charter (a norms document binding its members), have it gather principles already decided rather than invent new ones, give it explicit procedures for enacting, amending, and retiring a norm, and state in it that no norm can override a decision of the principal or of any other higher authority. A charter without an amendment procedure goes stale; a charter that can override the principal moves authority without anyone deciding to move it.
- Keep "rewrite the core document?" as a standing agenda item at every regular meeting, with "no change" as the default answer. The threshold and the required steps for a rewrite are defined once, in item 20 of [`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md); the meeting records only which answer it chose and, for a rewrite, the record of those steps.
- Count facts, not repetitions. When members hold different facts, a group tends to settle on what everyone already shares: a shared fact gathers weight each time it is repeated, while a fact held by one member never does, and adding members can make this worse. Before deciding, have each member list the facts it holds that it has not seen anyone else state, and carry that list in a narrow return channel (a short list attached to the agenda item) that the meeting must answer line by line. In the record, keep how often a point was repeated apart from how much evidence stands behind it. A fact held by one member is fixed in its own slot and is not overwritten by the volume of discussion. A unanimous start is not a sign that the information has been pooled.

**原則**：議題は、それが出た回で決める。「次回もう一度議論する」は持ち越しの理由にならない。AI同士の議論は時間を置いても深まらず、持ち越しても同じ結論に遅れて着くだけである。責任者が会議に加わり、考える時間を要する場合は、下の「責任者にしかできない判断」の理由に当たる。決める回を記録して扱い、期限の無い先送りにはしない。

**運用**：
- 持ち越してよいのは、待つ積極的な理由がある時だけである。外部の日付に紐付く、技術的に特定の時点より前には無理、責任者にしかできない判断が要る、材料が物理的にまだ得られない、のいずれか。チーム自身の工程である準備は理由にならない。
- 持ち越しには、どの理由に当たるかと、決める回（または日付）を記録する。
- 理由か決める回を欠いた持ち越しは、積み残しの新規発生として扱う。
- 期限を置く前に、今すぐ全力で着手したらいつ終わるかを先に書く。それより後の期限には、上の積極的な理由のどれかを1行で付ける。台帳に登録する環境では、理由の無いまま全力の見込みより後の期限を付けた登録を拒否する。所要の見込みは、それ自体が後ろ倒しの許可にはならない。段階ごとの締切を並べることは、着手の代わりにならない。
- 会議に標語や題目を置く場合も、固定しない。置くかどうかを含めて会議ごとに選び、他の決めと同じく陳腐化を点検する。
- チームが自前の規範文書（職員を拘束する根本の決め）を持つ場合は、新しい決めを作り出すのではなく、すでに決まった原則を束ねる形にする。規範の制定・改正・失効の手続を明記し、どの規範も責任者その他の上位の決定を上書きできないことを書いておく。改正の手続の無い規範文書は陳腐化する。責任者を上書きできる規範文書は、誰も決めないまま権限を移してしまう。
- 定例の会議の毎回に「中核の文書を書き換えるか」を常設の議題として置き、既定の答えを「変更なし」とする。書き換えの閾値と必須の手順は [`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md) の項目20の1か所でだけ定める。会議は、どちらの答えを選んだかと、書き換えた時はその手順の記録だけを残す。
- 繰り返しではなく事実を数える。職員がそれぞれ別の事実を持つ時、群れは全員が既に共有している事実に落ち着きやすい。共有の事実は繰り返されるたびに重みを増し、1人だけが持つ事実は増えない。人数を増やすと悪化しうる。決める前に、各職員に、自分が持っていて他の誰かが述べるのを見ていない事実を挙げさせる。その一覧を細い戻り経路（議題に添える短い一覧）に載せ、会議はそれに1行ずつ答える。記録では、ある点が何回繰り返されたかと、どれだけの根拠があるかを分けて持つ。1人だけが持つ事実は、独立の欄に固定し、議論の量で上書きしない。全員一致の出だしは、情報が持ち寄られた印ではない。

### 6. Carry-overs from routine checks are settled at the nearest meeting ／ 定例点検からの持ち越しは直近の会議で結論をつける

**Principle.** When a routine check produces something it cannot settle, the item is not passed from one check to the next. It is concluded at the nearest meeting: an ad hoc one if one is convened, otherwise the next regular one.

**In practice.**
- Register each carry-over in the ledger at the check where it arises: which check raised it, what is undecided, and why the check could not settle it.
- Registration places the item on the agenda of the next meeting to open, whether ad hoc or regular: automatically where the agenda is generated, or otherwise as a mandatory first step of meeting preparation. Give carry-overs a fixed slot in the meeting procedure, so they arrive as an agenda input and not as something someone has to remember.
- Record, for each carry-over, which meeting closed it and how.
- Cap (a policy value, not environment-dependent): a carry-over that reaches no conclusion at two consecutive meetings is treated as a violation and reported as one. The only exception is an item deferred for one of the positive reasons in item 5, with its due point recorded.

**原則**：定例点検で決めきれない件が出たら、点検から点検へ転がさない。直近の会議（臨時が立てば臨時、無ければ定例）で結論をつける。

**運用**：
- 持ち越しは、生じた点検の回に台帳へ登録する。どの点検で生じたか、何が決まっていないか、点検で決めきれなかった理由を書く。
- 登録すれば、次に開く会議（臨時・定例を問わない）の議題表へ載る。議題表を自動で作る環境では自動で、そうでない環境では会議の準備の必須の最初の手順で載せる。会議の手順に「定例点検からの持ち越し」の受け口を固定で置き、記憶頼みではなく議題の入力として届くようにする。
- 持ち越しごとに、どの会議でどう閉じたかを記録する。
- 上限（環境依存ではない方針の値）：2回続けて会議で結論が出なかった持ち越しは違反として扱い、違反として報告する。例外は、5 の積極的な理由で持ち越し、決める回を記録したものだけである。

### 8. The closing gate ／ 閉会ゲート（完了の定義）

**Principle.** A meeting is complete when every decision is either closed, or counts as passing, under the closing-gate treatment defined once in item 25, and is kept on the decision ledger until it is confirmed in the real thing. Deciding is not completion.

**In practice.**
- For each item, write the decision together with where it is applied (which procedure, job, checker, or document) and how the application is confirmed (what will be observed).
- Separate items that can be applied now from items whose effect can only be observed later. An item that can be applied now closes when it is applied and observed (`verified`). Some items cannot be observed yet: a change to the machinery still awaiting its first real run (item 23, [`machinery-regression.md`](machinery-regression.md)), or work handed to an owner with a deadline. Such an item passes this gate once the change is applied (`applied`) or the delegation is registered with an owner, a deadline, and a watcher (`delegated`). It stays on the decision ledger until it is verified in the real thing (item 25 below). An `applied` item names the first real occurrence it awaits and carries a watcher on it. Handing an item over does not by itself make it pass: an item that can be applied and observed now is closed as `verified`, not routed through `delegated`. Which rows count as closed, and which pass until a deadline or occurrence, follows the closing-gate treatment defined in item 25. The gate's verdict is fixed when the meeting closes: a row that later passes its deadline or expected occurrence without what it was awaiting — verification evidence for a `delegated` or `applied` row, the decision for a `raise` or `wait` row (and for a `delegated` row disposed of as `wait`, whichever of verification evidence or the decision corresponds to the earlier point that passed) — does not reopen the closed meeting. It becomes a mandatory first item of the next meeting, which opens to take it up but cannot close until the row is disposed of again.
- Write "did" (the operation) and "is" (the observed state, with the time it was observed) separately. "I turned it off" is not "it is off."
- Keep "decided" apart from "applied." For each decision that is marked `applied` (or applied and `verified` in the same meeting), judge application with a three-column table: where it was applied (the file, job, checker, or record), a content fingerprint of the applied state (for example, a hash of the file as it now stands), and a read-back (the applied text or setting read again from that place after writing). A decision whose row lacks any of the three does not count as `applied`, whatever the minutes say. Record the table in the evidence column of the decision ledger (item 25) as proof of application (for an `applied` row still awaiting its first real occurrence, this proves application rather than real-world verification). An agenda item stays open until every one of its decisions that claims to be applied is in the table, and every remaining decision has a valid closing-gate disposition under item 25 (`delegated`, `raise`, `wait`, `superseded`, or `text-only`).
- A decision counts as kept only once it is wired into the checker, gate, watcher, or template consulted at the point of action. A rule written in a document but not consulted at that point will be broken again, and the principal will have to correct the same thing twice.
- "Success" printed by a tool does not mean the effect has landed. Measure generation and ingestion separately.
- Never describe partial completion in words that sound like full completion. State what is done and what remains.
- For a weighty agenda item (one that changes a standing rule, a member's core document, or work the principal relies on), one exchange is not enough. Hold a second round before deciding, and give the opposing reading to a single representative of a model family other than the one that drafted the decision (item 2, [`verification-and-reporting.md`](verification-and-reporting.md)). Hand that representative only the agenda text and the decision text — not the discussion, the drafter's reasoning, or earlier rounds — so that it judges what was decided, not how the team got there. Record each objection and its disposition in the same meeting.
- Every set of minutes carries a summary section: the cross-cutting points of the meeting in a few lines, written after the items have been disposed of. Minutes without it are incomplete.
- The closing condition includes a machine match between agenda and decisions: every agenda ID has at least one decision ID or an explicit disposition under item 25, and every decision ID points back to an agenda ID (recorded either in the meeting's decision table or as an agenda-ID reference on the decision ledger row in item 25). The meeting does not close while the match shows a gap, while a weighty item still lacks its second round, or while a gate the meeting depends on has not passed in the same run. Without this match, an item that was registered on the agenda but never reached the minutes is lost silently.

**原則**：会議の完了は、全ての決定が、25で一度だけ定めた閉会ゲートの扱いの下で、閉じたものか通るものとなり、実物で確かめられるまで決定台帳に残された時点である。決めただけでは完了ではない。

**運用**：
- 議題ごとに、決定と、適用先（どの手順・ジョブ・検査器・文書か）と、確認の方法（何を観測するか）を対で書く。
- 今すぐ適用できる件と、効果を後でしか観測できない件を分ける。今すぐ適用できる件は、適用して観測した時点で閉じる（`verified`）。まだ観測できない件もある。初回の実地の回を待つ仕組みの変更（23、[`machinery-regression.md`](machinery-regression.md)）や、期限つきで担い手へ渡した仕事である。こうした件は、変更を適用した時点（`applied`）か、担い手・期限・見張りつきで委嘱を登録した時点（`delegated`）でこのゲートを通る。実物で検証されるまでは、決定台帳に残す（下の25）。`applied` の件は、待っている初回の実地の回を名指しし、そこに見張りを付ける。担い手へ渡すこと自体ではゲートを通らない。今すぐ適用して観測できる件は、`delegated` へ回さず `verified` で閉じる。どの行を閉じたものとして数え、どの行が期限または予定の回まで通るかは、25の閉会ゲートの扱いの定めによる。ゲートの成否は会議を閉じた時点で確定する。後から期限または予定の回を過ぎても、待っていたもの（`delegated`・`applied` の行なら検証の証跡、「判断者へ出す／待つ」の行なら決定、`delegated` のまま「待つ」行なら先に過ぎた時点に対応する検証の証跡または決定）が無い行があっても、閉じた会議を遡って崩すことはない。その行は次回会議の冒頭の必須議題となり、次回はその行を取り上げるために開くが、改めて処分するまで閉じられない。
- 「〜した（操作）」と「〜なっている（状態の実物と観測時刻）」を分けて書く。「切った」は「切れている」ではない。
- 「決めた」と「適用した」を分ける。`applied` とする決定（および同じ回のうちに適用して `verified` とする決定）ごとに、3列の表で適用を判定する。適用した所在（ファイル・ジョブ・検査器・記録）、適用後の状態の内容の指紋（例：今あるファイルのハッシュ）、読み戻し（書いた後に、その場所から改めて読んだ適用の文面か設定）である。3つのどれかを欠く行の決定は、議事録に何と書いてあっても `applied` に数えない。表は決定台帳（25）の証跡の欄へ適用の証跡として記録する（初回の実地の回を待つ `applied` の行では、これは適用の証跡であり、実地での検証の証跡とは区別する）。適用したと主張する決定が全て表に載り、残りの決定も25の閉会ゲートの扱い（`delegated`・`raise`・`wait`・`superseded`・`text-only`）を満たすまで、その議題は閉じない。
- 決定は、行動の時点で参照される検査器・ゲート・見張り・雛形へ接続されて初めて守られたと扱う。文書に書いても判定点で参照されない決めはまた破られ、責任者に同じ訂正を二度させる。
- 道具が「成功」と表示しても、効果が着地したとは限らない。生成と取り込みは別々に測る。
- 一部が済んだだけの状態を、全体が終わったように聞こえる言い方で書かない。済んだ範囲と残りを分けて書く。
- 重大な議題（常設の決め、職員の中核の文書、責任者が頼る仕事を変える議題）は、1往復で決めない。決める前に第2往復を置き、反対側の読みを、決定を起案した系統とは別のモデル系統の1代表に担わせる（項目2、[`verification-and-reporting.md`](verification-and-reporting.md)）。渡すのは議題文と決定文だけとし、議論の経過、起案者の理由、前の往復は渡さない。チームがどう至ったかではなく、何を決めたかを判定させるためである。異議ごとに、どう処分したかを同じ回のうちに記録する。
- 議事録には「まとめの節」を必ず置く。議題を処分した後に、その回を横に貫く要点を数行で書く。まとめの節の無い議事録は未完成とする。
- 閉会の条件に、議題と決定の機械の突き合わせを含める。全ての議題IDに、決定IDが1つ以上あるか、25の処分が明記されている。全ての決定IDが、元の議題IDを指している（議事録の決定一覧、または項目25の決定台帳の行に議題IDの参照として記録する）。突き合わせに欠けが1件でもある間、第2往復を済ませていない重大な議題が残る間、その回が依存する関門が同じ回のうちに通っていない間は、閉じない。この突き合わせが無いと、議題表に登録されたのに議事録へ届かなかった議題は、黙って落ちる。

### 10. Do not stack meetings ／ 会議を重ねない

**Principle.** The next meeting does not open until the previous one has passed its closing gate — the gate as defined in item 8, with the rows that count as closed or as passing under items 8 and 25. A row from a meeting that already passed its gate and closed, whose deadline passes only after that closing, does not block opening the next meeting: it is that meeting's mandatory first item, and that meeting cannot close until the row is disposed of again. If the previous meeting has not passed, the next meeting is postponed.

**In practice.**
- The reason: stacking new decisions on top of unapplied ones pulls the premises of the decisions away from the real state of things, and opens the door to double decisions and double application.
- Record the postponement together with the condition for resuming ("previous meeting has passed its gate") and put a watcher on that condition — machine-judged where it can be — whether or not a stop shelf is used; if using a stop shelf (item 14, [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)), register the postponed meeting there as well. Finish the open items of the previous meeting first, then hold the meeting.
- Postponement does not mean skipping. A recurring meeting still takes place within its own cycle once the previous one clears its gate (for a daily meeting, the same day).
- If the previous meeting has still not passed its gate when one or more later cycles end, do not hold catch-up meetings back to back once it clears. Hold one meeting that takes up the agendas of the missed cycle(s) and the current cycle, record each missed cycle in the postponement record (and on the stop shelf entry, if one is used), and count each missed cycle as a failure (item 9, [`failure-collection-and-review.md`](failure-collection-and-review.md)).

**原則**：前回の会議が閉会ゲート（8）を満たすまで、次の会議を開かない。閉会ゲートの定義は8の定めるとおりであり、閉じたもの・通るものとして数える行は8と25による。既にゲートを通って閉じた会議の行で、閉会の後に期限を過ぎたものは、次回を開くことを妨げない。その行は次回の冒頭の必須議題となり、次回は改めて処分するまで閉じられない。満たしていなければ次回は延期する。

**運用**：
- 理由：適用されていない決定の上に新しい決定を重ねると、決定の前提と実物がずれ、二重の決定と二重の適用の余地が生まれる。
- 延期は再開の条件（「前回が閉会ゲートを満たした」）とあわせて記録し、その条件に（機械で判定できる形で）見張りを付ける。停止の棚〔14、[`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)〕を使うかどうかによらない。棚を使う場合は、棚へも登録する。前回の未完了を先に仕上げてから開く。
- 延期は省略ではない。定期の会議は、前回がゲートを満たし次第、その周期の内側で開く（毎日開く会議なら、その日のうち）。
- 次の会議の周期（複数周期に及ぶ場合を含む）が終わっても前回が閉会ゲートを満たさない時は、満たした後に未開催ぶんの会議を続けて開かない。開けなかった周期と当期の議題を取り上げる1回の会議として開き、開けなかった各周期を延期の記録（停止の棚を使う場合は棚の記入）に残し、それぞれ失敗として数える（9、[`failure-collection-and-review.md`](failure-collection-and-review.md)）。

### 25. The decision ledger ／ 決定台帳

**Principle.** A meeting decision is not treated as recorded until it is entered in the ledger, one decision per line.

**In practice.**
- Each line holds: an id, the agenda id (`—` when not from an agenda item), the decision, who decided it, when, the owner, the deadline, where it is applied (required), the verification evidence, when it was verified, the supersession links (supersedes / superseded by), and a status (`open`, `delegated`, `applied`, `verified`, `superseded`, `text-only`). Header row and one example line: [`reference/decision-ledger.md`](../decision-ledger.md).
- When a decision has been checked, fill in its evidence on the spot. Do not leave it for later.
- The ledger feeds the closing gate (item 8): a row with an empty application target or without verification evidence does not close on the ledger — it is not marked `verified` — and its status stays `open`, `delegated`, or `applied` until verification evidence is filled in (a disposal verb `raise` or `wait` recorded in the evidence column under the closing-gate bullet below is not verification evidence). How such a row counts at the closing gate is defined in the closing-gate bullet below. The one exception that closes without real-world verification evidence is a row disposed of as text-only under the application-target bullet below: it closes under that bullet's own rule. A row counts as `verified` only when the evidence carries the four fields (item 22).
- Make the yardstick for completion match the definition of closing: a row that counts as passing under the closing-gate treatment below is not counted as incomplete before its deadline or expected occurrence. Once that point passes without what the row was awaiting — verification evidence for a `delegated` or `applied` row, the decision for a `raise` or `wait` row, or whichever of the two corresponds to the earlier point for a `delegated` row disposed of as `wait` — it counts as incomplete.
- **How rows count at the closing gate (item 8) is defined here, once.** Closed: `verified`, `superseded`, `text-only`. Passing until a deadline or expected occurrence, while staying on the ledger: `delegated` (owner, deadline, watcher), `applied` (watcher on its first real occurrence), and a row disposed of as `raise` or `wait` that records all four of: a positive reason, the decider, the deciding meeting (or date), and a watcher. A raise/wait row missing any of the four does not pass. Because `raise` and `wait` leave the status `open` (or `delegated`), record the disposal verb, `raise` or `wait`, in the evidence field, as in the ledger template; the status column keeps its six values. The gate reads that field to tell an `open` row that was disposed of from one that never was (an `open` row with no verb recorded there does not pass) and to recognize a `delegated` row that is also a `wait` row (which must meet both sets of requirements below). Items 8 and 10 apply this definition; they do not restate it.
- The application target must name a point of enforcement: the gate, checker, lint, watcher, or template that acts at the moment the decision matters. A target that is only a document does not fill the field. Count decisions without a point of enforcement as "text-only decisions" and report the count at every meeting. Each one is either wired in or recorded, with a reason, as accepted to remain text-only. A row accepted as text-only closes in its own way: its status becomes `text-only`, the reason is recorded in the evidence column in place of a real-world confirmation, and at the closing gate (item 8) it counts as closed. It does not stay open indefinitely, and it is re-examined whenever the method itself is reviewed.
- **Disposing of a backlog of unapplied decisions.** When decisions have piled up unapplied, do two things before disposing of any of them. First, give every decision its own numbered line in the ledger; a pile that exists only as a reported count cannot be disposed of. Second, check by machine, line by line, whether the decision has already been carried out somewhere (the procedure, job, checker, or template named as its target already contains it), and report the scope of that check together with the count. A count taken from one folder of meeting records does not exclude work carried out elsewhere, and a backlog counted that way leads to asking again about things already done. Then dispose of each line with exactly one of six verbs:
  - **apply** — status `applied`, then `verified` once observed;
  - **close as already done** — `verified`, with the evidence of where it was done;
  - **close as a duplicate or as having lost its premise** — `superseded`, linked to the decision or fact that replaced it;
  - **merge** into another line — `superseded`, linked to the line it was merged into;
  - **raise to the decider** — stays `open`, recording a positive reason, who decides, the single question to ask, and the meeting (or date) at which it will be put to them, with a watcher on it, and only for matters reserved to that person (item 4, [`role-and-boundary.md`](role-and-boundary.md));
  - **wait** — stays `open` or `delegated`, only with a positive reason under item 5 above, recording who will decide it and the meeting or date that will decide it, and with a watcher on the condition being waited for. A `wait` row that stays `delegated` meets both sets of requirements — owner, deadline, and watcher for `delegated`, and the four records of a wait — and passes only until the earlier of its deadline and its deciding meeting or date.
  "Carry over" is not one of the verbs. A line that was only carried over has not been disposed of.
- Adding more channels between members does not add coordination by itself. Fix facts that have been confirmed in the ledger, not in the conversation. When the ledger and the impression left by recent conversation disagree before an irreversible step, the ledger wins.

**原則**：会議の決定は、1件1行の台帳へ記入するまで、記録を閉じたものとして扱わない。

**運用**：
- 各行は、識別子・議題ID（議題から出たものでない時は `—`）・決定・決めた者・日時・担い手・期限・適用先（必須）・検証の証跡・検証日時・上書きの関係（何を置き換え、何に置き換えられたか）・状態（`open`・`delegated`・`applied`・`verified`・`superseded`・`text-only`）を持つ。見出し行と記入例1行は [`reference/decision-ledger.md`](../decision-ledger.md)。
- 照合が済んだ決定は、その場で証跡を埋める。後回しにしない。
- 台帳は閉会ゲート（8）の材料になる。適用先か検証の証跡が無い行は、台帳上は閉じない（`verified` にしない）。検証の証跡が埋まるまで状態は `open`・`delegated`・`applied` のいずれかに留まる（下の閉会ゲートの箇条で証跡の欄へ書く処分の語 `raise`・`wait` は検証の証跡ではない）。閉会ゲート上の扱いは、下の閉会ゲートの箇条で定める。実物の検証の証跡なしに閉じる唯一の例外は、下の適用先の箇条で文章だけで残すと処分した行であり、その箇条の規則で閉じる。行が `verified` になるのは、証跡に4欄（22）が揃った時だけである。
- 完了の判定の物差しと、閉じ方の定義を揃える。下の閉会ゲートの扱いで通るものとして数える行は、期限または予定の回より前に未完了と数えない。それを過ぎても待っていたもの（`delegated`・`applied` の行なら検証の証跡、「判断者へ出す／待つ」の行なら決定、`delegated` のまま「待つ」行なら先に過ぎた時点に対応する検証の証跡または決定）が無ければ、未完了と数える。
- **閉会ゲート（8）での数え方は、ここで一度だけ定める。** 閉じたもの：`verified`・`superseded`・`text-only`。台帳に残したまま、期限または予定の回までは通るもの：`delegated`（担い手・期限・見張り）、`applied`（初回の実地の回に見張り）、「判断者へ出す／待つ」と処分した行で、積極的な理由・決める者・決める回（または日付）・見張りの4つ全てを記録したもの。1つでも欠けた「判断者へ出す／待つ」の行は通らない。「判断者へ出す」「待つ」は状態を `open`（または `delegated`）のまま残すため、処分の語（`raise` か `wait`）を証跡の欄へ記録する（台帳の雛形と同じ。状態の欄は6つの値のまま）。ゲートはこの欄で、処分した `open` の行と処分していない `open` の行を見分け（欄に処分の語の無い `open` の行は通らない）、あわせて `delegated` のまま「待つ」行（下の両方の要件を満たす行）を識別する。8と10はこの定義を適用するもので、書き直さない。
- 適用先の欄には、効かせる点を書く。決定が効くべき時点で働くゲート・検査器・lint・見張り・雛形である。文書だけを書いた適用先は、欄を満たしたことにならない。効かせる点の無い決定は「文章だけの決め」として数え、会議ごとにその件数を報告する。1件ずつ、接続するか、文章だけで残すことを理由つきで記録するかのどちらかで処分する。文章だけで残すと処分した行は、固有の形で閉じる。状態を `text-only` とし、実物での確認の代わりに、その理由を証跡の欄へ記録する。閉会ゲート（8）では閉じたものとして数える。無期限に開いたままにはせず、方法そのものの見直しのたびに改めて当たる。
- **未適用の決定の山を処分する時**：未適用の決定が溜まったら、処分を始める前に2つを済ませる。1つ目に、全ての決定へ通し番号つきの1行を台帳に与える。件数として報告されるだけの山は処分できない。2つ目に、各行について、その決定がどこかで既に実施されていないか（適用先として名指しした手順・ジョブ・検査器・雛形に、既に入っていないか）を機械で確かめ、確かめた範囲を件数とともに報告する。会議記録の1つの置き場だけから数えた件数は、ほかで実施された分を除けていない。その数え方で処分を始めると、済んだことを聞き直すことになる。そのうえで、各行を次の6つの語のどれか1つだけで処分する。
  - **適用する**：状態は `applied`、観測できたら `verified`。
  - **実施済みとして閉じる**：`verified`。どこで実施されたかの証跡を付ける。
  - **既決の重複・前提の失効として閉じる**：`superseded`。置き換えた決定か事実へつなぐ。
  - **統合する**：`superseded`。統合先の行へつなぐ。
  - **判断者へ出す**：`open` のまま。積極的な理由、誰が決めるか、聞くべき1つの問い、それを出す回（または日付）を記録し、見張りを付ける。判断者に留保された事項（4、[`role-and-boundary.md`](role-and-boundary.md)）に限る。
  - **待つ**：`open` か `delegated` のまま。上の5の積極的な理由がある時だけ使い、誰が決めるかと決める回か日付を記録し、待っている条件に見張りを付ける。`delegated` のまま待つ行は、`delegated` の要件（担い手・期限・見張り）と「待つ」の4つの記録の両方を満たす。通るのは、期限と決める回（または日付）の早い方までである。
  「持ち越し」はこの語に含まれない。持ち越されただけの行は、処分されていない。
- 職員の間の連絡路を増やしても、それだけで協調は増えない。確認済みの事実は、会話ではなく台帳に固定する。不可逆な手順の前に、台帳と、直前の会話から受けた印象が食い違ったら、台帳に従う。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 5 — From practice (team's own preparation used to defer repeatedly):** Items kept rolling from meeting to meeting with reasons such as "no draft yet," "premise not yet confirmed," or "material not ready," each of them preparation the team itself owed. The principal observed that work which would have moved if the team had simply done it was still undecided after the meetings, and ruled that preparation the team owns is never a reason to defer; any deferral must name its positive reason.
- **Item 5 — Evidence status (motto, charter, and core-document standing item):** *No standalone incident is cited for rotating a meeting motto, for a charter's amendment procedure and its inability to override the principal, or for the standing "rewrite the core document?" agenda item. The deferral incident does not record them. Added on design grounds.*
- **Item 5 — Evidence status (facts held by one member):** *No standalone incident from practice is cited; this rule is adopted on design grounds, informed by peer-reviewed human "hidden profile" research (for example, Lightle, Kagel, and Arkes, "Information Exchange in Group Decision Making: The Hidden Profile Problem Reconsidered," Management Science, 2009, 55(4), 568–581). As background on LLM groups, a preprint reports that groups of language-model agents follow facts held in common over decisive facts held by single agents, worsening with group size, and recovering when a narrow channel shows who holds which fact (Huang, Zhou, Li, Hong, Tan, Qin, and Ren, "More Agents, More Echo: Why LLM Multi-Agent Systems Overlook What Only One Agent Knows," 2026, arXiv:2612.24280, https://arxiv.org/abs/2612.24280, not peer-reviewed). Because that paper is a preprint, it is cited as background only and is not used as a basis for the rule.*
- **Item 6 — From practice (stale snapshot passed from check to check all night):** An hourly drift check flagged the same stale snapshot from one evening into the next morning. Each routine check reported it again as "material for the retrospective" and passed it along. None of them could settle it, and none put it on a meeting agenda. It was closed only when the next morning's meeting took it up. Carry-overs from routine checks now go onto the next meeting's agenda at the check where they arise.
- **Item 8 — From practice (tool "success" hid missing ingestion):** A tool reported "success" for loading material into a shared store, and the item was recorded as done. When the store itself was later queried, part of the material was not there: the tool had accepted the input, but the store had not taken it in. Generation and ingestion are now measured separately, and loading is closed only once the store returns the content.
- **Item 8 — From practice (a single round closed the meeting and lost an agenda item):** A meeting closed after a single exchange. An agenda item about how the meeting itself should deliberate had been registered but never reached the minutes, and the loss was found only at the next meeting. The second round for weighty items, the opposing reading from another model family, the summary section, and the agenda-to-decision ID match were adopted together in response.
- **Item 8 — From practice (decided, recorded, not landed):** When a previous meeting's decisions were checked against the real things, a few had never landed, although all had been recorded as decided and the meeting had closed. The location, fingerprint, and read-back table now stands between "decided" and "applied."
- **Item 10 — From practice (postponement without a shelf entry stayed stopped for hours):** A daily meeting was postponed because the previous one had not yet passed its closing gate, and its scheduled run was switched off. The stop was not put on the stop shelf (the registry of stopped items defined in item 14), and nothing watched for the condition to resume. The meeting stayed stopped for many hours after the previous one had closed, until the principal noticed and asked for it to start. A postponement is now registered as a stop, with "previous meeting has passed its gate" as a resume condition a machine can judge, and a watcher on it (item 14, [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)).
- **Item 10 — Evidence status (merging missed cycles into one meeting and counting missed cycles as failures):** *No standalone `From practice` incident is cited; the postponement incident above does not record a postponement crossing a full cycle. Added on design grounds to keep "postponement does not mean skipping" consistent with "do not stack meetings."*
- **Item 25 — From practice (a backlog reported as a count could not be disposed of):** A meeting reported a large number of unapplied decisions, but most of them had no numbered line of their own; they were scattered across the indexes of several earlier meetings, so none could be taken up one at a time. The count had also been taken only from the folder of meeting records, so decisions already carried out elsewhere were counted as unapplied, and the team came close to asking about them again. A numbered ledger and a machine check for prior application now come before any disposal. (The rest of item 25 was adopted on design grounds as the structured backing for item 8's closing gate.)

- **項目5・実例（チーム自身の準備不足を理由に先送りが続いた例）**：議題が「文案が無い」「前提の確認がまだ」「材料が揃っていない」といった理由で、会議から会議へ持ち越され続けた。どれもチーム自身が負う準備である。責任者は、言い訳せずにやれば進んだはずのことが会議を越えても決まっていないと述べ、チーム自身の工程である準備は持ち越しの理由にならないと決めた。持ち越す時は、どの積極的な理由に当たるかを明記する。
- **項目5・根拠の状態（標語・規範文書・中核文書の常設議題）**：*会議の標語を固定しないこと、規範文書の改正手続と責任者の決定を上書きできないこと、および「中核の文書を書き換えるか」の常設議題に、引用できる単独の実例は無い。持ち越しの実例は、それらを記録していない。設計上の理由で足した。*
- **項目5・根拠の状態（1人だけが持つ事実）**：*引用できる実地の単独の実例は無い。本規則は、査読のある人間の「隠れたプロフィール」研究（例：Lightle・Kagel・Arkes、"Information Exchange in Group Decision Making: The Hidden Profile Problem Reconsidered"、Management Science、2009年、55(4)、568–581）を踏まえ、設計上の理由で採っている。LLM エージェントの群れに関する背景として、決め手となる単独所持の事実より共有の事実に従い、人数とともに悪化し、誰がどの事実を持つかを示す細い経路で回復したと報告する査読前の原稿がある（Huang ほか、"More Agents, More Echo: Why LLM Multi-Agent Systems Overlook What Only One Agent Knows"、2026年、[arXiv:2612.24280](https://arxiv.org/abs/2612.24280)、査読前）。査読前であるため、この原稿は背景として挙げるに留め、決めの根拠にはしない。*
- **項目6・実例（同じずれが点検から点検へ一晩中転がった例）**：毎時のずれの点検が、ある晩から翌朝まで、同じ「古い写し」を検出し続けた。定例点検は各回とも「反省会の材料」として再び報告して次へ回すだけで、どの回も決めきれず、会議の議題にも載せなかった。閉じたのは翌朝の会議で取り上げた時である。以後、定例点検からの持ち越しは、生じた回に次の会議の議題へ載せる。
- **項目8・実例（道具の「成功」表示の裏で取り込みが漏れていた例）**：共有の置き場へ資料を入れる道具が「成功」を返し、その件は済みとして記録された。後で置き場そのものを照会すると、資料の一部が無かった。道具は入力を受け付けていたが、置き場には取り込まれていなかった。以後、生成と取り込みを別々に測り、置き場から中身が返ることを確かめて初めて閉じる。
- **項目8・実例（1往復で閉会し、議題が1件落ちた例）**：ある会議が1往復で閉じた。会議の熟議の仕方そのものを扱う議題が議題表に登録されていたのに議事録へ届かず、落ちたことは次の会議で初めて分かった。これを受けて、重大な議題の第2往復、別系統による反対側の読み、まとめの節、議題IDと決定IDの突き合わせを一度に採った。
- **項目8・実例（決めて記録したが着地していなかった例）**：前回の会議の決定を実物で当たると、いずれも決定として記録され会議も閉じていたのに、数件が着地していなかった。以後、「決めた」と「適用した」の間に、所在・指紋・読み戻しの表を置く。
- **項目10・実例（延期を停止の棚へ載せず何時間も止まった例）**：前回が閉会ゲートを満たしていなかったため、毎日の会議を延期し、その定時の起動を切った。止めたことは停止の棚（項目14で定める停止項目の登録台帳）に登録されず、再開の条件を見る見張りも無かった。前回が閉じた後も会議は何時間も止まったままで、責任者が気付いて起動を求めるまで動かなかった。以後、延期は停止として登録し、「前回が閉会ゲートを満たした」を機械で判定できる再開条件とし、見張りを付ける（14、[`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)）。
- **項目10・根拠の状態（周期を越えた延期の1回統合と失敗計上）**：*引用できる単独の実例記録は無い。上の延期の実例は周期をまたぐ延期を記録していない。「延期は省略ではない」と「会議を重ねない」を両立させるため、設計上の理由で足した。*
- **項目25・実例（件数で報告された山を処分できなかった例）**：会議で未適用の決定が多数あると報告されたが、大半は通し番号つきの行を持たず、過去の複数の会議の索引に散っていたため、1件ずつ取り上げられなかった。件数は会議記録の置き場だけから数えたもので、ほかで実施済みの決定まで未適用に数え、聞き直しかけた。以後、処分の前に通し番号の台帳と、実施済みかどうかの機械判定を置く。（項目25の残りは、項目8の閉会ゲートを支える構造上の設計によるものである。）

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Decision ledger template: [`reference/decision-ledger.md`](../decision-ledger.md)
- Collecting every failure & pre-closing review: [`failure-collection-and-review.md`](failure-collection-and-review.md)
- Registering a postponed meeting on the stop shelf: [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)
