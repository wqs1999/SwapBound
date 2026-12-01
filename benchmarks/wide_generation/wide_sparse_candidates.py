"""在一张物理耦合图上构造宽电路，并回放其映射方案。"""
from __future__ import annotations

from collections import deque
from itertools import combinations
import random
import re


BLOCK_EDGES = 6
MAX_TREE_ATTEMPTS = 64


def edge(a, b):
    return tuple(sorted((a, b)))


def adjacency(n, edges):
    result = [set() for _ in range(n)]
    for a, b in edges:
        if type(a) is not int or type(b) is not int or not 0 <= a < n or not 0 <= b < n or a == b:
            raise ValueError('invalid edge')
        result[a].add(b)
        result[b].add(a)
    return result


def bipartite(n, edges):
    neighbors = adjacency(n, edges)
    color = {}
    for root in range(n):
        if root in color:
            continue
        color[root] = 0
        todo = deque([root])
        while todo:
            a = todo.popleft()
            for b in sorted(neighbors[a]):
                if b not in color:
                    color[b] = 1-color[a]
                    todo.append(b)
                elif color[b] == color[a]:
                    return False
    return True


def normalize_topology(payload):
    n = payload['numQubits']
    if type(n) is not int or n < 3:
        raise ValueError('invalid physical register')
    nodes = payload.get('nodes', list(range(n)))
    ids = [x['id'] if isinstance(x, dict) else x for x in nodes]
    if len(ids) != n or set(ids) != set(range(n)):
        raise ValueError('incomplete physical register')
    edges = sorted({edge(a, b) for a, b in payload['edges']})
    adjacency(n, edges)
    if len(edges) != payload.get('numEdges', len(edges)):
        raise ValueError('edge count mismatch')
    if {v for e in edges for v in e} != set(range(n)):
        raise ValueError('edge-only solver interface would omit isolated vertices')
    if not bipartite(n, edges):
        raise ValueError('triangle glinks require bipartite full hardware')
    return {'id': payload['id'], 'type': payload['type'], 'numQubits': n,
            'numEdges': len(edges), 'nodes': list(range(n)), 'edges': [list(e) for e in edges]}


def grow_tree(topology, n, rng):
    neighbors = adjacency(topology['numQubits'], topology['edges'])
    occupied = {rng.randrange(topology['numQubits'])}
    tree = []
    while len(occupied) < n:
        frontier = [(a, b) for a in sorted(occupied) for b in sorted(neighbors[a]) if b not in occupied]
        if not frontier:
            raise ValueError('component too small for requested active width')
        a, b = rng.choice(frontier)
        occupied.add(b)
        tree.append(edge(a, b))
    return sorted(occupied), tree


def disjoint_wedges(topology, tree, k, rng):
    neighbors = adjacency(topology['numQubits'], tree)
    wedges = [(a, b, c) for b, ns in enumerate(neighbors) for a, c in combinations(sorted(ns), 2)]
    rng.shuffle(wedges)
    chosen, used = [], set()
    for wedge in wedges:
        if used.isdisjoint(wedge):
            a, b, c = wedge
            if rng.randrange(2):
                a, c = c, a
            chosen.append((a, b, c))
            used.update(wedge)
            if len(chosen) == k:
                return chosen
    return chosen


def qasm(n, events):
    return '\n'.join(['OPENQASM 2.0;', 'include "qelib1.inc";', f'qreg q[{n}];'] +
                     [f'cx q[{a}],q[{b}];' for a, b in events])+'\n'


def parse_qasm(text):
    lines = text.strip().splitlines()
    if lines[:2] != ['OPENQASM 2.0;', 'include "qelib1.inc";']:
        raise ValueError('unexpected QASM header')
    register = re.fullmatch(r'qreg q\[(\d+)\];', lines[2])
    if register is None:
        raise ValueError('unexpected QASM register')
    events = []
    for line in lines[3:]:
        match = re.fullmatch(r'cx q\[(\d+)\],q\[(\d+)\];', line)
        if match is None:
            raise ValueError('unexpected non-CX instruction')
        events.append(tuple(map(int, match.groups())))
    n = int(register.group(1))
    adjacency(n, events)
    return n, events


def check_interactions(n, events):
    neighbors = adjacency(n, events)
    seen = {0}
    pending = [0]
    while pending:
        for q in neighbors[pending.pop()] - seen:
            seen.add(q)
            pending.append(q)
    if len(seen) != n:
        raise ValueError('interactions must connect all logical wires')
    if any(a == b for a, b in zip(events, events[1:])):
        raise ValueError('consecutive identical CX gates')


