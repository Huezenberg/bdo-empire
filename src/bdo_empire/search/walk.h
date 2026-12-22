/* Empire search: many annealing walks side by side. The same source runs on NVIDIA and on the processor.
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
#define FAR 32000

typedef struct { int n, t, r, g, budget, ancado, nset[3], set[3][MAXW]; } Head;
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
  const GL int *thru;                  /* 1: a road can cross the node */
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
  short dist[MAXN];
  short from[MAXN], queue[4][MAXN * 2], seen[MAXN];  /* dist is FAR between uses */
  int head[4], tail[4];
  unsigned short keep[MAXK][MAXL];      /* roads to put back */
  unsigned short GL (*road)[MAXL];      /* the walker's */
  unsigned int GL (*past)[MAXN];        /* only for sweep.h */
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

FN float gain(const Data *d, const State GL *s, int p) {
  double v = d->prize[p];
  for (int k = 0; k < MAXY && d->yitem[p * MAXY + k] >= 0; k++) {
    int g = d->yitem[p * MAXY + k]; double miss = d->target[g] - s->got[g], q = d->yqty[p * MAXY + k];
    if (miss > 0) v += d->weight[g] * (q < miss ? q : miss) / d->target[g];
  }
  return (float)v;
}

/* Put in the pair of town r that pays best for its CP, a little at random. Returns its node or -1.
 *
 * Walks out from the town by CP still to pay, never further than the CP left, and judges each
 * worker node as it gets there. Costs are 0..3, so four queues do. */
FN int add_one(const Data *d, State GL *s, Work GL *w, int r, float noise, const int *tabu, int ntabu) {
  if (s->load[r] >= d->rub[r]) return -1;
  int bed = lodging(d, r, s->load[r] + 1) - lodging(d, r, s->load[r]);
  int left = d->h->budget - s->cp - bed - toll(d, s, r);
  int start = d->rnode[r], level = s->use[start] ? 0 : d->cost[start];
  if (left < level) return -1;
  unsigned long long bit = 1ull << r;
  int best = -1, seen = 0, idle = 0; float most = 0;
  for (int q = 0; q < 4; q++) w->head[q] = w->tail[q] = 0;
  w->dist[start] = (short)level; w->from[start] = -1; w->seen[seen++] = (short)start;
  w->queue[level & 3][0] = (short)start; w->tail[level & 3] = 1;
  while (idle < 4 && level <= left) {
    int q = level & 3;
    if (w->head[q] == w->tail[q]) { w->head[q] = w->tail[q] = 0; level++; idle++; continue; }
    idle = 0;
    int i = w->queue[q][w->head[q]++];
    if (w->dist[i] != level) continue;
    int p = d->pairat[i * MAXR + r];
    if (p >= 0 && s->town[d->pt[p]] == NOBODY) {
      int bad = 0;
      for (int k = 0; k < ntabu; k++) bad |= tabu[k] == p;
      float v = gain(d, s, p) / (level + bed + 0.3f) * (1.0f + noise * (unit(s) - 0.5f));
      if (!bad && v > most) { most = v; best = p; }
    }
    if (i != start && !d->thru[i]) continue;
    for (int k = d->adj0[i]; k < d->adj0[i + 1]; k++) {
      int j = d->adj[k], nd = level + (s->use[j] ? 0 : d->cost[j]);
      if (nd >= w->dist[j] || nd > left || !(d->allow[j] & bit)) continue;
      int z = nd & 3;
      if (w->tail[z] >= MAXN * 2) continue;
      if (w->dist[j] == FAR) w->seen[seen++] = (short)j;
      w->dist[j] = (short)nd; w->from[j] = (short)i; w->queue[z][w->tail[z]++] = (short)j;
    }
  }
  while (seen) w->dist[w->seen[--seen]] = FAR;
  if (best < 0) return -1;
  int t = d->pt[best], n = d->tnode[t], len = 0;
  while (n >= 0 && len < MAXL) { w->road[t][len++] = (unsigned short)n; n = w->from[n]; }
  if (n >= 0) return -1;
  s->len[t] = (unsigned char)len;
  put_in(d, s, w, t, best, r);
  return t;
}

FN void move(const Data *d, State GL *s, Work GL *w, double heat, double *now) {
  int out[MAXK], in[MAXK], tabu[MAXK], nout = 0, nin = 0, towns[MAXK], nt = 0;
  int kr[MAXK], kp[MAXK], kl[MAXK];
  int k = 1 + (int)(unit(s) * unit(s) * 8);
  if (s->count) {
    int t0 = (int)(unit(s) * d->h->t);
    while (s->town[t0] == NOBODY) t0 = t0 + 1 == d->h->t ? 0 : t0 + 1;
    int around = rnd(s) & 1;
    for (int tries = 0; tries < 24 && nout < k; tries++) {
      int t = tries == 0 ? t0 : around ? d->near[t0 * 16 + (rnd(s) & 15)] : (int)(unit(s) * d->h->t);
      if (s->town[t] == NOBODY) continue;
      kr[nout] = s->town[t]; kp[nout] = s->pair[t]; kl[nout] = s->len[t];
      for (int i = 0; i < kl[nout]; i++) w->keep[nout][i] = w->road[t][i];
      out[nout] = t; tabu[nout] = s->pair[t]; nout++;
      if (nt < 4) towns[nt++] = s->town[t];
      take_out(d, s, w, t);
    }
  }
  int ban = (rnd(s) & 3) ? 1 : nout;  /* at least the first one has to change */
  int fails = 0;
  while (nin < MAXK && fails < 3) {
    int r = nt && (rnd(s) & 1) ? towns[rnd(s) % nt] : (int)(unit(s) * d->h->r);
    int t = add_one(d, s, w, r, 1.2f, tabu, nout ? ban : 0);
    if (t < 0) fails++; else in[nin++] = t;
  }
  double v = score(d, s), diff = v - *now;
  if (diff >= 0 || unit(s) < EXP((float)(diff / heat))) { *now = v; return; }
  while (nin) take_out(d, s, w, in[--nin]);
  while (nout) {
    nout--; int t = out[nout]; s->len[t] = (unsigned char)kl[nout];
    for (int i = 0; i < kl[nout]; i++) w->road[t][i] = w->keep[nout][i];
    put_in(d, s, w, t, kp[nout], kr[nout]);
  }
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

/* `steps` moves, cooling from `hot` to `cold`. */
FN void walk(const Data *d, State GL *s, Work GL *w, Best GL *b, int steps, double hot, double cold) {
  double now = score(d, s), heat = hot, fall = EXP((float)(LOG((float)(cold / hot)) / steps));
  for (int i = 0; i < MAXN; i++) w->dist[i] = FAR;
  for (int k = 0; k < steps; k++, heat *= fall) {
    double before = now;
    move(d, s, w, heat, &now);
    if (now > before && now > b->score) bring(d, s, now, b);
  }
}
