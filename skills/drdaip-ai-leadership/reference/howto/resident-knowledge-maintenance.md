# Maintaining and Compressing Resident Knowledge Safely ／ 常駐知識の安全な圧縮・引く設計・書き換え承認

> **Standalone how-to unit (`drdaip-ai-leadership`, items 17, 18, 19, 20)** — Apply this unit on its own without adopting the rest of the method. Applies regardless of OS or agent runtime. (Terms: *principal* = human owner, *member* = AI staff, *front desk* = human-facing verifier, *line* = workstream/drafting team; full glossary in [`SKILL.md`](../../SKILL.md).)
> **独立した how_to 単位（`drdaip-ai-leadership`、項目 17・18・19・20）** — 他の単位や全体の仕組みを導入せず、この単位だけで適用できる。OS・実行環境を問わない（用語：責任者＝人間、職員＝AI、窓口＝責任者応対・検証役、系統＝業務・起案の系統。全用語は [`SKILL.md`](../../SKILL.md) を参照）。

---

## Problem you are facing ／ 直面する課題

- **Bloated always-loaded instructions:** Standing prompts and memory files grow until they crowd out working context, yet trimming them risks silently losing critical rules or causing agents to guess missing facts.
- **Stale status statements & unrecorded edits:** Syncs copy undecided discussions or misfile rules under the wrong heading; secondary summaries repeat outdated state lines without checking the source; multiple agents overwrite shared plans or resident text concurrently without approval or audit trail.

- **常駐知識の肥大と圧縮リスク**：常に読み込まれる指示や記憶が膨らんで作業文脈を圧迫するが、削ると肝心な決めを失い、AIが推測で埋める事故につながる。
- **古い状態文の転記と無記録の書き換え**：未決の議論や取り違えた見出しが同期で紛れ込んだり、正本を引き直さない古い状態文が繰り返し表示されたり、承認や記録の無い書き換え・同時改定で内容が壊れたりする。

---

## Minimum start (do only this today) ／ 最小形（今日これだけやる）

1. **One move today:** Write every new standing instruction as "1–2 sentence rule + pointer to source" (with an `as-of` timestamp on any state line), and take a rollback copy before trimming anything from resident instructions.
2. **How to check it worked:** Confirm no background essay or undated status claim enters the resident prompt today, and that every rule added links to its primary source.
3. **Skip for now:** Full four-stage compression with a frozen quiz, candidate rewrite ledgers, and scheduled unrecorded-edit detectors are needed only when you actually compress or move resident text.

1. **今日入れる1手**：今日から常駐指示へ足す項は「決め1〜2文＋正本への参照」（状態文には時点 `as-of` 付き）に限り、既存文を削る場合は必ず先に巻き戻し用の控えを取る。
2. **確かめる印**：経緯の長文や時点の無い状態文が常駐文へ増えず、足した全項目が正本へたどれることをその日の差分で確かめる。
3. **今日まだ要らないもの**：凍結クイズ付きの4段圧縮、書き換え候補台帳、無記録書き換えの定期検出は、実際に常駐文を圧縮・移設する段階まで待ってよい。

---

## Solution ／ 解決（どうするか）

### 17. Compress resident knowledge in four stages ／ 常駐知識の圧縮は4段で行う

**Principle.** When a member's resident knowledge grows too large, compress it in four stages, in this order:
1. From the full, pre-move knowledge, build a quiz of questions and answers and freeze it.
2. Build in the pull design (item 18 below): an index of the moved material and the triggers for consulting it.
3. Run the quiz in a test session that holds only the post-move resident text (the compressed text as it will stand after the move) and the pull design, and confirm a pass: a high rate of correct answers and no guessing mixed in. Running it against the full pre-move knowledge proves nothing about the pull design.
4. Move the material out in stages, re-running the quiz after each stage. Return to normal work only after the quiz has passed against the moved state.

