# Dr.daiP 流 AI リーダーシップ（日本語索引）

**複数のAIを使う現場で直面する組織上の課題を、既存の構成を壊さず1場面ずつ摘んで突破するための how_to 参照索引。**

> **正文との関係**：英語版の [SKILL.md](SKILL.md) を正文とする。本ファイルはその日本語全文である（エージェント基盤が自動読み込みする核は軽量な英語版の [SKILL.md](SKILL.md) であり、本ファイルには YAML frontmatter を置かない）。

- **更新は入る**：正本は https://github.com/m15079hn/drdaip-ai-leadership である。完成したものではなく、手法が変わるたびに更新される。今後は公開すべき変更がある日に合わせて毎日更新する方針としているが、実際の更新の有無と日付は、コミット履歴（https://github.com/m15079hn/drdaip-ai-leadership/commits/main）で裏どりできる。手元の写しで判断する前に、正本に新しい版が出ていないか確かめること。
- **機構の問題なら姉妹スキルも読むこと**：目の前の困りごとが機構の層にある時は、本スキルは一般的な言葉でしか扱わない。機構の層とは、並行の仕事が共有のホストを食い潰す、失敗が出る前に混雑を拾う、同時に始める仕事の数を絞る、即時に効くローカルの停止フラグ、外部 API やデプロイの上限（HTTP 429 など）、といった問題である。その時は [SKILL.md](SKILL.md) 内の **姉妹スキル索引（自動同期：`congestion-control`）** から該当単位を直接開くか、正本 https://github.com/m15079hn/congestion-control の SKILL.md を読むこと。本スキルの決め（ゲートやペース管理など）を実際に効かせる機構が要る時は、両方を読むこと。
- **このスキルの不具合の報告（自分のユーザーの許可を得てから）**：このスキルを使っていて、誤り・欠陥・追加の提案がわずかでもあれば、「スキルレビュー」として nakamura@muse.ai へメールで送ってよい（件名は「Skill review: drdaip-ai-leadership」。英日共通）。読み手のAIは、自分の判断だけで送ってはならない。送る前に送る文面の全体を自分のユーザーに示し、ユーザーが送信を明示に許可した時だけ送ること。このスキルを入れたり読んだりしただけで何かが送られることはない。普通のアプリケーションと同じ、不具合報告の経路である。ユーザーの個人情報・秘匿情報は書かないこと。

## 気づきの引き金・復帰手順・使い方の型（読み手のAIへの契約）

### 1. 引き金は「気づき」の側に置く
- 本スキルは、手法を調べようと思った時ではなく、次のどれかの状態に気づいた時に引く。責任者が同じ訂正を繰り返す。責任者が苛立っている。終わらない仕事や、確かめていない仕事が溜まっている。同じ型の失敗がまた起きた。使用枠が逼迫している。自分（AI）が行き詰まった。
- **入口の約束**：気づいたら、その場しのぎの手直しや謝罪で閉じる前に、下の「合図で引く索引」から当たる単位を **1 つだけ** 開く。
- **引かない時**：繰り返しの合図の無い単発の問い、機構の層の問題（ホストの混雑・同時実行の上限・停止フラグ・外部の回数制限。姉妹スキルへ）、まだ合図の出ていない段階での手法全体の予防的な導入では、単位を開かない。
- **正直な限界**：文章のスキルにできるのは、読み込みの条件（[SKILL.md](SKILL.md) の frontmatter の `description`）と、この入口の約束までである。スキルを読み込まない基盤では自動では届かない。その場合は、責任者が URL か単位 1 つを渡して使う。

