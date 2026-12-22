/* sweep.h for NVIDIA: one block of threads for each walker, sharing the work of every pass. */
#define FN __device__ static inline
#define GL
#define SH
#define EXP expf
#define LOG logf
#define LANES ((int)blockDim.x)
#define LANE ((int)threadIdx.x)
#define SYNC __syncthreads()
#define CTZ(x) (__ffs(x) - 1)
#define OR(p, v) atomicOr(p, v)
#define REDUCE_OR(x) reduce_or(m, x)
#define REDUCE_BEST(v, p, at) reduce_best(m, v, p, at)
struct Room;
__device__ static unsigned int reduce_or(Room *m, unsigned int x);
__device__ static int reduce_best(Room *m, float v, int p, int *at);
#include "sweep.h"

__device__ static unsigned int reduce_or(Room *m, unsigned int x) {
  if (LANE == 0) m->word = 0;
  SYNC;
  if (x) atomicOr(&m->word, x);
  SYNC;
  x = m->word;
  SYNC;
  return x;
}
__device__ static int reduce_best(Room *m, float v, int p, int *at) {
  if (LANE == 0) m->top = 0;
  SYNC;
  if (p >= 0) atomicMax(&m->top, (unsigned long long)__float_as_uint(v) << 32 | (unsigned int)*at << 16 | (unsigned int)p);
  SYNC;
  unsigned long long x = m->top;
  SYNC;
  if (!x) return -1;
  *at = (int)(x >> 16 & 0xffff);
  return (int)(x & 0xffff);
}
FN void copy(int *to, const int *from, int many) {
#pragma unroll 1
  for (int i = 0; i < many; i++) to[i] = from[i];
}

typedef struct { Work w; unsigned int past[CAP + 1][MAXN]; } Desk;

extern "C" __global__ void sizes(int *out) {
  if (blockIdx.x || threadIdx.x) return;
  out[0] = sizeof(Walker); out[1] = sizeof(Desk); out[2] = sizeof(Best); out[3] = sizeof(Room);
}
extern "C" __global__ void start(Data d, Walker *s, Best *b, const unsigned int *seed, int many) {
  int k = blockIdx.x;
  if (k >= many || threadIdx.x) return;
  clear(&d, &s[k].s, seed[k]); b[k].score = -1e300;
}
extern "C" __global__ void follow(Walker *s, Best *b, const int *parent, int many) {
  int k = blockIdx.x;
  if (k >= many || threadIdx.x) return;
  b[k].score = -1e300;
  if (parent[k] == k) return;
  copy((int *)(s + k) + 1, (const int *)(s + parent[k]) + 1, sizeof(Walker) / 4 - 1);
}
extern "C" __global__ void run(Data d, Walker *s, Desk *w, Best *b, const double *hot, const double *cold, int steps, int many) {
  __shared__ Room room;
  int k = blockIdx.x;
  if (k >= many) return;
  if (LANE == 0) { w[k].w.road = s[k].road; w[k].w.past = w[k].past; }
  SYNC;
  sweep(&d, &s[k].s, &w[k].w, &room, b + k, steps, hot[k], cold[k], 0.3f);
}
