"""报告计算内核一次性初始化的进度。

Report progress during one-time kernel initialization.
"""

from contextlib import contextmanager
from pathlib import Path
import sys
import threading
import time

_initialized = None


class PhaseProgress:
    def __init__(self, callback, label, interval=2.0):
        self.callback = callback
        self.label = label
        self.interval = interval
        self.started = time.perf_counter()
        self.phase = label
        self.stop = threading.Event()
        self.lock = threading.RLock()
        self.thread = None

    def emit(self, phase, message, **fields):
        with self.lock:
            self.phase = phase
            if self.callback:
                self.callback(
                    dict(
                        phase=phase,
                        message=message,
                        elapsed_seconds=time.perf_counter() - self.started,
                        **fields,
                    )
                )

    def current(self, phase):
        with self.lock:
            self.phase = phase

    def __enter__(self):
        if self.callback:

            def heartbeat():
                while not self.stop.wait(self.interval):
                    with self.lock:
                        phase = self.phase
                        elapsed = time.perf_counter() - self.started
                        self.emit(
                            phase,
                            f"{self.label} still running ({elapsed:.1f} s elapsed). Current phase: {phase}",
                            heartbeat=True,
                        )

            self.thread = threading.Thread(
                target=heartbeat, daemon=True, name="swapbound-status-heartbeat"
            )
            self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        if self.thread:
            self.thread.join()


@contextmanager
def compilation_monitor(status):
    # 订阅 Numba 的编译事件，只在实际编译时触发。磁盘上存在缓存文件本身不能证明命中。
    # 计时监听器会处理嵌套编译事件，避免同一段时间被重复累计。
    # Listen for actual Numba compilation events. Cache files alone do not establish a hit. The
    # timer handles nested compilations without double counting.
    from numba.core import event as events

    owner = threading.get_ident()

    class Compilation(events.TimingListener):
        def __init__(self):
            super().__init__()
            self.count = 0
            self.kernel_count = 0
            self.helper_count = 0
            self.functions = []

        def on_start(self, event):
            if threading.get_ident() != owner:
                return
            super().on_start(event)
            self.count += 1
            function = event.data["dispatcher"].py_func
            name = function.__module__ + "." + function.__name__
            self.functions.append(name)
            if name.startswith("numba."):
                self.helper_count += 1
                if self.helper_count == 1:
                    status.emit("runtime_preparation", "Preparing Numba runtime helpers...")
                else:
                    status.current("preparing Numba runtime helpers")
            else:
                self.kernel_count += 1
                status.emit("compiling", "Kernel cache miss. Compiling " + name, function=name)

        def on_end(self, event):
            if threading.get_ident() != owner:
                return
            super().on_end(event)
            # Numba 可能在内部重试类型推断或字面量参数处理，当前版本的 is_failed 标志语义也相反。
            # 因此以外层初始化或计算是否抛出异常来判断请求是否失败。
            # Numba can retry type inference or literal handling internally, and this version
            # reverses the is_failed flag. Report failure when the outer initialization or
            # computation raises.
            if not self._depth:
                status.current("compilation finished, resuming " + status.label.lower())

    listener = Compilation()
    with events.install_listener("numba:compile", listener):
        yield listener


def cache_candidates(runtime):
    """仅根据文件信息提示可能存在的缓存，不反序列化索引；兼容性由实际加载确认。

    Inspect files for candidate cache entries without deserializing indexes. Actual loading
    determines compatibility.
    """
    indexes = set()
    for name in runtime.kernel_cache_status():
        module, attr = name.rsplit(".", 1)
        dispatcher = getattr(sys.modules[module], attr)
        cache = getattr(dispatcher, "_cache", None)
        cache_file = getattr(cache, "_cache_file", None)
        path = getattr(cache_file, "_index_path", None)
        if path and Path(path).is_file():
            indexes.add(str(Path(path)))
    return dict(
        index_files=len(indexes),
        directories=sorted({str(Path(p).parent) for p in indexes}),
        compatibility_verified=False,
    )


_PREPARE_PHASES = {
    "load_backend": "Loading the backend and its dependencies",
    "list_signatures": "Preparing kernels for list inputs",
    "packed_signatures": "Preparing kernels for packed inputs",
    "grid_fees": "Preparing local cost kernels for the grid",
    "heavy_hex_fees": "Preparing local cost kernels for the heavy-hex lattice",
    "wide_fallback": "Preparing the 64-bit fallback kernel",
    "clear_math_tables": "Clearing cost tables used during warmup",
}


def initialize(progress=None):
    """每个常驻进程只需显式初始化一次，初始化单独计时。

    Initialize each resident process once and measure initialization separately.
    """
    global _initialized
    if _initialized is not None:
        if progress:
            progress(
                dict(
                    phase="initialization_reused",
                    message="Reusing initialization from this process.",
                    elapsed_seconds=0.0,
                )
            )
        return dict(_initialized, reused=True, call_seconds=0.0)
    begin = time.perf_counter()
    status = PhaseProgress(progress, "Initialization")
    try:
        with status:
            status.emit("cache_check", "Checking the compilation cache and loading Numba...")
            with compilation_monitor(status) as compilation:
                from . import runtime, algorithm

                candidates = cache_candidates(runtime)
                before = runtime.kernel_cache_status()
                if candidates["index_files"]:
                    status.emit(
                        "cache_candidates",
                        f'Kernel cache indexes found: {candidates["index_files"]}. Checking compatibility during initialization...',
                    )
                else:
                    status.emit(
                        "cache_candidates", "No kernel cache index found. Initial compilation may take a while...",
                    )

                def phase(name):
                    status.emit(name, _PREPARE_PHASES[name] + "...")

                prepared = runtime.prepare_cache(progress=phase)
                after = runtime.kernel_cache_status()
            hits = sum(x["disk_hits"] for x in after.values()) - sum(
                x["disk_hits"] for x in before.values()
            )
            misses = sum(x["compile_misses"] for x in after.values()) - sum(
                x["compile_misses"] for x in before.values()
            )
            if compilation.kernel_count:
                outcome = "compiled"
                status.emit(
                    "cache_result",
                    f"Kernel signatures compiled: {compilation.kernel_count}. Compiled code is cached for reuse.",
                )
            elif hits:
                outcome = "loaded_cache"
                status.emit("cache_result", "Loaded kernels from the compilation cache.")
            else:
                outcome = "already_loaded"
                status.emit("cache_result", "The required kernels are already loaded in this process.")
        elapsed = time.perf_counter() - begin
        _initialized = dict(
            prepared,
            initialization_seconds=elapsed,
            reused=False,
            cache_outcome=outcome,
            cache_candidates=candidates,
            disk_cache_hits=hits,
            compile_misses=misses,
            compilation_events=compilation.count,
            kernel_compilation_events=compilation.kernel_count,
            runtime_helper_compilation_events=compilation.helper_count,
            compilation_seconds=compilation.duration if compilation.done else 0.0,
            scope="backend import + fixed initialization controls + cached code loading or compilation; no target circuit/input or OS process startup",
        )
        status.emit(
            "initialization_complete", f"Initialization complete in {elapsed:.3f} s. Ready to process circuits."
        )
        return dict(_initialized, call_seconds=elapsed)
    except BaseException as error:
        status.emit("initialization_failed", "Initialization failed: " + str(error))
        raise