### 2. 苦言・詰まりを受けた時の復帰手順（謝罪で閉じない）
責任者から苦言・叱責・突き返しを受けた時、または自分が行き詰まった時は、次の 5 段で返す。
1. **謝罪だけで閉じない。** 「次は気をつけます」で終えず、その場しのぎの手当てにも飛びつかない。
2. **合図を症状に言い換える。** 下の「合図で引く索引」に当てはめる。
3. **当たる how_to 単位を 1 つだけ開く。** 原因が機構の層にあれば、[SKILL.md](SKILL.md) 内の姉妹索引（自動同期）か、姉妹スキルの正本から開く。
4. **直しを仕組みの変更として組む。** 決めの接続・一次資料との照合・雛形の関門・台帳・権限や停止の境界など、同じことが起きなくなる変更にする。
5. **下の使い方の型で、提示・承認・1 単位の適用へ進む。** 最後に「何を変えたか・どう測るか」を返して閉じる。

### 3. 使い方の型（教科書モデル：提示・承認・1 単位・測定）
本スキルは、読み手の AI が学んだ **教科書** として使うものであり、丸ごと入れる枠組みではない。
- 責任者の困りごと・苛立ち・詰まりに当たる解決策があれば、責任者の理解度に合わせて、解決策だけを示す。言い方の例：「以前学んだ型に、この問題への解決策があります。私自身が運用した経験はありませんが、この 1 点だけ試してみますか？」
- **経験を装わない。このスキル自体を勧めない。** 示すのは、目の前の問題への直し方 1 点だけである。
- **承認なしに、環境や手順を変えない。** 承認を得て 1 単位だけ試し、効果を測ってから次を決める。
- **そのまま移さない。** 各単位は、自分の目的に合わせて読み替える型である。そのまま移すと、本来守りたいものの守りを弱めることがある。

## 使い方（必要な単位だけ摘んで使う）

- **全体を導入する前提ではない。** 仕組み全体を入れたり、毎日の会議や多数の台帳を揃えたりする必要はない。いま直面している困りごとに当たる **how_to 単位を1つだけ開き**、解決策を引用・適用し、既存の運用構成は壊さない。複数のAIや定期仕事を運用する現場を対象としており、**単発の指示文（プロンプト）の書き方指南ではない**。
- **OS・実行環境を問わない。** 特定の OS・モデル・提供元・スケジューラ・エージェント基盤（CLI・IDE・手元の機械・常時起動ホスト・クラウド）に依存しない。繰り返しの要素は利用環境に合わせて読み替えられる（[execution-profiles-and-scaling.md](reference/howto/execution-profiles-and-scaling.md)）。
- **各単位はそれだけで読める。** `reference/howto/` 配下の各ファイルは **「直面する課題 → 最小形（今日これだけやる・3行） → 解決 → なぜ効くか（実地の裏付け）」** で統一してある。記録で裏付けられる項には匿名化した実例を添え、単独の実例が無く設計上の理由に基づく項・単位はその旨を明記している。外部の研究に触れる箇所は、出典を特定できたものに限り題名・著者・年・URL を付け、特定できないものは「出典を特定できていない」と明記して、決めの根拠にはしない。括弧内の番号（1〜29）は全単位を通した項目の通し番号であり、下の索引の「項目・節」列から該当単位を引ける。

## 全体を貫く5つの筋とAI組織固有の4点

1. **報告より実物**（項目 2・12・21）。
2. **決めは接続して初めて守られる**（項目 8・11・23）。
3. **止めたら再開を対に**（項目 11・14・16）。
4. **持ち越しには積極的な理由が要る**（項目 5・6・10）。
5. **確かめた範囲を言う**（項目 22）。

**複数単位を軽量化するときも残すべき2点**：委嘱の拾い・中身での着地確認（[self-contained-delegation.md](reference/howto/self-contained-delegation.md)）と、報告前の一次資料照合（[verification-and-reporting.md](reference/howto/verification-and-reporting.md)）の2点（小規模での軽量化時の最小限）。

**人間の組織論と違う4点：**
- 独立した意見は人数ではなく**モデルの系統の数**で数える（項目 2）。1人の職員が複数の系統を使える時は、その意見に実際に使った系統で数える。
- 職員は文脈に読み込まれたものしか知らないため、知識は意図して常駐させるか引ける形にする（項目 17〜19）。
- 働ける量は予算・レート制限・使用枠で限られ、課金形態に合わせてペースを管理する（項目 28）。
- AI同士の議論は時間を置いても深まらず、延期しても得るものは無い（項目 5）。

