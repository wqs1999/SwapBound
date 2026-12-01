"""Generate the full grid/heavy-hex graphs used by the large-circuit dataset."""
import argparse
import json
import math
from pathlib import Path


def grid(rows, columns):
    if rows < 1 or columns < 1:
        raise ValueError('grid dimensions must be positive')
    edges = []
    for row in range(rows):
        for col in range(columns):
            u = row * columns + col
            if col + 1 < columns:
                edges.append([u, u + 1])
            if row + 1 < rows:
                edges.append([u, u + columns])
    return dict(id=f'grid_{rows}x{columns}', type='grid', numQubits=rows * columns,
                numEdges=len(edges), edges=edges)


def heavy_hex(distance):
    if distance < 3 or distance % 2 == 0:
        raise ValueError('heavy-hex distance must be an odd integer >= 3')
    from qiskit.transpiler import CouplingMap
    coupling = CouplingMap.from_heavy_hex(distance, bidirectional=False)
    edges = [list(e) for e in sorted({tuple(sorted(e)) for e in coupling.get_edges()})]
    return dict(id=f'heavy_hex_d{distance}', type='heavy_hex', numQubits=coupling.size(),
                numEdges=len(edges), edges=edges)


def for_circuit(qubits):
    if qubits < 1:
        raise ValueError('qubit count must be positive')
    # The large experiment used the same 182/193-node pair up to 177 logical
    # wires. Larger inputs use a capacity-sufficient full graph in each family.
    n = max(qubits, 177)
    rows = math.isqrt(n)
    columns = (n + rows - 1) // rows
    distance = 3
    while (5 * distance * distance - 2 * distance - 1) // 2 < n:
        distance += 2
    return grid(rows, columns), heavy_hex(distance)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument('--qubits', type=int, help='generate both large-experiment graph families for a circuit width')
    kind.add_argument('--grid', type=int, nargs=2, metavar=('ROWS', 'COLUMNS'))
    kind.add_argument('--heavy-hex', type=int, metavar='DISTANCE')
    parser.add_argument('--output', type=Path, required=True, help='output directory')
    args = parser.parse_args()
    if args.qubits is not None:
        graphs = for_circuit(args.qubits)
    elif args.grid:
        graphs = [grid(*args.grid)]
    else:
        graphs = [heavy_hex(args.heavy_hex)]
    args.output.mkdir(parents=True, exist_ok=True)
    for graph in graphs:
        path = args.output / (graph['id'] + '.json')
        with path.open('x', encoding='utf-8') as stream:
            json.dump(graph, stream, indent=2)
            stream.write('\n')
        print(path)


if __name__ == '__main__':
    main()
