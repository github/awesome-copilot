# Adapting to Execution Profiles and Scaling Down ／ 実行の場所への読み替え・段階導入・小規模軽量形

> **Standalone how-to unit (`drdaip-ai-leadership`, Execution Profiles, Adoption Order, Scaling Down)** — Apply this unit when adapting recurring rules to your own machine, server, or cloud environment, or when adopting only a lightweight subset for a small team. (Core terms such as *principal*, *member*, *front desk*, and *gate* are defined in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、実行の場所による読み替え・導入の順序・小規模での軽量形）** — 手元PC・常時起動ホスト・クラウド実行へ読み替えたい時、あるいは小規模チームで軽い入れ物から始めたい時に単独で参照できる（責任者・職員・窓口・ゲート等の基本用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Recurring rules assume an always-on host:** Installing a skill starts nothing — a skill is text read by a running agent. On a laptop that sleeps or in stateless cloud runs, watchers stop silently or miss local uncommitted files unless adapted explicitly.
- **Full machinery feels too heavy for a small team:** Running separate ledgers, routine checks, and automated watchers from day one creates too much overhead; you need to know which containers can be lightened and which core rules can never be dropped.

- **常時起動ホスト前提のギャップ**：スキルは入れただけでは何も始めない。休止する手元PCや毎回初期化されるクラウド実行では、見張りや単発の起こし直しがそのままでは動かず、無言で欠ける。
- **小規模チームでの導入コスト**：最初から全29項・11台帳・自動見張りを揃えるのは重すぎる。どの入れ物を軽くでき、どの核だけは落とせないかを見極めたい。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Label your setup as Profile A (awake local machine), B (always-on host), or C (provider cloud), and start with a single-file ledger ([`reference/single-file-ledger.md`](../single-file-ledger.md)) plus a three-item session-start checklist (stalled handoffs, stop shelf, waiting pickups).
2. **How to check it worked:** At the start of your next working session, run the three-item checklist before new work and verify no gap from sleep or stateless runs went unnoticed.
3. **Skip for now:** Separate ledgers per domain, 24/7 automated watchers, and all seven progressive adoption stages are unnecessary until your team outgrows the lightweight setup.

1. **今日入れる1手**：自環境が A（手元PC）・B（常時起動ホスト）・C（クラウド実行）のどれかを決め、まずは1ファイル統合台帳（[`reference/single-file-ledger.md`](../single-file-ledger.md)）と作業開始時の3点点検表（停滞・停止の棚・未回収の委嘱）だけで始める。
2. **確かめる印**：次の作業開始時に新しい仕事より先に3点点検表を回し、休止や単発実行の合間に起きた抜けを拾えたことを確かめる。
3. **今日まだ要らないもの**：用途別の複数台帳、常時稼働の自動見張り、段階導入7ステップの全面実施は小規模なうちは不要である。

---

## Solution ／ 解決（どうするか）

### Where the method runs: execution profiles ／ 実行の場所による読み替え

The environment this method comes from runs on an always-on host: watchers, routine checks, and chains of stages keep running whether or not anyone is at the screen. Yours may not. Installing a skill starts nothing; a skill is text that a running agent reads. Every recurring element of this method (watchers, routine checks, scheduled pickups, one-time wake-ups, chains) runs only where something starts it. Before adopting recurring elements (items 11–16 and 28–29: [`self-contained-delegation.md`](self-contained-delegation.md), [`stalls-and-chains.md`](stalls-and-chains.md), [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md), [`priority-and-gate-contract.md`](priority-and-gate-contract.md), [`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)), decide which profile below each recurring element runs on, and write the profile into that element's registration (for a chain or a watcher, its chain registration: item 12 and [`reference/chain-registration.md`](../chain-registration.md); for delegated work, the record kept under item 11).

| Profile | What keeps running | What to change |
|---|---|---|
| **A. Awake local machine:** an agent in a CLI, IDE, or desktop app on the machine you work on | Only while the machine is awake and the agent or its scheduler is running. Sleep, shutdown, or quitting the app stops watchers without a word, and scheduled runs that fall in the gap may not happen. | Treat time asleep as unobserved, not as "nothing happened." At the start of every working session, before any new work, run the fixed checklist from "Scaling down" below and catch up on every recurring element whose time passed during the gap. A stall that began while the machine slept is still a stall (items 12, 13, [`stalls-and-chains.md`](stalls-and-chains.md)). Work the requester wants at a set frequency while the machine is off belongs on profile B or C. |
| **B. Always-on separate host:** a machine or server kept awake and reached remotely | Everything that runs on that host, as long as it stays awake and connected. | Keep the ledgers, the stop shelf, and the logs on that host, not on the device you view it from. Viewing or steering a session from another screen does not move where it runs; check the host, not the screen. Have something other than the watcher itself report when the watcher stops (item 12, [`stalls-and-chains.md`](stalls-and-chains.md)). This is the profile the method comes from. |
| **C. Provider-hosted runs:** scheduled or event-triggered agent runs on the provider's machines | Scheduled runs continue while your own machine is off, within the provider's minimum interval and concurrency. | A run usually starts fresh and sees a copy of the repository, not your local files or uncommitted work. Keep the ledgers and the rules each run needs where every run reads them (the repository or a shared store), and pick up results from there (item 11, [`self-contained-delegation.md`](self-contained-delegation.md)). Derive watcher and routine-check intervals from the provider's minimum interval, and stall thresholds from those intervals (item 13, [`stalls-and-chains.md`](stalls-and-chains.md)). Capacity limits are the provider's; take the gate's numbers from them ([`reference/gate-minimum.md`](../gate-minimum.md)). Host-level congestion control has nothing to protect here. |

Across all profiles:
- One chain may cross profiles, for example planned on a local machine and run in the cloud. Each crossing is a handoff between stages and needs an owner, a start deadline, and a pickup (item 11, [`self-contained-delegation.md`](self-contained-delegation.md); item 12, [`stalls-and-chains.md`](stalls-and-chains.md)).
- Depending on the runtime, a delegated agent (a subagent, or a member started in another session) may start without this skill or the principal's resident instructions. Do not rely on inheritance. Put the rules the member needs into the instruction itself (item 24, [`self-contained-delegation.md`](self-contained-delegation.md)).
- If a profile cannot run an element as often as a rule assumes, record the shortfall in the element's registration and say so in the routine check. Do not report a watcher as running on a profile that cannot run it.

**When the main system itself stops.** Where the main system runs unattended (such as profile B), if the system that runs the front desk and the watchers stops, nothing inside it can tell the principal. Give the first notice to a watcher that runs on a separate system: it fires when the main system has not responded for longer than a set time and tells the principal through a channel that does not depend on the main system. Make this a standing route, not something improvised during an outage; the next outage is its first real test, and until then it is "unverified."

After recovery, do not return to normal on the impression that things look fine. List every piece of work that could have been affected during the outage (runs that were due, deliveries in flight, watchers that should have fired), check each one against the real thing, and return to normal only when none has been missed. Record the cause only as far as it is established; where accounts differ, say so instead of choosing one.

本手法のもとになった環境は常時起動のホストで動いている。見張り・定例点検・工程の連なりは、画面の前に人がいてもいなくても回り続ける。利用者の環境がそうとは限らない。スキルは入れただけでは何も始めない。スキルは、動いているエージェントが読む文章である。繰り返しの要素（見張り・定例点検・定期の拾い・単発の起こし直し・工程の連なり）は、何かがそれを起動する場所でしか回らない。繰り返しの要素（項目 11〜16・28〜29：[`self-contained-delegation.md`](self-contained-delegation.md)・[`stalls-and-chains.md`](stalls-and-chains.md)・[`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)・[`priority-and-gate-contract.md`](priority-and-gate-contract.md)・[`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)）を導入する前に、繰り返しの要素ごとに下のどの実行の場所で回すかを決め、登録（工程の連なりや見張りは 12 と [`reference/chain-registration.md`](../chain-registration.md) のチェーン登録、委嘱の仕事は 11 の記録）に書く。

| 実行の場所 | 何が回り続けるか | 何を変えるか |
|---|---|---|
| **A. 起きている手元の機械**：手元の機械の CLI・IDE・デスクトップアプリで動くエージェント | 機械が起きていて、エージェントかそのスケジューラが動いている間だけ。休止・電源断・アプリの終了で、見張りは無言で止まり、その間に当たる予定の回は実行されないことがある | 休止の間は「何も無かった」ではなく「見ていなかった」として扱う。毎回の作業の開始時に、新しい仕事より先に、下の「小規模での軽量形」の点検表を回し、休止の間に時刻が来た繰り返しの要素を全て追いつかせる。休止中に始まった停滞も停滞である（12・13、[`stalls-and-chains.md`](stalls-and-chains.md)）。機械を切っている間にも決まった頻度で要る仕事は、B か C に置く |
| **B. 常時起動の別のホスト**：起こしたままにして、離れた所から使う機械・サーバ | そのホストで動くもの全て。ホストが起きていて、つながっている間 | 台帳・停止の棚・記録は、そのホストに置く。見るための端末には置かない。別の画面から閲覧・操作しても、実行の場所は移らない。画面ではなくホストを確かめる。見張りが止まったことは、見張り以外のものが知らせる形にする（12、[`stalls-and-chains.md`](stalls-and-chains.md)）。本手法のもとになった環境はこの形である |
| **C. 提供元のマシンで走る回**：提供元の機械で、予定やイベントで起動されるエージェントの回 | 手元の機械を切っていても、提供元の最小間隔と同時実行数の範囲で、予定の回は続く | 回は多くの場合、記憶の無い状態で始まり、手元のファイルや未コミットの作業ではなく、リポジトリの写しを見る。台帳と各回に要る決めは、どの回も読む場所（リポジトリか共有の保管先）に置き、成果もそこから拾う（11、[`self-contained-delegation.md`](self-contained-delegation.md)）。見張りと定例点検の間隔は提供元の最小間隔から、停滞の閾値はその間隔から導く（13、[`stalls-and-chains.md`](stalls-and-chains.md)）。資源の上限は提供元のものであり、ゲートの数値はそこから取る（[`reference/gate-minimum.md`](../gate-minimum.md)）。ホストの混雑制御には、ここで守る対象が無い |

どの実行の場所でも：
- 1本の工程の連なりが、実行の場所をまたぐことがある（例：手元で計画し、クラウドで実行する）。またぎは工程の受け渡しであり、担い手・開始の期限・拾いを要する（11：[`self-contained-delegation.md`](self-contained-delegation.md)、12：[`stalls-and-chains.md`](stalls-and-chains.md)）。
- 基盤によっては、委嘱した先（サブエージェントや別のセッションで起こした職員）が、本スキルも責任者の常駐指示も持たずに始まる。引き継がれることを当てにしない。職員に要る決めは、指示の本文に入れる（24、[`self-contained-delegation.md`](self-contained-delegation.md)）。
- 実行の場所の都合で、決めが前提とする頻度で回せない要素は、その要素の登録に不足として記録し、定例点検でもそう述べる。回せない場所で、見張りが動いていると報告しない。

**主系統そのものが止まった時**：主系統が無人で稼働する構成（例：B）では、窓口と見張りを動かしている系統が止まると、その中の何も責任者へ知らせられない。最初の一報は、別の系統で動く見張りに担わせる。主系統の無応答が決めた時間を超えたら発報し、主系統に依存しない経路で責任者へ伝える形である。これは停止の最中にその場で作るのではなく、恒常の経路として置いておく。次の停止が最初の実地の試験であり、それまでは「未検証」と書く。

復旧した後は、見た目が平常だという印象で通常へ戻さない。停止中に影響を受けえた仕事（予定されていた実行、途中だった届け、鳴るはずだった見張り）を全件列挙し、1件ずつ実物で確かめる。取りこぼしが無いと分かってから通常へ戻す。原因は確定した範囲だけを記録する。説明が食い違う時は、どれか1つを選ばず、食い違っていると書く。

### Scaling down ／ 小規模での軽量形

With only a few members, the containers can be lighter. The rules stay the same.
- Roles may be combined, except that drafting and verification stay apart. With two members, or with a single model family, keep the drafter and the verifier in separate sessions; the principal may act as the verifier or as the independent approver (item 1, [`role-and-boundary.md`](role-and-boundary.md); item 2, [`verification-and-reporting.md`](verification-and-reporting.md); item 20, [`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md)).
- The routine check may be folded into the meeting. Run the pace, stall, and carry-over review as the meeting's first agenda item instead of as a separate cycle. Carry-overs from routine checks (item 6, [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)) then fall under the meeting's own deferral rule (item 5, [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)).
- Where the records cannot be read by machine, compile the failure list (under item 9, [`failure-collection-and-review.md`](failure-collection-and-review.md)) by hand at the start of each meeting, from the same records. Keep resolved failures on it.
- The ledgers and registers (decisions, carry-overs, mistakes, channels, stop shelf, waiting queue, chains, cost, assets, rewrite candidates, closure index) may live in a single file, with a `type` column on each record. A worked single-file example with status values per type: [`reference/single-file-ledger.md`](../single-file-ledger.md).
- Supervision channels may be merged, provided that each report still names the line of work it belongs to.
- Where nothing runs unattended, replace automated watchers with a fixed checklist run at the start of every working session and every meeting: stalled handoffs (item 12, [`stalls-and-chains.md`](stalls-and-chains.md)), the stop shelf (item 14, [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)), and pickups still waiting (item 11, [`self-contained-delegation.md`](self-contained-delegation.md)). On a machine that sleeps, the same checklist also catches up on everything whose time passed during the gap. Work the requester wants at a set frequency still needs a scheduler that runs while you are away (item 13, [`stalls-and-chains.md`](stalls-and-chains.md)).
- **Two things are never dropped, at any scale:** pairing every delegation with a pickup and a landing check (item 11, [`self-contained-delegation.md`](self-contained-delegation.md)), and checking results against primary material before reporting (item 21, [`verification-and-reporting.md`](verification-and-reporting.md)).

職員が少ない組織では、入れ物を軽くしてよい。決めそのものは変えない。
- 役割は束ねてよいが、起案と検証は分けたままにする。職員が2つだけ、または1つの系統しか使えない時は、起案者と検証者を別のセッションに分ける。責任者が検証者や独立の承認者を担ってもよい（1：[`role-and-boundary.md`](role-and-boundary.md)、2：[`verification-and-reporting.md`](verification-and-reporting.md)、20：[`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md)）。
- 定例点検は会議へ統合してよい。ペース・停滞・持ち越しの点検を、別の周期にせず会議の最初の議題として行う。その場合、定例点検からの持ち越し（6、[`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)）は、会議の持ち越しの決め（5、[`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)）に一本化される。
- 記録を機械で読めない環境では、失敗の一覧（9 の下、[`failure-collection-and-review.md`](failure-collection-and-review.md)）を、毎回の会議の冒頭に同じ記録から手で作る。解消済みの失敗も外さない。
- 台帳と記録の類（決定・持ち越し・指摘ミス・監督の場・停止の棚・待ち列・チェーン・コスト・資産・書き換え候補・閉じ印の索引）は1ファイルに寄せてよい。各記録に種別の欄を持たせる。種別ごとの状態の値つきの記入例は [`reference/single-file-ledger.md`](../single-file-ledger.md)。
- 監督の場はまとめてよい。ただし、各報告にどの業務系統の件かを必ず書く。
- 無人で動く仕組みが無い環境では、自動の見張りの代わりに、毎回の作業の開始時と会議の冒頭に、決まった点検表を回す。点検するのは、停滞した受け渡し（12、[`stalls-and-chains.md`](stalls-and-chains.md)）、停止の棚（14、[`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)）、拾われていない委嘱（11、[`self-contained-delegation.md`](self-contained-delegation.md)）である。休止する機械では、同じ点検表で、休止の間に時刻が来たものも全て追いつかせる。依頼者が頻度を指定した仕事には、それでも留守の間に動くスケジューラが要る（13、[`stalls-and-chains.md`](stalls-and-chains.md)）。
- **どの規模でも落とせない核は2つある。** 委嘱には完了の拾いと着地の確認を対に置くこと（11、[`self-contained-delegation.md`](self-contained-delegation.md)）と、成果を報告の前に一次資料と照合すること（21、[`verification-and-reporting.md`](verification-and-reporting.md)）である。

### Adoption order (if adopting multiple units over time) ／ 段階導入の順序（複数単位を順に採る場合）

You can always pick a single how-to unit on demand. If you later choose to adopt multiple units progressively, this order minimizes friction:
1. **Roles and the principal boundary (items 1–4):** [`role-and-boundary.md`](role-and-boundary.md), [`verification-and-reporting.md`](verification-and-reporting.md) — Write down roles, supervision channels, and what goes to the principal.
2. **Delegation pickup and the decision ledger (items 11, 25):** [`self-contained-delegation.md`](self-contained-delegation.md), [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md) — From the first day, nothing is dispatched without a pickup and nothing is decided without a ledger line.
3. **The meeting with a closing gate (items 5–10):** [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md), [`failure-collection-and-review.md`](failure-collection-and-review.md) — Start a recurring meeting (daily, or once per work cycle) whose completion condition is applied-and-confirmed. From its first session, give it the standing list of every failure since the last meeting (under item 9).
4. **Stall watchers, priority tiers, and the stop shelf (items 12–16):** [`stalls-and-chains.md`](stalls-and-chains.md), [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md), [`priority-and-gate-contract.md`](priority-and-gate-contract.md) — Add stall watchers once chains exist, and priority tiers once several lines compete for capacity. Test each watcher on a stalled state and a progressing state before trusting it.
5. **The instruction template and verification (items 21–24):** [`verification-and-reporting.md`](verification-and-reporting.md), [`machinery-regression.md`](machinery-regression.md), [`self-contained-delegation.md`](self-contained-delegation.md) — Make the template a gate, not a recommendation.
6. **Cost and asset ledgers, and usage management (items 26–29):** [`cost-and-asset-tracking.md`](cost-and-asset-tracking.md), [`usage-pacing-and-limits.md`](usage-pacing-and-limits.md) — Add the ledgers once there is enough activity for measurement to beat impression, and set pace and limit-recovery rules to match your billing model.
7. **Memory maintenance (items 17–20):** [`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md) — Apply it when resident knowledge starts to crowd out working context, and never compress without the quiz and a rollback path.

必要な1単位だけ都度選ぶこともできるが、複数単位を段階的に導入する場合は次の順が最も摩擦が少ない。
1. **役割と責任者への区分（1〜4：[`role-and-boundary.md`](role-and-boundary.md)・[`verification-and-reporting.md`](verification-and-reporting.md)）**：役割・監督の場・責任者へ回すものを文書にする。
2. **委嘱の拾いと決定台帳（11：[`self-contained-delegation.md`](self-contained-delegation.md)、25：[`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)）**：初日から、拾いの無い投入をせず、台帳の行の無い決定をしない。
3. **閉会ゲートつきの会議（5〜10：[`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)・[`failure-collection-and-review.md`](failure-collection-and-review.md)）**：完了条件を「適用して確かめた」とする定期の会議（毎日、または作業の周期ごと）を始める。初回から、前回以降の失敗の全件の一覧（9 の下）を恒常の議題として置く。
4. **停滞の見張り・優先順位の区分・停止の棚（12〜16：[`stalls-and-chains.md`](stalls-and-chains.md)・[`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)・[`priority-and-gate-contract.md`](priority-and-gate-contract.md)）**：チェーンができたら停滞の見張りを置き、複数の系統が資源を取り合うようになったら優先順位の区分を入れる。見張りは、止めた状態と進んでいる状態で試してから信じる。
5. **指示の雛形と検証（21〜24：[`verification-and-reporting.md`](verification-and-reporting.md)・[`machinery-regression.md`](machinery-regression.md)・[`self-contained-delegation.md`](self-contained-delegation.md)）**：雛形は推奨ではなく関門にする。
6. **コスト・資産の台帳と使用量の管理（26〜29：[`cost-and-asset-tracking.md`](cost-and-asset-tracking.md)・[`usage-pacing-and-limits.md`](usage-pacing-and-limits.md)）**：実測が印象に勝つだけの稼働量が出たら台帳を置き、課金形態に合わせてペースと上限からの再開の段取りを決める。
7. **記憶の維持（17〜20：[`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md)）**：常駐知識が作業の文脈を圧迫し始めたら適用する。クイズと巻き戻しの経路なしに圧縮しない。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Evidence status:** *No standalone `From practice` incident is recorded specifically for this adaptation unit (it is a design-level guide translating the method's rules across execution environments and team sizes).* Its individual failure mechanisms are backed by the `From practice` evidence in the corresponding operational units (for example, missed cadence on manual turns in item 13, and one member's measured organizational-time share in item 26).

- **裏付けの扱い**：*本単位には引用できる単独の実例記録は無い（実行環境と組織規模に合わせて手法を読み替える設計指針である）。* 個々の失敗メカニズムは該当する運用単位の実例・実測（例：項目13の手番任せの欠落、項目26における1職員への投入経過時間中の運用手間実測）に裏付けられている。

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Lightweight single-file ledger: [`reference/single-file-ledger.md`](../single-file-ledger.md)
- Chain registration (`profile: A | B | C` field): [`reference/chain-registration.md`](../chain-registration.md)
- Gate minimum requirements & number setting: [`reference/gate-minimum.md`](../gate-minimum.md)
