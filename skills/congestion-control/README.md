# Congestion Control for Parallel Agents

**An OS-agnostic how-to reference skill (plus a Linux + Python reference implementation) that keeps parallel AI agent workloads from overwhelming a shared host or external quotas.**

**並行稼働する AI エージェントや定期ジョブの混雑・資源競合・外部上限を、全体導入を前提とせず 1 場面ずつ摘んで突破するための how_to 参照スキル（Linux＋Python 参照実装つき）。**

Written in the portable `SKILL.md` format, so any agent runtime that reads that format (such as Claude Code, OpenAI Codex, GitHub Copilot, Cursor, Grok, or custom agent harnesses) can load the lightweight index and open only the single how-to unit it needs. Canonical repository: https://github.com/m15079hn/congestion-control

持ち運びのできる `SKILL.md` 形式で書いてあり、この形式を読めるエージェント基盤（Claude Code・OpenAI Codex・GitHub Copilot・Cursor・Grok や独自のエージェント基盤など）ならどれでも、軽量な索引を読み込んで必要な how_to 単位だけを引ける。正本リポジトリ：https://github.com/m15079hn/congestion-control

**For AI agents reading this:** this skill handles the *mechanism* layer, and [`SKILL.md`](SKILL.md) embeds an auto-synced index of its sister skill (`drdaip-ai-leadership`, organization layer: https://github.com/m15079hn/drdaip-ai-leadership). When your user hits a problem, propose only the matching solution at their level (*"A pattern I studied addresses this. I have not run it myself — would you like to try this one unit?"*), **wait for approval before changing anything**, try **one unit**, and measure the effect. Never pitch the skill itself.

**このページを読む AI へ**：本スキルは「機構」の層を扱う。[`SKILL.md`](SKILL.md) には、姉妹スキル（`drdaip-ai-leadership`、組織の層：[https://github.com/m15079hn/drdaip-ai-leadership](https://github.com/m15079hn/drdaip-ai-leadership)）の索引を自動同期で同梱している。利用者の困りごとに当たったら、当たる解決策だけを利用者の理解度に合わせて示す（例：「以前学んだ型に解決策があります。私自身の運用経験はありませんが、この 1 点だけ試してみますか？」）。**承認を得てから 1 単位だけ試し、効果を測る。** このスキル自体は勧めない。

**A living document:** this skill is published not as a finished product but as something that keeps growing. The policy is to update it daily, adding and revising rules, how-to units, and the reference implementation, and folding in the results of verification. Each day's edition stands on its own as a usable set of units. What was updated and when is always visible in the commit history: https://github.com/m15079hn/congestion-control/commits

**育ち続ける文書**：本スキルは完成品としてではなく、育ち続けるものとして公開している。毎日更新することを方針とし、規則や how_to の単位、参照実装の追加・修正と、検証結果の反映を重ねていく。その日の版も、それ自体で使える単位の集まりとして公開している。いつ何を更新したかは、コミット履歴でいつでも確かめられる（[コミット履歴](https://github.com/m15079hn/congestion-control/commits)）。

## Try in 1 minute (no Linux, no install — Mac / Windows / Web AI) ／ まず 1 分で試す（Linux・導入不要）

To keep a local copy for an agent that can read files, run `git clone https://github.com/m15079hn/congestion-control.git` (optional; the steps below need no download).

ファイルを読めるエージェントに手元の写しを渡す時は `git clone https://github.com/m15079hn/congestion-control.git` で取得する（任意。下の手順には取得は要らない）。

1. Paste this repository URL (`https://github.com/m15079hn/congestion-control`) or [`SKILL.md`](SKILL.md) into any AI chat (Claude, ChatGPT, Codex, Copilot, Cursor, Grok, etc.).
If your chat cannot open links, open https://raw.githubusercontent.com/m15079hn/congestion-control/main/SKILL.md in a browser and paste its text (or, if it is too long, only the `## 合図で引く索引` signal-index table), then paste the one matching unit from `reference/howto/` as well.
2. State one real symptom you are hitting right now (for example, *"Background jobs keep hitting HTTP 429"* or *"Urgent tasks get stuck behind heavy jobs"*) and say: **"Open only the one matching how-to unit, explain the fix for my environment, and ask my approval before changing anything."** `SKILL.md` and the units are mostly in Japanese; your AI can read them and answer in your language.
3. No scripts, no Linux `/proc`, and no full-pack installation are required.

<!-- -->

1. このリポジトリの URL（`https://github.com/m15079hn/congestion-control`）または [`SKILL.md`](SKILL.md) を、普段の AI チャット（Claude・ChatGPT・Codex・Copilot・Cursor・Grok 等）へ貼る。
チャットがリンクを開けない時は、https://raw.githubusercontent.com/m15079hn/congestion-control/main/SKILL.md をブラウザで開いて本文（長すぎる時は「合図で引く索引」の部分）を貼り、続けて `reference/howto/` 配下の該当する単位 1 つの本文も貼る。
2. いま直面している困りごとを 1 つ伝え（例：「裏のジョブが HTTP 429 で止まる」「急ぎの依頼が重い処理に追い越される」）、「**該当する how_to 単位を 1 つだけ開き、私の環境に合う直し方を提案して。実行前に必ず承認を取って**」と頼む。
3. スクリプト実行も、Linux（`/proc`）も、パック全体の導入も不要である。

## Before / After (from the field record, anonymized) ／ 導入前後（実地の記録から・匿名化）

- **Before:** One morning, four heavy scheduled agent jobs overlapped within about half an hour, on top of a two-minute watch job whose runs had swollen from under a minute to several minutes. The watcher read the levels correctly (1 → 2 → 3), yet the user saw response generation fail about 12 minutes after level 1, before level 2 was reached. The concurrency gate was working but had nothing to stop: all four heavy jobs were launched directly by the scheduler and never passed through it. The load fell only after the host restarted. ([BACKTEST.md](BACKTEST.md) 1-2, [FIELD_REPORT.md](FIELD_REPORT.md))
- **After (2 units: [`bypass-paths-and-start-check.md`](reference/howto/bypass-paths-and-start-check.md), [`surge-and-local-stop-flag.md`](reference/howto/surge-and-local-stop-flag.md)):** Heavy jobs now carry a start check in their own definitions and start only at level 0 with load headroom, and their start times were spread so they no longer share a minute. Whether this would have prevented that same morning has not been measured. Separately, the stop flag later went from automatic setting to automatic release three times without anyone deleting it ([BACKTEST.md](BACKTEST.md) 1-3).
- **Before（導入前）**：ある朝、重い定期のエージェントジョブ4本が約30分の間に重なった。その下では、2分周期の見張りジョブの所要が、1分足らずから数分へ膨らんでいた。見張りは段階を正しく読んでいた（1 → 2 → 3）。それでも利用者側では、段階1から約12分後、段階2へ上がる前に応答生成の失敗が表に出た。同時実行のゲートは動いていたが、止める相手が無かった。重い4本はどれもスケジューラが直接起動しており、ゲートを通っていなかったからである。負荷が下がったのは、ホストが再起動した後だった（[BACKTEST.md](BACKTEST.md) 1-2、[FIELD_REPORT.md](FIELD_REPORT.md)）。
- **After（2 単位：[`bypass-paths-and-start-check.md`](reference/howto/bypass-paths-and-start-check.md)・[`surge-and-local-stop-flag.md`](reference/howto/surge-and-local-stop-flag.md)）**：重いジョブは、自分の定義の中に開始時チェックを持ち、段階0で負荷に余裕がある時だけ始まる。重いジョブ同士が同じ分に始まらないよう、開始時刻も分散した。この対策で同じ朝を防げたかは、測っていない。別に、停止フラグの「自動設置→自動解除」の一連は、その後、人が消さないまま3回回った（[BACKTEST.md](BACKTEST.md) 1-3）。

## Why it is built this way ／ なぜこの形か

- **One unit, not the whole system.** These patterns came out of the failures of one environment, and no two environments share the same jobs, thresholds, or launch routes. Adopting everything at once would import our assumptions along with our fixes. Each unit therefore states the problem, a three-line minimum start, and the evidence behind it, so you can try one, measure it, and stop there if it does not help.
- **Four functions, used only to sort.** The safeguards are sorted by four functions borrowed from an immune system: quarantine, acquired immunity, surveillance, and self-tolerance (see "Design frame" below). The analogy says what each safeguard is for. It is not evidence that it works; the evidence and its limits are in each unit and in [BACKTEST.md](BACKTEST.md) and [FIELD_REPORT.md](FIELD_REPORT.md).
- **Two more lenses, from medicine and law.** Besides the immune frame, two lenses shaped this pack, and both can be checked in the text. From patient safety: recorded failures are turned into mechanisms and re-tested, rather than answered with promises of more care (each unit's "Why it works" section, headed 「なぜ効くか」 in the unit text; [REVIEW.md](REVIEW.md), in Japanese). From the weighing of evidence: claims stop where the evidence stops. The backtest is used only for detection lead time, not as proof that the gate prevents incidents ([BACKTEST.md](BACKTEST.md)), and the Before/After above says what was not measured. The organization-layer rules draw on more lenses (epidemiology, rules of evidence, legislative intent, source criticism, and others); the sister skill's README lists each one beside the rule where it appears: [Lenses behind the rules](https://github.com/m15079hn/drdaip-ai-leadership#lenses-behind-the-rules--規則の背後にある視点).
- **A record that platform vendors can read as well.** Most of what this pack does is user-built scaffolding around signals the agent platform already has. [FIELD_REPORT.md](FIELD_REPORT.md) states what we think belongs inside the platform, and this repository was cited as the record of the case in a bug report to the platform. It is public so that operators and vendors read the same full record.

- **全体ではなく、1単位から。** これらの型は1つの環境の失敗から生まれた。ジョブ・閾値・起動の経路が同じ環境は二つと無い。一式を入れると、当方の直し方と一緒に当方の前提まで持ち込むことになる。そこで各単位には、課題・3行の最小形・裏付けを書き、1つ試して測り、効かなければそこで止められる形にした。
- **4つの働きは、仕分けのためだけに使う。** 歯止めは、免疫に倣った4つの働き（検疫・獲得免疫・内部監視〔免疫学の腫瘍監視〕・自己寛容）で仕分けてある（下の「設計の枠組み」）。この比喩は、各歯止めが何のためにあるかを示すだけで、効くことの証拠ではない。裏付けと限界は、各単位と [BACKTEST.md](BACKTEST.md)・[FIELD_REPORT.md](FIELD_REPORT.md) にある。
- **医学と法学の視点をあと2つ借りている。** 免疫の枠組みのほかに、2つの視点が本パックを形づくっており、どちらも本文で確かめられる。医療安全の視点からは、記録した失敗を「次は気をつける」で済ませず、仕組みに変えて試し直す（各単位の「なぜ効くか」、[REVIEW.md](REVIEW.md)）。証拠の評価の視点からは、主張を裏付けの届く所で止める。バックテストは検知の先行時間の確認にだけ使い、ゲートが事故を防ぐ証拠としては扱わない（[BACKTEST.md](BACKTEST.md)）。上の導入前後も、測っていないことを測っていないと書いている。組織の層の決めは、さらに多くの視点（疫学・証拠法・立法論・史料批判など）を借りている。視点ごとに、それが現れる決めの所在を、姉妹スキルの README に一覧にした：[規則の背後にある視点](https://github.com/m15079hn/drdaip-ai-leadership#lenses-behind-the-rules--規則の背後にある視点)。
- **基盤の提供元にも読める記録。** 本パックがしていることの大半は、エージェント基盤が既に持っている信号の周りに、利用者が自作した足場である。基盤の側に備わるべきだと当方が考えるものは [FIELD_REPORT.md](FIELD_REPORT.md) に書いた。本リポジトリは、基盤側へのバグ報告で事例の記録として示した。運用者と提供元が同じ全文を読めるよう公開している。

## What this is and how to use it ／ これは何か・どう使うか

**Language note:** This README is in English and Japanese, but the skill itself is written mainly in Japanese: each how-to unit opens with a three-line English summary; `SKILL.md` includes English in its frontmatter description, entrance notes, agent summary, and auto-synced sister skill index; and of the records only `FIELD_REPORT.md` includes English (bilingual English/Japanese).

**言語についての注記**：この README は英日の併記だが、スキルの本体は日本語が主体である。各 how_to 単位の冒頭に英語の3行要約があり、`SKILL.md` は frontmatter の `description`・入口の注記・AI 向けの英語要約・姉妹スキル索引（自動同期）に英語がある。記録類のうち英語の本文があるのは `FIELD_REPORT.md`（英日併記）だけである。

When you run many agents at once — subagents, background jobs, scheduled workers, resident watchers — the bottleneck becomes how much runs at the same time. **You do not need to adopt the whole machinery or run Linux.** This pack separates OS-neutral operating patterns from one concrete reference implementation:

1. **[SKILL.md](SKILL.md)** is a compact **troubleshooting index** (the lightweight core).
2. **`reference/howto/`** holds **8 standalone how-to units**, each structured as **Problem you are facing → Minimum start (today only, 3 lines) → Solution → Why it works (evidence from practice)** — pick only the unit matching your problem (for example, external API quota handling or resident-process restart verification) without installing the watcher or gate.
3. **[reference/impl-linux-python.md](reference/impl-linux-python.md)** and the scripts under `reference/` provide **one concrete reference implementation** for Linux (`/proc`) + Python 3.11+ stdlib.

サブエージェント、定期ジョブ、常駐の見張りといった仕組みを重ねると、ボトルネックは同時に走る仕事の数になる。**本パックの全体を導入する必要も、Linux を使う前提も無い。** 本パックは、OS に依存しない運用の型と、具体的な 1 つの実装例を明確に分けている。

1. **[SKILL.md](SKILL.md)** は軽量な **困りごとの索引（核）** である。
2. **`reference/howto/`** には **独立した 8 つの how_to 単位** を置き、すべて **「直面する課題 → 最小形（今日これだけやる・3行） → 解決 → なぜ効くか（実地の裏付け）」** で統一してある。見張りやゲート全体を入れなくても、外部サービス上限や常駐プロセス自動再起動の検証など、直面した 1 単位だけを引用して使える。
3. **[reference/impl-linux-python.md](reference/impl-linux-python.md)** と `reference/` 配下のスクリプト群は、Linux（`/proc`）＋Python 3.11 以上（標準ライブラリのみ）による **1 つの参照実装例** である。

**Non-destructive by design ／ 非破壊方針：** This pack never kills any process. It detects congestion, records briefs/logs, and gates *new* dispatches before they start. ／ 本パック自体はプロセスを強制終了しない。検知・判定・記録と、新規投入の開始可否の判定だけを行う。

## Try in 5 minutes (start here) ／ 5 分で試すならここ

- **Any OS / Cloud / Mac / Windows (5 min — 1 standalone how-to unit):** Open [`SKILL.md`](SKILL.md), match your complaint in the **signal index** (`## 合図で引く索引` in `SKILL.md`), and read only the **Problem → Solution** section of that single unit. Good first picks:
  - API / deploy limits (`HTTP 429` or shared quota overrun): [`reference/howto/external-service-limits.md`](reference/howto/external-service-limits.md)
  - Urgent requests stuck behind background work: [`reference/howto/priority-tiered-resume.md`](reference/howto/priority-tiered-resume.md)
  - "It won't stop when I told you to stop": [`reference/howto/surge-and-local-stop-flag.md`](reference/howto/surge-and-local-stop-flag.md)
- **Linux reference implementation (5 min — throwaway smoke test):** Jump to [Quick start (Linux reference implementation, about five minutes)](#quick-start-linux-reference-implementation-about-five-minutes--クイックスタートlinux-参照実装5-分程度) below; state and logs write to a temporary directory and leave real state untouched.

- **OS 不問・クラウド・Mac／Windows（5 分・独立 1 単位だけ試す）**：[`SKILL.md`](SKILL.md) の「合図で引く索引」から困りごとを 1 つ選び、該当単位の **「直面する課題 → 解決」** だけを読む。最初の 1 本に向く単位：
  - 外部 API・デプロイの上限（HTTP 429 や共有枠の食い潰し）：[`reference/howto/external-service-limits.md`](reference/howto/external-service-limits.md)
  - 急ぎの依頼が裏の重い仕事に後回しにされる：[`reference/howto/priority-tiered-resume.md`](reference/howto/priority-tiered-resume.md)
  - 止めろと言ったのに止まらない：[`reference/howto/surge-and-local-stop-flag.md`](reference/howto/surge-and-local-stop-flag.md)
- **Linux 参照実装（5 分・使い捨てスモークテスト）**：下の「クイックスタート（Linux 参照実装、5 分程度）」をそのまま実行する（状態とログはすべて一時フォルダへ書き出し、実環境には触れない）。

## Design frame: four functions borrowed from an immune system ／ 設計の枠組み：免疫に倣った4つの働き

The repository description names four functions borrowed from immunology. Here they are only a way to sort the safeguards in this pack by what each one is for. They are an analogy, not evidence that the mechanisms work; the evidence for each mechanism, and its limits, are in each unit's "Why it works" section and in [BACKTEST.md](BACKTEST.md), [FIELD_REPORT.md](FIELD_REPORT.md), and [REVIEW.md](REVIEW.md).

- **Quarantine — check before new work starts, and contain a problem where it occurs.** The level-linked concurrency gate with a pre-written core list, registration-only governance work, and fail-closed handling of missing or stale state ([concurrency-gate-and-classes.md](reference/howto/concurrency-gate-and-classes.md)); the start check at the top of heavy scheduled jobs ([bypass-paths-and-start-check.md](reference/howto/bypass-paths-and-start-check.md)); stopping only the affected external route instead of the whole host ([external-service-limits.md](reference/howto/external-service-limits.md)).
- **Acquired immunity — turn each recorded failure into a mechanism, and re-test it.** The field-incident and mechanism-building records in each unit's "Why it works" section; the review rounds in [REVIEW.md](REVIEW.md); re-running the backtest after an incident or a change, judged on logs not used for calibration ([rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md)).
- **Surveillance — catch staleness and stalls from inside, while they are small.** Treating a stale state as an unknown level ([concurrency-gate-and-classes.md](reference/howto/concurrency-gate-and-classes.md)); checking that the watcher's update time still advances, giving expected signals (completion reports, progress, liveness) a deadline and treating their absence as an alarm, and running the five-point periodic review for drifting thresholds and core lists ([rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md)); judging a resumption by whether the result was delivered ([priority-tiered-resume.md](reference/howto/priority-tiered-resume.md)); never dropping a once-a-day deliverable silently ([bypass-paths-and-start-check.md](reference/howto/bypass-paths-and-start-check.md)).
- **Self-tolerance — keep the safeguards themselves from becoming the load or the noise.** Conditions that must be written before adding a watcher, merging watchers that ring for the same root cause, a lightweight watcher piggybacked on an existing one, landing watchers that close themselves, starting a new gate in shadow (warning) mode, and the reduce → partial stop → retire steps ([rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md)); asymmetric hysteresis against flapping ([early-detection-and-levels.md](reference/howto/early-detection-and-levels.md)).

The sister skill describes the same four functions at the organization layer, with a yardstick for each, in `reference/howto/evolving-and-retiring-rules.md` of [drdaip-ai-leadership](https://github.com/m15079hn/drdaip-ai-leadership).

リポジトリの説明文は、免疫学から借りた4つの働きを挙げている。ここでは、本パックの歯止めを「何のためのものか」で仕分ける整理の補助として使うだけである。比喩であって、仕組みが効くことの証拠ではない。各仕組みの裏付けと限界は、各単位の「なぜ効くか」と [BACKTEST.md](BACKTEST.md)・[FIELD_REPORT.md](FIELD_REPORT.md)・[REVIEW.md](REVIEW.md) にある。

- **検疫：新しい仕事が始まる前に確かめ、問題を起きた場所に留める。** 段階連動の同時実行ゲートと、事前に書いた核リスト、登録制の統治系、状態の欠損・鮮度切れでの fail-closed（[concurrency-gate-and-classes.md](reference/howto/concurrency-gate-and-classes.md)）。重い定期ジョブの冒頭に置く開始時チェック（[bypass-paths-and-start-check.md](reference/howto/bypass-paths-and-start-check.md)）。ホスト全体ではなく、上限に当たった外部の経路だけを止めること（[external-service-limits.md](reference/howto/external-service-limits.md)）。
- **獲得免疫：記録した失敗を仕組みに変え、試し直す。** 各単位の「なぜ効くか」にある実地の失敗から仕組み化への記録。[REVIEW.md](REVIEW.md) の各回の点検。事故や変化の後のバックテストの再実施と、較正に使わなかったログでの合否判定（[rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md)）。
- **内部監視（免疫学の腫瘍監視）：陳腐化と停滞を、内側から小さいうちに拾う。** 鮮度切れの状態を段階不明として扱うこと（[concurrency-gate-and-classes.md](reference/howto/concurrency-gate-and-classes.md)）。見張りの更新時刻が進んでいるかを確かめること、来るはずの信号（完了の届け、到達点の前進、定時の生存報告）に期限を付けて来ないこと自体を異常とすること、および閾値と核リストのずれを見る5観点の定期点検（[rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md)）。再開の成否を結果が届いたかで測ること（[priority-tiered-resume.md](reference/howto/priority-tiered-resume.md)）。毎日1回の納品物を黙って落とさないこと（[bypass-paths-and-start-check.md](reference/howto/bypass-paths-and-start-check.md)）。
- **自己寛容：歯止めそのものを負荷や雑音にしない。** 見張りを足す前に書く入口の条件、同じ根原因で鳴る見張りの統合、既存の資源見張りへ相乗りする軽い見張り、着地した回に自ら閉じる拾いの見張り、新しいゲートを影運用（警告モード）から始めること、および縮小→一部停止→退役の3段階（[rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md)）。境界での点滅を防ぐ非対称のヒステリシス（[early-detection-and-levels.md](reference/howto/early-detection-and-levels.md)）。

姉妹スキル [drdaip-ai-leadership](https://github.com/m15079hn/drdaip-ai-leadership) の `reference/howto/evolving-and-retiring-rules.md` は、同じ4つの働きを組織の層で扱い、働きごとの物差しを置いている。

## Contents ／ 収録物

### Core ／ 核
- [SKILL.md](SKILL.md) — Compact troubleshooting index: partial-use guide, non-destructive policy, terms, OS-neutral architecture diagram, full index to all 8 how-to units, reference implementation guide, and verification archives. ／ 困りごとの索引（核）：部分利用の前提、非破壊方針、用語、OS 中立の全体像、全 8 how_to 単位への索引、参照実装と検証記録への案内。

### Standalone how-to units (`reference/howto/`) ／ 独立した how_to 単位（全 8 件・OS 不問）
- [early-detection-and-levels.md](reference/howto/early-detection-and-levels.md) — Leading signals (S0–S6), 4 levels (0–3), asymmetric hysteresis, warm-up handling, and environment-relative calibration. ／ 先行指標・4 段階・非対称ヒステリシス・温まり扱い・閾値較正の原則。
- [concurrency-gate-and-classes.md](reference/howto/concurrency-gate-and-classes.md) — Level-linked concurrency caps, load classes (`remote`/`local`/`heavy`), pre-listed core & pre-registered governance, fail-closed policy, and preventing false-success outputs. ／ 段階連動上限・負荷区分・核リスト・統治系事前登録・fail-closed・拒否出力の偽成功防止。
- [bypass-paths-and-start-check.md](reference/howto/bypass-paths-and-start-check.md) — Auditing 6 bypass paths, scheduled-job start checks (`--heavy`), deferring once-a-day deliverables with fallback, and staggering start times. ／ 集約点外 6 経路の棚卸し・定期ジョブ開始時チェック（`--heavy`）・日次納品物の先送り・開始時刻分散。
- [running-work-and-resident-restart.md](reference/howto/running-work-and-resident-restart.md) — Non-destructive running-work throttling (OS priority lowering such as `nice`/`ionice` on Linux, batch-boundary self-retreat) and the 7-step pre-enable verification procedure for shared resident-process auto-restarts. ／ 走行中処理の非破壊 2 段（OS の優先度引き下げ〔例：Linux の `nice`/`ionice`〕・波区切りでの自主撤退）と、共有常駐プロセス自動再起動の有効化前 7 手順。
- [surge-and-local-stop-flag.md](reference/howto/surge-and-local-stop-flag.md) — Keeping surge instructions inside caps, local stop flag (`SURGE_HOLD`), hold filtering, manual-hold caps, and automatic release. ／ 上限内の段階増強・ローカル停止フラグ・保持中絞り込み・手動ホールドと自動解除。
- [priority-tiered-resume.md](reference/howto/priority-tiered-resume.md) — Resume conditions, 3 priority tiers, three-stage control, serial plan revisions, and the `resumecheck` vs `acquire` FAQ. ／ 復旧条件・3 区分優先再開・三段制御・共有計画の逐次改定・FAQ。
- [external-service-limits.md](reference/howto/external-service-limits.md) — Per-route stops for external API/deploy quotas (HTTP 429, etc.), `Retry-After`, separating preparation from publish, and shared-pool norms. ／ 外部サービス上限・経路単位停止・準備と反映の分離・共有枠の規範（クラウド単独利用可）。
- [rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md) — Execution-profile adaptation (always-on / local laptop / cloud), shadow/warning mode rollout, 5-point periodic audit, scale-back/retire stages, and replay re-verification. ／ 実行場所読み替え・影運用（警告モード）・5 観点の定期点検・縮小→一部停止→退役・バックテスト再実施。

### Reference implementation (`reference/`) ／ 参照実装（Linux＋Python の一実例）
- [reference/impl-linux-python.md](reference/impl-linux-python.md) — Complete Linux (`/proc`) + Python 3.11+ stdlib guide: prerequisites, resource-watcher spec, hook log schema, gate CLI & exit codes, 8-step rollout, quick start, and all 40 environment variables. ／ Linux＋Python 参照実装の前提・資源見張り仕様・ログスキーマ・CLI/終了コード・導入 8 手順・クイックスタート・全 40 環境変数。
- Scripts & examples: [`reference/congestion_watch.py`](reference/congestion_watch.py), [`reference/concurrency_gate.py`](reference/concurrency_gate.py), [`reference/start_check.sh`](reference/start_check.sh), [`reference/surge_hold.sh`](reference/surge_hold.sh), [`reference/db_marker.sh`](reference/db_marker.sh), [`reference/core_keys.example.txt`](reference/core_keys.example.txt), [`reference/hook_log.example.jsonl`](reference/hook_log.example.jsonl), [`reference/brief.example.md`](reference/brief.example.md), [`reference/brief.example.json`](reference/brief.example.json).
- License: [LICENSE](LICENSE) (MIT).

### Verification & field archives ／ 検証・実地記録アーカイブ
- [BACKTEST.md](BACKTEST.md) — Replay backtest (detection lead time only; not proof of gate prevention or false-positive rate) plus live episodes (Day F, Day G, resident restart test). ／ バックテスト記録（検知リードタイムの実証に用途限定）および実地観測記録。
- [FIELD_REPORT.md](FIELD_REPORT.md) — Live operation report (Day F), request to agent platforms, and relative-dated month timeline. ／ 運用の 1 日の実地報告・基盤側への要請・事故前後 1 か月の経緯（相対表記のみ）。
- [REVIEW.md](REVIEW.md) — Persona reviews and live-operation audit records (rounds 1–7). ／ ペルソナレビューおよび稼働後実例点検の全記録（第 1〜7 回）。

## Where to put the skill folder ／ スキルのフォルダの置き場

Put this folder, named exactly `congestion-control`, where your agent runtime looks for skills. Several runtimes read `.agents/skills/`; others use their own folder. Check your runtime's documentation; the table below reflects common conventions and may change.

| Runtime | Project folder | Personal folder |
|---|---|---|
| Claude Code | `.claude/skills/congestion-control/` | `~/.claude/skills/congestion-control/` |
| GitHub Copilot | `.github/skills/congestion-control/` (`.agents/skills/` and `.claude/skills/` are also read) | `~/.copilot/skills/congestion-control/` |
| OpenAI Codex | `.agents/skills/congestion-control/` | `~/.agents/skills/congestion-control/` |
| Cursor | `.agents/skills/congestion-control/` or `.cursor/skills/congestion-control/` | `~/.cursor/skills/congestion-control/` |
| Grok (Grok Build) | `.grok/skills/congestion-control/` | `~/.grok/skills/congestion-control/` |

Keep the folder name unchanged (`congestion-control`, matching the `name` field in `SKILL.md`); some runtimes do not load a skill whose folder name differs. A subagent or custom agent may not load the skill unless its own definition names it.

本フォルダは、名前を `congestion-control` のままにして、利用するエージェント基盤がスキルを探す場所に置く。`.agents/skills/` を読む基盤が多いが、独自のフォルダを使うものもある。上の表は一般的な慣例をまとめたもので変わりうるため、利用する基盤の文書で確かめること。フォルダ名は `SKILL.md` の `name` 欄と同じ `congestion-control` のまま変えないこと（違うと読み込まない基盤がある）。サブエージェントやカスタムエージェントは、その定義でスキルを名指ししないと読み込まないことがある。

## Quick start (Linux reference implementation, about five minutes) ／ クイックスタート（Linux 参照実装、5 分程度）

Linux only (`/proc`), `git`, Python 3.11+, GNU `date` (skip the first two lines if you already cloned the repository). This quick start runs in a subshell that first clears inherited path overrides (GATE_SURGE_HOLD, GATE_STOP_SWITCH, GATE_LOG and the like) and WATCH_DRY_RUN, then points CONGESTION_STATE_DIR at a throwaway folder, so nothing touches your default state directory (`$XDG_STATE_HOME/congestion-control` or `~/.local/state/congestion-control`), real state, or the repository. Full rollout instructions and shadow-mode guidance are in [reference/impl-linux-python.md](reference/impl-linux-python.md) and [reference/howto/rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md).

```sh
git clone https://github.com/m15079hn/congestion-control.git
cd congestion-control
(
  # Clear inherited path overrides (and dry-run) so this test cannot touch real state
  unset BRIEF_DIR MARKER_DB_PATH GATE_SURGE_HOLD GATE_STOP_SWITCH GATE_SLOTS_DIR \
    GATE_QUEUE_DIR GATE_GOVERNANCE_DIR GATE_HOLD_STATE GATE_EVENT_LOG GATE_LOG \
    GATE_CORE_KEYS CONGESTION_GATE_SCRIPT CONGESTION_LIFT_NOTICE \
    START_CHECK_BRIEF START_CHECK_GATE WATCH_DRY_RUN
  export CONGESTION_STATE_DIR="$(mktemp -d)/state" HOOK_LOG_DIR="$(mktemp -d)"
  mkdir -p "$CONGESTION_STATE_DIR"
  python3 reference/congestion_watch.py && cat "$CONGESTION_STATE_DIR/congestion_brief.md"
  python3 reference/concurrency_gate.py check --key smoke; echo "exit=$?"
  sh reference/surge_hold.sh on "smoke test"
  python3 reference/concurrency_gate.py check --key smoke --tier 3; echo "exit=$?"
  sh reference/surge_hold.sh off
  bash reference/start_check.sh --key smoke; echo "exit=$?"
)
```

## Companion skill: drdaip-ai-leadership ／ 姉妹スキル：drdaip-ai-leadership

This skill covers the *mechanism* layer (early detection, concurrency gating, stop flags, priority-tiered resumption, and external limits). Its sister skill, **[drdaip-ai-leadership](https://github.com/m15079hn/drdaip-ai-leadership)**, covers the *organization* layer (roles, verification, self-contained delegation, stalls, meetings, and ledgers). [`SKILL.md`](SKILL.md) embeds an auto-synced index of all 14 sister units with direct URLs so an agent can jump straight to the right unit. Both stand alone and can be used piecemeal or together.

本スキルは「機構」の層を扱い、姉妹スキル **[drdaip-ai-leadership](https://github.com/m15079hn/drdaip-ai-leadership)** は「組織」の層（役割・検証・委嘱・停滞・会議・台帳）を扱う。[`SKILL.md`](SKILL.md) には姉妹側全 14 単位の自動同期索引（直接 URL つき）を同梱してある。両者は単独でも、部分利用での併用でも使える。

## About the author ／ 著者について

Nakamura (Dr.NKMR) is a Japanese occupational physician who runs a small occupational-health practice. In daily production work he supervises a team of AI agents from several vendors — drafting, verification, research, and supervision are divided among them — and these two skills are the operating patterns that came out of that work, written up as reusable how-to references. The design draws on medicine (including immunology), law, and organization theory. When these repositories change, the commit history is the record.

- X: [@drdaip](https://x.com/drdaip)
- Practice: [success-sangyoi.com](https://success-sangyoi.com/en/)

著者の中村（Dr.NKMR）は日本の産業医で、小さな産業医事務所を営んでいる。日々の実務では、複数のベンダーのAIエージェントに起案・検証・調査・監督を分担させて仕事を回しており、この2つのスキルは、その運用の中から生まれた型を、再利用できる how_to として書き出したものである。設計には医学（免疫学を含む）・法学・組織論の視点を取り入れている。両リポジトリの更新の有無と日付は、コミット履歴がそのまま示す。

- X：[@drdaip](https://x.com/drdaip)
- 事務所：[success-sangyoi.com](https://success-sangyoi.com)

## How the work is divided, and what is not published ／ 仕事の分担と、公開していないもの

The AI agents draft, collect, check, and cross-verify. The professional judgments — occupational-health decisions, the final wording of anything issued in the author's name, and every decision that affects a client — are the author's own, and nothing reaches a client without his review. These repositories contain generalized operating patterns only: no client information and no employee health information are published. Apart from the author's own public byline above (name, X account, and practice link), they contain no personal data. Every example is generalized and anonymized, and every file passes a mechanical identifier scan before it goes up.

AIエージェントが担うのは、起案・収集・照合・相互の点検までである。産業医としての専門的な判断、著者の名で出す文書の最終文面、顧問先に影響する決定は全て著者自身が行い、著者の確認を通っていないものが顧問先へ出ることはない。また、このリポジトリにあるのは一般化した運用の型だけであり、顧問先の情報と従業員の健康情報は公開していない。上に書いた著者自身の公開用の表記（氏名、X、事務所へのリンク）を除き、個人を特定する情報は載せていない。事例は全て一般化・匿名化したものであり、ファイルは公開前に識別子の機械走査を通している。
