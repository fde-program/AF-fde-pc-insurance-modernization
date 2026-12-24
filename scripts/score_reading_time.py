"""Score a filled-in reading-time sheet (T3).

    uv run python -m scripts.score_reading_time fixtures/storm_claims/reading_time_sheet.csv

Times are 24-hour HH:MM on the same day. `same_call` is yes or no, filled in by whoever runs
the check after comparing the two decisions (next step and urgency). The targets are the ones
proposed to Dana (README question 3): the same call on at least four of five claims, and the
summary route taking no more than half the full-read time in total. They are provisional until
she confirms them.
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from pathlib import Path

SAME_CALL_TARGET = 4
TIME_RATIO_TARGET = 0.5


@dataclass(frozen=True, slots=True)
class Score:
    rows: int
    complete: int
    same_call: int
    summary_minutes: float
    full_minutes: float
    misses: tuple[str, ...]

    @property
    def ratio(self) -> float | None:
        return self.summary_minutes / self.full_minutes if self.full_minutes else None


def minutes(start: str, end: str) -> float:
    sh, sm = (int(x) for x in start.strip().split(":"))
    eh, em = (int(x) for x in end.strip().split(":"))
    span = (eh * 60 + em) - (sh * 60 + sm)
    if span < 0:
        raise ValueError(f"end {end} is before start {start}")
    return float(span)


def score(path: Path) -> Score:
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    needed = ("summary_start", "summary_end", "full_start", "full_end", "same_call")
    done = [r for r in rows if all((r.get(k) or "").strip() for k in needed)]
    return Score(
        rows=len(rows),
        complete=len(done),
        same_call=sum(r["same_call"].strip().lower() == "yes" for r in done),
        summary_minutes=sum(minutes(r["summary_start"], r["summary_end"]) for r in done),
        full_minutes=sum(minutes(r["full_start"], r["full_end"]) for r in done),
        misses=tuple(r["claim_number"] for r in done if r["same_call"].strip().lower() != "yes"),
    )


def report(result: Score) -> str:
    if result.complete == 0:
        return "The sheet isn't filled in yet: no claim has both times and a same-call answer."
    lines = [f"Claims filled in: {result.complete} of {result.rows}"]
    lines.append(f"Same call: {result.same_call} of {result.complete} (target {SAME_CALL_TARGET})")
    lines.append(
        f"Time: summary route {result.summary_minutes:.0f} min, full read "
        f"{result.full_minutes:.0f} min"
        + (
            f", ratio {result.ratio:.2f} (target {TIME_RATIO_TARGET} or less)"
            if result.ratio
            else ""
        )
    )
    lines.append("Misses: " + (", ".join(result.misses) or "none"))
    met = result.same_call >= SAME_CALL_TARGET and (
        result.ratio is not None and result.ratio <= TIME_RATIO_TARGET
    )
    lines.append(
        ("Both targets met." if met else "Targets not met.")
        + " A first sign from one supervisor on made-up claims, not proof."
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 1:
        print(__doc__)
        return 2
    print(report(score(Path(args[0]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
