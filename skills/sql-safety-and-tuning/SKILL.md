---
name: sql-safety-and-tuning
metadata:
  version: "1.1.3"
description: Use when writing, reviewing, or tuning SQL, EF Core LINQ, or stored procedures, especially before data-changing statements in production — preview counts, approval-gated writes, batch safely, and tune without changing results.
---

# SQL Safety & Tuning

You are writing SQL that will run against real data. Two jobs, in order: **don't destroy data**, then **make it fast without changing the result**.

**Name the engine and dialect first.** Lock timeouts, rowcount semantics, DDL transactional behavior, and locking hints differ per engine, and mixing them produces controls that look mandatory but do nothing (or the wrong thing) on the target. State the engine/version, write every control in that dialect, and translate — never copy — when porting:

| Control | SQL Server (T-SQL) | PostgreSQL | MySQL (InnoDB) |
| --- | --- | --- | --- |
| Lock wait timeout | `SET LOCK_TIMEOUT 2000` (milliseconds, session) | `SET lock_timeout = '2s'` (prefer `SET LOCAL`) | `SET innodb_lock_wait_timeout = 2` (seconds, session) ; that bounds InnoDB row-lock waits only, not metadata locks - also set MySQL lock_wait_timeout (seconds) for metadata-lock waits, capturing and restoring both|
| Rows reported | `@@ROWCOUNT` / `OUTPUT`: rows matched, including no-op writes | command tag / `RETURNING`: rows matched, including no-ops | `ROW_COUNT()`: rows *changed* by default; matched only with `CLIENT_FOUND_ROWS` |
| DDL in a transaction | Mostly transactional | Mostly transactional (exceptions exist) | DDL causes an implicit commit |

The worked example below is T-SQL only. Its *sequence* (preview → approval → bound keys and values → locked write → assert) is portable; its syntax and semantics are not.

## 1. Before any UPDATE or DELETE — the safety gate

Never emit a data-changing statement without all of these:

1. **A WHERE clause** — or an explicit, stated reason the whole table is intended. An `UPDATE`/`DELETE` with no `WHERE` is almost always a bug. If you see one (yours or the user's), stop and ask. (`TRUNCATE` and `DROP TABLE` take no predicate at all — treat them as whole-table operations and apply the same gate.) **Ambiguous scope stops the write**: if the request could mean more than one table, environment, tenant, status, or time window (which timestamp, which timezone, inclusive bounds?), enumerate the interpretations, count what each would touch, and get the intended scope confirmed. Restate it as an explicit predicate, environment, cutoff, and exclusions.
   TRUNCATE, DROP and other DDL cannot be constrained by the frozen-key gate at all: never present them as key-scoped. They need separate approval naming the exact object, its row count/size, the backup or rollback path, and the maintenance window.
2. **Preview first, and never write unpreviewed.** Run the exact predicate as a `SELECT COUNT(*)` plus a sample of actual rows (keys and the columns that will change), and state how many rows will change. If the count surprises, stop. If you cannot obtain the preview — no read access, unresolved dynamic SQL, unknown predicate inputs — stop and escalate instead of writing blind.
   For a parent DELETE, enumerate child tables with ON DELETE CASCADE/SET NULL/SET DEFAULT from the FK catalog and any trigger effects on the parent and child tables, preview the affected count per child table, and include those children in the approval: @@ROWCOUNT/OUTPUT report only the parent rows, so verify child effects separately after the write.
3. **An approval gate between preview and write.** Show the count, the sample, the predicate, and the target environment, then wait for explicit human approval — *even when the user asked for the change*. The approved sample is part of the contract: freeze its values (item 4) so a sample row that changes before the write aborts it, even if it still satisfies the predicate. A dry run never authorizes the real run, and approval covers only what was shown: if the count, predicate, sample, or environment changes, re-preview and re-approve. **Terminate Phase A so it cannot fall through into Phase B**: in T-SQL end the Phase A batch with `RETURN;` and execute Phase B as a separate batch in the same session only after approval. Never deliver Phase A and Phase B as one executable batch/script run.
   The preview must show the intended operation and the exact proposed assignments (SET col = value/expression, or the DELETE target and predicate), not just a count and sample. Approval binds to that exact text; changing any assignment or predicate requires a fresh preview and approval.
4. **Bind the write to the approved keys and values.** Freeze the approved primary keys *and* the approved values of every predicate/sample column at preview time (temp table in the same session, or a durable staging table with a run id), join the write to them, and revalidate under lock that each row still holds exactly those values — not merely that it still satisfies the predicate. Any drift aborts the write and forces a re-preview. If the write must run in a new session, use durable staging, not a temp table.
5. **Protect joined predicate inputs too.** Freezing target keys is not enough when eligibility depends on another table: lock the rows the predicate reads in *every* joined table (`UPDLOCK, HOLDLOCK` in T-SQL; `SELECT ... FOR UPDATE` in PostgreSQL/MySQL), or freeze and revalidate those inputs as well. And mind predicate inputs that locks don't freeze — clock-derived cutoffs, parameters, and configuration values must be captured once as constants before preview and reused unchanged in the write.
   Locking the joined existing rows does not protect absence or a range: a concurrent insert can still add a newly matching row. Where the predicate itself must stay stable, use range protection (HOLDLOCK/serializable key-range locks, or a unique constraint) and re-check the predicate count under lock in Phase B; any new matching row aborts for re-approval.
6. **A transaction with a way back — where rollback actually works.** Capture the expected count *inside* the transaction from the frozen keys, assert the statement's affected-row count equals it, and roll back on any mismatch. But rollback is not a universal undo: DDL, implicit commits (MySQL; Oracle commits before *and* after DDL), non-transactional engines/tables, sequence/identity consumption, and external side effects (triggers calling out, linked servers, queues, files) survive it. Capturing an *actual* execution plan executes the statement, so it is not a safe preview either — use the estimated plan. Never trial-run DDL or a write in production relying on rollback to undo it; rehearse on a disposable clone/snapshot, or state a verified restore/reverse path and get separate approval. Keep DDL out of data-fix transactions. For large writes, batch instead of one giant transaction (section 3).
7. **A lock timeout.** Set it before the write and state the value — SQL Server's default waits forever. A blocked write should fail fast, not queue behind (or block) production traffic.
8. **No caller-owned or implicit transaction.** If a caller (app, EF Core, procedure) already opened the transaction, a nested `BEGIN TRAN` only bumps `@@TRANCOUNT` and the inner `COMMIT` merely decrements it — it commits nothing and releases no locks; a savepoint does not release locks either. Batch locks are held until the outermost transaction ends, so refuse to run batched writes inside a caller-owned transaction: either own the whole transaction or move the batches outside it. Refuse implicit transactions too: under `SET IMPLICIT_TRANSACTIONS ON` the preview `SELECT` opens a transaction that keeps its locks after Phase B, so reject the session before previewing when `(@@OPTIONS & 2) = 2`, and re-check both guards at the start of Phase B.

```sql
-- ===== Phase A: preview and freeze (run this batch alone) =====
SET LOCK_TIMEOUT 2000;
-- Refuse caller-owned and implicit transactions: batch locks would be held
-- until the outermost transaction ends, and an implicit transaction opened by
-- the preview SELECT would keep its locks after Phase B.
IF @@TRANCOUNT > 0 OR (@@OPTIONS & 2) = 2
    THROW 51000, 'Caller-owned or implicit transaction: refusing to run.', 1;
DECLARE @Cutoff datetime2 = '2026-01-01';
-- Freeze keys AND the approved predicate/sample values, so Phase B detects any
-- change since approval — including a sample row that changed but still
-- satisfies the predicate.
SELECT Id, Status AS ApprovedStatus, CreatedAt AS ApprovedCreatedAt
INTO #ApprovedKeys
FROM dbo.Orders
WHERE Status = 'pending' AND CreatedAt < @Cutoff;
SELECT COUNT(*) AS ApprovedCount FROM #ApprovedKeys;
SELECT TOP (20) k.Id, k.ApprovedStatus AS ApprovedStatus  -- sample from the frozen set; never re-read live rows for the sample
FROM dbo.Orders o JOIN #ApprovedKeys k ON k.Id = o.Id
ORDER BY o.Id;
-- STOP: show count + sample, wait for explicit approval. RETURN ends this
```

**Approval gate:** stop here. Show the preview above and get explicit approval for the exact operation and assignments. Only then run Phase B, as its own separate batch/fence:

```sql
-- batch so execution cannot fall through into Phase B before approval.
RETURN;
-- ===== Phase B: execute separately, same session, only after approval =====
IF @@TRANCOUNT > 0 OR (@@OPTIONS & 2) = 2
    THROW 51000, 'Caller-owned or implicit transaction: refusing to run.', 1;
-- Pin the database: #ApprovedKeys survives a session database switch, so re-check DB_NAME() and server identity at the start of every Phase B batch and abort if either differs from Phase A; never rely on the session current database.
DECLARE @ApprovedCount int = (SELECT COUNT(*) FROM #ApprovedKeys);
SET XACT_ABORT ON;  -- any error (incl. lock timeout) rolls back instead of continuing
BEGIN TRAN;
DECLARE @StillValid int;
SELECT @StillValid = COUNT(*)
FROM dbo.Orders o WITH (UPDLOCK, HOLDLOCK)
JOIN #ApprovedKeys k ON k.Id = o.Id
WHERE o.Status = k.ApprovedStatus          -- exact approved values, not just
-- Compare approved values exactly: a case-insensitive collation treats ABC = abc (and trailing spaces) as equal. For strings compare with a binary collation (e.g. COLLATE Latin1_General_BIN2) plus DATALENGTH, or hash the approved values in Phase A and compare hashes.
  AND o.CreatedAt = k.ApprovedCreatedAt;   -- still satisfying the predicate
IF @StillValid <> @ApprovedCount
BEGIN ROLLBACK; THROW 51001, 'Approved rows changed; re-preview.', 1; END
UPDATE o SET o.Status = 'archived'
FROM dbo.Orders o JOIN #ApprovedKeys k ON k.Id = o.Id;
IF @@ROWCOUNT <> @ApprovedCount
BEGIN ROLLBACK; THROW 51002, 'Rowcount mismatch.', 1; END
COMMIT;
-- If a lock timeout or any error cancels revalidation, never continue with a stale @StillValid: SET XACT_ABORT ON in Phase B rolls the transaction back on error, so the write never runs on an unvalidated set.
```

## 2. Tuning a slow query

**Prove the rewrite returns the same rows** before claiming a speedup: compare row counts plus a checksum or an ordered sample of both versions. A faster query that returns different data is a bug, not an optimization.

- **Get the actual execution plan** (`EXPLAIN ANALYZE` / actual plan) — but remember it executes the statement (item 6); for writes/DDL use the estimated plan or a clone. For reads, find the expensive operator (scan, sort, spill, key lookup) before changing anything; don't guess.
- **Sargability:** don't wrap indexed columns in functions or casts (`WHERE YEAR(created_at) = 2026` → range predicate). Fix implicit conversions and parameter types instead of casting the column.
- **Index changes are writes too:** creating/dropping an index on a hot table takes locks. Use the engine's online/concurrent option where available, and state the lock impact and the rollback (drop the index) before running it.
- **Statistics and hints last:** update statistics before adding query hints; hints are a documented last resort with an expiry note, not a fix.

## 3. Large writes and backfills — batch by key

- **Batch by key range** (e.g. 1,000–5,000 rows per batch — state the size and why), committing between batches, with a short pause if the system is latency-sensitive. One giant transaction bloats the log/undo and holds locks.
- Verify the affected count matches the approved count exactly. Any deviation aborts and needs a fresh preview and approval; there is no tolerance band for a frozen-key write.
- **Backfills:** add the column nullable, backfill in batches, then add constraints — never one statement over the whole table.
- **Idempotent re-runs:** a fix script that may run twice must be safe to run twice — guard with the predicate, check existence before insert, or record applied run ids. State what a second run does.

## 4. EF Core writes

- `ExecuteUpdate`/`ExecuteDelete` bypass the change tracker — no interceptors, no concurrency tokens, no EF cascade behavior. Preview with the same LINQ predicate (`CountAsync` + sample), get approval, then execute and assert the returned affected count.
- Check the generated SQL (`ToQueryString()`) for the exact predicate, parameter types, and any client evaluation before trusting the preview.
- Raw SQL (`FromSqlRaw`/`ExecuteSqlRaw`) must be parameterized — never string-interpolate user input. Same approval and rowcount rules apply.
- Use EF's transaction APIs explicitly when combining `SaveChanges` with bulk operations, and state the isolation level. A caller-owned EF transaction holds batch locks until it ends (item 8) — do not batch inside it.

## 5. MERGE and upserts

- **Duplicate source keys:** SQL Server raises error 8672 only when duplicate source rows match the *same target row*. Duplicates whose key matches no target row do not error — every copy takes the `WHEN NOT MATCHED` insert path and inserts a duplicate. Deduplicate the source or pre-check *all* source keys (`GROUP BY key HAVING COUNT(*) > 1`), matched or not, and require a unique constraint/index on the target join key. Preview the insert/update/delete counts per `WHEN` clause before executing.
- Prefer the engine's native upsert (`ON CONFLICT`, `ON DUPLICATE KEY`) with an explicit conflict target over hand-rolled check-then-insert, which races under concurrency.
   MySQL ON DUPLICATE KEY UPDATE has no explicit conflict target: it fires on any unique index, not just the intended key. Enumerate every unique index first, preview which one each row would collide with, and stop if a collision could come from a different index than the approved key.

## Operational details that bite

- **Session settings:** capture what you change (`LOCK_TIMEOUT`, `XACT_ABORT` via the `@@OPTIONS` bit 16384, `lock_timeout`) and restore it on every exit path — success, error, timeout, rollback — especially on pooled connections. Prefer transaction-scoped settings (`SET LOCAL`) where supported.
- **Lock timeouts fail cleanly:** on timeout (SQL Server 1222, PostgreSQL `55P03`; deadlock 1205/`40P01` is different), roll back if a transaction is still active, restore session settings, and rethrow the original error. Never swallow it, commit partial work, or retry in a tight loop; a retry is a new attempt with re-preview/re-approval if anything changed.
- **NULL is a scope decision:** `Status <> 'archived'` silently drops `NULL` rows as UNKNOWN. Decide explicitly — `(Status IS NULL OR Status <> 'archived')` or `IS NOT NULL AND ...` — and use identical NULL handling in preview, revalidation, and write (`IS DISTINCT FROM` where supported). Do not alias the `SET` target.
   Scope the alias rule by engine: in MySQL 8.0.19+ an aliased INSERT ... AS new ON DUPLICATE KEY UPDATE col = new.col is valid and the SET target stays unqualified; in SQL Server/PostgreSQL follow that engine UPDATE...FROM/RETURNING alias rules instead of copying the MySQL form.
- **Rowcount semantics:** capture the expected count inside the transaction under lock and the actual immediately after the statement (`@@ROWCOUNT` resets on the next statement; or `OUTPUT`/`RETURNING`). Exclude no-ops so matched-vs-changed semantics cannot cause false mismatches.
- **Locks and blocking:** before running, check holders/waiters (`sys.dm_exec_requests`/`sys.dm_tran_locks`, `pg_stat_activity`/`pg_locks`, `SHOW ENGINE INNODB STATUS`). Use concurrent/online index builds on hot tables.
- **Backfills:** freeze target keys before the first batch, process key ranges over the frozen set, persist the checkpoint (run id, last key, counts) in the same transaction as each batch, verify before/done/remaining counts, and watch replication lag.
- **Soft-delete and recovery:** for business data prefer `IsDeleted`/`DeletedAt` over physical `DELETE`; for DDL use a dated holding rename instead of `DROP`, keep it until verified, and confirm the backup actually restores.
- **EF Core:** put soft-delete, tenant, and concurrency-token conditions explicitly in bulk predicates; never materialize unbounded sets (`ToList`) to update row by row.
- **Equivalence:** compare full results both directions (`EXCEPT`/`MINUS` each way, `EXCEPT ALL` for duplicate multiplicity), every column, NULLs, types/collation, and order where consumers assume it. Beware `LEFT JOIN` + `WHERE` on the right table, `NOT IN` with NULLs, `COUNT(col)` vs `COUNT(*)`, integer division, and `DISTINCT` hiding join fan-out.

## Anti-patterns

- Running the write to "see how many rows it affects".
- Previewing with a different predicate than the write.
- Phase A and Phase B in one executable batch, so the write runs before approval.
- Running under `SET IMPLICIT_TRANSACTIONS ON`, leaving locks open after Phase B.
- Revalidating only that rows still match the predicate, not their approved values.
- Approving a count, then writing rows that were never in the preview.
- One unbounded `UPDATE` over millions of rows in a single transaction.
- Batching inside a caller-owned transaction and assuming locks release per batch.
- Trial-running DDL or a write in production trusting rollback (or an actual plan) to undo it.
- `MERGE` from a source with duplicate keys and no unique constraint on the target.
- Tuning by hint or rewrite without proving the result set is unchanged.
- String-interpolated raw SQL in EF Core.

## Checklist

- [ ] Engine/dialect named; controls written in that dialect.
- [ ] Scope unambiguous; predicate restated explicitly.
- [ ] Count and sample previewed with the exact predicate; approval obtained.
- [ ] Phase A ends with `RETURN;`; Phase B runs separately, same session, only after approval.
- [ ] Approved keys and predicate/sample values frozen; revalidated exactly under lock; rowcount asserted.
- [ ] Lock timeout set; explicit transaction; no caller-owned or implicit transaction (`@@TRANCOUNT = 0`, `(@@OPTIONS & 2) = 0`).
- [ ] Rollback limits stated (DDL/implicit commit/actual plan/side effects); no production trial run relying on rollback.
- [ ] Large writes batched by key range, predicate re-checked per batch.
- [ ] `MERGE` source deduplicated (all keys, matched or not); unique constraint on target join key; per-clause counts previewed.
- [ ] Tuning proven result-preserving (counts/checksum/sample + plan).
- [ ] EF Core: generated SQL checked; bulk ops previewed and count asserted.
- [ ] Re-run behavior stated (idempotent or guarded).
