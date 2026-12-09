"""One-line logging setup shared by the CLI and scripts."""

import logging
import sys


def setup_logging(verbose: bool = False) -> None:
    # Player names are full of accents; without this, Windows terminals that
    # aren't UTF-8 print "Ã˜degaard" or crash with UnicodeEncodeError.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(levelname)-7s %(name)s: %(message)s",
    )
    # Third-party libraries are noisy at INFO.
    for noisy in ("matplotlib", "PIL", "fontTools"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
