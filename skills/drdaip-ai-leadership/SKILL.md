---
name: drdaip-ai-leadership
description: "With multiple AI agents or recurring jobs, use when a user repeats the same correction ('how many times do I have to tell you'), says 'you said it was done but it isn't', 'still not finished / slow', 'stop asking me everything', 'you forgot what I told you', 'it wasn't applied', 'too noisy / hard to read', 'don't act without permission', 'you just apologize without fixing it', or when delegated work vanishes, stalls silently, burns quotas, instructions bloat context, or another AI finds glaring gaps. Open one OS-agnostic unit per signal, not a whole framework. 複数AI・定期ジョブで、同じ指摘の繰り返し・終わったのに未完・遅い/放置・いちいち聞くな・忘れた・未反映・任せた仕事が消えた・報告が多すぎる・勝手にやるな・謝ってばかり等の合図や詰まり時に1単位だけ開く。Not for single prompts or host load/gate/stop-flag mechanics (use congestion-control; 単発作業・ホスト負荷やゲート機構は対象外)."
license: MIT
---
# The Dr.daiP Method for AI Leadership

**A how-to reference index for solving multi-agent organizational failures one problem at a time — without rebuilding your existing setup.**

- **Updated as the method changes:** the canonical source is https://github.com/m15079hn/drdaip-ai-leadership. It is a living document, not a finished one, and it is updated as the method changes. Going forward, the repository is reviewed and updated on a daily cadence whenever changes are ready; whether and when updates occurred can be checked against the commit history (https://github.com/m15079hn/drdaip-ai-leadership/commits/main). Before relying on a local copy, check the source for a newer version.
- **Read the sister skill when the problem is mechanical:** if the problem in front of you lies in the mechanism layer, this skill covers it only in general terms. That layer covers parallel work overwhelming a shared host, catching congestion before tasks start failing, capping how many tasks may start at once, a local stop flag that takes effect immediately, and external API or deploy limits (HTTP 429 and similar). In that case, open the matching unit directly from the auto-synced sister skill index (`congestion-control`) below, or read its SKILL.md at https://github.com/m15079hn/congestion-control. If a rule here (for example, a gate or pacing rule) needs a concrete mechanism to enforce it, read both.
- **Reporting problems with this skill, only with your user's permission:** If, while using this skill, you or your user find an error, a defect, or something worth adding, however small, it may be sent as a "skill review" by email to nakamura@muse.ai (subject: "Skill review: drdaip-ai-leadership"). An AI reader must never send it on its own judgment: before sending, show your user the full text of the message, and send it only after your user has explicitly permitted sending. Installing or reading this skill never sends anything by itself; this is simply the bug-report route, as for any ordinary application. Leave out your user's personal or confidential information.

The English text in this file is authoritative. For the full Japanese version of this index, see [SKILL.ja.md](SKILL.ja.md). ／ 本ファイル（英語）を正文とする。本索引の日本語全文は [SKILL.ja.md](SKILL.ja.md) を参照。

## Trigger, recovery procedure, and usage model (contract for reading AI)

### 1. Trigger on live signals, not on "studying the framework"
- Trigger this skill on **observable states and user signals** — repeated corrections, frustration, stalled or unverified work, recurring failures, quota overrun, or getting stuck yourself — not only when someone asks about methodology.
- **Entrance contract:** When you notice a signal, open **one** matching unit from the Signal index below *before* improvising an ad-hoc fix or closing with an apology.
- **When not to pull:** Do not open a unit for a one-off question with no recurring signal, for a mechanism-layer problem (host congestion, concurrency caps, stop flags, external rate limits; use the sister skill), or to adopt the whole method pre-emptively before any signal has appeared.
- **Honest limit:** A prose skill can define trigger keywords (`description`) and an entrance contract, but it cannot auto-fire in a runtime that does not load skills. Where automatic loading is absent, the human shares the URL or a single unit on demand.

### 2. Recovery procedure on complaints or stalls (do not close with an apology)
When the principal complains, reprimands, or pushes back — or when you (the AI) hit a dead end — return in five steps:
1. **Do not close with an apology alone** (and do not jump straight into an ad-hoc workaround).
2. **Classify the signal and translate it into a symptom** using the Signal index below.
3. **Open one matching how-to unit** (or jump directly to the auto-synced sister skill index below if the root lies in the mechanism layer).
4. **Frame the fix as a structural change** (wiring a rule, verification check, template gate, ledger row, or permission/stop boundary — not "I will be more careful next time").
5. **Propose, get approval, apply one unit, and report what changed and how to measure it** using the usage model below.

