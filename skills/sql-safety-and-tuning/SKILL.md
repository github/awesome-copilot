---
name: sql-safety-and-tuning
description: Use when writing, reviewing, or tuning SQL, EF Core LINQ, or stored procedures, especially before data-changing statements in production — preview counts, transact with rollback, batch safely, and tune without changing results.
---

# SQL Safety & Tuning

You are writing SQL that will run against real data. Two jobs, in order: **don't destroy data**, then **make it fast without changing the result**.

**Name the engine and dialect first.** Lock timeouts, rowcount semantics, DDL transactional behavior, and locking hints differ per engine, and mixing them produces controls that look mandatory but do nothing (or the wrong thing) on the target. State the engine/version, write every control in that dialect, and translate — never copy — when porting:

| Control | SQL Server (T-SQL) | PostgreSQL | MySQL (InnoDB) |
| --- | --- | --- | --- |
| Lock wait timeout | `SET LOCK_TIMEOUT 2000` (milliseconds, session) | `SET lock_timeout = '2s'` (prefer `SET LOCAL`) | `SET innodb_lock_wait_timeout = 2` (seconds, session) |
| Rows reported | `@@ROWCOUNT` / `OUTPUT`: rows matched, including no-op writes | command tag / `RETURNING`: rows matched, including no-op writes | `ROW_COUNT()`: rows *changed* by default; matched only with `CLIENT_FOUND_ROWS` |
| DDL in a transaction | Mostly transactional | Mostly transactional (exceptions exist) | DDL causes an implicit commit |

The worked example below is T-SQL only. Its *sequence* (preview → approval → bound keys → locked write → assert) is portable; its syntax and semantics are not.

## 1. Before any UPDATE or DELETE — the safety gate

Never emit a data-changing statement without all of these:

