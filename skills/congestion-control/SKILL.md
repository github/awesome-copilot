---
name: congestion-control
description: "Use when everything turns slow or unresponsive, parallel jobs overwhelm a shared host, a user says 'it won't stop when I told you to stop' or 'don't act without permission', urgent requests get stuck behind background work, API/deploy runs hit HTTP 429 or burn shared quotas, or tasks suddenly get blocked after recovery. Open one standalone OS-agnostic how-to unit per signal without adopting the whole system (includes Linux/Python reference implementation). 全部重い・応答がない・止めろと言ったのに止まらない・急ぎが後回し・枠や料金の使いすぎ・勝手に動いて止まらない等の合図や詰まり時に1単位だけ開く。Not for single non-concurrent prompts or organizational rules like roles, verification, delegation, or meetings (use drdaip-ai-leadership; 単発作業・組織の決めは対象外)."
license: MIT
---
# 基盤混雑の抑制（congestion-control）

**並行稼働する AI エージェントや定期ジョブが直面する「混雑・資源競合・外部上限」の課題を、仕組み全体を導入せず 1 場面ずつ摘んで突破するための how_to 参照索引。**

- **更新は入る**：本スキルの正本は https://github.com/m15079hn/congestion-control である。完成したものではなく、手法が変わるたびに更新される。今後は公開すべき変更がある日に合わせて毎日更新する方針としているが、実際の更新の有無と日付は、コミット履歴（https://github.com/m15079hn/congestion-control/commits/main）で裏どりできる。手元の写しで判断する前に、正本に新しい版が出ていないか確かめること。／ **Updated as the method changes:** the canonical source is https://github.com/m15079hn/congestion-control. It is a living document, not a finished one, and it is updated as the method changes. Going forward, the repository is reviewed and updated on a daily cadence whenever changes are ready; whether and when updates occurred can be checked against the commit history (https://github.com/m15079hn/congestion-control/commits/main). Before relying on a local copy, check the source for a newer version.
- **組織の問題なら姉妹スキルも読むこと**：目の前の困りごとが組織の層にある時は、本スキルでは解けない。組織の層とは、誰が起案し誰が検証するか、委嘱で前提や完了条件が落ちる、工程の継ぎ目で仕事が無言で止まる、会議の決定が適用されない、台帳や常駐の指示が実態とずれる、といった問題である。その時は下の **姉妹スキル索引（自動同期：`drdaip-ai-leadership`）** から該当する単位を直接開くか、正本 https://github.com/m15079hn/drdaip-ai-leadership の SKILL.md を読むこと。混雑の原因が「誰が・いつ・どれだけ投入するか」の決め方にある時は、両方を読むこと。／ **Read the sister skill when the problem is organizational:** if the problem in front of you lies in the organization layer, this skill does not solve it. That layer covers who drafts and who verifies, delegations that drop premises or completion criteria, work stalling silently between stages, meeting decisions that never get applied, and ledgers or resident instructions drifting from reality. In that case, open the matching unit directly from the auto-synced sister skill index (`drdaip-ai-leadership`) below, or read its SKILL.md at https://github.com/m15079hn/drdaip-ai-leadership. If the congestion comes from how the team decides who dispatches what, when, and how much, read both.
- **このスキルの不具合の報告（自分のユーザーの許可を得てから）**：このスキルを使っていて、誤り・欠陥・追加の提案がわずかでもあれば、「スキルレビュー」として nakamura@muse.ai へメールで送ってよい（件名は「Skill review: congestion-control」。英日共通）。読み手のAIは、自分の判断だけで送ってはならない。送る前に送る文面の全体を自分のユーザーに示し、ユーザーが送信を明示に許可した時だけ送ること。このスキルを入れたり読んだりしただけで何かが送られることはない。普通のアプリケーションと同じ、不具合報告の経路である。ユーザーの個人情報・秘匿情報は書かないこと。／ **Reporting problems with this skill, only with your user's permission:** If, while using this skill, you or your user find an error, a defect, or something worth adding, however small, it may be sent as a "skill review" by email to nakamura@muse.ai (subject: "Skill review: congestion-control"). An AI reader must never send it on its own judgment: before sending, show your user the full text of the message, and send it only after your user has explicitly permitted sending. Installing or reading this skill never sends anything by itself; this is simply the bug-report route, as for any ordinary application. Leave out your user's personal or confidential information.
- **外部の研究・報告への言及について**：出典を特定できたものに限り題名・著者・年・URL を付け、特定できないものは「出典を特定できていない」と明記して、決めの根拠にはしない。／ **Mentions of outside studies and reports:** Outside studies and reports are cited by title, authors, year, and URL where the source could be identified; where it could not, the unit marks the mention as having an unidentified source and does not treat it as a basis for a rule.

