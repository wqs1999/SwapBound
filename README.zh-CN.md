# SwapBound

[English](README.md) | 简体中文

本仓库提供论文 *Lower bounds on SWAP counts for quantum circuit mapping* 的参考实现。

给定一个量子电路和一张硬件耦合图，SwapBound 计算映射该电路至少需要插入多少个 SWAP。若返回的下界为 `B`，则所有少于 `B` 个 SWAP 的方案都不可行。以 SWAP 数最少为目标的精确求解器可以直接从 `B` 层开始搜索。

## 快速开始

在 Python 3.12 虚拟环境中，从本仓库根目录安装并运行示例。

```sh
python -m pip install -e .
python -m swapbound --input examples/request.json
```

在 Python 中调用 `lower_bound(n, events, coupling)` 即可得到整数下界。`n` 是逻辑比特数，`events` 按电路顺序列出门分解后每个 CX 的两个逻辑操作数，`coupling` 给出物理比特数和耦合边。逻辑与物理比特均从 0 开始编号。

```python
from swapbound import lower_bound

path = {"numQubits": 4, "edges": [(0, 1), (1, 2), (2, 3)]}
triangle = [(0, 1), (1, 2), (0, 2)]
print(lower_bound(4, triangle, path))  # 输出 1
```

例中，逻辑比特 0、1、2 两两都有交互，而链式硬件上任意三个节点都无法两两相邻。因此，无论初始布局如何，至少需要一次 SWAP。

要查看各分项下界、选中的四线组和端点权重，可调用 `compute(n, events, coupling)`。在同一进程中连续处理多个电路时，可以先调用一次 `initialize()` 准备计算内核。命令行的 `--serve` 模式支持从标准输入逐行读取 JSON 请求并复用初始化结果。

## 读取 OpenQASM 电路

安装可选前端后，可以直接读取 OpenQASM 2 电路。前端按输入顺序展开门定义并提取 CX 交互。当前支持范围不含可能引入双比特交互的条件操作。

```sh
python -m pip install -e ".[qasm]"
```

在仓库根目录运行以下示例，可计算随附的真实电路 `adder` 在 120 比特网格上的下界。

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

## 对照论文阅读源码

建议从 [algorithm.py](src/swapbound/algorithm.py) 的 `compute` 函数开始。它汇总三个部分得到的下界，取最大值作为最终结果。

| 部分 | 计算过程 | 源码 |
|---|---|---|
| 整体结构下界 | 提取硬件的度数、共同邻居数等限制，检查电路交互是否违反固定布局的必要条件。 | [硬件特征](src/swapbound/hardware.py)、[结构检查](src/swapbound/structural.py) |
| 时序窗口下界 | 沿门的依赖链扫描，找出各自必须移动、可以分别计数的窗口。 | [依赖链与窗口](src/swapbound/windows.py) |
| 局部下界 | 选择四条逻辑线组成一组，按原顺序投影组内交互并计算局部费用，再按共享端点的权重预算合并各组费用。 | [选组](src/swapbound/selection.py)、[投影](src/swapbound/projection.py)、[局部费用](src/swapbound/local.py)、[合并与权重重分配](src/swapbound/pooling.py) |

要细看一组内的费用如何计算，可依次查看[四线邻接状态](src/swapbound/state_graph.py)、[状态转换费用](src/swapbound/state_costs.py)和[距离表](src/swapbound/tables.py)，最后看[动态规划](src/swapbound/propagation.py)如何沿门依赖传播这些费用。

## 实验与测试

[实验数据集](benchmarks/README.zh-CN.md)收录了论文使用的电路、映射解、硬件拓扑和宽电路生成器。逐例下界、消融结果、求解器对照数据及运行命令见[实验结果与使用说明](experiments/README.zh-CN.md)。

```sh
python -m unittest discover -s tests -v
```

## 许可证

SwapBound 实现、实验脚本和生成器采用 [MIT 许可证](LICENSE)。第三方基准电路沿用各自的许可条款，见 [QASMBench 许可证](benchmarks/LICENSE-QASMBench.txt)。
