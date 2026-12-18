# 増強指示の上限維持とローカル停止フラグ（手動ホールド・自動解除）

> **In English (3-line summary)**
> - **Problem:** "Use up the quota" instructions turn into raised caps and saturate the host within minutes, stop requests sent by chat may not arrive during congestion, a flag waiting for manual removal keeps work stopped after recovery, or an agent acts outside its granted scope.
> - **Solution:** Treat a surge as maximizing utilization inside the cap, raised in steps with checks; give the stopping power to a local file flag (`SURGE_HOLD`) that narrows what is stopped rather than lifting caps; release it automatically when the resume check passes, except manual holds marked with an end time (capped at two hours); use `GLOBAL_STOP` for open-ended emergency stops or scope breaches (paired with disabling jobs or revoking permissions for core or already-running work).
> - **Evidence:** A surge instruction saturated the host within minutes and response generation failed ([FIELD_REPORT.md](../../FIELD_REPORT.md) Day A); automatic setting and release without human removal was observed three times in operation under an earlier version with a 30-minute persistence window, with the flag remaining about 30–36 minutes after the last level-2 reading ([BACKTEST.md](../../BACKTEST.md) 1-3 and section 3).

> **独立した how_to 単位（`congestion-control`：増強指示の運用・停止フラグ保持中の絞り込み・手動ホールドと自動解除）** — 仕組み全体を入れず、この単位だけでも参照・適用できる。OS・実行環境を問わず適用できる（`surge_hold.sh` と `autolift` の具体操作は [`reference/impl-linux-python.md`](../impl-linux-python.md) を参照）。本スキルの段階・ゲート・区分を導入していない環境では、第1〜第3区分や核リスト・統治系を自環境の優先順位と基幹作業の一覧へ読み替える（基本用語は [`SKILL.md`](../../SKILL.md)、区分は [`priority-tiered-resume.md`](priority-tiered-resume.md)、核リスト・負荷区分・統治系は [`concurrency-gate-and-classes.md`](concurrency-gate-and-classes.md) を参照）。

---

## 直面する課題

- **「枠を使い切れ」の増強指示で上限が破られる**：使用枠や稼働率を上げようとする増強指示がそのまま投入上限の引き上げになり、数分でホストが飽和して応答生成が失敗する。
- **混雑時にチャット経由の停止指示が届かない**：飽和が始まってからチャットやメッセージで「止めてくれ」と指示しても、そのメッセージ自体が届かない・処理されないまま投入が続く。
- **権限範囲外の実行を即座に止めたい（「勝手にやるな」）**：負荷の問題ではなく、エージェントや定期ジョブが許可範囲を超えて動いている時に、チャット指示を待たずに後続投入を即座に遮断したい。
- **人手解除待ちで回復後も止まり続ける**：停止フラグを置いたまま解除が人手削除待ちになると、負荷が実測で完全に回復しているのに仕事が止まったまま放置される。

---

## 最小形（今日これだけやる）

1. **今日入れる1手**：チャットの外で即時に効く停止ファイル1つ（恒久停止なら `GLOBAL_STOP`、期限付きなら `SURGE_HOLD` に設置時刻と理由を書く）の置き場を決め、投入ラッパーの冒頭で存在確認して止める1行を足す。
2. **確かめる印**：テスト用の停止ファイルを置いた状態で新規投入がチャット指示なしで即座に拒否され、ファイルを外すと再び通ることを1回実測する。
3. **今日まだ要らないもの**：自動解除の常駐連動（参照実装の `autolift`）、再設置時の窓の倍増、第1〜第3区分の細かい通し分けは後回しでよい。

---

## 解決（どうするか）

### 増強指示の運用（上限を保つ）

「枠を使い切れ」式の増強指示が来た場合も、上限は保つ。**上限を超える増強は行わない。増強とは、上限の内側で稼働率を最大にすること**を指す、と言い切る。

- 増強は段階的に上げる（例：level 1 の上限と同じ本数ずつ）。各段で混雑の段階と負荷を点検し、悪化したらその段で止める。
- 投入を中継・委嘱する文面には、上限と点検点を必ず書く。受け手が上限を知らない増強は、歯止めにならない。
- 取り消しは、チャット等の送信に頼らない。取り消しの送信自体が基盤の混雑で届かないことがあるため、効力はローカルの停止フラグ（`SURGE_HOLD`）が持ち、送信は通知に回す。ゲートはこのフラグを優先して読む。置き方：状態フォルダに `SURGE_HOLD` というファイルを作り、1行目に置いた時刻、2行目以降に理由を書く（作成・解除の最小ヘルパーは [`reference/surge_hold.sh`](../surge_hold.sh)）。

