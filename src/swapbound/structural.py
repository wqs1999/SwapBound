"""在完整电路的交互图上检查硬件容量是否足以支持固定布局。

Check whether the hardware can support a fixed layout for the full circuit interaction graph.
"""

import time
import numpy as np
from numba import njit
from .selection import prepare


@njit(cache=True)
def witness_edges(kind, u, v, size, count, graph, degree, vertices, common):
    if kind == 1:
        edges = np.empty((degree[u], 2), dtype=np.int64)
        for j in range(degree[u]):
            edges[j, 0] = u
            edges[j, 1] = graph[u, j]
    elif kind == 2:
        edges = np.empty((degree[u] + degree[v], 2), dtype=np.int64)
        for j in range(degree[u]):
            edges[j, 0] = u
            edges[j, 1] = graph[u, j]
        for j in range(degree[v]):
            edges[degree[u] + j, 0] = v
            edges[degree[u] + j, 1] = graph[v, j]
    elif kind == 3:
        edges = np.empty((2 * count, 2), dtype=np.int64)
        for j in range(count):
            edges[j, 0] = u
            edges[j, 1] = common[j]
            edges[count + j, 0] = v
            edges[count + j, 1] = common[j]
    else:
        edges = np.empty((size, 2), dtype=np.int64)
        for j in range(size):
            edges[j, 0] = vertices[j]
            edges[j, 1] = vertices[(j + 1) % size]
    return edges


WORK_KEYS = (
    "edge_attempts",
    "unique_insertions",
    "common_pair_checks",
    "intersection_comparisons",
    "role_neighbor_checks",
    "reset_vertices",
    "triangle_comparisons",
)


KINDS = (
    "",
    "degree_overflow",
    "adjacent_hubs",
    "common_neighbor_overflow",
    "bipartite_triangle",
    "degree_capacity",
    "bipartite_odd_cycle",
)


@njit(cache=True, inline="always")
def add(
    u, v, graph, degree, maximum, capacity, hubs, bipartite, skip_duplicates, work, vertices, common
):
    work[0] += 1
    duplicate = False
    for j in range(degree[u]):
        if graph[u, j] == v:
            duplicate = True
            break
    if duplicate and skip_duplicates:
        # 重复边不会改变交互并图，因此不会产生首个结构冲突。
        # 此处跳过重复检查，供窗口和局部分析使用的门序及索引仍保留。
        # A repeated edge cannot cause the first structural conflict because it leaves the
        # union graph unchanged. Skip the duplicate check while preserving gate order and
        # indices for window and local analysis.
        return 0, -1, -1, 0, 0, True
    if not duplicate:
        graph[u, degree[u]] = v
        degree[u] += 1
        graph[v, degree[v]] = u
        degree[v] += 1
        work[1] += 1
        # 保留使度数超限的这条边，以便把它计入冲突证据。
        # Keep the edge that exceeds the degree limit as part of the conflict witness.
        for q in (u, v):
            if degree[q] > maximum:
                vertices[0] = q
                return 1, q, -1, 1, 0, False
        if hubs:
            for q in (u, v):
                if degree[q] >= 3:
                    for j in range(degree[q]):
                        x = graph[q, j]
                        work[4] += 1
                        if degree[x] >= 3:
                            vertices[0] = q
                            vertices[1] = x
                            return 2, q, x, 2, 0, False
        for center, endpoint in ((u, v), (v, u)):
            for j in range(degree[center]):
                other = graph[center, j]
                if other == endpoint:
                    continue
                work[2] += 1
                count = 0
                for k in range(degree[endpoint]):
                    x = graph[endpoint, k]
                    for z in range(degree[other]):
                        work[3] += 1
                        if x == graph[other, z]:
                            common[count] = x
                            count += 1
                            break
                if count > capacity:
                    vertices[0] = endpoint
                    vertices[1] = other
                    return 3, endpoint, other, 2, count, False
    if bipartite:
        # 仅用于编译对照的分支保留重复的三角形检查。
        # The branch used for the compilation comparison retains the duplicate triangle check.
        for j in range(degree[u]):
            for k in range(degree[v]):
                work[6] += 1
                if graph[u, j] == graph[v, k]:
                    vertices[0] = u
                    vertices[1] = v
                    vertices[2] = graph[u, j]
                    return 4, u, v, 3, 0, duplicate
    return 0, -1, -1, 0, 0, duplicate