**In practice.**
- Always keep a rollback path: a copy taken before any change, with a way to confirm it is intact (for example, a content hash or a version number).
- If the resident text already mixes superseded rules or contradictions, reconcile it against the authoritative sources — after taking the rollback copy, marking superseded lines under item 19 and putting any removal through item 20's candidate ledger and independent approval — *before* freezing the Stage 1 quiz, so stale text is not frozen as the answer key.
- Set the pass line before the quiz is run. A workable standard: score each question on the fact and on the locator (for example, 8 points for the fact and 2 for a locator someone else can follow); numbers, dates, and names must match the source exactly; an answer showing any sign of guessing scores zero and is recorded as guessing; an honest "could not pull" scores zero on the fact but is not counted as guessing. Pass only at 80% or more with zero guessing.
- Include questions that give no clue where the answer lives, so the member has to find the location itself. Sample questions and the scoring sheet: [`reference/compression-quiz.md`](../compression-quiz.md).
- Write the quiz questions so they need the moved material, not just the part that stays resident. A quiz the resident part can answer on its own proves nothing about the pull design.
- Scheduling: do not put a heavy workload right after a move. Return to normal work only after the quiz has passed against the moved state.
- The move copies verbatim. Nothing is paraphrased on the way out, so nothing is lost.

**原則**：職員の常駐知識が肥大したら、圧縮は次の4段で、この順に行う。
1. 移設前の全量から検証用のクイズ（問いと答え）を作って凍結する。
2. 引く設計（18）を組み込む。移設分の索引と、どの場面で引くかの引き金である。
3. 移設後の常駐文（移設後に残る圧縮済みの文）だけと引く設計を読み込んだ試験セッションでクイズを実測し、合格（高い正解率と推測の混入なし）を確かめる。移設前の全量に対して実測しても、引く設計の証明にはならない。
4. 段階的に移設し、段階ごとにクイズを実測し直す。通常の仕事に戻すのは、移設後の状態でクイズに合格してからとする。

**運用**：
- 巻き戻しの経路を必ず残す。適用前の控えと、それが損なわれていないことを確かめる手段（内容のハッシュや版数など）である。
- すでに新旧の矛盾や置き換わり済みの記述が常駐知識に混在している場合は、上の巻き戻し用の控えを取ったうえで、第1段のクイズ凍結に入る**前に**、下の項目 19 の印付けと項目 20 の候補台帳・独立承認を経て正本と照合・整理し、古い記述を正解として凍結しないようにする。
- 合格ラインはクイズの前に決める。実用の基準の例：各問を事実と所在で採点する（例：事実8点、他の者がたどれる所在2点）。数値・日付・名前は原本と完全一致を要する。推測の形跡がある答えは0点とし、推測混入として記録する。正直な「引けなかった」は事実点0だが、推測混入には数えない。合格は正解率80%以上かつ推測混入0件に限る。
- 答えの所在の手掛かりを与えない問いを含め、職員が自分で所在を探すようにする。問いの例と採点表は [`reference/compression-quiz.md`](../compression-quiz.md)。
- クイズの問いは、常駐に残る部分だけでは答えられず移設分を要する形にする。常駐分だけで答えられるクイズは、引く設計の証明にならない。
- 移設の直後に山場の作業を置かない。移設後の状態でクイズに合格してから通常の仕事に戻す。
- 移設は逐語の写しで行う。外へ出す時に言い換えないので、情報は失われない。

### 18. The pull design: how moved knowledge is consulted ／ 引く設計（移設分の参照作法）

**Principle.** Moved knowledge comes with an index, one entry per block, giving the topic, the period covered, the location, and trigger keywords. When a trigger fires, the member does not answer from memory; it pulls the material first and then decides.

**In practice.**
- Triggers: being asked about a past state; being about to conclude that something is absent, not done, or unconfirmed; using a number from the past; handling the context of a person or organization; answering what state a piece of work is in; preparing meeting material.
- Consult the current index each time. If you reuse a local or cached copy, first confirm that its version or content hash matches the current index.
- For large material, search for headings, times, and identifiers first, then read only the relevant range.
- When citing pulled material, give a locator that someone else can follow (such as a path or URL, the section or item, and a version or short hash) every time.
- Where the moved copy and the resident text disagree, the more recent one is the authority on current state, and the disagreement is reported. If moved copies are kept unchanged, record closures in a separate, updated closure index rather than writing back into the copies.
- A negative conclusion states the range it searched. If the material cannot be pulled, do not fill the gap by guessing. Stop at "not checked against the moved material," and report what was needed, which routes were tried, and what each returned.

