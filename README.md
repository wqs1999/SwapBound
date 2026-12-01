# SwapBound

English | [简体中文](README.zh-CN.md)

Reference implementation of *Lower bounds on SWAP counts for quantum circuit mapping*.

Given a circuit and a hardware coupling graph, SwapBound returns a certified lower bound `B` on the number of routing SWAPs. An exact mapper minimizing inserted SWAPs can start its search at `B`.

## Quick start

Use Python 3.12 in a virtual environment. Install the package from this directory and run the example.

```sh
python -m pip install -e .
python -m swapbound --input examples/request.json
```

The Python interface accepts the number of logical qubits, the ordered pairs of logical operands after CX decomposition, and the physical coupling graph. Qubit indices start at zero.

```python
from swapbound import lower_bound

path = {"numQubits": 4, "edges": [(0, 1), (1, 2), (2, 3)]}
triangle = [(0, 1), (1, 2), (0, 2)]
print(lower_bound(4, triangle, path))  # 1
```

A fixed layout on a path cannot realize all three edges of a triangle. Use `compute(n, events, coupling)` to inspect the component bounds, selected groups, and endpoint weights. For multiple circuits in one process, `initialize()` prepares the numerical kernels once. The CLI also accepts one JSON request per line with `--serve`.

## OpenQASM input

Install the optional frontend with `python -m pip install -e ".[qasm]"`. It reads OpenQASM 2 and expands gate definitions in source order. Conditional operations that can introduce two-qubit demands are unsupported.

```python
import json
from pathlib import Path
from swapbound import lower_bound
from swapbound.qasm import extract

dataset = Path("benchmarks")
qasm = dataset / "circuits/real/adder/circuit.qasm"
topology = dataset / "topologies/grid120.json"
n, events, _ = extract(qasm.read_text(encoding="utf-8"))
graph = json.loads(topology.read_text(encoding="utf-8"))
print(lower_bound(n, events, graph))
```

## Reading the implementation

Start with [algorithm.py](src/swapbound/algorithm.py), which combines three bounds.

| Bound | Computation |
|---|---|
| Global structure | [hardware.py](src/swapbound/hardware.py) extracts the graph's capacity. [structural.py](src/swapbound/structural.py) checks whether the circuit's interactions violate a necessary condition for a fixed layout. |
| Temporal windows | [windows.py](src/swapbound/windows.py) traces a dependency chain and counts disjoint windows that each require movement. |
| Local groups | [selection.py](src/swapbound/selection.py) selects groups of four logical qubits. [projection.py](src/swapbound/projection.py) projects their gates in execution order. [local.py](src/swapbound/local.py) computes the cost of satisfying each group's demands, and [pooling.py](src/swapbound/pooling.py) combines these costs under a shared endpoint budget. |

For the local cost calculation, [state_graph.py](src/swapbound/state_graph.py) defines admissible adjacency states. [state_costs.py](src/swapbound/state_costs.py) and [tables.py](src/swapbound/tables.py) compute transition distances. [propagation.py](src/swapbound/propagation.py) propagates costs through the gate dependencies.

## Benchmarks and experiments

The [benchmark dataset](benchmarks/README.md) contains the circuits, mapped solutions, hardware topologies and wide-circuit generator used in the paper. The [experiment results and instructions](experiments/README.md) include the per-instance bounds, ablations and solver comparisons. Run the package tests with `python -m unittest discover -s tests -v`.

## License

The SwapBound implementation, experiment scripts and generators are released under the [MIT License](LICENSE). Third-party benchmark circuits retain their original terms. See the [QASMBench license](benchmarks/LICENSE-QASMBench.txt).
