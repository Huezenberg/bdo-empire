/* Bit-parallel search: one 32-bit word holds "which towns reach this node", so one pass over the
 * map prices every worker node for every town at once. Lanes split the nodes. */
#include "walk.h"
#ifndef LANES
#define LANES 1
#define LANE 0
#define SYNC
#endif
#define CAP 40
typedef unsigned int u32;
typedef struct Room {
  unsigned long long top; u32 word;
  u32 cum[4][MAXN];          /* towns that reach each node paying up to L, for the last 4 levels */
  short used[512]; int nused;
  int flag[2], left, go, bed[32];
} Room;
#define EACH(i, n) for (int i = LANE; i < (n); i += LANES)

FN u32 hash(u32 x) { x ^= x >> 16; x *= 0x7feb352d; x ^= x >> 15; x *= 0x846ca68b; return x ^ (x >> 16); }

/* used nodes pass at no price: settle them among themselves */
FN void settle(const Data *d, const Work GL *w, Room SH *m, int L, u32 live) {
  u32 SH *c = m->cum[L & 3];
  for (;;) {
    if (LANE == 0) m->flag[0] = 0;
    SYNC;
    int moved = 0;
    for (int rep = 0; rep < 4; rep++) {
      for (int k = LANE; k < m->nused; k += LANES) {
        int kk = rep & 1 ? m->nused - 1 - k : k; int j = m->used[kk];
        u32 v = c[j], a = 0;
        for (int q = d->adj0[j]; q < d->adj0[j + 1]; q++) { int i = d->adj[q]; if (d->thru[i]) a |= c[i]; }
        a &= (u32)d->allow[j] & live & ~v;
        if (a) { c[j] = v | a; moved = 1; }
      }
      SYNC;
    }
    if (moved) m->flag[0] = 1;
    SYNC;
    if (!m->flag[0]) break;
    SYNC;
  }
  SYNC;
}

/* Returns pair or -1 in all lanes */
FN int best_pair(const Data *d, const State GL *s, Work GL *w, Room SH *m, float noise, int ban, u32 dice, int *price) {
  int R = d->h->r, n = d->h->n, top = -1, at = 0; float most = 0;
  u32 live0 = 0; int far = -1;
  if (LANE == 0) {
    int base = d->h->budget - s->cp;
    for (int r = 0; r < R; r++) {
      int bed = 1000;
      if (s->load[r] < d->rub[r]) bed = lodging(d, r, s->load[r] + 1) - lodging(d, r, s->load[r]) + toll(d, s, r);
      m->bed[r] = bed;
    }
    m->left = base;
  }
  SYNC;
  int left = m->left;
  for (int r = 0; r < R; r++) { int q = left - m->bed[r]; if (q >= 0) live0 |= 1u << r; if (q > far) far = q; }
  if (far > CAP) far = CAP;
  for (int z = 0; z < 4; z++) { EACH(i, n) m->cum[z][i] = 0; }
  SYNC;
  for (int L = 0; L <= far; L++) {
    u32 live = 0;
    for (int r = LANE; r < R; r += LANES) if (left - m->bed[r] >= L) live |= 1u << r;
    live = REDUCE_OR(live);
    if (!live) break;
    u32 SH *c = m->cum[L & 3]; const u32 SH *before = m->cum[(L + 3) & 3];
    EACH(j, n) {
      int used = s->use[j] > 0, cost = used ? 0 : d->cost[j];
      u32 v = L ? before[j] : 0;
      if (cost <= L && (cost || !used)) {
        const u32 SH *from = m->cum[(L - cost) & 3];
        u32 a = 0;
        if (cost) { for (int q = d->adj0[j]; q < d->adj0[j + 1]; q++) { int i = d->adj[q]; if (d->thru[i]) a |= from[i]; } }
        v |= a & (u32)d->allow[j];
      }
      c[j] = v;
    }
    SYNC;
    for (int r = LANE; r < R; r += LANES) {  /* towns enter at their own price */
      int j = d->rnode[r];
      if ((live >> r & 1) && (s->use[j] ? 0 : d->cost[j]) <= L) OR(c + j, 1u << r);
    }
    SYNC;
    /* nodes that cost nothing, used or not, settle together */
    settle(d, w, m, L, live);
    EACH(j, n) w->past[L][j] = c[j];
    EACH(t, d->h->t) {
      if (s->town[t] != NOBODY) continue;
      int j = d->tnode[t];
      u32 fresh = c[j] & ~(L ? before[j] : 0) & live;
      while (fresh) {
        int r = CTZ(fresh); fresh &= fresh - 1;
        int p = d->pairat[j * MAXR + r];
        if (p < 0 || p == ban) continue;
        float u = (hash(dice + p * 2654435761u) >> 8) * (1.0f / 16777216.0f);
        float v = gain(d, s, p) / (L + m->bed[r] + 0.3f) * (1.0f + noise * (u - 0.5f));
        if (v > most) { most = v; top = p; at = L; }
      }
    }
    SYNC;
  }
  top = REDUCE_BEST(most, top, &at); *price = at;
  return top;
}

/* The road of pair p back to town r, from what the pass wrote in w->past: a paid node steps to a
 * neighbor reached with less, and used nodes are crossed inside their own piece of road. */
