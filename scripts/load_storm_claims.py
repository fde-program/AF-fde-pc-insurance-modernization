"""Make a separate desk database with the five made-up storm claims, for the reading-time check.

    uv run python -m scripts.load_storm_claims            # writes .local/storm-check.db
    LOSS_DESK_DB=.local/storm-check.db uv run uvicorn app.main:app --port 8811

It never writes to the desk's own database: the storm claims are not start-up data. Running it
again adds nothing new. If the start-up data changes, the desk reloads this file on start and
the storm claims go with it; run this again to put them back.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.config import PROJECT_ROOT, Settings
from app.modernization.storm_claims import add_storm_claims
from app.seed import seed_database

DEFAULT_PATH = PROJECT_ROOT / ".local" / "storm-check.db"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DEFAULT_PATH)
    args = parser.parse_args(argv)
    target = args.db.resolve()
    desk = {Settings().database_path.resolve(), Settings.from_env().database_path.resolve()}
    if target in desk - {DEFAULT_PATH.resolve()}:
        print("Refused: that is the desk's own database. Use a separate file.")
        return 2
    target.parent.mkdir(parents=True, exist_ok=True)
    seed_database(target)  # does nothing if this file already has the current start-up data
    added = add_storm_claims(target)
    print(f"Storm claims added to {target}: {', '.join(added) or 'none (already there)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
