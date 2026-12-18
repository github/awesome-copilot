# Protecting Operating Machinery with Regression Tests ／ 運用の仕組みの変更を回帰で守る

> **Standalone how-to unit (`drdaip-ai-leadership`, item 23)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime. (Core terms such as *principal*, *member*, *gate*, and *meeting* are defined in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 23）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わない（責任者・職員・ゲート・会議等の基本用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Silent regressions when editing scripts or adding routes:** Changing a gate, watcher, checker, or decision script quietly breaks an older rule, or a new task route that happened to work once becomes a precedent that drifts away from standing safety principles.
- **Test pass mistaken for field effectiveness:** Countermeasures pass tests and get reported "complete," then fail to stop the very first real-world incident because live failure conditions differed from the test assumptions.

- **スクリプト変更や新経路での退行と原則逸脱**：ゲート・見張り・検査器・判定スクリプトを変えたら過去の決めが壊れる、あるいは一度動いた新しい経路が前例となって常設の原則から気付かれないままずれていく。
- **試験の通過を実地での完了と誤認**：試験に通った対策を「完了」と報告したが、最初の実地の回では想定外の発生源から障害が起きて止まらなかった。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Before editing any gate, checker, watcher, or dispatch script today, write down one concrete input/expected-output test case for the rule you must not break, and mark the shipped change `unverified` until its first live run.
2. **How to check it worked:** Run that case before and after the edit to verify no regression, then clear `unverified` only after observing the first real occurrence.
3. **Skip for now:** Full standing-principle lookup tables and multi-route pre-run checkers can grow one case per decision over time.

1. **今日入れる1手**：今日ゲート・検査器・見張り・投入台本を触る前に、壊してはならない決め1つを入力と期待結果のテスト1件に書き、入れた変更は初回の実地観測まで「未検証」と記す。
2. **確かめる印**：変更前後でそのテストが通ることを確認し、実地で最初の1回が意図どおりに動いた後に初めて「未検証」を外す。
3. **今日まだ要らないもの**：常設原則の機械可読テーブル整備や新経路の事前自動照合器は、決定ごとにケースを1件ずつ足しながら育てればよい。

---

## Solution ／ 解決（どうするか）

### 23. Protect changes to the machinery with regression tests ／ 仕組みの変更は回帰で守る

**Principle.** When the operating machinery changes (a gate, a watcher, a checker, any decision script), first confirm with a regression suite, in which every decided behavior is registered as a case, that existing behavior still holds. Only then put the change in.

**In practice.**
- Every decision that changes the machinery adds at least one case, so the suite grows with the decision record.
- When an existing case's expected value changes, record in a comment which decision changed it and when.
- Failures that already existed before the change are isolated by swapping in the pre-change copy and recorded separately, so they are not blamed on the new change.
- After a change lands, it stays "unverified" until its first real-world occurrence has been observed to behave as intended. A passing suite does not prove the change works in the field. Such a change can still pass the meeting's closing gate as `applied` (item 8, [`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)); it stays open on the decision ledger (or your change-tracking record if you do not keep a decision ledger) until the observation is recorded.
- Treat a new kind of task or a new route as a change to the machinery. Before its first run, check it against the standing principles, kept as a table a checker can read (which routes are allowed for which domains, which operations stay with the principal, which members may act on which objects), and do not start it if the check fails. A route that has worked once tends to become a precedent and drift from the principles unnoticed; the check runs on the route itself, not on its past success.
- When defining a warning condition, test at definition time that it stays silent in the normal state, using real examples of normal operation (a negative test), as well as that it fires on the case it is meant for. A warning whose premise is not checked against the normal state ends up lit all the time, and people learn to ignore it. Register the negative case in the regression suite together with the positive one. This is the same test asked of stall watchers in [`stalls-and-chains.md`](stalls-and-chains.md), applied to every warning condition.

**原則**：運用の仕組み（ゲート・見張り・検査器などの判定スクリプト）を変える時は、決定済みの振る舞いをケースとして登録した回帰の網で、従来の動作が壊れていないことを確かめてから入れる。

**運用**：
- 仕組みを変える決定には、少なくとも1件のケースを足す。網は決定の記録と一緒に育つ。
- 既存のケースの期待値を変える時は、どの決定でいつ変えたかを注記に残す。
- 変更の前から存在した失敗は、変更前の控えとの差し替えで切り分け、別に記録する。新しい変更のせいにしない。
- 入れた後、最初の実地の回で意図どおりに動いたことを観測するまでは「未検証」と書く。網の通過は実地で効くことの証明ではない。その変更は適用済み（`applied`）として会議の閉会ゲートを通れるが（8、[`meetings-and-closing-gate.md`](meetings-and-closing-gate.md)）、観測を記録するまで決定台帳（決定台帳を持たない環境では変更の追跡記録）で未完了のまま追う。
- 新しいタスクの形や新しい経路は、仕組みの変更として扱う。初回の実行の前に、検査器が読める表にした常設の原則（どの領域にどの経路を許すか、どの操作を責任者に残すか、どの職員がどの対象に触れてよいか）と照合し、通らなければ起動しない。一度うまくいった経路は前例となり、原則から気付かれないままずれていきやすい。照合は経路そのものに当て、過去の成功には当てない。
- 警告の条件を定める時は、狙った場面で鳴ることに加えて、平常の状態では鳴らないことを、平常の実例で、定める段階で確かめる（負のテスト）。前提を平常の状態に当てていない警告は、常に点いたままになり、やがて無視される。負のケースは、正のケースと一緒に回帰の網へ登録する。これは、[`stalls-and-chains.md`](stalls-and-chains.md) で停滞の見張りに求めている試験を、全ての警告条件に広げたものである。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 23 — From practice (four tested countermeasures missed the real afternoon episode):** Four countermeasures against host congestion were implemented, tested, and reported complete one morning. The first real episode that afternoon was not stopped. All four held back new work, but the load came from work already running and from memory growth in a long-lived process. Such changes are now recorded as "unverified" until their first real occurrence behaves as intended.

- **項目23・実例（試験通過後に「完了」とした対策4件が午後の実地で効かなかった例）**：基盤の逼迫への対策4件を、ある朝に実装・試験し、完了と報告した。その日の午後、最初の実地の回は止まらなかった。4件とも新しい仕事を止める対策だったが、負荷は既に走っている仕事と、常駐プロセスのメモリの膨張から来ていた。以後、このような変更は、最初の実地の回で意図どおりに動くまで「未検証」と記録する。

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Tracking `applied` vs `verified` in the decision ledger: [`reference/decision-ledger.md`](../decision-ledger.md)
- Gate regression requirement (G10): [`reference/gate-minimum.md`](../gate-minimum.md)
