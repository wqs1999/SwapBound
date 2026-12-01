"""计算整体结构、依赖链窗口和局部分组的 SWAP 下界，并汇总结果。

Compute and combine the structural, dependency-window and local-group SWAP lower bounds.
"""

import time
from . import windows, structural, selection as scans, projection, pooling
from .api import VARIANTS
from .hardware import hardware_profile
from .local import Session


def prepare_path(n, prepared, patterns, rules):
    start = time.perf_counter()
    groups = projection.project(n, prepared, patterns)
    projected = time.perf_counter()
    session = Session(rules)
    for pattern, row in zip(patterns, groups["cores"]):
        session.core(pattern, row["demands"], row["pairs"], row["union"])
    ready = time.perf_counter()
    return (
        groups,
        session,
        {
            "projection_output_seconds": projected - start,
            "local_input_preparation_seconds": ready - projected,
            "projection_to_ready_seconds": ready - start,
        },
    )


def compute(n, events, coupling, variant="full", progress=None):
    if variant not in VARIANTS:
        raise ValueError("unknown six-configuration recipe")
    begin = time.perf_counter()
    times = {}

    def phase(name):
        if progress:
            progress(name)
        return time.perf_counter()

    tick = phase("hardware")
    hardware = hardware_profile(coupling)
    rules = (hardware.degree, hardware.bipartite, hardware.common_capacity < 2)
    times["hardware_seconds"] = time.perf_counter() - tick
    tick = phase("window")
    path = None if variant == "no_windows" else windows.evaluate(n, events, hardware)
    w = path["lower_bound"] if path else 0
    times["window_seconds"] = time.perf_counter() - tick
    window_detail = {k: path[k] for k in ("timings", "work", "path_length")} if path else None
    del path
    tick = phase("global")
    global_detail = structural.evaluate(n, events, hardware)
    obstruction = global_detail["obstruction"]
    g = int(obstruction is not None) if variant != "no_global" else 0
    times["global_scan_seconds"] = time.perf_counter() - tick
    session = Session(rules)
    raw = []
    units = []
    disjoint_raw = []
    disjoint_units = []
    patterns = []
    weights = []
    disjoint_patterns = []
    diagnostic = None
    repair = None
    r = p = x = 0
    scan_stats = {}
    if variant != "no_local":
        tick = phase("input_validation_prepare")
        prepared = scans.prepare(n, events)
        times["input_validation_prepare_seconds"] = time.perf_counter() - tick
        tick = phase("disjoint_selection")
        seed = scans.choose_core(n, events, obstruction)
        chosen = scans.select(n, prepared, rules, [] if seed is None else [seed])
        disjoint_patterns = chosen["patterns"]
        times["disjoint_selection_seconds"] = time.perf_counter() - tick
        tick = phase("overlap_selection")
        overlap = scans.select(n, prepared, rules, disjoint_patterns, True)
        patterns, weights = overlap["patterns"], overlap["weights"]
        times["overlap_selection_seconds"] = time.perf_counter() - tick
        if patterns[: len(disjoint_patterns)] != disjoint_patterns:
            raise ValueError("disjoint seed prefix changed")
        phase("projection_to_ready")
        projection, session, preparation_times = prepare_path(n, prepared, patterns, rules)
        times.update(preparation_times)
        scan_stats = {
            "validation_passes": 1,
            "selector_passes": 2,
            "projection_passes": 1,
            "disjoint_work": chosen["work"],
            "overlap_work": overlap["work"],
            "projection_work": projection["work"],
        }
        tick = phase("disjoint_ordinary")
        for i, pattern in enumerate(disjoint_patterns):
            if progress:
                progress(f"disjoint_ordinary_core_{i}")
            core = projection["cores"][i]
            disjoint_raw.append(
                session.core(pattern, core["demands"], core["pairs"], core["union"]).solve(
                    "ordinary"
                )["lower"]
            )
        times["disjoint_ordinary_seconds"] = time.perf_counter() - tick
        tick = phase("disjoint_endpoint")
        if variant != "no_pooling":
            for pattern in disjoint_patterns:
                disjoint_units.append(session.cores[tuple(pattern)].solve("endpoint")["lower"])
            if any(a < b for a, b in zip(disjoint_units, disjoint_raw)):
                raise ValueError("endpoint retention failed")
        times["disjoint_endpoint_seconds"] = time.perf_counter() - tick
        tick = phase("overlap_ordinary")
        for i, core in enumerate(projection["cores"]):
            if progress:
                progress(f"overlap_ordinary_core_{i}")
            raw.append(
                session.core(patterns[i], core["demands"], core["pairs"], core["union"]).solve(
                    "ordinary"
                )["lower"]
            )
        times["overlap_ordinary_seconds"] = time.perf_counter() - tick
        tick = phase("overlap_weighted")
        if variant != "no_pooling":
            for i, (pattern, profile) in enumerate(zip(patterns, weights)):
                if progress:
                    progress(f"overlap_weighted_core_{i}")
                units.append(session.value(pattern, profile))
        times["overlap_weighted_seconds"] = time.perf_counter() - tick
        r = max(disjoint_raw + raw, default=0)
        if variant != "no_pooling":
            disjoint = pooling.disjoint_pool(disjoint_raw, disjoint_units)
            overlap_pool = pooling.overlap_pool(raw, units)
            p = max(
                disjoint["touch_pool"], disjoint["endpoint_pool"], overlap_pool["weighted_pool"]
            )
        retained = max(g, w, r, p)
        tick = phase("weight_reallocation")
        if variant not in ("no_pooling", "no_reallocation"):
            endpoint_units = [
                session.cores[tuple(pattern)].solve("endpoint")["lower"] for pattern in patterns
            ]
            if any(old > 2 * value for old, value in zip(units, endpoint_units)):
                raise ValueError("local domination failed")
            optimistic = (sum(endpoint_units) + 1) // 2
            diagnostic = {
                "endpoint_units": endpoint_units,
                "current_weighted_units": units[:],
                "optimistic_pool_ceiling": optimistic,
                "headroom": max(retained, optimistic) - retained,
                "allocation_only_blocked": optimistic <= retained,
            }
            if not diagnostic["allocation_only_blocked"]:
                repair = pooling.exchange(patterns, units, session)
                x = repair["pool"]
        times["weight_reallocation_seconds"] = time.perf_counter() - tick
    components = {"G": g, "W": w, "R": r, "P": p, "X": x}
    times["total_seconds"] = time.perf_counter() - begin
    return {
        "method": "SwapBound",
        "variant": variant,
        "n": n,
        "m": len(events),
        "lower_bound": max(components.values()),
        "components": components,
        "disjoint_patterns": disjoint_patterns,
        "patterns": patterns,
        "weights": weights,
        "raw_values": raw,
        "unit_values": units,
        "disjoint_raw_values": disjoint_raw,
        "disjoint_unit_values": disjoint_units,
        "reallocation_skipped": repair is None,
        "reallocation_diagnostic": diagnostic,
        "reallocation_exchange": repair,
        "timings": times,
        "implementation_stats": session.stats(),
        "scan_stats": scan_stats,
        "parallel": False,
        "solver_calls": 0,
        "global_detail": global_detail,
        "window_detail": window_detail,
    }
