"""Print the storm review graph as a Mermaid diagram into docs/week4/storm-graph.md.

uv run python -m scripts.storm_graph          # write the file
uv run python -m scripts.storm_graph --check  # exit 1 if the file is out of date
"""

from __future__ import annotations

import argparse
import sys

from app.config import PROJECT_ROOT
from app.storm_pipeline.config import Deps
from app.storm_pipeline.graph import build

TARGET = PROJECT_ROOT / "docs" / "week4" / "storm-graph.md"
HEADER = """# Storm review graph (printed from the code)

Written by `uv run python -m scripts.storm_graph` from `app/storm_pipeline/graph.py`; a test
(`tests/test_storm_graph.py`) fails if this drawing and the code disagree. Dotted arrows are
conditional edges; "decided?" and "held?" are conditional edges out of `load` and `hold_check`.
`photo_facts` fans out one `photo_look` per photo with `Send` (at most 4 at a time). A `return`
job goes `load`, `hold_check`, the named step, `write_findings`. Limits set on the compiled
graph: `recursion_limit` 25, `max_concurrency` 4.

"""


def mermaid() -> str:
    return build(None, Deps()).get_graph().draw_mermaid()


def render() -> str:
    return f"{HEADER}```mermaid\n{mermaid()}```\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    text = render()
    if args.check:
        same = TARGET.exists() and TARGET.read_text(encoding="utf-8") == text
        print("up to date" if same else f"{TARGET} is out of date")
        return 0 if same else 1
    TARGET.write_text(text, encoding="utf-8")
    print(f"wrote {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
