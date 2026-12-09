"""Render ONE chart for a fake profile and save it as a PNG — the fast loop for
building charts without generating whole reports.

    python scripts/preview_chart.py pizza --position CB
    python scripts/preview_chart.py bars --seed 3
    python scripts/preview_chart.py space --space
    python scripts/preview_chart.py all

Output: output/preview/<chart>_<position>.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import load_config  # noqa: E402
from core.fakes import fake_profile  # noqa: E402
from report.pipeline import CHARTS  # noqa: E402
from report.plotting import apply_style, save_png  # noqa: E402

CHART_FUNCS = dict(CHARTS)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("chart", choices=[*CHART_FUNCS, "all"])
    p.add_argument("--position", default="CM", help="CB FB DM CM AM CF")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--space", action="store_true", help="include Project 3 space data")
    p.add_argument("--withheld", action="store_true", help="simulate percentiles withheld (n < floor)")
    args = p.parse_args()

    cfg = load_config()
    apply_style()
    profile = fake_profile(cfg, args.position, seed=args.seed, with_space=args.space, withheld=args.withheld)
    out_dir = cfg.output_dir / "preview"

    names = list(CHART_FUNCS) if args.chart == "all" else [args.chart]
    status = 0
    for name in names:
        try:
            fig = CHART_FUNCS[name](profile, cfg)
        except NotImplementedError as e:
            print(f"  {name:<13} not built yet  ({e})")
            status = 1
            continue
        if fig is None:
            print(f"  {name:<13} returned None (no data for this profile — try --space?)")
            continue
        path = save_png(fig, out_dir / f"{name}_{args.position}.png")
        print(f"  {name:<13} {path}")
    return status


if __name__ == "__main__":
    sys.exit(main())
