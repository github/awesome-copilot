# Priority Tiers and Minimal Gate Contract ／ 優先順位の区分とゲートの最小契約

> **Standalone how-to unit (`drdaip-ai-leadership`, item 15)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime; works with any queue, rate limiter, concurrency gate, or human dispatch judgment. (Terms: *principal* = human owner, *member* = AI staff; full glossary in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 15）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わず、キュー・レート制御・ゲート・人の投入判断のいずれとも組み合わせて使える（用語：責任者＝仕事の持ち主である人間、職員＝役割を持つAI。全用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Background work overtakes urgent requests:** When concurrency, rate limits, or compute are scarce — especially right after a hold clears — background production grabs slots ahead of the human's on-the-spot requests or deadline-bound deliverables.
- **Misassigned tiers & unguarded rules:** Priority is assigned by recency or deadline proximity instead of work nature, or a rule letting high-priority work through gets silently wiped out by a later gate change.

- **裏の継続生産が緊急依頼を追い越す**：同時実行数・レート上限・計算資源を取り合う場面（特に解禁直後）で、裏の継続生産が責任者の随時依頼や期限付き納品物を追い越して枠を奪う。
- **区分の誤割り当てと決めの消滅**：仕事の性質ではなく新しさや締めの近さで区分を付けたり、後の変更で上位区分を通す決めが消滅したりする。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Label active work by work nature into three tiers (Tier 1: human on-the-spot requests, Tier 2: deadline deliverables, Tier 3: background jobs), and hold back Tier 3 whenever Tier 1 is waiting.
2. **How to check it worked:** Check the actual start order during the next busy period to confirm background jobs did not jump ahead of an urgent human request.
3. **Skip for now:** Full G1–G10 gate contracts, pre-registered governance exceptions, and automated gate regression suites can wait until you run a concurrency gate.

1. **今日入れる1手**：現在の仕事を性質で3区分（第1＝責任者の随時依頼、第2＝期限付き納品物、第3＝裏の継続生産）に分け、第1区分が待つ間は第3区分を始めない規則だけを入れる。
2. **確かめる印**：次に枠が詰まった時の開始順の記録で、裏の継続生産が責任者の随時依頼を追い越していないことを確かめる。
3. **今日まだ要らないもの**：G1〜G10 のゲート最小契約の全面実装、事前登録の統治系例外、ゲート回帰試験一式は同時実行ゲートを入れてからでよい。

---

## Solution ／ 解決（どうするか）

When work competes for limited concurrency, rate limits, or compute, apply these rules together with whatever gate or queue your environment uses; in a small setup, the gate can simply be the judgment made at dispatch. The minimum contract assumed of any gate (G1–G10, plus how to set environment-relative numbers) is in [`reference/gate-minimum.md`](../gate-minimum.md).

同時実行数・レート上限・計算資源を仕事が取り合う場面では、利用環境のゲートやキューと組み合わせて本単位を当てる。小規模な環境では、投入の時の判断そのものがゲートでよい。本単位がゲートに求める最小限（G1〜G10 と環境相対の数値の決め方）は [`reference/gate-minimum.md`](../gate-minimum.md) にある。

### 15. Priority tiers ／ 優先順位の区分

**Principle.** Work is sorted into priority tiers.
- **Tier 1:** Work the principal requested on the spot.
- **Tier 2:** Deliverables with a deadline.
- **Tier 3:** Background production and heavy periodic processing.

A lower tier does not start while a higher tier has work waiting. Two kinds of work sit outside the tiers:
- **Core work** (work whose stopping would stop everything) stays outside the queue altogether.
- **Registered governance work** (meetings, incident response) goes ahead of the tiers and is held back only under the most severe capacity shortage.

**In practice.**
- Assign a tier by the nature of the work, not by how recent the request is or how close the deadline is. A misassigned tier repeats the same mistake at every release; background production placed in Tier 1 overtakes the principal's requests every time.
- After release, combine the tiers with whatever concurrency cap or rate limit your environment enforces, and re-evaluate priority each time a slot opens.
- Governance work (meetings, incident response) is not pushed back for congestion except under the most severe capacity shortage. Which work counts as governance is registered in advance, not claimed at the moment of dispatch.
- Review the log of actual start order to catch places where the tiers and reality disagree.

**原則**：仕事を優先順位の区分に分ける。
- **第1区分**：責任者がその場で依頼した仕事
- **第2区分**：期限のある納品物
- **第3区分**：裏で回る継続生産と重い定期処理

上位の区分に待ちがある間、下位は始めない。区分の外に置く仕事が2種類ある。
- **核の仕事**（止めると全体が止まる仕事）は、列そのものの外に置く。
- **事前に登録した統治系の仕事**（会議・事故対応）は区分より先に通し、最も深刻な逼迫の時だけ後ろへ回す。

**運用**：
- 区分は依頼の新しさや締めの近さではなく、仕事の性質で割り当てる。割り当てを誤ると、解禁のたびに同じ取り違えを繰り返す。継続生産を第1区分に入れれば、責任者の依頼を追い越し続ける。
- 解禁の後は、利用環境の同時実行上限やレート制限と組み合わせ、空きが出るたびに優先順位を再評価する。
- 統治系の仕事（会議・事故対応）は、最も深刻な逼迫の時を除いて、混雑を理由に後ろへ回さない。どの仕事を統治系とするかは事前に登録し、投入の時点の自己申告では決めない。
- 実際の開始順の記録を点検し、区分と実態のずれを拾う。

> **Note when pairing with `congestion-control` ／ 姉妹スキル `congestion-control` 併用時の注記**：`congestion-control`'s reference implementation defaults to non-core cap `0` at level 2 (refusing Tier 1 as well, while letting pre-listed core, pre-registered governance, and `remote` work — delegations whose compute runs off-host, holding only a local connection — pass under their respective rules). Decide explicitly whether your gate keeps that default or grants Tier 1 an exception at high congestion, and protect that exact rule with regression cases (see G10 in [`reference/gate-minimum.md`](../gate-minimum.md) and [`machinery-regression.md`](machinery-regression.md)). ／ 姉妹スキル `congestion-control` の参照実装の既定では、level 2 の非核上限は 0（第1区分も拒否。核リスト・事前登録統治系・`remote`〔計算が別ホスト・外部で走りローカル側は接続1本だけの委嘱〕のみそれぞれの規則で別扱い）である。自環境で既定どおり全非核停止とするか、第1区分の例外を置くかを明示的に決め、その決めを回帰ケース（[`reference/gate-minimum.md`](../gate-minimum.md) G10・[`machinery-regression.md`](machinery-regression.md)）で守ること。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 15 — From practice (a Tier 1 rule silently stopped applying after a gate change):** A rule letting Tier 1 through had been written only for the hold state. A later change folded that state into the cap of the second-highest congestion level, which allowed no non-core work at all, so the rule stopped applying without anyone deciding to drop it. On one day, the principal's on-the-spot requests were refused 20 times at that level and allowed none, and no one had expected it. Refusing all non-core work at that level is a sound policy in itself: it is the default of the sister skill `congestion-control` (non-core cap `0` at level 2, Tier 1 included). The failure was not the refusal but that the policy changed with no decision behind it. The lesson: write down how Tier 1 is treated at each level and under each hold, either refused (the sister skill's default) or passed by an explicit exception, and keep the chosen policy as a regression case in every state it covers (G10 in [`reference/gate-minimum.md`](../gate-minimum.md)).

- **項目15・実例（ゲートの変更で、第1区分についての決めが黙って効かなくなった例）**：第1区分を通す決めは、保持中の場面のためにだけ書かれていた。後の変更で、その場面が混雑の2番目に高い段階の上限に吸収された。その段階の上限は非核を一切通さないため、誰も外すと決めないまま、決めが効かなくなった。ある日、責任者がその場で依頼した仕事はこの段階で20回拒否されて1回も通らず、誰もそれを予期していなかった。この段階で非核を全て拒否すること自体は成り立つ方針であり、姉妹スキル `congestion-control` の既定（level 2 の非核上限 `0`、第1区分も拒否）でもある。失敗は拒否そのものではなく、決定の無いまま方針が変わったことにある。教訓：各段階と各保持の状態で第1区分をどう扱うか（拒否＝姉妹スキルの既定、または明示した例外で通す）を書き残し、選んだ方針を、効くべき全ての状態で回帰のケースにする（[`reference/gate-minimum.md`](../gate-minimum.md) の G10）。

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Minimum gate contract (G1–G10) & number setting: [`reference/gate-minimum.md`](../gate-minimum.md)
- Separating waiting queue from stop shelf: [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)
- Protecting gate rules with regression tests: [`machinery-regression.md`](machinery-regression.md)
