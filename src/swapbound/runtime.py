"""为常驻进程初始化计算内核并复用编译缓存。

Initialize numerical kernels in a resident process and reuse compiled code.
"""

import sys
import time
from .api import VARIANTS


KERNEL_MODULES = (
    "selection",
    "propagation",
    "projection",
    "windows",
    "structural",
    "state_costs",
    "state_graph",
    "tables",
)


def kernel_cache_status():
    """统计已加载的内核签名及 Numba 磁盘缓存的实际命中和未命中次数。

    Count loaded kernel signatures and observed Numba disk cache hits and misses.
    """
    result = {}
    seen = set()
    for name in KERNEL_MODULES:
        module = sys.modules.get(__package__ + "." + name)
        if module is None:
            continue
        for attr, value in vars(module).items():
            if (
                not hasattr(value, "signatures")
                or not hasattr(value, "_cache_hits")
                or id(value) in seen
            ):
                continue
            seen.add(id(value))
            result[module.__name__ + "." + attr] = dict(
                signatures=len(value.signatures),
                disk_hits=sum(value._cache_hits.values()),
                compile_misses=sum(value._cache_misses.values()),
            )
    return result


def clear_math_tables():
    """清空数学表缓存，保留已编译的内核代码。

    Clear mathematical tables while retaining compiled kernels.
    """
    seen = set()
    for name in KERNEL_MODULES:
        module = sys.modules.get(__package__ + "." + name)
        if module is None:
            continue
        for value in vars(module).values():
            if callable(getattr(value, "cache_clear", None)) and id(value) not in seen:
                seen.add(id(value))
                value.cache_clear()


def prepare_cache(progress=None):
    """为两种交互输入格式和支持的计费方式准备内核。

    Prepare kernels for both interaction formats and the supported cost schemes.
    """
    begin = time.perf_counter()
    if progress:
        progress("load_backend")
    from .local import Core
    import numpy as np
    from .events import Events

    raw = [(0, 1), (1, 2), (0, 2), (2, 3), (3, 4), (0, 4), (4, 5), (1, 5)]
    graph = dict(numQubits=6, edges=[(0, 1), (1, 2), (2, 3), (3, 4), (4, 5)])
    packed = Events()
    for u, v in raw:
        packed.append(u, v)
    for name, events in (("list_signatures", raw), ("packed_signatures", packed)):
        if progress:
            progress(name)
        compute(6, events, graph)
    demands = [(0, 1), (0, 1), (1, 2), (2, 3), (3, 0), (0, 2), (1, 3)]
    for rules in ((4, True, False), (3, True, True)):
        if progress:
            progress("grid_fees" if rules[0] == 4 else "heavy_hex_fees")
        core = Core(demands, rules)
        for kind, weights in (
            ("ordinary", ()),
            ("endpoint", ()),
            ("charge", (1, 2, 1, 2)),
            ("charge", (0, 2, 1, 1)),
            ("charge", (0, 0, 1, 2)),
            ("charge", (0, 0, 0, 2)),
        ):
            core.solve(kind, weights)
    # 当哨兵值超出 32 位范围时会使用 64 位内核。
    # 在小样例上先触发这条路径的编译，无需分配大型数组。
    # Warm up the 64-bit fallback on a small input so it is ready for large sentinels without
    # allocating large arrays.
    from . import tables, propagation

    if progress:
        progress("wide_fallback")
    metric = tables.arrays((3, True, True), "ordinary")[2:]
    propagation.propagate_segments(
        np.array([[0, 1]], dtype=np.uint8), np.array([0], dtype=np.uint8), 1, *metric
    )
    status = kernel_cache_status()
    if progress:
        progress("clear_math_tables")
    clear_math_tables()
    return dict(
        prepare_seconds=time.perf_counter() - begin,
        kernel_cache=status,
        math_tables_cleared_after_prepare=True,
        per_circuit_result_cache=False,
    )


def initialize(progress=None):
    """显式初始化一次，同一进程后续调用可复用；传入回调可接收进度。

    Initialize once per process. Pass a callback to receive progress updates.
    """
    from .status import initialize as prepare

    return prepare(progress)


def compute(n, events, coupling, variant="full", progress=None):
    start = time.perf_counter()
    first = __package__ + ".algorithm" not in sys.modules
    from .algorithm import compute as evaluate

    loaded = time.perf_counter()
    result = evaluate(n, events, coupling, variant, progress)
    finish = time.perf_counter()
    result["implementation"] = "SwapBound"
    result["timings"]["total_seconds"] = finish - loaded
    result["runtime"] = dict(
        first_backend_load=first,
        lazy_import_seconds=loaded - start,
        compute_including_jit_seconds=finish - loaded,
        request_seconds=finish - start,
        explicit_warmup=False,
    )
    return result
