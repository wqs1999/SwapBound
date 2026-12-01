"""计算四线组的局部动态规划费用，并在同一电路内复用相同需求的结果。

Compute local DP costs for four-wire groups and reuse identical demands within a circuit.
"""

import numpy as np
from . import tables, state_graph as capped, state_costs as costs
from .selection import compile_demands
from .propagation import (
    can_narrow,
    compile_segments,
    propagate_segments,
    propagate32,
    propagate_gate_identity,
)


class Core:
    def __init__(self, demands, rules, pairs=None, union=None):
        self.rules = capped.rules_tuple(rules)
        if pairs is None:
            # 先校验端点再转换为单字节整数，防止越界值按模 256 回绕。
            # Validate endpoints before narrowing to one byte to prevent values from wrapping
            # modulo 256.
            valid = np.ascontiguousarray(demands, dtype=np.int64).reshape(-1, 2)
            pairs, union = compile_demands(valid)
            self.events = valid.astype(np.uint8)
        else:
            self.events = np.ascontiguousarray(demands, dtype=np.uint8)
        self.pairs = np.ascontiguousarray(pairs, dtype=np.uint8)
        self.union = int(union)
        self._rows = None
        self.zero_union = capped.admissible(capped.graph(4, self.union), self.rules)
        self.cache = {}
        self.dp_calls = 0
        self.cache_hits = 0
        self.repeat_updates_reused = 0
        self.segment_events, self.segment_pairs = compile_segments(self.events, self.pairs)
        self.quotient_requests = self.quotient_native_calls = self.zero_class_returns = 0
        self.original_states_sum = self.quotient_states_sum = self.quotient_operations = 0
        self.narrow_calls = self.wide_fallback_calls = self.segment_events_visited = 0
        self.identity_events = self.identity_operations_avoided = self.segment_events_skipped = 0

    @property
    def rows(self):
        if self._rows is None:
            self._rows = capped.compile_dag([(int(u), int(v)) for u, v in self.events])[0]
        return self._rows

    def _propagate(self, kind, weights, size, metric, eligible, counts):
        args = self.segment_events, self.segment_pairs, len(self.events)
        visits = len(self.segment_pairs)
        if not can_narrow(len(self.events), size):
            self.wide_fallback_calls += 1
            self.segment_events_visited += visits
            return propagate_segments(*args, metric, eligible, counts)
        descriptor = tables.quotient_tables(self.rules, kind, weights)
        if descriptor is None:
            _, _, packed, indexes, numbers = tables.fallback32(self.rules, kind, weights)
            self.narrow_calls += 1
            self.segment_events_visited += visits
            return propagate32(*args, packed, indexes, numbers)
        _, _, packed, indexes, numbers, mapping, size = descriptor
        self.quotient_requests += 1
        self.original_states_sum += size
        self.quotient_states_sum += len(packed)
        if len(packed) == 1 and np.all(numbers > 0):
            # 所有门都能在同一个零费用等价类中找到可执行状态。
            # Every gate has an executable state in the same zero-cost class.
            self.zero_class_returns += 1
            self.segment_events_skipped += visits
            return np.zeros(size, dtype=np.int64), None, 0
        final, history, ops, identities, avoided = propagate_gate_identity(
            *args, packed, indexes, numbers, mapping, size
        )
        self.identity_events += identities
        self.identity_operations_avoided += avoided
        self.quotient_native_calls += 1
        self.quotient_operations += ops
        self.segment_events_visited += visits
        return final, history, ops

    def solve(self, kind, weights=()):
        if kind not in ("ordinary", "endpoint", "charge"):
            raise ValueError("invalid charge system")
        weights = costs.validate_weights(weights) if kind == "charge" else ()
        key = (kind, weights)
        if key in self.cache:
            self.cache_hits += 1
            return self.cache[key]
        if self.zero_union or (kind == "charge" and not any(weights)):
            result = {
                "lower": 0,
                "envelope": 0,
                "frontier": [],
                "masks": [],
                "history": None,
                "cap": None,
            }
        elif kind == "charge" and min(weights) == max(weights):
            source = self.solve("endpoint")
            scale = weights[0]
            result = {
                "lower": scale * source["lower"],
                "envelope": scale * source["envelope"],
                "frontier": [scale * v if v is not None else None for v in source["frontier"]],
                "masks": source["masks"],
                "history": None if source["history"] is None else source["history"] * scale,
                "cap": source["cap"],
            }
        else:
            masks, edges, metric, eligible, counts = tables.arrays(self.rules, kind, weights)
            if len(self.events) > np.iinfo(np.int64).max // (8 * (len(masks) + 1)) - 1:
                raise OverflowError("integer potential safety limit")
            final, history, operations = self._propagate(
                kind, weights, len(masks), metric, eligible, counts
            )
            repeats = len(self.events) - len(self.segment_pairs)
            self.dp_calls += 1
            self.repeat_updates_reused += repeats
            value = int(final.min())
            cap = None
            lower = value
            if kind == "ordinary" and value < 2:
                cap = capped.compute([(int(u), int(v)) for u, v in self.events], self.rules)
                lower = max(value, cap["lower_bound"])
            elif kind != "ordinary" and (kind == "endpoint" or min(weights) > 0) and value < 2:
                cap = costs.unit_cap(self.rows, masks, edges)
                lower = max(value, cap["lower_bound_units"])
            # 补充检查最多把下界提高到 2。存在零权重时，不能据此推出正费用。
            # The extra check can raise the bound to at most two. A zero weight prevents
            # inferring a positive fee from it.
            inf = 8 * (len(self.events) + 1) * (len(masks) + 1)
            result = {
                "lower": lower,
                "envelope": value,
                "frontier": [int(v) if v < inf else None for v in final],
                "masks": list(masks),
                "history": None,
                "cap": cap,
                "operations": operations,
            }
        self.cache[key] = result
        return result


