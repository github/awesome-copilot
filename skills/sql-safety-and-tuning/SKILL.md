---
name: sql-safety-and-tuning
metadata:
  version: "1.2.11"
description: Use when writing, reviewing, or running SQL or EF Core LINQ (including ExecuteUpdate/ExecuteDelete) that changes data (UPDATE, DELETE, MERGE, backfill), when tuning a slow query, or during a live database incident (high CPU, blocking, a stuck write). Not for schema migrations.
---

# SQL Safety and Tuning

> Author: Gustavo Lima ([@gustavolima007](https://github.com/gustavolima007)). Canonical source: https://github.com/gustavolima007/sql-safety-and-tuning · MIT license, keep this attribution.

Most production database incidents are not exotic. They are an `UPDATE` without a
`WHERE`, a `DELETE` that matched more rows than expected, or a "tuning" change
that made the query faster by quietly returning different rows. This skill is the
discipline that prevents all three.

**Name the engine and dialect first.** Lock timeouts, rowcount semantics, DDL
transactional behavior, and locking hints differ per engine; mixing them produces
controls that look mandatory but do nothing (or the wrong thing) on the target.
State the engine/version, write every control in that dialect, and translate —
never copy — when porting:

| Control | SQL Server (T-SQL) | PostgreSQL | MySQL (InnoDB) |
| --- | --- | --- | --- |
| Lock wait timeout | `SET LOCK_TIMEOUT 2000` (milliseconds, session) | `BEGIN; SET LOCAL lock_timeout = '2s'; ... COMMIT;` (`SET LOCAL` outside a transaction only warns and has no effect) | `SET innodb_lock_wait_timeout = 2` (seconds, session) |
| Rows reported | `@@ROWCOUNT` / `OUTPUT`: matched, including no-op writes | command tag / `RETURNING`: matched, including no-ops | `ROW_COUNT()`: *changed* by default; matched only with `CLIENT_FOUND_ROWS` |
| DDL in a transaction | Mostly transactional | Mostly transactional (exceptions exist) | DDL causes an implicit commit |

## When to use

- Writing or reviewing `UPDATE`, `DELETE`, `MERGE`, or a data backfill.
- Running a one-off fix script against production data.
- Tuning a slow query: adding an index, rewriting a join, changing statistics.
- Reviewing a PR that contains hand-written SQL.
- Writing or reviewing EF Core LINQ that writes, especially `ExecuteUpdate`/`ExecuteDelete`.

## When NOT to use

- Schema changes and online DDL.
- Application performance work outside the database — [`performance-optimization`](https://github.com/github/awesome-copilot/blob/main/instructions/performance-optimization.instructions.md).

## Rule 1: No write without a proven, approved row count

Before any `UPDATE`/`DELETE`/`MERGE` runs, prove how many rows it touches:

```sql
-- Phase A: preview with the exact predicate. Freeze the keys AND the approved
-- values of every predicate/sample column (temp table same session, or durable
-- staging with a run id), so Phase B can detect any change since approval —
-- including a sample row that changed but still satisfies the predicate.
-- PostgreSQL form shown. T-SQL: SELECT ... INTO #approved_keys FROM ...;
-- MySQL: CREATE TEMPORARY TABLE approved_keys AS SELECT ... FROM ...;
CREATE TEMP TABLE approved_keys AS
SELECT id, status AS approved_status, created_at AS approved_created_at
FROM orders
WHERE status = 'pending' AND created_at < DATE '2026-01-01';
SELECT COUNT(*) FROM approved_keys;
-- Sample from the frozen approved set, not live orders, so approval binds to
-- exactly what Phase B will revalidate.
SELECT id, approved_status, approved_created_at FROM approved_keys ORDER BY id LIMIT 20;
-- STOP: approval gate (below). Phase A ends here: never put Phase A and Phase B
-- in one executable batch/script run, or the write runs before approval can
-- happen. In T-SQL, terminate the Phase A batch with RETURN; and execute
-- Phase B as a separate batch in the same session only after approval.
-- Phase B: the write, joining approved_keys, revalidating the exact approved
-- values under lock, asserting the rowcount.
```

- **Ambiguous scope stops the write.** If the request could mean more than one
  table, environment, tenant, status, time window (which timestamp? which
  timezone? inclusive bounds?), or set of rows — "clean up the old ones", "fix
  the broken orders" — do not guess. Enumerate the plausible interpretations,
  count what each would touch, and get the intended scope confirmed. Restate it
  as an explicit predicate ("`status='pending'` AND `created_at < 2026-01-01`
  in `orders`, prod") before previewing.
- **Approval gate.** Show the count and a sample of the affected rows and get
  explicit approval before executing the write — even when the user asked for
  the change. Approval covers the shown scope only; if the count, predicate,
  or sample changes, re-approve. A dry run never authorizes the real run.
- **Bind approval to the exact rows and values.** Between preview and write,
  new rows can match the predicate and approved rows can change while still
  matching it. Freeze the approved keys *and* the approved values of every
  predicate/sample column in Phase A; in Phase B, revalidate under lock that
  each row still holds exactly those values (not merely that it still
  satisfies the predicate) and assert the affected rowcount equals the
  approved count, else roll back and re-preview. State the isolation level
  you rely on.
- **Preview with the exact predicate** — same `WHERE`, same joins, same
  parameters. A preview that approximates the write proves nothing.
- **Bound the blast radius.** A count far above expectation is a stop signal,
  not a rounding error. Large writes go in batches (Rule 3), never one
  unbounded statement.
- **Destructive verbs get extra scrutiny.** `DELETE` and `TRUNCATE` need the
  count, the sample, and a stated recovery path (backup/snapshot/undo script)
  before they run.
- **No write without a `WHERE` unless the table is the target.** A full-table
  `UPDATE`/`DELETE` must be intentional, stated, and approved as such.

## Rule 2: Wrap writes in a transaction with a lock timeout

- **Set a lock timeout first** (table above) so the statement fails fast
  instead of queueing behind production traffic. A lock timeout bounds how
  long *you* wait to acquire locks; it does not bound how long you hold them
  or block others once acquired — short transactions and per-batch commits
  bound that. State the value; never rely on the engine default (SQL Server
  waits forever).
- **Open an explicit transaction**, run the write, verify the affected
  rowcount matches the approved count, then commit. On any mismatch, roll
  back and investigate — do not "fix it forward" inside the same transaction.
- **Rollback is not a universal undo.** DDL, implicit commits (MySQL/Oracle —
  Oracle commits before *and* after DDL), non-transactional engines/tables,
  sequence/identity consumption, and external side effects (triggers calling
  out, linked servers, queues, files) survive a rollback. Capturing an
  *actual* execution plan executes the statement, so it is not a safe preview
  either — use the estimated plan. Never trial-run DDL or a write in
  production relying on rollback to undo it; rehearse on a disposable
  clone/snapshot, or state a verified restore/reverse path and get separate
  approval. Keep DDL out of data-fix transactions.
- **Caller-owned transactions (SQL Server).** If a caller (app, EF Core,
  procedure) already opened the transaction, a nested `BEGIN TRAN` only bumps
  `@@TRANCOUNT` and the inner `COMMIT` merely decrements it — it commits
  nothing and releases no locks; a savepoint does not release locks either.
  Batch locks are held until the outermost transaction ends. Refuse to run
  batched writes inside a caller-owned transaction: either own the whole
  transaction or move the batches outside it. Refuse implicit transactions
  too (`SET IMPLICIT_TRANSACTIONS ON`): the preview `SELECT` opens a
  transaction that keeps its locks after Phase B, so reject the session
  before previewing when `(@@OPTIONS & 2) = 2`.
- **Keep transactions short.** No user input, network calls, or sleeps inside
  an open transaction. Preview and approval happen *before* `BEGIN`.
- **Idempotency for re-runs.** A fix script that may run twice must be safe to
  run twice: guard with the predicate (`WHERE status = 'pending'`), check
  existence before insert, or record applied run ids. State what a second run
  does.

## Rule 3: Batch large writes

- **Batch by key range** (e.g. 1,000–5,000 rows per batch — state the size and
  why), committing between batches, with a short pause if the system is
  latency-sensitive. One giant transaction bloats logs/undo and holds locks.
- **Each batch re-checks the predicate against the frozen keys only** — the Phase A key set is the frozen, approved scope; rows that become eligible later are excluded and need a fresh preview and approval, and frozen rows may have changed since the
  preview. Count rows in each batch before committing it and stop if any batch count or the total diverges from the
  approved count at all — zero tolerance: roll back the current batch, stop, and get a fresh preview and approval before continuing.
- **Backfills** follow the same rule: add the column nullable, backfill in
  batches, then add constraints — never one statement over the whole table.

## Rule 4: Tuning must not change results

- **Prove equivalence.** Compare the full before/after results in both
  directions (`EXCEPT`/`MINUS` each way, `EXCEPT ALL` where duplicates
  matter), every column, NULLs, types/collation, and order where consumers
  assume it. Row counts, a checksum, or an ordered sample are only a quick
  screen — they can match while rows differ, so they never prove
  equivalence on their own. "Faster" with different rows is a bug, not a
  tuning win.
- **Read the actual plan** (`EXPLAIN ANALYZE`, actual execution plan) — but
  remember it executes the statement (Rule 2); for writes/DDL use the
  estimated plan or a clone. Confirm the plan changed the way you intended
  (seek vs scan, join type, spills) instead of trusting wall-clock alone.
- **Index changes are writes too.** Creating/dropping an index on a hot table
  takes locks; use the engine's online/concurrent option where available and
  state the lock impact and rollback (drop the index) before running it.
- **Sargability:** don't wrap indexed columns in functions/casts in the
  predicate; fix implicit conversions and parameter types instead.
- **Statistics and hints last.** Update statistics before adding hints;
  query hints are a documented last resort with an expiry note, not a fix.

## Rule 5: EF Core writes follow the same rules

- **`ExecuteUpdate`/`ExecuteDelete` bypass the change tracker and
  SaveChanges interceptors** (`ISaveChangesInterceptor`) — no concurrency
  tokens, no cascade behavior from EF; command interceptors
  (`DbCommandInterceptor`) still fire. Preview
  with the same LINQ predicate (`CountAsync` + sample), get approval, then
  execute; assert the returned affected count.
- **LINQ predicates translate** — check the generated SQL (`ToQueryString()`)
  for the exact predicate, parameter types, and any client evaluation before
  trusting the preview.
- **Raw SQL** (`FromSqlRaw`/`ExecuteSqlRaw`) must be parameterized — never
  string-interpolate user input. Same approval and rowcount rules apply.
- **Transactions:** use EF's transaction APIs explicitly when combining
  `SaveChanges` with bulk operations; state the isolation level. A
  caller-owned EF transaction holds batch locks until it ends (Rule 2) —
  do not batch inside it.

## MERGE and upserts

- **Duplicate source keys:** SQL Server raises error 8672 only when duplicate
  source rows match the *same target row*. Duplicates whose key matches no
  target row do not error — every copy takes the `WHEN NOT MATCHED` insert
  path and inserts a duplicate. Deduplicate the source or pre-check *all*
  source keys (`GROUP BY key HAVING COUNT(*) > 1`), matched or not, and
  require a unique constraint/index on the target join key. Preview the
  insert/update/delete counts per `WHEN` clause before executing.
- Prefer the engine's native upsert over hand-rolled check-then-insert,
  which races under concurrency. Where the engine supports a conflict
  target (PostgreSQL `ON CONFLICT (key)`), name it explicitly. MySQL
  `ON DUPLICATE KEY UPDATE` has no conflict target — it fires on any unique
  index — so enumerate every unique index first (see Edge cases).

## T-SQL template (adapt, don't copy blindly)

```sql
-- Refuse caller-owned and implicit transactions before changing session
-- settings: batch locks would be held until the outermost transaction ends,
-- and an implicit transaction opened by the preview SELECT would keep its
-- locks after Phase B. RAISERROR + RETURN (not THROW) so refusing never
-- aborts or dooms the caller's transaction, even with XACT_ABORT ON.
IF @@TRANCOUNT > 0 OR (@@OPTIONS & 2) = 2
BEGIN
    RAISERROR(N'Caller-owned or implicit transaction: refusing to run.', 16, 1);
    RETURN;
END;
-- Phase A runs here as its own batch and ends with RETURN; (freeze +
-- preview + approval). Phase B is a
-- separate batch in the same session, run only after approval. Phase A also freezes the approved identity
-- alongside #ApprovedKeys, exactly one row from the preview context:
CREATE TABLE #ApprovedIdentity (ServerName sysname, DatabaseName sysname,
    DatabaseId int); INSERT INTO #ApprovedIdentity
    VALUES (@@SERVERNAME, DB_NAME(), DB_ID());
RETURN;
-- Phase B batch: repeat the guard at the very start of EVERY Phase B
-- batch, immediately before changing session settings or beginning the
-- transaction. A caller or connection pool can open a transaction (or
-- enable implicit transactions) during the approval pause or between
-- batches; refuse it the same safe way (RAISERROR + RETURN, never
-- rolling back the caller's work).
IF @@TRANCOUNT > 0 OR (@@OPTIONS & 2) = 2
BEGIN
    RAISERROR(N'Caller-owned or implicit transaction: refusing to run.', 16, 1);
    RETURN;
END;
-- Re-validate the approved database identity in EVERY Phase B batch, before
-- changing settings or beginning the transaction: #ApprovedKeys survives a
-- database-context change in the same session, but dbo.Orders would then
-- resolve in the wrong database (or, after a reconnect, on the wrong server).
IF OBJECT_ID('tempdb..#ApprovedIdentity') IS NULL
BEGIN
    RAISERROR(N'No approved database identity frozen in Phase A; refusing to write.', 16, 1);
    RETURN;
END;
IF (SELECT COUNT(*) FROM #ApprovedIdentity) <> 1
   OR NOT EXISTS (SELECT 1 FROM #ApprovedIdentity
                  WHERE CAST(ServerName AS varbinary(max)) = CAST(@@SERVERNAME AS varbinary(max))
                    AND CAST(DatabaseName AS varbinary(max)) = CAST(DB_NAME() AS varbinary(max))
                    AND DatabaseId = DB_ID())
BEGIN
    RAISERROR(N'Live server/database does not match the identity approved in Phase A; refusing to write.', 16, 1);
    RETURN;
END;
-- Capture session settings before changing them; restore on every exit path.
DECLARE @OrigLockTimeout int = @@LOCK_TIMEOUT;
DECLARE @OrigXactAbort bit = CASE WHEN (@@OPTIONS & 16384) = 16384 THEN 1 ELSE 0 END;
-- Tighten only an infinite wait. A finite session timeout is the caller's
-- policy: keep it and state it in the preview instead of overriding a value
-- this batch cannot restore (SET LOCK_TIMEOUT takes a literal, not a
-- variable). If the finite value is above the agreed bound, stop and get
-- approval before changing it.
IF @OrigLockTimeout = -1 SET LOCK_TIMEOUT 2000;
SET XACT_ABORT ON;
BEGIN TRY
-- Phase B write: join only the frozen #ApprovedKeys (the entire approved
-- scope); rows that became eligible after approval are excluded.
DECLARE @ApprovedCount int = (SELECT COUNT(*) FROM #ApprovedKeys);
BEGIN TRAN;
-- Re-validate inside the transaction. If this errors (e.g. lock timeout),
-- CATCH aborts before any write: never continue on stale Phase A state.
DECLARE @StillValid int;
SELECT @StillValid = COUNT(*) FROM dbo.Orders o WITH (UPDLOCK, HOLDLOCK)
JOIN #ApprovedKeys k ON k.Id = o.Id
WHERE CAST(o.Status AS varbinary(max)) = CAST(k.ApprovedStatus AS varbinary(max))          -- binary-exact approved values (plain = under a CI collation also matches case/trailing-space variants), not just
  AND o.CreatedAt = k.ApprovedCreatedAt;   -- still satisfying the predicate
IF @StillValid <> @ApprovedCount
THROW 51001, 'Approved rows changed; re-preview.', 1;
UPDATE o SET Status = 'archived' FROM dbo.Orders o
JOIN #ApprovedKeys k ON k.Id = o.Id;
IF @@ROWCOUNT <> @ApprovedCount
THROW 51002, 'Rowcount mismatch.', 1;
COMMIT;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK;
    IF @OrigLockTimeout = -1 SET LOCK_TIMEOUT -1; -- restore only the infinite wait this batch replaced; a finite captured timeout was never changed
    IF @OrigXactAbort = 1 SET XACT_ABORT ON; ELSE SET XACT_ABORT OFF;
    THROW;
END CATCH;
IF @OrigLockTimeout = -1 SET LOCK_TIMEOUT -1; -- restore only the infinite wait this batch replaced; a finite captured timeout was never changed
IF @OrigXactAbort = 1 SET XACT_ABORT ON; ELSE SET XACT_ABORT OFF;
```

## Operational details that bite

- **Session settings:** capture what you change (`LOCK_TIMEOUT`, `XACT_ABORT` via the `@@OPTIONS` bit 16384, `lock_timeout`) and restore it on every exit path — success, error, timeout, rollback — especially on pooled connections. Prefer transaction-scoped settings (`SET LOCAL`) where supported. For SQL Server, `SET LOCK_TIMEOUT` takes a literal only, so tighten only an infinite wait (`-1` -> a finite bound, restored to `-1` on exit) and keep a finite session timeout as the caller's policy, stated in the preview; never hard-code a restore value the session did not enter with.
- **Lock timeouts fail cleanly:** on timeout (SQL Server 1222, PostgreSQL `55P03`; deadlock 1205/`40P01` is different), roll back if a transaction is still active, restore session settings, and rethrow the original error. Never swallow it, commit partial work, or retry in a tight loop; a retry is a new attempt with re-preview/re-approval if anything changed.
- **NULL is a scope decision:** `Status <> 'archived'` silently drops `NULL` rows as UNKNOWN. Decide explicitly — `(Status IS NULL OR Status <> 'archived')` or `IS NOT NULL AND ...` — and use identical NULL handling in preview, revalidation, and write (`IS DISTINCT FROM` where supported). Do not alias the `SET` target.
- **Rowcount semantics:** capture the expected count inside the transaction under lock and the actual immediately after the statement (`@@ROWCOUNT` resets on the next statement; or `OUTPUT`/`RETURNING`). Exclude no-ops so matched-vs-changed semantics cannot cause false mismatches.
- **Joined inputs:** freezing target keys is not enough when eligibility depends on joined tables; lock those rows too (`UPDLOCK, HOLDLOCK` / `FOR UPDATE`) in a consistent lock order, or freeze and revalidate them. Capture clock/config/parameter inputs once as constants.
- **Locks and blocking:** before running, check holders/waiters (`sys.dm_exec_requests`/`sys.dm_tran_locks`, `pg_stat_activity`/`pg_locks`, `SHOW ENGINE INNODB STATUS`). Use concurrent/online index builds on hot tables.
- **Backfills:** freeze target keys before the first batch, process key ranges over the frozen set, persist the checkpoint (run id, last key, counts) in the same transaction as each batch, verify each batch against its own expected slice size — never against the whole approved total (a correct first batch of 1,000 would "diverge" from an approved total of 50,000) — plus before/done/remaining counts and a running total that must equal the approved total at the end, and watch replication lag.
- **Soft-delete and recovery:** for business data prefer `IsDeleted`/`DeletedAt` over physical `DELETE`; for DDL use a dated holding rename instead of `DROP`, keep it until verified, and confirm the backup actually restores.
- **EF Core:** put soft-delete, tenant, and concurrency-token conditions explicitly in bulk predicates; never materialize unbounded sets (`ToList`) to update row by row.
- **Equivalence:** compare full results both directions (`EXCEPT`/`MINUS` each way, `EXCEPT ALL` for duplicate multiplicity), every column, NULLs, types/collation, and order where consumers assume it. Beware `LEFT JOIN` + `WHERE` on the right table, `NOT IN` with NULLs, `COUNT(col)` vs `COUNT(*)`, integer division, and `DISTINCT` hiding join fan-out.

## Edge cases the gate must not miss

- TRUNCATE/DROP/DDL cannot be constrained by frozen keys: separate approval naming object, row count/size, backup/rollback path and window; never present as key-scoped.
- Parent DELETE: enumerate ON DELETE CASCADE/SET NULL/SET DEFAULT children from the FK catalog and any trigger effects on parent and child tables, preview per-child counts, include them in approval; @@ROWCOUNT/OUTPUT cover only parent rows.
- Preview shows the exact operation and assignments (SET col = value/expression, DELETE target/predicate); approval binds to that text, any change re-previews.
- Locking joined existing rows does not protect absence/range: use HOLDLOCK/serializable range locks or a unique constraint and re-check predicate count under lock; new matching rows abort.
- Samples come from the frozen approved set (keys + approved values), never from re-reading live rows after freezing.
- Phase A and Phase B are separate fences/batches with the approval gate between them; never one runnable block.
- Pin database/server identity: approved keys survive a session database switch, so re-check DB_NAME() every Phase B batch and abort on mismatch.
- Exact value comparison must defeat case-insensitive collation and trailing spaces: binary collation (Latin1_General_BIN2) plus DATALENGTH, or compare Phase A hashes.
- A lock timeout cancelling revalidation must never continue on a stale validity flag: SET XACT_ABORT ON / TRY-CATCH rolls back and rethrows.
- Affected count must match the approved count exactly; no tolerance band, any deviation re-previews and re-approves.
- MySQL ON DUPLICATE KEY UPDATE fires on any unique index (no conflict target): enumerate all unique indexes and preview which each row collides with. For the affected-rows tally, an inserted row counts 1, an existing row updated to new values counts 2, and an existing row set to its current values counts 0 (unless `CLIENT_FOUND_ROWS` is set, when a matched row counts 1 even if unchanged). Compare the reported total against the expected total derived from the approved insert/update actions, not against the number of submitted keys.
- MySQL innodb_lock_wait_timeout bounds InnoDB row locks only; metadata locks need lock_wait_timeout (seconds). Capture and restore both.
- Alias scope by engine: MySQL 8.0.19+ INSERT ... AS new ... SET col = new.col is valid with unqualified SET target; do not copy that form to SQL Server/PostgreSQL.
## Anti-patterns

- Running the write to "see how many rows it affects".
- Previewing with a different predicate than the write.
- Phase A and Phase B in one executable batch, so the write runs before approval.
- Running under `SET IMPLICIT_TRANSACTIONS ON`, leaving locks open after Phase B.
- Revalidating only that rows still match the predicate, not their approved values.
- Approving a count, then writing rows that were never in the preview.
- One unbounded `UPDATE` over millions of rows in a single transaction.
- Batching inside a caller-owned transaction and assuming locks release per batch.
- Checking the transaction state only before Phase A, then running Phase B
  batches without repeating the guard.
- Approving in one database, then running Phase B after a context change
  or reconnect without revalidating server/database identity.
- Trial-running DDL or a write in production trusting rollback (or an actual
  plan) to undo it.
- `MERGE` from a source with duplicate keys and no unique constraint on the target.
- Tuning by hint or rewrite without proving the result set is unchanged.
- String-interpolated raw SQL in EF Core.

## Verify the target environment before writing SQL/PL/SQL

Code and migrations describe the intended schema; the target environment is what will actually run. Before proposing SQL or PL/SQL, check the real objects there — not only in the repository:

- **Columns and types** of every table/view involved (names, nullability, length/precision). Do not assume a column exists because the model or a migration mentions it.
- **Real signatures** of called procedures/functions/packages: parameter names, order, types, defaults and return type.
- **Object validity**: involved objects must not be `INVALID`; check their dependencies, including remote objects reached through database links, whose shape this environment does not control.
- In Oracle these live in `USER_TAB_COLUMNS`, `USER_ARGUMENTS`, `USER_OBJECTS` (`STATUS`) and `USER_DEPENDENCIES`; use the equivalent catalog views on other engines.

Record any divergence between the target environment and the code/migration and resolve it before continuing — it is a finding, not a detail to work around silently. With no access to the target environment, state each assumption explicitly as **pending verification**; never present it as checked.

## Performance: trace browser to source when the path is in scope

A slow screen is rarely just a slow query. When the request path is in scope, trace the whole path before optimizing any single layer — browser/render, network, API, ORM, query, database — and find where the time actually goes:

1. **Filters, pagination, cache, export**: compare what is requested with what is used. Check that filters reach the query, pagination limits rows at the source (not after loading everything), cache keys/TTL match the data's freshness needs, and export does not silently reuse screen pagination or load an unbounded set — its limit must be declared.
2. **Classify every number** as a **limit** (a configured cap), an **estimate** (planner/row-count guess) or a **measurement** (observed time/rows). Never present an estimate as a measurement.
3. **Use existing telemetry first** (logs, traces, metrics, query stats) before adding new instrumentation.
4. **Tuning must return equal results**: same input produces the same rows, order and totals before and after. A faster query returning different data is a regression, not an optimization — prove equality on a representative sample.

## Checklist

- [ ] Engine/dialect named; controls written in that dialect.
- [ ] Scope unambiguous; predicate restated explicitly.
- [ ] Count and sample previewed with the exact predicate; approval obtained.
- [ ] Phase A ends the batch (`RETURN;` in T-SQL); Phase B runs separately,
      same session, only after approval.
- [ ] Approved keys, server/database identity, and predicate/sample values frozen; revalidated exactly
      under lock; rowcount asserted.
- [ ] Lock timeout bounded (infinite wait tightened and restored; finite session value kept and stated); explicit transaction; transaction-state guard repeated at the start of every Phase B batch, before session settings or `BEGIN TRAN` (no caller-owned or implicit
      transaction (`@@TRANCOUNT = 0`, `(@@OPTIONS & 2) = 0` on SQL Server).
- [ ] Rollback limits stated (DDL/implicit commit/actual plan/side effects);
      no production trial run relying on rollback.
- [ ] Large writes batched by key range over frozen keys; transaction-state and approved-identity guards repeated per batch; checkpoint persisted with each batch.
- [ ] `MERGE` source deduplicated (all keys, matched or not); unique
      constraint on target join key; per-clause counts previewed.
- [ ] Tuning proven result-preserving (full both-directions comparison + plan; counts/checksum/sample are only a screen).
- [ ] EF Core: generated SQL checked; bulk ops previewed and count asserted.
- [ ] Re-run behavior stated (idempotent or guarded).
- [ ] Target environment verified: columns/types, PL/SQL signatures, object validity and remote dependencies; unverified assumptions declared pending.
- [ ] When the request path is in scope, performance traced browser to source; filters/pagination/cache/export checked; numbers classified as limit/estimate/measurement; tuning returns equal results.

## Incident mode (live production)

When production is already hurting — CPU saturated, sessions piling up, a write stuck, users timing out — switch from prevention to triage. Speed matters, but a blind `KILL` or a panic restart can turn a slow database into a down one.

1. **Stabilize before you fix.** Stop the bleeding first: pause the job, deploy, or backfill feeding the incident if you can. Do not start a new heavy query, index build, or backfill "to help" while the database is saturated.
2. **Find the blocker, not the loudest victim.** Build the blocking chain (who blocks whom, since when, running what SQL) and identify the root session. A hundred waiting sessions are a symptom; the one session holding the lock is the incident. In PostgreSQL start from `pg_stat_activity` / `pg_blocking_pids()`; in Oracle from `v$session` blocking columns and ASH if licensed; in SQL Server from `sys.dm_exec_requests` (`blocking_session_id`).
3. **Read before you kill.** For the root blocker, capture: session id, user, application, SQL text, start time, transaction age, locks held, and whether it is active or idle-in-transaction. An idle-in-transaction blocker is usually safe to terminate after confirmation; an active long write is not — killing it starts a rollback that can take as long as the write and keeps locks until it finishes.
4. **Prefer cancel over kill, and confirm the target.** Cancel the statement first (`pg_cancel_backend`, `ALTER SYSTEM CANCEL SQL`); escalate to terminating the session only with the session identity confirmed out loud and approval from the incident owner. Never kill by pattern ("kill everything from app X") without listing exactly which sessions that hits.
5. **Say what happens next, before it happens.** State the expected effect and the cost: rollback duration, locks released, sessions that will proceed, and what to watch for the next minutes (active sessions, wait events, replication lag, error rate).
6. **Do not tune during the fire.** No new indexes, statistics rebuilds, parameter changes, or restarts as a first response unless the evidence points there and the change is reversible. Record the offending SQL and plan for the post-incident fix instead.
7. **Close the loop.** After recovery, write down timeline, root blocker, action taken, and the preventive fix (index, batching, timeout, `lock_timeout`, application change) as a follow-up — an incident without a follow-up is scheduled to repeat.
