"""将电路中的交互按顺序投影到选定的四线组。

Project interactions in circuit order onto the selected four-wire groups.
"""

import numpy as np
from numba import njit
from numba.typed import List


@njit(cache=True, nogil=True)
def project_kernel(n, events, patterns):
    owners = np.full((n, 2), -1, dtype=np.int64)
    owner_counts = np.zeros(n, dtype=np.int64)
    buffers = List()
    lengths = np.zeros(len(patterns), dtype=np.int64)
    table = np.array([[0, 0, 1, 2], [0, 0, 3, 4], [1, 3, 0, 5], [2, 4, 5, 0]], dtype=np.int64)
    for i in range(len(patterns)):
        buffers.append(np.empty((16, 2), dtype=np.int64))
        for local in range(4):
            q = patterns[i, local]
            if owner_counts[q] >= 2:
                raise ValueError("overfull projection ownership")
            owners[q, owner_counts[q]] = (i << 2) | local
            owner_counts[q] += 1
    checks = 0
    emitted = 0
    for index in range(len(events)):
        u, v = events[index, 0], events[index, 1]
        for a in range(owner_counts[u]):
            left = owners[u, a]
            for b in range(owner_counts[v]):
                right = owners[v, b]
                checks += 1
                if (left >> 2) == (right >> 2):
                    group = left >> 2
                    x, y = left & 3, right & 3
                    if x == y:
                        raise ValueError("invalid projected demand")
                    length = lengths[group]
                    buf = buffers[group]
                    if length == len(buf):
                        larger = np.empty((2 * len(buf), 2), dtype=np.int64)
                        larger[:length] = buf
                        buffers[group] = larger
                        buf = larger
                    # 每次只查一次容器，并写入一条双列记录。六种无向局部边各有唯一编号；
                    # 原始门索引用 64 位整数保存，保留全部投影记录及其顺序。
                    # One container lookup yields one two-column record. Encode the six
                    # undirected local edges separately and retain the original 64-bit gate
                    # index to preserve projection order.
                    buf[length, 0] = index
                    buf[length, 1] = table[x, y]
                    lengths[group] += 1
                    emitted += 1
    return buffers, lengths, checks, emitted


@njit(cache=True, nogil=True)
def pack_local(buf, length):
    endpoints_u = np.array([0, 0, 0, 1, 1, 2], dtype=np.uint8)
    endpoints_v = np.array([1, 2, 3, 2, 3, 3], dtype=np.uint8)
    demands = np.empty((length, 2), dtype=np.uint8)
    pairs = np.empty(length, dtype=np.uint8)
    union = 0
    for i in range(length):
        pair = buf[i, 1]
        if pair < 0 or pair >= 6:
            raise ValueError("invalid local pair ID")
        demands[i, 0] = endpoints_u[pair]
        demands[i, 1] = endpoints_v[pair]
        pairs[i] = pair
        union |= 1 << pair
    # 按边编号表反查局部端点，批量解码，避免逐门访问分组容器。
    # 只有局部端点使用 8 位无符号整数，逻辑比特编号和费用的位宽保持不变。
    # Decode local endpoints in bulk using the edge lookup table. Only these endpoints use
    # uint8; logical qubit IDs and costs retain their original widths.
    return demands, pairs, union


def project(n, prepared, patterns):
    buffers, lengths, checks, emitted = project_kernel(
        n, prepared, np.array(patterns, dtype=np.int64).reshape(-1, 4)
    )
    cores = []
    for buf, length in zip(buffers, lengths):
        demands, pairs, union = pack_local(buf, length)
        cores.append(
            {"indices": buf[:length, 0], "demands": demands, "pairs": pairs, "union": int(union)}
        )
    return {
        "cores": cores,
        "work": {
            "event_visits": len(prepared),
            "membership_checks": int(checks),
            "emitted_events": int(emitted),
        },
    }
