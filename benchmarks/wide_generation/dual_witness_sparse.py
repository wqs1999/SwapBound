"""构造一条逻辑电路，并分别给出它在两张拓扑上的可行映射。"""
from itertools import combinations
import random

import wide_sparse_candidates as single

MAX_ATTEMPTS = 64
MAX_SWAPS = 6


class Placement:
    def __init__(self, topology):
        self.graph = topology
        self.adj = single.adjacency(topology['numQubits'], topology['edges'])
        self.p2t = list(range(topology['numQubits']))
        self.t2p = self.p2t[:]
        self.tokens = []
        self.assigned = set()
        self.steps = []
        self.swaps = 0

    def append_token(self, position):
        token = self.p2t[position]
        if token in self.assigned:
            raise ValueError('token already assigned')
        self.tokens.append(token)
        self.assigned.add(token)

    def exchange(self, edge, record=True):
        a, b = edge
        u, v = self.p2t[a], self.p2t[b]
        self.p2t[a], self.p2t[b] = v, u
        self.t2p[u], self.t2p[v] = b, a
        if record:
            self.steps.append({'swap': [a, b]})
            self.swaps += 1

    def frontier(self, degrees):
        return {q: [p for p in sorted(self.adj[self.t2p[token]]) if self.p2t[p] not in self.assigned]
                for q, token in enumerate(self.tokens) if degrees[q] < 3}

    def position(self, q):
        return self.t2p[self.tokens[q]]

    def witness(self):
        return {'initial_l2p': self.tokens[:], 'final_l2p': [self.position(q) for q in range(len(self.tokens))],
                'steps': self.steps, 'reference_swap_count': self.swaps}


def options(state, degrees, budget, rng):
    """为每条可扩展的逻辑线找出一种连接新比特的方法：优先直接连接，其次尝试交换一次。"""
    result = {q: None for q, choices in state.frontier(degrees).items() if choices}
    if state.swaps >= budget:
        return result
    edges = list(state.graph['edges']); rng.shuffle(edges)
    for a, b in edges:
        if state.p2t[a] not in state.assigned and state.p2t[b] not in state.assigned:
            continue
        state.exchange((a, b), record=False)
        frontier = state.frontier(degrees)
        for q, choices in frontier.items():
            if choices and q not in result:
                result[q] = (a, b)
        state.exchange((a, b), record=False)
    return result


def attach_choice(states, degrees, rng):
    frontiers = [s.frontier(degrees) for s in states]
    shared = [q for q, choices in frontiers[0].items() if choices and frontiers[1].get(q)]
    if not shared:
        return None
    # 优先从度数较小的节点向外扩展；有多个候选时，引入随机性以生成不同的树形。
    degree = min(degrees[q] for q in shared)
    leaves = [q for q in shared if degrees[q] == degree]
    q = max(leaves) if rng.random() < .7 else rng.choice(leaves)
    pairs = [(a, b) for a in frontiers[0][q] for b in frontiers[1][q]]
    rng.shuffle(pairs)

    def score(pair):
        free = [sum(s.p2t[v] not in s.assigned for v in s.adj[p]) for s, p in zip(states, pair)]
        # 优先选择两张图上空闲邻居数接近的位置，便于下一步在两边继续扩展。
        return (abs(free[0]-free[1]), -min(free), -sum(free))

    return q, min(pairs, key=score)


