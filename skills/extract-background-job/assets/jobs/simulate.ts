// Example workload: how often do 20 independent steps exceed a time budget?
export function simulate(
  input: { seed: number; trials: number; budgetMs: number },
  signal: AbortSignal,
) {
  const { seed, trials, budgetMs } = input;
  for (const [value, limit] of [[seed, 2147483646], [trials, 10000000], [budgetMs, 2000]]) {
    if (!Number.isInteger(value) || value < 1 || value > limit) {
      throw new RangeError('Invalid simulation input');
    }
  }

  let state = seed;
  let overBudget = 0;
  for (let i = 0; i < trials; i++) {
    if (i % 1024 === 0) signal.throwIfAborted();
    let elapsed = 0;
    for (let step = 0; step < 20; step++) {
      state = (state * 48271) % 2147483647;
      elapsed += 1 + Math.floor((state * 100) / 2147483647);
    }
    if (elapsed > budgetMs) overBudget++;
  }
  return { trials, overBudget };
}
