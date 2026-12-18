# Stop Shelf vs. Waiting Queue (Never Forget a Stop) ／ 停止の棚と待ち列の分離（止めたら再開を対に）

> **Standalone how-to unit (`drdaip-ai-leadership`, items 14, 16)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime. (Terms: *principal* = human owner, *member* = AI staff, *gate* = mechanism or human dispatch check; full glossary in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 14・16）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わない（用語：責任者＝人間、職員＝AI、ゲート＝投入可否の判定機構または人手の確認。全用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Stopped jobs stay frozen after recovery:** During an incident or load shedding, a job or mechanism is turned off without registering a resume condition or watcher. Once the incident passes, nobody remembers to turn it back on, and dashboards or jobs sit frozen indefinitely.
- **Stop shelf and waiting queue look the same:** Work that will flow automatically when capacity opens up (waiting queue) and work that was deliberately stopped for a specific reason (stop shelf) are mixed in records or on status boards, so the human cannot tell what will resume on its own and what needs its own condition.

- **回復後も止まったままの放置**：障害対応や負荷遮断でジョブや仕組みを切ったのに再開条件と見張りを付けず、負荷が去った後も表示盤やジョブが止まったまま忘れられる。
- **待ち列と意図的停止の混同**：空きが出れば自然に流れる待ち（待ち列）と、固有の理由で意図的に止めた仕事（停止の棚）が台帳や表示上で区別できず、何が自動で動き出すのか判断できない。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Whenever you disable a job or pause work today, write one stop-shelf line (what was stopped, why, a concrete resume condition, and who checks it) kept separate from your normal waiting list.
2. **How to check it worked:** Confirm you can tell at a glance what will resume automatically versus what stays stopped, and that the paused item is re-enabled and verified in the real output once its condition clears.
3. **Skip for now:** Daily automated sweeps, four-party gate stop/restore registries, and dedicated status dashboards can be added later.

1. **今日入れる1手**：今日ジョブや作業を止める時は、通常の待ち列とは別の場所に1行だけ「停止の棚」（何を止めたか・理由・具体的な再開条件・確認担当）を書いてから止める。
2. **確かめる印**：自然に流れる待ちと意図的な停止が一目で区別でき、条件が戻った後に止めた作業が放置されず実物で再開確認されることを確かめる。
3. **今日まだ要らないもの**：毎日の自動掃除スクリプト、ゲート別の4者登録簿、専用の状態表示盤は停止件数が増えてからでよい。

---

## Solution ／ 解決（どうするか）

### 14. Watch what was stopped until it restarts ／ 止めたものは再開まで見守る

**Principle.** Anything stopped (a dispatch, a held task, a disabled mechanism) gets a resume condition and a watcher at the moment it is stopped, and is followed until the restart is confirmed in the real thing. Separately, obsolete waits and records are judged and cleared every day.

**In practice.**
- A stop is real only once it is registered on the stop shelf.
  - **Required fields:** what was stopped and its kind (a dispatch, a job, or a mechanism), who stopped it and when, why, a resume condition a machine can judge (or, for a stop that will not resume, the reason for retiring it in `closed_note`), and the watcher that checks it (none needed once retired).
  - **Recommended fields:** the release mode (automatic, or manual until a stated time), the steps that confirm the restart actually landed, where the work delivers its output, the time last shown in the regular report (`presented_at`, required when the report section below is used), and a status (`stopped` → `resumed-unconfirmed` → `resumed-confirmed`, or `closed` with `closed_note`).
  - Watchers cannot see stops that are not on the shelf. A filled-in example: [`reference/stop-shelf.md`](../stop-shelf.md).
- Prefer automatic release once the condition holds. Release that only a human can perform leaves things stopped long after recovery.
- For each gate and each mechanism that can stop work, register four things in advance: who approves passage (the owner of the process it protects, not the member that built it), what a machine checks before any human looks, who may stop it, and who may restore it. Stopping and restoring are separate questions; a stop that only its builder knows how to undo stays stopped.
- A daily sweep closes waits that are obsolete or expired and records that are no longer needed. Two kinds are never closed by the sweep: items where resuming versus closing changes real-world harm, and items whose basis cannot be verified.
- Show what is stopped in its own section of a regular report the principal already reads: new stops every time the report goes out, and the full shelf on a fixed longer cycle. Every entry carries either a resume condition or, for a stop that will not resume, the reason for retiring it, together with the time it was last presented. An entry with neither is reported as incomplete.
- The shelf is complete only when a stop that is not on it can be found. On a schedule, compare the shelf with the real sources of stops (the scheduler's disabled and deleted jobs, held delegations, switched-off mechanisms) and register or report every stop missing from the shelf. Judge the shelf by this comparison, not by its number of entries.

**原則**：止めた投入・保持した作業・無効化した仕組みには、止めた時点で再開条件と見張りを対にし、再開が実物で確かめられるまで追う。あわせて、廃止・失効した待ちと不要になった記録は、毎日、自分で判定して閉じる。

**運用**：
- 止めたことになるのは、停止の棚に登録した時だけである。
  - **必須の欄**：何を止めたかとその種別（投入・ジョブ・仕組み）、止めた者と日時、なぜ、機械で判定できる再開条件（再開しない停止では代わりに廃止の理由 `closed_note`）、それを見る見張り（廃止して閉じた後は不要）。
  - **推奨の欄**：解除の方式（自動、または時刻を区切った手動）、再開が実際に着地したことを確かめる手順、仕事の届け先、定期の報告で最後に示した時刻（`presented_at`。下の定期報告の節を使う場合は必須）、状態（停止中→再開・未確認→再開・確認済み、または `closed_note` を付けた閉鎖）。
  - 見張りは、棚に無い停止を見られない。記入例は [`reference/stop-shelf.md`](../stop-shelf.md)。
- 条件が満たされたら自動で解除する形を優先する。人手でしか解除できない形は、回復の後も止まったままを生む。
- ゲートと、仕事を止めうる仕組みごとに、次の4点を事前に登録する。通過を承認する者（作った職員ではなく、それが守る工程の責任者）、人が見る前に機械が確かめること、止めてよい者、戻してよい者。止めることと戻すことは別の問いである。作った者しか戻し方を知らない停止は、止まったままになる。
- 毎日の掃除で、廃止・失効した待ちと不要な記録を閉じる。ただし、再開か閉鎖かで実害が変わるものと、根拠を確かめられないものは閉じない。
- 止まっている物は、責任者が既に読んでいる定期の報告の中に、独立の節として示す。新しい停止は報告の毎回、棚の全件は決まった長めの周期で示す。各行は、再開条件か、再開しない停止なら廃止の理由のどちらかを持ち、最後に示した時刻を添える。どちらも無い行は、未完成として報告する。
- 棚が完全と言えるのは、棚に無い停止を見つけられる時だけである。決まった周期で、棚を停止の実際の出どころ（スケジューラの無効化・削除したジョブ、保持した委嘱、切った仕組み）と突き合わせ、棚に無い停止を全て登録するか報告する。棚の判定は、行の数ではなく、この突き合わせで行う。

### 16. Distinguish the waiting queue from the stop shelf ／ 待ち列と停止の棚の区別

**Principle.** Work that will flow once the gate opens or capacity frees up (the waiting queue) and work that was deliberately stopped for a reason (the stop shelf) are kept separate, both in the ledgers and on the display. Opening the gate releases the queue, not the shelf. Shelved work resumes only when the condition it was stopped under is met.

**In practice.**
- Keep the two in separate records, or at least separate record types, with separate fields. The queue carries a tier, a deadline, and an expiry. The shelf carries the fields defined in item 14 above.
- Make the difference visible at a glance on any status board. When the two are mixed, the principal reads stopped work as "just waiting" and cannot tell what will happen on its own.

**原則**：ゲートが開くか空きが出れば流れる待ち（待ち列）と、理由があって意図的に止めた記録（停止の棚）を、台帳でも表示でも区別する。ゲートが開いて流れるのは待ち列であり、停止の棚の分ではない。停止の棚の分は、止めた時の条件が満たされて初めて再開する。

**運用**：
- 両者は別の記録か、少なくとも別の種別にし、欄も分ける。待ち列は区分・締め・失効を持つ。停止の棚の欄は 14 の定義による。
- 稼働の表示では、違いが一目で分かるようにする。混ぜると、責任者は止めたものを「待っているだけ」と読み、何が自然に動くのかを判断できない。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 14 — From practice (unregistered stop left a dashboard frozen overnight):** During load shedding, the job that refreshes the status board was switched off. The stop was not registered and nothing watched for the condition to resume, so after the load had passed, the board stayed frozen until the next morning, when its staleness was noticed. A second board had the same gap. Both jobs were re-enabled by hand.
- **Item 14 — From practice (stopped items invisible as a set):** Jobs had been stopped or deleted in several places over time, and no one view showed them together; the principal could not tell what was stopped, why, or whether it would come back. The report section, the resume-or-retire field, and the comparison against the real sources of stops were added together.
- **Item 16 — From practice (records separated them, but the status board did not):** On the status board, the stop shelf and the waiting queue appeared under labels the principal could not tell apart, and the principal asked which items would start on their own. The distinction existed in the records (the queue flows when the gate opens; shelved work resumes only on its own condition) but not on the display.

- **項目14・実例（棚に登録せず切った表示盤更新ジョブが翌朝まで止まった例）**：負荷遮断の際、稼働の表示盤を更新するジョブを切った。止めたことは登録されず、再開の条件を見る見張りも無かった。負荷が去った後も表示盤は止まったままで、翌朝に古さに気付いて初めて分かった。もう1つの表示盤にも同じ漏れがあった。2つのジョブとも手で有効に戻した。
- **項目14・実例（止まっている物が一覧で見えなかった例）**：時期も場所もばらばらに止めた・消したジョブがあり、まとめて見る面が無かった。責任者は、何が・なぜ止まっていて、戻るのかどうかを判断できなかった。報告の節、再開か廃止かの欄、停止の実際の出どころとの突き合わせを一度に足した。
- **項目16・実例（記録では分けていたが表示で区別できなかった例）**：稼働の表示盤では、停止の棚と待ち列が、責任者には区別のつかない表示で並んでいた。責任者は、どれが自然に動くのかを尋ねた。区別（待ち列はゲートが開けば流れ、棚の分はそれぞれの条件で初めて再開する）は記録の側にはあったが、表示には無かった。

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Stop shelf example entry: [`reference/stop-shelf.md`](../stop-shelf.md)
- Single-file ledger keeping `stop` and `queue` as distinct types: [`reference/single-file-ledger.md`](../single-file-ledger.md)
- Minimum gate contract (G4, G5 for queue/shelf separation and automatic release): [`reference/gate-minimum.md`](../gate-minimum.md)
- Other silent-stop causes — handoff stalls between stages: [`stalls-and-chains.md`](stalls-and-chains.md)
- Other silent-stop causes — pairing delegations with pickups and resume watchers: [`self-contained-delegation.md`](self-contained-delegation.md)
- Resuming work stopped by rate/usage limits: [`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)