def generate(payload, n, k, seed):
    topology = normalize_topology(payload)
    if type(n) is not int or not 3 <= n <= topology['numQubits']:
        raise ValueError('logical width outside full hardware')
    if type(k) is not int or k < 0 or 3*k > n:
        raise ValueError('reference cost incompatible with disjoint-wedge policy')
    if type(seed) is not int:
        raise ValueError('integer seed required')
    rng = random.Random(seed)
    for attempt in range(1, MAX_TREE_ATTEMPTS+1):
        occupied, tree = grow_tree(topology, n, rng)
        wedges = disjoint_wedges(topology, tree, k, rng) if k else []
        if len(wedges) == k:
            break
    else:
        raise ValueError('bounded tree/wedge construction failed; no extra budget')
    occupied_set = set(occupied)
    physical_edges = [tuple(e) for e in topology['edges'] if set(e) <= occupied_set]
    if k and len(physical_edges) < BLOCK_EDGES:
        raise ValueError('not enough distinct physical edges for sparse block')
    placements = occupied[:]
    rng.shuffle(placements)
    initial = placements[:]
    p2l = {p: q for q, p in enumerate(placements)}
    events, fragments, triangles = [], [], []

    def append_fragment(physical, swap, triangle=None):
        start = len(events)
        directed = []
        for a, b in physical:
            if rng.randrange(2):
                a, b = b, a
            directed.append([a, b])
            events.append((p2l[a], p2l[b]))
        fragments.append({'index': len(fragments), 'start': start, 'end': len(events),
                          'swap_before': list(swap) if swap else None,
                          'physical_cx': directed, 'triangle_logical': triangle})

    rng.shuffle(tree)
    append_fragment(tree, None)
    for i, (a, b, c) in enumerate(wedges):
        triangle = [p2l[a], p2l[b], p2l[c]]
        triangles.append(triangle)
        p2l[b], p2l[c] = p2l[c], p2l[b]
        required = {edge(a, b), edge(b, c)}
        if i+1 < len(wedges):
            x, y, z = wedges[i+1]
            required.update((edge(x, y), edge(y, z)))
        # 补充交互边时优先选择与当前片段相邻的边，保留独立门之间的并行性。
        support = {v for e in required for v in e}
        local = [e for e in physical_edges if e not in required and set(e) & support]
        rng.shuffle(local)
        far = [e for e in physical_edges if e not in required and e not in local]
        rng.shuffle(far)
        for candidate in local+far:
            if len(required) >= BLOCK_EDGES:
                break
            required.add(candidate)
        trigger = edge(a, b)
        rest = sorted(required-{trigger})
        rng.shuffle(rest)
        append_fragment([trigger]+rest, (b, c), triangle)
    final = [None]*n
    for p, q in p2l.items():
        final[q] = p
    witness = {'initial_l2p': initial, 'final_l2p': final,
               'reference_swap_count': k, 'fragments': fragments,
               'logical_triangles': triangles}
    text = qasm(n, events)
    validate(text, topology, witness, n, k)
    return text, witness


def validate(text, topology, witness, expected_width, k):
    """按顺序回放物理门，核对逻辑操作、物理邻接关系、最终布局和交换次数。"""
    n, events = parse_qasm(text)
    if n != expected_width:
        raise ValueError('width mismatch')
    placements = list(witness['initial_l2p'])
    if (len(placements) != n or len(set(placements)) != n or
            any(type(p) is not int or not 0 <= p < topology['numQubits'] for p in placements)):
        raise ValueError('invalid initial injection')
    edges = {tuple(e) for e in topology['edges']}
    cursor, swaps, triangles, used = 0, 0, [], set()
    previous_edges = set()
    fragments = witness['fragments']
    for i, fragment in enumerate(fragments):
        if fragment['index'] != i or fragment['start'] != cursor:
            raise ValueError('non-contiguous witness fragments')
        swap = fragment['swap_before']
        if i == 0:
            if swap is not None or fragment['triangle_logical'] is not None:
                raise ValueError('initial fragment must not have a transition')
        else:
            if swap is None or len(swap) != 2 or edge(*swap) not in edges:
                raise ValueError('invalid physical SWAP')
            a, b = swap
            if a not in placements or b not in placements:
                raise ValueError('this generator forbids idle-token transitions')
            qa, qb = placements.index(a), placements.index(b)
            placements[qa], placements[qb] = b, a
            swaps += 1
        stop = fragment['end']
        if not cursor < stop <= len(events) or stop-cursor != len(fragment['physical_cx']):
            raise ValueError('bad fragment gate range')
        for (qa, qb), physical in zip(events[cursor:stop], fragment['physical_cx']):
            if physical != [placements[qa], placements[qb]] or edge(*physical) not in edges:
                raise ValueError('directed gate replay disagrees with full hardware')
        current_edges = {edge(*e) for e in events[cursor:stop]}
        if i:
            triangle = fragment['triangle_logical']
            if (len(triangle) != 3 or len(set(triangle)) != 3 or
                    any(type(q) is not int or not 0 <= q < n for q in triangle)):
                raise ValueError('invalid logical triangle')
            if not {edge(*p) for p in combinations(triangle, 2)} <= previous_edges | current_edges:
                raise ValueError('triangle is not in adjacent fragment union')
            if not used.isdisjoint(triangle):
                raise ValueError('triangles are not vertex-disjoint')
            used.update(triangle)
            triangles.append(triangle)
        previous_edges = current_edges
        cursor = stop
    if (cursor != len(events) or placements != witness['final_l2p'] or swaps != k or
            swaps != witness['reference_swap_count'] or len(fragments) != k+1 or
            triangles != witness['logical_triangles']):
        raise ValueError('witness endpoint/cost mismatch')
    if len(events) != n-1+BLOCK_EDGES*k:
        raise ValueError('sparse CX budget mismatch')
    check_interactions(n, events)
    if k and bipartite(n, events):
        raise ValueError('positive candidate lost its triangle obstruction')
