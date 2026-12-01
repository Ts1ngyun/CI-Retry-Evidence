"""Cut diagnostics for the crossed CI recovery-count model. Python standard library."""
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "submission" / "core"))
from crossed import capacity_model


@dataclass
class Result:
    width: int
    endpoint: int
    component: int
    local: int
    greedy: int
    augmentations: int
    flow: dict
    cells: frozenset | None
    batches: frozenset | None


def cut_cost(left, right, intersections, cells, batches):
    """Cost in the original network. Cells and batches are on the source side."""
    return (sum(v for j, v in left.items() if j not in cells)
            + sum(v for i, v in right.items() if i in batches)
            + sum(int(v) for (i, j), v in intersections.items() if j in cells and i not in batches))


def solve(sizes, budgets, positions, counts, *, certificate=False):
    left, right = capacity_model(sizes, budgets, positions, counts)
    endpoint = min(sum(left.values()), sum(right.values()))
    clipped = {(i, j): min(int(v), left[j], right[i]) for (i, j), v in positions.items()
               if v and left[j] and right[i]}
    # The node tags also allow identical IDs on opposite sides.
    neighbors = defaultdict(list)
    degree = defaultdict(int)
    used_left, used_right, flow = defaultdict(int), defaultdict(int), {}
    for (i, j), cap in clipped.items():
        u, v = (0, j), (1, i)
        neighbors[u].append(v)
        neighbors[v].append(u)
        degree[u] += cap
        degree[v] += cap
        amount = min(cap, left[j] - used_left[j], right[i] - used_right[i])
        if amount:
            flow[i, j] = amount
            used_left[j] += amount
            used_right[i] += amount
    seen = set()
    component = local = 0
    for root in neighbors:
        if root in seen:
            continue
        queue = [root]
        seen.add(root)
        totals, clipped_totals = [0, 0], [0, 0]
        while queue:
            u = queue.pop()
            side, name = u
            cap = (left if side == 0 else right)[name]
            totals[side] += cap
            clipped_totals[side] += min(cap, degree[u])
            for v in neighbors[u]:
                if v not in seen:
                    seen.add(v)
                    queue.append(v)
        component += min(totals)
        local += min(clipped_totals)

    greedy = value = sum(flow.values())
    augmentations = 0
    while value < local:
        queue = deque((0, j) for j in used_left if used_left[j] < left[j])
        parent = {u: None for u in queue}
        target = None
        while queue and target is None:
            u = queue.popleft()
            for v in neighbors[u]:
                if v in parent:
                    continue
                if u[0] == 0:
                    pair = v[1], u[1]
                    residual = clipped[pair] - flow.get(pair, 0)
                else:
                    pair = u[1], v[1]
                    residual = flow.get(pair, 0)
                if residual:
                    parent[v] = (u, residual, pair)
                    if v[0] == 1 and used_right[v[1]] < right[v[1]]:
                        target = v
                        break
                    queue.append(v)
        if target is None:
            break
        u = target
        amount = right[u[1]] - used_right[u[1]]
        path = []
        while parent[u] is not None:
            predecessor, residual, pair = parent[u]
            amount = min(amount, residual)
            path.append((u[0], pair))
            u = predecessor
        amount = min(amount, left[u[1]] - used_left[u[1]])
        for forward, pair in path:
            flow[pair] = flow.get(pair, 0) + (amount if forward else -amount)
        used_left[u[1]] += amount
        used_right[target[1]] += amount
        value += amount
        augmentations += 1

    cells = batches = None
    if certificate:
        # Recover the canonical source-side cut in the ORIGINAL network, including
        # edges adjacent to zero-capacity nodes. Clipping can change the minimizer.
        forward, backward = defaultdict(list), defaultdict(list)
        for (i, j), capacity in positions.items():
            amount = flow.get((i, j), 0)
            if amount < capacity:
                forward[j].append(i)
            if amount:
                backward[i].append(j)
        cells = {j for j in left if used_left[j] < left[j]}
        batches = set()
        queue = deque((0, j) for j in cells)
        while queue:
            side, name = queue.popleft()
            if side == 0:
                for i in forward[name]:
                    if i not in batches:
                        batches.add(i)
                        queue.append((1, i))
            else:
                if used_right[name] < right[name]:
                    raise AssertionError("a residual path reaches the sink")
                for j in backward[name]:
                    if j not in cells:
                        cells.add(j)
                        queue.append((0, j))
        cells, batches = frozenset(cells), frozenset(batches)
        if cut_cost(left, right, positions, cells, batches) != value:
            raise AssertionError("flow/cut objective mismatch")
    return Result(value, endpoint, component, local, greedy, augmentations,
                  {pair: v for pair, v in flow.items() if v}, cells, batches)
