# SWAP 下界计算与消融实验

[English](README.md) | 简体中文

## 论文实验结果

| 文件 | 内容 |
|---|---|
| [bounds.csv](results/bounds.csv) | 全部 163 个实例的电路与拓扑规模、三个分量下界 `G`、`W`、`R`、最终下界及初始化和计算时间。49 个实例给出最优 SWAP 数，114 个大电路实例的最优值留空。 |
| [ablations.csv](results/ablations.csv) | 每个实例一行，列出完整方法及五种消融配置各自的下界。 |
| [solver.csv](results/solver.csv) | 34 个真实电路实例从零开始和从下界开始的 Q-Synth 求解时间、计入下界计算后的总时间及加速比（基线时间除以总时间）。11 个零 SWAP 实例的求解时间取十次运行的算术平均。 |
| [bv_n14_queries.csv](results/bv_n14_queries.csv) | `bv_n14` 在网格和重六边形上的逐层查询时间及 SAT/UNSAT 结果。两种搜索各自只记录实际执行的层。 |

四张表通过 `instance_id` 关联，该字段也可直接传给脚本的 `--instance`。宽电路沿用论文中的 W1–W9 编号，例如 `wide/W2__grid120` 表示 W2 在 120 比特网格上的实例。各项时间均以秒为单位。`bounds.csv` 的初始化时间包含每个进程共用的 1.094836199976271 秒，以及实例的输入读取、解析和门分解时间；计算时间包含扫描分解后的电路和计算下界。下面的公开脚本将扫描耗时单列在输入准备阶段内。

## 运行实验

在仓库根目录运行以下命令。脚本默认读取[随附的实验数据集](../benchmarks/README.zh-CN.md)。如需使用其他数据目录，可通过 `--dataset` 指定路径。

```sh
python -m pip install -e ".[qasm]"
python experiments/run_bounds.py --set real34 --output real34.jsonl
python experiments/run_ablations.py --set large_wide129 --output ablations.jsonl
```

## 选择实验实例

每个实例对应一条电路和一张硬件拓扑。用 `--set` 选择实验集。

| 实验集 | 电路与拓扑的组合数 |
|---|---|
| `real34` | 34 个真实电路实例 |
| `wide15` | 15 个已知最优 SWAP 数的宽电路实例 |
| `qasmbench_large114` | 114 个 QASMBench 大电路实例 |
| `large_wide129` | 114 个大电路实例和 15 个宽电路实例 |
| `all163` | 全部 163 个实例 |

要单独计算 `adder` 在 120 比特网格上的下界，可在第一条实验命令中加上 `--instance real/adder__grid120`。每次运行都需要为 `--output` 指定一个新的文件名。

## 消融配置与输出

`run_bounds.py` 默认运行完整方法。`run_ablations.py` 对每个实例依次运行以下六种配置。

| 配置 | 计算方式 |
|---|---|
| `full` | 运行完整方法。 |
| `no_global` | 最终取最大值时去掉整体结构下界。结构检查找到的冲突仍可用于选择局部分组。 |
| `no_windows` | 去掉沿依赖链计算的时序窗口下界。 |
| `no_local` | 跳过局部分组分析及组间费用合并。 |
| `no_pooling` | 局部下界只取最强单组的结果。 |
| `no_reallocation` | 用初始权重合并各组费用，省去权重重分配。 |

脚本将结果逐行写入 JSONL 文件。每个进程初始化一次，每条电路的 QASM 也只读取和处理一次，随后各拓扑和消融配置复用提取出的交互序列。`input_preparation` 记录 QASM 读取、解析、门分解和交互提取的耗时。每条 `result` 记录给出实例、配置、下界及各分量；其中 `compute_seconds` 从向算法传入已准备好的交互序列和拓扑开始，计到返回下界为止。

## 论文中的精确求解器设置

精确求解实验使用 Q-Synth 5.1 和 SAT 求解器 CaDiCaL，在完整双向耦合图上最小化插入的 SWAP 数，允许使用辅助比特。基线从 0 个 SWAP 开始搜索，SwapBound 从已证明的下界开始搜索，两者每次都将 SWAP 预算增加 1。
