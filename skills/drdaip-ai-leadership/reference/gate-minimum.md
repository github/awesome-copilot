# Gate: minimum requirements ／ ゲートの最小要件

This skill does not specify how a gate works; that is the mechanism layer (for a full implementation example, see congestion-control: https://github.com/m15079hn/congestion-control). The delegation, stall-and-stop, priority-tier, and usage-limit units (items 11–16 and 28–29: [`howto/self-contained-delegation.md`](howto/self-contained-delegation.md), [`howto/stalls-and-chains.md`](howto/stalls-and-chains.md), [`howto/stop-shelf-and-queue.md`](howto/stop-shelf-and-queue.md), [`howto/priority-and-gate-contract.md`](howto/priority-and-gate-contract.md), and [`howto/usage-pacing-and-limits.md`](howto/usage-pacing-and-limits.md)) assume only the minimum below (with G8, G9, and G10 also grounded in items 22, 26, and 23: [`howto/verification-and-reporting.md`](howto/verification-and-reporting.md), [`howto/cost-and-asset-tracking.md`](howto/cost-and-asset-tracking.md), and [`howto/machinery-regression.md`](howto/machinery-regression.md)). Any gate that meets it, from a script to a person deciding at dispatch, will do.

本スキルはゲートの作りを定めない。それは機構の層の範囲である（実装の一例は congestion-control：https://github.com/m15079hn/congestion-control）。委嘱・停滞・停止の棚・優先順位・使用量上限の各単位（項目 11〜16・28〜29：[`howto/self-contained-delegation.md`](howto/self-contained-delegation.md)・[`howto/stalls-and-chains.md`](howto/stalls-and-chains.md)・[`howto/stop-shelf-and-queue.md`](howto/stop-shelf-and-queue.md)・[`howto/priority-and-gate-contract.md`](howto/priority-and-gate-contract.md)・[`howto/usage-pacing-and-limits.md`](howto/usage-pacing-and-limits.md)）が前提にするのは、下の最小限だけである（あわせて G8・G9・G10 は項目 22・26・23：[`howto/verification-and-reporting.md`](howto/verification-and-reporting.md)・[`howto/cost-and-asset-tracking.md`](howto/cost-and-asset-tracking.md)・[`howto/machinery-regression.md`](howto/machinery-regression.md) を根拠とする）。これを満たせば、スクリプトでも、投入の時に人が判断する形でもよい。

## Requirements ／ 要件

| # | Requirement | 要件 | Items ／ 項 |
|---|---|---|---|
| G1 | Answers "start now" or "not now" before any non-core work starts; refusal is a stop, not a failure, and is never forced through by retrying. | 非核の仕事が始まる前に「始めてよい」か「今は始めない」かを返す。拒否は失敗ではなく停止であり、再試行で押し切らない。 | 11, 15 |
| G2 | Core work (work whose stopping stops everything) is listed in advance and always passes; a member's own claim to be core does not count. | 核の仕事（止めると全体が止まるもの）は事前に一覧にし、常に通す。職員の自己申告では核にしない。 | 15 |
| G3 | Knows each waiting item's priority tier and releases higher tiers first; a lower tier does not start while a higher tier is waiting. | 待ちの区分を知り、上位から流す。上位に待ちがある間、下位は始めない。 | 15 |
| G4 | Keeps the waiting queue separate from the stop shelf; opening releases the queue only. | 待ち列と停止の棚を分け、開いた時に流すのは待ち列だけにする。 | 14, 16 |
| G5 | Releases a hold automatically when a resume condition a machine can judge is met; a manual hold carries an explicit expiry. A hold for a usage or rate limit is placed per bucket and names the bucket; a member as a whole is held only when every bucket it can use is exhausted. | 保持は、機械で判定できる再開条件が満たされたら自動で解く。手で置く保持には期限を書く。使用枠・レート制限による保持はバケットごとに置き、バケット名を記録する。職員全体への保持を置くのは、その職員が使える全てのバケットが尽きた時に限る。 | 14, 28, 29 |
| G6 | After release, starts a bounded number at a time and re-evaluates before each start. | 解禁後は一度に流す数に上限を置き、流すたびに再評価する。 | 15 |
| G7 | Governance work (meetings, incident response) is registered in advance and passes except under the most severe shortage; a marker in the text of a request is not registration. | 統治系の仕事（会議・事故対応）は事前に登録し、最も深刻な逼迫の時を除いて通す。依頼文の中の印は登録ではない。 | 15 |
| G8 | Fails closed: if its own view of load is missing, unreadable, or stale (older than a few of the intervals at which it is supposed to refresh), it refuses non-core work. | 自分が見ている負荷の状態が無い・読めない・古い（更新されるべき間隔の数倍より古い）時は、非核を拒否する（安全側に倒す）。 | 22 |
| G9 | Logs every decision (allow, refuse, release) with the time and its zone, so that start order and refusals can be audited and costs can be derived from the log. | 判定（許可・拒否・解放）を時刻とゾーンつきで全て記録し、開始順と拒否を点検でき、コストの台帳をそこから作れるようにする。 | 15, 26 |
| G10 | Every rule about who passes is a regression case, checked in every state the rule is meant to cover (for example, Tier 1 under a hold and at a high level). | 誰を通すかの決めは、その決めが効くべき全ての状態（例：保持中と高い段階の両方での第1区分）で回帰のケースにする。 | 23 |

> **Note on combining with `congestion-control` (G10):** Whether Tier 1 passes at a specific congestion level or under a stop flag is a policy decision. When combining with `congestion-control`, check its current default caps in `congestion-control`'s `reference/howto/concurrency-gate-and-classes.md`, state your environment's policy explicitly, and match your G10 regression cases to it.
>
> **`congestion-control` 併用時の注記（G10）**：特定の混雑段階や停止フラグ保持中に第1区分を通すかどうかは環境ごとの方針である。姉妹スキル `congestion-control` と併用する際は、同スキル `reference/howto/concurrency-gate-and-classes.md` の既定値を確認したうえで自環境の方針を明示し、G10 の回帰ケースをその方針と一致させること。

## Setting the numbers ／ 数値の決め方

The requirements above contain no numbers on purpose. A working gate still needs some: how many to start at a time (G6), how old a view of load may be (G8), how long a manual hold may last (G5), how long a waiting item stays valid (G4), and how long a governance registration stays valid (G7). Set each one from your own environment; never copy another environment's value.
- Starts at a time (G6): from the number you measured as stable on your host, or from the provider's published concurrency limit when the work runs elsewhere. After a release, start only a bounded number at a time and re-evaluate before each start.
- Staleness of the load view (G8): as a multiple of the interval at which the view is supposed to refresh, so that it stays right when the interval changes.
- Waiting-item validity (G4): from the interval at which your dispatcher picks waiting work up again (the drain interval), or from the item's own deadline. A wait registered with the ID of a process that stays waiting for it may expire at once when that process ends; never tie a wait's life to a caller that exits when refused.
- Registration validity (G7): a policy value — how long a meeting or an incident response is expected to need the registration. Write the expectation down.
- Manual-hold length (G5): a policy value — the longest a person may stop everything. Your own choice, written down with its reason.
Record each value together with the measurement or reason behind it, and recheck it when the host, the provider, or the workload changes. congestion-control's calibration section shows one way to do this for the mechanism layer.

上の要件には、意図して数値を入れていない。それでも、動くゲートにはいくつかの数値が要る。一度に始める本数（G6）、負荷の見え方がどれだけ古ければ信じないか（G8）、手で置く保持の最長（G5）、待ちの有効期間（G4）、統治系の登録の有効期間（G7）である。どれも自分の環境から決め、他の環境の値を写さない。
- 一度に始める本数（G6）：自分のホストで安定と実測した本数から決める。仕事がよそで走る時は、提供元が公表している同時実行の上限から決める。解禁後は一度に流す数に上限を置き、流すたびに再評価する。
- 負荷の見え方の古さ（G8）：見え方が更新されるべき間隔の倍数で書く。間隔が変わっても正しいままにするためである。
- 待ちの有効期間（G4）：呼び出し側が待ちを拾い直す間隔（ドレインの間隔）か、その仕事の締めから決める。待ち続けるプロセスのIDで登録された待ちは、そのプロセスが終わった時点で失効させてよい。拒否を受けて終了する呼び出し元のIDでは、待ちを失効させない。
- 登録の有効期間（G7）：方針の値である。会議や事故対応に、その登録がどれだけ要る見込みかで決め、見込みを書き残す。
- 手で置く保持の最長（G5）：方針の値である。人が全体を止めてよい最長を自分で選び、理由と一緒に書き残す。
各値は、裏付けの実測か理由と一緒に記録し、ホスト・提供元・仕事の量が変わったら見直す。機構の層でのやり方の一例は congestion-control の較正の節にある。

## What this does not cover ／ 扱わないもの

How load is measured, which thresholds define each level, and how work already running is slowed down belong to the mechanism layer.

負荷の測り方、段階を分ける閾値、既に走っている仕事の抑え方は、機構の層の範囲である。
