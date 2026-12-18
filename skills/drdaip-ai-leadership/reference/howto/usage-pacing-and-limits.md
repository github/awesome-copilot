# Pacing Usage by Billing Model and Resuming After Limits ／ 課金形態別ペース管理と上限からの再開段取り

> **Standalone how-to unit (`drdaip-ai-leadership`, items 28, 29)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime. (Terms: *principal* = human owner, *member* = AI staff, *routine check* = short recurring review of pace/stalls/allocation; full glossary in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 28・29）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わない（用語：責任者＝人間、職員＝AI、定例点検＝使用ペース・停滞・配分を短い周期で見る点検。全用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Wasted fixed allowance or runaway metered spend:** Paid periodic allowance expires unused because early-period slack goes unflagged or routine checks defer allocation; conversely, pay-as-you-go budgets overrun or shared rate limits get drained by competing agents.
- **Limit-stopped work stays stuck after reset:** An agent hits a rolling rate or usage limit, work stops or gets pushed to the next day unnecessarily, and because nothing watches for the actual reset time, capacity returns while the work remains idle.

- **定額枠の失効・従量超過・共有枠の食い潰し**：期間の大半が過ぎるまで判定を保留したため前半の余剰が見過ごされる、定例点検が「判定保留」で何も投入しない、逆に従量課金や上限付き予算で予算を超過したり、複数のAIが共有のレート制限を食い潰したりする。
- **上限到達後の放置と不要な翌日送り**：数時間で戻る短い枠が尽きただけなのに翌日の回へ回したり、停止の棚へ載せずリセットを見張らないため、枠が戻った後も仕事が止まったままになる。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Identify your billing model (resetting fixed allowance, pay-as-you-go, or expiring fixed grant), and whenever a member hits a rate or usage limit today, read the actual reset time (with time zone) from the source and register one concrete resume reminder instead of leaving it stalled.
2. **How to check it worked:** Confirm the reset time matches the live source (including time zone) and the paused task restarts promptly after reset rather than slipping to the next day.
3. **Skip for now:** Automated pace-ratio watchers, standing per-member refill queues, and shared-pool norm pruning can be added once multi-member usage scales up.

1. **今日入れる1手**：自環境の課金形態（周期リセットの定額枠・従量課金・失効つき固定付与の別）を明記し、上限に当たった時は実物からリセット時刻（タイムゾーン付き）を読んで単発の再開予定をその場で登録する。
2. **確かめる印**：記録したリセット時刻が実物とゾーンごと一致し、枠が戻った後に止まった仕事が翌日送りにならず再開・着地することを確かめる。
3. **今日まだ要らないもの**：ペース比の自動監視、職員別の常備キュー補充、共有枠の定期刈り込みは稼働規模が増えてからでよい。

---

## Solution ／ 解決（どうするか）

Apply these rules according to your billing model:
- On a **fixed allowance that resets each period**, aim for steady use that neither runs out early nor expires unused.
- On **pay-as-you-go or a capped budget**, aim to stay within the budget; budget left unspent is savings, not waste.
- On a **fixed grant that expires and does not reset** (for example, prepaid credit with an end date), aim to use it on real work by the expiry. Read its pace as the real pace: the share of the grant consumed, divided by the share of the time from grant to expiry that has elapsed. Note the trade-off with the stop rule for finite funding (item 28): below its balance floor, discretionary dispatch stops, so an unused remainder can still expire unless the decider assigns the work explicitly.

本単位は利用環境の課金形態に合わせて当てる。
- **周期ごとにリセットされる定額の枠**：早く尽きることも、使わずに失効することもない安定した使い方を目指す。
- **従量課金や上限付きの予算**：予算の内側に収めることを目指す。使わずに残った予算は節約であり、無駄ではない。
- **リセットされず、期限で失効する固定の付与**（例：終了日のある前払いのクレジット）：期限までに、実際の仕事で使い切ることを目指す。ペースは実質ペースで読む。付与のうち消化した割合を、付与から失効までの期間のうち経過した割合で割ったものである。有限の財源の停止則（28）との兼合いにも注意する。残高の下限を割れば裁量の投入は止まるため、判断者が明示に割り当てない限り、残額が失効しうる。

### 28. Pace management ／ 使用量のペース管理

**Principle.** Judge pace by bucket. A bucket is one separately metered allowance or rate limit — typically one per model family or tier at a provider — and one member may draw on more than one bucket. For each bucket, look at usage as a pace ratio: the share of that bucket's budget used, divided by the share of its period elapsed. Use it to decide whether the bucket is over or under. Judge and report by bucket, and name alongside it the members that draw on it. A member as a whole is held only when every bucket it can use is exhausted. While any of its buckets still has room, the hold covers only the exhausted bucket, and work that can run on another bucket continues there.

**In practice.**
- In the pacing, allocation, rebalancing, and capacity-request bullets below, read references to a member's usage or allowance as the **bucket** (whether one member draws on several buckets or several members share one bucket), and name both the bucket and the members drawing on it in reports. Bullets on consumption sources, shared-pool duty holders, and per-member concurrency ceilings still refer to the member itself.
- **Primary bucket tight while another has room:** When the bucket a piece of work would normally use (its primary bucket) is over pace, but another bucket that the same member, or an equally fit member, can use is under pace, do not send the work back. Issue a warning instead, and pair it with a disposition record: which bucket was tight, whether the work moved to the bucket with room or stayed on the primary and why, and who decided. A warning without its disposition record does not count as handled. This is an allocation rule between buckets. It does not change the load gate, where a refusal still means stop (G1, [`reference/gate-minimum.md`](../gate-minimum.md)).
- **Expiring fixed grant (real pace):** For a bucket funded by a fixed grant that expires and does not reset (defined above), use the real pace in place of the periodic pace ratio wherever the ratio is read: the over/under judgment, the allocation rule between buckets, and any gate that sends work back for being over pace. Read by a periodic ratio, the grant is judged against a period it does not have: work is sent back from a bucket that is not running short, or the grant expires unused.

- **Under pace:** On a fixed allowance that resets each period, or on an expiring fixed grant, give that member the next piece of useful queued work, so that paid capacity or expiring credit does not expire unused. On pay-as-you-go, do not create work just to spend the budget.

- **Stop rule for finite funding.** Some buckets run on funding that does not refill by itself: credit bought with the principal's money, a fixed grant, or a prepaid balance that has run low. For each of them, set a balance floor as a fraction of the refill or purchase amount, for example half. When the remaining balance falls below the balance floor, the watcher stops discretionary dispatch to that bucket automatically. Only work that the decider assigns explicitly continues. A watcher that only warns does not meet this rule, because a warning without a stop lets consumption run on to zero. A watcher passes only if its records show that it stopped dispatch before the balance reached zero — or that it fired on a test copy before any real crossing. Below the balance floor, this rule takes precedence over this item's other allocation and transfer rules (primary-bucket rebalancing, under-pace allocation, the expiring-grant real pace, and over-pace rebalancing). Register the stopped bucket on the stop shelf (item 29) and notify the budget owner. When a bucket's funding changes from an allowance included in a plan to money the principal pays per purchase, switch its watcher from notifying to stopping at the same time.
- On a fixed allowance, make allocation the routine check's default action, not a point for discussion. At every routine check, for each member whose period resets soon and whose pace ratio is below your under-pace line, take real queued work, heaviest first, and carry it through to dispatch within that same check. "Judgment withheld" is not a reason to dispatch nothing. Use real work only; never invent work to spend the allowance, and stay inside the safety and concurrency limits below.
- Give each member a standing queue of real work that fits it, so that allocation always has something to hand out. Detect by machine when a queue is running dry and refill it from the backlog before it empties, not after the member has sat idle. When choosing whom to feed first, take the members projected to end the period below your under-pace line ahead of the rest. Stop discretionary dispatch that would give more work to members already over pace. Work already in their queues may still move to another member under the over-pace rebalance below. Bring the allocation material (each member's pace ratio, queue depth, and projected position at the end of the period) to the regular meeting as an input, so that the meeting looks at the same figures the routine check acts on.
- **Over pace:** Rebalance before the limit hits, by moving work to another member, adjusting intervals, or narrowing scope.
- Give the routine check a fixed "member state" column. For each member and each bucket it draws on, show the pace ratio (or the real pace, for an expiring grant), the real remaining amount in that bucket, and the decision taken. When a bucket stays above a set threshold on consecutive checks, or crosses a higher threshold once, decide on the spot — with the real remaining amount stated alongside — whether to shift work to another bucket with room (under the primary-tight rule above), move work to another member, or rest the member (resting the member as a whole only when all buckets it can use are tight or exhausted). Whoever runs the check decides; the principal is not waited for. Members or buckets below the under-pace line go in the same table with their allocation decision. Hold the thresholds and consecutive-check count once, in the checker that judges them (item 19, [`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md)).
- Build the trigger for asking for more capacity into the pace watcher itself. When rebalancing, moving work, and narrowing scope still leave a member projected to run out before its period resets, the watcher raises a request for additional capacity to whoever decides on spending, at the moment the projection appears, with the pace ratio and the projected time of exhaustion. Do not wait until the allowance is gone to report it; by then the work has already stopped.
- Do not hide early-period slack. Withholding judgment until a large share of the period has passed conceals unused capacity in the first half. Set the threshold for flagging a member as under pace low enough to catch it.
- Build the pace review into the routine check (or your periodic review cycle if you do not run routine checks). When nothing is over or under, say so explicitly; silence is not a report.
- Find out where the consumption comes from (your own dispatches versus the member's own scheduled activity) before acting on an overage. Until then, treat it as a hypothesis.
- A push for higher utilization always stays inside safety limits and concurrency caps. Never lift a safety limit to use up the remaining allowance.
- When many members draw on one shared pool (a common rate limit or allowance), give its use a short, explicit written norm, such as "draw on the shared reserve only in an emergency," and name one member as the duty holder for each shared duty. Prune the pool's rules at the periodic review of the method ([`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md)), since rules tend to be added faster than they are removed (the pairing of every addition with a pruning step in that unit).
- A ceiling on what one member may hold at once is not a per-member quota. Leave unused room available to the other members. Do not divide the whole pool into reserved shares; a share that sits unused is locked up, and the table adds rules. Do not count a price or a penalty alone as having restrained use; confirm restraint from the trend of total consumption.

**原則**：ペースはバケット単位で判定する。バケットとは、別々に計量される枠やレート制限の1つずつを指す（多くは、提供元のモデル系や階層ごとに1つ）。1人の職員が複数のバケットを使うことがある。バケットごとに、枠の経過割合に対する使用率の比（ペース比）で見て、過不足を判定する。判定も報告もバケット単位で行い、そのバケットを使う職員名を併記する。担当の職員全体を保留するのは、その職員が使える全てのバケットが尽きた時に限る。余りのあるバケットが1つでも残る間は、保留は尽きたバケットだけに掛け、別のバケットで動ける仕事はそちらで続ける。

**運用**：
- 下のペース判定・配分・均し・追加枠の具申の各箇条で、使用量や枠の単位として出てくる「職員」は**バケット**と読む（1人の職員が複数のバケットを使う場合も、複数の職員が1つのバケットを共有する場合も同じ）。報告ではバケットと、それを使う職員を併記する。なお、消費の出所の切り分け・共有枠の当番の名指し・1人あたりの同時占有の天井に関する箇条では、「職員」はそのまま職員自身を指す。
- **主バケットが逼迫し、別のバケットに余りがある時**：仕事が通常使うバケット（主バケット）がペースを超えていても、同じ職員か同等に適した職員が使える別のバケットがペースを下回っているなら、差し戻さない。代わりに警告を出し、処分の記録を対にする。記録するのは、どのバケットが逼迫したか、仕事を余りのあるバケットへ移したか主バケットに留めたか（留めたならその理由）、誰が決めたか、である。処分の記録の無い警告は、対処したものに数えない。これはバケットの間の配分の決めであり、負荷のゲートは変えない。ゲートでは、拒否はこれまでどおり停止である（G1、[`reference/gate-minimum.md`](../gate-minimum.md)）。
- **失効つきの固定付与（実質ペース）**：リセットされず期限で失効する固定の付与（上で定義）で賄うバケットは、ペース比を読む全ての所で、周期のペース比の代わりに実質ペースを使う。過不足の判定、バケット間の配分の規則、ペース超過を理由に仕事を差し戻すゲートである。周期のペース比で読むと、付与は持っていない周期に照らして判定される。足りなくなっていないバケットから仕事が差し戻されるか、付与が使われないまま失効する。
- **余っている職員**：周期ごとにリセットされる定額の枠、または期限で失効する固定の付与なら、待っている有益な仕事を次に投入し、払った枠や付与を使わないまま失効させない。従量課金なら、予算を消化するためだけに仕事を作らない。

- **有限の財源の停止則**：自然には補充されない財源で動くバケットがある。責任者のお金で買ったクレジット、固定の付与、残高の小さくなった前払いなどである。これらには、補充額または購入額に対する割合で下限を置く（例：半分）。残高の下限を割ったら、見張りはそのバケットへの裁量の投入を自動で止める。続けてよいのは、判断者が明示に割り当てた仕事だけである。警告だけを出す見張りは、この決めを満たさない。止めない警告は、消費を0まで進ませるからである。見張りは、残高が0に達する前に投入を止めた記録がある時だけ合格とする。ただし、下限を実際に割る前に、模擬の写しで発火した記録でも合格とする。残高の下限を割った後は、この項目の他の配分・振り分けの決め（主バケットの振り分け、余っている職員への配分、失効つきの固定付与の実質ペース、超過時の振り分け）より、この決めを優先する。止めたバケットは停止の棚（29）へ載せ、予算の持ち主へ知らせる。バケットの財源が、契約に含まれた枠から責任者が購入ごとに払うお金へ切り替わったら、同時に、その見張りを「知らせる」から「止める」へ切り替える。
- 定額の枠では、配分を定例点検の議論の対象ではなく既定の動作にする。定例点検の各回で、リセットが近く、ペース比が余剰の線を下回る職員がいれば、実在の積み残しから重い順に取り、その回のうちに投入まで済ませる。「判定保留」は、何も投入しない理由にならない。使うのは実在の仕事だけである。枠を使うために仕事を作らず、下に述べる安全の上限と同時実行の上限の内側に留める。
- 職員ごとに、その職員に合う実在の仕事の常備キューを持たせ、配分の時に渡すものが常にある状態にする。キューが尽きかけたことを機械で検知し、職員が手待ちになってからではなく、空になる前に積み残しから補充する。誰に先に渡すかは、期間の終わりに余剰の線を下回る見込みの職員を先に拾う。すでにペースを超えている職員へ、さらに仕事を渡す裁量の投入は止める。そのキューに既にある仕事は、下の超過側の均しに従い、別の職員へ動かしてよい。配分の材料（職員ごとのペース比・キューの残り・期間の終わりの見込み）は定例の会議へ入力として出し、会議が定例点検と同じ数字を見るようにする。
- **超過している職員**：上限に達する前に、別の職員への振り分け・間隔の調整・範囲の絞り込みで均す。
- 定例点検に、固定の「員の状態」欄を置く。職員ごと、かつその職員が使うバケットごとに、ペース比（失効つきの付与では実質ペース）、そのバケットの実質の残量、取った判断を示す。あるバケットで決めた閾値を超えた状態が連続する点検で続くか、より高い閾値を1回超えたら、実質の残量を添えて、余りのある別バケットへ移すか（上の主バケット逼迫の決めによる）、仕事を別の職員へ付け替えるか、休ませるかをその場で決める（職員全体を休ませるのは、使える全てのバケットが逼迫または枯渇した時に限る）。決めるのは点検を回す者であり、責任者を待たない。余剰の線を割った職員やバケットも、配分の判断とともに同じ表で扱う。閾値と連続回数は、判定する検査器の1か所にだけ持つ（19、[`resident-knowledge-maintenance.md`](resident-knowledge-maintenance.md)）。
- 追加の枠を求める発動の条件を、ペースの見張り自体に組み込む。振り分け・移し替え・範囲の絞り込みを尽くしても、ある職員の枠が期間のリセット前に尽きる見通しが立ったら、見張りはその時点で、支出を決める者へ追加の枠の要否を上げる。ペース比と、尽きる見込みの時刻を添える。尽きてから報告しない。その時には仕事は既に止まっている。
- 前半の余りを隠さない。期間の大半が過ぎるまで判定を保留すると、前半の余剰が見えなくなる。余剰候補とする閾値は、それを拾える低さに置く。
- ペースの評価は定例点検（定例点検が無い場合は定期の見直し）に組み込む。過不足が無い時もその旨を明記する。無言は報告ではない。
- 超過に手を打つ前に、消費の出所（こちらの投入か、その職員自身の定期の動きか）を切り分ける。それまでは見立てとして扱う。
- 稼働率を上げる方針でも、安全の上限と同時実行の上限の内側で行う。残りの枠を使い切るために、安全の制限を外さない。
- 多くの職員が1つの共有の枠（共通のレート制限や使用枠）を使う時は、短い明文の規範（例：「共有の予備は緊急時だけ使う」）を置き、共有の役目ごとに当番を1人名指しする。共有の枠の規則は、手法の定期の見直し（[`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md)）で刈り込む。規則は消されるより足される方が速く増えやすいためである（同単位の、追加と刈り込みを対にする決め）。
- 1人の職員が同時に占有できる量の天井は、職員ごとの割り当てではない。使わない分は、他の職員が使ってよい。枠の全量を予約の分け前にしない。使われない分け前は抱え込まれ、表は規則を増やす。料金や罰だけで使用を抑えたとはみなさず、抑えたかどうかは合計の消費の推移で確かめる。

### 29. Resume after a rate or usage limit ／ レート・使用枠の上限からの再開段取り

**Principle.** When a bucket a member draws on hits a rate or usage limit, find out from the actual source when that bucket clears (and whether another bucket the member can use, or a fallback member or budget approved in advance, may be used). Right then, register the stopped work with a concrete resume trigger, so that it restarts promptly once the limit clears. Do not leave it until the next routine check.

**In practice.**
- Read the reset or retry-after time from the actual source, with its time zone, and record where it came from (item 22, [`verification-and-reporting.md`](verification-and-reporting.md)).
- If the limit clears within the work's deadline or cycle (for example, a short rolling window against a daily meeting), arrange a one-time wake-up right after it clears and complete the work within that cycle. If it clears only after the deadline (for example, a weekly or monthly allowance), reallocate or escalate according to the role and principal boundaries (items 1, 4, [`role-and-boundary.md`](role-and-boundary.md)).
- Put the stop on the stop shelf, naming the bucket that hit its limit (item 14, [`stop-shelf-and-queue.md`](stop-shelf-and-queue.md) — or, if you do not keep a stop shelf, record the stopped job, its resume condition, and who checks it in one dedicated place). The one-time wake-up is itself a delegation, so it is paired with a pickup (item 11, [`self-contained-delegation.md`](self-contained-delegation.md)): confirm that the restarted work actually landed.
- The typical failure: work stopped by a limit is not put on the shelf and nothing watches for the reset, so it stays stopped long after capacity has returned.
- A one-time wake-up happens only if something is running at that time. On a machine that may be asleep, register it with a scheduler that runs while you are away, or record it as a check to run at the start of the next session ("Where the method runs" in [`execution-profiles-and-scaling.md`](execution-profiles-and-scaling.md)).

**原則**：職員が使うバケットがレート制限や使用枠の上限に達したら、そのバケットの上限が解ける時刻（と、同じ職員が使える別のバケット、または事前に認めた代わりの職員や予算を使えるか）を実物で確かめる。その場で、止まった仕事を具体的な再開の条件つきで登録し、上限が解けたら速やかに再開させる。次の定例点検まで放置しない。

**運用**：
- リセットまたは再試行できる時刻は、実物からタイムゾーンごと読み、出所を記録する（22、[`verification-and-reporting.md`](verification-and-reporting.md)）。
- 上限が仕事の期限や周期の内側で解けるなら（例：毎日の会議に対して数時間で戻る枠）、解けた直後の単発の起こし直しを組み、その周期のうちに仕上げる。期限より後にしか解けないなら（例：週次・月次の枠）、役割と責任者への区分（1・4、[`role-and-boundary.md`](role-and-boundary.md)）に従って振り分け直すか、上げる。
- 止めたことは、上限に達したバケットの名を添えて停止の棚に載せる（14、[`stop-shelf-and-queue.md`](stop-shelf-and-queue.md)。停止の棚を持たない場合は、止めた仕事・再開条件・確認先を記録する場所を1つ決めて載せる）。単発の起こし直しも委嘱の一つであり、完了を拾う仕組みと対にする（11、[`self-contained-delegation.md`](self-contained-delegation.md)）。再開した仕事が実際に着地したことを確かめる。
- 典型的な失敗：上限で止まった仕事を棚に載せず、リセットを見る見張りも置かないため、枠が戻った後も長く止まったままになる。
- 単発の起こし直しは、その時刻に何かが動いている時にしか起きない。休止しうる機械では、留守の間も動くスケジューラに登録するか、次の作業の開始時に回す点検として記録する（「実行の場所による読み替え」：[`execution-profiles-and-scaling.md`](execution-profiles-and-scaling.md)）。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 28 — From practice (high withholding threshold hid early slack):** A member had used 8.4% of its budget with 18% of the period elapsed, a pace ratio of 0.47, but the rule withheld any surplus judgment until 30% of the period had passed. The routine check reported no surplus, and the slack went unflagged.
- **Item 28 — Outside report, source not identified (shared pool norms & named duty holder):** An outside report described experiments where many agents exhausted a common pool, non-binding written norms restored results better than splitting the pool into per-agent quotas; only naming a duty holder reliably produced exactly one member taking the duty (a promise to cover a duty drew too many volunteers, and settling who takes it by a fixed order such as alphabetical often left nobody on it); and shifting money or mutual penalties between agents worked poorly. The same experiments saw agents add rules faster than they removed them. The quotas in that comparison are reserved shares of the whole pool. They are not the per-member ceiling in the shared-pool bullet of this item's solution section. *Evidence status: that report could not be traced to a specific publication (title, authors, year, URL), so it is unverified background, not a basis for the rules. The norm, the named duty holder, and the per-member ceiling are kept on design grounds.*
- **Item 28 — Evidence status (escalation trigger):** *Adopted on design grounds at the principal's request; no live firing of the trigger has been recorded yet.*
- **Item 28 — Evidence status (standing queues and who is fed first):** *No standalone `From practice` incident is cited. The withholding-threshold incident and the shared-pool report do not record this queue. Added on design grounds so that the allocation rule has work to hand out.*
- **Item 28 — Evidence status (per-bucket pacing, whole-member hold only on full exhaustion, and primary-tight warning with disposition record):** *No standalone `From practice` incident is cited here. Added on design grounds so that one exhausted or tight bucket does not stall unrelated buckets.*
- **Item 28 — From practice (an expiring grant read by the periodic ratio):** A member funded by a one-time grant with an expiry was read with the ordinary periodic pace ratio, and the allocation gate kept marking it for send-back. Measured as the share consumed against the time to expiry, it was not over pace. The gate now reads such buckets by their real pace.
- **Item 28 — From practice (figures reported, no one deciding):** Routine checks reported members' pace figures, but had no column for the members' state and no one assigned to act on them; members ran over pace through several checks until the principal noticed. The member-state column and the on-the-spot decision were added in response.
- **Item 29 — From practice (short window cleared within the same morning):** The daily meeting's written procedure said that if the drafting member's short usage window was exhausted, the meeting would move to the next day's run. The principal rejected this: the meeting is held every day, and when the window is exhausted it waits for the reset and finishes the same morning. A short window clears within the meeting's cycle, so a one-time wake-up after the reset is the right handling.

- **項目28・実例（30%経過まで判定を保留したため前半の余剰を見過ごした例）**：ある職員は、期間の経過18%に対して枠の8.4%しか使っておらず、ペース比は0.47だった。しかし、期間の30%が過ぎるまでは余りを判定しない決めだったため、定例点検は「余剰なし」と報告し、余りは見過ごされた。
- **項目28・出典を特定できていない外部の報告（共有枠の明文規範と当番の名指し）**：多数のエージェントが共通の枠を使い切る実験についての外部の報告では、強制しない明文の規範は枠を個々の割り当てに分けるより成績を戻した。担当をちょうど1人に揃えたのは当番の名指しだけだった（役目を「カバーする」という約束は志願の過多を生み、名前順などの決まった順序で引き受け手を決める形では誰も就かないまま残ることが多かった）。金銭や相互の制裁の移し替えは効きが弱かった。同じ実験で、エージェントは規則を消すより足す方が速かった。この実験の割り当ては、枠の全量を分けた予約である。本項目の解決の節にある、共有の枠の箇条の職員ごとの天井とは別である。 *裏付けの扱い：この報告は特定の文献（題名・著者・年・URL）まで辿れていないため、未検証の背景として扱い、決めの根拠にはしない。明文の規範・当番の名指し・職員ごとの天井は、設計上の理由で採っている。*
- **項目28・根拠の状態（具申の発動条件）**：*責任者の求めに基づき設計上の理由で採った。発動の実地記録はまだ無い。*
- **項目28・根拠の状態（常備キューと、先に渡す相手）**：*引用できる単独の実例記録は無い。判定保留の閾値の実例と、共有枠の外部の報告は、このキューを記録していない。配分の時に渡す仕事があるようにするため、設計上の理由で足した。*
- **項目28・根拠の状態（バケット単位の判定・全バケット枯渇時のみの全体保留・主バケット逼迫時の警告と処分記録）**：*ここには引用できる単独の実例記録は無い。1つのバケットの逼迫や枯渇で別のバケットの仕事まで止めないよう、設計上の理由で足した。*
- **項目28・実例（失効つきの付与を周期のペース比で読んだ例）**：期限つきの一回限りの付与で動く職員を、通常の周期のペース比で読んだため、配分のゲートが差し戻しの対象に挙げ続けた。消化した割合を失効までの経過で割って測ると、超過ではなかった。以後、こうしたバケットは実質ペースでゲートが読む。
- **項目28・実例（数字は報告されたが、誰も決めなかった例）**：定例点検は職員のペースの数字を報告していたが、員の状態の欄も、それを受けて動く担い手も無かった。職員は責任者が気付くまで、数回の点検にわたってペースを超えて走った。これを受けて、員の状態欄とその場の判断を足した。
- **項目29・実例（短い使用枠の枯渇を翌日送りにする手順が退けられた例）**：毎日の会議の手順書には、起案担当の短い使用枠が尽きていたら翌日の回へ回す、と書いてあった。責任者はこれを退けた。会議は毎日開き、枠が尽きている時はリセットを待って、その朝のうちに仕上げる。短い枠は会議の周期の内側で戻るので、リセット直後に単発で起こし直すのが正しい扱いである。

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Stop shelf entry for limit-stopped work: [`reference/stop-shelf.md`](../stop-shelf.md)
- Handling external API/deployment rate limits: companion skill `congestion-control` ([`external-service-limits.md`](https://github.com/m15079hn/congestion-control/blob/main/reference/howto/external-service-limits.md))
