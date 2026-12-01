"""Run the full method and five ablation variants on the selected dataset."""

import sys
from run_bounds import main

if __name__ == "__main__":
    if "--variants" in sys.argv:
        raise SystemExit("run_ablations fixes --variants all; use run_bounds for full only")
    main(sys.argv[1:] + ["--variants", "all"])