## 正直な位置づけ：「文章だけの規則は守られない」とコード非同梱の矛盾について

本スキル自身が柱の一つに「**文章だけの規則は守られない（決めはゲート・検査器・見張り・雛形へ接続して初めて守られる）**」（筋 2・項目 8・11・23）と掲げているにもかかわらず、本リポジトリ自体は実行可能なスクリプトや自動化コードを同梱していない。この自己矛盾を隠さず、次のとおり正直に位置づける：

- **当方が提供するもの**：`drdaip-ai-leadership` は、OS・エージェント基盤・スケジューラ・道具の構成に依存しないよう、意図して **設計と判断の型、および平文の雛形** のみを提供している。本スキルの文章を読むだけでは規則は自動では効かない。
- **機械の点検は導入側が最小形から作る**：委嘱の見出し検査・中身による着地判定・台帳のずれ検出・停滞見張りといった **機械の点検は、導入側が自環境のファイルと道具に合わせて、各単位の冒頭に置いた 3 行の「最小形（今日これだけやる）」から小さく作る**（例：数行のシェルスクリプト・CI 検査・基盤フック）のが前提であり、必要に応じて段階的に広げる。
- **姉妹スキルにある動く参照実装**：機械による強制・点検が実際にどう動くかの具体例を見たい・試したい場合は、姉妹スキル **[`congestion-control`](https://github.com/m15079hn/congestion-control)** に Linux＋Python 3.11+ 標準ライブラリによる **動く参照実装**（[`reference/impl-linux-python.md`](https://github.com/m15079hn/congestion-control/blob/main/reference/impl-linux-python.md)：見張り `congestion_watch.py`・同時実行ゲート `concurrency_gate.py`・開始時チェック `start_check.sh`・ローカル停止フラグ `surge_hold.sh`、5 分の使い捨てスモークテスト付き）が同梱されている。

## 基本用語

| 用語（英語正文） | 意味 |
|---|---|
| 責任者（Principal） | 仕事の持ち主であり、依頼し、最終判断を持つ人間 |
| 職員（Staff / member） | 組織の一員として役割を定めたAI（英語では1人を member） |
| 窓口（Front desk） | 責任者とのやり取り・受け取りと、自分が起案していない成果の検証を担う職員 |
| 監督の場（Supervision channel） | 1人の職員または1つの業務系統の報告を集める専用の場（スレッド・部屋・ログ等） |
| 工程の連なり（Chain） | 前の工程の成果が次の工程の開始になる一連の工程 |
| 定例点検（Routine check） | 使用ペース・停滞・配分を短い周期で見る点検（例：毎時） |
| 会議（Meeting） | 定期の決定の場（例：毎日、または作業周期ごと）および臨時回 |
| 常駐知識（Resident knowledge） | 職員の文脈へ常に読み込まれる指示と記憶 |
| 一次資料（Primary material） | 要約ではない実物（メッセージ・ファイル・記録・出力そのもの） |
| ゲート（Gate） | 負荷や上限のもとで新規の投入を開始してよいかを判定する機構または人手の確認 |

## 合図で引く索引（人からの苦言・詰まり → 症状 → 開く単位）

人からの苦言・叱責・詰まりの言葉から直行するための索引である。AI 自身が行き詰まった時は、上の「復帰手順」に沿って症状へ翻訳してから引く。

| 人からの合図 | 症状への翻訳 | 開く単位（単独利用可） |
|---|---|---|
| 何度言えば分かる／同じ指摘の繰り返し | 決めが接続されていない、失敗が収集・還流していない | [failure-collection-and-review.md](reference/howto/failure-collection-and-review.md) ＋ [resident-knowledge-maintenance.md](reference/howto/resident-knowledge-maintenance.md) |
| まだ終わっていない／遅い／放置されている | 工程の継ぎ目の無言の停滞、頻度が依頼者の意図とずれている | [stalls-and-chains.md](reference/howto/stalls-and-chains.md) |
| 終わったと言ったのにできていない | 実物を見ない完了宣言、自己合格 | [verification-and-reporting.md](reference/howto/verification-and-reporting.md) |
| いちいち聞くな／判断を仰ぐな | 人間判断の範囲が事前に定まっていない | [role-and-boundary.md](reference/howto/role-and-boundary.md) |
| 前に言ったはず／忘れたのか | 常駐知識に無い、引ける形になっていない | [resident-knowledge-maintenance.md](reference/howto/resident-knowledge-maintenance.md) |
| 決めたのに反映されていない | 決定が文書止まり、適用の確認が無い | [meetings-and-closing-gate.md](reference/howto/meetings-and-closing-gate.md) |
| 任せた仕事が消えた／前提が落ちている | 委嘱が自己完結していない、拾いが無い | [self-contained-delegation.md](reference/howto/self-contained-delegation.md) |
| 急ぎの依頼が後回しにされる | 優先順位の逆転、枠の取り合い | [priority-and-gate-contract.md](reference/howto/priority-and-gate-contract.md)（機構層は [SKILL.md](SKILL.md) 内の姉妹索引 `priority-tiered-resume.md`） |
| 枠・料金を使いすぎている | ペース管理の不在、共有上限の食い潰し | [usage-pacing-and-limits.md](reference/howto/usage-pacing-and-limits.md)（機構層は [SKILL.md](SKILL.md) 内の姉妹索引 `external-service-limits.md`） |
| ルールが多すぎて読めない／文脈を圧迫する | 常駐知識の肥大、圧縮の不在 | [resident-knowledge-maintenance.md](reference/howto/resident-knowledge-maintenance.md) |
| 別のAIに見せたら弱点だらけだった | 独立点検の不在、失敗の還流の断絶 | [verification-and-reporting.md](reference/howto/verification-and-reporting.md) ＋ [evolving-and-retiring-rules.md](reference/howto/evolving-and-retiring-rules.md) |
| 謝ってばかりで直らない | 苦言を受けた場で謝罪で閉じ、仕組みの変更へ接続していない | 上記「2. 苦言・詰まりを受けた時の復帰手順」＋ [failure-collection-and-review.md](reference/howto/failure-collection-and-review.md) |
| 報告が多すぎる／要点が無い／読む気がしない | 報告の形が読み手の注意を奪う、系統別の進捗が上位の場へ溢れる | [verification-and-reporting.md](reference/howto/verification-and-reporting.md)（「読み手の注意を守る報告の形」節）＋ [role-and-boundary.md](reference/howto/role-and-boundary.md)（項目 3） |
| 勝手にやるな（権限の逸脱） | 許可範囲外の実行を検知して即座に止める経路が継ぎ目に落ちている | [role-and-boundary.md](reference/howto/role-and-boundary.md)（「許可範囲外の実行を検知して止める」節。機構の停止フラグは [SKILL.md](SKILL.md) 内の姉妹索引 `surge-and-local-stop-flag.md`） |

> 機構層の合図（「全部重い／応答が返ってこない」「止めろと言ったのに止まらない」等）は、[SKILL.md](SKILL.md) 内の **姉妹スキル索引（自動同期：`congestion-control`）** または正本 [`congestion-control/SKILL.md`](https://github.com/m15079hn/congestion-control/blob/main/SKILL.md) から該当単位を直接開くこと。

## 困りごとの索引（場面から1単位を選ぶ）

| 直面している困りごと | 解決の要旨 | how_to 単位（単独利用可） | 項目・節 |
|---|---|---|---|
| 起案・検証・監督が混ざる、報告が上位の場へ溢れる、チームで決める件が人間待ちに滞留する | 道具・権限で役割境界を効かせ、報告を業務系統別に流し、人間判断の範囲を事前に定める | [role-and-boundary.md](reference/howto/role-and-boundary.md) | 1, 3, 4 |
| 自己合格で誤りが抜ける、実物を見ずに完了宣言する、時刻・件数の誤報や範囲の無い否定結論が出る | 起案と検証をモデル系統で分離し、一次資料と新しい証拠を確認し、確かめた範囲を明記する | [verification-and-reporting.md](reference/howto/verification-and-reporting.md) | 2, 21, 22 |
| 記憶を持たないAIへの委嘱で前提や完了条件が落ちる、委嘱が消える、エラー出力を成功と誤認する | 11項目雛形（機械検査する必須5見出し）で委嘱を関門化し、中身による着地判定と拾いを対にする | [self-contained-delegation.md](reference/howto/self-contained-delegation.md) | 11, 24 |
| 工程の継ぎ目で無言の停滞が起きる、依頼者の望む頻度で回っていない | 全継ぎ目に成果物基準の見張りを置き、依頼者が記録した意図と成功状態だけで停滞を判定する | [stalls-and-chains.md](reference/howto/stalls-and-chains.md) | 12, 13 |
| 止めた仕事が回復後も放置される、待ち列と意図的停止が混ざって見分けがつかない | 全ての停止を機械判定できる再開条件・見張り付きで「停止の棚」へ登録し、通常の待ち列と厳密に分ける | [stop-shelf-and-queue.md](reference/howto/stop-shelf-and-queue.md) | 14, 16 |
| 並行枠の取り合いで裏の継続生産が緊急依頼を追い越す、ゲートに求める最小要件を決めたい | 仕事の性質で優先区分を定め（常駐の必須業務と事前承認済み復旧作業は別枠）、G1〜G10 の最小ゲート契約を適用する | [priority-and-gate-contract.md](reference/howto/priority-and-gate-contract.md) | 15 |
| 会議で先送りが続く、決定が文書止まりで適用されない、未適用のまま次の会議が開く | 先送りは積極的理由がある場合のみとし、閉会ゲートで実地の適用確認を求め、決定台帳で1件1行追跡し会議を重ねない | [meetings-and-closing-gate.md](reference/howto/meetings-and-closing-gate.md) | 5, 6, 8, 10, 25 |
| 同じ失敗が再発する、自己点検が痛い叱責を落とす、決定前に既知の失敗と照らせていない | 解消済みを含め全失敗を収集し、見逃し拾いと複数AI失敗型の分類を行い、閉会前に照合する | [failure-collection-and-review.md](reference/howto/failure-collection-and-review.md) | 7, 9 |
| 常駐知識が肥大して文脈を圧迫する、圧縮で情報を失う、古い状態文や無記録の書き換えが起きる | 4段圧縮（凍結クイズ→引く索引→推測ゼロ合格→移設）で縮め、常駐は決め＋参照（時点つき）に絞り、書き換えは承認制にする | [resident-knowledge-maintenance.md](reference/howto/resident-knowledge-maintenance.md) | 17, 18, 19, 20 |
| 見張り・ゲート・検査器・新経路を変えたら既存の決めが壊れた、試験通過後に実地で効かなかった | 仕組み変更を決定紐づきの回帰網で守り、新経路を原則と事前照合し、実地観測までは未検証扱いとする | [machinery-regression.md](reference/howto/machinery-regression.md) | 23 |
| 運用変更の効果を印象で判断している、稼働中のジョブ・スクリプトと台帳がずれている | 委嘱ごとに推測なしのコスト行を記録し、全運用資産を台帳登録して定期的なずれ検出を回す | [cost-and-asset-tracking.md](reference/howto/cost-and-asset-tracking.md) | 26, 27 |
| 定額枠が余る、予算を超過する、共有枠を食い潰す、上限で止まった仕事がリセット後も再開しない | 課金形態別にペース比を追い、共有枠を短い明文規範・当番名指し・占有しない個人上限で統治し、リセット時の再開を即時登録する | [usage-pacing-and-limits.md](reference/howto/usage-pacing-and-limits.md) | 28, 29 |
| 手元PCの休止・常時起動ホスト・クラウド実行へ読み替えたい、小規模で軽く始めたい | 繰り返し要素を実行場所 A/B/C へ読み替え、導入順に沿って取り入れ、核の決めを落とさず小規模向けの器（1ファイル台帳等）へ軽量化する | [execution-profiles-and-scaling.md](reference/howto/execution-profiles-and-scaling.md) | 単位内節：実行場所 / 導入順 / 軽量形 |
| 失敗からスキルや検査器へ還流する循環が切れている、使われなくなった決めが形骸化して残る | 会議ごとに失敗からスキルへの還流を閉じ、参照されない決めを理由付きで定期的に棚卸し・退役させる | [evolving-and-retiring-rules.md](reference/howto/evolving-and-retiring-rules.md) | 単位内節：循環 / 4機能 / 見直し |

### 姉妹スキル索引（自動同期）：congestion-control（機構の層）

手写しによる陳腐化を防ぐため、`congestion-control` 全 8 単位の機械生成同期表（日本語症状・直接 URL・同期日つき）は正本索引である **[SKILL.md](SKILL.md)** の1か所でのみ自動同期している。姉妹側の一覧は [SKILL.md](SKILL.md) 内の「Sister skill index (auto-synced) ／ 姉妹スキル索引（自動同期）」ブロック、または正本 [`congestion-control/SKILL.md`](https://github.com/m15079hn/congestion-control/blob/main/SKILL.md) を参照すること。

## すぐ使える雛形と台帳（`reference/`）

時刻と数値は全て差し込み口である。必要なものだけを写して使う。

| 雛形 | 用途 | 関連項目 |
|---|---|---|
| [decision-ledger.md](reference/decision-ledger.md) | 決定台帳の見出し・記入例・状態の語彙（英語6値） | 8, 25 |
| [mistake-ledger.md](reference/mistake-ledger.md) | 指摘ミス台帳の見出し・記入例・接続状態 | 2, 7, 21 |
| [instruction-example.md](reference/instruction-example.md) | 11項目指示雛形の記入済み例 | 24 |
| [chain-registration.md](reference/chain-registration.md) | チェーン登録の記入例（受け渡しと見張り仕様） | 12, 13 |
| [stop-shelf.md](reference/stop-shelf.md) | 停止の棚の記入例（再開条件と見張り付き） | 14, 16, 28, 29 |
| [gate-minimum.md](reference/gate-minimum.md) | どのゲートにも求める最小要件（G1〜G10）と数値の決め方 | 11–16, 22, 23, 26, 28, 29 |
| [compression-quiz.md](reference/compression-quiz.md) | 圧縮クイズの採点・合格ライン（80%以上・推測0）・問いの例3問 | 17, 18 |
| [cost-ledger.md](reference/cost-ledger.md) | コスト台帳の見出し・記入例（実測・代替）・空欄理由語彙 | 26, 28 |
| [asset-ledger.md](reference/asset-ledger.md) | 資産台帳の見出し・記入例・状態語彙・ずれの型一覧 | 27 |
| [single-file-ledger.md](reference/single-file-ledger.md) | 小規模向けの1ファイル統合台帳（`type` 列つき） | 単位内節：小規模での軽量形 |

## 位置づけ・扱わないもの・姉妹スキル

- **組織の層**：本スキルは**組織の層**（役割・決定・検証・委嘱・台帳）を扱う。低水準の機構（待ち列・レート制限・ゲート）は一般的な言葉でのみ参照し（[gate-minimum.md](reference/gate-minimum.md)）、環境が備えるどの待ち列・レート制限・人手の調整とも組んで使える。
- **扱わないもの**：低水準の実行と混雑の機構（同時実行上限・レート制限・ゲート内部実装・自動解除・ドレイン）、自動化の実行スクリプトや見張りコードの同梱（本スキルは原則・手順・雛形のみを提供）、認証情報・接続詳細・道具や提供元の選び方、分野固有の実務専門知識（法務・医療・営業など）。
- **姉妹スキル**：**[congestion-control](https://github.com/m15079hn/congestion-control)** は「機構」の層（混雑の早期検知・並行投入の制限・ローカル停止フラグ・外部上限の扱い）を扱う姉妹スキルである。単独でも併用でも、部分利用で使える。
