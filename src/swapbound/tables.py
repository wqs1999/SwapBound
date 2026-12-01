"""计算状态转换距离，并收缩零费用边连通的状态。

Compute state-transition distances and contract states connected by zero-cost edges.
"""

from functools import lru_cache
import heapq
from types import SimpleNamespace
import numpy as np
from . import state_costs as costs
from .propagation import NO_EDGE


@lru_cache(maxsize=256)
def positive_arrays(rules, kind, weights=()):
    """按硬件规则和计费方式缓存固定状态图。缓存与具体电路的标签无关。

    Cache the fixed state graph by hardware rules and cost scheme, independently of circuit
    labels.
    """
    if kind == "ordinary":
        masks, metric = costs.distances(rules)
        edges = None
    elif kind == "endpoint":
        masks, edges, metric = costs.endpoint_distances(rules)
    elif min(weights) > 0:
        masks, edges, metric = costs.weighted_distances(rules, weights)
    else:
        raise ValueError("zero fees require the contracted table")
    size = len(masks)
    distance = np.array(
        [[d if d is not None else -1 for d in row] for row in metric], dtype=np.int64
    )
    eligible = np.full((6, size), -1, dtype=np.int64)
    counts = np.zeros(6, dtype=np.int64)
    for p in range(6):
        indexes = [i for i, mask in enumerate(masks) if mask & (1 << p)]
        counts[p] = len(indexes)
        eligible[p, : len(indexes)] = indexes
    return masks, edges, distance, eligible, counts