Example pull index (one row per moved block; all paths, periods, and hashes are placeholders):

| Topic | Period covered | Location | Trigger keywords | Version / short hash |
|---|---|---|---|---|
| Past role and channel lineup | `<YYYY-MM>` to `<YYYY-MM>` | `<archive/roles-history.md>` | previous owner, old channel, lineup change | `v1 / <a1b2c3d>` |
| Historical pacing thresholds | `<YYYY-MM>` to `<YYYY-MM>` | `<archive/pacing-notes.md>` | pace ratio, reset window, past surplus | `v2 / <d4e5f6a>` |
| Closed incident postmortems | `<YYYY-MM>` to `<YYYY-MM>` | `<archive/incidents.md>` | past outage, recurrence, root cause | `v1 / <7890abc>` |

**原則**：移設した知識には、話題・期間・所在・引き金の語を持つ索引を、1塊1行で用意する。引き金に触れたら、記憶だけで答えず、実際に引いてから判断する。

**運用**：
- 引き金：過去の状態を問われた時、「無い・未実施・未確認」と結論する前、過去の数値を使う時、人物や組織の文脈を扱う時、用件の状態を答える時、会議の材料を作る時。
- 索引は毎回その時点のものを引く。手元の写しやキャッシュを使い回す時は、その版数か内容のハッシュが最新の索引と一致することを確かめてからにする。
- 大きな資料は、見出し・時刻・識別子で先に検索し、該当範囲だけを読む。
- 引いた内容を使う時は、毎回、他の者がたどれる所在（パスやURL、節または項目、版数かハッシュの先頭など）を添える。
- 移設した写しと常駐側が食い違えば、日付の新しい方を現在の状態の正とし、食い違いを報告する。写しを更新しない設計にした場合は、閉じた事実を写しへ書き戻さず、別に更新する閉じ印の索引へ記録する。
- 否定の結論には当たった範囲を書く。引けなかった時は推測で埋めず、「移設分は未照合」で止め、要った所在、試した経路と各応答を返す。

移設分の索引の例（1塊1行。所在・期間・ハッシュは全て差し込み口）：

| 話題 | 期間 | 所在 | 引き金の語 | 版数／ハッシュ先頭 |
|---|---|---|---|---|
| 過去の役割と監督の場の変遷 | `<YYYY-MM>`〜`<YYYY-MM>` | `<archive/roles-history.md>` | 旧担当、旧宛先、布陣変更 | `v1 / <a1b2c3d>` |
| 過去のペース閾値 | `<YYYY-MM>`〜`<YYYY-MM>` | `<archive/pacing-notes.md>` | ペース比、リセット窓、過去余剰 | `v2 / <d4e5f6a>` |
| 閉じ済みの障害振り返り | `<YYYY-MM>`〜`<YYYY-MM>` | `<archive/incidents.md>` | 過去障害、再発、根本原因 | `v1 / <7890abc>` |

### 19. Resident entries hold only the rule and a pointer ／ 常駐へ書く項は「決めと参照だけ」

**Principle.** A new resident entry is written, from the start, as one or two sentences stating the rule plus a pointer to its authoritative source. Background, numbers, and examples belong in the source (daily logs, case folders, procedures), not in the resident text.