class Session:
    def __init__(self, rules):
        self.rules = rules
        self.cores = {}
        self.sequences = {}
        self.intern_hits = 0
        self.profile_slots = {}
        self.slot_hits = 0
        self.active_bounds = None
        self.pruned_trials = self.skipped_fee_queries = 0

    def core(self, pattern, demands, pairs=None, union=None):
        key = tuple(pattern)
        if key in self.cores:
            if len(self.cores[key].events) != len(demands):
                raise ValueError("reused projection length mismatch")
            return self.cores[key]
        if pairs is None:
            pairs, union = compile_demands(
                np.ascontiguousarray(demands, dtype=np.int64).reshape(-1, 2)
            )
        pair_bytes = np.ascontiguousarray(pairs, dtype=np.uint8).tobytes()
        # 哈希命中后仍按完整字节序列比较。只有局部编号和门序完全相同才复用该组；
        # 费用还须按四个端点的权重分别缓存。
        # Compare all bytes after a hash lookup. Reuse requires identical local labels and gate
        # order; cache fees by all four endpoint weights.
        if pair_bytes in self.sequences:
            core = self.sequences[pair_bytes]
            self.intern_hits += 1
        else:
            core = Core(demands, self.rules, pairs=pairs, union=union)
            self.sequences[pair_bytes] = core
        self.cores[key] = core
        return core

    def value(self, pattern, profile):
        # 四个权重各取 0、1 或 2，因此每个组合都有唯一的三进制索引。
        # Four weights in {0, 1, 2} give each profile a unique base-three index.
        w = costs.validate_weights(tuple(profile))
        core = self.cores[tuple(pattern)]
        slot = w[0] + 3 * w[1] + 9 * w[2] + 27 * w[3]
        values = self.profile_slots.get(core)
        if values is None:
            values = [None] * 81
            self.profile_slots[core] = values
        value = values[slot]
        if value is None:
            value = core.solve("charge", w)["lower"]
            values[slot] = value
        else:
            self.slot_hits += 1
            core.cache_hits += 1
        if self.active_bounds is not None:
            self.active_bounds.learn(core, w, value)
        return value

    def stats(self):
        unique = list(self.sequences.values())
        result = {
            "compiled_cores": len(unique),
            "selected_core_count": len(self.cores),
            "equivalent_core_reuses": self.intern_hits,
            "dp_calls": sum(c.dp_calls for c in unique),
            "fee_cache_hits": sum(c.cache_hits for c in unique),
            "cached_fees": sum(len(c.cache) for c in unique),
            "explicit_cap_DAGs": sum(c._rows is not None for c in unique),
            "repeat_updates_reused": sum(c.repeat_updates_reused for c in unique),
        }
        result["profile_slot_hits"] = self.slot_hits
        result["segment_events_visited"] = sum(
            c.segment_events_visited for c in self.sequences.values()
        )
        result["original_unique_events"] = sum(len(c.events) for c in self.sequences.values())
        result["unique_segment_events"] = sum(len(c.segment_pairs) for c in self.sequences.values())
        result.update(
            narrow_dp_calls=sum(c.narrow_calls for c in self.sequences.values()),
            wide_fallback_calls=sum(c.wide_fallback_calls for c in self.sequences.values()),
        )
        cores = list(self.sequences.values())
        result.update(
            quotient_requests=sum(c.quotient_requests for c in cores),
            quotient_native_calls=sum(c.quotient_native_calls for c in cores),
            quotient_zero_returns=sum(c.zero_class_returns for c in cores),
            quotient_original_states_sum=sum(c.original_states_sum for c in cores),
            quotient_states_sum=sum(c.quotient_states_sum for c in cores),
            segment_events_skipped_by_quotient=sum(c.segment_events_skipped for c in cores),
            quotient_minplus_operations=sum(c.quotient_operations for c in cores),
            actual_native_calls=sum(
                c.narrow_calls + c.quotient_native_calls + c.wide_fallback_calls for c in cores
            ),
        )
        # 所有状态处于同一零费用等价类时可直接返回，无需调用传播内核。
        # When all states belong to one zero-cost class, return without calling the propagation
        # kernel.
        removed = sum(c.identity_operations_avoided for c in self.sequences.values())
        result.update(
            quotient_identity_events=sum(c.identity_events for c in self.sequences.values()),
            quotient_identity_operations_avoided=removed,
            actual_quotient_minplus_operations=result["quotient_minplus_operations"] - removed,
        )
        result.update(
            pruned_trials=self.pruned_trials,
            skipped_fee_queries=self.skipped_fee_queries,
            dominance_upper_updates=0 if self.active_bounds is None else self.active_bounds.updates,
        )
        return result
