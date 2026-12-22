# optimize_highspy.py

from highspy import Highs, ObjSense
from loguru import logger
from rustworkx import PyDiGraph

from bdo_empire.api_common import ANCADO_INNER_HARBOR_KEY, extract_base_empire
from bdo_empire.solver_highspy import SolverController, solve

SUPER_ROOT = 99999
# Objective penalty (in millions of silver/day) for missing an item goal entirely.
GOAL_PENALTY = 1e5
SCARCE_WEIGHT = 5
NAMED_WEIGHT = 5
# Ancado can only lodge workers when one of these ways to a near town is open.
ANCADO_PATHS = [[1321, 1327, 1328, 1329, 1376], [1321, 1327, 1328, 1329, 1330, 1375], [1339]]


def goal_weights(goals: dict[int, float], config: dict) -> dict[int, float]:
    """What missing each goal entirely costs, in the objective's millions of silver.

    An item that can't be bought ("scarce_goals") comes before the ones that can,
    and what the player asked for by name comes before the ingredients of the rest.
    """
    scarce = set(config.get("scarce_goals") or ())
    named = set(config.get("named_goals") or ())
    return {
        i: GOAL_PENALTY * (SCARCE_WEIGHT if i in scarce else 1) * (NAMED_WEIGHT if i in named else 1)
        for i in goals
    }


def fewest_terminals(budget: int) -> int:
    """A cutoff for the solver: 60% of the most nodes seen in empires of this budget."""
    most = round(
        3.98980981766944
        + 0.552618716162738 * budget
        + 2.98921916296481e-7 * budget**3
        - 0.000503850929485882 * budget**2
    )
    return int(most * 0.6)


