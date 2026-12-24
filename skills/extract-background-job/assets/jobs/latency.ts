import { defineJob } from '@primitivesystems/sdk';
import { z } from 'zod';
import { simulate } from './simulate.ts';

export default defineJob({
  name: 'latency',
  timeoutSeconds: 120,
  maxAttempts: 2,
  input: z.object({
    seed: z.number().int().min(1).max(2147483646),
    trials: z.number().int().min(1).max(10000000),
    budgetMs: z.number().int().min(1).max(2000),
  }),
  async run(input, ctx) {
    return simulate(input, ctx.signal);
  },
});
