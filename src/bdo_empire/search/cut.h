/* The cheapest wall between a worker node and its town, for empire_search.py's proof.
 *
 * In a solution of the relaxed model a road can be half open. If the walls (sets of nodes that
 * every road of the pair has to cross) are less open than the worker counts, the model gets the
 * rule it was missing: open(wall) >= worker. Max flow through nodes, each as wide as it is open.
 */
#define WIDE (2 * MAXN)
#define ROADS 16384
typedef struct {
  double through[MAXN], along[ROADS];
  int queue[WIDE], by[WIDE];
  signed char seen[WIDE];
} Water;
enum { SOURCE = -1, CROSS = -2, UNCROSS = -3, BACK = -10 };

/* adj, back: roads by node and the index of the opposite one. open: 0..1 of each node.
 * can: nodes that the town's workers may cross. Fills `wall` and returns its size, or 0 when
 * `need` gets through; `flow` is what does. Side 2i of a node is its entry and 2i+1 its exit. */
static int find_wall(int n, const int *adj0, const int *adj, const int *back, const double *open,
                     const unsigned char *can, int from, int town, double need, int *wall, double *flow, Water *w) {
  const double none = 1e-9;
  double total = 0;
  memset(w->through, 0, sizeof(w->through));
  memset(w->along, 0, adj0[n] * sizeof(double));
  for (;;) {
    int head = 0, tail = 0, there = 0;
    memset(w->seen, 0, 2 * n);
#define REACH(side, how) if (!w->seen[side]) { w->seen[side] = 1; w->by[side] = (how); w->queue[tail++] = (side); }
    REACH(2 * from + 1, SOURCE)
    while (head < tail && !there) {
      int side = w->queue[head++], i = side >> 1;
      if (side & 1) {
        for (int k = adj0[i]; k < adj0[i + 1]; k++)
          if (can[adj[k]] && adj[k] != from) REACH(2 * adj[k], k)
        if (i != from && w->through[i] > none) REACH(2 * i, UNCROSS)
      } else {
        if (open[i] - w->through[i] > none) { REACH(2 * i + 1, CROSS) there = i == town; }
        for (int k = adj0[i]; k < adj0[i + 1]; k++)
          if (can[adj[k]] && w->along[back[k]] > none) REACH(2 * adj[k] + 1, BACK - back[k])
      }
    }
#undef REACH
    if (!there) break;
    double more = need - total;
    for (int pass = 0; pass < 2; pass++) {
      for (int side = 2 * town + 1; side != 2 * from + 1;) {
        int i = side >> 1, how = w->by[side];
        if (how == CROSS) {
          if (pass) w->through[i] += more; else if (open[i] - w->through[i] < more) more = open[i] - w->through[i];
          side = 2 * i;
        } else if (how == UNCROSS) {
          if (pass) w->through[i] -= more; else if (w->through[i] < more) more = w->through[i];
          side = 2 * i + 1;
        } else if (how <= BACK) {
          int k = BACK - how;
          if (pass) w->along[k] -= more; else if (w->along[k] < more) more = w->along[k];
          side = 2 * adj[k];
        } else {
          if (pass) w->along[how] += more;
          side = 2 * adj[back[how]] + 1;
        }
      }
    }
    total += more;
    if (total >= need - 1e-7) { *flow = total; return 0; }
  }
  *flow = total;
  int size = 0;
  for (int i = 0; i < n; i++) if (w->seen[2 * i] && !w->seen[2 * i + 1]) wall[size++] = i;
  return size;
}
