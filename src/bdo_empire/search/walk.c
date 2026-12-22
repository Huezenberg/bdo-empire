/* The walk of walk.h for the processor: one call per walker, from as many threads as wanted. */
#include <math.h>
#include <string.h>
#define EXP expf
#define LOG logf
#include "walk.h"
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

API void sizes(int *out) { out[0] = sizeof(State); out[1] = sizeof(Work); out[2] = sizeof(Best); }
API void start(const Data *d, State *s, Best *b, unsigned int seed) { clear(d, s, seed); b->score = -1e300; }
/* all but the dice, which come first */
API void follow(State *s, Best *b, const State *from) {
  b->score = -1e300;
  if (s == from) return;
  memcpy((char *)s + sizeof(s->rng), (const char *)from + sizeof(s->rng), sizeof(State) - sizeof(s->rng));
}
API void run(const Data *d, State *s, Work *w, Best *b, int steps, double hot, double cold) {
  walk(d, s, w, b, steps, hot, cold);
}
