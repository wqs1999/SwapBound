"""Public interface for computing certified SWAP lower bounds."""

from functools import lru_cache
import threading

VARIANTS = ("full", "no_global", "no_windows", "no_local", "no_pooling", "no_reallocation")
_LOCK = threading.RLock()


@lru_cache(maxsize=1)
def _runtime():
    from . import runtime

    return runtime


def initialize(progress=None):
    """Prepare the numerical kernels once per process and return initialization details.

    Call this optionally before processing a batch. Pass a callback as
    `progress` to receive event dictionaries with compilation and cache status.
    The first compilation can take several seconds. Later processes can reuse
    compatible code on disk and still pay their own loading and setup costs.
    Calls within one process are serialized. Circuit results are not cached.
    """
    with _LOCK:
        return _runtime().initialize(progress)


def compute(n, events, coupling, *, variant="full", progress=None):
    """Return the lower bound, component bounds, local costs and weight diagnostics.

    `n` is the number of logical qubits, indexed from 0 to n-1. Each qubit
    retains its identity throughout the circuit. Supply `events` as ordered
    pairs of logical operands after CX decomposition, preserving repeated
    gates and gate order on each wire. Supply the full bidirectional hardware
    graph as `coupling`, with keys `numQubits` and `edges`. Initial placement
    is free and the graph must have at least n vertices.

    Choose a configuration from VARIANTS. An optional `progress` callback
    receives stage names. Timing starts with the prepared interaction sequence.
    QASM parsing, gate decomposition and interaction extraction are timed separately.
    """
    if type(n) is not int or n < 0:
        raise ValueError("n must be a nonnegative integer")
    if type(coupling.get("numQubits")) is not int or coupling["numQubits"] < n:
        raise ValueError("insufficient or invalid physical register")
    if variant not in VARIANTS:
        raise ValueError("unknown variant: " + str(variant))
    with _LOCK:
        result = _runtime().compute(n, events, coupling, variant, progress)
    result["method"] = "SwapBound"
    return result


def lower_bound(n, events, coupling):
    """Return the certified integer lower bound on the number of routing SWAPs."""
    return compute(n, events, coupling)["lower_bound"]


def load_projection(path):
    """Read a gzip-compressed interaction sequence without loading Qiskit.

    Each endpoint is stored as a little-endian unsigned 32-bit integer.
    """
    with _LOCK:
        from .events import Events

        return Events.load(path)
