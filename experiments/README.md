# Bound and ablation experiments

English | [简体中文](README.zh-CN.md)

## Results reported in the paper

| File | Contents |
|---|---|
| [bounds.csv](results/bounds.csv) | All 163 instances. Circuit and hardware sizes, component bounds `G`, `W`, `R`, their maximum, and initialization and computation times. The optimum is given for all 49 labelled instances and left blank for the 114 large instances. |
| [ablations.csv](results/ablations.csv) | The full bound and the bound under each of the five ablations, one row per instance. |
| [solver.csv](results/solver.csv) | The 34 real instances. Q-Synth time from zero and from the bound, total time including bound computation, and speedup (baseline divided by total). The solver times for the 11 zero-SWAP instances are means over ten runs. |
| [bv_n14_queries.csv](results/bv_n14_queries.csv) | Per-budget query times and SAT/UNSAT outcomes for both searches on the grid and heavy-hex lattice. A skipped budget has no row. |

Use `instance_id` to join the files or select an instance with the scripts below. The wide circuits use the paper's names W1–W9. For example, `wide/W2__grid120` selects W2 on the 120-qubit grid. Times are in seconds. In `bounds.csv`, initialization includes a shared 1.094836199976271 s paid once per process, plus input reading, parsing and gate decomposition. Computation includes scanning the decomposed circuit and computing the bound. The scripts below record the scan in their input-preparation stage.

## Running the experiments

Run these commands from the repository root. The scripts use the [included dataset](../benchmarks/README.md) by default. To select another dataset directory, pass its path with `--dataset`.

```sh
python -m pip install -e ".[qasm]"
python experiments/run_bounds.py --set real34 --output real34.jsonl
python experiments/run_ablations.py --set large_wide129 --output ablations.jsonl
```

| Set | Circuit–topology instances |
|---|---:|
| `real34` | 34 real |
| `wide15` | 15 wide with exact SWAP labels |
| `qasmbench_large114` | 114 QASMBench large |
| `large_wide129` | 114 large and 15 wide |
| `all163` | All 163 instances |

To run one instance, add e.g. `--instance real/adder__grid120`. Choose a new output filename for each run.

| Variant | Computation |
|---|---|
| `full` | Complete method |
| `no_global` | Omit the global structural bound from the final maximum. Its witness can still seed local group selection. |
| `no_windows` | Omit the dependency-window bound. |
| `no_local` | Omit local group analysis and pooling. |
| `no_pooling` | Retain the strongest single group and omit pooled bounds. |
| `no_reallocation` | Pool the local costs with the initial weights and omit reallocation. |

Each result records the instance, variant, lower bound, component bounds and elapsed time. The process initializes once and prepares each circuit's QASM once across its topologies and variants. The input-preparation record covers reading, decomposition and interaction extraction. The result's `compute_seconds` measures the call from prepared interactions to the returned bound.

## Exact-solver settings used in the paper

The exact-solver experiment used Q-Synth 5.1 with the CaDiCaL SAT solver to minimize the number of inserted SWAPs on the full bidirectional coupling graph with ancillas allowed. The forward search advanced one SWAP at a time, starting at zero for the baseline and at the certified bound for SwapBound.