## 気づきの引き金・復帰手順・使い方の型（読み手の AI への契約）

### 1. 引き金は「気づき」の側に置く
- このスキルは、体系を調べようと思った時ではなく、次のどれかに気づいた時に引く。利用者が同じ訂正を繰り返す。利用者が苛立っている。終わらない仕事が溜まっている。同じ型の失敗がまた起きた。負荷や上限が逼迫している。自分（AI）が行き詰まった。
- 気づいたら、その場しのぎの対処や謝罪で閉じる前に、下の「合図で引く索引」から当たる単位を **1 つだけ** 開く。
- **引かない時**：並行の無い単発の作業、合図が出ていない平常時の予防の一式導入、組織の層の問題（姉妹スキルへ）では、本スキルの単位を開かない。計算が提供元のクラウドだけで走る環境では、ホスト見張りとゲートの単位は開かず、外部上限と導入・較正の単位だけを当てる（下の「対象外と姉妹スキル」）。
- **正直な限界**：文章のスキルにできるのは、読み込みの条件（`description`）と、この入口の約束までである。スキルを読み込まない基盤では自動では届かない。その場合は、利用者が URL か該当の単位を渡して使う。

### 2. 苦言・詰まりを受けた時の復帰手順（謝罪で閉じない）
利用者から苦言・叱責・停止の求めを受けた時、または自分が行き詰まった時は、次の 5 段で返す。
1. **謝罪だけで閉じない。** 「次は気をつけます」で終えず、その場しのぎの対処にも飛びつかない。
2. **合図を症状に言い換える。** 下の「合図で引く索引」に当てはめる。
3. **当たる how_to 単位を 1 つだけ開く。** 原因が組織の層にあれば、下の姉妹索引（自動同期）から開く。
4. **直しを仕組みの変更として組む。** ゲート・停止フラグ・開始時チェック・優先区分・経路単位の停止など、同じことが起きなくなる変更にする。
5. **下の使い方の型で、承認を得て 1 単位だけ試す。** 最後に「何を変えたか・どう測るか」を返して閉じる。

### 3. 使い方の型（教科書モデル：提示・承認・1 単位・測定）
このスキルは、読み手の AI が学んだ **教科書** として使うものであり、丸ごと入れる枠組みではない。
- 利用者の困りごと・苛立ち・詰まりに当たる解決策が本スキルにあれば、利用者の理解度に合わせて、解決策だけを示す。言い方の例：「以前学んだ型に、この問題への解決策があります。私自身が運用した経験はありませんが、この 1 点だけ試してみますか？」
- **経験を装わない。このスキル自体を勧めない。** 示すのは、目の前の問題への直し方 1 点だけである。
- **承認なしに環境を変えない。** 承認を得て 1 単位だけ試し、効果を測ってから次を決める。
- **そのまま移さない。** 各単位は、自分の目的に合わせて読み替える型である。条件を確かめずにそのまま移すと、本来守りたいものの守りを弱めることがある。

> **For AI agents (summary):** Trigger on live symptoms or user complaints — not only when looking up theory. Do not close a complaint with an apology alone: classify the signal below, open **one** matching unit (or one from the synced sister index), frame the fix as a structural change, present the solution honestly at the user's level (*"a pattern I learned addresses this; I have not run it myself — would you like to try this one unit?"* — never pitch the skill itself), get explicit user approval before changing anything, and measure the effect. (Honest limit: prose skills can define trigger conditions and an entrance contract, but only runtimes that load skills can trigger them automatically.)

