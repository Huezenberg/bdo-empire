/* Empire search: many annealing walks side by side, each made of passes over the map.
 * One pass is bit-parallel: one 32-bit word holds "which towns reach this node", so one pass over the
 * map prices every worker node for every town at once. */
#include "walk.h"
#define CAP 40     /* CP that a new road can cost */
#define NOISE 0.3f
#define MAXM 700   /* nodes that roads cross */
#define MAXE 1800  /* roads among them, both ways */
#define MAXH 420   /* worker nodes */
typedef unsigned int u32;
typedef struct Room {
  int m, t;
  /* the map, close at hand */
  unsigned short row[MAXM + 1], next[MAXE], hook[MAXH]; u32 allow[MAXM];
  /* one pass */
  u32 cum[4][MAXM];          /* towns that reach each node paying up to L, for the last 4 levels */
  u32 had[MAXH];             /* towns that have reached each worker node */
  unsigned char price[MAXM], tprice[MAXH];
  short line[MAXM];          /* free nodes; then lay's queue */
  float rate[MAXG], miss[MAXG];
  unsigned char seen[MAXM]; short from[MAXM];
  int bed[32];
} Room;
#define EACH(i, n) for (int i = 0; i < (n); i++)

FN u32 hash(u32 x) { x ^= x >> 16; x *= 0x7feb352d; x ^= x >> 15; x *= 0x846ca68b; return x ^ (x >> 16); }

FN void unfold(const Data *d, Room *m) {
  m->m = d->h->m; m->t = d->h->t; m->row[d->h->m] = (unsigned short)d->radj0[d->h->m];
  EACH(i, d->h->m) {
    m->allow[i] = (u32)d->allow[i]; m->row[i] = (unsigned short)d->radj0[i]; m->seen[i] = 0;
    for (int q = d->radj0[i]; q < d->radj0[i + 1]; q++) m->next[q] = (unsigned short)d->radj[q];
  }
  EACH(t, d->h->t) m->hook[t] = (unsigned short)d->hook[t];
}
FN u32 around(const Room *m, const u32 *c, int j) {
  u32 a = 0;
  for (int q = m->row[j], e = m->row[j + 1]; q < e; q++) a |= c[m->next[q]];
  return a;
}
/* used nodes pass at no price: settle them among themselves */
FN void settle(Room *m, u32 *c, u32 live, int mine) {
  for (int moved = 1; moved;) {
    moved = 0;
    for (int rep = 0; rep < 4; rep++)
      for (int k = 0; k < mine; k++) {
        int j = m->line[rep & 1 ? mine - 1 - k : k];
        u32 v = c[j], a = around(m, c, j) & m->allow[j] & live & ~v;
        if (a) { c[j] = v | a; moved = 1; }
      }
  }
}
FN float worth(const Data *d, const Room *m, int p) {
  float v = (float)d->prize[p];
  for (int k = 0; k < MAXY; k++) {
    int g = d->yitem[p * MAXY + k];
    if (g < 0) break;
    float q = (float)d->yqty[p * MAXY + k], miss = m->miss[g];
    v += m->rate[g] * (q < miss ? q : miss);
  }
  return v;
}

/* The pair that pays best for its CP, a little at random, or -1. */
FN int best_pair(const Data *d, const State *s, Work *w, Room *m, float noise, int ban, u32 dice, int *price) {
  int R = d->h->r, n = m->m, top = -1, at = 0; float most = 0;
  int far = -1, left = d->h->budget - s->cp, mine = 0;
  EACH(r, R)
    m->bed[r] = s->load[r] < d->rub[r] ? lodging(d, r, s->load[r] + 1) - lodging(d, r, s->load[r]) + toll(d, s, r) : 1000;
  EACH(i, n) {
    int c = s->use[i] ? 0 : d->cost[i];
    m->price[i] = (unsigned char)c;
    if (!c) m->line[mine++] = (short)i;
    for (int z = 0; z < 4; z++) m->cum[z][i] = 0;
  }
  EACH(t, m->t) { m->had[t] = s->town[t] == NOBODY ? 0 : ~0u; m->tprice[t] = (unsigned char)d->cost[d->tnode[t]]; }
  EACH(g, d->h->g) {
    double miss = d->target[g] - s->got[g];
    m->miss[g] = miss > 0 ? (float)miss : 0; m->rate[g] = (float)(d->weight[g] / d->target[g]);
  }
  for (int r = 0; r < R; r++) { int q = left - m->bed[r]; if (q > far) far = q; }
  if (far > CAP) far = CAP;
  for (int L = 0; L <= far; L++) {
    u32 live = 0;
    for (int r = 0; r < R; r++) live |= (u32)(left - m->bed[r] >= L) << r;
    u32 *c = m->cum[L & 3]; const u32 *before = m->cum[(L + 3) & 3];
    EACH(j, n) {
      int cost = m->price[j];
      u32 v = L ? before[j] : 0;
      if (cost && cost <= L) v |= around(m, m->cum[(L - cost) & 3], j) & m->allow[j];
      c[j] = v;
    }
    EACH(r, R) {  /* towns enter at their own price */
      int j = d->rnode[r];
      if ((live >> r & 1) && m->price[j] <= L) c[j] |= 1u << r;
    }
    settle(m, c, live, mine);
    EACH(j, n) w->past[L][j] = c[j];
    EACH(t, m->t) {
      int cost = m->tprice[t];
      if (cost > L) continue;
      u32 had = m->had[t], fresh = m->cum[(L - cost) & 3][m->hook[t]] & ~had & live;
      if (!fresh) continue;
      m->had[t] = had | fresh;
      int j = d->tnode[t];
      while (fresh) {
        int r = CTZ(fresh); fresh &= fresh - 1;
        int p = d->pairat[j * MAXR + r];
        if (p < 0 || p == ban) continue;
        float u = (hash(dice + p * 2654435761u) >> 8) * (1.0f / 16777216.0f);
        float v = worth(d, m, p) / (L + m->bed[r] + 0.3f) * (1.0f + noise * (u - 0.5f));
        if (v > most) { most = v; top = p; at = L | r << 8; }
      }
    }
  }
  *price = at;
  return top;
}

