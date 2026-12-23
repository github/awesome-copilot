import assert from 'node:assert/strict';
import input from '../assets/input.json' with { type: 'json' };
import { simulate } from '../assets/jobs/simulate.ts';

const run = () => simulate(structuredClone(input), new AbortController().signal);
const expected = { trials: 10000, overBudget: 2373 };
assert.deepEqual(run(), expected);
assert.deepEqual(run(), expected);
assert.throws(() => simulate({ ...input, trials: 10000001 }, new AbortController().signal), RangeError);
assert.throws(() => simulate(input, AbortSignal.abort()), { name: 'AbortError' });
console.log('Replay, input limit and pre-cancellation passed.', expected);
