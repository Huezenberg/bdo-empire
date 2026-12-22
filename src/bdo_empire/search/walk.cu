/* The walk of walk.h for NVIDIA. scripts/build_search.py turns it into walk.ptx, which the
 * driver compiles for the card in the machine.
 *
 * The 32 threads of a warp run in step, and two walkers never take the same way. So each warp
 * carries one walker, on its first thread, and the card is filled with warps instead: that is
 * many times faster than 32 walkers that wait for each other. */
#define FN __device__ static inline
#define GL
#define EXP expf
#define LOG logf
#include "walk.h"

FN void copy(int *to, const int *from, int many) {
#pragma unroll 1
  for (int i = 0; i < many; i++) to[i] = from[i];
}

#define WALKER                                                                   \
  if (threadIdx.x % 32) return;                                                  \
  int k = blockIdx.x * (blockDim.x / 32) + threadIdx.x / 32;                     \
  if (k >= many) return;

extern "C" __global__ __launch_bounds__(64) void sizes(int *out) {
  if (blockIdx.x || threadIdx.x) return;
  out[0] = sizeof(Walker); out[1] = sizeof(Work); out[2] = sizeof(Best);
}

extern "C" __global__ __launch_bounds__(64) void start(Data d, Walker *s, Best *b, const unsigned int *seed, int many) {
  WALKER
  clear(&d, &s[k].s, seed[k]); b[k].score = -1e300;
}

/* parent[k] is the walker whose place walker k takes over; its own number keeps it where it is.
 * The best of every walker starts over: the caller has already kept what it wanted. */
extern "C" __global__ __launch_bounds__(64) void follow(Walker *s, Best *b, const int *parent, int many) {
  WALKER
  b[k].score = -1e300;
  if (parent[k] == k) return;
  copy((int *)(s + k) + 1, (const int *)(s + parent[k]) + 1, sizeof(Walker) / 4 - 1);  /* all but the dice */
}

extern "C" __global__ __launch_bounds__(64) void run(Data d, Walker *s, Work *w, Best *b, const double *hot,
                                                     const double *cold, int steps, int many) {
  WALKER
  w[k].road = s[k].road;
  walk(&d, &s[k].s, w + k, b + k, steps, hot[k], cold[k]);
}
