"""Compute SWAP lower bounds on benchmark circuits."""

import argparse
import gzip
import json
from pathlib import Path
import time

import swapbound


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def catalog(dataset, set_name):
    collections = {
        "real34": ("real",),
        "wide15": ("wide",),
        "qasmbench_large114": ("large",),
        "large_wide129": ("large", "wide"),
        "all163": ("real", "wide", "large"),
    }
    if set_name not in collections:
        raise ValueError("unknown experiment set")
    circuits, topologies, instances = {}, {}, []
    for collection in collections[set_name]:
        for path in sorted((dataset / "circuits" / collection).glob("*/info.json")):
            info = read(path)
            cid = collection + "/" + info["name"]
            circuits[cid] = {
                "n": info["num_qubits"],
                "m_cx": info["cx_gates"],
                "source_qasm": path.parent / info["qasm"],
                "sort_endpoints": info.get("sort_interaction_endpoints", False),
            }
            for family, spec in info["topologies"].items():
                # 宽电路实验只取有最优值标签的 15 个实例。其余三组的最优值未知。
                # Use the 15 wide instances with known optima. The other three instance optima
                # are unknown.
                if collection == "wide" and "optimal_swaps" not in spec:
                    continue
                tid = Path(spec["topology"]).stem
                topologies[tid] = {"file": "topologies/" + spec["topology"]}
                instances.append({"id": cid + "__" + tid, "circuit_id": cid, "topology_id": tid})
    return circuits, topologies, instances


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset", type=Path, default=Path(__file__).resolve().parents[1] / "benchmarks",
        help="dataset directory (default: the repository's benchmarks/ directory)",
    )
    parser.add_argument(
        "--set",
        default="real34",
        help="real34, wide15, qasmbench_large114, large_wide129 or all163",
    )
    parser.add_argument(
        "--instance", action="append", help="optionally select exact instance IDs within the set"
    )
    parser.add_argument("--variants", choices=("full", "all"), default="full")
    parser.add_argument(
        "--output", type=Path, required=True, help="new JSON-lines file; never overwrite"
    )
    args = parser.parse_args(argv)
    dataset = args.dataset.resolve()
    try:
        circuits, topologies, instances = catalog(dataset, args.set)
    except ValueError as error:
        parser.error(str(error))
    allowed = {r["id"] for r in instances}
    if args.instance:
        if not set(args.instance) <= allowed:
            parser.error("instance is not in the selected experiment set")
        allowed = set(args.instance)
    instances = [r for r in instances if r["id"] in allowed]
    variants = swapbound.VARIANTS if args.variants == "all" else ("full",)

    def progress(event):
        print("[SwapBound] " + event["message"], flush=True)

    # 先创建输出文件，避免重跑时覆盖上次中途退出前已写入的结果。
    # Create the output file exclusively to preserve any partial results from earlier runs.
    with args.output.open("x", encoding="utf-8") as stream:
        initialization = swapbound.initialize(progress)
        stream.write(json.dumps({"type": "initialization", "detail": initialization}) + "\n")
        stream.flush()
        last_circuit = None
        for number, instance in enumerate(instances, 1):
            circuit = circuits[instance["circuit_id"]]
            graph = read(dataset / topologies[instance["topology_id"]]["file"])
            if last_circuit != instance["circuit_id"]:
                tick = time.perf_counter()
                path = circuit["source_qasm"]
                if path.suffix == ".gz":
                    with gzip.open(path, "rt", encoding="utf-8") as source:
                        text = source.read()
                else:
                    text = path.read_text(encoding="utf-8")
                read_seconds = time.perf_counter() - tick
                tick = time.perf_counter()
                from swapbound.qasm import extract

                n, events, _ = extract(text)
                if n != circuit["n"] or len(events) != circuit["m_cx"]:
                    raise ValueError("QASM dimensions differ from the circuit description")
                if circuit["sort_endpoints"]:
                    flat = events.flat
                    for i in range(0, len(flat), 2):
                        if flat[i] > flat[i + 1]:
                            flat[i], flat[i + 1] = flat[i + 1], flat[i]
                stream.write(
                    json.dumps(
                        {
                            "type": "input_preparation",
                            "circuit_id": instance["circuit_id"],
                            "source_read_decode_seconds": read_seconds,
                            "qasm_to_interactions_seconds": time.perf_counter() - tick,
                            "scope": "mixed parsing/decomposition/frontend stage, including any first parser import; separate from event-level compute; not a separated full-method timing",
                        }
                    )
                    + "\n"
                )
                stream.flush()
                last_circuit = instance["circuit_id"]
            for variant in variants:
                begin = time.perf_counter()
                result = swapbound.compute(circuit["n"], events, graph, variant=variant)
                elapsed = time.perf_counter() - begin
                row = {
                    "type": "result",
                    "instance_id": instance["id"],
                    "variant": variant,
                    "n": circuit["n"],
                    "m_cx": circuit["m_cx"],
                    "lower_bound": result["lower_bound"],
                    "components": result["components"],
                    "compute_seconds": elapsed,
                    "timing_scope": "prepared ordered interactions -> usable bound; shared initialization and input preparation excluded; serial resident mathematical cache reuse",
                    "result": result,
                }
                stream.write(json.dumps(row, allow_nan=False) + "\n")
                stream.flush()
                print(
                    f'{number}/{len(instances)} {instance["id"]} {variant}: {result["lower_bound"]}',
                    flush=True,
                )


if __name__ == "__main__":
    main()