@lru_cache(maxsize=256)
def arrays32(rules, kind, weights=()):
    masks, edges, metric, eligible, counts = positive_arrays(rules, kind, weights)
    size = len(masks)
    width = ((size + 15) // 16) * 16
    if np.any(metric >= NO_EDGE):
        raise OverflowError("fixed shortest distance exceeds narrow table guard")
    packed = np.full((size, width), NO_EDGE, dtype=np.int32)
    packed[:, :size] = np.where(metric >= 0, metric, NO_EDGE)
    # 实际状态编号为 0 到 63，可用单字节存储；各行的有效计数限定了读取范围。
    # State IDs range from 0 to 63 and fit in one byte. Each row's count limits reads to valid
    # entries.
    indexes = np.where(eligible >= 0, eligible, 0).astype(np.uint8)
    return masks, edges, packed, indexes, counts.astype(np.uint8)


def validate(kind, weights):
    if kind not in ("ordinary", "endpoint", "charge"):
        raise ValueError("invalid charge system")
    if kind != "charge":
        return ()
    return costs.validate_weights(weights)


def build(masks, support, weights):
    """先按零费用边划分连通分量，再在收缩图上求精确的最短距离。

    Find zero-cost components, then compute exact shortest distances on the contracted graph.
    """
    weights = validate("charge", weights)
    if min(weights) > 0:
        raise ValueError("precontraction restricted to zero profiles")
    masks = tuple(masks)
    size = len(masks)
    if not size or size > 64 or tuple(sorted(set(masks))) != masks:
        raise ValueError("invalid ordered state masks")
    index = {mask: i for i, mask in enumerate(masks)}
    # 先为每个四位端点掩码计算一次权重之和，避免逐边重复求和。
    # Precompute weight sums for all four-bit endpoint masks to avoid summing again for each
    # edge.
    footprint_cost = tuple(sum(weights[q] for q in range(4) if f & (1 << q)) for f in range(16))
    edges = tuple(
        tuple((target, min(footprint_cost[f] for f in footprints)) for target, footprints in row)
        for row in support
    )
    if len(edges) != size:
        raise ValueError("state support size mismatch")
    lookup = {mask: dict(row) for mask, row in zip(masks, edges)}
    if any(
        target not in index or lookup[target].get(source) != cost
        for source, row in lookup.items()
        for target, cost in row.items()
    ):
        raise ValueError("asymmetric nonnegative state edges")
    adjacency = tuple(tuple((index[target], cost) for target, cost in row) for row in edges)
    # 在对称且边权非负的图中，零距离等价类恰好是由零费用边连成的分量。
    # 按各分量首个被访问的状态依次编号。
    # On a symmetric nonnegative graph, zero-distance classes are precisely the components of
    # zero-cost edges. Number components in first-visit order.
    mapping = np.full(size, 255, dtype=np.uint8)
    representatives = []
    for source in range(size):
        if mapping[source] != 255:
            continue
        group = len(representatives)
        representatives.append(source)
        mapping[source] = group
        pending = [source]
        while pending:
            current = pending.pop()
            for target, cost in adjacency[current]:
                if cost == 0 and mapping[target] == 255:
                    mapping[target] = group
                    pending.append(target)
    if np.any(mapping == 255):
        raise ValueError("incomplete zero-component coverage")
    count = len(representatives)
    contracted = [dict() for _ in range(count)]
    for source, row in enumerate(adjacency):
        a = int(mapping[source])
        for target, cost in row:
            b = int(mapping[target])
            if a == b:
                continue
            if cost <= 0:
                raise ValueError("nonpositive cross-component edge")
            earlier = contracted[a].get(b)
            if earlier is None or cost < earlier:
                contracted[a][b] = cost
    # 原图的路径都可以投影到收缩图；收缩图的路径也可借助分量内部的零费用边还原。
    # 因此收缩前后最短距离相等，不连通的状态仍然不可达。
    # Paths project onto the contracted graph and lift back through zero-cost edges within
    # components. Distances and unreachable pairs are preserved.
    distances = np.full((count, count), -1, dtype=np.int64)
    pops = relaxations = 0
    for source in range(count):
        known = {source: 0}
        pending = [(0, source)]
        while pending:
            value, current = heapq.heappop(pending)
            pops += 1
            if value != known[current]:
                continue
            for target, cost in contracted[current].items():
                candidate = value + cost
                relaxations += 1
                if target not in known or candidate < known[target]:
                    known[target] = candidate
                    heapq.heappush(pending, (candidate, target))
        for target, value in known.items():
            distances[source, target] = value
    if not np.array_equal(distances, distances.T) or np.any(np.diag(distances) != 0):
        raise ValueError("contracted shortest metric is not symmetric")
    if np.any(distances >= NO_EDGE):
        raise OverflowError("contracted distance guard failed")
    full_distance = distances[np.ix_(mapping, mapping)]
    eligible = np.full((6, size), -1, dtype=np.int64)
    counts = np.zeros(6, dtype=np.int64)
    for pair in range(6):
        selected = [i for i, mask in enumerate(masks) if mask & (1 << pair)]
        counts[pair] = len(selected)
        eligible[pair, : len(selected)] = selected
    full = masks, edges, full_distance, eligible, counts
    descriptor = None
    if any(weights) and count < size:
        width = ((count + 15) // 16) * 16
        packed = np.full((count, width), NO_EDGE, dtype=np.int32)
        packed[:, :count] = np.where(distances >= 0, distances, NO_EDGE)
        indexes = np.zeros((6, count), dtype=np.uint8)
        numbers = np.zeros(6, dtype=np.uint8)
        for pair in range(6):
            selected = np.unique(mapping[eligible[pair, : counts[pair]]])
            numbers[pair] = len(selected)
            indexes[pair, : len(selected)] = selected
        descriptor = masks, edges, packed, indexes, numbers, mapping, size
    return SimpleNamespace(
        full=full,
        descriptor=descriptor,
        metadata={
            "original_states": size,
            "quotient_states": count,
            "dijkstra_sources": count,
            "heap_pops": pops,
            "edge_relaxations": relaxations,
            "original_source_searches_avoided": size - count,
        },
    )


@lru_cache(maxsize=256)
def _bundle(rules, weights):
    masks, support = costs.transition_support(rules)
    return build(masks, support, weights)


def bundle(rules, weights):
    weights = validate("charge", weights)
    return _bundle(rules, weights)


bundle.cache_info = _bundle.cache_info
bundle.cache_clear = _bundle.cache_clear


@lru_cache(maxsize=256)
def _arrays(rules, kind, weights):
    if kind == "charge" and 0 in weights:
        return _bundle(rules, weights).full
    return positive_arrays(rules, kind, weights)


def arrays(rules, kind, weights=()):
    return _arrays(rules, kind, validate(kind, weights))


arrays.cache_info = _arrays.cache_info
arrays.cache_clear = _arrays.cache_clear


@lru_cache(maxsize=256)
def _quotient_tables(rules, kind, weights):
    if kind != "charge" or not any(weights) or 0 not in weights:
        return None
    return _bundle(rules, weights).descriptor


def quotient_tables(rules, kind, weights=()):
    return _quotient_tables(rules, kind, validate(kind, weights))


quotient_tables.cache_info = _quotient_tables.cache_info
quotient_tables.cache_clear = _quotient_tables.cache_clear


@lru_cache(maxsize=256)
def _fallback32(rules, kind, weights):
    if kind != "charge" or 0 not in weights:
        return arrays32(rules, kind, weights)
    # 若收缩后状态数没有减少，就将完整距离表打包供 32 位内核使用。
    # If contraction leaves the state count unchanged, pack the full distance table for the
    # 32-bit kernel.
    masks, edges, D, eligible, counts = _arrays(rules, kind, weights)
    width = ((len(masks) + 15) // 16) * 16
    packed = np.full((len(masks), width), NO_EDGE, dtype=np.int32)
    packed[:, : len(masks)] = np.where(D >= 0, D, NO_EDGE)
    return (
        masks,
        edges,
        packed,
        np.where(eligible >= 0, eligible, 0).astype(np.uint8),
        counts.astype(np.uint8),
    )


def fallback32(rules, kind, weights=()):
    return _fallback32(rules, kind, validate(kind, weights))


fallback32.cache_info = _fallback32.cache_info
fallback32.cache_clear = _fallback32.cache_clear