### 停止フラグの保持中は、追加で止める相手だけを絞る

停止フラグ（`SURGE_HOLD`）が置かれている間も、段階の上限そのものは常に効かせる。フラグで追加に止めるのは、第3区分・区分の印が無いもの・`heavy` だけとし、第1区分と締め間際（2時間以内）の第2区分は、通常の判定（段階の上限・上位区分の待ち）へ進める。`remote` は自動解除の対象のフラグを通し（手動ホールドでは止まる）、提供元の上限に従う。「フラグがある時だけ上限が外れる」作りにすると、止めたはずの場面（段階が高い場面）でこそ無制限に通る逆転が起きる。フラグは、緩める仕組みではなく、止める相手を絞る仕組みとして扱う。

### 手動ホールドと自動解除

- **手動ホールドと自動解除**：停止フラグの解除は、原則として自動解除に任せる。見張りが各回で自動解除判定（参照実装では `autolift`）を呼び、再開判定（参照実装では `resumecheck --ignore-hold`）の通過でフラグを改名して記録する。解除が人手の削除待ちになると、復旧が実測できているのに止まったままになる（導入先で実際に起きた）。ただし、人が明示して置いたホールドは自動で解けてはならない。フラグの本文に「release: manual until <ISO時刻>」の印を付けたものを手動ホールドとし、その時刻（設置から最長2時間で打ち切り）までは自動解除せず、非核を全て止める。設置時刻は本文の指紋と対で最初に観測した時刻で数え、ファイルの書き直しでは打ち切りは延びない。再設置が短い間隔で繰り返される場合は、自動解除に持続の窓を課し、再設置が続くたびに伸ばす（[`priority-tiered-resume.md`](priority-tiered-resume.md)「復旧と再開の条件」の再燃の抑えに従う）。自動で置かれるフラグ（見張りが level 2 の持続で置く分）も同じ扱いである。導入先の実地では、「自動設置→自動解除」の一連を3回観測した（BACKTEST.md 第3節と 1-3。いずれも持続の窓30分を課していた旧版の下での記録であり、当時は人の手による削除を介さず、最後の level 2 が記録されてから約30〜36分、段階が最初に下がった時点から約33〜54分で自動解除された）。現行の既定は都度評価であり、持続の窓は再設置が短い間隔で続いた時にだけ課される（都度評価への転換後の所要中央値と再設置の推移は [`priority-tiered-resume.md`](priority-tiered-resume.md)「復旧と再開の条件」を参照）。再設置の窓の倍増と、手動ホールドとの併存時の挙動は、まだ観測していない。

### 止める者と戻す者の分離

停止フラグを置けるもの（見張り・運用者・定期ジョブ）と、解除できるもの（自動解除の判定、期限付きの手動解除の持ち主）を、導入の時に分けて書いておく。機械で判定できる解除の条件は機械が先に判定し、人が見るのは、それで決まらない時だけにする（再開条件と優先順位の詳細は [`priority-tiered-resume.md`](priority-tiered-resume.md)）。

### 停止スイッチ（`GLOBAL_STOP`）・手動ホールド・自動設置の停止フラグの使い分け・形式対比

停止の効力と自動解除の有無は、用途に応じて**非常停止＝停止スイッチ**、**期限つき全面停止＝手動ホールド**、**段階上昇時の自動絞り込み＝自動設置の停止フラグ**の3種類を使い分ける（表中のファイル名・環境変数・ヘルパーは Linux＋Python 参照実装での具体値である）。

| 仕組み（参照実装での既定パス／変数） | ファイル形式・作成／解除 | 止める対象（核は常に通す） | 自動解除・打ち切り | 使い分けの目安 |
|---|---|---|---|---|
| **停止スイッチ**（`GLOBAL_STOP`／`GATE_STOP_SWITCH`） | **ファイルの存在のみ**で効く（空ファイルでも可。理由はメモとして書いてよい）。解除は人がファイルを削除する | 全非核（`remote`・統治系・第1〜3区分を全面停止） | **なし**（削除するまで恒久的に効き、`resumecheck` でも未解除理由に並ぶ） | 期限を区切れない非常停止、または導入側既存の非常停止スイッチを流用する時 |
| **手動ホールド**（`SURGE_HOLD`／`GATE_SURGE_HOLD`） | 1行目に設置時刻、本文に `release: manual until <ISO時刻>` と理由（[`surge_hold.sh`](../surge_hold.sh) `on-manual` で作成、`off` で手動解除） | 全非核（`remote`・統治系・第1〜3区分を全面停止） | 手動扱いは上の「手動ホールドと自動解除」の定め（`until` 到達または初回観測時刻から最長2時間、`GATE_MANUAL_HOLD_MAX_SEC`）で打ち切り、以後は自動解除の条件に従う | 一時的に全非核を止めたい通常の緊急処置（解除忘れによる恒久放置を防ぐ） |
| **自動設置の停止フラグ**（`SURGE_HOLD`／`GATE_SURGE_HOLD`） | 1行目に設置時刻、2行目以降に理由（`release: manual until` を含まない。見張りが自動設置、または `surge_hold.sh on`） | 第3区分・区分無印・`heavy` を追加停止（第1区分・締め2時間以内の第2区分は段階上限へ、`remote` は通過） | 見張りの各回が呼ぶ `autolift`（`resumecheck --ignore-hold` 通過）で**自動解除** | 段階上昇（level 2 持続）時の自動絞り込みと回復後の自動復帰 |

