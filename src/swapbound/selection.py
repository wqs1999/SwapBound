"""按电路门序选择互不重叠的四线组和允许重叠的四线组。

Select disjoint and overlapping four-wire groups in circuit order.
"""

import numpy as np
from numba import njit, types
from numba.typed import List, Dict


def choose_core(n, events, obstruction):
    if obstruction is None or n < 4:
        return None
    vertices = {q for edge in obstruction["witness"]["edges"] for q in edge}
    if len(vertices) > 4:
        return None
    # 若冲突涉及的逻辑线不足四条，按其余逻辑线首次出现的顺序补齐。
    # 电路中出现的逻辑线仍不足四条时，才使用空闲线。
    # Fill a witness of fewer than four wires in circuit first-appearance order. Use idle wires
    # only if the circuit itself supplies too few.
    for edge in events:
        for q in edge:
            if len(vertices) < 4:
                vertices.add(q)
        if len(vertices) == 4:
            break
    for q in range(n):
        if len(vertices) == 4:
            break
        vertices.add(q)
    return sorted(vertices)


QUAD_TYPE = types.UniTuple(types.int64, 4)


@njit(cache=True, nogil=True)
def check_events(n, events):
    for i in range(len(events)):
        u, v = events[i, 0], events[i, 1]
        if u == v or u < 0 or v < 0 or u >= n or v >= n:
            raise ValueError("invalid interaction")


def prepare(n, events, *, check_packed=True):
    """校验本次同步调用使用的交互缓冲区，校验结果只在本次调用内有效。

    Validate an interaction buffer for the current synchronous call only.
    """
    if type(n) is not int or n < 0:
        raise ValueError("invalid logical width")
    from .events import Events

    if isinstance(events, Events):
        array = np.frombuffer(events.flat, dtype=np.uint32).reshape(-1, 2)
        if check_packed:
            check_events(n, array)
    else:
        array = np.empty((len(events), 2), dtype=np.int64)
        for i, (u, v) in enumerate(events):
            if u == v or not all(type(q) is int and 0 <= q < n for q in (u, v)):
                raise ValueError("invalid interaction")
            array[i] = u, v
    array.flags.writeable = False
    return array


@njit(cache=True, inline="always")
def contains(neighbors, degrees, u, v):
    for j in range(degrees[u]):
        if neighbors[u, j] == v:
            return True
    return False


@njit(cache=True, inline="always")
def remove(neighbors, degrees, u, v):
    # 删除邻居时保持其余邻居的顺序，以便按同一顺序补齐分组。
    # Preserve the order of remaining neighbors when removing one so group padding stays
    # deterministic.
    for j in range(degrees[u]):
        if neighbors[u, j] == v:
            for k in range(j, degrees[u] - 1):
                neighbors[u, k] = neighbors[u, k + 1]
            degrees[u] -= 1
            return
    raise ValueError("missing reciprocal cached edge")


@njit(cache=True)
def pad(vertices, size, neighbors, degrees, counts, cap, cursor, work):
    out = vertices.copy()
    original_size = size
    for wanted in range(2 if cap == 2 else 1):
        for k in range(original_size):
            u = vertices[k]
            for j in range(degrees[u]):
                q = neighbors[u, j]
                work[5] += 1
                duplicate = q in out[:size]
                if counts[q] == wanted and not duplicate:
                    out[size] = q
                    size += 1
                if size == 4:
                    return out, size, cursor
    while size < 4 and cursor < len(counts):
        q = cursor
        cursor += 1
        work[5] += 1
        if counts[q] < cap and q not in out[:size]:
            out[size] = q
            size += 1
    return out, size, cursor