## 使い方（部分利用の前提と非破壊方針）

- **全体を導入する前提ではない**：見張り・ゲート・定期ジョブ・ブリーフの一式を最初から全部入れる必要はない。いま直面している困りごとに当たる **how_to 単位（`reference/howto/`）を 1 つだけ開き**、解決策を引用・適用し、既存の運用構成を壊さずに突破する。
- **OS・実行環境を問わない原則と、実装例の分離**：`reference/howto/` の 8 単位は、OS・ランタイム・スケジューラに依存しない設計原理と運用パターンである（外部サービス上限や優先順位つき再開、常駐プロセス自動再起動の検証手順は、ホスト監視を持たないクラウド／手元 PC でも単独で使える）。Linux（`/proc`）＋Python 3.11+ 標準ライブラリによる具体実装は、一つの参照実装例として [`reference/impl-linux-python.md`](reference/impl-linux-python.md) に分離している。
- **非破壊の明記**：**本パック自体は、プロセスを終了させることは一切ない。** 検知・判定・記録と、並行実行の開始可否の判定だけを行う。前提として言及する「資源見張り」（参照実装での要求仕様は [`reference/impl-linux-python.md`](reference/impl-linux-python.md) を参照）が重いプロセスを落とす機能を持つかどうかは導入側の環境の話であり、その条件は本パックの判定とは独立で、導入側の責任範囲である。
- **判定と実行の間に判断を 1 枚挟む**：目的は (1) 混雑を失敗ではなく兆候の段階で拾う、(2) 段階に応じて新規の並行投入を機械的に絞る、(3) 止めたものを機械的な復旧条件がそろった時点で元へ戻す、の 3 点である。検知・判定・記録までは自動で行い、ジョブの停止や時刻変更のような効力のある操作は、判定材料（ブリーフ）を受け取ったエージェント／運用者が判断を 1 枚挟んで行う（誤検知で本筋の仕事を止める害の方が、数分〜1 時間の遅延の害より大きいため）。
- **各単位の基本形**：全 8 単位を **「直面する課題 → 最小形（今日これだけやる・3行） → 解決 → なぜ効くか（実地の裏付け）」** で統一している。実地の単独事例が無い単位（`external-service-limits.md`）はその旨を明記している。
- **小流量環境での較正の注意**：小流量の環境では定期実行ログの標本数が既定の下限に貯まらず S2／S3 による水準上昇が起きないことがあるため、平常時の実流量に合わせて標本数の下限（参照実装では `congestion_watch.py` の `TH` 辞書における `s2_min_n`／`s3_min_n`）を下げて較正する（詳細は [`early-detection-and-levels.md`](reference/howto/early-detection-and-levels.md)）。

## 基本用語

| 用語 | 意味 |
|---|---|
| 定期実行ジョブ | 一定間隔で自動実行される仕事の総称（フック、cron ジョブ等を含む）。本パックでは、その実行ログを信号の材料にする |
| wake | 定期実行ジョブが「見るべき変化があった」と判断して起動した実行（復旧イベントの数え方にも使う） |
| admission_failed | ワーカーやジョブの起動が、基盤側の都合で受け付けられなかった実行。本パックでは混雑の主信号の 1 つ |
| 核／非核 | 止めてはならない基幹の仕事が「核」、それ以外が「非核」。投入の上限は非核にだけ効く |
| ブリーフ | 見張りが出す材料ファイル（参照実装では `congestion_brief.json`／`.md`）。配分の見直しを行う場（定期の会議体やエージェントの通常ターン）が読む（信号値・当たっている条件・推奨応答・復帰手順・現在の段階連動上限・温まり中かどうかを含む） |
| 温まり | 見張りの初回起動後、段階の判定に使う最長の集計窓（参照実装では 1 時間）が埋まるまでの期間。この間の段階は「まだ測れていない」を含む |

## 全体像（OS 中立の概念図）

