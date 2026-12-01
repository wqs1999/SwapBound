# SwapBound 实验电路

[English](README.md) | 简体中文

本目录收录 SwapBound 论文使用的 83 条电路。真实电路和宽电路附有已知的最优 SWAP 数，QASMBench 大规模电路列出电路规模和实验使用的物理拓扑。运行命令和逐例结果见[实验说明](../experiments/README.zh-CN.md)。

```text
circuits/
  real/<电路名>/      17 条真实电路
  wide/<电路名>/       9 条宽电路
  large/<电路名>/     57 条 QASMBench 大规模电路
topologies/          物理耦合图与生成脚本
wide_generation/     宽电路构造代码、参数和随机种子
```

## 电路与最优解

每条电路都有独立目录。`circuit.qasm` 是实验输入，`info.json` 给出逻辑比特数、门分解后的 CX 数，以及该电路在两类硬件上使用的拓扑文件名。真实电路中有 8 条取自 MLQM 实验，沿用该实验的求解器基门表示，另有 9 条取自 HAQA 实验。

`optimal_swaps` 表示电路在**指定拓扑**上所需的最少 SWAP 数。表中的 **0** 表示存在无需插入 SWAP 的映射，**—** 表示最优值未知。真实电路与宽电路共有 49 个已知最优值，每个都附有对应的映射电路。网格的解文件为 `solution_grid.qasm`，重六边形的为 `solution_heavy_hex.qasm`。`initial_layout` 和 `final_layout` 按逻辑比特编号从 0 开始列出初始和最终物理位置。

其中 48 份映射由 Q-Synth 输出。

部分电路的 `info.json` 含有 `sort_interaction_endpoints` 字段，表示记录无向交互时对同一扇门的两个端点按编号排序，门的先后顺序保持不变。

大规模电路取自 QASMBench 的 large 子集，未标注最优值。为便于 GitHub 托管，解压后约 275 MB 的 `QV_n1000` 以 `circuit.qasm.gz` 提供，可用 Python 的 `gzip.open()` 直接读取。[QASMBench 数据源](https://github.com/pnnl/QASMBench) · [原项目许可证](LICENSE-QASMBench.txt)

## 物理拓扑

真实电路与宽电路使用两张完整耦合图。网格为 12 行 × 10 列，共 120 个物理比特。重六边形采用 Eagle 设备的 127 比特耦合图，复现实验时应直接使用随附的设备图。[120 比特网格](topologies/grid120.json) · [127 比特 Eagle](topologies/heavy_hex127.json)

大规模电路按容量选择拓扑。逻辑比特数不超过 177 时，统一使用 182 节点网格和 193 节点重六边形。更大的电路使用接近正方形的网格，并选取容量足够且距离参数最小的奇数距离规则重六边形。各电路的 `info.json` 指向实际使用的图，拓扑文件保留实验中的节点编号。

在仓库根目录运行以下命令可按容量或指定网格尺寸生成拓扑。生成规则重六边形时使用 Qiskit 2.3.1。

```sh
python benchmarks/topologies/generate.py --qubits 500 --output benchmarks/_generated/topologies
python benchmarks/topologies/generate.py --grid 12 10 --output benchmarks/_generated/topologies
```

## 复现宽电路

生成器在构造连通的逻辑交互图时，同时构造可行的映射方案。一种构造针对单张耦合图，另一种为同一条电路在两类拓扑上各构造一份可行映射。构造方案的 SWAP 数给出最优值的上界。两种构造均为独立实现，思路参考了 [QUEKO](https://arxiv.org/abs/2002.09783) 和 [QKNOB](https://arxiv.org/abs/2301.08932)。

实验使用 Python 3.12，宽电路生成器只依赖标准库。固定参数与随机种子保存在 [recipes.json](wide_generation/recipes.json)。在仓库根目录运行第一条命令可复现全部 9 条宽电路，第二条只生成指定电路。请使用新的输出路径，生成器会保留已有文件。

```sh
python benchmarks/wide_generation/generate.py --all --output benchmarks/_generated/wide
python benchmarks/wide_generation/generate.py --circuit W2 --output benchmarks/_generated/one
```

## 电路清单

### 真实电路

| 电路 | 逻辑比特数 | CX 门数 | 网格最优 SWAP 数 | 重六边形最优 SWAP 数 |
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

### 宽电路

| 电路 | 逻辑比特数 | CX 门数 | 网格最优 SWAP 数 | 重六边形最优 SWAP 数 |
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

### QASMBench 大规模电路

| 电路 | 逻辑比特数 | CX 门数 | 网格拓扑 | 重六边形拓扑 |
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