/* The road of pair p back to town r, from what the pass wrote in w->past: a paid node steps to a
 * neighbor reached with less, and used nodes are crossed inside their own piece of road. */
FN int lay(const Data *d, State *s, Work *w, Room *m, int p, int r, int L) {
  int t = d->pt[p], i = m->hook[t], start = d->rnode[r], len = 1;
  u32 bit = 1u << r;
  w->road[t][0] = (unsigned short)d->tnode[t];
  L -= m->tprice[t];
  while (len < MAXL) {
    w->road[t][len++] = (unsigned short)i;
    if (i == start) { s->len[t] = (unsigned char)len; put_in(d, s, w, t, p, r); return 1; }
    int c = m->price[i];
    if (c) {
      L -= c; if (L < 0) break;
      const u32 *past = w->past[L]; int next = -1;
      for (int q = m->row[i]; q < m->row[i + 1]; q++) { int j = m->next[q]; if (past[j] & bit) { next = j; break; } }
      if (next < 0) break;
      i = next; continue;
    }
    /* walk the free piece breadth first until the town or a node that was paid for */
    const u32 *here = w->past[L];
    int h = 0, e = 0, end = -1;
    short *q0 = m->line;
    q0[e++] = (short)i; m->seen[i] = 1;
    while (h < e && end < 0) {
      int u = q0[h++];
      for (int q = m->row[u]; q < m->row[u + 1]; q++) {
        int j = m->next[q], free = !m->price[j];
        if (!(here[j] & bit) || m->seen[j]) continue;
        if (!free && j != start) {
          /* it must really have been paid at this price, not reached from here */
          int cc = m->price[j], fine = 0; if (cc > L) continue;
          for (int z = m->row[j]; z < m->row[j + 1]; z++) fine |= (w->past[L - cc][m->next[z]] & bit) != 0;
          if (!fine) continue;
        }
        m->seen[j] = 1; m->from[j] = (short)u; q0[e++] = (short)j;
        if (j == start || !free) { end = j; break; }
      }
    }
    for (int k = 0; k < e; k++) m->seen[q0[k]] = 0;
    if (end < 0) break;
    /* put the piece in the road from i on; `from` leads from the end back to i */
    int steps = 0; for (int u = end; u != i; u = m->from[u]) steps++;
    if (len + steps > MAXL) break;
    int at = len + steps - 1; for (int u = end; u != i; u = m->from[u]) w->road[t][at--] = (unsigned short)u;
    len += steps - 1;
    i = end;  /* written again by the loop */
  }
  return 0;
}
/* Take a few pairs out, put the best ones in until nothing fits, and keep it or go back. */
FN void sweep_move(const Data *d, State *s, Work *w, Room *m, Best *b, double heat, double *now, float noise) {
  int out[MAXK], nout = 0, in[MAXK], nin = 0, kr[MAXK], kp[MAXK], kl[MAXK], ban = -1;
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
  for (int turn = 0; turn < MAXK; turn++) {
    int price, p = best_pair(d, s, w, m, noise, ban, s->rng + turn, &price);
    if (p < 0) break;
    int r = price >> 8;
    if (!lay(d, s, w, m, p, r, price & 255)) break;
    in[nin++] = d->pt[p];
  }
  double v = score(d, s), diff = v - *now;
  (void)rnd(s);
  if (diff >= 0 || unit(s) < expf((float)(diff / heat))) { *now = v; if (v > b->score) bring(d, s, v, b); }
  else {
    while (nin) take_out(d, s, w, in[--nin]);
    while (nout) { nout--; int t = out[nout]; s->len[t] = (unsigned char)kl[nout];
      for (int i = 0; i < kl[nout]; i++) w->road[t][i] = w->keep[nout][i];
      put_in(d, s, w, t, kp[nout], kr[nout]); }
  }
}
/* `steps` moves, cooling from `hot` to `cold`. */
FN void sweep(const Data *d, State *s, Work *w, Room *m, Best *b, int steps, double hot, double cold, float noise) {
  double now = score(d, s), heat = hot, fall = expf((float)(logf((float)(cold / hot)) / steps));
  unfold(d, m);
  for (int k = 0; k < steps; k++, heat *= fall) sweep_move(d, s, w, m, b, heat, &now, noise);
}