def create_model(
    G: PyDiGraph,
    config: dict,
    prev_terminals_sets: None | dict = None,
) -> tuple[Highs, dict]:
    """Model with assignment and dynamic costs with flow from terminals to roots."""

    model = Highs()

    assert isinstance(G, PyDiGraph)
    assert G.attrs
    assert "farm_fence_value" in G.attrs
    assert "num_farm_fences" in G.attrs
    assert "root_indices" in G.attrs
    assert "terminals" in G.attrs

    farm_fence_value = G.attrs.get("farm_fence_value")
    num_farm_fences = G.attrs.get("num_farm_fences")
    base_farm_counts = G.attrs.get("base_farm_counts", {})
    base_farm_count = sum(base_farm_counts.values())
    available_farm_fences = num_farm_fences - base_farm_count
    logger.info(f"  Modelling with a farm fence value of {farm_fence_value} and {num_farm_fences} fences.")

    roots_indices = G.attrs["root_indices"]
    terminal_indices = G.attrs["terminals"]
    super_root_index = None
    super_terminal_indices = []
    for i in G.node_indices():
        if G[i].get("is_super_terminal", False):
            super_terminal_indices.append(i)
        if G[i]["waypoint_key"] == SUPER_ROOT:
            super_root_index = i

    # Variables
    # Node selection for each node in graph to determine if node is in forest.
    x = model.addBinaries(G.node_indices(), name=[f"x_{G[i]['waypoint_key']}" for i in G.node_indices()])

    # Root assignment selector for each terminal (terminal, root) pair
    x_t_r = {}
    for t in terminal_indices:
        tw = G[t]["waypoint_key"]
        for r in G[t]["prizes"]:
            rw = G[r]["waypoint_key"]
            x_t_r[(t, r)] = model.addBinary(name=f"xtr_{tw}_{rw}")
    for t in super_terminal_indices:
        x_t_r[(t, super_root_index)] = model.addBinary()

    # Previous model: allows for iterative optimization (growth of forest)
    # from a given set of terminal, root pairs
    if prev_terminals_sets:
        logger.info("using prev_model")
        for t, r in prev_terminals_sets.items():
            model.addConstr(x_t_r[(t, r)] == 1)
            model.addConstr(x[t] == 1)
            model.addConstr(x[r] == 1)

    # SOS1 - Capacity assignment selector for each root
    # Capacity has step-wise costs and must equal the terminal count assigned to the root.
    # capacity_cost: list[int] => {0, cost_1, cost_2, ...} for 0, 1, 2, ...
    # the zeroth index is the "empty" (non-selected) state for a given root
    c_r = {}
    for r in roots_indices:
        for c in range(len(G[r]["capacity_cost"])):
            c_r[(c, r)] = model.addBinary()

    # Farming assignment selector for each root.
    # Farming workers consume lodging capacity but do not participate in the network flow.
    # The optimizer may allocate any remaining fences across roots.
    farm_r = {}
    if available_farm_fences:
        for r in roots_indices:
            farm_r[r] = model.addIntegral(lb=0, ub=available_farm_fences)

    # Flow for root on arc (i,j); when root can transit from i to j
    f_r = {}
    for i, j in G.edge_list():
        common_rs = set(G[i]["transit_bounds"]) & set(G[j]["transit_bounds"])
        for r in common_rs:
            ub = min(G[i]["transit_bounds"][r], G[j]["transit_bounds"][r])
            f_r[(r, i, j)] = model.addVariable(lb=0, ub=ub)

    # Objective
    # Scale the prizes for the solver. The runner will use rounding to 1e6 for incumbent promotions.
    farm_prizes = model.qsum(farm_r.get(r, 0) * (farm_fence_value / 1e6) for r in roots_indices)
    prizes = model.qsum(
        x_t_r[(t, r)] * (prize / 1e6) for t in terminal_indices for r, prize in G[t]["prizes"].items()
    )

    # Item goals: minimum expected daily quantity per item (e.g. {5960: 40} => 40 Trace of Nature/day).
    # Goals are soft: a shortfall variable per goal carries a penalty far larger than any empire
    # value so the solver meets every reachable goal first and spends the remaining CP on silver.
    item_goals = resolve_item_goals(G, config)
    goal_shortfall = {}
    for item, target in item_goals.items():
        produced = model.qsum(
            x_t_r[(t, r)] * G[t]["yields"][r][item]
            for t in terminal_indices
            for r in G[t]["prizes"]
            if item in G[t].get("yields", {}).get(r, {}) and item not in G[t].get("cut_items", ())
        )
        shortfall = model.addVariable(lb=0, ub=target, name=f"goal_shortfall_{item}")
        goal_shortfall[item] = shortfall
        model.addConstr(produced + shortfall >= target, name=f"goal_{item}")
    weight = goal_weights(item_goals, config)
    goal_penalty = model.qsum(
        goal_shortfall[i] * (weight[i] / item_goals[i])
        for i in item_goals
    )

    model.setObjective(prizes + farm_prizes - goal_penalty, sense=ObjSense.kMaximize)

    # Hard Budget Constraint
    budget = config["budget"]
    capacity_cost = model.qsum(
        c_r[(c, r)] * cost for r in roots_indices for c, cost in enumerate(G[r]["capacity_cost"])
    )
    node_cost = model.qsum(x[i] * G[i]["need_exploration_point"] for i in G.node_indices())
    model.addConstr(capacity_cost + node_cost <= budget, name="budget")

    # (Terminal, root) assignment constraints

    # Minimum and Maximum bounds on number of terminals assigned
    least = fewest_terminals(budget)
    logger.info(f"*** Setting min terminal count cutoff = {least}")
    model.addConstr(model.qsum(x[t] for t in terminal_indices) >= least)

    # TODO: Recalculate upper bounds post 06/04/26 CP reduction patch with max p2w lodging.
    # model.addConstr(model.qsum(x[t] for t in terminal_indices) <= t_count_ub)

    for r in roots_indices:
        assigned = model.qsum(x_t_r[(t, r)] for t in terminal_indices if (t, r) in x_t_r)
        # Any terminal assigned to root selects root
        model.addConstr(assigned <= G[r]["ub"] * x[r])
    for t in terminal_indices:
        assigned = model.qsum(x_t_r[(t, r)] for r in G[t]["prizes"])
        # Any root assigned by terminal selects terminal
        model.addConstr(x[t] >= assigned)
        # Terminals may be assigned to at most a single root
        model.addConstr(assigned <= 1)
    if super_root_index is not None:
        # Super root must be selected
        model.addConstr(x[super_root_index] == 1)
        # All super terminals must be assigned to super root
        for t in super_terminal_indices:
            model.addConstr(x_t_r[(t, super_root_index)] == 1)
            model.addConstr(x[t] == 1)
    if available_farm_fences:
        # This assignment does not require any transit through the root, nor
        # does it require any exploration point accounting within the model,
        # it alters the model only through its usage of capacity.
        # NOTE: Base empire farmer workers already use the remaining farming fences.
        model.addConstr(model.qsum(farm_r[r] for r in roots_indices) <= available_farm_fences)

    # Ranked basins cuts
    basins = G.attrs.get("basins", {})
    for r, (basin_ts, cut_value, cut_nodes) in basins.items():
        outside_assigned = model.qsum(
            x_t_r[(t, r)] for t in terminal_indices if t not in basin_ts and (t, r) in x_t_r
        )
        model.addConstr(
            outside_assigned <= cut_value * model.qsum(x[b] for b in cut_nodes if b in G.node_indices())
        )

    # Node/flow based constraints
    # All flow is accumulated from terminals to roots
    flow_roots = roots_indices + ([super_root_index] if super_root_index is not None else [])
    terminal_and_roots = set(terminal_indices) | set(super_terminal_indices) | set(flow_roots)

    for i in G.node_indices():
        predecessors = G.predecessor_indices(i)
        successors = G.successor_indices(i)
        neighbors = set(predecessors) | set(successors)
        x_neighbors = [x[j] for j in neighbors]

        # Neighbor selection: redundant for selection but imposes a transitive
        # property to selected nodes to improve solution runtime.
        if i in terminal_and_roots:
            # A selected terminal or root must have at least one selected neighbor
            model.addConstr(model.qsum(x_neighbors) >= 1 * x[i])
        else:
            # A selected intermediate must have at least two selected neighbors
            model.addConstr(model.qsum(x_neighbors) >= 2 * x[i])

        for r in flow_roots:
            if r not in G[i]["transit_bounds"] or G[i]["transit_bounds"][r] == 0:
                continue

            r_ub = G[r]["ub"]
            in_flow = model.qsum(f_r[(r, j, i)] for j in predecessors if (r, j, i) in f_r)
            out_flow = model.qsum(f_r[(r, i, j)] for j in successors if (r, i, j) in f_r)

            # Node selection: any flow selects node
            model.addConstr(in_flow <= r_ub * x[i])
            model.addConstr(out_flow <= r_ub * x[i])

            # Flow
            if i == r:
                if r != super_root_index:
                    # Flow at root: all assigned terminals must be accounted for
                    model.addConstr(out_flow == 0)
                    model.addConstr(
                        in_flow == model.qsum(x_t_r[(t, r)] for t in terminal_indices if (t, r) in x_t_r)
                    )

                    # Capacity at root: capacity cost list has a no-cost 'empty' zeroth index with capacity 0
                    capacity_costs = G[r]["capacity_cost"]

                    # There must be only one selected capacity at each root
                    selected_capacity = model.qsum(c_r[(c, r)] for c in range(len(capacity_costs)))
                    model.addConstr(selected_capacity == 1)

                    # The selected capacity must fit the assigned and farming workers.
                    capacity_limit = model.qsum(c * c_r[(c, r)] for c in range(len(capacity_costs)))
                    if available_farm_fences or base_farm_count:
                        model.addConstr(
                            in_flow + farm_r.get(r, 0) + base_farm_counts.get(r, 0) == capacity_limit
                        )
                    else:
                        model.addConstr(in_flow == capacity_limit)
                else:
                    # Flow at SUPER_ROOT is only allowed for incoming SUPER_TERMINAL transit
                    # Super root has no capacity limit or capacity cost.
                    model.addConstr(out_flow == 0)
                    model.addConstr(in_flow == len(super_terminal_indices))
                    model.addConstr(in_flow == model.qsum(x_t_r[(t, r)] for t in super_terminal_indices))

            elif i in terminal_indices and (i, r) in x_t_r:
                # Flow at terminal: assigned terminals have one unit of out_flow.
                # Terminals are leaf nodes so in_flow is zero
                model.addConstr(out_flow == x_t_r[(i, r)])
                model.addConstr(in_flow == 0)

            elif i in super_terminal_indices and r == super_root_index:
                # Flow at super terminal
                model.addConstr(out_flow - in_flow == 1)

            else:
                # Flow at intermediate node
                model.addConstr(out_flow - in_flow == 0)

    # Ancado Inner Harbor Special Case Handling (see ANCADO_PATHS).
    # If selected for any reason (including farm fences), it must be connected to a near town.
    # There are three connection paths to select from...
    ancado_node_id = G.attrs["node_key_by_index"].inv[ANCADO_INNER_HARBOR_KEY]

    connect_sets_indices = [
        [G.attrs["node_key_by_index"].inv[i] for i in path] for path in ANCADO_PATHS
    ]

    connect_vars = []
    for i, connect_set in enumerate(connect_sets_indices):
        connect_var = model.addBinary(name=f"x_ancado_connect_{i}")
        connect_vars.append(connect_var)
        model.addConstr(model.qsum([x[i] for i in connect_set]) >= len(connect_set) * connect_var)
    # If Ancado capacity 0 is not selected, then at least one connection path must be selected.
    model.addConstr(model.qsum(connect_vars) >= 1 - c_r[(0, ancado_node_id)])

    return model, {
        "x": x,
        "x_t_r": x_t_r,
        "c_r": c_r,
        "f_r": f_r,
        "farm_r": farm_r,
        "goal_shortfall": goal_shortfall,
    }