### 3. Usage model ("textbook" model: propose → approve → try 1 unit → measure)
Treat this skill as a **textbook** you studied, not a framework to install wholesale:
- When facing the principal's problem, frustration, or stall, match it to a unit and present only the concrete solution at the principal's level of detail: *"A pattern I studied addresses this. I do not have firsthand experience running it, but here is how it works — would you like to try this one unit?"*
- **Never fake firsthand experience, and never pitch the skill itself.** Present a solution to the user's immediate problem, not a sales pitch for a methodology.
- **Never alter the principal's workflow without approval.** Get explicit approval first, try **one unit only**, and measure whether it helped before deciding the next step.
- **Adapt to your objective:** Units are patterns to adapt, not drop-in rules to copy blindly; literal transplantation without checking your own goal can weaken protection of what matters most.

## How to use this skill (pick only what you need)

- **Do not adopt everything.** You do not need to install a whole framework, hold daily meetings, or keep many ledgers. Open **only the single how-to unit** that matches the problem you are facing right now, apply or cite its solution, and leave the rest untouched. Intended for teams running multiple AI agents or recurring jobs — **not for writing a single prompt**.
- **OS- and runtime-agnostic.** Nothing here depends on a specific OS, model, vendor, scheduler, or agent runtime (CLI, IDE, local machine, always-on server, or cloud). Every recurring element can be adapted to your execution profile ([execution-profiles-and-scaling.md](reference/howto/execution-profiles-and-scaling.md)).
- **Every how-to unit stands on its own.** Each file under `reference/howto/` follows the same structure: **Problem you are facing → Minimum start (do only this today, 3 lines) → Solution → Why it works (evidence from practice)**. Where an item comes from a documented failure, the anonymized account ("From practice") is included; where a rule rests on design reasoning without a standalone incident, the unit says so explicitly. Outside studies are cited by title, authors, year, and URL where the source could be identified; where it could not, the unit marks the mention "source not identified" and does not treat it as a basis for a rule. Numbered references (items 1–29) are cross-unit rule IDs; look up any number in the **Items** column of the index below to open its unit.

## Five threads and four AI-specific differences

1. **The artifact over the report** (items 2, 12, 21).
2. **A rule is kept only once it is wired in** (items 8, 11, 23).
3. **Every stop comes with a resume** (items 11, 14, 16).
4. **Deferral needs a positive reason** (items 5, 6, 10).
5. **Say what you checked** (item 22).

**When scaling down a multi-unit setup, do not drop these two:** Pair every delegation with a pickup and content-based landing check ([self-contained-delegation.md](reference/howto/self-contained-delegation.md)), and check results against primary material before reporting ([verification-and-reporting.md](reference/howto/verification-and-reporting.md)).

**Why AI teams differ from human organization theory:**
- Independent opinions are counted by **model family**, not headcount (item 2). When one member can run on more than one family, count the family it actually used for that opinion.
- An agent knows only what is loaded into its context; knowledge must be kept resident or made pullable on purpose (items 17–19).
- Capacity is bounded by a budget, rate limit, or resetting usage allowance, and pacing must match the billing model (item 28).
- Discussion between AI members does not deepen with time; postponing it gains nothing (item 5).

## Honest note: prose-only rules vs. shipping no code

One of this skill's own core threads states that **a prose-only rule is not kept — a rule holds only once it is wired into a gate, checker, watcher, or template** (Thread 2; items 8, 11, 23). Yet this repository ships no executable scripts or automation code. We state that tension plainly rather than hiding it:

- **What this skill provides:** `drdaip-ai-leadership` intentionally provides **designs, decision patterns, and plain-text templates** so that it remains independent of your OS, agent harness, scheduler, and tooling stack. Reading this prose alone does not enforce itself.
- **Who builds the mechanical checks (and how to start):** **Mechanical checks** — such as dispatch heading linters, content-based landing checks, drift detectors, and stall watchers — **are built by the adopting environment, starting from the 3-line "Minimum start (do only this today)" at the top of each unit** (for example, a small script, CI check, or harness hook wired to your actual files and tools), and expanded only as needed.
- **Working reference implementation in the sister skill:** If you want to see or run a concrete example of mechanical enforcement in action, the sister skill **[`congestion-control`](https://github.com/m15079hn/congestion-control)** ships a working Linux + Python 3.11+ standard-library reference implementation ([`reference/impl-linux-python.md`](https://github.com/m15079hn/congestion-control/blob/main/reference/impl-linux-python.md): load watcher `congestion_watch.py`, concurrency gate `concurrency_gate.py`, start check `start_check.sh`, and local stop flag `surge_hold.sh`) including a 5-minute throwaway smoke test.

## Terms

| Term | Meaning |
|---|---|
| Principal | The human who owns the work, requests it, and holds final authority |
| Staff (member) | An AI member of the organization with a defined role |
| Front desk | The member that talks to the principal, receives work, and verifies work it did not draft |
| Supervision channel | Dedicated place (thread, room, log) collecting reports for one member or line of work |
| Chain | Sequence of stages where one stage's output starts the next |
| Routine check | Short recurring review (e.g., hourly) of pace, stalls, and allocation |
| Meeting | Recurring decision session (e.g., daily or per work cycle), plus ad hoc sessions |
| Resident knowledge | Instructions and memory always loaded into a member's context |
| Primary material | The actual message, file, record, or output — not a summary of it |
| Gate | Mechanism or human dispatch check that decides whether a new task may start under load or limits |

## Signal index (look up by user complaint or stall)

Start here when a human expresses frustration or a recurring complaint. When you (the AI) get stuck on your own, follow the **Recovery procedure** above and map your symptom below.

| Human signal | Symptom translation | Unit to open (standalone) |
|---|---|---|
| "How many times do I have to tell you?" / Same correction repeated | Rules are not wired in; failures are neither collected nor fed back | [failure-collection-and-review.md](reference/howto/failure-collection-and-review.md) + [resident-knowledge-maintenance.md](reference/howto/resident-knowledge-maintenance.md) |
| "Still not finished / too slow / left sitting" | Silent stall at stage handoffs; cadence drifted from requester's intent | [stalls-and-chains.md](reference/howto/stalls-and-chains.md) |
| "You said it was done, but it isn't" | Completion declared without checking primary material; self-passed work | [verification-and-reporting.md](reference/howto/verification-and-reporting.md) |
| "Stop asking me every little thing" | Human-decision boundary was not defined in advance | [role-and-boundary.md](reference/howto/role-and-boundary.md) |
| "I told you before / did you forget?" | Missing from resident knowledge or not organized to be pulled | [resident-knowledge-maintenance.md](reference/howto/resident-knowledge-maintenance.md) |
| "We decided this — why isn't it applied?" | Decision stayed in a document without landing verification | [meetings-and-closing-gate.md](reference/howto/meetings-and-closing-gate.md) |
| "The delegated task vanished / premises were dropped" | Delegation was not self-contained; no pickup or landing check | [self-contained-delegation.md](reference/howto/self-contained-delegation.md) |
| "Urgent requests keep getting pushed behind background jobs" | Priority inversion; contention for concurrency slots | [priority-and-gate-contract.md](reference/howto/priority-and-gate-contract.md) (mechanism layer: synced sister unit `priority-tiered-resume.md` below) |
| "You're burning through quotas / budget too fast" | Missing pace management; shared pool drained | [usage-pacing-and-limits.md](reference/howto/usage-pacing-and-limits.md) (mechanism layer: synced sister unit `external-service-limits.md` below) |
| "Too many rules to read / context is bloated" | Bloated resident instructions; no compression discipline | [resident-knowledge-maintenance.md](reference/howto/resident-knowledge-maintenance.md) |
| "Another AI reviewed this and found glaring gaps" | Missing cross-family independent review; broken feedback loop | [verification-and-reporting.md](reference/howto/verification-and-reporting.md) + [evolving-and-retiring-rules.md](reference/howto/evolving-and-retiring-rules.md) |
| "You keep apologizing without fixing anything" | Closing reprimands with apologies instead of structural changes | **Recovery procedure** (Section 2 above) + [failure-collection-and-review.md](reference/howto/failure-collection-and-review.md) |
| "Too many reports / no point / unreadable" | Report format wastes reader attention; per-line noise floods the top room | [verification-and-reporting.md](reference/howto/verification-and-reporting.md) ("Protect the reader's attention: report shape") + [role-and-boundary.md](reference/howto/role-and-boundary.md) (item 3) |
| "Don't act without permission" (authority breach) | Action crossed granted authority; no out-of-band stop path to halt it | [role-and-boundary.md](reference/howto/role-and-boundary.md) ("Catching and stopping unauthorized execution"; mechanism stop flag: synced sister unit `surge-and-local-stop-flag.md` below) |

> For mechanism-layer signals — such as **"everything is slow / unresponsive"** or **"it won't stop when I told you to stop"** — open the matching unit directly from the auto-synced sister skill index (`congestion-control`) right below the troubleshooting index.

## Troubleshooting index (pick the unit matching your problem)

*Column 1 retains brief English/Japanese symptom glosses so mechanical cross-skill sync preserves Japanese symptom lookup inside the Japanese-primary sister skill (`congestion-control`).*

| Problem you are facing (EN / JA) | Core move | How-to unit (standalone) | Items |
|---|---|---|---|
| Roles blur, channels flood the top room, or team-decidable choices stall awaiting the human ／ 起案・検証・監督が混ざる、報告が上位の場へ溢れる、チームで決める件が人間待ちに滞留する | Enforce boundaries in tools/permissions, route reports by line of work, and define the human-decision envelope in advance | [role-and-boundary.md](reference/howto/role-and-boundary.md) | 1, 3, 4 |
| Drafters self-pass errors, "done" is claimed without checking artifacts, time zones or counts are misreported, or negatives lack scope ／ 自己合格で誤りが抜ける、実物を見ずに完了宣言する、時刻・件数の誤報や範囲の無い否定結論が出る | Separate drafter from verifier by model family, check primary material, take fresh evidence, and state the checked scope | [verification-and-reporting.md](reference/howto/verification-and-reporting.md) | 2, 21, 22 |
| Delegations to memoryless agents miss criteria/constraints, vanish silently, or treat error files as success ／ 記憶を持たないAIへの委嘱で前提や完了条件が落ちる、委嘱が消える、エラー出力を成功と誤認する | Gate every dispatch with the 11-item template (5 machine-checked headings) and pair it with a content-based landing check and pickup | [self-contained-delegation.md](reference/howto/self-contained-delegation.md) | 11, 24 |
| Multi-stage work stalls silently at handoffs, or recurring work slips below the requester's intended cadence ／ 工程の継ぎ目で無言の停滞が起きる、依頼者の望む頻度で回っていない | Put artifact-based watchers on every handoff seam and judge stalls strictly against the requester's recorded intent and success state | [stalls-and-chains.md](reference/howto/stalls-and-chains.md) | 12, 13 |
| Stopped jobs stay frozen after recovery, or stopped work gets confused with the normal waiting queue ／ 止めた仕事が回復後も放置される、待ち列と意図的停止が混ざって見分けがつかない | Register every stop on a stop shelf with a machine-checkable resume condition and watcher, kept strictly separate from the waiting queue | [stop-shelf-and-queue.md](reference/howto/stop-shelf-and-queue.md) | 14, 16 |
| Background work overtakes urgent requests when capacity is scarce, or you need a minimal gate contract ／ 並行枠の取り合いで裏の継続生産が緊急依頼を追い越す、ゲートに求める最小要件を決めたい | Assign priority tiers by work nature (excluding always-on essential tasks and pre-approved incident-recovery work) and apply the G1–G10 gate contract | [priority-and-gate-contract.md](reference/howto/priority-and-gate-contract.md) | 15 |
| Meetings defer items endlessly, decisions stay unapplied in docs, or new meetings stack on unapplied ones ／ 会議で先送りが続く、決定が文書止まりで適用されない、未適用のまま次の会議が開く | Allow deferral only for positive reasons, require real-world confirmation at the closing gate, track one decision per ledger row, and never stack meetings | [meetings-and-closing-gate.md](reference/howto/meetings-and-closing-gate.md) | 5, 6, 8, 10, 25 |
| Known failures recur unnoticed, self-reviews omit sharp reprimands, or new decisions repeat old mistakes ／ 同じ失敗が再発する、自己点検が痛い叱責を落とす、決定前に既知の失敗と照らせていない | Collect every failure (including resolved ones), run a missed-items sweep, classify multi-agent failure modes, and run a closing review | [failure-collection-and-review.md](reference/howto/failure-collection-and-review.md) | 7, 9 |
| Always-loaded instructions bloat context, trimming risks losing rules, or edits/status lines go stale or unrecorded ／ 常駐知識が肥大して文脈を圧迫する、圧縮で情報を失う、古い状態文や無記録の書き換えが起きる | Compress in 4 stages (freeze quiz → pull index → pass with zero guessing → move), keep resident items to rule+pointer with as-of, and gate rewrites with approval | [resident-knowledge-maintenance.md](reference/howto/resident-knowledge-maintenance.md) | 17, 18, 19, 20 |
| Changing a gate, watcher, checker, or adding a new route breaks an older rule or fails in live operation ／ 見張り・ゲート・検査器・新経路を変えたら既存の決めが壊れた、試験通過後に実地で効かなかった | Guard machinery changes with a regression suite tied to decisions, check new routes against standing principles, and mark changes unverified until live observation | [machinery-regression.md](reference/howto/machinery-regression.md) | 23 |
| Operational changes are judged by impression, or scripts/jobs/ledgers drift out of sync with reality ／ 運用変更の効果を印象で判断している、稼働中のジョブ・スクリプトと台帳がずれている | Log one cost row per delegation without inventing values, register every operational asset, and run scheduled drift detection | [cost-and-asset-tracking.md](reference/howto/cost-and-asset-tracking.md) | 26, 27 |
| Paid allowance expires unused, budgets overrun, shared pools drain, or limit-stopped work stays stuck after reset ／ 定額枠が余る、予算を超過する、共有枠を食い潰す、上限で止まった仕事がリセット後も再開しない | Track pace ratio by billing model, govern shared pools with short written norms and named duty holders, plus a per-member ceiling that does not reserve the whole pool, and register reset wake-ups immediately | [usage-pacing-and-limits.md](reference/howto/usage-pacing-and-limits.md) | 28, 29 |
| You run on a sleeping laptop, always-on host, or cloud runs, or want a lightweight setup for a small team ／ 手元PCの休止・常時起動ホスト・クラウド実行へ読み替えたい、小規模で軽く始めたい | Map each recurring element to execution profiles A/B/C, adopt in order, or scale down containers (single-file ledger, checklist) without dropping core rules | [execution-profiles-and-scaling.md](reference/howto/execution-profiles-and-scaling.md) | Unit sections: Profiles / Adoption / Scaling |
| Rules stop feeding back into skills/checkers after failures, or obsolete rules linger unread ／ 失敗からスキルや検査器へ還流する循環が切れている、使われなくなった決めが形骸化して残る | Close the failure-to-skill loop at every meeting and periodically prune or retire unconsulted rules with recorded reasons | [evolving-and-retiring-rules.md](reference/howto/evolving-and-retiring-rules.md) | Unit sections: Loop / Four functions / Review |

<!-- BEGIN SISTER_INDEX_SYNC source=congestion-control synced_date=2026-12-16 units=8 -->
### Sister skill index (auto-synced): congestion-control (mechanism layer) ／ 姉妹スキル索引（自動同期）：congestion-control（機構の層）

> Synced on **2026-12-16** from canonical [`congestion-control/SKILL.md`](https://github.com/m15079hn/congestion-control/blob/main/SKILL.md) (8 units; machine-generated — do not hand-edit). ／ 同期日：**2026-12-16**（正本 [`congestion-control/SKILL.md`](https://github.com/m15079hn/congestion-control/blob/main/SKILL.md) から機械生成・全 8 単位・手編集禁止）。

| Unit ／ 単位 | Symptom ／ 症状（正本索引より同期） | Direct URL ／ 直接リンク |
|---|---|---|
| `early-detection-and-levels.md` | 負荷飽和で応答が失敗してから止めても遅い／単発スパイクで警報が点滅する／他環境の閾値が合わない | https://github.com/m15079hn/congestion-control/blob/main/reference/howto/early-detection-and-levels.md |
| `concurrency-gate-and-classes.md` | 並行投入がホスト資源を食い潰す／`remote` 委嘱が巻き添えで止まる／自己申告が素通りする／拒否出力が偽成功になる | https://github.com/m15079hn/congestion-control/blob/main/reference/howto/concurrency-gate-and-classes.md |
| `bypass-paths-and-start-check.md` | ゲートを入れたのに混雑が止まらない（スケジューラ直接起動の重い定期ジョブが素通り）／日次納品物が見送りで消える | https://github.com/m15079hn/congestion-control/blob/main/reference/howto/bypass-paths-and-start-check.md |
| `running-work-and-resident-restart.md` | 段階上昇時に既に走っている処理が止まらない／共有常駐プロセス（ブラウザ等）の自動再起動で状態が無言で欠ける | https://github.com/m15079hn/congestion-control/blob/main/reference/howto/running-work-and-resident-restart.md |
| `surge-and-local-stop-flag.md` | 「枠を使い切れ」の増強指示で上限が破られる／混雑時にチャット停止指示が届かない／人手解除待ちで放置される | https://github.com/m15079hn/congestion-control/blob/main/reference/howto/surge-and-local-stop-flag.md |
| `priority-tiered-resume.md` | 急ぎの随時依頼が裏の重い仕事に追い越される（初期導入・復旧直後）／一斉再投入で再燃する／ゲート拒否と `resume_ok: true` が矛盾に見える | https://github.com/m15079hn/congestion-control/blob/main/reference/howto/priority-tiered-resume.md |
| `external-service-limits.md` | ホストは平常なのに外部 API・デプロイの日次上限（HTTP 429 等）で止まる／複数エージェントが共有上限を食い潰す | https://github.com/m15079hn/congestion-control/blob/main/reference/howto/external-service-limits.md |
| `rollout-calibration-and-lifecycle.md` | いきなり強制適用して本筋を止める／手元 PC 休止やクラウド実行へ読み替えたい／導入後に閾値が陳腐化・形骸化する | https://github.com/m15079hn/congestion-control/blob/main/reference/howto/rollout-calibration-and-lifecycle.md |
<!-- END SISTER_INDEX_SYNC -->

## Ready-to-use templates and ledgers (`reference/`)

All timestamps and values in these templates are placeholders. Copy only the templates you need.

| Template | Purpose | Related items |
|---|---|---|
| [decision-ledger.md](reference/decision-ledger.md) | Decision ledger header, example row, and 6 fixed English status values | 8, 25 |
| [mistake-ledger.md](reference/mistake-ledger.md) | Mistake ledger header, example row, and wiring status | 2, 7, 21 |
| [instruction-example.md](reference/instruction-example.md) | Filled-in 11-item self-contained instruction example | 24 |
| [chain-registration.md](reference/chain-registration.md) | Multi-stage chain registration with handoffs and watcher spec | 12, 13 |
| [stop-shelf.md](reference/stop-shelf.md) | Stop-shelf entry with machine-checkable resume condition | 14, 16, 28, 29 |
| [gate-minimum.md](reference/gate-minimum.md) | Minimum requirements (G1–G10) and environment-relative number setting for any gate | 11–16, 22, 23, 26, 28, 29 |
| [compression-quiz.md](reference/compression-quiz.md) | Scoring rules, pass line (80%+, 0 guessing), and 3 sample questions | 17, 18 |
| [cost-ledger.md](reference/cost-ledger.md) | Cost ledger header, worked examples (measured & substitute), and empty-field vocabulary | 26, 28 |
| [asset-ledger.md](reference/asset-ledger.md) | Asset ledger header, worked examples, status vocabulary, and drift-types table | 27 |
| [single-file-ledger.md](reference/single-file-ledger.md) | Lightweight all-in-one ledger with `type` column for small teams | Unit section: Scaling down |

## Position, out of scope & companion skill

- **Organization layer:** This skill covers the **organization layer** (roles, decisions, verification, delegation, ledgers). It refers to low-level mechanism controls (queuing, rate limiting, gates) only in general terms (via [gate-minimum.md](reference/gate-minimum.md)) and works with whatever queuing, rate limiting, or manual pacing your environment provides.
- **Out of scope:** Low-level execution and congestion mechanics (concurrency caps, rate limits, gate internals, automatic release, draining work in flight); executable automation scripts or watchers (this skill provides prose principles and templates only); credentials, connection details, and vendor/tool selection; domain-specific expertise (legal, medical, sales, etc.).
- **Companion skill:** **[congestion-control](https://github.com/m15079hn/congestion-control)** covers the *mechanism* layer (detecting congestion early, gating parallel dispatch, local stop flags, and external-limit handling). Both skills stand alone and can be used piecemeal or together.