```text
ローカルの負荷・メモリ・実行ログ ──► 見張り（一定周期）──► 段階判定（level 0〜3）
                                                 │
                                                 ├─► ブリーフ（材料ファイル、毎回更新）
                                                 ├─► 段階フラグ（CONGESTION_ACTIVE / _ESCALATE）
                                                 └─► 判定ログ（検証・較正の材料）
段階 ──► 同時実行ゲート ──► 非核の新規投入の開始可否（上限は段階連動）
     └──► 開始時チェック ──► 重い定期ジョブの開始可否（level・鮮度・負荷上限で判定）
ローカル停止フラグ（SURGE_HOLD）──► ゲートが優先して読み、取り消しを即時に効かせる
```

## 合図で引く索引（人からの苦言・詰まり → 症状 → 開く単位）

人からの苦言や現場の詰まりの言葉から、対応する症状と単位へ直行するための索引である。AI 自身が行き詰まった時は、上の「復帰手順」に沿って症状へ翻訳してから下の索引を引く。

| 人からの合図・現場の言葉 | 症状への翻訳 | 開く単位（単独利用可） |
|---|---|---|
| 全部重い／応答が返ってこない | 混雑の検知が遅い、並行投入がホスト資源を食い潰している | [early-detection-and-levels.md](reference/howto/early-detection-and-levels.md) ＋ [concurrency-gate-and-classes.md](reference/howto/concurrency-gate-and-classes.md) |
| 止めろと言ったのに止まらない | 停止指示が届く経路が無い、上限が増強指示で破られる | [surge-and-local-stop-flag.md](reference/howto/surge-and-local-stop-flag.md) |
| 急ぎの依頼が後回しにされる | 優先順位の逆転、並行枠の取り合い・復旧直後の押し負け | [priority-tiered-resume.md](reference/howto/priority-tiered-resume.md)（組織層の優先契約は下の姉妹索引 `priority-and-gate-contract.md`） |
| 枠・料金を使いすぎている | 共有上限の食い潰し、外部 API・デプロイ上限（HTTP 429 等）の未制御 | [external-service-limits.md](reference/howto/external-service-limits.md)（課金形態別ペース管理は下の姉妹索引 `usage-pacing-and-limits.md`） |
| 勝手にやるな（権限の逸脱） | 許可範囲外の実行をチャット外で即座に遮断する経路が抜けている | [surge-and-local-stop-flag.md](reference/howto/surge-and-local-stop-flag.md)（「権限逸脱の検知時に即座に止める」節。権限境界の定義は下の姉妹索引 `role-and-boundary.md`） |
| 謝ってばかりで直らない | 苦言を受けたその場で謝罪で閉じ、仕組みの変更へ接続していない | 上記「2. 苦言・詰まりを受けた時の復帰手順」（再発収集は下の姉妹索引 `failure-collection-and-review.md`） |

> 組織層の合図（何度言えば分かる／終わったと言ったのにできていない／まだ終わっていない・遅い／いちいち聞くな／前に言ったはず／決めたのに反映されていない／任せた仕事が消えた／ルールが多すぎて読めない／別のAIに見せたら弱点だらけだった／報告が多すぎる）は、すぐ下の **姉妹スキル索引（自動同期：`drdaip-ai-leadership`）** から該当単位を直接開くこと。

## 困りごとの索引（場面から 1 単位を選ぶ）

