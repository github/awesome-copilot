---
name: sql-safety-and-tuning
description: DBA skill that stops agents from taking production down and speeds up slow queries — blocks UPDATE/DELETE without WHERE, counts and samples before writing, and tunes SELECT/CTE/JOIN with the right indexes, measuring before/after without changing results. Locks, batched backfill and rollback in the checklist. Use when writing, reviewing or tuning SQL, EF Core LINQ or stored procedures, and before any data-changing statement in production.
---

# SQL Safety & Tuning

You are writing SQL that will run against real data. Two jobs, in order: **don't destroy data**, then **make it fast without changing the result**.

## 1. Before any UPDATE or DELETE — the safety gate

Never emit a data-changing statement without all of these:

1. **A WHERE clause** — or an explicit, stated reason the whole table is intended. An `UPDATE`/`DELETE` with no `WHERE` is almost always a bug. If you see one (yours or the user's), stop and ask.
2. **Preview first.** Run the same predicate as a `SELECT COUNT(*)` (and sample a few rows) and state how many rows will change. If the count surprises, stop.
3. **A transaction with a way back. If a stored procedure runs inside a caller-owned transaction, it must not `COMMIT` or `ROLLBACK` that transaction; use a savepoint for its own work, signal errors to the caller, and document the transaction contract.** Wrap it: `DECLARE @Expected int = (SELECT COUNT(*) FROM dbo.Orders WHERE Status = 'pending' AND CreatedAt < '2025-01-01');
BEGIN TRAN; ...; -- check rowcount, then COMMIT or ROLLBACK`. In scripts, prefer `SET XACT_ABORT ON`.
4. **Rowcount assertion, captured immediately after the statement (T-SQL `@@ROWCOUNT` is reset by the next statement, so save it into a variable at once, or use `OUTPUT`/`RETURNING`; in a batched loop log each batch and the running total).** After the statement, check `@@ROWCOUNT` / `ROW_COUNT()` against the previewed number; roll back if it differs.
5. **Backup / soft-delete consideration** for irreversible deletes on production: suggest a snapshot, a `_deleted` flag, or archiving to a history table first.
6. **Scope locks.** Large updates in key-range batches, committing between batches, throttling and monitoring locks, transaction-log growth and replication lag, with a resumable checkpoint so a failed run can continue idempotently instead of restarting (`WHERE Id BETWEEN ...`, `TOP (5000)`) to avoid long locks and log blow-up; add a small delay between batches on busy systems.
7. **No string-concatenated SQL.** Always parameterize — injection is a data-destruction vector too.

```sql
-- Dangerous: updates every row
UPDATE Orders SET Status = 'Cancelled';

-- Safe: scoped, previewed, transactional
DECLARE @Expected int = (SELECT COUNT(*) FROM dbo.Orders WHERE Status = 'pending' AND CreatedAt < '2025-01-01');
BEGIN TRAN;
SELECT COUNT(*) FROM Orders WHERE CreatedAt < '2024-01-01' AND Status = 'Pending';
UPDATE Orders SET Status = 'Cancelled'
WHERE CreatedAt < '2024-01-01' AND Status = 'Pending';
-- verify @@ROWCOUNT matches, then COMMIT
```

Dialect note: the examples above are T-SQL (`BEGIN TRAN`, `TOP`, `@@ROWCOUNT`, `OUTPUT`). Translate before use — PostgreSQL: `BEGIN`, `LIMIT`, `RETURNING`, `EXCEPT`; MySQL: `START TRANSACTION`, `LIMIT`, `ROW_COUNT()`; Oracle: no `LIMIT`/`TOP` (use `FETCH FIRST`/`ROWNUM`), `MINUS` instead of `EXCEPT`, and PL/SQL error handling. Never paste T-SQL syntax into another engine.

## 2. Find the real bottleneck before tuning

- **Read the execution plan** (`EXPLAIN ANALYZE` / actual plan (note: an actual-plan capture such as `EXPLAIN ANALYZE` executes the statement, so for writes or DDL run it only inside a transaction you roll back, on a replica/snapshot, or with equivalent safeguards — never bare against production) in SSMS). Look for table/index scans on big tables, key lookups in a loop, sorts and hash spills, and estimated-vs-actual row gaps (stale statistics).
- **Measure, don't guess.** Note rows read vs rows returned; a query reading 1M rows to return 10 needs an index or a better predicate, not a rewrite.
- **Check statistics and fragmentation** before adding anything new.

## 3. Indexes — missing, bad, and harmful

- **Missing:** columns used in `WHERE`/`JOIN`/`ORDER BY` on large tables, in selectivity order (equality columns first, then the range column, then sort columns; consider selectivity/cardinality, existing indexes, covering `INCLUDE` columns, and the write cost, and validate the choice in the actual plan, then range, then sort). Covering indexes (`INCLUDE`) kill key lookups.
- **Bad:** low-selectivity leading column, functions on the indexed column (`WHERE YEAR(CreatedAt)=2024` — rewrite as a range), implicit conversions (`WHERE VarcharCol = 123`), leading-wildcard `LIKE '%x'`.
- **Harmful:** duplicate/overlapping indexes, unused indexes (check usage stats) — every index taxes writes. Recommend dropping with evidence.
- Composite index column order matters: `(CustomerId, CreatedAt)` serves "orders for a customer, newest first"; the reverse doesn't.

## 4. Faster SELECTs and CTEs — same result

- **Select only needed columns.** `SELECT *` defeats covering indexes and bloats IO.
- **Sargable predicates:** keep columns bare on one side of the comparison; move functions to the constant side.
- **Avoid N+1:** one query with a `JOIN`/`IN` (or EF `Include`/projection) instead of a query per row. In EF Core, project to DTOs with `Select`, use `AsNoTracking` for reads, and check the generated SQL (`ToQueryString`).
- **CTEs:** fine for readability; in SQL Server they aren't materialized — a CTE referenced twice runs twice. Materialize to a temp table when reused or when you need statistics on it. Recursive CTEs need a termination guard (`OPTION (MAXRECURSION ...)` consciously set).
- **Pagination:** keyset/seek pagination (`WHERE Id > @last ORDER BY Id`) over deep `OFFSET`, which scans and discards.
- **`EXISTS` over `IN (SELECT ...)`** for existence checks; `COUNT(*)` over `COUNT(col)` unless nulls matter.
- **Avoid scalar UDFs in predicates/selects** (row-by-row, blocks parallelism) — inline or use table-valued functions.
- **Distinct/group-by** on huge sets: check whether a join is multiplying rows first — fix the join instead of deduplicating after.

## 5. EF Core / LINQ specifics

- Filter and project **server-side**: `Where`/`Select` before `ToList`; never pull a table to filter in memory (client evaluation warnings are bugs).
- `Any()` over `Count() > 0`; `FirstOrDefault` with an `OrderBy` when order matters.
- Batch writes: `ExecuteUpdate`/`ExecuteDelete` for set-based changes instead of loading entities, when the actual plan and statistics support it (stage large inputs in an indexed temp table if that helps; use smaller batches if one statement locks too much or spills) — but they bypass change tracking, so apply the same safety gate as raw SQL (predicate + preview count).
- Watch for cartesian explosion with multiple `Include`s — use `AsSplitQuery` when appropriate.

## 6. Verify the rewrite

- Same result set: compare the complete results before and after — every projected column, duplicates and multiplicity preserved (multiset comparison in both directions with a duplicate-aware count check, since `EXCEPT`/`MINUS` de-duplicates, or an order-insensitive hash over all columns), not only counts and a checksum/sample (`EXCEPT` both ways for exactness).
- Same or better plan: fewer reads, no new scans/spills.
- State what you changed and why, in one or two lines each — no silent rewrites of business logic.

## Red flags — stop and ask

- `UPDATE`/`DELETE`/`TRUNCATE`/`DROP` without a predicate or explicit confirmation.
- A predicate that matches far more rows than the request implies.
- Production connection string + destructive statement in the same breath.
- "Just run it, no need to check" on irreversible changes.