def trial(graphs, n, glinks, seed):
    rng = random.Random(seed)
    states = [Placement(g) for g in graphs]
    for state in states:
        state.append_token(rng.randrange(state.graph['numQubits']))
    degrees, events, tree = [0], [], []

    def emit(a, b):
        if rng.randrange(2):
            a, b = b, a
        if events and events[-1] == (a, b):
            a, b = b, a
        events.append((a, b))
        for state in states:
            physical = [state.position(a), state.position(b)]
            if physical[1] not in state.adj[physical[0]]:
                raise ValueError('generator emitted an illegal common edge')
            state.steps.append({'cx': [a, b], 'physical': physical})

    while len(degrees) < n:
        chosen = attach_choice(states, degrees, rng)
        if chosen is None:
            choices = [options(s, degrees, MAX_SWAPS-glinks, rng) for s in states]
            common = sorted(set(choices[0]) & set(choices[1]))
            if not common:
                return None
            rng.shuffle(common)
            q = min(common, key=lambda q: (sum(c[q] is not None for c in choices), degrees[q]))
            for state, opts in zip(states, choices):
                if opts[q] is not None:
                    state.exchange(opts[q])
            chosen = attach_choice(states, degrees, rng)
            if chosen is None:
                raise ValueError('repair option did not create a shared frontier')
        q, positions = chosen
        new = len(degrees)
        for state, p in zip(states, positions):
            state.append_token(p)
        degrees[q] += 1; degrees.append(1)
        tree.append([q, new]); emit(q, new)

    triangles, used = [], set()
    for _ in range(glinks):
        common_edges = set()
        state = states[0]
        p2q = {state.position(q): q for q in range(n)}
        for a, b in state.graph['edges']:
            if a in p2q and b in p2q:
                u, v = p2q[a], p2q[b]
                if states[1].position(v) in states[1].adj[states[1].position(u)]:
                    common_edges.add(single.edge(u, v))
        adj = single.adjacency(n, common_edges)
        wedges = [(a, b, c) for b, ns in enumerate(adj) if b not in used
                  for a, c in combinations(sorted(ns-used), 2)]
        if not wedges:
            return None
        a, b, c = rng.choice(wedges)
        if rng.randrange(2): a, c = c, a
        emit(a, b); emit(b, c)
        for state in states:
            state.exchange((state.position(b), state.position(c)))
        emit(a, c)
        triangles.append([a, b, c]); used.update((a, b, c))

    text = single.qasm(n, events)
    witnesses = [state.witness() for state in states]
    verify(graphs, n, glinks, text, tree, triangles, witnesses)
    return text, witnesses


def generate(topologies, n, glinks, seed, progress=None):
    if len(topologies) != 2:
        raise ValueError('exactly two graphs required')
    graphs = [single.normalize_topology(g) for g in topologies]
    if (type(n) is not int or not 3 <= n <= min(g['numQubits'] for g in graphs) or
            type(glinks) is not int or not 0 <= glinks <= MAX_SWAPS or 3*glinks > n or
            type(seed) is not int):
        raise ValueError('invalid finite construction parameters')
    for attempt in range(MAX_ATTEMPTS):
        if progress: progress(attempt, attempt)
        result = trial(graphs, n, glinks, seed+104729*attempt)
        if result is not None:
            return result
    raise ValueError('could not construct a circuit on both topologies within the attempt limit')


def verify(graphs, n, glinks, text, tree, triangles, witnesses):
    actual_n, events = single.parse_qasm(text)
    if actual_n != n or len(graphs) != 2 or len(witnesses) != 2 or len(events) != n-1+3*glinks:
        raise ValueError('circuit or witness size mismatch')
    single.check_interactions(n, events)
    if (len(tree) != n-1 or {single.edge(*e) for e in tree} != {single.edge(*e) for e in events[:n-1]} or
            any(v != i+1 or not 0 <= u < v for i, (u, v) in enumerate(tree)) or
            max(map(len, single.adjacency(n, tree))) > 3):
        raise ValueError('not a limited-degree spanning tree prefix')
    if len(triangles) != glinks:
        raise ValueError('triangle count mismatch')
    used = set()
    for j, triangle in enumerate(triangles):
        if len(triangle) != 3 or len(set(triangle)) != 3 or not used.isdisjoint(triangle):
            raise ValueError('invalid/disjointness-violating triangle')
        block = {single.edge(*e) for e in events[n-1+3*j:n-1+3*(j+1)]}
        if block != {single.edge(*e) for e in combinations(triangle, 2)}:
            raise ValueError('missing local triangle')
        used.update(triangle)
    for graph, witness in zip(graphs, witnesses):
        placements = list(witness['initial_l2p'])
        if len(placements) != n or len(set(placements)) != n or any(type(p) is not int or not 0 <= p < graph['numQubits'] for p in placements):
            raise ValueError('initial injection invalid')
        edges, cursor, swaps = {single.edge(*e) for e in graph['edges']}, 0, 0
        for step in witness['steps']:
            if set(step) == {'swap'}:
                a, b = step['swap']
                if single.edge(a, b) not in edges:
                    raise ValueError('illegal physical swap')
                placements = [b if p == a else a if p == b else p for p in placements]
                swaps += 1
            elif set(step) == {'cx', 'physical'}:
                if cursor >= len(events) or tuple(step['cx']) != events[cursor]:
                    raise ValueError('different gate/order between witnesses')
                a, b = events[cursor]; physical = [placements[a], placements[b]]
                if physical != step['physical'] or single.edge(*physical) not in edges:
                    raise ValueError('directed gate replay failed')
                cursor += 1
            else:
                raise ValueError('unknown witness step')
        if cursor != len(events) or placements != witness['final_l2p'] or swaps != witness['reference_swap_count'] or not glinks <= swaps <= MAX_SWAPS:
            raise ValueError('witness end/cost mismatch')
