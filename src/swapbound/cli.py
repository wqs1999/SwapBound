"""Read JSON requests and write JSON results. Initialization progress goes to stderr."""

import argparse
import json
from pathlib import Path
import sys
import time

from .api import compute, initialize


def main():
    # 统一用 UTF-8 读写 JSON 和进度消息，兼容默认使用 GBK 的 Windows 环境。
    # Use UTF-8 for JSON and progress messages even when the Windows console defaults to GBK.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--input", type=Path, help="JSON with n, events, coupling and optional variant"
    )
    group.add_argument(
        "--serve", action="store_true", help="one request and result per line; reuse initialization"
    )
    group.add_argument(
        "--prepare-cache", action="store_true", help="initialize without a target circuit"
    )
    args = parser.parse_args()

    def progress(event):
        print("[SwapBound] " + event["message"], file=sys.stderr, flush=True)

    setup = initialize(progress)
    if args.prepare_cache:
        print(json.dumps(setup), flush=True)
        return
    inputs = sys.stdin if args.serve else [args.input.read_text(encoding="utf-8-sig")]
    number = 0
    for line in inputs:
        if not line.strip():
            continue
        number += 1
        request = json.loads(line)
        tick = time.perf_counter()
        result = compute(
            request["n"],
            request["events"],
            request["coupling"],
            variant=request.get("variant", "full"),
        )
        result["api_timing"] = {
            "shared_initialization_seconds": setup["initialization_seconds"],
            "initialization_charged_seconds": (
                setup["initialization_seconds"] if number == 1 else 0.0
            ),
            "prepared_interactions_compute_seconds": time.perf_counter() - tick,
        }
        print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
