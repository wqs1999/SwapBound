# SwapBound benchmark circuits

English | [简体中文](README.zh-CN.md)

This directory contains **17 real circuits, 9 wide circuits and 57 QASMBench large circuits** used in the SwapBound paper. See the [experiment instructions](../experiments/README.md) to run the benchmarks or download the result tables.

```text
circuits/
  real/<name>/        circuit.qasm, info.json, available solver solutions
  wide/<name>/        circuit.qasm, info.json, available solver solutions
  large/<name>/       circuit.qasm, info.json
topologies/          standard and extended coupling graphs; generate.py
wide_generation/     wide-circuit construction code and recipes.json
README.md
```

## Circuits and solutions

Each circuit directory contains its input QASM and an `info.json` giving its
width, decomposed CX count and physical topology filenames. The topology files
are in `topologies/`.

For real and wide circuits, `optimal_swaps` gives the minimum number of SWAPs on
the specified topology. Each of the 49 known optima has a mapped circuit in
`solution_grid.qasm` or `solution_heavy_hex.qasm`. The entries in `initial_layout`
and `final_layout` give the physical position of each logical wire in index order.
Q-Synth produced 48 mappings. The tables use **0** for a
SWAP-free mapping and **—** for an unknown optimum. Large circuits have no exact labels here.

CX counts in the tables refer to the established gate decomposition. A
`sort_interaction_endpoints` flag, where present, records the experiment's
undirected endpoint convention; it does not reorder gates.

