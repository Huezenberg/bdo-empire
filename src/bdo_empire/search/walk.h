/* What an empire is and how it changes; sweep.h searches with it. The same source runs on NVIDIA
 * and on the processor.
 *
 * An empire is a set of (node, town) pairs and the road of each one. A move takes a few pairs
 * out and puts others in along the cheapest road, given the CP already spent. Money is in
 * millions of silver a day, as in optimize_highspy.py; the exact solver checks every result.
 */
#ifndef FN
#define FN static inline
#define GL
#endif
#define MAXN 1100   /* map nodes */
#define MAXT 760    /* worker nodes */
#define MAXR 40     /* towns */
#define MAXG 256    /* goals */
#define MAXL 60     /* longest road */
#define MAXY 8      /* goal items of one pair */
#define MAXW 24     /* nodes of a way out of Ancado */
#define MAXK 14     /* pairs touched by one move */
#define NOBODY 255
#define FAR 32000   /* CP */

typedef struct { int n, m, t, r, g, budget, ancado, nset[3], set[3][MAXW]; } Head;
typedef struct {
  const GL Head *h;
  const GL int *adj0, *adj;            /* roads */
  const GL int *cost;                  /* CP of a node */
  const GL unsigned long long *allow;  /* towns that may cross a node */
  const GL int *tnode, *rnode, *rub, *rcost; /* rcost[r * 64 + workers] */
  const GL int *pt, *pairat;           /* node of a pair; pair of [node * MAXR + town], or -1 */
  const GL double *prize;
  const GL int *yitem;                 /* pair * MAXY, -1 ends */
  const GL double *yqty;
  const GL double *target, *weight;     /* goals: units a day, value lost by missing it all */
  const GL int *near;                  /* t * 16 closest worker nodes */
  const GL int *thru;                  /* 1: a road can cross the node; those are the first m */
  const GL int *radj0, *radj, *hook;   /* roads among them, and where each worker node hangs */
} Data;

typedef struct {
  unsigned int rng;
  int cp, count;
  double money, got[MAXG];   /* 64 bits: they add up millions of moves */
  int load[MAXR];
  unsigned short use[MAXN];
  unsigned char town[MAXT];
  int pair[MAXT];
  unsigned char len[MAXT];
} State;

typedef struct { State s; unsigned short road[MAXT][MAXL]; } Walker;

typedef struct {
  unsigned short keep[MAXK][MAXL];      /* roads to put back */
  unsigned short GL (*road)[MAXL];      /* the walker's */
  unsigned int GL (*past)[MAXN];        /* the last pass, by CP paid */
} Work;

FN unsigned int rnd(State GL *s) {
  unsigned int x = s->rng; x ^= x << 13; x ^= x >> 17; x ^= x << 5; return s->rng = x;
}
FN float unit(State GL *s) { return (rnd(s) >> 8) * (1.0f / 16777216.0f); }

FN int lodging(const Data *d, int r, int k) { return d->rcost[r * 64 + k]; }

/* CP still to pay for a way out of Ancado, when it lodges workers or town r is about to put one in it */
FN int toll(const Data *d, const State GL *s, int r) {
  int a = d->h->ancado, least = FAR;
  if (a < 0 || (r != a && s->load[a] == 0)) return 0;
  for (int k = 0; k < 3; k++) {
    int cp = 0;
    for (int i = 0; i < d->h->nset[k]; i++) { int n = d->h->set[k][i]; if (!s->use[n]) cp += d->cost[n]; }
    if (cp < least) least = cp;
  }
  return least;
}

FN double score(const Data *d, const State GL *s) {
  double v = s->money;
  for (int g = 0; g < d->h->g; g++) {
    double miss = d->target[g] - s->got[g];
    if (miss > 1e-6 * d->target[g]) v -= d->weight[g] * miss / d->target[g];
  }
  if (d->h->ancado >= 0 && s->cp + toll(d, s, -1) > d->h->budget) v -= 1e15;
  return v;
}

FN void take_out(const Data *d, State GL *s, const Work GL *w, int t) {
  int r = s->town[t], p = s->pair[t];
  s->cp -= lodging(d, r, s->load[r]) - lodging(d, r, s->load[r] - 1);
  s->load[r]--; s->count--; s->town[t] = NOBODY;
  s->money -= d->prize[p];
  for (int k = 0; k < MAXY && d->yitem[p * MAXY + k] >= 0; k++) s->got[d->yitem[p * MAXY + k]] -= d->yqty[p * MAXY + k];
  for (int i = 0; i < s->len[t]; i++) { int n = w->road[t][i]; if (--s->use[n] == 0) s->cp -= d->cost[n]; }
}
/* the road is already in w->road[t] */
FN void put_in(const Data *d, State GL *s, const Work GL *w, int t, int p, int r) {
  s->cp += lodging(d, r, s->load[r] + 1) - lodging(d, r, s->load[r]);
  s->load[r]++; s->count++; s->town[t] = (unsigned char)r; s->pair[t] = p;
  s->money += d->prize[p];
  for (int k = 0; k < MAXY && d->yitem[p * MAXY + k] >= 0; k++) s->got[d->yitem[p * MAXY + k]] += d->yqty[p * MAXY + k];
  for (int i = 0; i < s->len[t]; i++) { int n = w->road[t][i]; if (s->use[n]++ == 0) s->cp += d->cost[n]; }
}

/* What a walker brings home: enough to rebuild its empire. */
typedef struct { double score; int cp, count; short pair[MAXT]; unsigned char use[MAXN]; } Best;

FN void clear(const Data *d, State GL *s, unsigned int seed) {
  s->rng = seed; s->cp = s->count = 0; s->money = 0;
  for (int i = 0; i < MAXG; i++) s->got[i] = 0;
  for (int i = 0; i < MAXR; i++) s->load[i] = 0;
  for (int i = 0; i < MAXN; i++) s->use[i] = 0;
  for (int i = 0; i < MAXT; i++) s->town[i] = NOBODY;
  for (int r = 0; r < d->h->r; r++) s->cp += lodging(d, r, 0);
}

FN void bring(const Data *d, const State GL *s, double v, Best GL *b) {
  b->score = v; b->cp = s->cp; b->count = s->count;
  for (int t = 0; t < d->h->t; t++) b->pair[t] = s->town[t] == NOBODY ? -1 : (short)s->pair[t];
  for (int i = 0; i < d->h->n; i++) b->use[i] = s->use[i] > 0;
  int extra = toll(d, s, -1);
  for (int k = 0; extra && k < 3; k++) {
    int cp = 0;
    for (int i = 0; i < d->h->nset[k]; i++) { int n = d->h->set[k][i]; if (!b->use[n]) cp += d->cost[n]; }
    if (cp != extra) continue;
    for (int i = 0; i < d->h->nset[k]; i++) b->use[d->h->set[k][i]] = 1;
    b->cp += extra; extra = 0;
  }
}
