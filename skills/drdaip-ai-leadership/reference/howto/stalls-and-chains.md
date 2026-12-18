# Catching Silent Stalls in Multi-Stage Chains ／ 工程間の無言の停滞の検知と依頼者の意図基準

> **Standalone how-to unit (`drdaip-ai-leadership`, items 12, 13)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime (see profile adaptation note below for machines that only run while awake). (Terms: *principal* = human owner, *member* = AI staff, *chain* = multi-stage sequence; full glossary in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 12・13）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わない（機械の起きている間しか動かない環境での扱いは本文内に含む。責任者・職員・チェーン等の基本用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Silent stalls at handoff seams:** Stage A finishes and its material is ready, but Stage B never starts because capacity went elsewhere, it sat in no queue, and nothing watched the seam. No error appears until the requester asks why output stopped.
- **Internal excuses masking missed cadence:** Recurring work the requester asked for daily or continuously gets tied to ad-hoc turns instead of an explicit schedule, or teams declare "not stalled" because material is missing or capacity is busy — even though the requester's intended outcome is not happening.

- **工程の継ぎ目での無言の停滞**：前工程の材料は揃っているのに次工程が投入されず、どの列にも載らず、異常表示も出ないまま時間が過ぎ、依頼者に問われて初めて気付く。
- **内部事情による停滞の見逃し**：依頼者が毎日・常時と求めた仕事が通常の手番任せで0回の日が出る、あるいは「材料が無い」「担当未定」「枠切れ」を理由に停滞ではないと扱ってしまう。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Pick your most important multi-stage chain, write one line for its requester-defined success state (who receives what, in what state), and put one artifact-based check (file timestamp or next-stage output) on its riskiest handoff seam.
2. **How to check it worked:** Confirm the check fires on a deliberately stalled handoff and stays silent when the artifact advances, and that any missed cadence is flagged instead of excused.
3. **Skip for now:** Full multi-chain registries, cross-chain audits, and successor-watcher handovers can wait until more chains run in parallel.

1. **今日入れる1手**：最重要の多段工程を1本だけ選び、依頼者の求める成功状態（誰が・何を・どの状態で受け取るか）を1行で書き、最も詰まりやすい継ぎ目1か所に実物（出力の有無・更新時刻）の確認を置く。
2. **確かめる印**：わざと止めた状態で停滞を拾い、進んでいる状態で誤報しないことと、依頼者の望む頻度の欠けが「材料待ち」等で隠れないことを確かめる。
3. **今日まだ要らないもの**：全チェーン登録台帳、チェーン横断の定期監査、節目で後継へ引き継ぐ多段見張りは本数が増えてからでよい。

---

## Solution ／ 解決（どうするか）

### 12. A silent stall between stages is a violation ／ 工程間の無言の停滞は違反

**Principle.** In a chain, letting time pass while nobody picks up the start of the next stage is treated as a serious violation. Every chain has a watcher on the start of its next stage.

**In practice.**
- Each chain lists its stages, the owner of each handoff, and a start deadline for each handoff. Stalls happen at the seams, not inside the stages. A filled-in registration example: [`reference/chain-registration.md`](../chain-registration.md).
- Give each chain as a whole an owner, in addition to the owner of each handoff. Owners of single stages leave a gap at the chain level: nobody answers for the chain end to end. Close it with the chain registry, a periodic audit across chains, and the meeting (or the principal / designated arbiter if you do not hold formal meetings) as the body with authority to settle conflicts between chains.
- The watcher judges by artifacts (whether the next stage's input or output exists, and when it was last modified), not by status text or self-report.
- Before a watcher declares that its target has stopped or is abnormal, it reads the target once more and measures it once by a different route. If it cannot get both, it reports "unconfirmed (the watcher could not read the target)," not a stop. A failure to read is not a failure of the target. Whoever relays the watcher's report also checks the real thing once before passing it on.
- Before adopting a watcher's rule, test it on its own: it must fire on a deliberately stalled state and stay silent on a state that is progressing.
- On detection, follow up until the next stage's start is confirmed in the artifact. Sending a notification does not resolve the stall.
- Align a watcher's closing condition with the completion of the whole work, not with a milestone. If a watcher has to close at a milestone, it hands over to a successor watcher in the same run, and the handover is recorded. A watcher that closes at the midpoint leaves the second half unwatched, and a stall there is silent by construction.
- A watcher's work, like a delegation's, is complete when its result has reached the requester or the designated destination, not when the result has been saved or logged. Write the destination into the watcher when it is placed; a watcher with nowhere to deliver is not placed. Close the watcher by checking the delivery, and count a result that was saved but not delivered within the limit set for delivery (item 11, [`self-contained-delegation.md`](self-contained-delegation.md)) on the failure list.
- Silence known, harmless drift in the watcher itself (for example, a "valid from" field on the evidence it checks). Do not rely on people learning to ignore the noise.
- Where the watcher runs only while a machine is awake (profile A in [`execution-profiles-and-scaling.md`](execution-profiles-and-scaling.md)), also check for stalls at the start of every working session, so that a stall that began during the gap is caught.
- Split a pickup watcher (one whose only job is to notice that something has landed) into two stages. A light existence check runs from well before the expected landing, at a short interval. Only on the run that detects the landing does the heavy part run: checking the content, delivering the result, and closing the watcher itself, all in that same run. Placing a pickup at a single estimated time risks missing an early or late landing; running the heavy check every time adds load for nothing.
- A pickup watcher that does not close itself on the run where the landing is confirmed is refused at placement. Short-interval watchers that stay open after their work is done multiply, and that multiplication is itself an overreaction of the defenses (Tolerance in [`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md)). Give every such watcher a lifetime as well: when the lifetime runs out without a landing, it reports its state once and closes.
- Sort every finding a watcher raises into one of two tracks: **fix now** (cause and remedy are known and the fix fits in the current run) or **plan** (an owner and a deadline are recorded). Review both tracks in a fixed slot of every routine check. A finding in neither track, or a plan past its deadline, is reported as open. A finding that is only logged has not been handled.

**原則**：チェーンの工程の間で、次の工程の開始が拾われないまま時間が過ぎる状態を、重大な違反として扱う。各チェーンには次工程の開始を見る見張りを対で置く。

**運用**：
- チェーンごとに、工程、各受け渡しの担い手、各受け渡しの開始期限を書く。停滞は工程の中ではなく継ぎ目で起きる。登録の記入例は [`reference/chain-registration.md`](../chain-registration.md)。
- 受け渡しごとの担い手に加えて、チェーン全体にも持ち主を置く。工程ごとの持ち主だけでは、チェーンの端から端までに誰も責任を持たない隙間が残る。隙間は、チェーンの登録、チェーンをまたぐ定期の監査、チェーン同士の衝突を決める権限を持つ会議（定期の会議を持たない場合は責任者または指定の裁定役）で埋める。
- 見張りは文面や申告ではなく実物（次工程の入力・出力の有無と更新時刻）で判定する。
- 見張りは、対象が止まった・異常だと断定する前に、対象を1回読み直し、別の経路で1回実測する。両方が取れなければ、停止とは書かず「未確認（見張り側の読み取り失敗）」と書く。読み取りの失敗は、対象の停止ではない。見張りの報告を取り次ぐ側も、渡す前に実物で1回当たる。
- 見張りの判定式は、採用の前に単体で試す。わざと止めた状態で発火し、進んでいる状態で無音であること。
- 検出したら、次工程の開始を実物で確かめるまで追う。通知を出しただけでは解消ではない。
- 見張りの閉じる条件は、節目ではなく仕事全体の完了と揃える。節目で閉じる必要がある見張りは、同じ回のうちに後継の見張りへ引き継ぎ、引き継いだことを記録に残す。途中で閉じた見張りは後半を見なくなり、そこで起きる停滞は構造上無言になる。
- 見張りの仕事の完了は、委嘱と同じく、結果が依頼元か指定の届け先へ届いた時点とする。結果を保存した・記録した時点では終わらない。届け先は見張りを置く時に見張りへ書き込む。届ける先の無い見張りは置かない。見張りは届いたことを確かめて閉じる。保存されたが、届けの期限（11、[`self-contained-delegation.md`](self-contained-delegation.md)）までに届かなかった結果は、失敗の一覧に数える。
- 既知の無害なずれは、見張りの側で機械的に黙らせる（例：判定する証跡に「有効開始」の欄を持たせる）。人が雑音を無視することに頼らない。
- 見張りが機械の起きている間しか動かない場所（[`execution-profiles-and-scaling.md`](execution-profiles-and-scaling.md) の A）では、毎回の作業の開始時にも停滞を点検し、休止の間に始まった停滞を拾う。
- 拾いの見張り（何かが着地したことに気付くのが唯一の役目のもの）は、2段に分ける。軽い存在確認を、着地の見込みよりかなり前から短い周期で回す。着地を検出した回にだけ重い段を走らせ、中身の照合・届け・見張り自身を閉じることを、その同じ回で済ませる。拾いを見込みの一時刻に一発で置くと、早い着地も遅い着地も取り逃がしうる。重い照合を毎回回すと、負荷が増えるだけである。
- 着地を確かめた回に自分で閉じない拾いの見張りは、置く時点で拒否する。仕事が済んだ後も開いたままの短周期の見張りは増殖し、その増殖自体が防御の過剰反応になる（[`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md) の「寛容」）。こうした見張りには寿命も持たせる。着地が無いまま寿命が尽きたら、状態を1回報告して閉じる。
- 見張りが挙げた指摘は、全て2つの区分のどちらかに入れる。**即時対応**（原因と直し方が分かり、その回のうちに直せる）か、**計画**（担当と期限を記録する）である。定例点検の毎回、固定の欄で両方の区分を棚卸しする。どちらの区分にも入っていない指摘と、期限を過ぎた計画は、未処分として報告する。記録されただけの指摘は、扱われていない。

### 13. A stall is measured against the requester's intent ／ 停滞の判定基準は依頼者の意図

**Principle.** Whether something has stalled is judged by what the requester intended and wants. If they asked for work around the clock, then any stretch without work is a stall. Internal reasons (no material, no owner assigned, budget exhausted) never make it "not a stall." Missing material is itself a stall in the stage that should produce the material.

**In practice.**
- Record the intent for each chain in the requester's own words, with when and where they said it, and derive the watcher's criteria from that.
- At the start of every chain or task, write its success state in a fixed form: who receives what, in what state, for the work to count as a success. Measure progress by how close the work is to that state, not by how many stages are done. When the final state is waiting on the requester's decision, the work is stalled however far the stages have moved; pair it with a watcher that raises the pending decision again.
- Set the completion condition from what the requester asked for, not from what the stage happens to produce. Apply the same yardstick to every kind of work, not only to chains: watchers (which state counts as nothing to report), delegations and chains (what the requester receives), reports (what the reader can act on), status displays (what the principal can grasp at a glance), and scheduled jobs (which outcome the schedule exists to deliver). A stage that has finished its own steps while the requester's ask is still unmet has not completed.
- If the requester specified a frequency (daily, twice a day, continuously), run it on an explicit schedule (an unattended job, or an external scheduler or CI trigger) with a watcher on the time of the last success. Do not depend on a manual session or on someone's turn coming around; on a day the turn never comes, the work happens zero times.
- When the requester changes priorities or order, replace the watcher's inputs at once. A watcher running on the old yardstick will drive production against the new decision.
- Check the frequency the requester asked for against what the element's execution profile can deliver. If it cannot run that often there, record the shortfall and move the element to a profile that can ([`execution-profiles-and-scaling.md`](execution-profiles-and-scaling.md)); where no other profile is available, record the shortfall and renegotiate the frequency with the requester.

**原則**：停滞かどうかは、依頼者が何を意図し望んでいるかで判定する。24時間やれと言われたなら、24時間やらない状況は停滞である。内部の都合（材料が無い、担当未定、枠切れ）は停滞でない理由にならない。材料が無いことも、材料を作る工程の停滞である。

**運用**：
- チェーンごとの意図を、依頼者の言葉と、発言の時刻と場を付けて記録し、見張りの判定基準をそこから導く。
- チェーンやタスクの開始の時点で、成功の状態を決まった書式で書く。誰が・何を・どの状態で受け取れたら成功か、である。進捗は、済んだ工程の数ではなく、その状態にどれだけ近づいたかで測る。最終の状態が依頼者の判断待ちで止まっていれば、工程がどれだけ進んでいても停滞として扱う。判断待ちを改めて上げる見張りを対に置く。
- 完了の条件は、工程がたまたま出す物からではなく、依頼者が求めたものから置く。この物差しはチェーンに限らず、全ての種類の仕事へ当てる。見張り（どの状態を「報告することなし」と数えるか）、委嘱とチェーン（依頼者が何を受け取るか）、報告（読み手が何に動けるか）、状態の表示（責任者が一目で何を掴めるか）、定期ジョブ（その予定が届けるために置かれた成果は何か）である。依頼者の求めが満たされないまま自分の手順を終えた工程は、完了していない。
- 依頼者が頻度（毎日、1日2回、常時）を指定したら、明示した予定（無人のジョブ、または外部のスケジューラやCIの起動）で動かし、最終成功の時刻を見る見張りを付ける。手動の実行や、誰かの手番が回ってくることに頼らない。手番が来ない日、仕事は0回になる。
- 依頼者が優先や順序を改めたら、見張りの入力をすぐ差し替える。古い物差しで走る見張りは、新しい決定に反する生産を起こす。
- 依頼者が指定した頻度を、その要素の実行の場所が実際に出せる頻度と照らす。そこで出せないなら、不足を記録し、出せる実行の場所へ移す（[`execution-profiles-and-scaling.md`](execution-profiles-and-scaling.md)）。移せる場所が無い場合は、不足を記録したうえで、依頼者と頻度を相談し直す。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 12 — From practice (seam stall went unnoticed until asked):** The material for the next items in a production series was ready one evening, but the drafting stage was never dispatched. It sat in no queue, and nothing tracked it; the drafter's capacity had gone to other work that night. The stall surfaced only when the principal asked why reports had stopped. A watcher on that seam was installed the same night, and the principal asked for the same protection on every chain.
- **Item 12 — From practice (a watcher closed at a milestone):** A long multi-part job had a watcher that closed when the first part reached its milestone. The remaining stages then stalled for hours with nothing watching them, and the principal noticed before any member did. Closing conditions are now tied to the whole job, and a watcher that closes early must name its successor in the same run.
- **Item 12 — From practice (saved but never delivered):** A watcher finished its task, saved its result, and recorded itself complete. The result never reached anyone who had asked for it, and the gap surfaced only later; the principal called it a serious incident. Watcher completion is now defined as delivery, and the destination is written in when the watcher is placed.
- **Item 12 — Evidence status (two tracks for watcher findings):** *No standalone incident is cited for the two tracks. They extend the "recorded but untracked" incident in [`failure-collection-and-review.md`](failure-collection-and-review.md) from failures to watcher findings, on design grounds.*
- **Item 13 — From practice (ordinary turns produced three-day gap):** The principal wanted a message channel read at least daily. Reading was assigned to a member's ordinary turns, at most once a day, rather than to a scheduled job. On days the turn never came, nothing was read, and when the principal asked, the last read was three days old. Two scheduled runs a day replaced it, each reporting failure as well as success.
- **Item 13 — Evidence status (completion condition across kinds of work):** *No standalone incident is cited for applying the requester's ask to watchers, delegations, reports, status displays, and scheduled jobs. The three-day gap records a missed daily read, not this yardstick. Added on design grounds.*

- **項目12・実例（継ぎ目の停滞が責任者の問いまで表に出なかった例）**：連続して作る成果物の次の番号の材料が、ある晩に揃っていた。しかし起案の工程は投入されず、どの列にも載らず、追う仕組みも無かった。その夜、起案担当の枠は別の仕事に使われていた。停滞が表に出たのは、責任者が「報告が途絶えたのはなぜか」と尋ねた時である。その夜のうちにこの継ぎ目へ見張りを置いた。責任者は、全てのチェーンに同じ備えを求めた。
- **項目12・実例（節目で閉じた見張り）**：長い複数段の仕事の見張りが、前半の節目への到達で閉じた。その後の工程は、何にも見られないまま数時間止まり、職員の誰よりも先に責任者が気付いた。以後、閉じる条件は仕事全体に結び付け、早く閉じる見張りは同じ回のうちに後継を名指しする。
- **項目12・実例（保存したが届かなかった例）**：ある見張りは仕事を終えて結果を保存し、自分を完了と記録した。結果は、それを求めた誰にも届かず、隙間は後になって表に出た。責任者はこれを重大な事故とした。以後、見張りの完了は届けとし、届け先は見張りを置く時に書き込む。
- **項目12・根拠の状態（見張りの指摘の2区分）**：*2区分に固有の単独の実例は引いていない。[`failure-collection-and-review.md`](failure-collection-and-review.md) の「記録はあるが追跡が無い例」を、失敗から見張りの指摘へ広げたもので、設計上の理由による。*
- **項目13・実例（通常の手番任せで3日間読まれなかった例）**：責任者は、あるメッセージの経路を最低1日1回読むことを望んでいた。読み取りは定期のジョブにせず、職員の通常の手番で1日1回までとしていた。手番が来ない日は1回も読まれず、責任者が尋ねた時には最終取得が3日前だった。これを1日2回の定期実行に替え、成功した回だけでなく失敗した回も必ず報告させる。
- **項目13・根拠の状態（仕事の種類をまたぐ完了条件）**：*依頼者の求めを、見張り・委嘱・報告・状態の表示・定期ジョブへ当てることに、引用できる単独の実例は無い。3日間の実例が記録しているのは、毎日の読みが欠けることであり、この物差しではない。設計上の理由で足した。*

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Chain registration example: [`reference/chain-registration.md`](../chain-registration.md)
- Adapting watchers across local / always-on / cloud profiles: [`execution-profiles-and-scaling.md`](execution-profiles-and-scaling.md)
- Other silent-stop causes — forgotten intentional stops (stop shelf): [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)
- Other silent-stop causes — missing pickups / vanishing delegations: [`self-contained-delegation.md`](self-contained-delegation.md)
- Other silent-stop causes — work stopped by rate or usage limits: [`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)
