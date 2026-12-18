# Self-Contained Delegations and Paired Pickups ／ 前提を落とさない委嘱と完了の拾い

> **Standalone how-to unit (`drdaip-ai-leadership`, items 11, 24)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime. (Terms: *principal* = human owner, *member* = AI staff, *front desk* = human-facing verifier; full glossary in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 11・24）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わない（用語：責任者＝人間、職員＝AI、窓口＝責任者応対・検証役。全用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Memoryless agents drop implicit context:** A subagent or fresh session may start without your conversation history or standing rules. When an instruction omits objective completion criteria, tool limits, or what to do if premises expire, one-off runs produce false passes (clean exits with partial text) and unattended workers loop forever.
- **Disappearing delegations & false "landed" checks:** Work is dispatched with no watcher, deadline, or content check; an output file containing only an error message gets counted as "landed," or landed work sits undelivered to the requester.

- **記憶を持たないAIへの指示の穴**：サブエージェントや別セッションは会話履歴や常駐指示を持たずに始まりうる。完了条件・実行環境の制約・前提失効時の扱いが抜けた指示は、単発では偽の合格、無人ジョブでは際限の無い再試行を生む。
- **消える委嘱と存在だけの着地確認**：見張り・期限・中身確認の無いまま投入され、エラー文しか入っていないファイルが「着地済み」と誤認されたり、着地した成果が依頼者へ届かないまま放置されたりする。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Use the five fixed headings (material location, settled decisions/intent, constraints, output format, verification criteria) on your next single delegation, and judge landing by content (completion marker plus no error text) rather than file existence.
2. **How to check it worked:** Confirm the receiving agent finishes without asking back for missing constraints, and that an empty or error-only file cannot pass as "landed."
3. **Skip for now:** Automated heading linters, append-only hash-chained journals, and post-dispatch route comparators can be wired in once the five headings are in use.

1. **今日入れる1手**：次の委嘱1件だけ必須5見出し（材料の所在・確定した決定と意図・制約・出力形式・検証基準）で書き、戻りの着地はファイル有無ではなく中身（完了の印とエラー文なし）で判定する。
2. **確かめる印**：受け手が前提漏れで迷わずに仕上げ、空ファイルやエラー文だけの出力が「着地済み」と誤認されないことをその1件で確かめる。
3. **今日まだ要らないもの**：投入入口の機械見出し検査、ハッシュ連鎖の追記記録簿、投入直後の経路自動照合は5見出しが回ってからでよい。

---

## Solution ／ 解決（どうするか）

### 24. Self-contained instructions: an eleven-item template ／ 前提を落とさない完結した指示（雛形11項目）

**Principle.** An instruction to a member without memory must be complete on its own. Use this eleven-item checklist:

1. **Purpose and context.** Why the work exists and where it fits.
2. **The actual material.** Give it at a location the receiver can open, and note anything outdated or incomplete.
3. **Settled decisions and the requester's intent.** Rewrite them on the assumption that the receiver knows nothing.
4. **Scope.** State what is out of scope and which operations are forbidden.
5. **Constraints.** The limits the work must stay within: deadline, budget or usage cap, style and format rules to follow, and anything already settled that must not change.
6. **Output format.** The structure and where it goes, with every name in its final form: file names, headings, column names, status labels, and the exact completion marker string.
7. **Verification criteria and the completion condition.** The objective checks that define a finished result, so that the receiver and the verifier apply the same yardstick.
8. **What to do when unsure.** When to stop, what the receiver may decide alone, and what to ask back about.
9. **Re-read before sending.** Have the receiver check its output once more against the material and the constraints before returning it.
10. **Execution environment.** Assume only the tools and routes the receiver can actually use. If the work depends on a particular model family or bucket (item 28 in [`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)), name it; otherwise this may be left out.
11. **Expiry of premises.** How to re-check premises, and what to do on finding one stale: stop and report.

**In practice.**
- Not dropping premises matters more than keeping it short. When in doubt, include it.
- Make the template a gate. If any item is missing, do not dispatch; add the missing item to the instruction first. A template that is merely recommended gets skipped exactly when people are busy.
- Fix the outline of every instruction as five headings, and check the headings by machine at every point where work is dispatched:
  1. where the material is (item 2);
  2. settled decisions and the requester's intent (items 1, 3);
  3. constraints (items 4, 5, 8, 10);
  4. output format (item 6);
  5. verification criteria (items 7, 9, 11).
  The verification heading includes a count check: the receiver states at the end of its output that the items it was given equal the items it processed plus the items it left unprocessed, with the reason for each unprocessed item. An instruction missing a heading is not dispatched. No member is exempt because it is thought to know the premises already; an exemption is exactly where premises go missing.
- Pair every instruction with a check of the result against primary material (item 21, [`verification-and-reporting.md`](verification-and-reporting.md)). Quality going out and verification coming back always travel together.
- When an instruction asks for a new mechanism, template, or procedure, or when you design one yourself, add one line stating which outside patterns and known hazards were checked and what was found (or that nothing was found, with the range searched). Mark a design adopted on internal agreement alone as "no outside check," so that later readers can tell which designs have not been tested against prior art. When work stalls, collecting precedents from outside is a standard way through, not a detour; give an outside researcher only a generalized statement of the problem ([`failure-collection-and-review.md`](failure-collection-and-review.md)).
- Where the receiver can open the material itself, give its location rather than pasting the contents. The receiver should read what it can reach, and report back on anything it could not reach and by which route it tried.
- A relay or handoff between channels or members continues one conversation; it is not a ticket. Do not reduce it to target, status, and owner. Carry three things: the story so far (what has happened and what was said), the purpose (what the requester wants to get out of it), and what to say next to the person on the other side. Put the gist at the top of every reply and report. A receiver handed only a ticket answers the ticket, not the person.
- On the receiving side: when an instruction or question is ambiguous, or cannot be answered without pinning down a definition, do not proceed on a guessed reading. First reconstruct what you can from the material and the requester's purpose; then ask back only about what is still uncertain, namely what the words are meant to cover, and start once the definition is settled. This is not a license to return every question: anything the records already answer is not asked (item 4, [`role-and-boundary.md`](role-and-boundary.md)).
- A filled-in example of all eleven items under the five headings: [`reference/instruction-example.md`](../instruction-example.md).

**原則**：記憶を持たない職員への指示は、指示文だけで完結させる。雛形は次の11項目のチェックリストとする。

1. **目的と文脈**：なぜその仕事があり、全体のどこに当たるか。
2. **材料の実物**：受け手が開ける所在で渡し、古い点・不完全な点も注記する。
3. **確定済みの決定と依頼者の意図**：受け手が何も知らない前提で書き直す。
4. **作業の範囲**：対象外と、してはいけない操作を明記する。
5. **制約**：仕事が守るべき枠。締め、予算や使用量の上限、従うべき文体・書式の決まり、既に確定していて変えてはならないもの。
6. **出力の形式**：構成と出力先を示し、名前は全て確定形で書く（ファイル名・見出し・列名・状態の語・完了の印の具体的な文字列）。
7. **検証の基準と完了条件**：受け手と検証者が同じ物差しで判定できるよう、完了とみなす客観的な条件を書く。
8. **迷った時の扱い**：止まる条件、自分で決めてよい範囲、聞き返してほしい範囲。
9. **送る前の読み直し**：受け手に、成果を返す前に材料と制約へもう一度照らすよう求める。
10. **実行環境の制約**：受け手が実際に使える道具と経路だけを前提にする。仕事が特定のモデル系やバケット（[`usage-pacing-and-limits.md`](usage-pacing-and-limits.md) の28）に依存する場合は、それを名指す。依存しない場合は省いてよい。
11. **前提の失効への備え**：前提の再確認の手順と、失効に気付いたら止まって報告する扱い。

**運用**：
- 短さより前提を落とさないことを優先する。迷ったら入れる側に倒す。
- 雛形を関門にする。1項目でも欠けたら投入せず、欠けた項目を指示文へ足してから出す。推奨に留めた雛形は、忙しい時ほど飛ばされる。
- 指示文の骨組みを次の5つの見出しに固定し、仕事を投入する全ての入口で見出しを機械で点検する。
  1. 材料の所在（2）
  2. 確定した決定と依頼者の意図（1・3）
  3. 制約（4・5・8・10）
  4. 出力の形式（6）
  5. 検証の基準（7・9・11）
  検証の基準には件数の自己照合を含める。受け手は出力の末尾で、渡された件数が、処理した件数と処理しなかった件数（それぞれ理由つき）の和に等しいことを示す。見出しの欠けた指示は投入しない。前提を知っているはずだという理由で、特定の職員を除外しない。例外を置いた所でこそ前提が落ちる。
- 指示には、戻りを一次資料で照合すること（21、[`verification-and-reporting.md`](verification-and-reporting.md)）を常に組にする。出す時の質と、戻りの検証は対である。
- 新しい仕組み・型・手順を求める指示を出す時、または自分で設計する時は、外部の型と既知の危険のどれに当たり、何が見つかったか（見つからなければ、その旨と当たった範囲）を1行添える。内部の合意だけで採った設計には「外部照合なし」の印を付け、先行事例に照らしていない設計を後の読み手が見分けられるようにする。仕事が停滞した時、外部の先行事例を集めることは回り道ではなく正規の突破口である。外部の調査役には、一般化した問題の形だけを渡す（[`failure-collection-and-review.md`](failure-collection-and-review.md)）。
- 受け手が自分で開ける材料は、中身を貼らず所在で渡す。受け手は届く範囲を自分で読み、届かなかったものは所在と試した経路を添えて返す。
- 場や職員をまたぐ中継・引き渡しは、1つの会話の続きであって処理票ではない。対象・状態・担当だけの形にしない。次の3つを必ず載せる。これまでの流れ（何が起き、何が言われたか）、目的（依頼者が何を得たいか）、次に相手へ言うこと、である。応答と報告は、要旨を先頭に置く。処理票だけを渡された受け手は、人ではなく処理票に応答する。
- 受け手の側では、指示や問いが曖昧な時、または定義を押さえなければ答えられない時は、推測した読みで進めない。まず材料と依頼者の目的から組み直せる分を組み直す。そのうえで、なお確かでない所（その言葉が指す範囲）だけを聞き返し、定義が定まってから着手する。全ての問いを返してよいという意味ではない。記録で分かることは聞かない（4、[`role-and-boundary.md`](role-and-boundary.md)）。
- 11項目を5つの見出しの下へ全て埋めた記入例は [`reference/instruction-example.md`](../instruction-example.md)。

### 11. Pair every delegation with a pickup ／ 委嘱には完了を拾う仕組みを対に置く

**Principle.** Every delegation is placed together with the mechanism that will catch its completion: a watcher, a deadline, and a landing check. The delegator stays responsible until the result reaches the requester.

**In practice.**
- At dispatch, register: the work key, the owner, the requester, the expected output (where it lands and in what form), a start deadline, and how landing will be checked.
- Make the expected landing a required field at the point of entry: where the result will land, the completion marker that shows it is whole, and the time by which it should land. A delegation missing any of the three is not dispatched. Landing is not delivery. Set a short limit from landing to delivery to the requester. Once that limit passes, send a one-line relay saying where the result is and what remains. Once a second, longer limit passes, count the delegation on the failure list (item 9, [`failure-collection-and-review.md`](failure-collection-and-review.md); or your own error log if you do not keep a separate failure list). Place follow-up checks and completion checks by working back from an expected completion time taken from the record of similar work, not at a round interval chosen in advance. A check placed far later than the work should take is a stall under another name. When the estimate proves wrong, reset the check at once.
- Immediately before the actual send, lint the outgoing instruction by machine for three things: the save path and the exact reference the receiver will write to (a folder and a file name, or an equivalent address, not "the usual place"); that the path does not land loose at the top level of a shared folder (refused unless that folder's own rules allow top-level files); and where the receiver records its status (the state document or ledger row it will update). If any of the three is missing, the send is refused. Run the lint on the message actually being sent, not only on the template: a template that passes does not show that the sent message carried the fields.
- When work is split among several members, choose the execution strategy before starting it, not while it runs: who runs what, in what order or in parallel, and where the review gates sit. Keep one append-only journal of the run, written only by the controlling member, with each entry carrying a hash of the one before so that any edit or gap shows. Record in it every launch, dispatch, typed review gate (a structured review checkpoint with defined pass/fail criteria), machine check, escalation, and decision.
- Having logs is not the same as being able to say who acted. At every handoff, record three things in the ledger or journal: who asked (the requesting member or the principal), which individual member actually ran the work (not a shared account, a role name, or an engine name that several members use), and the decisive step: the action that settled the outcome. Where several members act under one account or one name, give each its own identifier for this record. Without these three, a failure can be traced to the run but not to the handoff or the member, and the fix lands in the wrong place.
- Do not judge a run only by its final output. Keep the run as a trace of messages and actions, and give each stage a contract: what it must receive, what it must hand on, and what it must not do. When something goes wrong, find the first stage whose contract was violated and replay the run from there; the last visible error is often far downstream of its cause. At each boundary between members, make the decision to allow, rewrite, or refuse a message or action part of the run itself, not a note in the instructions. A rewrite is recorded together with the original, and it never widens the authority the stage was given (item 4, [`role-and-boundary.md`](role-and-boundary.md)). A rewrite may narrow, drop, or reformat. It may not replace an unsettled meaning with a guessed one. Where the meaning is still unsettled, ask back and wait (the receiving-side rule in item 24 of this file).
- When work is delegated through more than one level, each stage's output can look reasonable on its own while the whole drifts away from what was originally asked. Do not check each stage only against the stage that handed it the work. Carry the original request (in the requester's own words) and the evidence behind each stage's judgment along every handoff, and at each stage compare the output with the original request as well as with the immediate instruction. Where the run is kept as a trace, record on each handoff what meaning was passed on and on what evidence the stage judged its work done, so that a drift can be located at the handoff where it began.
- Check the sufficiency of a handover separately from the completion of the work. A task can pass its own checks while the next member never receives the private rules the work depended on: constraints known only to the sender, such as what must not change, exceptions agreed with the requester, or conditions on the output. Before a handover counts as complete, have the receiver list, in its own words, the private rules it will work under, and compare that list with the sender's. The handover is complete only when the receiver's list covers the sender's. A gap is sent across and the check repeated.
- Before dispatching a delegation, starting heavy work directly, or starting an outside search, record two fields: the default owner for this kind of work, and the reason for departing from it (or "default"). Where dispatch goes through a launcher, the launcher refuses to start when either field is empty. The record shows how often work stays with a member it does not belong to, such as the front desk.
- Judge landing by content, not by existence. For text and document outputs, three checks: the completion marker (an agreed closing line or tag showing the output was not cut off) is present, no known error text appears, and the opening is in the expected shape. For structured data or code, check schema validity, the state of the target, or test results instead. A file that exists, or has a plausible size, proves nothing. Empty output and error output are not results.
- Right after dispatch, compare by machine the route the delegation was sent on (which member or engine, which account, which device or network exit) with the route that actually ran and the place its output actually landed. If they differ, stop the run at once and redo it on the intended route; do not keep a result produced on the wrong route because it looks fine. Where a route must never be used for a given kind of work, build the refusal into the entry point so that the wrong route cannot start at all, rather than relying on the comparison to catch it afterwards.
- A remedy accepted in a meeting ("adopted in principle," "handed to another line") counts as delegated only once it is registered with an owner, a start deadline, and a means of checking. If it is not registered, it is new backlog.
- A delegation that has been stopped gets a watcher that checks its resume condition. Automatic resumption, through to delivery of the result, belongs to the same unit of work.
- Do not read fewer reported failures as less need for direction. Fewer failure reports can coexist with no fewer course corrections by the human; an outside report of field data on delegated software work described fewer reported failures than in comparable solo work with no fewer human course corrections (source not identified; see the evidence status below). Count the principal's corrections separately from failure reports. Likewise, do not assume that a handoff note or cross-session memory improves the next session; the same unidentified report reported no lift from such notes. Check that the next session actually used the note and did better before relying on it.
- Make the ledger entry a required field at the entry points the team already uses, rather than adding a new checkpoint: the completion report, the delegation, and the handover. Each of these carries the ID of the ledger item it concerns, and an entry without an ID is refused at the entry point. Work that is not on the ledger cannot be reported, closed, or handed over, so writing to the ledger stops being optional.
- Write to the ledger when an item's state changes, not by re-scanning everything on a timer. Each item carries the time by which its next update is expected. Items waiting on an outside party or on the principal record that wait explicitly (in their state, or in the condition/`fields` column when using a fixed status vocabulary) and carry the date on which they will be checked again. The periodic check then only compares these times with the clock and fires on overdue items; it does not re-read the whole ledger.
- When someone needs their own list (for example, the principal's remaining actions), produce it as a filtered view of the same ledger by owner. Do not start a second ledger; two ledgers drift apart.

**原則**：全ての委嘱は、完了を拾う仕組み（見張り・期限・着地の確認）と対で置く。委嘱した側の追跡の責任は、結果が依頼者へ届くまで消えない。

**運用**：
- 投入の時に、作業キー・担い手・依頼者・期待する成果（着地先と形）・開始の期限・着地の確かめ方を登録する。
- 入口で「期待する着地」を必須の欄にする。欄の中身は、成果の着地先、成果が欠けずに揃ったことを示す完了の印、着地すべき時刻の3つである。どれかが欠けた委嘱は投入しない。着地は届けではない。着地から依頼者への届けまでに短い期限を置く。期限を過ぎたら、成果の所在と残りを1行で中継する。さらに長い2つ目の期限を過ぎたら、失敗の一覧（9、[`failure-collection-and-review.md`](failure-collection-and-review.md)。別の一覧を持たない場合は自環境のエラー記録）に数える。後追いの見張りと完了の確認は、切りのよい間隔を先に決めて置かない。同種の作業の実績から完了の見込みを先に出し、そこから逆算して置く。作業に要るはずの時間よりずっと後に置いた確認は、名を変えた停滞である。見込みが外れたら、すぐに張り直す。
- 実際に送る直前に、送る指示文を機械で3点点検する。受け手が書き込む保存先のパスと参照の具体形（「いつもの所」ではなく、フォルダとファイル名、またはそれに当たる宛先）、そのパスが共有の置き場の直下への平置きでないこと（その置き場の決めが直下を許す場合を除いて拒否する）、受け手が状態を記録する所在（更新する状態の文書か台帳の行）である。1つでも欠ければ送らない。点検は雛形だけでなく、実際に送る文面に当てる。雛形が通ることは、送った文面にその欄が載っていた証拠にならない。
- 仕事を複数の職員に分ける時は、走らせてからではなく、始める前に実行の戦略を選ぶ。誰が何を、どの順か並行か、検討の関門をどこに置くか、である。実行ごとに、追記だけを許す記録簿を1つ持つ。書くのは取りまとめ役の職員だけとし、各行に直前の行のハッシュを持たせて、書き換えや欠落が見えるようにする。起動・発送・型を決めた検討の関門（合否条件を定めた確認関門）・機械の検査・上申・決定を、全てこの記録簿に残す。
- 記録があることと、誰が動いたかを言えることは別である。全ての引き渡しで、台帳か記録簿に3つを残す。誰が頼んだか（依頼した職員か責任者）、実際に仕事を走らせたのはどの個体か（共有のアカウント・役割名・複数の職員が使うエンジン名ではなく、個体そのもの）、決定的な一歩（結果を決めた行為）である。複数の職員が1つのアカウントや1つの名前で動く場合は、この記録のために個体ごとの識別子を持たせる。この3つが無いと、失敗を実行までは辿れても、引き渡しや個体までは辿れず、直しが違う所に当たる。
- 実行を最終の出力だけで判定しない。実行は、連絡と行動の記録（トレース）として残し、各段に契約を置く。何を受け取るべきか、何を引き渡すべきか、何をしてはならないか、である。何かがおかしくなったら、契約に最初に違反した段を特定し、そこから実行を再生する。目に見える最後の誤りは、原因からずっと下流にあることが多い。職員の間の各境界には、連絡や行動を許可・書き換え・拒否する判定を、指示文の注記ではなく、実行そのものの要素として置く。書き換えは元の形とあわせて記録し、その段に与えた権限を決して広げない（4、[`role-and-boundary.md`](role-and-boundary.md)）。書き換えがしてよいのは、狭めること、落とすこと、形を整えることである。定まっていない意味を、推測で別の意味に置き換えてはならない。意味が定まっていない時は、聞き返して待つ（本ファイルの項目24、受け手の側の決め）。
- 仕事が2段以上の委嘱を経る時は、各段の出力がその場では妥当に見えても、全体が元の依頼から離れていくことがある。各段を、仕事を渡した直前の段とだけ照らして確かめない。元の依頼（依頼者自身の言葉）と、各段の判定の根拠を、全ての引き渡しに沿って運ぶ。各段で、出力を直前の指示とだけでなく、元の依頼とも照らす。実行をトレースとして残す場合は、各引き渡しに、渡した意味と、その段が仕事を済んだと判定した根拠を記録し、ずれが始まった引き渡しを特定できるようにする。
- 引き継ぎの十分さは、仕事の完了とは別の検査で確かめる。仕事がそれ自身の検査に通っても、次の職員が、その仕事の拠り所だった私的なルールを受け取っていないことがある。送る側だけが知る制約のことで、変えてはならないもの、依頼者と合意した例外、成果への条件などである。引き継ぎを完了と数える前に、受け手に、自分がこれから従う私的なルールを自分の言葉で列挙させ、送る側の一覧と照らす。受け手の一覧が送る側の一覧を覆った時に限り、引き継ぎを完了とする。欠けがあれば渡し直し、検査をやり直す。
- 委嘱の投入、重い作業の直接の着手、外部調査の着手の前に、2つの欄を記録する。この種の仕事の既定の担当と、そこから外した理由（既定どおりならその旨）である。投入が起動役を通る環境では、どちらかが空なら起動役が開始を拒否する。この記録で、窓口のように本来の担当でない職員が仕事を抱えた頻度が見える。
- 着地は存在ではなく中身で判定する。文章や文書の出力では、完了の印（出力が途中で切れていないことを示す、取り決めた末尾の行や印）がある、既知のエラー文が無い、冒頭が期待する形である、の3点で見る。構造化したデータやコードでは、代わりにスキーマの検証、反映先の状態、テストの結果で見る。ファイルがある、それらしい大きさがある、は証拠にならない。無出力もエラー出力も成果ではない。
- 投入の直後に、委嘱を送った経路（どの職員・エンジン、どのアカウント、どの端末・ネットワークの出口）と、実際に走った経路・成果が実際に着地した場所を、機械で照合する。食い違えば直ちに止め、意図した経路でやり直す。誤った経路で出た成果を、見た目に問題が無いからといって残さない。ある種の仕事に決して使ってはならない経路があるなら、事後の照合に頼らず、入口に拒否を組み込み、誤った経路ではそもそも始まらない構造にする。
- 会議で受け入れた対処（「方向として採用」「別の系統へ回す」）は、担い手・開始の期限・確かめ方を登録して初めて委嘱したことになる。登録が無ければ積み残しの新規発生である。
- 止めた委嘱には、再開条件を見る見張りを付ける。自動で再開し、結果を届けるまでを一組とする。
- 失敗の報告が減ったことを、方向づけが要らなくなったことと読まない。失敗の報告が少ないことと、人が軌道を直す回数が減らないことは両立しうる。委譲したソフトウェア作業の現場データについての外部の報告では、同じ条件の単独作業より失敗の報告は少なかったが人が軌道を直す回数は減らなかったとされる（出典は特定できていない。下の根拠の状態を参照）。責任者の訂正は、失敗の報告とは別に数える。同様に、引き継ぎのメモやセッションをまたぐ記憶が次のセッションを良くすると決めてかからない。同じ報告では、そうしたメモによる向上も見られなかったとされる。頼る前に、次のセッションが実際にメモを使い、成績が上がったかを確かめる。
- 新しい関門を足すのではなく、チームが既に使っている入口（完了報告・委嘱・引き継ぎ）で、台帳の項のIDを必須の欄にする。IDの無いものは、その入口で拒否する。台帳に無い仕事は、報告も完了も引き継ぎもできない。これで、台帳への書き込みは任意でなくなる。
- 台帳へは、項の状態が変わった時に書く。決まった周期で全件を洗い直す形にはしない。各項には、次の更新が来るはずの時刻を持たせる。外部待ち・責任者待ちの項は、その旨を明記し（状態欄、または固定語彙の台帳では条件欄や `fields` 欄に書き）、再確認の期日を持たせる。周期の点検は、これらの時刻を現在時刻と突き合わせ、期限を過ぎた項だけを鳴らす。台帳の全件は読み直さない。
- 誰か専用の一覧（例：責任者の側に残っている作業）が要る時は、同じ台帳を所有者で絞った見方として作る。別の台帳は作らない。台帳が2つあれば、やがて食い違う。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 24 — From practice (audit of 36 past instructions):** A review of 36 past instructions to members without memory found that the most frequent gap, seven times, was a missing verification criterion or completion condition. In one-off delegations it produced false passes (a clean exit with only an opening paragraph was counted as done); in unattended workers it produced endless retries. The next most frequent gaps were missing execution-environment constraints and stale premises. Items 7, 10, and 11 of the template address these gaps.
- **Item 24 — From practice (ticket-shaped relays were answered as tickets):** Relays between channels had settled into a ticket form: target, status, owner. One receiving channel kept answering with fragments such as "material received," even after it was asked to tie them together; the request to fix this was itself handled as one more ticket. The principal pointed out that moving to another channel continues the same conversation; it is not a move. Relays now carry the story so far, the purpose, and what to say next, and the fix is judged by whether a reader without context can follow a real reply.
- **Item 24 — From practice (a guessed reading of a short request):** A member read a short request by the shape of its words and answered a different question from the one intended. The principal pointed to someone who, asked a broad question, first asked what range the question was meant to cover and answered only once that was settled, and made asking back on ambiguous definitions a standing rule in every channel.
- **Item 11 — From practice (file existence masked a provider safety-filter error):** A set of seven delegated runs was reported as all landed. One of the output files, a few hundred bytes long, held only an error message from the model provider's safety filter; the meeting answer it should have contained had never been generated. Landing had been judged by the file's existence. The run was reclassified as not done, and landing is now judged by the completion marker, the absence of known error text, and the expected opening.
- **Item 24 — Evidence status (outside check on a new design):** *No standalone incident is cited. Added on design grounds.*
- **Item 11 — Evidence status (route check immediately after dispatch):** *The safety-filter file records a landing judged by existence. It does not record a wrong route kept because the output looked fine. Added on design grounds.*
- **Item 11 — Evidence status (trace, stage contract, rewrite at the boundary):** *No standalone incident is cited. Added on design grounds. A rewrite here is constrained by item 24 of this file.*
- **Item 11 — Evidence status (outside field data on delegated work):** *The bullet on fewer failure reports mentions an outside report of field data that could not be traced to a specific publication (title, authors, year, URL), so it is unverified background, not a basis for the rule. The rule (count corrections separately; check that a note was actually used before relying on it) is kept on design grounds and can be checked in your own records.*
- **Item 11 — multi-level drift (design grounds; outside preprint, source not identified):** *No standalone internal incident is cited. Adopted on design grounds.* A preprint (2026, not peer-reviewed; only a search-returned abstract was read) reported that passing meaning and judgment evidence along delegation edges detected this kind of drift better than checking against the immediate parent alone. *Because the preprint could not be verified to a specific publication (title, authors, year, URL), it is unverified background, not a basis for the rule.*
- **Item 11 — who asked, who ran, the decisive step (design grounds; outside report, source not identified):** *No standalone internal incident is cited. Adopted on design grounds.* An outside article described a benchmark in which even the best method identified the responsible agent in only about half of failures, and the decisive step far less often, with accuracy falling further when agents shared an account. *The article's underlying study could not be traced to a specific publication (title, authors, year, URL), so it is unverified background, not a basis for the rule.*
- **Item 11 — From practice (outputs landing loose at the top level):** Outputs of delegations to one member repeatedly landed loose at the top level of a shared folder instead of the place they belonged, and someone had to move them by hand. The pre-send lint on the three fields was adopted as the immediate guard while the send records were compared with the template to trace where the fields had dropped.
- **Item 11 — Evidence status (handover sufficiency):** *No standalone incident from practice is cited. As background, a preprint reports that task scores and self-assessments stayed near perfect while completion after a mid-task handover fell sharply when the upstream agent left out private rules (Kaissis and Hölzl, "Mighty Models, Terrible Teammates," 2026, arXiv:2612.01514, https://arxiv.org/abs/2612.01514, not peer-reviewed). Because that report is a preprint, it is cited as background only and is not used as a basis for the rule; the rule is adopted on design grounds.*

- **項目24・実例（過去指示36件の棚卸しで最多の穴）**：記憶を持たない職員への過去の指示36件を棚卸しすると、最も多かった穴は検証の基準・完了条件の欠落で、7件あった。単発の委嘱では、正常終了で冒頭しか無い出力が済みとみなされる偽の合格になり、無人の作業者では際限の無い再試行になった。次に多かったのは、実行環境の制約の欠落と、前提の失効である。雛形の7・10・11番が、これらの穴に当たる。
- **項目24・実例（処理票の形の中継が処理票として処理された例）**：場をまたぐ中継が、対象・状態・担当だけの処理票の形に固まっていた。受け手の場の1つは、断片を束ね直すよう求められた後も「材料は揃った」のような受領の断片を返し続けた。直しの依頼そのものが、もう1枚の処理票として処理された。責任者は、別の場へ移ることは引っ越しではなく同じ会話の続きだと指摘した。以後、中継にはこれまでの流れ・目的・次に言うことを載せる。直ったかどうかは、文脈を持たない読み手が実際の応答を追えるかで判定する。
- **項目24・実例（短い依頼を言葉の形で読んだ例）**：ある職員が、短い依頼を言葉の形だけで読み、意図と違う問いに答えた。責任者は、広い問いを受けた時に、まず問いが指す範囲を聞き返し、それが定まってから答えた人を手本として示した。そして、定義が曖昧な時の聞き返しを全ての場の恒常の決めにした。
- **項目11・実例（エラー文だけのファイルを「全件着地」と誤認した例）**：委嘱した7件が「全件着地」と報告された。そのうち1件の出力は数百バイトのファイルで、中身はモデルの提供元の安全機構によるエラー文だけだった。入っているはずの会議の回答は生成されていなかった。着地を、ファイルがあることで判定していたのである。この1件は未実施に改め、以後、着地は完了の印・既知のエラー文が無いこと・冒頭の形の3点で判定する。
- **項目24・根拠の状態（新しい設計の外部照合）**：*引用できる単独の実例は無い。設計上の理由で足した。*
- **項目11・根拠の状態（投入直後の経路照合）**：*安全機構のエラー文の実例が記録しているのは、存在で着地を判定したことである。見た目がよいから誤った経路の成果を残したことは、記録していない。設計上の理由で足した。*
- **項目11・根拠の状態（トレース、段の契約、境界での書き換え）**：*引用できる単独の実例は無い。設計上の理由で足した。ここでの書き換えは、本ファイルの項目24に従う。*
- **項目11・根拠の状態（委譲した作業の外部の現場データ）**：*失敗の報告の減少に関する箇条が触れる外部の報告は、特定の文献（題名・著者・年・URL）まで辿れていないため、未検証の背景として扱い、決めの根拠にはしない。決め（訂正を別に数える、メモが実際に使われたかを確かめてから頼る）は設計上の理由で採っており、自分の記録で確かめられる。*
- **項目11・多段のずれ（設計上の理由。出典を特定できていない外部の査読前論文）**：*引用できる単独の内部実例は無い。設計上の理由で採った。* 意味と判定の根拠を委嘱の辺に沿って運ぶと、直前の親とだけ照らすより、この種のずれをよく捉えたとする査読前の論文がある（2026年、査読前。検索結果に示された要旨だけを読んだ）。*特定の文献（題名・著者・年・URL）として特定できていない査読前の資料であるため、未検証の背景として扱い、決めの根拠にはしない。*
- **項目11・依頼者・実行した個体・決定的な一歩（設計上の理由。出典を特定できていない外部の報告）**：*引用できる単独の内部実例は無い。設計上の理由で採った。* 最良の方法でも、責任のあるエージェントを特定できたのは失敗の約半数にとどまり、決定的な一歩の特定はそれよりはるかに少なく、エージェントがアカウントを共有する条件ではさらに落ちた、とする外部の記事がある。*記事のもとの研究は特定の文献（題名・著者・年・URL）まで辿れていないため、未検証の背景として扱い、決めの根拠にはしない。*
- **項目11・実例（成果が置き場の直下へ平置きされた例）**：ある職員への委嘱の成果が、本来の置き場ではなく共有の置き場の直下へ繰り返し平置きされ、手で移す必要が生じた。直ちの歯止めとして3点の送信前点検を採り、並行して、送信の記録を雛形と突き合わせ、どこで欄が落ちたかを追った。
- **項目11・根拠の状態（引き継ぎの十分さ）**：*引用できる実地の単独の実例は無い。背景として、課題の得点と自己評価はほぼ満点のまま、上流のエージェントが私的なルールを省くと途中交代後の完了が大きく落ちたと報告する査読前の原稿がある（Kaissis・Hölzl、"Mighty Models, Terrible Teammates"、2026年、[arXiv:2612.01514](https://arxiv.org/abs/2612.01514)、査読前）。査読前であるため、この原稿は背景として挙げるに留め、決めの根拠にはしない。本規則は設計上の理由で採っている。*

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Filled-in 11-item instruction example: [`reference/instruction-example.md`](../instruction-example.md)
- Verifying returned outputs against primary material: [`verification-and-reporting.md`](verification-and-reporting.md)
- Catching silent stalls between stages: [`stalls-and-chains.md`](stalls-and-chains.md)
- Watching stopped delegations until they resume (stop shelf): [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)