### 権限逸脱の検知時に即座に止める（組織層との継ぎ目）

停止スイッチ（`GLOBAL_STOP`）は、負荷の飽和だけでなく、許可範囲を超えた実行（「勝手にやるな」）を検知した時の即時遮断にも使える。この場面では、自動で置かれ自動で解ける停止フラグを使わない。自動解除の条件は負荷の回復であり、権限の問題が片付いたかどうかを見ていない。負荷が下がった時点で、原因が残ったまま投入が再開する。手動ホールド（`release: manual until`）も、設置から最長2時間で打ち切られ、その後は自動解除の条件に従う。このため、権限逸脱では人が削除するまで効き続ける停止スイッチを先に使い、影響が局所で、期限を切って点検したい時に限って手動ホールドを使う。チャットで「止めて」と送るだけに頼らないのは、混雑の時と同じ理由による（送った指示が届かない・処理されないことがある）。

停止スイッチにも届かない範囲がある。止めるのは新規の非核の投入だけで、核リストに載った仕事と、既に走っている処理は止めない（本パックはプロセスを止めない）。逸脱したのがそれらであれば、定期ジョブの無効化や、道具の権限・トークンの取り消しを併せて行う。権限の境界の決め方、影響範囲の確かめ方、再開の承認は、組織層の姉妹単位（`drdaip-ai-leadership` の [`role-and-boundary.md`](https://github.com/m15079hn/drdaip-ai-leadership/blob/main/reference/howto/role-and-boundary.md)「許可範囲外の実行を検知して止める」）で扱う。

*根拠の状態：この継ぎ目の運用には、本スキルの単独の実地事例は無い。停止の機構を権限逸脱の即時遮断へ接続する設計上の理由で足した。文章だけの境界が破られた実例は、姉妹単位の項目1にある。*

---

## なぜ効くか（実地の裏付け）

- **増強指示の数分後に VM 飽和（[`FIELD_REPORT.md`](../../FIELD_REPORT.md) Day A）**：増強指示の数分後に負荷が跳ね上がって VM が飽和し、応答生成が失敗した。上限を超えない段階増強と指示文への上限・点検点明記は、この事故を直接の契機としている。
- **人手解除待ちでの放置（導入先の実例）**：停止フラグの解除を人手の削除待ちにした結果、負荷が実測で回復しているのに非核が止まったまま放置された。これを防ぐために `autolift` による自動解除と手動ホールドの最長打ち切りが導入された。
- **自動設置→自動解除の実地3回（[`BACKTEST.md`](../../BACKTEST.md) 1-3・第3節、Day G）**：見張りが level 2 の持続（2標本・約6分）で停止フラグを自動設置し、回復条件を満たした時点でゲートが人手を介さず自動解除する一連を実地で3回観測した。段階が最初に下がった時点から約33〜54分（最後の level 2 記録からは約30〜36分）フラグが残る代価（再燃防止との天秤）も実測で記録されている（持続の窓30分を課していた旧版での記録。都度評価への転換後の所要中央値と再設置の推移は [`priority-tiered-resume.md`](priority-tiered-resume.md)「復旧と再開の条件」を参照）。

---

## 任意で使える参照・実装への導線

- 復旧と再開の条件・優先順位つき再開：[`priority-tiered-resume.md`](priority-tiered-resume.md)
- ゲートの段階連動上限・負荷区分・fail-closed：[`concurrency-gate-and-classes.md`](concurrency-gate-and-classes.md)
- `surge_hold.sh`・`autolift`・関連環境変数：[`reference/impl-linux-python.md`](../impl-linux-python.md)
- 組織層での「停止の棚」運用：姉妹スキル `drdaip-ai-leadership` の `reference/howto/stop-shelf-and-queue.md`
