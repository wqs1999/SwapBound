"""提取最长依赖链，并统计各自必须移动的互不重叠窗口。

Extract a longest dependency chain and count disjoint windows that each require a move.
"""

import time
import numpy as np
from numba import njit
from numba.typed import List
from .selection import prepare


WORK_KEYS = (
    "edge_attempts",
    "unique_insertions",
    "common_pair_checks",
    "intersection_comparisons",
    "role_neighbor_checks",
    "reset_vertices",
    "color_checks",
    "color_assignments",
    "cycle_parent_steps",
) + ("common_pairs_skipped_by_degree", "odd_cycle_detections_without_recovery")


@njit(cache=True, nogil=True)
def path_kernel(n, events):
    latest = np.full(n, -1, dtype=np.int64)
    lengths = np.zeros(n, dtype=np.int64)
    parents = np.empty(len(events), dtype=np.int64)
    best_end = -1
    best_length = 0
    for i in range(len(events)):
        u, v = events[i, 0], events[i, 1]
        if u == v or u < 0 or v < 0 or u >= n or v >= n:
            raise ValueError("invalid logical event")
        a, b = latest[u], latest[v]
        la, lb = lengths[u], lengths[v]
        # 优先选链长较大的前驱；链长相同时选索引较小者，缺失前驱的索引按 −1 比较。
        # Choose the predecessor with the longer chain. Break ties by smaller index, treating a
        # missing predecessor as -1.
        parent = a if la > lb or (la == lb and a <= b) else b
        length = 1 + max(la, lb)
        parents[i] = parent
        latest[u] = i
        latest[v] = i
        lengths[u] = length
        lengths[v] = length
        # 多个终点的链长相同时，保留第一个达到最大链长的终点。
        # Keep the first terminal gate attaining the maximum chain length.
        if length > best_length:
            best_end = i
            best_length = length
    path = np.empty(best_length, dtype=np.int64)
    for j in range(best_length - 1, -1, -1):
        path[j] = best_end
        best_end = parents[best_end]
    return path


@njit(cache=True, inline="always")
def add_edge(
    u, v, graph, degree, colors, touched, used, maximum, capacity, hubs, bipartite, work, guard
):
    work[0] += 1
    duplicate = False
    for j in range(degree[u]):
        if graph[u, j] == v:
            duplicate = True
            break
    if not duplicate:
        for q in (u, v):
            if degree[q] == 0:
                touched[used] = q
                used += 1
        graph[u, degree[u]] = v
        degree[u] += 1
        graph[v, degree[v]] = u
        degree[v] += 1
        work[1] += 1
        for q in (u, v):
            if degree[q] > maximum:
                return 1, used
        if hubs:
            for q in (u, v):
                if degree[q] >= 3:
                    for j in range(degree[q]):
                        x = graph[q, j]
                        work[4] += 1
                        if degree[x] >= 3:
                            return 2, used
        for center, endpoint in ((u, v), (v, u)):
            for j in range(degree[center]):
                other = graph[center, j]
                if other == endpoint:
                    continue
                work[2] += 1
                # 共同邻居数至多等于两端度数中的较小值。若这个上限已在硬件容量之内，
                # 该候选就不可能造成共同邻居数超限，可以跳过这一次邻居求交。
                # The common-neighbor count cannot exceed the smaller endpoint degree. Skip the
                # intersection if this limit is within hardware capacity.
                if guard and min(degree[endpoint], degree[other]) <= capacity:
                    work[9] += 1
                    continue
                count = 0
                for k in range(degree[endpoint]):
                    x = graph[endpoint, k]
                    for z in range(degree[other]):
                        work[3] += 1
                        if x == graph[other, z]:
                            count += 1
                            break
                if count > capacity:
                    return 3, used
    if not bipartite:
        return 0, used
    work[6] += 1
    if colors[u] < 0 and colors[v] < 0:
        if used != 2:
            raise ValueError("disconnected insertion outside forced path")
        colors[u] = 0
        colors[v] = 1
        work[7] += 2
    elif colors[u] < 0 or colors[v] < 0:
        fresh, old = (u, v) if colors[u] < 0 else (v, u)
        colors[fresh] = 1 - colors[old]
        work[7] += 1
    elif colors[u] == colors[v]:
        # 窗口是连通的，已有的二着色使这两个同色节点之间的树路径长度为偶数。
        # 加入连接它们的边便形成奇环，检测时无需回溯祖先或还原环上的节点。
        # The connected window already has a two-coloring. A tree path between same-color
        # endpoints has even length, so their new edge closes an odd cycle without retracing
        # the path.
        work[10] += 1
        return 4, used
    return 0, used