| 直面している困りごと | 解決の要旨 | 開く how_to 単位（単独利用可）または参照先 | 備考 |
|---|---|---|---|
| 負荷飽和で応答が失敗してから止めても遅い／単発スパイクで警報が点滅する／他環境の閾値が合わない | 先行指標（S0〜S6）・4 段階（0〜3）・持続/複合/OOM・非対称ヒステリシス・温まり中扱い・相対較正原則（小流量環境での `s2_min_n`／`s3_min_n` 調整を含む） | [early-detection-and-levels.md](reference/howto/early-detection-and-levels.md) | 相対較正と Day A/B/E/F 実例を同梱 |
| 並行投入がホスト資源を食い潰す／`remote` 委嘱が巻き添えで止まる／自己申告が素通りする／拒否出力が偽成功になる | 段階連動上限（N0・半分・0）・負荷区分（`remote`/`local`/`heavy`）・上位区分待ち（`--tier`）・核リスト照合・統治系事前登録・fail-closed・`acquire`/`release`・偽成功防止 4 観点 | [concurrency-gate-and-classes.md](reference/howto/concurrency-gate-and-classes.md) | 権限分離の限界・姉妹スキルとの level 2 既定差を明記 |
| ゲートを入れたのに混雑が止まらない（スケジューラ直接起動の重い定期ジョブが素通り）／日次納品物が見送りで消える | 集約点外 6 経路の棚卸し・開始時チェック・重いジョブの `--heavy`（level 0＋負荷上限内）・日次納品物の先送り＋縮小形・開始時刻分散 | [bypass-paths-and-start-check.md](reference/howto/bypass-paths-and-start-check.md) | Day F 実例を同梱 |
| 段階上昇時に既に走っている処理が止まらない／共有常駐プロセス（ブラウザ等）の自動再起動で状態が無言で欠ける | 非破壊 2 段（OS の優先度引き下げ〔例：Linux の `nice`/`ionice`〕・波区切りでの自主撤退）、共有常駐プロセス自動再起動の有効化前 7 手順 | [running-work-and-resident-restart.md](reference/howto/running-work-and-resident-restart.md) | 常駐再起動 7 手順は単独引用可 |
| 「枠を使い切れ」の増強指示で上限が破られる／混雑時にチャット停止指示が届かない／人手解除待ちで放置される | 上限内最大化・段階増強・ローカル停止フラグ（`SURGE_HOLD`）・保持中の絞り込み・手動ホールドと自動解除 | [surge-and-local-stop-flag.md](reference/howto/surge-and-local-stop-flag.md) | 停止スイッチ・手動ホールド・自動フラグの使い分け表つき |
| 急ぎの随時依頼が裏の重い仕事に追い越される（初期導入・復旧直後）／一斉再投入で再燃する／ゲート拒否と `resume_ok: true` が矛盾に見える | 復旧と再開の条件・非核 3 区分（`--tier 1/2/3`）・三段制御・共有計画の逐次改定・届いた状態での再開計測・`resumecheck` と `acquire` の対象差 FAQ | [priority-tiered-resume.md](reference/howto/priority-tiered-resume.md) | Day G 実例と FAQ を同梱 |
| ホストは平常なのに外部 API・デプロイの日次上限（HTTP 429 等）で止まる／複数エージェントが共有上限を食い潰す | 共有上限の合計計測・明文規範と当番名指し・依頼元ごとの同時本数の上限（割り当て表ではない）・取りまとめ役・経路単位停止・`Retry-After`・準備/反映分離・実データ完了確認 | [external-service-limits.md](reference/howto/external-service-limits.md) | クラウド単独利用可（実地単独事例なしと明記） |
| いきなり強制適用して本筋を止める／手元 PC 休止やクラウド実行へ読み替えたい／導入後に閾値が陳腐化・形骸化する | 実行場所 3 類型への読み替え・影運用（警告モード）と注入試験分離・5 観点の定期点検・縮小→一部停止→退役・バックテスト再実施 | [rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md) | 導入順序・運用注意・退役手順を同梱 |
| 設定を変えた覚えが無いのに、ある日を境に軽い仕事まで軒並み止まる（障害切り分け） | fail-closed（見張り停止・鮮度切れ・TZ ずれ）・level 2/3 張り付き・停止スイッチ／停止フラグ・スロット滞留・上位区分待ちの 4 手診断（Linux 参照実装では `status`→`GATE_LOG`→`--snapshot`・`congestion.log`→`resumecheck`） | 原則：[concurrency-gate-and-classes.md](reference/howto/concurrency-gate-and-classes.md)・[rollout-calibration-and-lifecycle.md](reference/howto/rollout-calibration-and-lifecycle.md) ／ Linux 参照実装ガイド（how_to 外）：[impl-linux-python.md](reference/impl-linux-python.md)（4 手診断） | 症状からの逆引き導線 |

<!-- BEGIN SISTER_INDEX_SYNC source=drdaip-ai-leadership synced_date=2026-12-16 units=14 -->
### 姉妹スキル索引（自動同期）：drdaip-ai-leadership（組織の層）

