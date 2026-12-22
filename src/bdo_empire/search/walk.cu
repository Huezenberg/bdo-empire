/* The walk of walk.h for NVIDIA: one walker per GPU thread. scripts/build_search.py turns it into
 * walk.ptx, which the NVIDIA driver compiles for the card in the machine. */
#define FN __device__ static inline
#define GL
#define EXP expf
#define LOG logf
#include "walk.h"

extern "C" __global__ __launch_bounds__(64) void sizes(int *out) {
  if (blockIdx.x || threadIdx.x) return;
  out[0] = sizeof(Walker); out[1] = sizeof(Work); out[2] = sizeof(Best);
}

extern "C" __global__ __launch_bounds__(64) void start(Data d, Walker *s, Best *b, const unsigned int *seed, int many) {
  int k = blockIdx.x * blockDim.x + threadIdx.x;
  if (k >= many) return;
  clear(&d, &s[k].s, seed[k]); b[k].score = -1e300;
}

/* parent[k] is the walker whose place walker k takes over; its own number keeps it where it is.
 * The best of every walker starts over: the caller has already kept what it wanted. */
extern "C" __global__ __launch_bounds__(64) void follow(Walker *s, Best *b, const int *parent, int many) {
  int k = blockIdx.x * blockDim.x + threadIdx.x;
  if (k >= many) return;
  b[k].score = -1e300;
  if (parent[k] == k) return;
  const int *from = (const int *)(s + parent[k]); int *to = (int *)(s + k);
  for (int i = 1; i < (int)(sizeof(Walker) / 4); i++) to[i] = from[i];  /* all but the dice */
}

extern "C" __global__ __launch_bounds__(64) void run(Data d, Walker *s, Best *b, const double *hot,
                                                     const double *cold, int steps, int many) {
  int k = blockIdx.x * blockDim.x + threadIdx.x;
  if (k >= many) return;
  /* local memory: the card lays it out so that neighbours read together */
  State mine = s[k].s;
  Work w;
  w.road = s[k].road;
  walk(&d, &mine, &w, b + k, steps, hot[k], cold[k]);
  s[k].s = mine;
}
