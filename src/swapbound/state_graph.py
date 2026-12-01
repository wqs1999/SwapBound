"""构造四线邻接状态及其抽象转换，检查是否至少需要两次移动。

Build four-wire adjacency states and abstract transitions; test whether at least two moves
are required.
"""

from functools import lru_cache
from itertools import combinations
import time


PAIRS = tuple(combinations(range(4), 2))


PAIR_BIT = {pair: 1 << i for i, pair in enumerate(PAIRS)}


def rules_tuple(rules):
    d, bipartite, squarefree = rules
    if type(d) is not int or d < 1 or type(bipartite) is not bool or type(squarefree) is not bool:
        raise ValueError("invalid hardware restrictions")
    return d, bipartite, squarefree


def graph(n, mask):
    neighbors = [set() for _ in range(n)]
    for i, (u, v) in enumerate(combinations(range(n), 2)):
        if mask & (1 << i):
            neighbors[u].add(v)
            neighbors[v].add(u)
    return neighbors


def admissible(neighbors, rules):
    degree, require_bipartite, require_squarefree = rules
    if max(map(len, neighbors), default=0) > degree:
        return False
    if require_squarefree and any(
        len(neighbors[u] & neighbors[v]) > 1 for u, v in combinations(range(len(neighbors)), 2)
    ):
        return False
    if require_bipartite:
        colors = [-1] * len(neighbors)
        for root in range(len(neighbors)):
            if colors[root] >= 0:
                continue
            colors[root], pending = 0, [root]
            while pending:
                u = pending.pop()
                for v in neighbors[u]:
                    if colors[v] == colors[u]:
                        return False
                    if colors[v] < 0:
                        colors[v] = 1 - colors[u]
                        pending.append(v)
    return True


def mask_at(neighbors, positions):
    return sum(1 << i for i, (u, v) in enumerate(PAIRS) if positions[v] in neighbors[positions[u]])


@lru_cache(maxsize=16)
# 构造覆盖真实交换投影的乐观转换集合，允许额外的不真实可行转换以降低费用。
# Include each projected physical SWAP. Extra abstract transitions may lower the cost,
# preserving a lower bound.
def kernel(rules):
    rules = rules_tuple(rules)
    # 枚举固定六十四个匿名图，不是 N 选四个物理位置，也不是 n 选四个逻辑比特。
    # Enumerate the 64 anonymous graphs on four vertices, independently of the numbers of
    # physical and logical qubits.
    masks = tuple(mask for mask in range(64) if admissible(graph(4, mask), rules))
    following = {mask: {mask} for mask in masks}
    # 组内交换：互换两个逻辑身份所占位置，读取变化后的邻接 mask。
    # For an internal SWAP, exchange the positions of two logical labels and read the resulting
    # adjacency mask.
    for before in masks:
        neighbors = graph(4, before)
        for u, v in PAIRS:
            if v in neighbors[u]:
                positions = list(range(4))
                positions[u], positions[v] = positions[v], positions[u]
                following[before].add(mask_at(neighbors, positions))
    # 临时第五个匿名位置代表组外相邻位置；十对边只有固定一千零二十四个图。
    # 并不是把实际硬件限制成五个节点。
    # A temporary fifth vertex represents an adjacent outside position. Ten possible edges give
    # 1,024 graphs regardless of hardware size.
    for mask in range(1024):
        neighbors = graph(5, mask)
        if not admissible(neighbors, rules):
            continue
        before = mask_at(neighbors, range(4))
        for u in range(4):
            if 4 in neighbors[u]:
                positions = list(range(4))
                positions[u] = 4
                following[before].add(mask_at(neighbors, positions))
    if any(
        after not in following or before not in following[after]
        for before in masks
        for after in following[before]
    ):
        raise ValueError("non-hereditary or irreversible abstract kernel")
    return masks, tuple(tuple(sorted(following[mask])) for mask in masks)


def compile_dag(demands):
    """为每个门保存两个前驱指针，无需构造与门数等长的位集或枚举已执行门的集合。

    Store two predecessor pointers per gate, avoiding gate-sized bitsets and enumeration of
    executed-gate subsets.
    """
    latest, rows, union = [-1] * 4, [], 0
    for i, (u, v) in enumerate(demands):
        if not all(type(q) is int and 0 <= q < 4 for q in (u, v)) or u == v:
            raise ValueError("invalid four-wire demand")
        bit = PAIR_BIT[tuple(sorted((u, v)))]
        rows.append((bit, latest[u], latest[v]))
        union |= bit
        latest[u] = latest[v] = i
    return rows, union


def saturate(rows, initial, mask):
    """按拓扑序扫描一次，找出布局状态固定时所有可执行且前驱已满足的门。

    Scan once in topological order to find all executable gates whose predecessors are
    satisfied in a fixed layout state.
    """
    done = bytearray(initial)
    for i, (bit, a, b) in enumerate(rows):
        if not done[i] and mask & bit and (a < 0 or done[a]) and (b < 0 or done[b]):
            done[i] = 1
    return done


def compute(demands, restrictions):
    start = time.perf_counter()
    restrictions = rules_tuple(restrictions)
    rows, union = compile_dag(demands)
    result = {
        "restrictions": list(restrictions),
        "events": len(rows),
        "union_mask": union,
        "scope": "min_of_four_wire_abstract_DAG_optimum_and_2_not_exact_QCM",
        "work": {"saturations": 0, "gate_visits": 0, "transition_tests": 0},
        "kernel_seconds": 0.0,
    }
    # 并图通过必要条件则这个放松给零，不是证明真实最优值为零。
    # Passing the union-graph checks gives zero in this relaxation. It does not establish a
    # zero optimum.
    if admissible(graph(4, union), restrictions):
        result.update(lower_bound=0, zero_mask=union, one_transition=None, failed_transitions=[])
    else:
        tick = time.perf_counter()
        masks, transitions = kernel(restrictions)
        result["kernel_seconds"] = time.perf_counter() - tick
        failures, feasible = [], None
        empty = bytearray(len(rows))
        # 转换前后分别尽量执行；所有一次转换组合都不够则证至少二，不是恰好二。
        # Execute as many gates as possible before and after each candidate transition. If
        # every one-transition case fails, at least two moves are required.
        for before, following in zip(masks, transitions):
            zero = saturate(rows, empty, before)
            result["work"]["saturations"] += 1
            for after in following:
                if after == before:
                    continue
                result["work"]["transition_tests"] += 1
                done = saturate(rows, zero, after)
                result["work"]["saturations"] += 1
                blocked = next((i for i, value in enumerate(done) if not value), None)
                if blocked is None:
                    feasible = {"before": before, "after": after, "zero_completed": sum(zero)}
                    break
                failures.append([before, after, blocked, sum(done)])
            if feasible is not None:
                break
        result["work"]["gate_visits"] = result["work"]["saturations"] * len(rows)
        result.update(
            lower_bound=1 if feasible is not None else 2,
            zero_mask=None,
            one_transition=feasible,
            failed_transitions=failures,
        )
    result["compute_seconds"] = time.perf_counter() - start
    return result