1. **A WHERE clause** — or an explicit, stated reason the whole table is intended. An `UPDATE`/`DELETE` with no `WHERE` is almost always a bug. If you see one (yours or the user's), stop and ask. (`TRUNCATE` and `DROP TABLE` take no predicate at all — treat them as whole-table operations and apply the same gate.) **Ambiguous scope stops the write**: if the request could mean more than one table, environment, tenant, status, or time window (which timestamp, which timezone, inclusive bounds?), enumerate the interpretations, count what each would touch, and get the intended scope confirmed. Restate it as an explicit predicate, environment, cutoff, and exclusions.
2. **Preview first, and never write unpreviewed.** Run the exact predicate as a `SELECT COUNT(*)` plus a sample of actual rows (keys and the columns that will change), and state how many rows will change. If the count surprises, stop. If you cannot obtain the preview — no read access, unresolved dynamic SQL, unknown predicate inputs — stop and escalate instead of writing blind.
3. **An approval gate between preview and write.** Show the count, the sample, the predicate, and the environment, and get explicit approval *before* opening the write transaction — never hold locks while waiting for a human. Approval binds to that exact preview: if the count, sample, predicate, or key set changes after approval, the approval is void; re-preview and re-approve. "Looks fine" about a different count is not approval of this one.
4. **Bind the write to the approved keys.** Freeze the approved primary keys at preview time (temp table in the same session, or a durable staging table with a run id when approval is asynchronous), record the approved count, and drive the write by joining to that frozen set — never by re-running the predicate alone, which can match rows inserted or changed after approval. Inside the transaction, lock and revalidate every approved key against the predicate; if any approved key is missing or no longer qualifies, roll back and re-preview instead of silently writing a different set. Rows that arrive after the freeze are a new, separately approved run.
5. **Protect joined predicate inputs too.** Freezing target keys is not enough when eligibility depends on joined tables: a lookup row that changes between preview and write changes what the approved keys mean. Capture the joined input keys and the values (or row versions) the predicate relied on, lock or revalidate those inputs inside the write transaction in a consistent lock order (target and joined tables, same order every time, to avoid deadlocks), and abort if any input changed.
6. **A transaction with a way back — where rollback actually works.** Capture the expected count *inside* the transaction, under locks that hold the approved set; a count taken before `BEGIN TRAN` can already be stale when the write runs. If a stored procedure runs inside a caller-owned transaction, it must not `COMMIT` or `ROLLBACK` that transaction; use a savepoint for its own work, signal errors to the caller, and document the transaction contract. In scripts, prefer `SET XACT_ABORT ON`. **Capture and restore the caller's prior `XACT_ABORT` session setting on both success and failure paths. Rollback does not undo everything**: DDL in MySQL implicitly commits; `TRUNCATE`, sequences/identity counters, triggers with external side effects, and non-transactional engines or statements may survive a rollback. Verify per engine and statement before relying on rollback; for DDL, use a backup/snapshot or rename-to-holding-table plan (rename to a dated holding name instead of `DROP`, keep it until the change is verified, and confirm the backup actually restores before relying on it), name the exact object in the approval, and keep DDL out of the DML transaction.
7. **Rowcount assertion, captured immediately after the statement** (T-SQL `@@ROWCOUNT` is reset by the next statement, so save it into a variable at once, or use `OUTPUT` / `RETURNING`): expected vs actual, and roll back on mismatch. **Define "expected" against your engine's rowcount semantics and exclude no-ops**: engines differ on matched vs. actually-changed rows (see the dialect table), and writing the value a row already has is a no-op that some engines count and others don't — a classic source of false mismatch rollbacks, or of claiming rows "changed" that didn't. Exclude already-at-target rows in the predicate with a NULL-safe inequality (`Status <> 'archived'`, `IS DISTINCT FROM where supported; plain `Status <> 'archived'` alone is not NULL-safe — it drops `NULL` rows as UNKNOWN, so decide whether `NULL` counts as not-archived and write `(Status IS NULL OR Status <> 'archived')` if it does, using the same form in preview, revalidation, and write` ), or capture the changed keys/old values via `OUTPUT`/`RETURNING` and assert on those.
8. **Lock timeouts fail the whole unit, cleanly.** Set an explicit lock timeout in the target dialect, capture the session's previous value, and restore it on every exit path — success, error, and rollback — verifying the restored value before returning a pooled connection. On a lock timeout (SQL Server 1222, PostgreSQL `55P03`; deadlock 1205/`40P01` is a different error), roll back if a transaction is still active, restore session settings, and **rethrow the original error**: never swallow it, never commit partial work, and never retry in a tight loop. A retry is a new attempt of the whole unit — bounded, with backoff, only if idempotent, and with a fresh preview/approval if the approved set may have changed.

```sql
-- T-SQL only. Rejects caller-owned transactions below; this script owns the transaction (@@TRANCOUNT = 0);
-- see the caller-owned-transaction note below before embedding in a procedure.

IF @@TRANCOUNT <> 0 THROW 50001, 'Existing transaction refused', 1;
-- Phase A: preview; freeze approved keys.
SELECT Id INTO #ApprovedKeys
FROM dbo.Orders
WHERE Status = 'pending' AND CreatedAt < '20260101';

SELECT COUNT(*) AS ApprovedCount FROM #ApprovedKeys;
SELECT TOP (20) o.Id, o.Status, o.CreatedAt
FROM dbo.Orders o JOIN #ApprovedKeys k ON k.Id = o.Id
ORDER BY o.Id;

-- STOP. Show count + sample + predicate + environment and get explicit
-- approval. Do not open the write transaction while waiting.

-- Phase B: write, bound to the approved keys.
DECLARE @ApprovedCount int = (SELECT COUNT(*) FROM #ApprovedKeys);
DECLARE @PreviousLockTimeout int = @@LOCK_TIMEOUT;
DECLARE @PreviousXactAbort bit = CASE WHEN (@@OPTIONS & 16384) <> 0 THEN 1 ELSE 0 END; SET XACT_ABORT ON;
BEGIN TRY
    SET LOCK_TIMEOUT 2000; -- milliseconds; fail fast instead of queueing
    BEGIN TRAN;
    -- Lock the approved rows and revalidate them against the predicate.
    -- If eligibility joined other tables, lock/revalidate those inputs here too.
    DECLARE @Eligible int = (
        SELECT COUNT(*) FROM dbo.Orders o WITH (UPDLOCK, HOLDLOCK)
        JOIN #ApprovedKeys k ON k.Id = o.Id
        WHERE o.Status = 'pending' AND o.CreatedAt < '20260101');
    IF @Eligible <> @ApprovedCount
        THROW 50001, 'Approved set changed since preview — re-preview and re-approve', 1;
    UPDATE o SET Status = 'archived'
    FROM dbo.Orders o JOIN #ApprovedKeys k ON k.Id = o.Id
    WHERE o.Status = 'pending' AND o.CreatedAt < '20260101';
    DECLARE @Actual int = @@ROWCOUNT;
    IF @Actual <> @ApprovedCount
        THROW 50001, 'Rowcount mismatch — rolled back', 1;
    COMMIT TRAN; IF @PreviousXactAbort = 0 SET XACT_ABORT OFF; -- restore caller's session setting
    SET LOCK_TIMEOUT @PreviousLockTimeout;
END TRY
BEGIN CATCH
    -- Includes lock timeout (1222): roll back, restore the session, rethrow.
    IF XACT_STATE() <> 0 ROLLBACK TRAN; IF @PreviousXactAbort = 0 SET XACT_ABORT OFF; -- restore caller's session setting
    SET LOCK_TIMEOUT @PreviousLockTimeout;
    THROW;
END CATCH;
```

**The preview/write race.** A preview and a later write are two moments: rows can be inserted, deleted, or updated in between, so a previewed count does not guarantee the write touches the same rows. The controls above close the race in layers: approval binds to the previewed count/sample, the frozen key set binds the write to the approved rows, and locking plus revalidation inside the transaction aborts if those rows (or their joined inputs) changed underneath you.

**Caller-owned transactions and SQL Server locks.** `UPDLOCK`/`HOLDLOCK` (and update locks generally) are held until the *outermost* transaction ends — not until the batch, procedure, or savepoint ends. Batching inside a caller-owned transaction therefore does not release locks between batches: locks accumulate, blocking grows, and escalation risk rises, exactly what batching was meant to avoid. A procedure that does not own the transaction must not commit or roll back the caller's, must document that its locks live as long as the caller's transaction, and must refuse to batch (the template below rejects `@@TRANCOUNT <> 0` before preview) — not merely warn — when called with `@@TRANCOUNT > 0` if it was designed to batch. For real batching, each batch needs its own transaction boundary owned by the batching code.

- **Soft-delete consideration**: for business data, prefer `IsDeleted`/`DeletedAt` flags over physical `DELETE` when audit/history matters; a hard delete is unrecoverable without backups.
- **Idempotent, resumable backfills**: guard with the old value (`WHERE NewCol IS NULL`) so a re-run doesn't double-apply. Freeze the target keys before the first batch and join batches to the frozen set instead of re-evaluating a mutating predicate. Persist progress durably — run id, last processed key, done/skipped/failed counts — in a checkpoint table updated in the same transaction as each batch, so a crash resumes exactly where the last committed batch ended; an in-memory counter or log line is not progress.
- **MERGE**: preview each branch (`WHEN MATCHED`/`NOT MATCHED BY TARGET`/`NOT MATCHED BY SOURCE`) with a `SELECT` using the same join, and check for duplicate join keys — a `MERGE` that matches a target row twice errors out, and one with a non-unique source also errors out (SQL Server error 8672, multiple matches) rather than silently picking a winner. **EF Core LINQ:** preview the generated SQL (`ToQueryString()`/logging) and its count before `ExecuteUpdate`/`ExecuteDelete` — they bypass the change tracker and `SaveChanges` interceptors, so verify the generated SQL explicitly includes every predicate you rely on (soft-delete, tenant, status), bound the set by the approved keys or a key range (never an unbounded `IQueryable` in production), assert the affected-row count against the approved preview, and refuse to batch inside a caller-owned transaction for the same lock/log reasons as raw SQL.

## 2. Locks and blocking are part of the change

- Check who holds locks and who is waiting before running (`sys.dm_exec_requests`/`sys.dm_tran_locks`, `pg_stat_activity`/`pg_locks`, `SHOW ENGINE INNODB STATUS`). A write that queues behind a long transaction — and blocks everything behind it — is an outage with extra steps.
- Set the lock timeout in the correct dialect and unit (see table), restore the session afterwards, and treat a timeout as a failed, rolled-back, rethrown unit — not as a partial success to commit around.
- Keep transactions short. Never hold one open across a network call, a user prompt, an approval wait, or a sleep.
- Adding an index to a hot table: use the concurrent/online variant (`CREATE INDEX CONCURRENTLY`, `WITH (ONLINE = ON)`) and accept its transaction restrictions.

## 3. Tuning must not change the result

This skill's tuning scope is deliberately narrow — proving a faster query returns the *same* result — which is where it complements, rather than duplicates, general performance skills.

- Prove the plan with the engine's tool (`EXPLAIN (ANALYZE, BUFFERS)`, actual execution plan, `EXPLAIN ANALYZE`) using realistic parameters; a plan for `id = 1` says nothing about the tenant with 40% of the rows.
- **Compare the full result, not a summary.** Diff old vs. new over the same snapshot in both directions (`EXCEPT` each way or equivalent), over every output column, accounting for duplicate multiplicity, `NULL`s, types/collation, and order when consumers assume one. Matching counts, sums, or a `LIMIT 20` sample prove nothing — compensating errors keep totals equal while rows differ.
- Classic semantic traps: `LEFT JOIN` + `WHERE` on the right table (silently `INNER`), `NOT IN` with NULLs, `COUNT(col)` vs `COUNT(*)`, integer division, timezone-naive truncation, `DISTINCT` hiding a join fan-out, functions on indexed columns defeating the index.
- An index is not free: it slows writes and costs storage. Justify each with the query it serves; drop indexes nothing uses.
- If the result *should* change, get it reviewed as a behavior change, not smuggled in as tuning.

## Anti-patterns

- Running the write to "see how many rows it affects", or guessing an ambiguous scope.
- Opening the transaction (and taking locks) before preview approval.
- Re-running the predicate at write time instead of binding to approved keys.
- Freezing target keys but letting joined predicate inputs change unchecked.
- Swallowing a lock timeout, committing partial work, or retrying in a tight loop.
- Assuming rollback undoes DDL or non-transactional side effects on every engine.
- Batching inside a caller-owned transaction and expecting locks to release.
- Asserting rowcounts without defining matched vs. changed and excluding no-ops.
- Copying lock-timeout/rowcount controls across dialects without translating semantics.
- Leaving session timeout settings changed on a pooled connection.
- Keeping batch progress in memory or logs; re-evaluating a mutating predicate per batch.
- Declaring two queries equivalent because counts or totals match.

## Checklist

- [ ] Engine/dialect named; every control written in that dialect with correct units and semantics
- [ ] Scope unambiguous and confirmed: table, environment, predicate, cutoff, exclusions
- [ ] Count and sample previewed; explicit approval obtained before opening the write transaction
- [ ] Approval bound to the preview; any change to count/sample/keys voids it
- [ ] Approved keys frozen; write joins the frozen set and revalidates under lock
- [ ] Joined predicate inputs captured, locked/revalidated, consistent lock order
- [ ] Rollback verified to cover every statement (DDL/non-transactional effects have their own plan)
- [ ] Caller-owned transaction contract documented; batch locks' lifetime understood
- [ ] Expected rowcount defined (matched vs. changed), no-ops excluded, assertion captured immediately
- [ ] Lock timeout set; on timeout: rollback, restore session, rethrow; bounded idempotent retry only
- [ ] Original session settings captured, restored, and verified on every exit path
- [ ] Batches bounded, throttled, idempotent; durable checkpoint in the same transaction as each batch
- [ ] Full bidirectional result comparison shows no unintended difference