def max_item_yields(G: PyDiGraph) -> dict[int, float]:
    """Daily quantity of each item if every node that drops it had a worker (best town per node).

    Nodes that viability.py cut for an item don't count for it.
    """
    best: dict[int, float] = {}
    for t in G.node_indices():
        per_item: dict[int, float] = {}
        for yields in G[t].get("yields", {}).values():
            for item, qty in yields.items():
                per_item[item] = max(per_item.get(item, 0.0), qty)
        for item, qty in per_item.items():
            if item in G[t].get("cut_items", ()):
                continue
            best[item] = best.get(item, 0.0) + qty
    return best


def resolve_item_goals(G: PyDiGraph, config: dict) -> dict[int, float]:
    """Daily targets: explicit "item_goals" plus "item_shares" (fraction of all nodes' output)."""
    goals = {int(k): float(v) for k, v in (config.get("item_goals") or {}).items() if float(v) > 0}
    shares = {int(k): float(v) for k, v in (config.get("item_shares") or {}).items() if float(v) > 0}
    if shares:
        best = max_item_yields(G)
        for item, share in shares.items():
            target = min(share, 1.0) * best.get(item, 0.0)
            if target > 0:
                goals[item] = max(goals.get(item, 0.0), target)
    return goals


def report_item_goals(G: PyDiGraph, model: Highs, vars: dict, config: dict) -> dict[int, float]:
    """Print expected daily quantity produced for each item goal by the solution."""
    item_goals = resolve_item_goals(G, config)
    if not item_goals:
        return {}
    produced = {item: 0.0 for item in item_goals}
    for (t, r), var in vars["x_t_r"].items():
        if round(model.variableValue(var)) != 1:
            continue
        for item, qty in G[t].get("yields", {}).get(r, {}).items():
            if item in produced:
                produced[item] += qty
    print("Item goals (expected per day):")
    for item, target in item_goals.items():
        status = "OK" if produced[item] >= target * 0.999 else "SHORT"
        print(f"  {item:>7}: {produced[item]:10.1f} / {target:10.1f}  {status}")
    return produced


def optimize(
    data: dict,
    controller: SolverController,
) -> tuple[Highs, dict]:
    """Create and solve the MIP problem for the given graph and configuration."""
    G = data["solver_graph"]
    assert isinstance(G, PyDiGraph)

    if data["base_empire"] is not None:
        prev_terminals_sets, base_farm_counts = extract_base_empire(G, data["base_empire"])
    else:
        prev_terminals_sets = {}
        base_farm_counts = {}
    G.attrs["base_farm_counts"] = base_farm_counts

    print(
        f"\nSolving:  graph with {G.num_nodes()} nodes and {G.num_edges()} arcs"
        f"\n  Using:  budget of {data['config']['budget']}"
    )

    print("Creating mip model...")
    model, vars = create_model(G, data["config"], prev_terminals_sets=prev_terminals_sets)
    vars["base_farm_counts"] = base_farm_counts

    print("Solving mip problem...")
    if "engine" in data["config"]:  # the guided journey
        from bdo_empire.empire_search import search

        model, vars["search"] = search(G, model, vars, data["config"], controller)
    else:
        model = solve(model, data["config"], controller)
    report_item_goals(G, model, vars, data["config"])

    return model, vars