@njit(cache=True, nogil=True)
def window_kernel(n, events, path, maximum, capacity, hubs, bipartite, trace, guard):
    graph = np.empty((n, maximum + 1), dtype=np.int64)
    degree = np.zeros(n, dtype=np.int64)
    colors = np.full(n, -1, dtype=np.int64)
    touched = np.empty(n, dtype=np.int64)
    work = np.zeros(11, dtype=np.int64)
    records = np.empty((len(path) if trace else 0, 5), dtype=np.int64)
    used = 0
    begin = 0
    count_windows = 0
    previous_index = -1
    previous_u = -1
    previous_v = -1
    for position in range(len(path)):
        index = path[position]
        u, v = events[index, 0], events[index, 1]
        if position and (
            index <= previous_index
            or (u != previous_u and u != previous_v and v != previous_u and v != previous_v)
        ):
            raise ValueError("path lacks forced dependency")
        previous_index = index
        previous_u = u
        previous_v = v
        kind, used = add_edge(
            u,
            v,
            graph,
            degree,
            colors,
            touched,
            used,
            maximum,
            capacity,
            hubs,
            bipartite,
            work,
            guard,
        )
        if kind:
            if position == begin:
                raise ValueError("single-gate positive window")
            if trace:
                records[count_windows, 0] = begin
                records[count_windows, 1] = position
                records[count_windows, 2] = path[begin]
                records[count_windows, 3] = index
                records[count_windows, 4] = kind
            count_windows += 1
            for j in range(used):
                q = touched[j]
                degree[q] = 0
                colors[q] = -1
            work[5] += used
            used = 0
            # 用同一个边界门作为下一窗口的起点，从该门重新开始计数。
            # Start the next window at the same boundary gate and count forward from there.
            kind, used = add_edge(
                u,
                v,
                graph,
                degree,
                colors,
                touched,
                used,
                maximum,
                capacity,
                hubs,
                bipartite,
                work,
                guard,
            )
            if kind:
                raise ValueError("invalid boundary reset")
            begin = position
    return count_windows, records[:count_windows] if trace else records, work


def evaluate(n, events, hardware, trace=False, guard=True):
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(hardware.neighbors):
        raise ValueError("logical width outside hardware capacity")
    tick = time.perf_counter()
    prepared = prepare(n, events, check_packed=False)
    prepare_seconds = time.perf_counter() - tick
    tick = time.perf_counter()
    path = path_kernel(n, prepared)
    path_seconds = time.perf_counter() - tick
    tick = time.perf_counter()
    lower, records, work = window_kernel(
        n,
        prepared,
        path,
        hardware.degree,
        hardware.common_capacity,
        hardware.adjacent_hubs_forbidden,
        hardware.bipartite,
        trace,
        guard,
    )
    scan_seconds = time.perf_counter() - tick
    return {
        "lower_bound": int(lower),
        "path": path if trace else None,
        "records": records if trace else None,
        "proof_vertices": None,
        "proof_edges": None,
        "work": dict(zip(WORK_KEYS, map(int, work))),
        "path_length": len(path),
        "capture": False,
        "trace": trace,
        "work_scope": "actual optimized execution; skipped intersections explicit; no ancestor recovery",
        "timings": {
            "prepare_seconds": prepare_seconds,
            "path_seconds": path_seconds,
            "scan_seconds": scan_seconds,
            "circuit_seconds": prepare_seconds + path_seconds + scan_seconds,
        },
    }
