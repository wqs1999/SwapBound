"""合并局部费用下界，并在共享逻辑线的组之间重新分配端点权重。

Pool local lower bounds and reallocate endpoint weights among groups that share logical
wires.
"""

from itertools import product


def disjoint_pool(ordinary, units):
    if len(ordinary) != len(units) or any(type(v) is not int or v < 0 for v in ordinary + units):
        raise ValueError("invalid local charges")
    strongest = max(ordinary, default=0)
    touch = (sum(ordinary) + 1) // 2
    # 最低总费用除以每次 SWAP 的最大支付能力二，再向上取整。
    # Round up the minimum total cost divided by two, the maximum charge per SWAP in this
    # accounting.
    partition = (sum(units) + 1) // 2
    return {
        "strongest_local": strongest,
        "ordinary_sum": sum(ordinary),
        "touch_pool": touch,
        "endpoint_unit_sum": sum(units),
        "endpoint_pool": partition,
        "combined_bound": max(strongest, touch, partition),
    }


def overlap_pool(raw, units):
    if len(raw) != len(units) or any(type(v) is not int or v < 0 for v in raw + units):
        raise ValueError("invalid overlap charges")
    return {
        "max_ordinary_core": max(raw, default=0),
        "weighted_unit_sum": sum(units),
        "weighted_pool": (sum(units) + 3) // 4,
        "physical_SWAP_unit_budget": 4,
        "combined_bound": max(max(raw, default=0), (sum(units) + 3) // 4),
    }


PROFILES = tuple(product((0, 1, 2), repeat=4))


def slot(weights):
    return weights[0] + 3 * weights[1] + 9 * weights[2] + 27 * weights[3]


def leq(left, right):
    return all(a <= b for a, b in zip(left, right))


DOWNSETS = tuple(tuple(slot(v) for v in PROFILES if leq(v, w)) for w in sorted(PROFILES, key=slot))


class FeeBounds:
    def __init__(self, session):
        self.upper = {}
        self.seen = {}
        self.updates = 0
        for core in session.sequences.values():
            endpoint = core.solve("endpoint")["lower"]
            # 四个端点的权重均为 2 时，组费用恰为单位端点费用的两倍。
            # 任一候选组合的各端点权重都不超过 2，因此这个值可作该组费用的上界。
            # Giving all four endpoints weight two doubles the unit-endpoint fee. This bounds
            # the fee from above for every allowed weight profile.
            self.upper[core] = [2 * endpoint] * 81
            self.seen[core] = [False] * 81
            for (kind, w), result in core.cache.items():
                if kind == "charge":
                    self.learn(core, w, result["lower"])

    def learn(self, core, weights, value):
        index = slot(weights)
        if self.seen[core][index]:
            return
        self.seen[core][index] = True
        for smaller in DOWNSETS[index]:
            if value < self.upper[core][smaller]:
                self.upper[core][smaller] = value
                self.updates += 1

    def get(self, core, weights):
        return self.upper[core][slot(weights)]


def exchange(patterns, initial_units, session):
    """将每条逻辑线至多两个单位的权重分配给包含它的组。

    Distribute at most two units of weight per logical wire among the groups containing it.
    """
    owners = {}
    for i, p in enumerate(patterns):
        for local, q in enumerate(p):
            owners.setdefault(q, []).append((i, local))
    if any(len(v) > 2 for v in owners.values()):
        raise ValueError("overfull wire ownership")
    weights = [[2 // len(owners[q]) for q in p] for p in patterns]
    units = [session.value(p, w) for p, w in zip(patterns, weights)]
    if units != initial_units:
        raise ValueError("initial weighted certificate mismatch")
    bounds = FeeBounds(session)
    session.active_bounds = bounds
    total = sum(units)
    moves = []
    passes = 0
    for order in (range(len(patterns)), range(len(patterns) - 1, -1, -1)):
        passes += 1
        before_pass = total
        for i in order:
            shared = [q for q in patterns[i] if len(owners[q]) == 2]
            if not shared:
                continue
            affected = sorted({owner for q in shared for owner, _ in owners[q]})
            old_score = sum(units[j] for j in affected)
            best_score, best, best_units, chosen_splits = old_score, None, None, None
            for splits in product((0, 1, 2), repeat=len(shared)):
                trial = {j: weights[j][:] for j in affected}
                for q, share in zip(shared, splits):
                    for owner, local in owners[q]:
                        trial[owner][local] = share if owner == i else 2 - share
                ceiling = {
                    j: bounds.get(session.cores[tuple(patterns[j])], trial[j]) for j in affected
                }
                remaining = sum(ceiling.values())
                score = 0
                trial_units = {}
                blocked = False
                for position, j in enumerate(affected):
                    # 若已算出的费用加上剩余组的乐观上界仍无法超过当前最好值，就跳过后续费用计算。
                    # 平局时保留先遇到的分配，与按字典序选取首个最优方案一致。
                    # Skip the remaining evaluations if their optimistic bounds plus the known
                    # fees cannot improve the best total. Keep the first allocation on a tie to
                    # preserve lexicographic tie-breaking.
                    if score + remaining <= best_score:
                        session.pruned_trials += 1
                        session.skipped_fee_queries += len(affected) - position
                        blocked = True
                        break
                    value = session.value(patterns[j], trial[j])
                    if value > ceiling[j]:
                        raise ValueError("certified fee upper bound violated")
                    trial_units[j] = value
                    score += value
                    remaining -= ceiling[j]
                if not blocked and score > best_score:
                    best_score, best, best_units, chosen_splits = score, trial, trial_units, splits
            if best is not None:
                before = total
                total += best_score - old_score
                for j in affected:
                    weights[j], units[j] = best[j], best_units[j]
                moves.append(
                    {
                        "pass": passes,
                        "core": i,
                        "shared_wires": shared,
                        "core_shares": list(chosen_splits),
                        "total_before": before,
                        "total_after": total,
                    }
                )
        if total == before_pass:
            break
    if any(sum(weights[i][local] for i, local in group) != 2 for group in owners.values()):
        raise ValueError("wire budget changed")
    if [session.value(p, w) for p, w in zip(patterns, weights)] != units:
        raise ValueError("selected fee mismatch")
    return {
        "weights": weights,
        "weighted_units": units,
        "unit_sum": total,
        "pool": (total + 3) // 4,
        "initial_unit_sum": sum(initial_units),
        "accepted_moves": moves,
        "passes": passes,
    }
