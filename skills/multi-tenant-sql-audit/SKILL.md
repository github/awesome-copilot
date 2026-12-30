---
name: multi-tenant-sql-audit
description: 'Audit multi-tenant PostgreSQL, MySQL, and MariaDB reporting code, AI text-to-SQL endpoints, and MCP database tools for cross-tenant data leaks, outer-join tenant-filter bugs, dialect traps, and connection-pool session-state bleed.'
---

# Multi-Tenant SQL & AI Reporting Security Audit

Review customer-facing reporting endpoints, text-to-SQL pipelines, and MCP database tools to catch cross-tenant data leaks before SQL runs against a shared-schema (`tenant_id`) or schema-per-tenant database.

## When to Use This Skill

- Auditing or writing customer-facing SQL reporting or AI text-to-SQL endpoints over PostgreSQL, MySQL 8.0+, or MariaDB 10.6+.
- Reviewing PostgreSQL Row-Level Security (RLS) setup alongside connection pools (`pgxpool`, `database/sql`, PgBouncer, Prisma, SQLAlchemy).
- Hardening read-only SQL or MCP query tools on MySQL or MariaDB, where native PostgreSQL-grade RLS is unavailable.

## Seven Cross-Tenant Leak Classes to Check

### 1. System-Prompt Filtering Treated as Authorization

Prompt instructions such as `"Always add WHERE tenant_id = 'org_123'"` fail under indirect prompt injection, multi-step self-correction, or complex joins. Tenant identity must come strictly from the authenticated server session, never from model tool arguments or prompt text.

### 2. Outer-Join Tenant Filters Placed in `ON` Instead of `WHERE`

Flag outer joins where the preserved table's tenant filter sits inside `ON`:

```sql
SELECT i.id, li.amount
FROM invoices AS i
LEFT JOIN invoice_line_items AS li
  ON li.invoice_id = i.id
  AND i.tenant_id = 'org_a'
  AND li.tenant_id = 'org_a'
```

Both tables mention `tenant_id`, yet putting `i.tenant_id = 'org_a'` inside `ON` still returns every other tenant's `invoices` rows with `NULL` line items:

- **`LEFT JOIN`:** Require the preserved left table's tenant filter in `WHERE` (or a pre-filtered subquery), and keep the nullable right table's filter in `ON` (or a pre-filtered subquery) so unmatched left rows are not dropped.
- **`RIGHT JOIN`:** Apply the symmetric rule (preserved right table in `WHERE` or subquery, nullable left table in `ON` or subquery).
- **`FULL JOIN`:** Pre-filter both tables by the authenticated caller's tenant in subqueries or CTEs before joining.
- Apply this rule to every tenant-scoped table (including shared-schema tables with a `tenant_id` column), exempting only explicitly allowlisted global reference tables.

### 3. `HAVING`-Only Filters, Unscoped CTEs, and `UNION` Branches

- `HAVING` runs after grouping and cannot restrict which rows enter aggregate inputs; enforce tenant filters in `WHERE` or pre-filtered subqueries before aggregating.
- Every CTE, derived table, scalar subquery, and `UNION` / `INTERSECT` / `EXCEPT` branch must independently enforce the authenticated caller's tenant scope on every tenant-scoped table.
- Reject `NATURAL JOIN` and unqualified column shadows that can silently bind to the wrong table's `tenant_id`.

### 4. MySQL and MariaDB Dialect Traps

- MySQL and MariaDB lack native PostgreSQL RLS, so regex or string checks become a single point of failure.
- Reject all executable comments on both the raw SQL text and the parsed AST — including unversioned `/*! ... */` (for example `/*! OR 1=1 */`), version-specific `/*!50000 OR 1=1 */`, and MariaDB `/*M! ... */` forms — plus all optimizer hints (including `/*+ MAX_EXECUTION_TIME(...) */` and `/*+ SET_VAR(...) */`, which can override timeouts or session variables), stacked statements, and write/DDL/side-effecting functions (`LOAD_FILE`, `INTO OUTFILE`, `BENCHMARK`).
- Parse SQL with a real dialect-aware AST parser and fail closed on unparsable SQL.