@njit(cache=True, nogil=True)
def kernel(n, events, maximum, capacity, hubs, bipartite, physical, skip_duplicates):
    graph = np.empty((n, maximum + 1), dtype=np.int64)
    degree = np.zeros(n, dtype=np.int64)
    demands = np.zeros(maximum + 1, dtype=np.int64)
    work = np.zeros(7, dtype=np.int64)
    skipped = 0
    vertices = np.empty(max(n, 3), dtype=np.int64)
    common = np.empty(maximum + 1, dtype=np.int64)
    empty_v = np.empty(0, dtype=np.int64)
    empty_e = np.empty((0, 2), dtype=np.int64)
    for index in range(len(events)):
        # 打包输入使用 32 位无符号整数，图节点使用 64 位有符号整数。
        # 构造元组或列表前先统一类型，避免两种符号类型混用。
        # Packed inputs use uint32 and graph vertices use int64. Normalize their types before
        # constructing tuples or lists.
        u, v = np.int64(events[index, 0]), np.int64(events[index, 1])
        if u == v or u < 0 or v < 0 or u >= n or v >= n:
            raise ValueError("invalid logical event")
        old_u, old_v = degree[u], degree[v]
        kind, a, b, size, count, duplicate = add(
            u,
            v,
            graph,
            degree,
            maximum,
            capacity,
            hubs,
            bipartite,
            skip_duplicates,
            work,
            vertices,
            common,
        )
        if kind:
            if kind <= 3:
                edges = witness_edges(kind, a, b, size, count, graph, degree, vertices, common)
            else:
                edges = np.empty((3, 2), dtype=np.int64)
                edges[0, 0] = u
                edges[0, 1] = v
                edges[1, 0] = u
                edges[1, 1] = vertices[2]
                edges[2, 0] = v
                edges[2, 1] = vertices[2]
            return kind, index + 1, 0, vertices[:size].copy(), edges, work, skipped
        if duplicate and skip_duplicates:
            skipped += 1
            continue
        for q, previous in ((u, old_u), (v, old_v)):
            current = degree[q]
            if current != previous:
                demands[current] += 1
        threshold = 0
        for t in range(1, maximum + 1):
            if demands[t] > physical[t]:
                threshold = t
                break
        if threshold:
            size = 0
            for q in range(n):
                if degree[q] >= threshold:
                    vertices[size] = q
                    size += 1
            edges = np.empty((size * threshold, 2), dtype=np.int64)
            for j in range(size):
                q = vertices[j]
                for k in range(threshold):
                    edges[j * threshold + k, 0] = q
                    edges[j * threshold + k, 1] = graph[q, k]
            return 5, index + 1, threshold, vertices[:size].copy(), edges, work, skipped
    if bipartite:
        colors = np.full(n, -1, dtype=np.int64)
        parents = np.full(n, -1, dtype=np.int64)
        depth = np.zeros(n, dtype=np.int64)
        stack = np.empty(n, dtype=np.int64)
        left = np.empty(n, dtype=np.int64)
        right = np.empty(n, dtype=np.int64)
        for root in range(n):
            if colors[root] >= 0:
                continue
            colors[root] = 0
            stack[0] = root
            used = 1
            while used:
                used -= 1
                u = stack[used]
                for j in range(degree[u]):
                    v = graph[u, j]
                    if colors[v] < 0:
                        colors[v] = 1 - colors[u]
                        parents[v] = u
                        depth[v] = depth[u] + 1
                        stack[used] = v
                        used += 1
                    elif colors[v] == colors[u]:
                        a, b, nl, nr = u, v, 0, 0
                        while depth[a] > depth[b]:
                            left[nl] = a
                            nl += 1
                            a = parents[a]
                        while depth[b] > depth[a]:
                            right[nr] = b
                            nr += 1
                            b = parents[b]
                        while a != b:
                            left[nl] = a
                            nl += 1
                            right[nr] = b
                            nr += 1
                            a, b = parents[a], parents[b]
                        size = nl + 1 + nr
                        vertices[:nl] = left[:nl]
                        vertices[nl] = a
                        for k in range(nr):
                            vertices[nl + 1 + k] = right[nr - 1 - k]
                        edges = np.empty((size, 2), dtype=np.int64)
                        for k in range(size):
                            edges[k, 0] = vertices[k]
                            edges[k, 1] = vertices[(k + 1) % size]
                        return 6, len(events), 0, vertices[:size].copy(), edges, work, skipped
    return 0, len(events), 0, empty_v, empty_e, work, skipped


def evaluate(n, events, hardware, skip_duplicates=True):
    if type(n) is not int or n < 1:
        raise ValueError("positive logical width required")
    if type(skip_duplicates) is not bool:
        raise ValueError("boolean fast-path policy required")
    begin = time.perf_counter()
    prepared = prepare(n, events, check_packed=False)
    prepare_seconds = time.perf_counter() - begin
    tick = time.perf_counter()
    physical = np.array(
        [sum(len(row) >= t for row in hardware.neighbors) for t in range(hardware.degree + 1)],
        dtype=np.int64,
    )
    physical.flags.writeable = False
    summary_seconds = time.perf_counter() - tick
    tick = time.perf_counter()
    kind, examined, threshold, vertices, edges, work, skipped = kernel(
        n,
        prepared,
        hardware.degree,
        hardware.common_capacity,
        hardware.adjacent_hubs_forbidden,
        hardware.bipartite,
        physical,
        skip_duplicates,
    )
    scan_seconds = time.perf_counter() - tick
    tick = time.perf_counter()
    obstruction = None
    counts = dict(zip(WORK_KEYS, map(int, work)))
    if kind:
        proof = {"kind": KINDS[kind], "vertices": vertices.tolist(), "edges": edges.tolist()}
        if kind == 5:
            proof["threshold"] = int(threshold)
        obstruction = {
            "witness": proof,
            "scope": "whole_circuit_union_requires_at_least_one_swap",
            "examined_events": int(examined),
            "work": counts,
        }
    reconstruction_seconds = time.perf_counter() - tick
    return {
        "obstruction": obstruction,
        "stats": {
            "examined_events": int(examined),
            "skipped_duplicates": int(skipped),
            "work": counts,
            "prepared_events": len(prepared),
            "zero_copy": prepared.dtype == np.uint32,
        },
        "timings": {
            "prepare_seconds": prepare_seconds,
            "capacity_summary_seconds": summary_seconds,
            "scan_seconds": scan_seconds,
            "reconstruction_seconds": reconstruction_seconds,
            "total_seconds": time.perf_counter() - begin,
        },
    }