@njit(cache=True)
def admit(
    vertices,
    size,
    event,
    kind,
    cap,
    patterns,
    masks,
    record_events,
    kinds,
    groups,
    neighbors,
    degrees,
    memberships,
    counts,
    seen,
    work,
):
    if cap == 2 and event >= 0:
        work[7] += 1
    if size != 4:
        return groups, False
    p = np.sort(vertices)
    key = (p[0], p[1], p[2], p[3])
    if key in seen:
        return groups, False
    for q in p:
        if counts[q] >= cap:
            return groups, False
    mask = 0
    bit = 0
    for j in range(4):
        for k in range(j + 1, 4):
            if contains(neighbors, degrees, p[j], p[k]):
                mask |= 1 << bit
            bit += 1
    patterns[groups] = p
    masks[groups] = mask
    record_events[groups] = event
    kinds[groups] = kind
    seen[key] = 1
    for q in p:
        memberships[q, counts[q]] = groups
        counts[q] += 1
    for q in p:
        if counts[q] == cap:
            # 取当前邻居的快照；删除对应的反向邻接记录不会改变这一行。
            # Snapshot the current neighbors. Removing their reverse adjacency entries leaves
            # this row intact.
            for j in range(degrees[q]):
                v = neighbors[q, j]
                work[4] += degrees[v]
                remove(neighbors, degrees, v, q)
            degrees[q] = 0
    return groups + 1, True


@njit(cache=True, nogil=True)
def select_kernel(n, events, degree, bipartite, squarefree, seeds, cap):
    neighbors = np.empty((n, 4), dtype=np.int64)
    degrees = np.zeros(n, dtype=np.int64)
    memberships = np.full((n, 2), -1, dtype=np.int64)
    counts = np.zeros(n, dtype=np.int64)
    maximum = n * cap // 4
    patterns = np.empty((maximum, 4), dtype=np.int64)
    masks = np.empty(maximum, dtype=np.int64)
    record_events = np.empty(maximum, dtype=np.int64)
    kinds = np.empty(maximum, dtype=np.int64)
    work = np.zeros(8, dtype=np.int64)
    # 用整数元组作字典键，仅查询已有记录，候选顺序由电路扫描决定。
    # Use integer tuples for dictionary lookups without inserting new keys. The circuit scan
    # determines candidate order.
    seen = Dict.empty(key_type=QUAD_TYPE, value_type=types.int64)
    groups = 0
    cursor = 0
    for p in seeds:
        groups, accepted = admit(
            p,
            4,
            -1,
            0,
            cap,
            patterns,
            masks,
            record_events,
            kinds,
            groups,
            neighbors,
            degrees,
            memberships,
            counts,
            seen,
            work,
        )
        if not accepted:
            raise ValueError("invalid retained seed")
    for event in range(len(events)):
        u, v = events[event, 0], events[event, 1]
        work[0] += 1
        if counts[u] == cap or counts[v] == cap:
            continue
        work[3] += degrees[u]
        if contains(neighbors, degrees, u, v):
            continue
        if degrees[u] >= 4 or degrees[v] >= 4:
            work[2] += 1
            continue
        neighbors[u, degrees[u]] = v
        degrees[u] += 1
        neighbors[v, degrees[v]] = u
        degrees[v] += 1
        work[1] += 1
        work[6] = max(work[6], degrees[u], degrees[v])
        accepted = False
        stop = False
        if degree < 3:
            for q in (u, v):
                if degrees[q] > degree:
                    vertices = np.full(4, -1, dtype=np.int64)
                    vertices[0] = q
                    for j in range(degree + 1):
                        vertices[j + 1] = neighbors[q, j]
                    vertices, size, cursor = pad(
                        vertices, degree + 2, neighbors, degrees, counts, cap, cursor, work
                    )
                    groups, accepted = admit(
                        vertices,
                        size,
                        event,
                        1,
                        cap,
                        patterns,
                        masks,
                        record_events,
                        kinds,
                        groups,
                        neighbors,
                        degrees,
                        memberships,
                        counts,
                        seen,
                        work,
                    )
                    if cap == 1 or accepted:
                        stop = True
                        break
        if not stop and bipartite:
            for j in range(degrees[u]):
                q = neighbors[u, j]
                work[3] += degrees[v]
                if contains(neighbors, degrees, v, q):
                    vertices = np.array([u, v, q, -1], dtype=np.int64)
                    vertices, size, cursor = pad(
                        vertices, 3, neighbors, degrees, counts, cap, cursor, work
                    )
                    groups, accepted = admit(
                        vertices,
                        size,
                        event,
                        2,
                        cap,
                        patterns,
                        masks,
                        record_events,
                        kinds,
                        groups,
                        neighbors,
                        degrees,
                        memberships,
                        counts,
                        seen,
                        work,
                    )
                    if cap == 1 or accepted:
                        stop = True
                        break
        if not stop and squarefree:
            for j in range(degrees[u]):
                a = neighbors[u, j]
                if a == v:
                    continue
                for k in range(degrees[v]):
                    b = neighbors[v, k]
                    if b == u or b == a:
                        continue
                    work[3] += degrees[a]
                    if contains(neighbors, degrees, a, b):
                        vertices = np.array([u, a, b, v], dtype=np.int64)
                        groups, accepted = admit(
                            vertices,
                            4,
                            event,
                            3,
                            cap,
                            patterns,
                            masks,
                            record_events,
                            kinds,
                            groups,
                            neighbors,
                            degrees,
                            memberships,
                            counts,
                            seen,
                            work,
                        )
                        if cap == 1 or accepted:
                            stop = True
                            break
                if stop:
                    break
    return (
        patterns[:groups].copy(),
        masks[:groups].copy(),
        record_events[:groups].copy(),
        kinds[:groups].copy(),
        memberships,
        counts,
        work,
    )


