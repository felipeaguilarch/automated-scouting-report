"""Write the mock dataset to Parquet, exactly as Projects 1-3 will write theirs.

    python scripts/make_mock_data.py            # -> datasets/mock/*.parquet
    python generate_report.py --source parquet --random 1

Proves the contract end to end: if reports work from these files, they'll
work from real P1/P2 output in the same shape.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from core.config import load_config  # noqa: E402
from core.log import setup_logging  # noqa: E402
from data.mock_source import MockSource, generate_actions  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=None, help="output dir (default: source.parquet_dir in settings)")
    p.add_argument("--no-actions", action="store_true", help="skip the large actions table")
    args = p.parse_args()
    setup_logging()

    cfg = load_config()
    out = Path(args.out) if args.out else cfg.source.parquet_dir
    out.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    src = MockSource(cfg)
    for name, df in src.all_tables().items():
        df.to_parquet(out / f"{name}.parquet", index=False)
        print(f"  {name:<15} {len(df):>9,} rows")

    if not args.no_actions:
        foot = src.players().set_index("player_id")["foot"]
        frames = [
            generate_actions(r.player_id, r.season, r.position_group, int(r.minutes),
                             None if pd.isna(foot[r.player_id]) else foot[r.player_id], src.seed)
            for r in src.player_seasons().itertuples()
        ]
        actions = pd.concat(frames, ignore_index=True)
        actions.to_parquet(out / "actions.parquet", index=False)
        print(f"  {'actions':<15} {len(actions):>9,} rows")

    print(f"Wrote {out} in {time.perf_counter() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
