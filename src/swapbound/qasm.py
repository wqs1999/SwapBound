"""可选的 OpenQASM 2 前端，负责门分解和双比特邻接需求提取。

保留逻辑比特身份，拒绝含条件多比特操作的输入。此阶段的耗时不计入以交互序列为输入的下界计算。

Optional OpenQASM 2 frontend for gate decomposition and extraction of two-qubit adjacency
demands. Preserve logical identities and reject conditional multi-qubit operations. This
stage is timed outside the interaction-level bound calculation.
"""

from collections import Counter
from .events import Events


class UnsupportedCircuit(ValueError):
    pass


def require(value, message):
    if not value:
        raise ValueError(message)


def extract(text, progress=lambda **_: None):
    """按源电路的门序，分别展开每个门的定义。

    若经典条件分支含有多比特门，将所有分支的操作都视为必须执行会使下界失效，
    因而拒绝这类输入。只含单比特操作的反馈不产生双比特邻接需求，可以略过。

    Expand each gate definition in source order. Reject branches containing multi-qubit
    gates: treating all branches as mandatory could invalidate the bound. Single-qubit
    feedback creates no two-qubit demand and can be skipped.
    """
    from qiskit import qasm2

    circuit = qasm2.loads(text, custom_instructions=qasm2.LEGACY_CUSTOM_INSTRUCTIONS)
    events, counts, active = Events(), Counter(), set()
    cache = {}
    conditional_local = 0
    late_resets = 0
    used = set()
    measured = 0

    def has_pairwise(block):
        for item in block.data:
            op = item.operation
            if op.name == "barrier":
                continue
            if hasattr(op, "blocks"):
                if any(has_pairwise(b) for b in op.blocks):
                    return True
            elif op.num_qubits > 1:
                return True
        return False

    def pairs(op, depth=0):
        require(depth < 64, "recursive or excessive gate definition")
        if hasattr(op, "blocks"):
            if any(has_pairwise(b) for b in op.blocks):
                raise UnsupportedCircuit("conditional multi-qubit operation: " + op.name)
            return ()
        if op.name in ("barrier", "measure", "reset") or op.num_qubits <= 1:
            return ()
        if op.name == "cx":
            return ((0, 1),)
        key = id(op)
        if key in cache:
            return cache[key][1]
        definition = op.definition
        if definition is None:
            raise UnsupportedCircuit("no CX decomposition: " + op.name)
        result = []
        for item in definition.data:
            wires = [definition.find_bit(q).index for q in item.qubits]
            for u, v in pairs(item.operation, depth + 1):
                result.append((wires[u], wires[v]))
        result = tuple(result)
        cache[key] = (op, result)  # 保留门对象的引用，防止其对象标识被后续对象复用。
        # Keep the gate object alive so another object cannot reuse its identity.
        return result

    for index, item in enumerate(circuit.data):
        op = item.operation
        wires = [circuit.find_bit(q).index for q in item.qubits]
        counts[op.name] += 1
        if hasattr(op, "blocks"):
            if any(has_pairwise(b) for b in op.blocks):
                raise UnsupportedCircuit("conditional multi-qubit operation: " + op.name)
            conditional_local += 1
            continue
        if op.name == "reset":
            late_resets += sum(q in used for q in wires)
        elif op.name == "measure":
            measured += len(wires)
        elif op.name != "barrier":
            used.update(wires)
        for u, v in pairs(op):
            a, b = wires[u], wires[v]
            require(a != b, "self-operand CX after decomposition")
            events.append(a, b)
            active.update((a, b))
        if index % 10000 == 0:
            progress(source_instructions=index, two_qubit_events=len(events))
    return (
        circuit.num_qubits,
        events,
        {
            "raw_operation_counts": dict(counts),
            "logical_qubits": circuit.num_qubits,
            "two_qubit_events": len(events),
            "active_two_qubit_wires": len(active),
            "events_uint32le_sha256": events.sha256(),
            "local_only_conditional_operations": conditional_local,
            "late_resets": late_resets,
            "measurements": measured,
            "qiskit_version": __import__("qiskit").__version__,
            "decomposition": "each source instruction recursively expands its standard/custom definition to CX; no optimization/routing",
            "reset_measurement_policy": "persistent logical identities, no lifetime reuse/free remapping",
            "control_policy": "local-only feedback adjacency relaxation; conditional multi-qubit inputs unsupported",
            "zero_CX_policy": "valid zero-demand input, not excluded",
        },
    )