The real set contains 8 MLQM-evaluation circuits and 9 HAQA-evaluation circuits.
The files are the actual experimental inputs; MLQM-derived files have the
solver-basis normalization used in those experiments. Large inputs come from
[QASMBench](https://github.com/pnnl/QASMBench). Its license is retained in
`LICENSE-QASMBench.txt`; the other circuits retain their original attribution.

`QV_n1000` is supplied as **`circuit.qasm.gz`**, a compressed QASM rather than
a tar archive. Its expanded QASM is about 275 MB, beyond GitHub's ordinary
single-file limit. It can be read using Python's `gzip.open()`.

## Physical topologies

`grid120.json` is the 12-by-10 standard grid, and `heavy_hex127.json` is the
standard 127-qubit Eagle coupling graph. The large-circuit experiment uses full
grids and regular heavy-hex graphs with enough capacity. Inputs with at most
177 logical wires use the 182/193-node pair; larger inputs use a balanced grid
and the smallest adequate odd-distance heavy-hex graph. Each circuit's JSON
names the exact graphs used.

Run the following commands from the repository root to generate extended graphs. Heavy-hex generation uses Qiskit 2.3.1.

```sh
python benchmarks/topologies/generate.py --qubits 500 --output benchmarks/_generated/topologies
python benchmarks/topologies/generate.py --grid 12 10 --output benchmarks/_generated/topologies
```

The standard Eagle127 graph is a device coupling graph supplied directly; it
is not the regular distance-7 heavy-hex graph. Vertex numbering is preserved in
all supplied JSON files.

## Reproduce the wide circuits

The two construction routines build connected interaction graphs together with
feasible mapping witnesses, following the construct-with-witness idea in
[QUEKO](https://arxiv.org/abs/2002.09783) and
[QKNOB](https://arxiv.org/abs/2301.08932). They are independent adaptations.
One routine constructs against one graph; the other jointly constructs one
circuit with separate feasible witnesses on both graph families. Each construction
gives an upper bound on the minimum SWAP count.

Python 3.12 was used for generation. The wide generator needs only the standard
library; the fixed parameters and seeds are in [recipes.json](wide_generation/recipes.json). Run from the repository root:

```sh
python benchmarks/wide_generation/generate.py --all --output benchmarks/_generated/wide
python benchmarks/wide_generation/generate.py --circuit W2 --output benchmarks/_generated/one
```

The generator refuses to overwrite existing output files.

## Circuit list


### Real circuits

| Circuit | Qubits | CX gates | Grid optimum | Heavy-hex optimum |
|---|---:|---:|---|---|
| [4mod5-v1_22](circuits/real/4mod5-v1_22) | 5 | 11 | 3 | 3 |
| [adder](circuits/real/adder) | 4 | 10 | 0 | 2 |
| [barenco_tof_4](circuits/real/barenco_tof_4) | 7 | 34 | 5 | 8 |
| [barenco_tof_5](circuits/real/barenco_tof_5) | 9 | 50 | 6 | 14 |
| [basis_test_n4](circuits/real/basis_test_n4) | 4 | 46 | 0 | 0 |
| [bv_n14](circuits/real/bv_n14) | 14 | 13 | 3 | 7 |
| [cat_n35](circuits/real/cat_n35) | 35 | 34 | 0 | 0 |
| [fredkin_n3](circuits/real/fredkin_n3) | 3 | 8 | 2 | 2 |
| [ghz_n40](circuits/real/ghz_n40) | 40 | 39 | 0 | 0 |
| [ghz_state_n23](circuits/real/ghz_state_n23) | 23 | 22 | 0 | 0 |
| [or](circuits/real/or) | 3 | 6 | 2 | 2 |
| [qaoa5](circuits/real/qaoa5) | 5 | 8 | 0 | 0 |
| [qpe_n9](circuits/real/qpe_n9) | 9 | 43 | 9 | 12 |
| [simon_n6](circuits/real/simon_n6) | 6 | 14 | 3 | 3 |
| [tof_4](circuits/real/tof_4) | 7 | 22 | 1 | 3 |
| [vbe_adder_3](circuits/real/vbe_adder_3) | 10 | 50 | 7 | 10 |
| [wstate_n3](circuits/real/wstate_n3) | 3 | 9 | 2 | 2 |


### Wide circuits

| Circuit | Qubits | CX gates | Grid optimum | Heavy-hex optimum |
|---|---:|---:|---|---|
| [W1](circuits/wide/W1) | 20 | 19 | 0 | 0 |
| [W2](circuits/wide/W2) | 20 | 25 | 1 | 5 |
| [W3](circuits/wide/W3) | 24 | 35 | 2 | — |
| [W4](circuits/wide/W4) | 34 | 36 | 1 | 1 |
| [W5](circuits/wide/W5) | 40 | 57 | 3 | — |
| [W6](circuits/wide/W6) | 48 | 53 | 1 | 2 |
| [W7](circuits/wide/W7) | 62 | 70 | 2 | 3 |
| [W8](circuits/wide/W8) | 72 | 83 | 2 | 2 |
| [W9](circuits/wide/W9) | 120 | 125 | — | 1 |


### QASMBench large

| Circuit | Qubits | CX gates | Grid | Heavy-hex |
|---|---:|---:|---|---|
| [adder_n118](circuits/large/adder_n118) | 118 | 845 | grid_13x14 | heavy_hex_d9 |
| [adder_n28](circuits/large/adder_n28) | 28 | 195 | grid_13x14 | heavy_hex_d9 |
| [adder_n433](circuits/large/adder_n433) | 433 | 3120 | grid_20x22 | heavy_hex_d15 |
| [adder_n64](circuits/large/adder_n64) | 64 | 455 | grid_13x14 | heavy_hex_d9 |
| [bv_n140](circuits/large/bv_n140) | 140 | 72 | grid_13x14 | heavy_hex_d9 |
| [bv_n280](circuits/large/bv_n280) | 280 | 152 | grid_16x18 | heavy_hex_d11 |
| [bv_n30](circuits/large/bv_n30) | 30 | 18 | grid_13x14 | heavy_hex_d9 |
| [bv_n70](circuits/large/bv_n70) | 70 | 36 | grid_13x14 | heavy_hex_d9 |
| [bwt_n177](circuits/large/bwt_n177) | 177 | 4641200 | grid_13x14 | heavy_hex_d9 |
| [bwt_n37](circuits/large/bwt_n37) | 37 | 632400 | grid_13x14 | heavy_hex_d9 |
| [bwt_n57](circuits/large/bwt_n57) | 57 | 1209200 | grid_13x14 | heavy_hex_d9 |
| [bwt_n97](circuits/large/bwt_n97) | 97 | 2353200 | grid_13x14 | heavy_hex_d9 |
| [cat_n130](circuits/large/cat_n130) | 130 | 129 | grid_13x14 | heavy_hex_d9 |
| [cat_n260](circuits/large/cat_n260) | 260 | 259 | grid_16x17 | heavy_hex_d11 |
| [cat_n35](circuits/large/cat_n35) | 35 | 34 | grid_13x14 | heavy_hex_d9 |
| [cat_n65](circuits/large/cat_n65) | 65 | 64 | grid_13x14 | heavy_hex_d9 |
| [dnn_n33](circuits/large/dnn_n33) | 33 | 248 | grid_13x14 | heavy_hex_d9 |
| [dnn_n51](circuits/large/dnn_n51) | 51 | 392 | grid_13x14 | heavy_hex_d9 |
| [ghz_n127](circuits/large/ghz_n127) | 127 | 126 | grid_13x14 | heavy_hex_d9 |
| [ghz_n255](circuits/large/ghz_n255) | 255 | 254 | grid_15x17 | heavy_hex_d11 |
| [ghz_n40](circuits/large/ghz_n40) | 40 | 39 | grid_13x14 | heavy_hex_d9 |
| [ghz_n78](circuits/large/ghz_n78) | 78 | 77 | grid_13x14 | heavy_hex_d9 |
| [ising_n34](circuits/large/ising_n34) | 34 | 66 | grid_13x14 | heavy_hex_d9 |
| [ising_n42](circuits/large/ising_n42) | 42 | 82 | grid_13x14 | heavy_hex_d9 |
| [ising_n420](circuits/large/ising_n420) | 420 | 838 | grid_20x21 | heavy_hex_d15 |
| [ising_n66](circuits/large/ising_n66) | 66 | 130 | grid_13x14 | heavy_hex_d9 |
| [ising_n98](circuits/large/ising_n98) | 98 | 194 | grid_13x14 | heavy_hex_d9 |
| [knn_n129](circuits/large/knn_n129) | 129 | 512 | grid_13x14 | heavy_hex_d9 |
| [knn_n31](circuits/large/knn_n31) | 31 | 120 | grid_13x14 | heavy_hex_d9 |
| [knn_n341](circuits/large/knn_n341) | 341 | 1360 | grid_18x19 | heavy_hex_d13 |
| [knn_n41](circuits/large/knn_n41) | 41 | 160 | grid_13x14 | heavy_hex_d9 |
| [knn_n67](circuits/large/knn_n67) | 67 | 264 | grid_13x14 | heavy_hex_d9 |
| [multiplier_n350](circuits/large/multiplier_n350) | 350 | 165200 | grid_18x20 | heavy_hex_d13 |
| [multiplier_n400](circuits/large/multiplier_n400) | 400 | 216000 | grid_20x20 | heavy_hex_d13 |
| [multiplier_n45](circuits/large/multiplier_n45) | 45 | 2574 | grid_13x14 | heavy_hex_d9 |
| [multiplier_n75](circuits/large/multiplier_n75) | 75 | 7350 | grid_13x14 | heavy_hex_d9 |
| [qft_n160](circuits/large/qft_n160) | 160 | 25440 | grid_13x14 | heavy_hex_d9 |
| [qft_n29](circuits/large/qft_n29) | 29 | 812 | grid_13x14 | heavy_hex_d9 |
| [qft_n320](circuits/large/qft_n320) | 320 | 102080 | grid_17x19 | heavy_hex_d13 |
| [qft_n63](circuits/large/qft_n63) | 63 | 3906 | grid_13x14 | heavy_hex_d9 |
| [qugan_n111](circuits/large/qugan_n111) | 111 | 872 | grid_13x14 | heavy_hex_d9 |
| [qugan_n39](circuits/large/qugan_n39) | 39 | 296 | grid_13x14 | heavy_hex_d9 |
| [qugan_n395](circuits/large/qugan_n395) | 395 | 3144 | grid_19x21 | heavy_hex_d13 |
| [qugan_n71](circuits/large/qugan_n71) | 71 | 552 | grid_13x14 | heavy_hex_d9 |
| [QV_n100](circuits/large/QV_n100) | 100 | 15000 | grid_13x14 | heavy_hex_d9 |
| [QV_n1000](circuits/large/QV_n1000) | 1000 | 1500000 | grid_31x33 | heavy_hex_d21 |
| [QV_n32](circuits/large/QV_n32) | 32 | 1536 | grid_13x14 | heavy_hex_d9 |
| [square_root_n45](circuits/large/square_root_n45) | 45 | 54151 | grid_13x14 | heavy_hex_d9 |
| [square_root_n60](circuits/large/square_root_n60) | 60 | 415123 | grid_13x14 | heavy_hex_d9 |
| [swap_test_n115](circuits/large/swap_test_n115) | 115 | 456 | grid_13x14 | heavy_hex_d9 |
| [swap_test_n361](circuits/large/swap_test_n361) | 361 | 1440 | grid_19x19 | heavy_hex_d13 |
| [swap_test_n41](circuits/large/swap_test_n41) | 41 | 160 | grid_13x14 | heavy_hex_d9 |
| [swap_test_n83](circuits/large/swap_test_n83) | 83 | 328 | grid_13x14 | heavy_hex_d9 |
| [wstate_n118](circuits/large/wstate_n118) | 118 | 234 | grid_13x14 | heavy_hex_d9 |
| [wstate_n36](circuits/large/wstate_n36) | 36 | 70 | grid_13x14 | heavy_hex_d9 |
| [wstate_n380](circuits/large/wstate_n380) | 380 | 758 | grid_19x20 | heavy_hex_d13 |
| [wstate_n76](circuits/large/wstate_n76) | 76 | 150 | grid_13x14 | heavy_hex_d9 |
