---
name: 'sql-join-cardinality'
description: 'Diagnose duplicate rows, missing entities, and inflated sums after SQL joins by measuring matches per key. Use for handwritten SQL and queries emitted by an ORM.'
---

# SQL join cardinality

## Define what one row represents

Identify the expected key and population before changing the SQL. "Current
salaries" and "all employees with their current salary if available" produce
different results. For an ORM, compare the emitted SQL and parameter types
with the entities the ORM materializes. Identity maps can hide repeated rows
while a database-side sum still counts the same amount twice.

Use a test fixture or an authorized read-only connection. Keep predicates on
tenant, time, and access scope in every diagnostic query. If execution is
unavailable, provide the probes and distinguish predictions from observations.

## Find the first join that changes the result

1. Check that the filtered left side has one row per expected key. Group by
   every part of a composite key. If keys already repeat, start upstream.
2. Add joins one at a time. For the next edge, use a diagnostic left join and
   count a non-null key on the right per left key. Count zero, one, and multiple
   matches separately. A missing row and an extra row can cancel in a total.
3. Compare that distribution with the original join and its filters. A
   right-side predicate in `WHERE` can remove unmatched left rows. Inspect the
   result before aggregation, pagination, or ORM deduplication.

## Choose the fix from the relationship

| Intended relationship | Correction to verify |
| --- | --- |
| A parent qualifies if any child exists | Use `EXISTS` with the full correlation key. |
| A parent has two independent child collections | Aggregate each child to the parent key before joining. Two items and three payments otherwise produce six pairs. |
| A child is effective at a given instant | Apply the documented validity interval and check for overlapping matches. Use a tie-breaker only if the business rule defines one. |
| The right side should be unique | Check the complete join key, including tenant or version, and verify its uniqueness constraint. |

Avoid masking unexplained matches with `DISTINCT`. In particular,
`SUM(DISTINCT amount)` loses legitimate transactions of equal value.

Return the first offending join, the counts that prove it, and the smallest
correction. Recheck key coverage and duplicates independently. For aggregates,
compare totals against each child table before the join. Add a regression case
for a missing child and one for multiple matches.

## Practice with a local database in VS Code

For a reproducible exercise without credentials, use the SQLite employee
fixture in [DBHub](https://github.com/bytebase/dbhub). With Node.js 22.5+
installed, add this server to `.vscode/mcp.json` in a scratch workspace.

```json
{
  "servers": {
    "employees": {
      "type": "stdio",
      "command": "npx",
      "args": ["-y", "@bytebase/dbhub@2.3.0", "--demo"]
    }
  }
}
```

Start the server in VS Code. Ask Copilot to use `search_objects` to inspect
`employee` and `salary`, then use `execute_sql` for the following probes.

```sql
WITH matches AS (
    SELECT e.emp_no, COUNT(s.emp_no) AS n
    FROM employee AS e
    LEFT JOIN salary AS s ON s.emp_no = e.emp_no
    GROUP BY e.emp_no
)
SELECT SUM(CASE WHEN n = 0 THEN 1 ELSE 0 END) AS unmatched,
       SUM(CASE WHEN n = 1 THEN 1 ELSE 0 END) AS single_match,
       SUM(CASE WHEN n > 1 THEN 1 ELSE 0 END) AS multiple_matches,
       SUM(n) AS matched_rows
FROM matches;
```

Expect 0 unmatched employees, 27 with one salary record, and 973 with
multiple records. The 9,488 matches include salary history.

To keep all employees, put the fixture's open-ended date in the join condition.

```sql
SELECT COUNT(*) AS total_rows,
       COUNT(DISTINCT e.emp_no) AS employees,
       COUNT(s.emp_no) AS current_salaries
FROM employee AS e
LEFT JOIN salary AS s
  ON s.emp_no = e.emp_no AND s.to_date = '9999-01-01';
```

Expect 1,000 rows, 1,000 distinct employees, and 802 current salaries.
Moving the date test to `WHERE` drops 198 employees. That version answers
a different question.
