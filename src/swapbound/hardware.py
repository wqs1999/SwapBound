"""提取完整物理耦合图的结构特征。

Extract structural features of the full hardware coupling graph.
"""

from dataclasses import dataclass


def _integer(x):
    return isinstance(x, int) and not isinstance(x, bool)


@dataclass(frozen=True)
class Hardware:
    neighbors: tuple
    degree: int
    common_capacity: int
    adjacent_hubs_forbidden: bool
    bipartite: bool


def hardware_profile(coupling):
    """使用直接索引数组，确定性时间复杂度为 O(N + E·D + N·D²)。

    对每个起点以时间戳统计长度为二的路径，得到共同邻居数，避免枚举所有物理点对。
    邻接表的长度受最大度 D 限制，每次检查重复边需要 O(D) 时间。

    Direct-indexed arrays give deterministic O(N + E·D + N·D²) time. For each source,
    timestamps count length-two paths without scanning every physical pair. Adjacency lists
    have length at most D, so duplicate-edge checks cost O(D).
    """
    n = coupling["numQubits"]
    if not _integer(n) or n < 2:
        raise ValueError("at least two physical nodes required")
    graph = [[] for _ in range(n)]
    for u, v in coupling["edges"]:
        if not all(_integer(q) and 0 <= q < n for q in (u, v)) or u == v:
            raise ValueError("invalid physical edge")
        if v not in graph[u]:
            graph[u].append(v)
            graph[v].append(u)
    seen, stack = [False] * n, [0]
    seen[0] = True
    while stack:
        for v in graph[stack.pop()]:
            if not seen[v]:
                seen[v] = True
                stack.append(v)
    if not all(seen):
        raise ValueError("connected full hardware graph required")
    degree = max(map(len, graph))
    # 枚举长度二走法统计共同邻居；起点时间戳避免每轮清空 N 个槽。
    # Count common neighbors via two-hop walks. Per-source timestamps avoid clearing N slots
    # for each vertex.
    marks, counts, maximum = [-1] * n, [0] * n, 0
    for u in range(n):
        for center in graph[u]:
            for v in graph[center]:
                if u == v:
                    continue
                if marks[v] != u:
                    marks[v] = u
                    counts[v] = 0
                counts[v] += 1
                maximum = max(maximum, counts[v])
    forbidden = not any(
        len(graph[u]) >= 3 and len(graph[v]) >= 3 for u in range(n) for v in graph[u]
    )
    colors, stack, bipartite = [-1] * len(graph), [0], True
    colors[0] = 0
    while stack:
        u = stack.pop()
        for v in graph[u]:
            if colors[v] == colors[u]:
                bipartite = False
            if colors[v] < 0:
                colors[v] = 1 - colors[u]
                stack.append(v)
    return Hardware(tuple(tuple(row) for row in graph), degree, maximum, forbidden, bipartite)
