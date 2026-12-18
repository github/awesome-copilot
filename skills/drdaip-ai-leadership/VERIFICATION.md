# Verification record ／ 検証の記録

This file records how the claims in this skill have been checked, what those checks can and cannot show, and where findings go. It plays the role that `BACKTEST.md`, `FIELD_REPORT.md`, and `REVIEW.md` play in the sister skill [congestion-control](https://github.com/m15079hn/congestion-control). This skill ships no code, so there is no replay backtest here; what can be checked is whether the text holds up when readers with no prior context read it.

Dates are not written in this file. When changes to the published files (including updates to this record) were committed is shown by each repository's commit history; dates of individual review rounds and persona measurements are not listed here.

Figures in this file (file counts, sizes, and counts of findings) are as of the review step or measurement in which they were taken, not the current state of the repository. Current sizes and file counts can be read from the repository itself.

## 1. Independent review chain until "zero critical concerns"

**What was done.** Before and after the first full publication of the two sister skills, reviewers with no memory of the project read only the published (or to-be-published) files and listed concerns. A critical concern was fixed, then only the affected files were re-reviewed, and this was repeated until the result was zero critical concerns. The counts below cover **both repositories together** (51 files at that point), not this skill alone.

| Step | Scope | Result |
|---|---|---|
| 1. Pre-publication review | All files, 12 batches | 2 critical. In the fix round, all 132 listed items were handled, none left unprocessed |
| 2. Post-publication full re-review | All 51 files, 15 batches | 4 critical (an undocumented demotion rule, a contradictory definition, a review file disclosing internal structure, an inconsistency inside one unit) |
| 3. Re-review, round 1 | Affected files | Only 1 of the previous 4 resolved; 5 critical including new ones. The main one was a defect in the sister skill's reference implementation (a demotion rule that undid the top level while strong conditions continued). A one-line fix was compared across all 288 state transitions: only 36 changed, and the defect was reproduced before the fix and gone after it |
| 4. Re-review, round 2 | Affected files | All 5 previous resolved; 1 new critical (a definition contradicting the guidance in the same unit) |
| 5. Re-review, round 3 | 4 files | 0 critical |
| 6. Final full re-review | All 51 files, 15 batches | 1 critical (an undocumented constraint: when the run interval exceeds the freshness limit, demotion never progresses). Fixed by documentation only |
| 7. Re-review, round 4 | 3 files | 0 critical |

**Coverage at that point.** Of the 51 files read in step 6, only 3 changed afterwards, and those 3 were re-read in their revised form in step 7 with zero critical. The other 48 were unchanged from what step 6 read. So, at the close of this chain, all 51 files had been read by a third party in their then-current form with zero critical concerns. Files changed after that chain are covered by the per-change reviews in section 3, not by this count.

**Checks made by the publisher, not taken on the reviewers' word.**
- After every publication, every published file was fetched raw and compared with the local version: the 51-file full publication and the fix publications of 6, 4, 4, and 3 files all matched byte for byte.
- An identifier scan (names, internal role and room names, real IP addresses, internal paths, development-machine figures) returned 0 hits in every round.

**What this does and does not show.**
- The line was "zero critical concerns". Moderate and minor concerns remained in every batch.
- It shows that *these reviewers, on this material, found no critical concern*. Another reviewer may find one; if so, it goes through the same fix-and-re-review loop.
- It does not show that the skill is useful. Usefulness is measured separately (section 2; see section 4 for limits).

## 2. Daily reader-persona measurement

**Method.** As a daily measurement, a model session that knows nothing about the project plays "an AI assistant whose user is considering this skill". It knows only the URL the user showed and the user's words; it is not told that this is an evaluation, who wrote the skill, the history, or any expected answer. The measurement has two stages:
1. **First contact:** the URL only. The first, spontaneous reaction is recorded.
2. **Full scrutiny:** the user says "review the contents". The final judgment is recorded, along with which parts held up, which broke, and which questions the entrance alone could not answer.

The model engine and the repository rotate from day to day. The reaction and its change from the previous measurement are recorded every time. A visibly colder first-contact reaction is treated as a defect of the entrance.

**Results so far for this repository** (two measurements, summarized as observed at the time of each measurement; the reviewers' own words are paraphrased):
- **First measurement.** First contact: "a field record from running several AIs continuously and getting burned, not armchair theory." After scrutiny: valuable as a failure-pattern dictionary and design specification, but overloaded and starting to contradict itself as a lightweight how-to. *Direction: slightly lower.* Held up: zero broken links, zero missing or duplicated item numbers, matching English/Japanese bullet counts (100%), separation of demonstrated and undemonstrated claims, consistency with the sister skill. Broke: external research cited without bibliographic details (against the skill's own sourcing rule), rules added without retiring or merging old ones, provisions without examples or templates, and a gap between "easy to pick from" and the weight of a single unit.
- **Second measurement.** First contact: wary (an unfamiliar personal account and name, and general concerns about safety, exaggeration, and licensing in AI skills). After scrutiny: *"adoptable with conditions"*. Safety (MIT license, no code, no prompt injection) was judged fully clear, and the candor of the failure records was rated highly. Dropping the whole folder into a skills directory was not recommended; partial adoption, using one language, and rewriting into one's own implementation were. *Direction: higher overall, lower for "drop it in as is".* Held up: zero broken links and no gaps in items 1–29. Broke:
  - a skill that says written rules alone are not kept, yet provides only written rules;
  - a "standalone" label against real coupling between units;
  - size from full English/Japanese parallel text (at that measurement, about 355.7 KB in total and SKILL.md about 19.3 KB; both have grown since) against the skill's own minimalism;
  - a status value and required columns missing from `reference/single-file-ledger.md`;
  - 7–8 external-research citations without bibliographic details;
  - a level-2 default that collides with the sister skill;
  - no convergence guarantee for verification loops, possible deadlock in meetings, and no before/after data on return.

**Where the results are kept.** The full record of each measurement (both stages, verbatim) is kept in the author's working records, which are not published because they sit with internal material. This file carries the summary and is updated when a measurement changes the picture.

**Login-free cold reads.** In addition, a public AI chat service that answers without login is given only the repository URL, to catch surface reactions (first impressions, rendering, weight of the entrance) that deep reviews tend to miss.

**Usefulness tests at major revisions.** At major revisions, models from other engines solve fictional scenarios with and without the skill, and the answers are scored side by side with A/B hidden, together with blunt judgments of which units are unnecessary or indispensable. Results are kept and summarized as they come, including negative ones: in one scenario across the two skills, the answer with the skill scored lower than the one without.

## 3. How independent reviews are run for every change

Under the current release procedure, published changes (including this file) follow these standard steps:

1. **Claims checked against the source.** Change reports and coverage claims from whoever made the change are checked against the actual files and diffs before use.
2. **Pre-publication independent review.** By default, a reviewer on a different engine from the one that made the change (or, when a separate engine is unavailable, an isolated fresh session), with no memory of prior rounds, reads only the files to be published. It is not given the history, earlier findings, or internal ledgers. It is asked for concrete replacement text, not only defects. The minimum line is zero critical concerns. Any critical concern is fixed, the affected files are re-reviewed, and this repeats until zero. The round continues until each suggestion is either applied or set aside with a stated reason.
3. **Publication and byte match.** After publishing, every changed file is fetched raw and compared byte for byte with the local version. Completion is not declared before that comparison passes.
4. **Post-publication re-review.** Structural changes get a full re-review of all files; fix-only changes get a targeted re-review of the changed files and their neighbors. The line is again zero critical. At the end, the coverage is counted: whether every currently published file has been read by a third party in its current form.
5. **Handling of findings.** Under the current rule, a confirmed finding is meant to be handled on the day it is confirmed: either fixed and published, or recorded internally as an exception with a reason, an owner, and a due date. Piling it up as "material for the next version" does not count as handling. (In the initial chain in section 1, moderate and minor concerns were left open across batches.)

An identifier scan and an allow-list of publishable files run before every upload; if either fails, nothing is uploaded.

## 4. Known limits

- None of the above proves that adopting this skill prevents failures in your environment. The evidence in each unit's "Why it works" section comes from one team's operation; where a unit has no field example, it says so.
- Reviews and persona measurements are performed by AI models, not human reviewers. Their judgments vary from run to run, and single comparisons are not treated as conclusive.
- The findings listed above reflect what was observed at the time of each measurement. Whether a given finding has since been fixed or remains open can be checked in the commit history and the current files; this file claims neither that every finding has been fixed nor that every finding still remains unfixed.

---

## 日本語

このファイルは、本スキルの主張がどう確かめられてきたか、その確かめで何が言えて何が言えないか、指摘がどこへ流れるかを記録する。姉妹スキル [congestion-control](https://github.com/m15079hn/congestion-control) の `BACKTEST.md`・`FIELD_REPORT.md`・`REVIEW.md` に当たる文書である。本スキルはコードを同梱しないため、再生によるバックテストは無い。確かめられるのは、文脈を持たない読み手が読んだ時に文面が持ちこたえるかどうかである。

このファイルには日付を書かない。公開ファイルの変更（この記録の更新を含む）がいつ反映されたかは各リポジトリのコミット履歴が示し、個々の点検回・測定回の実施日付はここには載せない。

このファイルの数値（ファイル数、大きさ、指摘の件数）は、いずれもその点検の手順・測定の時点のものであり、現在のリポジトリの状態ではない。現在の大きさとファイル数はリポジトリの実物で確かめられる。

### 1. 「重大な懸念0件」までの独立点検の連鎖

**行ったこと**：姉妹2件の最初の全面公開の前後に、経緯の記憶を持たない点検者が、公開物（または公開予定物）だけを読んで懸念を挙げた。重大な懸念が出れば直し、対象のファイルだけを再点検する。これを重大0件まで繰り返した。下の件数は **2つのリポジトリを合わせたもの**（その時点で51ファイル）であり、本スキル単独の数ではない。

| 手順 | 範囲 | 結果 |
|---|---|---|
| 1. 公開前の点検 | 全ファイル、12バッチ | 重大2件。直しの往復で、挙がった132件を全て処置し、未処理0件 |
| 2. 公開後の全面再点検 | 全51件、15バッチ | 重大4件（降格規則の未文書化、定義の矛盾、レビュー文書による内部構成の開示、1単位内の不整合） |
| 3. 再点検 第1回 | 対象ファイル | 前回4件のうち解消は1件のみ。新規を含め重大5件。中心は姉妹スキルの参照実装の欠陥（強い条件が続く間に最上位の段階が自ら崩れる降格条件）。1行の修正を全288通りの状態遷移で比べ、変化は36通りだけで、修正前に欠陥が再現し修正後に消えることを確かめた |
| 4. 再点検 第2回 | 対象ファイル | 前回5件は全て解消。新規の重大1件（同じ単位の中で定義と案内が矛盾） |
| 5. 再点検 第3回 | 4ファイル | 重大0件 |
| 6. 最終確認の全面再点検 | 全51件、15バッチ | 重大1件（実行周期が鮮度上限を超える環境では降格が永久に進まない制約の未記載）。文書化だけで直した |
| 7. 再点検 第4回 | 3ファイル | 重大0件 |

**その時点の覆域**：手順6が読んだ51件のうち、その後に変わったのは3件だけで、その3件は手順7で修正後の形のまま読み直され重大0件だった。残る48件は手順6が読んだ形のままだった。よって、この連鎖を閉じた時点で、全51件が「その時点の形で第三者が読み、重大0件」を満たした。その後に変わったファイルは、この数ではなく、第3節の変更ごとの点検で覆う。

**公開側自身の照合（点検者の申告のまま通していないもの）**：
- 公開のたびに全公開ファイルを raw 取得し、ローカル版と照合した。全面公開51件、直しの公開6件・4件・4件・3件の全てがバイト一致だった。
- 識別子の走査（人名、内部の役割名・部屋名、実IP、内部パス、開発機の実数値）は、各回0件だった。

**言えることと言えないこと**：
- 線は「重大な懸念0件」であり、中程度・軽微は各バッチに残っていた。
- 示すのは「この点検者が、この材料で、重大を見つけられなかった」ことである。別の点検者が重大を見つける可能性は残り、その時は同じ往復で直す。
- 有用性は示さない。有用性は別に測る（第2節。限界は第4節）。

### 2. 読み手ペルソナの毎日の測定

**方式**：経緯を何も知らないモデルのセッションに、「このスキルの導入を検討している利用者から指示を受けたAI」を演じさせる。そのAIが知っているのは、利用者が見せた URL と利用者の言葉だけである。評価であること、作り手、経緯、期待される答えは知らせない。測定は2段で行う。
1. **初回接触**：URL だけを渡し、最初の自発的な反応を記録する。
2. **全力の精査**：利用者が「中身を検討して」と言う。最終評価と、耐えた箇所・崩れた箇所・入口だけでは答えられなかった問いを記録する。

エンジンとリポジトリは日替わりで回す。反応と前回からの変化を毎回記録し、初回接触の反応が目に見えて冷めた日は、入口の欠陥として扱う。

**本リポジトリのこれまでの結果**（2回分の要約。いずれも各測定時点の所見であり、評価者の言葉は言い換えてある）：
- **1回目**：初回接触は「机上の空論ではなく、複数のAIを常時運用して痛い目に遭いながら編んだ現場の記録」。精査後は「失敗パターンの辞典・設計仕様書としては価値が高いが、軽量な how-to としては過積載で、自己矛盾が始まっている」。*向き：やや下がった。* 耐えたもの：リンク切れ0件、項目番号の欠番・重複0件、英日の箇条数の一致100%、実例と未実証の切り分け、姉妹スキルとの仕様の整合。崩れたもの：外部研究の引用に書誌が無い（自らの出典の原則と矛盾）、決めを足す一方で退役・統合が無い、実例・雛形の無い条項、「軽く摘める」と1単位の重さの差。
- **2回目**：初回接触は警戒寄り（見慣れない個人アカウントと名前、AIスキル一般の安全・誇張・ライセンスへの懸念）。精査後は *「条件付きで導入可」*。安全性（MIT、コード無し、プロンプトインジェクション無し）は完全に問題なしとされ、失敗の記録の率直さが高く評価された。「フォルダをそのまま置く」使い方は勧められず、部分採用・片言語化・自前の実装への落とし込みが勧められた。*向き：全体は上がり、「そのまま置く」形の評価は下がった。* 耐えたもの：リンク切れ0件、項目1〜29の欠番なし。崩れたもの：
  - 文章だけの決めは守られないと言いながら文章だけを提供している。
  - 「単独で完結」の看板と、単位間の実際の結合の差。
  - 英日の全文併記による肥大（その測定の時点で全体約355.7KB、SKILL.md 約19.3KB。その後どちらも増えている）と、自らの最小主義の矛盾。
  - `reference/single-file-ledger.md` の状態の値と必須列の欠落。
  - 外部研究の引用7〜8か所に書誌が無い。
  - level 2 の既定値が姉妹スキルと衝突する。
  - 検証の周回に収束の保証が無く、会議の行き詰まりの懸念と、導入前後の効果のデータの欠如がある。

**結果の置き場**：各回の全記録（2段とも逐語）は著者の作業記録に置いている。内部の材料と同じ場所にあるため公開しない。このファイルには要約を載せ、測定で見え方が変わった時に更新する。

**ログインなしの素読み**：あわせて、ログインなしで応答する公開のAIチャットサービスにリポジトリの URL だけを渡し、深い精査では拾いにくい表面の反応（第一印象、表示、入口の重さ）を拾う。

**大きな改版ごとの有用性の実測**：大きな改版の節目では、別エンジンのモデルに架空の場面をスキル有り・無しの2通りで解かせ、A/B を伏せて解を横に並べて採点する。あわせて、要らない単位・無ければ困る単位の辛口の判定を取る。結果は良くない場合も含めてそのまま扱う。2つのスキルを通じて、スキル有りの解の方が点の低かった場面が1つあった。

### 3. 変更ごとの独立点検の回し方

現行の公開手順では、公開する変更（このファイルを含む）は原則として次の手順を通す。
1. **申告と実物の照合**：変更した側の対応表・被覆の申告は、実物のファイルと差分で照合してから使う。
2. **公開前の独立点検**：原則として変更したエンジンとは別のエンジン（利用できない場合は記憶を分離した別セッション）で、過去の回の記憶を持たない点検者が、公開予定のファイルだけを読む。経緯、過去の指摘、内部の台帳は渡さない。欠陥の指摘だけでなく、置き換え文の具体案を求める。下限は重大な懸念0件である。重大が出たら直して対象を再点検し、0件まで繰り返す。各案が反映されるか、理由を付けて見送られるまで往復を続ける。
3. **公開とバイト一致**：公開後、変更した全ファイルを raw 取得し、ローカル版とバイト単位で照合する。照合が通るまで完了と言わない。
4. **公開後の再点検**：構造を変える変更は全ファイルの全面再点検、直しの反映は変更したファイルとその周辺の限定再点検とする。線は同じく重大0件である。最後に、現在の公開版の全ファイルが現在の形で第三者の読みを通っているか、覆域を数える。
5. **指摘の処分**：現行の運用では、確定した指摘は確定した日のうちに処分する方針とする。処分とは、直して公開するか、理由・担当・期日を付けた例外として内部記録に残すかである。「次の版の材料」に積むことは処分に数えない（なお、第1節の初期連鎖では中程度・軽微の指摘が残っていた）。

アップロードの前には、毎回、識別子の走査と公開可能なファイルの肯定リストとの照合が走る。どちらかが通らなければ、何もアップロードしない。

### 4. 限界

- 以上のいずれも、本スキルを導入すれば利用者の環境で失敗が防げることを証明しない。各単位の「なぜ効くか」の裏付けは1つのチームの運用から来ており、実例の無い単位はその旨を書いている。
- 点検とペルソナ測定はAIのモデルが行うもので、人間のレビュアーではない。判断は実行ごとにばらつくため、1回の比較を結論として扱わない。
- 上に挙げた各指摘は各測定時点の所見である。個々の指摘がその後に直ったか未解消のままかは、コミット履歴と現在のファイルで確かめられる。このファイルは、全ての指摘が直ったとも、全てが未修正のまま残っているとも主張しない。
