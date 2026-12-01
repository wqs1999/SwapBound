"""计算四线状态图上的最短路径费用及端点费用。

Compute shortest-path and endpoint costs in the four-wire state graph.
"""

from collections import deque
from functools import lru_cache
import heapq
from . import state_graph as capped


@lru_cache(maxsize=16)
# 固定抽象图上求最少转换次数；普通非恒等转换费用一，所以用 BFS。
# Use BFS on the fixed abstract graph to count transitions: every ordinary nonidentity
# transition costs one.
def distances(restrictions):
    masks, transitions = capped.kernel(restrictions)
    index = {mask: i for i, mask in enumerate(masks)}
    table = []
    for start in masks:
        known, pending = {start: 0}, deque([start])
        while pending:
            current = pending.popleft()
            for target in transitions[index[current]]:
                if target not in known:
                    known[target] = known[current] + 1
                    pending.append(target)
        table.append(tuple(known.get(mask) for mask in masks))
    return masks, tuple(table)


@lru_cache(maxsize=16)
# 状态含义不变，改用端点费用，多种同起止状态实现取费用最低者。
# Keep the same states but charge endpoints. Among realizations of a transition, use the lowest
# cost.
def endpoint_distances(restrictions):
    restrictions = capped.rules_tuple(restrictions)
    masks = tuple(
        mask for mask in range(64) if capped.admissible(capped.graph(4, mask), restrictions)
    )
    index = {mask: i for i, mask in enumerate(masks)}
    edges = [{mask: 0} for mask in masks]

    def add(before, after, units):
        row = edges[index[before]]
        row[after] = min(row.get(after, units), units)

    for mask in masks:
        graph = capped.graph(4, mask)
        for u, v in capped.PAIRS:
            if v in graph[u]:
                positions = list(range(4))
                positions[u], positions[v] = positions[v], positions[u]
                # 组内交换两个本组端点，费用二。
                # An internal SWAP moves two group endpoints and costs two units.
                add(mask, capped.mask_at(graph, positions), 2)
    for mask in range(1024):
        graph = capped.graph(5, mask)
        if not capped.admissible(graph, restrictions):
            continue
        before = capped.mask_at(graph, range(4))
        for u in range(4):
            if 4 in graph[u]:
                positions = list(range(4))
                positions[u] = 4
                # 组外身份不跟踪，只计被移动的那个本组端点，费用一。
                # An external SWAP moves one tracked endpoint and costs one unit; the outside
                # identity is untracked.
                add(before, capped.mask_at(graph, positions), 1)
    if any(
        edges[index[target]].get(source) != units
        for source, row in zip(masks, edges)
        for target, units in row.items()
    ):
        raise ValueError("asymmetric endpoint charge kernel")
    # 费用不再全为一，使用非负权 Dijkstra 而非普通 BFS。
    # Use Dijkstra for nonnegative costs because edge costs can now differ.
    metric = []
    for source in masks:
        distance, pending = {source: 0}, [(0, source)]
        while pending:
            paid, current = heapq.heappop(pending)
            if paid != distance[current]:
                continue
            for target, units in edges[index[current]].items():
                value = paid + units
                if target not in distance or value < distance[target]:
                    distance[target] = value
                    heapq.heappush(pending, (value, target))
        metric.append(tuple(distance.get(target) for target in masks))
    return masks, tuple(tuple(sorted(row.items())) for row in edges), tuple(metric)


def unit_cap(rows, masks, edges):
    """调用方已排除零费用，这里精确检查总费用不超过一个单位是否可行。

    Given that zero cost was ruled out, check exactly whether a cost of at most one unit is
    feasible.
    """
    failed, visits = [], 0
    for before, following in zip(masks, edges):
        zero = capped.saturate(rows, bytearray(len(rows)), before)
        visits += len(rows)
        for after, units in following:
            if units != 1:
                continue
            done = capped.saturate(rows, zero, after)
            visits += len(rows)
            blocked = next((i for i, value in enumerate(done) if not value), None)
            if blocked is None:
                return {
                    "lower_bound_units": 1,
                    "one_unit_transition": [before, after],
                    "failed_transitions": failed,
                    "gate_visits": visits,
                }
            failed.append([before, after, blocked])
    return {
        "lower_bound_units": 2,
        "one_unit_transition": None,
        "failed_transitions": failed,
        "gate_visits": visits,
    }


@lru_cache(maxsize=16)
# 先记录某次状态变化可能移动的逻辑端点 footprint，暂不指定费用。
# Record which logical endpoints a transition might move before assigning any costs.
def transition_support(restrictions):
    restrictions = capped.rules_tuple(restrictions)
    masks = tuple(
        mask for mask in range(64) if capped.admissible(capped.graph(4, mask), restrictions)
    )
    index = {mask: i for i, mask in enumerate(masks)}
    # 保持相同状态可以不移动，footprint=0，不能强制对恒等状态收费。
    # Keeping the state requires no move: allow an empty footprint with zero cost.
    support = [{mask: {0}} for mask in masks]

    def add(source, target, footprint):
        support[index[source]].setdefault(target, set()).add(footprint)

    for mask in masks:
        graph = capped.graph(4, mask)
        for u, v in capped.PAIRS:
            if v in graph[u]:
                positions = list(range(4))
                positions[u], positions[v] = positions[v], positions[u]
                add(mask, capped.mask_at(graph, positions), (1 << u) | (1 << v))
    for mask in range(1024):
        graph = capped.graph(5, mask)
        if not capped.admissible(graph, restrictions):
            continue
        before = capped.mask_at(graph, range(4))
        for u in range(4):
            if 4 in graph[u]:
                positions = list(range(4))
                positions[u] = 4
                add(before, capped.mask_at(graph, positions), 1 << u)
    return masks, tuple(
        tuple((t, tuple(sorted(footprints))) for t, footprints in sorted(row.items()))
        for row in support
    )


@lru_cache(maxsize=256)
# 同一状态变化可能有多种端点实现，按本次权重取最便宜者，是乐观放松。
# A transition may have several endpoint footprints. Taking the cheapest under the current
# weights gives an optimistic relaxation.
def weighted_distances(restrictions, weights):
    weights = validate_weights(weights)
    masks, support = transition_support(restrictions)
    edges = tuple(
        tuple(
            (
                target,
                min(
                    sum(weights[q] for q in range(4) if footprint & (1 << q))
                    for footprint in footprints
                ),
            )
            for target, footprints in row
        )
        for row in support
    )
    lookup = {mask: dict(row) for mask, row in zip(masks, edges)}
    if any(lookup[t].get(s) != cost for s, row in lookup.items() for t, cost in row.items()):
        raise ValueError("asymmetric weighted state edges")
    # 权重改变会改变最短路，必须使用当前费用配置重新计算。
    # Changing weights can change shortest paths. Recompute distances for the current costs.
    metric = []
    for source in masks:
        known, pending = {source: 0}, [(0, source)]
        while pending:
            value, current = heapq.heappop(pending)
            if value != known[current]:
                continue
            for target, units in lookup[current].items():
                candidate = value + units
                if target not in known or candidate < known[target]:
                    known[target] = candidate
                    heapq.heappush(pending, (candidate, target))
        metric.append(tuple(known.get(t) for t in masks))
    return masks, edges, tuple(metric)


def validate_weights(weights):
    weights = tuple(weights)
    if len(weights) != 4 or any(type(w) is not int or w not in (0, 1, 2) for w in weights):
        raise ValueError("four nonnegative integer weights0/1/2 required")
    return weights
