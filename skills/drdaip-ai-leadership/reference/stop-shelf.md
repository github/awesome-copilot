# Stop shelf: one example entry ／ 停止の棚：記入例1件

A stop is real only once it is on the shelf (item 14, [`howto/stop-shelf-and-queue.md`](howto/stop-shelf-and-queue.md)). The waiting queue is a different record (item 16, [`howto/stop-shelf-and-queue.md`](howto/stop-shelf-and-queue.md)). When normal flow resumes (the gate opens or capacity frees up), shelf entries are not released; each resumes only when its own `resume_condition` is met. This example carries the required fields of item 14 and the recommended ones (release mode, restart confirmation, delivery target, last presented time `presented_at`, status). For a stop caused by a usage or rate limit, `bucket` is required and names the bucket that hit its limit (items 28, 29, [`howto/usage-pacing-and-limits.md`](howto/usage-pacing-and-limits.md)). A stop that will not resume is closed with the reason for retiring it in `closed_note` (in place of `resume_condition`), and is still shown once in the regular report with `presented_at` recorded.

棚に載せて初めて止めたことになる（14、[`howto/stop-shelf-and-queue.md`](howto/stop-shelf-and-queue.md)）。待ち列は別の記録である（16、[`howto/stop-shelf-and-queue.md`](howto/stop-shelf-and-queue.md)）。通常の流れが戻っても（ゲートが開く、空きが出る）、棚の分は流れない。棚の分は、それぞれの `resume_condition` が満たされて初めて再開する。この例は、14 の必須の欄と推奨の欄（解除の方式・再開の確認・届け先・最終提示時刻 `presented_at`・状態）を全て載せている。使用枠・レート制限による停止では `bucket` を必須とし、上限に達したバケットの名を書く（28・29、[`howto/usage-pacing-and-limits.md`](howto/usage-pacing-and-limits.md)）。再開しない停止は、`resume_condition` の代わりに廃止の理由を `closed_note` に書いて閉じ、定期の報告で1回は示して `presented_at` を記録する。

```yaml
- id: S-0001
  what: "Scheduled job: weekly digest generation"
  kind: job                  # dispatch | job | mechanism
  stopped_by: "Front desk"           # role or member that stopped it
  stopped_at: "<YYYY-MM-DD hh:mm TZ>"
  reason: "Upstream source returns errors; the digest would be empty"
  bucket: "—"                # required for a usage/rate-limit stop: e.g. "<provider>/<model-family> <window>"; "—" otherwise
  resume_condition: "Health check of the upstream source succeeds <N> times in a row"
  release: auto              # auto | manual-until:<YYYY-MM-DD hh:mm TZ>
  watcher: "stop-shelf watcher, every <interval>"
  on_resume: "Re-enable the job, run it once, confirm the digest landed (completion marker present, no error text, expected opening)"
  delivers_to: "Principal's morning summary"
  presented_at: "<YYYY-MM-DD hh:mm TZ>"   # last time this entry was shown in the regular report
  status: stopped            # stopped | resumed-unconfirmed | resumed-confirmed | closed
  closed_note: ""
```

```yaml
- id: S-0001
  what: "定期ジョブ：週次ダイジェストの生成"
  kind: job                  # dispatch（投入） | job（ジョブ） | mechanism（仕組み）
  stopped_by: "窓口"                 # 止めた役割または職員
  stopped_at: "<YYYY-MM-DD hh:mm TZ>"
  reason: "上流の資料元がエラーを返し、ダイジェストが空になる"
  bucket: "—"                # 使用枠・レート制限による停止では必須（例："<提供元>/<モデル系> <枠の周期>"）。それ以外は "—"
  resume_condition: "上流の資料元の死活確認が <N> 回続けて成功する"
  release: auto              # auto（自動） | manual-until:<YYYY-MM-DD hh:mm TZ>（期限付きの手動）
  watcher: "停止の棚の見張り、<間隔> ごと"
  on_resume: "ジョブを有効に戻して1回走らせ、ダイジェストの着地を確かめる（完了の印がある、エラー文が無い、冒頭が期待する形）"
  delivers_to: "責任者への朝のまとめ"
  presented_at: "<YYYY-MM-DD hh:mm TZ>"   # 定期の報告でこの行を最後に示した時刻
  status: stopped            # stopped（停止中） | resumed-unconfirmed（再開・未確認） | resumed-confirmed（再開・確認済み） | closed（閉鎖）
  closed_note: ""
```