**In practice.**
- When knowledge is synced into resident text, periodically or on demand, carry decided rules only. Discussions that have not concluded stay out.
- Every line in a sync must cite where it came from (the heading and time of the log entry). A line with no source cannot be verified and is treated that way.
- Where a sync or catch-up job works in bounded runs (for example, the oldest few sources per run and a fixed time window from each source's last point), check that the bounds do not freeze the whole. With fixed bounds, the sources furthest behind take every run and the overall high-water mark barely moves. While any source lags by more than a set threshold, switch to a catch-up mode with a wider window, and return to the normal bounds once every source is within it. Track the overall mark, not only per-run success: every run can succeed while the mark stays put.
- Treat a carry-over (a source a run left unprocessed) as a failure to be recorded, not as ordinary backlog. Escalate by how far behind it is: past a first lag threshold, raise an alarm; past a second, open a failure entry ([`failure-collection-and-review.md`](failure-collection-and-review.md)). Judge completion by the overall mark: every source covered to within a set lag of the present, held for a set period.
- Take the list of sources afresh from the live listing at every run, not from a fixed roster. A source present in the live listing but absent from the sync's own records is registered automatically. Sources deliberately left out stay in the records as exclusion rows with their reason, so that "left out on purpose" can be told apart from "never seen."
- Keep what members learn from outside study in a separate, non-resident library; the resident text holds at most a pointer to it. Every learning entry carries a required "return to" field: the task, unit, or member it is meant to improve. Record when it was delivered there; an entry with no delivery has not yet paid off. Triage cheaply, from the entry point and the title, before reading in depth. Lower the priority of material the team already knows accurately; raise it for known gaps and the area around them; keep a separate allowance for basic study whose use cannot be predicted; and allow re-reading known material only to gain a different viewpoint, such as the view of someone teaching it. Put a watcher on the absence of the expected signal: a stretch with neither new learning nor any delivered return raises an alarm (the missing-self check in [`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md)).
- Record candidates that were not taken in, not only those that were. Each rejection carries two required fields: the reason, and a similarity key, a short normalized statement of what the candidate proposes (the mechanism, and the problem it addresses) that lets a later candidate of the same kind be matched. When a new candidate is created, match it against the rejection record by that key. A match stops the candidate by machine unless it states what has changed since the rejection (new evidence, or a premise that no longer holds). The same record serves the declines in the difference ledger of [`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md).
- Any statement of state written into a secondary record (a summary, a status board, a sync line, meeting material, a note in a ledger) carries its as-of: the time it was true and the source it was read from. Adding the as-of is the writer's duty; a state line without one is incomplete. Whoever uses the line re-reads the authoritative source at the time of use. A state line that no longer matches the source is not repeated, displayed, or read aloud; it is corrected or dropped. This applies to material prepared for meetings and delegations as much as to reports. Saving or neatly copying a line is not checking it.
- Keep the working ledger of a task outside any member's conversation, so that it survives when a conversation is compressed or restarted. In it, mark each fact as established, to be investigated, derived, or assumed, and never let an assumed fact be read as established.
- A status display (a board, a meeting feed, a dashboard) passes only when every panel on it is current. A display where some figures are fresh and others are not is unfinished, because the reader cannot tell which is which. Have the script that builds the display re-derive every figure from primary sources (run records, the files themselves, live measurements) on each refresh, and stamp each panel with its own as-of; do not depend on someone refreshing it by hand. Mark any panel whose as-of is older than a set multiple of its refresh interval as stale, in the display itself. Lead with a one-line gist and fold the details beneath it: a display too dense to read goes unread, however complete it is.
- Hold a decision's conditions in one place only. Resident text, job bodies, and procedures state the rule and point to the checker that judges it; they do not restate its thresholds or windows. A restated condition is a second live version that the next revision will miss (see also the loop in [`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md)).
- When a rule is superseded, mark the old entry with what replaced it and when, rather than leaving two live versions side by side.
- When a sync touches an entry that still points to old locations, update that pointer then and there. Do not wait for a separate bulk rewrite.

**原則**：常駐知識へ新しい項を書く時は、書く時点から「決め1〜2文と正本への参照」の形に限る。経緯・数値・実例は正本（日次の記録・案件のフォルダ・手順書）に置き、常駐には置かない。

**運用**：
- 常駐へ知識を同期する時は、定期か随時かを問わず、決まった決めだけを運ぶ。結論の出ていない議論は入れない。
- 同期の各行には出典（記録の見出しと時刻）を必須にする。出典の無い行は照合できない行として扱う。
- 同期や追いつきの処理を1回ごとの範囲上限つきで回す場合（例：1回あたり古い順に数件の対象、各対象の到達点から一定の時間窓まで）は、上限が全体を止めていないかを確かめる。上限が固定だと、最も遅れた対象が毎回の選択を占め、全体の到達点がほとんど進まない。遅れが閾値を超えた対象が残る間は、時間窓を広げた追いつき期間に切り替え、全ての対象が閾値の内側に戻ったら通常の上限へ戻す。見るのは各回の成否だけでなく全体の到達点である。全ての回が成功していても、到達点が動かないことがある。
- 繰り越し（ある回が処理しないまま残した対象）は、通常の積み残しではなく、記帳する失敗として扱う。遅れの大きさで段階を上げる。1つ目の閾値を超えたら警報を出し、2つ目を超えたら失敗の行を開く（[`failure-collection-and-review.md`](failure-collection-and-review.md)）。完了は全体の到達点で判定する。全ての対象が、現在から決めた遅れの内側まで処理され、それが決めた期間続くことである。
- 対象の一覧は、固定の名簿でなく、毎回の実行で実際の一覧から取り直す。実際の一覧にあって同期の記録に無い対象は、自動で登録する。意図して外す対象は、理由を付けた除外の行として記録に残す。「意図して外した」と「一度も見ていない」を見分けられるようにするためである。
- 外部の学習で得たものは、常駐の文ではなく、常駐しない別の蓄積の置き場に置く。常駐の文に置くのは、せいぜいそこへの参照である。学習の各項には「還元先」の欄を必須にする。その学習で良くしたいタスク・単位・職員である。還元先へ届けた時刻も記録する。届けた記録の無い項は、まだ役に立っていない。仕分けは、深く読む前に、入口と題名の軽い材料で安く行う。既に正確に知っている内容は優先を下げる。既知の穴とその周辺は上げる。応用を予期できない基礎の学習には、別の枠を守る。既知の内容の読み直しは、教える側の目線のような別の視点を取りに行く時だけ認める。来るはずの信号が来ないことに見張りを置く。新しい学習も還元の届けも無い期間が続けば警報とする（[`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md) の missing-self 型）。
- 取り込んだ候補だけでなく、取り込まなかった候補も記録する。否決の各行は、2つの欄を必須とする。理由と、同類判定のキーである。キーは、その候補が何を提案するか（仕組みと、それが当たる問題）を短く正規化した文で、後の同類の候補と照らせる形にする。新しい候補を作る時は、このキーで否決の記録と照合する。一致した候補は、否決の後に何が変わったか（新しい根拠、成り立たなくなった前提）を書かない限り、機械で止める。同じ記録は、[`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md) の差分台帳の「理由を付けて見送る」にも使う。
- 二次の記録（要約・稼働の表示・同期の行・会議の材料・台帳の注記）に状態を書く時は、その状態が正しかった時点と、読み取った出典（as-of）を付ける。as-of を付けるのは書く側の義務であり、付いていない状態文は未完成である。使う側は、使う時点で正本を引き直す。正本と一致しない状態文は、出さない・表示しない・読み上げない。直すか落とす。報告だけでなく、会議や委嘱のために作る材料にも同じく当てる。保存や清書は検証ではない。
- 仕事の作業台帳は、どの職員の会話の中にも置かず、会話の外に置く。会話が圧縮されても、始め直されても残るようにするためである。台帳の事実には、確定・要調査・導出・推測の別を付ける。推測を確定として読ませない。
- 状態の表示（掲示・会議の材料の面・ダッシュボード）は、全ての面が最新であることを合格の線とする。一部の数字だけが新しい表示は、どれが新しいかを読み手が見分けられないため、未完として扱う。表示を作る台本が、更新のたびに全ての数字を一次資料（実行の記録・ファイルの実物・実測）から付け直し、面ごとに as-of を付ける。人手で毎回付け直す形に頼らない。as-of が更新間隔の一定倍数より古い面は、表示の上で「古い」と分かる形にする。先頭に要旨1行を置き、詳細はその下に折り畳む。読む気の失せる密な表示は、中身が揃っていても読まれない。
- 決めの条件は1か所にだけ持つ。常駐の文・ジョブの本文・手順は、決めを述べ、それを判定する検査器を指すだけにし、閾値や窓を言い直さない。言い直した条件は、次の改定が取りこぼす2つ目の生きた版になる（[`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md) の循環も参照）。
- 決めが置き換わったら、古い項に「何に、いつ置き換わったか」を記し、生きた版を2つ並べない。
- 同期で触れた項に古い所在への参照が残っていれば、一括の書き換えを待たず、その場で直す。

### 20. A candidate ledger and approval rules for rewrites ／ 書き換え候補の台帳と承認要件

**Principle.** Proposed rewrites of resident knowledge are managed in a ledger that tracks each candidate through `proposed`, `approved`, `applied`, and `verified`. A detector for unrecorded rewrites is placed alongside it. Approval requirements depend on the kind of rewrite.

**In practice.**
- Ordinary additions and updates need a check against primary material and approval by a member other than the one who drafted the candidate (for example, the verifier, the front desk, or the owner of the knowledge concerned).
- Deletions, moves (anything that removes information from the resident text), and structural reordering also require explicit prior approval from an approver independent of the line that drafted the rewrite. In a small team, that can be the principal or an independent verifier.
- Run the unrecorded-rewrite detector on a schedule. A rewrite with no ledger entry is reported and either recorded after the fact or rolled back.
- A member's core document (the always-loaded text that sets its stance and principles, as distinct from procedural rules) is rewritten under a stricter gate, in addition to the candidate ledger and approval rules above. Put "rewrite the core document?" on every regular meeting's agenda with "no change" as the default answer. Rewrite only when a threshold is met: the same type of failure has occurred in more than one line of work and the existing procedures did not stop it, or the principal's strong correction is about stance rather than procedure. When a rewrite goes ahead, all of the following are required: a backup of the current text, the diff, approval by an independent member on a different model family than the drafter (or, where only one family is available, an independent member or persona in a separate session; item 2, [`verification-and-reporting.md`](verification-and-reporting.md)), and a one-line report to the principal. Limit core rewrites to a small fixed number per day (for example, one), and check after a fixed number of days whether the targeted failure has recurred. The default is "no change" because a rewrite of the core can break the member it is meant to correct.
- Serialize revisions of any shared ledger or plan: one member revises at a time, and the next revision starts from the result of the previous one.

**原則**：常駐の書き換え候補は、候補・承認・適用・検証の状態を持つ台帳で管理し、無記録の書き換えを検出する仕組みを対に置く。承認要件は書き換えの種類で分ける。

**運用**：
- 通常の追加・更新の候補は、一次資料との照合に加え、候補を起案した職員以外の承認（検証役・窓口・その知識の持ち主など）を要する。
- 削除・移設（常駐から情報が消えるもの）と構造の並べ替えは、さらに、当該の起案系統とは独立した承認者による事前の明示の承認を必須とする。小規模な組織では、責任者か独立した検証役がこれを担ってよい。
- 無記録の書き換えの検出は定期で回す。台帳に無い書き換えは報告し、事後に記録するか巻き戻す。
- 職員の中核の文書（姿勢と原則を定める常時読み込みの文。手続きの決めとは別）は、上の候補台帳と承認要件に加えて、より厳しい関門の下で書き換える。定例の会議の毎回の議題に「中核の文書を書き換えるか」を置き、既定の答えを「変更なし」とする。書き換えるのは、閾値に当たった時だけである。同じ型の失敗が複数の業務系統で起き、既存の手続きで止まらなかった時、または責任者の強い訂正が手続きではなく姿勢の層に向いている時である。書き換える時は、現行の文の控え、差分、起案者と別のモデル系統の独立した職員による承認（1系統しか使えない環境では、別セッションの独立した職員かペルソナ。項目2、[`verification-and-reporting.md`](verification-and-reporting.md)）、責任者への1行の報告を全て必須とする。中核の書き換えは1日あたり少数の決まった件数（例：1件）までとし、決まった日数の後に、狙った失敗が再発していないかを点検する。既定を「変更なし」に置くのは、中核の書き換えが、直したい職員そのものを壊しうるからである。
- 共有の台帳や計画の改定は、1つずつ順に行う。1回に1者が改定し、次の改定は前の改定の結果から始める。

---

## Why it works (Evidence from practice) ／ なぜ効くか（実地の裏付け）

- **Item 17 — From practice (heavy workload before quiz pass could not be trusted):** After a large move of one member's resident knowledge, a batch of thirty professional judgments was drafted in the window after the move but before the pull design was wired in and the quiz had passed. At the principal's request the batch was re-checked against the source records, and three of the thirty conclusions changed. The causes found were an error in the prepared material and a rule clause missing from the instruction, so the move itself was not shown to be the cause; but work done in that window could not be trusted without a re-check. The principal then set the rule: no heavy workload right after a move until the quiz has passed.
- **Item 18 — From practice (0/10 with zero guessing proved fail-safe pull design):** The first quiz after a move scored zero of ten: the member's session lacked permission to run the fetch for the moved material. All ten answers said "could not pull," and none guessed. Once the permission was wired in, a rerun of the same quiz and a second round both scored 100% with no guessing, every answer citing its location. The zero was the pull design failing safe.
- **Item 19 — From practice (misfiled sync caught only by checking the log):** A sync carried a decision about unattended login for one job under the heading of a different job. The receiving member caught it only by checking the line against the log. Since then, every sync line must cite the log heading and time it came from.
- **Item 19 — From practice (every run succeeded, the overall mark did not move):** A job that copies conversation diffs into a shared knowledge store took the oldest few channels per run and only a few hours of each. Every run succeeded, yet the overall coverage mark stayed days behind, because the lagging channels took every run. A catch-up mode with a wider window now applies while any channel lags far behind, and the overall mark is followed at the routine check.
- **Item 19 — From practice (a board fresh in parts):** A status board for meetings was refreshed only in part: some figures were current while others were days old. The principal ruled that nothing short of every panel being current was acceptable, and separately judged the board too wordy to read. Re-deriving every panel by script, a per-panel as-of, a stale mark, and a one-line gist followed from these two points.
- **Item 19 — Evidence status (outside study kept out of resident text):** *No standalone incident is cited for the non-resident learning library, the required "return to" field, the triage order, or the alarm on a stretch with neither new learning nor a delivered return. Added on design grounds. The alarm uses the missing-self check defined in [`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md).*
- **Item 19 — Evidence status (rejection record and similarity key):** *No standalone incident is cited. Added on design grounds: without the reason and a matching key, a rejected idea returns under a new wording and costs a second review.*
- **Item 19 — From practice (fixed bounds and a fixed roster):** A catch-up job that processed a fixed number of sources per run kept carrying some sources over from run to run, and a channel added after its roster was written was not covered at all until it was found by hand. Carry-overs are now counted as failures with staged alarms, and the roster is rebuilt from the live listing each run.
- **Item 20 — Evidence status (no internal incident; outside report, source not identified):** *No standalone internal `From practice` incident is recorded for item 20; it is adopted on design grounds.* An outside report described experiments in which every agent revised a shared plan at once while watching it: goal attainment fell well below that of agents working in isolation, and recovered when agents revised one at a time; simultaneous revisers each corrected only part of the gap they saw, overshooting remained, and showing the team total did not stop it. *That report could not be traced to a specific publication (title, authors, year, URL), so it is unverified background, not a basis for the rule.*

- **項目17・実例（クイズ合格前の窓で行った山場の作業が再点検なしに信用できなかった例）**：ある職員の常駐知識を大きく移設した後、引く設計の組み込みとクイズの合格の前の窓で、専門的な判定30件をまとめて起案した。責任者の求めで原本の記録と照らして再点検すると、30件のうち3件の結論が変わった。見つかった原因は、用意した材料の誤りと、指示に載っていなかった規程の条項であり、移設そのものが原因だとは示されていない。しかし、その窓で作った仕事は、再点検なしには信用できなかった。責任者はここで、移設の直後はクイズに合格するまで山場の作業を置かない、と決めた。
- **項目18・実例（初回0/10点・推測0件→配線後100%で安全側の倒れ方を実証）**：移設後の最初のクイズは10問中0問の正解だった。職員のセッションに、移設分を取得する権限が無かったためである。10問とも「引けなかった」と答え、推測は1問も無かった。権限を配線した後は、同じクイズの再実施も第2ラウンドも正解率100%・推測0件で、全ての答えに所在が添えられていた。0点は、引く設計が安全側に倒れた結果である。
- **項目19・実例（同期での見出し取り違えをログ照合で拾った例）**：同期の材料で、ある仕事の無人ログインについての決めが、別の仕事の見出しの下に入っていた。受け取った職員が記録と照らして初めて気付いた。以後、同期の各行には、出典となる記録の見出しと時刻を必須とする。
- **項目19・実例（全ての回が成功し、全体の到達点が動かなかった例）**：会話の差分を共有の知識置き場へ写す処理は、1回ごとに古い順の数個の場を、それぞれ数時間分だけ扱っていた。各回は全て成功したが、全体の到達点は数日遅れたままだった。遅れた場が毎回の選択を占めていたためである。以後、大きく遅れた場が残る間は時間窓を広げた追いつき期間とし、全体の到達点は定例点検で追う。
- **項目19・実例（一部だけ新しい掲示）**：会議用の状態の掲示が一部だけ付け直され、ある数字は最新、別の数字は数日前のままだった。責任者は、全ての面が最新でなければ認めないと決め、別に、文字が多すぎて読む気が失せるとも評した。台本による全面の付け直し、面ごとの as-of、「古い」の印、要旨1行は、この2点から来ている。
- **項目19・根拠の状態（外部学習を常駐に置かない）**：*常駐しない学習の置き場、必須の還元先、仕分けの順、新しい学習も還元も無い期間の警報に、引用できる単独の実例は無い。設計上の理由で足した。警報は [`evolving-and-retiring-rules.md`](evolving-and-retiring-rules.md) の missing-self 型を使う。*
- **項目19・根拠の状態（否決の記録と同類判定のキー）**：*引用できる単独の実例は無い。理由と照合のキーが無いと、否決した案が言い換えで戻り、二度目の検討を費やすため、設計上の理由で足した。*
- **項目19・実例（固定の上限と固定の名簿）**：1回あたり決まった数の対象だけを処理する追いつきの処理が、一部の対象を回から回へ繰り越し続けた。名簿を書いた後に足された場は、手で見つかるまで全く処理されていなかった。以後、繰り越しは段階つきの警報とともに失敗として数え、名簿は毎回実際の一覧から作り直す。
- **項目20・裏付けの扱い（内部実例なし・出典を特定できていない外部の報告）**：*項目20には引用できる単独の内部実例記録は無い。設計上の理由で採った。* 全員が共有の計画を見ながら同時に改定した実験について、隔離した場合より目標の達成が大きく下がり、1つずつ改定させると戻った、同時に改定した側は見えた差の一部しか直さず行き過ぎが残り、チーム合計の表示だけでは止まらなかった、とする外部の報告がある。*この報告は特定の文献（題名・著者・年・URL）まで辿れていないため、未検証の背景として扱い、決めの根拠にはしない。*

---

## Ready-to-use templates & related pointers (optional) ／ 任意で使える雛形・関連参照

- Compression quiz scoring sheet & sample questions: [`reference/compression-quiz.md`](../compression-quiz.md)
- Single-file ledger entries for `rewrite` and `closure`: [`reference/single-file-ledger.md`](../single-file-ledger.md)
