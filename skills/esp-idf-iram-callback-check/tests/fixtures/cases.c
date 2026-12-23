/* Freestanding Xtensa placement test. Not an IRQ registration example. */
#define IRAM __attribute__((section(".iram1")))
#define KEEP __attribute__((noinline, noclone))
#ifndef PLACE_HELPER_IRAM
#define PLACE_HELPER_IRAM 0
#endif
#if PLACE_HELPER_IRAM
#define HELPER IRAM
#else
#define HELPER
#endif
HELPER KEEP unsigned helper(unsigned x) { return x + 7; }
IRAM KEEP unsigned local_step(unsigned x) { return x + 2; }
typedef unsigned (*step_t)(unsigned);
step_t volatile dispatch = local_step;
IRAM KEEP unsigned on_sent(unsigned x) { return helper(x) + 1; }
IRAM KEEP unsigned on_local(unsigned x) { return local_step(x) + 1; }
IRAM KEEP unsigned on_dynamic(unsigned x) { return dispatch(x) + 1; }