> 同期日：**2026-12-16**（正本 [`drdaip-ai-leadership/SKILL.md`](https://github.com/m15079hn/drdaip-ai-leadership/blob/main/SKILL.md) から機械生成・全 14 単位・手編集禁止）。 ／ Synced on **2026-12-16** from canonical [`drdaip-ai-leadership/SKILL.md`](https://github.com/m15079hn/drdaip-ai-leadership/blob/main/SKILL.md) (14 units; machine-generated — do not hand-edit).

| 単位 | 症状（正本索引より同期） | 直接 URL |
|---|---|---|
| `role-and-boundary.md` | Roles blur, channels flood the top room, or team-decidable choices stall awaiting the human ／ 起案・検証・監督が混ざる、報告が上位の場へ溢れる、チームで決める件が人間待ちに滞留する | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/role-and-boundary.md |
| `verification-and-reporting.md` | Drafters self-pass errors, "done" is claimed without checking artifacts, time zones or counts are misreported, or negatives lack scope ／ 自己合格で誤りが抜ける、実物を見ずに完了宣言する、時刻・件数の誤報や範囲の無い否定結論が出る | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/verification-and-reporting.md |
| `self-contained-delegation.md` | Delegations to memoryless agents miss criteria/constraints, vanish silently, or treat error files as success ／ 記憶を持たないAIへの委嘱で前提や完了条件が落ちる、委嘱が消える、エラー出力を成功と誤認する | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/self-contained-delegation.md |
| `stalls-and-chains.md` | Multi-stage work stalls silently at handoffs, or recurring work slips below the requester's intended cadence ／ 工程の継ぎ目で無言の停滞が起きる、依頼者の望む頻度で回っていない | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/stalls-and-chains.md |
| `stop-shelf-and-queue.md` | Stopped jobs stay frozen after recovery, or stopped work gets confused with the normal waiting queue ／ 止めた仕事が回復後も放置される、待ち列と意図的停止が混ざって見分けがつかない | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/stop-shelf-and-queue.md |
| `priority-and-gate-contract.md` | Background work overtakes urgent requests when capacity is scarce, or you need a minimal gate contract ／ 並行枠の取り合いで裏の継続生産が緊急依頼を追い越す、ゲートに求める最小要件を決めたい | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/priority-and-gate-contract.md |
| `meetings-and-closing-gate.md` | Meetings defer items endlessly, decisions stay unapplied in docs, or new meetings stack on unapplied ones ／ 会議で先送りが続く、決定が文書止まりで適用されない、未適用のまま次の会議が開く | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/meetings-and-closing-gate.md |
| `failure-collection-and-review.md` | Known failures recur unnoticed, self-reviews omit sharp reprimands, or new decisions repeat old mistakes ／ 同じ失敗が再発する、自己点検が痛い叱責を落とす、決定前に既知の失敗と照らせていない | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/failure-collection-and-review.md |
| `resident-knowledge-maintenance.md` | Always-loaded instructions bloat context, trimming risks losing rules, or edits/status lines go stale or unrecorded ／ 常駐知識が肥大して文脈を圧迫する、圧縮で情報を失う、古い状態文や無記録の書き換えが起きる | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/resident-knowledge-maintenance.md |
| `machinery-regression.md` | Changing a gate, watcher, checker, or adding a new route breaks an older rule or fails in live operation ／ 見張り・ゲート・検査器・新経路を変えたら既存の決めが壊れた、試験通過後に実地で効かなかった | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/machinery-regression.md |
| `cost-and-asset-tracking.md` | Operational changes are judged by impression, or scripts/jobs/ledgers drift out of sync with reality ／ 運用変更の効果を印象で判断している、稼働中のジョブ・スクリプトと台帳がずれている | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/cost-and-asset-tracking.md |
| `usage-pacing-and-limits.md` | Paid allowance expires unused, budgets overrun, shared pools drain, or limit-stopped work stays stuck after reset ／ 定額枠が余る、予算を超過する、共有枠を食い潰す、上限で止まった仕事がリセット後も再開しない | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/usage-pacing-and-limits.md |
| `execution-profiles-and-scaling.md` | You run on a sleeping laptop, always-on host, or cloud runs, or want a lightweight setup for a small team ／ 手元PCの休止・常時起動ホスト・クラウド実行へ読み替えたい、小規模で軽く始めたい | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/execution-profiles-and-scaling.md |
| `evolving-and-retiring-rules.md` | Rules stop feeding back into skills/checkers after failures, or obsolete rules linger unread ／ 失敗からスキルや検査器へ還流する循環が切れている、使われなくなった決めが形骸化して残る | https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/evolving-and-retiring-rules.md |
<!-- END SISTER_INDEX_SYNC -->

## 参照実装（Linux＋Python の一実例）

OS・ランタイム固有の前提、資源見張りへの要求仕様、定期実行ログのスキーマ、CLI・終了コード、導入手順 8 ステップ、クイックスタート、全 40 環境変数はすべて 1 ファイルへ分離してある。

- 参照実装ガイド：[`reference/impl-linux-python.md`](reference/impl-linux-python.md)
- 主要スクリプト（Python 3.11+ 標準ライブラリのみ）：[`reference/congestion_watch.py`](reference/congestion_watch.py)、[`reference/concurrency_gate.py`](reference/concurrency_gate.py)
- 補助台本：[`reference/start_check.sh`](reference/start_check.sh)、[`reference/surge_hold.sh`](reference/surge_hold.sh)、[`reference/db_marker.sh`](reference/db_marker.sh)
- 雛形・作例：[`reference/core_keys.example.txt`](reference/core_keys.example.txt)、[`reference/hook_log.example.jsonl`](reference/hook_log.example.jsonl)、[`reference/brief.example.md`](reference/brief.example.md)、[`reference/brief.example.json`](reference/brief.example.json)

## 検証・実地記録アーカイブと配布物

- [`README.md`](README.md)：人間・配布リポジトリ向けの英日概要、各エージェント基盤ごとのスキルフォルダ配置表、5 分クイックスタート（ライセンスは [`LICENSE`](LICENSE)）。

- [`BACKTEST.md`](BACKTEST.md)：実ログへの再生入力によるバックテストと実地記録（第 1 節 Day A リードタイム・1-2 Day F 稼働後実例〔段階は正しく出たが、害は level 1 の窓で起き、適用範囲の外の負荷は防げなかった〕・1-3 Day G 停止フラグ自動設置→自動解除・1-4 常駐ブラウザ自動再起動の有効化試験〔手動試験による実測〕・第 2 節 Day B/E 平常日誤判定点検）。公開にあたって日付・時刻・実測値は相対化・丸めを行っており、**位置づけは「検知のリードタイムの実証」であり、ゲートの有効性（止めていれば事故が防げたか）と誤発動率の実証ではない**（in-sample 限定・追試入力は非同梱）。
- [`FIELD_REPORT.md`](FIELD_REPORT.md)：稼働後の運用の 1 日（Day F）の実地報告と基盤側への要請、事故前後 1 か月の経緯（相対表記のみ。スキルの本体からは独立した記録である）。
- [`REVIEW.md`](REVIEW.md)：複数の利用者ペルソナおよび稼働後実例によるレビューと反映の全記録（第 1〜7 回）。

## 対象外と姉妹スキル

- **計算が提供元クラウドだけで走る環境**：ホスト監視・ゲートには守る対象が無い。[`external-service-limits.md`](reference/howto/external-service-limits.md) および [`rollout-calibration-and-lifecycle.md`](reference/howto/rollout-calibration-and-lifecycle.md) を参照する。
- **組織の層（役割・会議・委嘱・検証・台帳）**：本スキルの範囲外であり、姉妹スキル **`drdaip-ai-leadership`** が担う。両スキルは単独でも、部分利用での併用でも使える。
- **公開・配布の手順（公開物への内部情報の混入の防止）**：本スキルの範囲外であり、姉妹スキル `drdaip-ai-leadership` の `reference/howto/evolving-and-retiring-rules.md` が扱う。
