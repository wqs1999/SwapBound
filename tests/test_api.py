import json
from pathlib import Path
import subprocess
import sys
import unittest

import swapbound

ROOT = Path(__file__).resolve().parents[1]


def semantic(result):
    keys = (
        "lower_bound",
        "components",
        "disjoint_patterns",
        "patterns",
        "weights",
        "raw_values",
        "unit_values",
        "disjoint_raw_values",
        "disjoint_unit_values",
        "reallocation_skipped",
    )
    out = {k: result[k] for k in keys}
    repair = result["reallocation_exchange"]
    out["reallocation_exchange"] = (
        None
        if repair is None
        else {
            k: repair[k]
            for k in (
                "weights",
                "weighted_units",
                "unit_sum",
                "pool",
                "initial_unit_sum",
                "accepted_moves",
            )
        }
    )
    gate = result["reallocation_diagnostic"]
    out["reallocation_diagnostic"] = (
        None
        if gate is None
        else {
            k: gate[k]
            for k in (
                "endpoint_units",
                "current_weighted_units",
                "optimistic_pool_ceiling",
                "headroom",
                "allocation_only_blocked",
            )
        }
    )
    return json.loads(json.dumps(out))


class PublicAPI(unittest.TestCase):
    def test_certificates_and_six_variants(self):
        fixture = json.loads((ROOT / "tests/regression_fixtures.json").read_text(encoding="utf-8"))
        for row in fixture["cases"]:
            with self.subTest(case=row["name"], variant=row["variant"]):
                result = swapbound.compute(
                    row["n"], row["events"], row["coupling"], variant=row["variant"]
                )
                self.assertEqual(semantic(result), row["expected"])

    def test_bound_only_and_independent_calls(self):
        graph = dict(numQubits=4, edges=[[0, 1], [1, 2], [2, 3]])
        self.assertEqual(swapbound.lower_bound(4, [(0, 1), (1, 2)], graph), 0)
        self.assertGreater(swapbound.lower_bound(4, [(0, 1), (1, 2), (0, 2)], graph), 0)
        self.assertEqual(swapbound.lower_bound(4, [(0, 1), (1, 2)], graph), 0)

    def test_projection_roundtrip(self):
        import tempfile
        from swapbound.events import Events

        events = Events()
        for a, b in [(0, 1), (2, 1), (0, 2)]:
            events.append(a, b)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events.gz"
            events.save(path)
            self.assertEqual(list(swapbound.load_projection(path)), list(events))

    def test_invalid_inputs(self):
        graph = dict(numQubits=4, edges=[[0, 1], [1, 2], [2, 3]])
        for events in [[(0, 0)], [(0, 4)], [(True, 1)]]:
            with self.subTest(events=events), self.assertRaises(ValueError):
                swapbound.compute(4, events, graph)
        with self.assertRaises(ValueError):
            swapbound.compute(5, [], graph)
        with self.assertRaises(ValueError):
            swapbound.compute(4, [], graph, variant="unknown")

    def test_initialize_once(self):
        first = swapbound.initialize()
        again = swapbound.initialize()
        self.assertTrue(again["reused"])
        self.assertEqual(again["call_seconds"], 0.0)
        self.assertEqual(first["initialization_seconds"], again["initialization_seconds"])

    def test_import_is_lightweight(self):
        code = 'import swapbound,sys;assert "numpy" not in sys.modules;assert "numba" not in sys.modules'
        subprocess.run([sys.executable, "-B", "-c", code], check=True, capture_output=True)

    def test_cli_resident_stdio_and_one_initialization_charge(self):
        request = json.loads((ROOT / "examples/request.json").read_text(encoding="utf-8"))
        result = subprocess.run(
            [sys.executable, "-B", "-m", "swapbound", "--serve"],
            input=json.dumps(request) + "\n" + json.dumps(request) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=180,
            check=True,
        )
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), 2)
        self.assertEqual(semantic(rows[0]), semantic(rows[1]))
        self.assertGreater(rows[0]["api_timing"]["initialization_charged_seconds"], 0)
        self.assertEqual(rows[1]["api_timing"]["initialization_charged_seconds"], 0)
        self.assertIn("[SwapBound]", result.stderr)


if __name__ == "__main__":
    unittest.main()