### 5. Mutable Session Variables and Connection-Pool State Bleed

When using PostgreSQL session-variable RLS, bind tenant context inside an explicit read-only transaction via `SET LOCAL` or `set_config('app.current_tenant', $1, true)` rather than session-scoped `SET`, and prevent generated SQL from mutating the setting:

- `SET LOCAL` limits duration to the transaction, not who can change it; the backend must bind the setting inside the report transaction, and the generated-SQL path must independently block `SET`, `RESET`, `set_config`, and stacked statements.
- Verify that cancelled or errored transactions across pooled connections roll back or physically close the underlying connection before returning it to the pool.
- In Go (`database/sql` + `pgxpool`), never mix `sql.Conn.BeginTx(ctx, ...)` with `sql.Conn.Raw(...)` under a cancellable context, and verify that failed `COMMIT` or `Rollback()` paths close the physical `*pgx.Conn` rather than returning a tainted wrapper to the pool.

### 6. Noisy-Neighbor and Unrestricted Execution

Run customer-facing reporting on a read replica with:

- A least-privilege `SELECT`-only login (on PostgreSQL, also a non-superuser `NOBYPASSRLS` role with `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, and an effective tenant policy on every tenant-scoped table).
- Server-side timeouts (`statement_timeout` on PostgreSQL, `max_execution_time` on MySQL with all optimizer hints rejected, `max_statement_time` on MariaDB) and database execution-resource controls (such as bounded `work_mem` / temp-file caps) enforced independently of row caps.
- Deterministic row-count limits paired with response-byte or streaming size limits — row caps alone do not bound query memory or payload size, since `LIMIT 1` can still return an oversized `array_agg`/`JSON_ARRAYAGG` value and large joins or sorts can consume substantial memory before the limit applies.

### 7. Credential and Row Custody

Keep production database passwords and raw customer result rows inside your VPC rather than sending raw rows to third-party LLM providers.

## Review Checklist

Inspect every reporting or text-to-SQL code path and report issues with file paths and line numbers:

1. **Tenant identity source:** Is `tenant_id` (or tenant schema) injected strictly on the server from verified session state, never from LLM arguments or prompt text?
2. **Caller-bound AST verification:** Does a dialect-aware SQL AST parser bind every tenant-scoped table across joins (`LEFT`/`RIGHT`/`FULL`), CTEs, subqueries, and `UNION` branches specifically to the authenticated caller's tenant (exempting only allowlisted global reference tables), failing closed on unknown constructs?
3. **Database-layer defense:** Do queries run inside a read-only transaction on a read replica under a least-privilege `SELECT`-only role and server-side timeouts (all MySQL optimizer hints rejected), plus on PostgreSQL: a non-superuser `NOBYPASSRLS` role with enabled + forced RLS and effective tenant policies on every tenant-scoped table?
4. **Pool teardown safety:** When using PostgreSQL session-variable RLS, does the backend bind `SET LOCAL` or `set_config(..., true)` while blocking `SET`/`RESET`/`set_config` in generated SQL, and across all pooled engines are cancelled/errored connections guaranteed to roll back or physically close?
5. **Read-only guard:** Are stacked statements, writes, DDL, comments, `SELECT INTO`, and side-effecting functions (`pg_read_file`, `dblink`, `LOAD_FILE`, `set_config`) blocked?

## References

- PostgreSQL Row Security Policies: https://www.postgresql.org/docs/current/ddl-rowsecurity.html
- Open-source MIT Go/TypeScript/Python SDKs and reference MCP server implementing Behind-your-VPC `sql-only` tenant-scoped execution: https://github.com/kaizen-ai-systems/mcp-server (documentation: https://www.kaizenaisystems.com/security)