def select(n, prepared, rules, seeds=(), overlap=False):
    """输入应为当前调用中已经校验的交互缓冲区。

    Expect an interaction buffer already validated for this call.
    """
    from . import state_graph as capped

    rules = capped.rules_tuple(rules)
    if not overlap and len(seeds) > 1:
        raise ValueError("multiple disjoint seeds")
    for p in seeds:
        if len(p) != 4 or len(set(p)) != 4 or any(type(q) is not int or not 0 <= q < n for q in p):
            raise ValueError("invalid four-wire seed")
    seeds_array = np.array(seeds, dtype=np.int64).reshape(-1, 4)
    patterns, masks, indices, kinds, memberships, counts, work = select_kernel(
        n, prepared, *rules, seeds_array, 2 if overlap else 1
    )
    patterns = patterns.tolist()
    records = []
    tags = (
        "retained_disjoint_seed" if overlap else "retained_input_selected_core",
        "degree_overflow",
        "odd_triangle",
        "forbidden_square",
    )
    for p, mask, event, kind in zip(patterns, masks, indices, kinds):
        edges = []
        bit = 0
        for j, u in enumerate(p):
            for v in p[j + 1 :]:
                if int(mask) & (1 << bit):
                    edges.append([u, v])
                bit += 1
        records.append(
            {
                "event": None if event < 0 else int(event),
                "kind": tags[int(kind)],
                "cached_witness_edges": edges,
            }
        )
    keys = (
        "event_visits",
        "accepted_edges",
        "dropped_edges",
        "neighbor_checks",
        "removal_checks",
        "padding_steps",
        "max_cache_degree",
    )
    result = {
        "n": n,
        "events": len(prepared),
        "patterns": patterns,
        "records": records,
        "restrictions": list(rules),
        "work": dict(zip(keys, map(int, work[:7]))),
    }
    if overlap:
        result.update(
            seeds=[list(p) for p in seeds],
            memberships=[memberships[q, : counts[q]].tolist() for q in range(n)],
            weights=[[2 // int(counts[q]) for q in p] for p in patterns],
        )
        result["work"]["candidate_tests"] = int(work[7])
    else:
        result.update(seed=list(seeds[0]) if seeds else None, owner=memberships[:, 0].tolist())
    return result


@njit(cache=True, nogil=True)
def compile_demands(events):
    table = np.array([[0, 0, 1, 2], [0, 0, 3, 4], [1, 3, 0, 5], [2, 4, 5, 0]], dtype=np.int64)
    pairs = np.empty(len(events), dtype=np.int64)
    union = 0
    for i in range(len(events)):
        u, v = events[i, 0], events[i, 1]
        if u == v or u < 0 or v < 0 or u >= 4 or v >= 4:
            raise ValueError("invalid projected demand")
        pairs[i] = table[u, v]
        union |= 1 << pairs[i]
    return pairs, union
