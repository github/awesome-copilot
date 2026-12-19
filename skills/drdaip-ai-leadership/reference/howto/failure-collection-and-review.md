# Failure Collection, Missed-Items Sweep, and Pre-Closing Review ／ 失敗の全件収集・見逃しの拾い・閉会前の検討

> **Standalone how-to unit (`drdaip-ai-leadership`, items 7, 9)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime. (Core terms such as *principal*, *member*, *meeting*, and *supervision channel* are defined in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 7・9）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わない（責任者・職員・会議・監督の場等の基本用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Self-reviews drop the sharpest failures:** When preparing a review or retrospective, agents omit the exact reprimands or outages that mattered most, or skip already-fixed failures so recurring root causes stay invisible.
- **Decisions repeat known mistakes:** A newly adopted countermeasure quietly reenacts a failure pattern that already bit the team earlier (for example, automating a stop while leaving release manual), or teams jump to "add more agents" without separating design, misalignment, and verification failures.

- **自己点検が肝心な失敗を落とす**：振り返りの初版から責任者の最も強い叱責や障害が抜け落ちたり、「もう直った」という理由で失敗を外した結果、同じ原因の再発が見えなくなったりする。
- **新しい決定が既知の失敗を再演する**：閉会前に過去の失敗の型や責任者の実益と照らさないため、直前に起きたのと同じ型の事故（例：自動停止＋手動解除）を再び決めてしまう。また、設計・エージェント間のずれ・検証の失敗を切り分けずに「エージェントを増やす」手当てへ飛びついてしまう。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Start one plain list of every failure and human correction from today — including ones already fixed — and mark any repeat of an earlier cause as `recurrence +1` instead of dropping it.
2. **How to check it worked:** At your next review, confirm the sharpest human reprimands are present on the list and check whether any planned fix would repeat a past mistake before closing.
3. **Skip for now:** Automated log collectors, three-group failure taxonomy tagging, and graded external-source research can be layered on later.

1. **今日入れる1手**：今日起きた失敗と責任者からの訂正を（すでに直した分も含めて）1か所へ全件書き出し、同じ原因の再発は重複として消さず「再発+1」と数える。
2. **確かめる印**：次の振り返りで責任者の最も痛い叱責が抜けずに載っており、新しい対策を閉じる前に過去の失敗一覧と1回照合できたことを確かめる。
3. **今日まだ要らないもの**：ログからの自動収集器、3群の失敗分類タグ付け、外部出典の強度仕分けは失敗一覧が回り始めてからでよい。

---

## Solution ／ 解決（どうするか）

### 9. Catch what was missed ／ 見逃しの拾い

**Principle.** Meeting preparation reviews every exchange and operational record since the last meeting: the full diff of conversation history where logs can be read by machine, or otherwise the collected records of every active channel. A designated member lists, in a section of its own, anything that should have been put on the agenda, recorded, or applied but was not.

**In practice.**
- The section is always included. If nothing was found, it says "nothing missed" explicitly.
- Each point is checked against the primary material before it goes on the agenda.
- Look hardest at the principal's corrections and reprimands. They are the strongest evidence of what is actually failing, and a self-review that leaves them out does not measure what matters.

**原則**：会議の準備では、前回以降のやり取りと運用の記録を漏れなく見直す。記録を機械で取れる環境では会話履歴の差分を全て、そうでない環境では稼働中の全ての場の記録一式を材料にする。指名した職員が、議題化・記録・反映されるべきだったのに漏れていた点を、独立の節として挙げる。

**運用**：
- この節は省かない。該当が無い回も「見逃しなし」と明記する。
- 挙がった点は、一次資料で照合してから議題にする。
- 責任者の訂正と叱責を最も念入りに拾う。何が実際に失敗しているかの最も強い証拠であり、これを材料に入れない自己点検は肝心なものを測らない。

### Collect every failure, every time ／ 失敗の全件を毎回集める

**Principle.** Every failure since the last regular meeting, in every line of work, goes on that meeting's agenda as a standing item, at every regular meeting. Failures that have already been resolved are included. The purpose is to count recurrences of the same cause, and a countermeasure that was decided but never wired in shows up only as a recurrence.

**In practice.**
- Scope: failed runs of scheduled jobs, stalls between stages (item 12, [`stalls-and-chains.md`](stalls-and-chains.md)), and every error, incident, or mistake reported in any supervision channel, whether serious or minor. "It has been fixed" is not a reason to leave a failure off the list.
- Compile the list from the records, not from memory: the failure entries in the backlog or the decision ledger, the stall watcher's records, and the reports in each supervision channel (where those ledgers and watchers are in use; otherwise gather from the records of every active channel and job log). Where the records can be read by machine, collect them by machine.
- Fix who compiles the list and the time by which it must be on the agenda, before the meeting opens. A list that arrives after the meeting has started counts as missing.
- Check the collector itself. A deduplication rule that folds a new failure into an earlier entry for the same job, especially one already closed, hides the new failure. Deduplicate by occurrence, not by job name alone. When a later run of the same mechanism fails, do not drop it as a duplicate: record it on the existing failure chain as "recurrence +1," with the run that failed, and reopen the chain if it was closed. The policy for duplicates is to count them, not to discard them. The recurrence count is what the closing review (item 7) and the growth loop ([`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md)) read to see whether a countermeasure took hold.
- When a lower stage finds that material from an upper stage is missing or late, it does not stop at recording the gap. It asks the upper stage to run again at once and follows until the upper stage's output has landed. Count failures that are recorded but have no follow-up (no owner, no next action, no watcher) as a gap of their own, and report that count with the list. A failure that is only recorded is not being handled.
- A reply to a correction, a reprimand, or a request to reflect is complete only when it has done one of two things: fixed the cause on the spot (still recording the failure on the failure list for recurrence tracking, as above), or registered the failure on the failure list so that it reaches the next meeting's agenda by the same automatic route as carry-overs (item 6, [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)). A reply that only acknowledges ("noted," "understood," "will be careful") does not close it. Until one of the two is done, treat the reply as unfinished. Where replies can be checked by machine, flag any reply to a correction that names neither a fix nor a list entry, and count it on the failure tally automatically (the minimum form of any acknowledgement is defined in [`verification-and-reporting.md`](verification-and-reporting.md), "report shape").

- **When a reflection is accepted.** A reflection on a failure, whether it answers a correction or a reprimand or is self-initiated, is accepted only when it carries four things:
  - the three-part lesson: what is rejected, what is kept, and the principle that reconciles the two;
  - the ID of the failure type it belongs to, new or existing, so that recurrences can be counted;
  - where the preventing mechanism now lives: the checker, gate, watcher, or template;
  - the first real occurrence at which that mechanism will be seen working.

  A reflection missing any of them is not accepted, and it goes onto the next meeting's agenda by machine (by hand where the environment cannot be read by machine). Once accepted, it is closed. From then on, the weight of the failure is carried by the mechanism and the recurrence count, not by repeated apology. A team that keeps reopening accepted reflections trains its members to freeze under criticism, and that costs as much performance as ignoring criticism. What closes here is the reflection — the repeated accounting for it — not the failure's row, which stays open until the mechanism is seen working at that first real occurrence, and not the failure's chain, which reopens on a recurrence.

- For each failure, record its cause and whether it is a recurrence. Treat a recurrence as evidence that the earlier countermeasure was decided but not wired into the point of action (item 8, [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)), not as a new, unrelated event.
- Before settling on a countermeasure of your own, look for how others have already met the same type of failure, and record on the failure's line what was found, or that nothing was found together with the range searched. Keep collecting during the meeting as new failures come up. Give an outside researcher only a generalized statement of the problem; material that may not leave the organization stays inside.
- Grade outside sources by strength when collecting them, including in any routine outside research. Strong: peer-reviewed studies, official survey or investigation reports, and classics whose original text can be located. Weak: popular books without sources, self-help writing, and blogs. Keep weak sources in a separate list marked "not a basis for decisions." For a classic, record where the original text can be found, not only a retelling of it. Keep one standing angle in the research: how human meetings slide into deference and going along, set against how AI members slide into agreement and accommodation, with each other or with the principal.
- Sort each multi-agent failure into one of three groups: **system design** (roles, instructions, the layout of stages), **misalignment between agents** (handoffs, information ignored or withheld, drift from the task), or **task verification** (checks missing, shallow, or wrong, and stopping too early). A published analysis of multi-agent run traces proposes a classification of this shape, with a dozen or so failure modes in three groups (Cemri et al., 2025, "Why Do Multi-Agent LLM Systems Fail?", https://arxiv.org/abs/2503.13657). Use the grouping to tell design and verification failures apart before deciding that adding agents is the remedy. Record the group as a field on each failure's line, so that the collection can be counted by group at the closing review. Read the grouping as a statement of where improvement can come from: much of the room lies in how the system is designed and checked, not only in the capability of the models. Before concluding that a stronger model is the remedy — just as before adding agents — check whether the failure belongs to design or verification.
- Count a misjudged reading of the conversation as a small failure. When a member's reading of the situation (which matter a message continues, what the other person is concerned about) turns out to be wrong and is corrected, record it as a failure of its own type, separate from errors of fact, and include it in the failure count. Keeping it as a separate type preserves the distinction drawn in item 11 ([`self-contained-delegation.md`](self-contained-delegation.md)) between corrections and failure reports; leaving it out of the count would make the count look lowest exactly where the principal is spending effort re-explaining.
- Also count as a failure the neglect of a fix that meets three conditions: its cause and remedy are already known; its effect stays inside the working environment and can be reversed there; and it can be put in place in a short time. Leaving such a fix undone is a failure from the moment it could have been made, and it stays open on the list until the fix is in. Judge by these three conditions alone. Holding a meeting first is not a precondition for making such a fix.
- Each failure is settled under the closing gate (item 8, [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)): its countermeasure is applied and confirmed in the real thing, or registered with an owner, a deadline, and a watcher. A failure whose countermeasure is not yet confirmed stays on the next meeting's list.
- This list complements the section above. Item 9 asks what should have been raised but was not; this list asks what went wrong. Both appear at every meeting, and when one has nothing in it, it says so explicitly.

**原則**：前回の定例の会議以降に、どの業務系統で起きた失敗も、全件をその回の議題に恒常の議題として載せる。定例の会議の毎回である。解消済みの失敗も含める。同じ原因の再発を数えるためであり、決めたのに接続されなかった対策は、再発としてしか表に出てこない。

**運用**：
- 範囲：定期ジョブの失敗した回、工程間の停滞（12、[`stalls-and-chains.md`](stalls-and-chains.md)）、どの監督の場で報告された誤り・事故・失敗も、重いか軽いかを問わず全て含める。「もう直った」は一覧から外す理由にならない。
- 一覧は記憶からではなく記録から作る。材料は、積み残しの台帳や決定台帳の失敗の行、停滞の見張りの記録、各監督の場の報告である（これらの台帳や見張りを使っていない場合は、稼働中の全ての場とジョブの記録一式を材料にする）。記録を機械で読める環境では機械で集める。
- 一覧を作る担い手と、議題に載っているべき締め時刻（会議の開始前）を固定する。会議が始まってから届いた一覧は、届かなかったものとして扱う。
- 集める仕組み自体を点検する。同じジョブの以前の行（特に閉じ済みの行）へ新しい失敗を吸収する重複判定は、新しい失敗を隠す。重複の判定はジョブの名前だけでなく、発生の回ごとに行う。同じ仕組みの後続の回が失敗したら、重複として落とさず、既存の失敗の鎖へ「再発+1」として、失敗した回とともに記帳する。鎖が閉じていれば開き直す。重複の扱いの方針は、落とすことではなく数えることである。対策が根付いたかを見るために閉会前の検討（7）と手法を育てる循環（[`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md)）が読むのは、この再発の数である。
- 下位の工程が上位の工程の材料の欠落や遅れに気付いたら、記録で止めない。上位の再実施を直ちに促し、上位の成果が着地するまで追う。記録されたが追跡の連なり（担い手・次の手・見張り）が無い失敗は、それ自体を穴として数え、件数を一覧に添えて報告する。記録されただけの失敗は、扱われていない。
- 訂正・叱責・反省の求めへの応答は、次の2つのどちらかを済ませた時にだけ完了とする。その場で原因を直す（再発集計のため、上の原則どおり失敗の一覧にも残す）。または、失敗を失敗の一覧へ登録し、持ち越しと同じ自動の経路で次の会議の議題へ載るようにする（6、[`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)）。受け取りだけの応答（「承知した」「受けた」「気をつける」）では閉じない。どちらかが済むまで、その応答は未完として扱う。応答を機械で点検できる環境では、直しも一覧の登録も名指ししていない訂正への応答に印を付け、失敗の集計へ自動で数える（あらゆる受領の応答の最低形は [`verification-and-reporting.md`](verification-and-reporting.md) の「報告の形」で定める）。

- **反省を受理する条件**：失敗についての反省は、訂正や叱責への応答でも自発のものでも、次の4つが揃った時だけ受理する。
  - 3点の教訓：否定するもの、保存するもの、両者を両立させる原則
  - 属する失敗の型のID（新規か既存か）：再発を数えるため
  - 防ぐ仕組みの所在：検査器・ゲート・見張り・雛形
  - 最初の実地の回：その仕組みが働くのを見届ける回

  1つでも欠けた反省は受理せず、翌回の会議の議題へ機械で載せる（機械で読めない環境では人手で載せる）。受理した反省は、そこで閉じる。以後、失敗の重さを担うのは仕組みと再発の数であり、謝罪の繰り返しではない。受理した反省を何度も開き直すチームでは、職員が批判の前で固まるようになる。その損失は、批判を聞き流す損失と同じくらい大きい。ここで閉じるのは反省（説明の繰り返し）であり、失敗の行（最初の実地の回に仕組みが働くのを見るまで開いたまま）でも、失敗の鎖（再発時に開き直す）でもない。
- 失敗ごとに、原因と再発かどうかを記録する。再発は無関係な新しい出来事として扱わず、前の対策が決まっただけで行動の時点に接続されていなかった証拠として扱う（8、[`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)）。
- 自前の対策を決める前に、同じ型の失敗に他者がどう当たったかを調べ、見つかったもの、または見つからなかったことと当たった範囲を、その失敗の行に書く。会議の途中で新たな失敗が出たら、その場でも調べる。外部の調査役には一般化した問題の形だけを渡し、外へ出せない材料は内に留める。
- 外部の出典は、集める時に強さで段を付ける。定例の外部調査でも同じである。強い側は、査読のある研究、公的な調査・事故調査の報告、原典の所在が分かる古典である。弱い側は、出典の無い通俗書、自己啓発の文章、ブログの類である。弱い出典は「判断の元にしない」と明記して、別の一覧に分ける。古典は、言い換えだけでなく原典の所在まで書く。調査には常設の観点を1つ置く。人間の会議体が遠慮と迎合に流れる型と、AI の職員が互いに、または責任者に対して同調と迎合に流れる型の対比である。
- 複数エージェントの失敗は、3つの群のどれかに分ける。**システムの設計**（役割・指示・工程の組み方）、**エージェント間のずれ**（引き渡し、情報の無視や出し惜しみ、仕事からの逸脱）、**タスクの検証**（検査の欠落・浅さ・誤り、早すぎる打ち切り）である。複数エージェントの実行記録を分析した公開の研究が、この形の分類（3群・十数の失敗の型）を示している（Cemri ほか、2025年、"Why Do Multi-Agent LLM Systems Fail?"、[arXiv:2503.13657](https://arxiv.org/abs/2503.13657)）。エージェントを増やすことが手当てだと決める前に、この分類で、設計の失敗と検証の失敗を切り分ける。群は、各失敗の行に欄として記録する。閉会前の検討で、群ごとに数えられるようにするためである。この分類は、改善がどこから来うるかを示すものとして読む。余地の多くは、モデルの能力だけでなく、仕組みの設計と検証の側にある。エージェントを増やす時と同じく、より強いモデルを対策と決める前にも、その失敗が設計か検証の群に属していないかを確かめる。
- 会話の見立ての外れを、小さな失敗として数える。職員の見立て（どの件の続きか、相手が何を気にしているか）が外れて訂正された時は、事実の誤りとは分けた独自の型として記録し、失敗の件数に含める。型を分けることで、項目11（[`self-contained-delegation.md`](self-contained-delegation.md)）の「訂正と失敗の報告を別に数える」の区別は保たれる。件数から外すと、責任者が説明し直す手間をかけている所ほど、件数が少なく見えることになる。
- 次の3条件を満たす改善を怠ることも、失敗に数える。3条件とは、原因と直し方が既に分かっていること、効果が作業環境の中に収まり、そこで元に戻せること、短い時間で実装できることである。このような改善を放置することは、直せた時点から失敗であり、直るまで一覧で開いたままにする。判定はこの3条件だけで行う。会議を挟むことを、実施の前提にしない。
- 失敗は閉会ゲート（8、[`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)）で処分する。対策を実物へ適用して確かめるか、担い手・期限・見張りつきで登録する。対策が実物でまだ確かめられていない失敗は、次の会議の一覧にも載せる。
- この一覧は上の見逃しの拾いを補う。見逃しの拾い（9）は「挙がるべきだったのに挙がらなかったもの」を問い、この一覧は「何が失敗したか」を問う。どちらも毎回の会議に置き、該当が無い回はその旨を明記する。

### 7. Closing review ／ 閉会前の検討

**Principle.** Before closing, test the set of decisions against past failure patterns and against what the principal actually needs.

**In practice.**
- Inputs: the retrospective log, the mistake ledger, and recent incident records.
- Have one member produce, as a separate section, the points where the decided actions could repeat a known failure.
- A satisfaction check is mandatory as well: what the principal gains, what becomes easier for them, and what they can stop worrying about. A decision that offers none of these should be questioned.
- Before closing, hold a short deliberation check whose length is a fixed policy value set in advance, not chosen in the moment. Ask of each weighty decision (one changing a standing rule, a member's core document, or work the principal relies on; item 8, [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)) two questions: what would prove it wrong, and who gains if the team believes it. The points raised are disposed of under the next bullet.
- Every point raised is dealt with in the same meeting: it becomes an agenda item, the decision is amended, or it is explicitly not adopted with a stated reason. No point is left open.

**原則**：閉会前に、決定の一式を過去の失敗の型と、責任者が実際に必要としていることに照らす。

**運用**：
- 材料は、反省の記録、指摘ミス台帳、直近の事故記録である。
- 決めた対応が既知の失敗を再演しうる点を、1人の職員に独立の節として挙げさせる。
- 満足の観点も必須とする。責任者が何を得て、何が楽になり、何を心配しなくてよくなるか。どれにも当たらない決定は問い直す。
- 閉会の前に、短い熟議点検を置く。長さは、その場で決めず、前もって決めた方針の値とする。重大な決定（常設の決め、職員の中核の文書、責任者が頼る仕事を変える決定。8、[`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)）ごとに2つを問う。「それが誤りだと示すものは何か」「チームがそれを信じると、誰が得をするか」。挙がった点は、次の箇条で処分する。
- 挙がった点は同じ回のうちに処分する。議題にする、決定を直す、理由を付けて見送る、のいずれか。処分の無い点を残さない。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 9 — From practice (self-review omitted the two sharpest reprimands):** The first draft of a self-review omitted the two failures the principal had reprimanded most sharply that day: a host overload that cut off the front desk's own replies to the principal, and a wrongly reported reset time. They were added only after another member objected.
- **Item 7 — From practice (decision repeated the same morning's stop-without-resume failure):** During a period of host overload, an ad hoc meeting decided that a hold on new work would be set automatically, while its release stayed manual. Earlier that same morning, a refresh job had been found still switched off after load shedding, never resumed: the same stop-without-resume pattern. The decision was not checked against it. By the next night, delegated work sat held at the lowest congestion level because nobody had removed the hold, and the principal called it a serious error. The closing review now reads the mistake ledger and recent incidents before any decision closes.
- **Item 7 — Evidence status (pre-closing deliberation check):** *No standalone incident is cited for the fixed-length deliberation check and its two questions; added on design grounds to complement the past-failure and satisfaction checks above.*
- **Collect every failure, every time — From practice (recorded but untracked):** A daily failure list was complete as a record, but most of the failed job runs on it had no follow-up entry: nobody owned them and nothing watched them. Separately, a routine check noticed that an upstream copy job had stopped advancing and only kept tracking it; the upstream rerun started after the principal pointed it out. The untracked count now appears with the list, and a lower stage that sees missing upstream material asks for the rerun at once.
- **Collect every failure — From practice (later runs dropped as duplicates):** The duplicate check on a daily failure list dropped later failed runs of the same job as duplicates of an earlier entry, so the list showed one failure where several runs had failed, and the recurrence was invisible. Duplicates are now counted on the existing chain instead of dropped.
- **Misjudged readings — Evidence status:** *No standalone `From practice` incident is cited; the counting rule follows the principal's ruling on how failures are counted.*

- **項目9・実例（自己点検の初版が最も強い叱責2件を落としていた例）**：自己点検の初版が、その日に責任者から最も強く叱責された失敗2件を落としていた。窓口から責任者への応答そのものが途切れた基盤の逼迫と、リセット時刻の誤報である。2件は、別の職員の異議を受けて初めて加えられた。
- **項目7・実例（同日朝の失敗と同じ型を閉会前の検討なしに再演した例）**：基盤が逼迫した時期に、臨時の会議が「新規の仕事を止める保持は自動で置き、解除は手で行う」と決めた。その日の早朝には、負荷遮断で切った更新ジョブが再開されないまま残っているのが見つかっていた。止めたら再開が漏れるという同じ型である。しかし、決定はそれと照らされなかった。翌晩には、誰も保持を外さなかったため、混雑が最も低い段階でも委嘱した仕事が止まったままになり、責任者はこれを重大なエラーとした。以後、閉会前の検討では、決定を閉じる前に指摘ミス台帳と直近の事故記録を当てる。
- **項目7・根拠の状態（閉会前の熟議点検）**：*長さを事前に固定した熟議点検と2つの問いに、引用できる単独の実例は無い。上の過去の失敗の型との照合および満足の観点を補う設計上の理由で足した。*
- **失敗の全件を毎回集める・実例（記録はあるが追跡が無い例）**：日々の失敗の一覧は記録としては揃っていたが、載っていた定期ジョブの失敗の大半には後追いの行が無かった。担い手もおらず、見張りも付いていなかった。別の件では、定例点検が上流の写しの処理の前進の止まりに気付きながら追跡だけを続け、上流の再実施は責任者の指摘の後に始まった。以後、追跡の無い件数を一覧に添え、上流の材料の欠けを見た下位の工程は、その場で再実施を促す。
- **失敗の全件を毎回集める・実例（後続の回が重複として落ちた例）**：日々の失敗の一覧の重複判定が、同じジョブの後続の失敗した回を、以前の行の重複として落としていた。一覧には、複数の回が失敗したのに1件しか載らず、再発が見えなかった。以後、重複は落とさず既存の鎖で数える。
- **見立ての外れ・裏付けの扱い**：*引用できる単独の実例記録は無い。数え方は、失敗の数え方についての責任者の決定による。*

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Mistake ledger template: [`reference/mistake-ledger.md`](../mistake-ledger.md)
- Closing gate and decision ledger: [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)
- Feeding failures back into skills and checkers: [`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md)
