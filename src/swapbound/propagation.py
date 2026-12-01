"""在可行邻接状态上做动态规划，数值范围较大时使用 64 位整数。

Propagate costs over feasible adjacency states, using 64-bit integers for larger ranges.
"""

import numpy as np
from numba import njit


NO_EDGE = 1 << 30


def can_narrow(original_length, size):
    # 状态费用不超过哨兵值 I，不存在的边取费用 H。I < H 保证 I + H 不超过
    # 32 位有符号整数的上限，也保证不可达边不会降低初值 I。
    # State costs are bounded by I and absent edges cost H. The sentinel bounds keep I + H
    # within int32 and prevent an absent edge from improving I.
    return 8 * (int(original_length) + 1) * (int(size) + 1) < NO_EDGE


@njit(cache=True, nogil=True)
def propagate32(events, pairs, original_length, metric, eligible, counts, capture=False):
    size, width = metric.shape
    inf = np.int32(8 * (np.int64(original_length) + 1) * (np.int64(size) + 1))
    latest = np.zeros((4, width), dtype=np.int32)
    joint = np.empty(width, dtype=np.int32)
    after = np.empty(width, dtype=np.int32)
    history = np.empty((len(events) if capture else 0, size), dtype=np.int64)
    operations = 0
    for i in range(len(events)):
        u, v = events[i, 0], events[i, 1]
        pair = pairs[i]
        for t in range(width):
            joint[t] = max(latest[u, t], latest[v, t])
            after[t] = inf
        for a in range(counts[pair]):
            source = eligible[pair, a]
            value = joint[source]
            # 不可达的起点或边给出的候选值至少为 I，取最小值时会被初值截住。
            # 加法范围已经检查，内层循环无需再为可达性设置分支。
            # An unreachable source or edge yields a candidate of at least I. The checked sum
            # and initial minimum I remove the need for a reachability branch.
            for target in range(width):
                candidate = np.int32(value + metric[source, target])
                after[target] = min(after[target], candidate)
            operations += width
        bad = False
        for t in range(size):
            bad |= after[t] < joint[t]
        if bad:
            raise ValueError("state-potential monotonicity failed")
        for t in range(width):
            latest[u, t] = after[t]
            latest[v, t] = after[t]
        if capture:
            for t in range(size):
                history[i, t] = after[t]
    final = np.empty(size, dtype=np.int64)
    for t in range(size):
        final[t] = max(latest[0, t], latest[1, t], latest[2, t], latest[3, t])
    if np.min(final) >= inf:
        raise ValueError("unreachable abstract demand sequence")
    return final, history, operations


@njit(cache=True, nogil=True)
def compile_segments(events, pairs):
    count = 0
    for i in range(len(pairs)):
        if i == 0 or pairs[i] != pairs[i - 1]:
            count += 1
    demands = np.empty((count, 2), dtype=np.uint8)
    ids = np.empty(count, dtype=np.uint8)
    j = 0
    for i in range(len(pairs)):
        if i == 0 or pairs[i] != pairs[i - 1]:
            demands[j] = events[i]
            ids[j] = pairs[i]
            j += 1
    return demands, ids


@njit(cache=True, nogil=True)
def propagate_segments(events, pairs, original_length, metric, eligible, counts):
    size = len(metric)
    # 用压缩前的门数计算哨兵值，避免缩短循环后把不可达状态误判为具有有限费用。
    # Use the uncompressed gate count for the sentinel so a shorter loop cannot make an
    # unreachable state appear finite.
    inf = np.int64(8) * (np.int64(original_length) + 1) * (np.int64(size) + 1)
    latest = np.zeros((4, size), dtype=np.int64)
    joint = np.empty(size, dtype=np.int64)
    after = np.empty(size, dtype=np.int64)
    operations = 0
    for i in range(len(events)):
        u, v = events[i, 0], events[i, 1]
        pair = pairs[i]
        for t in range(size):
            joint[t] = max(latest[u, t], latest[v, t])
            after[t] = inf
        for a in range(counts[pair]):
            source = eligible[pair, a]
            value = joint[source]
            if value >= inf:
                continue
            for target in range(size):
                operations += 1
                distance = metric[source, target]
                if distance >= 0:
                    after[target] = min(after[target], value + distance)
        for t in range(size):
            if after[t] < joint[t]:
                raise ValueError("state-potential monotonicity failed")
            latest[u, t] = after[t]
            latest[v, t] = after[t]
    final = np.empty(size, dtype=np.int64)
    for t in range(size):
        final[t] = max(latest[0, t], latest[1, t], latest[2, t], latest[3, t])
    if np.min(final) >= inf:
        raise ValueError("unreachable abstract demand sequence")
    return final, np.empty((0, size), dtype=np.int64), operations


