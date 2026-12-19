# Chain registration: one example ／ チェーン登録：記入例1件

Stalls happen at the seams (item 12, [`howto/stalls-and-chains.md`](howto/stalls-and-chains.md)). The watcher's criteria are derived from the requester's intent (item 13, [`howto/stalls-and-chains.md`](howto/stalls-and-chains.md)). Test the watcher on a stalled copy and on a progressing copy before trusting it. File paths and channels below are illustrative; replace them with the locations your environment uses for its outputs.

停滞は継ぎ目で起きる（12、[`howto/stalls-and-chains.md`](howto/stalls-and-chains.md)）。見張りの判定基準は依頼者の意図から導く（13、[`howto/stalls-and-chains.md`](howto/stalls-and-chains.md)）。見張りは、止めた写しと進んでいる写しで試してから信じる。下のファイルのパスや場の表記は例であり、利用環境で成果を置く所在の形に置き換えて使う。

Register a chain's failures per run, with one run identifier per execution, not per chain name. A failed run and a later successful run of the same chain are then counted separately, and the failed run's unfinished items can be rerun on their own. The rerun gets its own run identifier but keeps the batch's logical key, so it skips items already recorded as done ([`single-file-ledger.md`](single-file-ledger.md), "Write path"). (The failures themselves are recorded on the failure list: [`howto/failure-collection-and-review.md`](howto/failure-collection-and-review.md).)

チェーンの失敗は、チェーン名ではなく実行の回ごと（実行ごとに1つの識別子）に記録する。同じチェーンの失敗した回と、後の成功した回が別々に数えられ、失敗した回の未済の項目だけを再実行できる。再実行は新しい実行の識別子を持つが、一括の仕事の論理の鍵は変えないため、済と記録された項目を飛ばす（[`single-file-ledger.md`](single-file-ledger.md)「書き込みの経路」）。（失敗そのものは失敗の一覧へ記録する：[`howto/failure-collection-and-review.md`](howto/failure-collection-and-review.md)）

```yaml
chain: monthly-client-newsletter
chain_owner: "Front desk"          # end-to-end owner of the whole chain (item 12)
intent:
  words: "<requester's words, verbatim>"
  said_at: "<YYYY-MM-DD hh:mm TZ>"
  said_in: "<channel>"
success_state: "The principal receives the verified newsletter draft location in the principal's channel before the monthly deadline, ready to send (item 13)"
supervision_channel: "<channel id>"
profile: "<execution profile: A | B | C (see howto/execution-profiles-and-scaling.md)>"
stages:
  - name: gather
    owner: "Research member"
    output: "materials/<period>/sources.md"
    landing_check: "completion marker present; at least one source per planned topic"
  - name: draft
    owner: "Drafting member"
    output: "drafts/<period>/newsletter.txt"
    landing_check: "completion marker present; no known error text; opens with the greeting line"
  - name: verify
    owner: "Front desk"            # not the drafting member (items 1, 2)
    output: "drafts/<period>/verification.txt"
    pass_cap: "<N> (policy value set before pass 1, e.g. 6)"
    landing_check: "two consecutive passes with zero findings recorded"
    on_no_convergence: "pass cap reached, nonzero findings not falling, or oscillating: no hand-over; hand to a different verifier (and drafter if needed) with the pass record, then to the chain owner to decide scope/split/wait (item 2)"
  - name: hand-over
    owner: "Front desk"
    output: "message to the principal with the draft's location (sending stays with the principal)"
    landing_check: "message present in the principal's channel"
handoffs:                          # the receiving stage leaves a start_artifact when it begins
  - {from: gather, to: draft, owner: "Drafting member", start_deadline: "<N> hours after gather lands", start_artifact: "drafts/<period>/draft.started, or newsletter.txt itself"}
  - {from: draft, to: verify, owner: "Front desk", start_deadline: "<N> hours after draft lands", start_artifact: "drafts/<period>/verify.started, or verification.txt itself"}
  - {from: verify, to: hand-over, owner: "Front desk", start_deadline: "<N> hours after verification lands", start_artifact: "the message in the principal's channel"}
watcher:
  name: "chain-stall watcher"
  interval: "<interval>"
  judges_by: "existence and timestamp of each handoff's start_artifact (modification time for files; posting time for messages)"
  fires_when: "a handoff's start_deadline passes with no start_artifact newer than the previous stage's output"
  silent_when: "the handoff's start_artifact exists and is newer than the previous stage's output"
  tested: "fired on a deliberately stalled copy; silent on a progressing copy"
```

```yaml
chain: monthly-client-newsletter   # 月次の顧客向け便り
chain_owner: "窓口"                # チェーン全体の持ち主（12）
intent:
  words: "<依頼者の言葉をそのまま>"
  said_at: "<YYYY-MM-DD hh:mm TZ>"
  said_in: "<場>"
success_state: "月次の締め前に、検証済みの便り下書きの所在を責任者が責任者の場で受け取り、送信できる状態にあること（13）"
supervision_channel: "<監督の場の識別子>"
profile: "<実行の場所：A | B | C（howto/execution-profiles-and-scaling.md 参照）>"
stages:
  - name: gather                   # 材料集め
    owner: "調査担当の職員"
    output: "materials/<期>/sources.md"
    landing_check: "完了の印がある。予定した話題ごとに出典が1件以上ある"
  - name: draft                    # 起案
    owner: "起案担当の職員"
    output: "drafts/<期>/newsletter.txt"
    landing_check: "完了の印がある。既知のエラー文が無い。冒頭が挨拶の行である"
  - name: verify                   # 検証
    owner: "窓口"                   # 起案担当とは別の職員（1・2）
    output: "drafts/<期>/verification.txt"
    pass_cap: "<N>（1周目の前に決める方針の値。例：6）"
    landing_check: "2周続けて指摘ゼロの記録がある"
    on_no_convergence: "周回の上限に達したか、0でない指摘が減らない・行き来する：引き渡さない。全周回の記録を付けて別の検証者（必要なら起案者も交代）へ、それでも収束しなければチェーンの持ち主へ上げ、範囲・分割・待ちを判断する（2）"
  - name: hand-over                # 引き渡し
    owner: "窓口"
    output: "責任者への連絡（下書きの所在付き。送信は責任者が行う）"
    landing_check: "責任者の場に連絡がある"
handoffs:                          # 受け取る工程は、始めた時に開始の証跡（start_artifact）を残す
  - {from: gather, to: draft, owner: "起案担当の職員", start_deadline: "材料の着地から <N> 時間以内", start_artifact: "drafts/<期>/draft.started、または newsletter.txt そのもの"}
  - {from: draft, to: verify, owner: "窓口", start_deadline: "起案の着地から <N> 時間以内", start_artifact: "drafts/<期>/verify.started、または verification.txt そのもの"}
  - {from: verify, to: hand-over, owner: "窓口", start_deadline: "検証の着地から <N> 時間以内", start_artifact: "責任者の場への連絡"}
watcher:
  name: "チェーン停滞の見張り"
  interval: "<間隔>"
  judges_by: "各受け渡しの開始の証跡の有無と時刻（ファイルは更新時刻、連絡は投稿時刻）"
  fires_when: "受け渡しの開始期限を過ぎても、前工程の出力より新しい開始の証跡が無い"
  silent_when: "開始の証跡があり、前工程の出力より新しい"
  tested: "わざと止めた写しで発火し、進んでいる写しで無音だった"
```
