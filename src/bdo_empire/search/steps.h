/* Small moves for the processor: one walk out of one town at a time. A sweep.h move prices the whole
 * map and lands further; these are many and quick, and polish what the others find.
 */
typedef struct {
  short dist[MAXN];  /* FAR between uses */
  short from[MAXN], queue[4][MAXN * 2], seen[MAXN];
  int head[4], tail[4];
} Trail;

FN float gain(const Data *d, const State *s, int p) {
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
FN int add_one(const Data *d, State *s, Work *w, Trail *f, int r, float noise, const int *tabu, int ntabu) {
  if (s->load[r] >= d->rub[r]) return -1;
  int bed = lodging(d, r, s->load[r] + 1) - lodging(d, r, s->load[r]);
  int left = d->h->budget - s->cp - bed - toll(d, s, r);
  int start = d->rnode[r], level = s->use[start] ? 0 : d->cost[start];
  if (left < level) return -1;
  unsigned long long bit = 1ull << r;
  int best = -1, seen = 0, idle = 0; float most = 0;
  for (int q = 0; q < 4; q++) f->head[q] = f->tail[q] = 0;
  f->dist[start] = (short)level; f->from[start] = -1; f->seen[seen++] = (short)start;
  f->queue[level & 3][0] = (short)start; f->tail[level & 3] = 1;
  while (idle < 4 && level <= left) {
    int q = level & 3;
    if (f->head[q] == f->tail[q]) { f->head[q] = f->tail[q] = 0; level++; idle++; continue; }
    idle = 0;
    int i = f->queue[q][f->head[q]++];
    if (f->dist[i] != level) continue;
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
      if (nd >= f->dist[j] || nd > left || !(d->allow[j] & bit)) continue;
      int z = nd & 3;
      if (f->tail[z] >= MAXN * 2) continue;
      if (f->dist[j] == FAR) f->seen[seen++] = (short)j;
      f->dist[j] = (short)nd; f->from[j] = (short)i; f->queue[z][f->tail[z]++] = (short)j;
    }
  }
  while (seen) f->dist[f->seen[--seen]] = FAR;
  if (best < 0) return -1;
  int t = d->pt[best], n = d->tnode[t], len = 0;
  while (n >= 0 && len < MAXL) { w->road[t][len++] = (unsigned short)n; n = f->from[n]; }
  if (n >= 0) return -1;
  s->len[t] = (unsigned char)len;
  put_in(d, s, w, t, best, r);
  return t;
}

FN void move(const Data *d, State *s, Work *w, Trail *f, double heat, double *now) {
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
    int t = add_one(d, s, w, f, r, 1.2f, tabu, nout ? ban : 0);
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

/* `steps` moves, cooling from `hot` to `cold`. */
FN void walk(const Data *d, State *s, Work *w, Trail *f, Best *b, int steps, double hot, double cold) {
  double now = score(d, s), heat = hot, fall = EXP((float)(LOG((float)(cold / hot)) / steps));
  for (int i = 0; i < MAXN; i++) f->dist[i] = FAR;
  for (int k = 0; k < steps; k++, heat *= fall) {
    double before = now;
    move(d, s, w, f, heat, &now);
    if (now > before && now > b->score) bring(d, s, now, b);
  }
}