@njit(cache=True, nogil=True)
def propagate_gate_identity(
    events, pairs, original_length, metric, eligible, counts, mapping, original_size, capture=False
):
    size, width = metric.shape
    inf = np.int32(8 * (np.int64(original_length) + 1) * (np.int64(original_size) + 1))
    latest = np.zeros((4, width), dtype=np.int32)
    joint = np.empty(width, dtype=np.int32)
    after = np.empty(width, dtype=np.int32)
    history = np.empty((len(events) if capture else 0, original_size), dtype=np.int64)
    reference_operations = 0
    identity_events = 0
    operations_avoided = 0
    for i in range(len(events)):
        u, v = events[i, 0], events[i, 1]
        pair = pairs[i]
        if counts[pair] == size:
            # 两个前驱的费用向量都已对同一最短路度量闭合，逐项取最大值后仍满足闭合性。
            # 若当前门在每个等价类都能执行，则对任意目标 t 再做一次最小费用传播仍得到 joint[t]。
            # 此时只需合并两个前驱的历史并更新两个端点，当前门的依赖关系仍须保留。
            # Both predecessor vectors are closed under the same shortest-path metric, as is
            # their pointwise maximum. If every class can execute the gate, propagation leaves
            # joint[t] unchanged. Merge predecessor histories and update both endpoints to
            # retain the gate dependency.
            for t in range(size):
                value = max(latest[u, t], latest[v, t])
                latest[u, t] = value
                latest[v, t] = value
            # 补齐用的列表示不可达状态。
            # Padding columns represent unreachable states.
            for t in range(size, width):
                latest[u, t] = inf
                latest[v, t] = inf
            if capture:
                for t in range(original_size):
                    history[i, t] = latest[u, mapping[t]]
            # 单独统计这次恒等更新省去的稠密状态转移次数。
            # Count the dense state transitions avoided by this identity update separately.
            opportunity = np.int64(size) * np.int64(width)
            reference_operations += opportunity
            operations_avoided += opportunity
            identity_events += 1
            continue
        # 先合并两个前驱的状态费用，再按转换距离更新各目标状态。
        # Merge both predecessor cost vectors before applying transition distances to each
        # target state.
        for t in range(width):
            joint[t] = max(latest[u, t], latest[v, t])
            after[t] = inf
        for a in range(counts[pair]):
            source = eligible[pair, a]
            value = joint[source]
            for t in range(width):
                after[t] = min(after[t], np.int32(value + metric[source, t]))
            reference_operations += width
        bad = False
        for t in range(size):
            bad |= after[t] < joint[t]
        if bad:
            raise ValueError("quotient state-potential monotonicity failed")
        for t in range(width):
            latest[u, t] = after[t]
            latest[v, t] = after[t]
        if capture:
            for t in range(original_size):
                history[i, t] = after[mapping[t]]
    final = np.empty(original_size, dtype=np.int64)
    for t in range(original_size):
        c = mapping[t]
        final[t] = max(latest[0, c], latest[1, c], latest[2, c], latest[3, c])
    if np.min(final) >= inf:
        raise ValueError("unreachable abstract demand sequence")
    return final, history, reference_operations, identity_events, operations_avoided
