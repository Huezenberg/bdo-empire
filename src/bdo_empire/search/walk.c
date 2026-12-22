/* The search on the processor, sweep.h and steps.h: one call per walker, from as many threads as wanted. */
#include <math.h>
#include <string.h>
#define EXP expf
#define LOG logf
#define SH
#ifdef _MSC_VER
#include <intrin.h>
static __inline int CTZ(unsigned long x) { unsigned long at; _BitScanForward(&at, x); return (int)at; }
#else
#define CTZ __builtin_ctz
#endif
#define OR(p, v) (*(p) |= (v))
#define REDUCE_BEST(v, p, at) (p)
#include "sweep.h"
#include "steps.h"
#include "cut.h"
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

#define SMALL 65  /* moves of steps.h for each one of sweep.h: about 70% of the time */

typedef struct { Work w; Room room; Trail trail; unsigned int past[CAP + 1][MAXN]; } Desk;

API void sizes(int *out) { out[0] = sizeof(Walker); out[1] = sizeof(Desk); out[2] = sizeof(Best); }
API void start(const Data *d, Walker *s, Best *b, unsigned int seed) { clear(d, &s->s, seed); b->score = -1e300; }
/* all but the dice, which come first */
API void follow(Walker *s, Best *b, const Walker *from) {
  b->score = -1e300;
  if (s == from) return;
  memcpy((char *)s + sizeof(s->s.rng), (const char *)from + sizeof(s->s.rng), sizeof(Walker) - sizeof(s->s.rng));
}
API void run(const Data *d, Walker *s, Desk *w, Best *b, int steps, double hot, double cold, int small) {
  w->w.road = s->road;
  w->w.past = w->past;
  if (small) walk(d, &s->s, &w->w, &w->trail, b, steps * SMALL, hot, cold);
  else sweep(d, &s->s, &w->w, &w->room, b, steps, hot, cold, NOISE);
}
API int water(void) { return (int)sizeof(Water); }
API int wall(int n, const int *adj0, const int *adj, const int *back, const double *open, const unsigned char *can,
             int from, int town, double need, int *out, double *flow, Water *w) {
  return adj0[n] > ROADS ? 0 : find_wall(n, adj0, adj, back, open, can, from, town, need, out, flow, w);
}
