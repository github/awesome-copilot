import assert from 'node:assert/strict';
import test from 'node:test';
import { parseDateRange } from '../scripts/lib/utils.mjs';

const year = new Date().getFullYear();

for (const [query, start, end] of [
  ['Apr 1 - Apr 5', `${year}-04-01`, `${year}-04-05`],
  ['Apr 1 to Apr 5, 2025', '2025-04-01', '2025-04-05'],
  ['Feb 28, 2024 to Feb 29', '2024-02-28', '2024-02-29'],
  ['Mar 1, 2023 to Feb 29', '2023-03-01', '2024-02-29'],
  ['MARCH 1, 2023 to February 29', '2023-03-01', '2024-02-29'],
  ['Feb 29 - Jan 2, 2025', '2024-02-29', '2025-01-02'],
  ['Dec 31 - Jan 2', `${year}-12-31`, `${year + 1}-01-02`],
  ['Dec 31 - Jan 2, 2025', '2024-12-31', '2025-01-02'],
  ['Dec 31, 2024 to Jan 2', '2024-12-31', '2025-01-02'],
  ['Dec 31, 2022 - Jan 2, 2025', '2022-12-31', '2025-01-02'],
  ['2026-01-01 - 2026-03-31', '2026-01-01', '2026-03-31'],
]) {
  test(`parseDateRange: ${query}`, () => {
    const range = parseDateRange(query);
    assert.equal(range.start, start);
    assert.equal(range.end, end);
    assert.equal(range.label, query.replace(/ - | to /, ' → '));
  });
}
