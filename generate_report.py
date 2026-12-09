"""Scouting report generator: player name in, PDF out.

Examples
  python generate_report.py "Lucas Silva"
  python generate_report.py --player-id mock_00042 --season 2023-24
  python generate_report.py --random 5 --png
  python generate_report.py --shortlist examples/shortlist_mock.csv

Sections whose code isn't written yet render as labelled placeholders, and the
run ends with a list of what's still to build.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from core.config import ConfigError, load_config
from core.log import setup_logging
from data.contracts import ContractError
from data.resolve import AmbiguousPlayerError, PlayerNotFoundError, Resolution
from data.sources import get_source
from report.batch import generate_shortlist
from report.pdf import PdfError
from report.pipeline import ReportResult, UsageError, generate_report, random_player_ids, resolve_player_id

EXAMPLES = """\
examples:
  python generate_report.py "Lucas Silva"
  python generate_report.py --player-id mock_00042 --season 2023-24
  python generate_report.py --random 5 --png
  python generate_report.py --shortlist examples/shortlist_mock.csv
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="generate_report.py",
        description="Generate tactical scouting report PDFs.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("player", nargs="?", help="player name (fuzzy, accent-insensitive)")
    who = p.add_mutually_exclusive_group()
    who.add_argument("--player-id", help="skip name lookup and use this id")
    who.add_argument("--random", type=int, metavar="N", help="N random regulars (handy for testing)")
    who.add_argument("--shortlist", metavar="CSV", help="batch: one merged PDF for a shortlist")
    p.add_argument("--season", help="season, e.g. 2024-25 (default from config/settings.yaml)")
    p.add_argument("--source", choices=["mock", "parquet"], help="override source.kind from settings")
    p.add_argument("--out", metavar="DIR", help="output directory (default from settings)")
    p.add_argument("--no-pdf", action="store_true", help="write HTML only (fast layout iteration)")
    p.add_argument("--png", action="store_true", help="also write a PNG of page 1")
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def _rel(path: Path | None) -> str:
    if path is None:
        return "–"
    try:
        return os.path.relpath(path)
    except ValueError:            # different drive on Windows
        return str(path)


def _print_candidates(res: Resolution, heading: str, min_score: float = 0) -> None:
    print(heading, file=sys.stderr)
    for c in (c for c in res.candidates if c.score >= min_score):
        extra = ", ".join(str(x) for x in (c.club, c.age) if x is not None)
        print(f"  {c.player_id:<14} {c.name}{f'  ({extra})' if extra else ''}  score {c.score:.0f}",
              file=sys.stderr)
    print("Re-run with --player-id <id>.", file=sys.stderr)


def _print_result(r: ReportResult) -> None:
    b = r.bio
    print(f"\n{b.name}  ·  {b.club}  ·  {b.season}")
    if r.pdf_path:
        print(f"  PDF   {_rel(r.pdf_path)}")
    print(f"  HTML  {_rel(r.html_path)}")
    if r.png_path:
        print(f"  PNG   {_rel(r.png_path)}")


def _print_pending(results: list[ReportResult]) -> None:
    todo = sorted({msg for r in results for msg in r.pending.values() if msg.startswith("TODO")})
    if todo:
        print("\nNot built yet (placeholders in the PDF):")
        for msg in todo:
            print(f"  - {msg}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(args.verbose)
    if not (args.player or args.player_id or args.random or args.shortlist):
        parser.error("give a player name, --player-id ID, --random N or --shortlist CSV")

    try:
        cfg = load_config()
        season = args.season or cfg.season
        out_dir = Path(args.out).resolve() if args.out else cfg.output_dir
        source = get_source(cfg, args.source)

        if args.shortlist:
            path = generate_shortlist(args.shortlist, source=source, cfg=cfg, season=season, out_dir=out_dir)
            print(f"Shortlist report: {_rel(path)}")
            return 0

        if args.player_id:
            ids = [args.player_id]
        elif args.random:
            ids = random_player_ids(source, season, args.random, cfg.peer_groups.min_minutes)
        else:
            ids = [resolve_player_id(args.player, source, season)]

        results = []
        for pid in ids:
            r = generate_report(source, cfg, player_id=pid, season=season, out_dir=out_dir,
                                pdf=not args.no_pdf, png=args.png)
            _print_result(r)
            results.append(r)
        _print_pending(results)
        return 0

    except AmbiguousPlayerError as e:
        _print_candidates(e.resolution, f"'{e.resolution.query}' matches several players:")
        return 2
    except PlayerNotFoundError as e:
        if any(c.score >= 60 for c in e.resolution.candidates):   # don't suggest noise
            _print_candidates(e.resolution, f"No player matching '{e.resolution.query}'. Did you mean:", 60)
        else:
            print(f"No player matching '{e.resolution.query}'.", file=sys.stderr)
        return 2
    except NotImplementedError as e:
        print(f"Not built yet: {e}", file=sys.stderr)
        return 1
    except (UsageError, ConfigError, ContractError, PdfError, LookupError, FileNotFoundError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