FN int lay(const Data *d, State GL *s, Work GL *w, Room SH *m, int p, int r, int L) {
  if (LANE == 0) {
    int t = d->pt[p], i = d->tnode[t], start = d->rnode[r], len = 0;
    u32 bit = 1u << r;
    m->go = 0;
    while (len < MAXL) {
      w->road[t][len++] = (unsigned short)i;
      if (i == start) { m->go = 1; break; }
      int c = s->use[i] ? 0 : d->cost[i];
      if (c) {
        L -= c; if (L < 0) break;
        const u32 GL *past = w->past[L]; int next = -1;
        for (int q = d->adj0[i]; q < d->adj0[i + 1]; q++) { int j = d->adj[q]; if (d->thru[j] && (past[j] & bit)) { next = j; break; } }
        if (next < 0) break;
        i = next; continue;
      }
      /* walk the free piece breadth first until the town or a node that was paid for */
      const u32 GL *here = w->past[L];
      int h = 0, e = 0, end = -1;
      short GL *q0 = w->queue[0];
      q0[e++] = (short)i; w->dist[i] = 0; w->from[i] = -1;
      while (h < e && end < 0) {
        int u = q0[h++];
        for (int q = d->adj0[u]; q < d->adj0[u + 1]; q++) {
          int j = d->adj[q], free = s->use[j] || !d->cost[j];
          if (!d->thru[j] || !(here[j] & bit) || w->dist[j] != FAR) continue;
          if (!free && j != start) {
            /* it must really have been paid at this price, not reached from here */
            int cc = d->cost[j], fine = 0; if (cc > L) continue;
            for (int z = d->adj0[j]; z < d->adj0[j + 1]; z++) fine |= d->thru[d->adj[z]] && (w->past[L - cc][d->adj[z]] & bit);
            if (!fine) continue;
          }
          w->dist[j] = 0; w->from[j] = (short)u; q0[e++] = (short)j;
          if (j == start || !free) { end = j; break; }
        }
      }
      for (int k = 0; k < e; k++) w->dist[q0[k]] = FAR;
      if (end < 0) break;
      /* put the piece in the road from i on; `from` leads from the end back to i */
      int steps = 0; for (int u = end; u != i; u = w->from[u]) steps++;
      if (len + steps > MAXL) break;
      int at = len + steps - 1; for (int u = end; u != i; u = w->from[u]) w->road[t][at--] = (unsigned short)u;
      len += steps - 1;
      i = end;  /* written again by the loop */
    }
    if (m->go) { s->len[t] = (unsigned char)len; put_in(d, s, w, t, p, r); }
  }
  SYNC;
  return m->go;
}
FN void list_used(const Data *d, const State GL *s, Room SH *m) {
  if (LANE == 0) { int k = 0; for (int i = 0; i < d->h->n; i++) if ((s->use[i] || !d->cost[i]) && k < 512) m->used[k++] = (short)i; m->nused = k; }
  SYNC;
}
FN void sweep_move(const Data *d, State GL *s, Work GL *w, Room SH *m, Best GL *b, double heat, double *now, float noise) {
  int out[MAXK], nout = 0, in[MAXK], nin = 0, kr[MAXK], kp[MAXK], kl[MAXK], ban = -1;
  if (LANE == 0) {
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
        out[nout++] = t; take_out(d, s, w, t);
      }
      ban = kp[0];
    }
    m->flag[1] = ban;
  }
  SYNC;
  ban = m->flag[1];
  for (int turn = 0; turn < MAXK; turn++) {
    list_used(d, s, m);
    int price, p = best_pair(d, s, w, m, noise, ban, s->rng + turn, &price);
    if (p < 0) break;
    int r = 0; { int j = d->tnode[d->pt[p]]; for (int q = 0; q < d->h->r; q++) if (d->pairat[j * MAXR + q] == p) r = q; }
    if (!lay(d, s, w, m, p, r, price)) break;
    if (LANE == 0) in[nin++] = d->pt[p];
  }
  if (LANE == 0) {
    double v = score(d, s), diff = v - *now;
    (void)rnd(s);
    if (diff >= 0 || unit(s) < EXP((float)(diff / heat))) { *now = v; if (v > b->score) bring(d, s, v, b); }
    else {
      while (nin) take_out(d, s, w, in[--nin]);
      while (nout) { nout--; int t = out[nout]; s->len[t] = (unsigned char)kl[nout];
        for (int i = 0; i < kl[nout]; i++) w->road[t][i] = w->keep[nout][i];
        put_in(d, s, w, t, kp[nout], kr[nout]); }
    }
  }
  SYNC;
}
FN void sweep(const Data *d, State GL *s, Work GL *w, Room SH *m, Best GL *b, int steps, double hot, double cold, float noise) {
  double now = LANE == 0 ? score(d, s) : 0, heat = hot, fall = EXP((float)(LOG((float)(cold / hot)) / steps));
  EACH(i, MAXN) w->dist[i] = FAR;
  SYNC;
  for (int k = 0; k < steps; k++, heat *= fall) sweep_move(d, s, w, m, b, heat, &now, noise);
}
