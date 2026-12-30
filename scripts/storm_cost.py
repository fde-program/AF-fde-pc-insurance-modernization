"""What one storm claim costs, photos and reruns included (T34).

    uv run python -m scripts.storm_cost --fake    # replay the 12 claims in a temp folder with a
                                                  # fake model that reports fixed token counts
                                                  # (1,800 in / 100 out) and writes the doc
    uv run python -m scripts.storm_cost           # read the real stores in .local/storm/

Writes docs/week4/storm-cost.md. Lists submission ids and numbers only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from app.config import PROJECT_ROOT
from app.modernization.llm_client import NOVA_LITE
from app.storm_pipeline import cost, replay
from app.storm_pipeline.config import deps_from_env
from app.storm_pipeline.photo_look import ModelReply
from app.storm_pipeline.runner import run_queue

OUT = PROJECT_ROOT / "docs" / "week4" / "storm-cost.md"
TRUST_ALL = PROJECT_ROOT / "tests" / "fixtures" / "storm" / "trust_all_labels.json"
KNOWN = PROJECT_ROOT / "tests" / "fixtures" / "storm" / "known_answers.json"
HEAD = """# What one storm claim costs (T34)

Written by `uv run python -m scripts.storm_cost`. Only the photo look calls a model; every
other step is plain code. Token counts come from the store's call log (one row per call, each
try counted), and the runner's own per-claim spend is kept the same.

"""


class FixedTokens:
    """Fake cheap model: the known answers where we have them, "unclear" otherwise."""

    name = "fake (fixed tokens)"
    metered_by_runner = False

    def __init__(self, masked_dir: Path, tokens=(1800, 100)):
        listed = json.loads((masked_dir / "agent_inputs.json").read_text())
        known = json.loads(KNOWN.read_text())
        self.by_sha = {sha: known.get(pid, {}) for pid, sha in listed.items()}
        self.tokens = tokens

    def look(self, prompt, image, media_type):
        known = self.by_sha.get(hashlib.sha256(image).hexdigest(), {})
        labels = {"view": "unclear", "long_standing_signs": "unclear", "stories": "unclear"}
        labels = {**labels, "wall": "unclear", **known}
        return ModelReply(json.dumps(labels), *self.tokens)


# Measured on 29 Dec (real Haiku calls through the gateway); the per-file table and lines are in
# assistant-runs.md, written by scripts.storm_assistants. Kept here so a re-run keeps the split.
ASSISTANTS = """
## The two assistants on the add-on files (measured 29 Dec)

Bea asked to see what each assistant costs a claim. Four ways, from the full run of the 26 add-on
files ([assistant-runs.md](assistant-runs.md), [what it shows](assistant-results.md)):

| Part | Model | Files it ran on | Cost for the 26 | Per file it ran on |
| --- | --- | --- | --- | --- |
| Photo look | Haiku 5.5 | 0 (add-on photos not masked by us yet; T36) | $0 | - |
| Second look | Sonnet 5.6 | 0 | $0 | - |
| File assistant | Haiku 5.5 | 23 (89 calls) | $0.034 | $0.0015 |
| Review assistant | Haiku 5.5 | 16 (120 calls) | $0.092 | $0.0057 |

- Total measured: $0.126 for 26 files (the pack's own estimate: 10 to 40 cents). One file needed no
  model (RB-7923, a photo waiting for a person). The fixed checks alone settled the file side of
  three files (on hold, decided, photo waiting).
- Each model call resends the conversation, so cost follows calls, not pages: a clean short file
  takes 3 or 4 calls ($0.0015), a long review file 10 to 14 (about $0.01).
- The review assistant on Sonnet 5.6 (tried on folders 3 to 5): $0.04 to $0.32 a file. Not used.
- Limits that cap it: 15 look-ups per assistant per claim, a token budget per assistant per claim,
  and the day's call limit from T33.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--fake", action="store_true")
    args = parser.parse_args(argv)
    deps = deps_from_env()
    deps.app_db = None
    if args.fake:
        tmp = Path(tempfile.mkdtemp())
        deps.store_path, deps.report_db = tmp / "pipeline.sqlite", tmp / "storm.sqlite"
        deps.model = FixedTokens(deps.masked_dir)
        # The real graph makes no photo call until the known-answer run writes the trust file;
        # this fake run pretends it has, so the calls a storm would make can be counted.
        deps.trust_file = TRUST_ALL
        replay.queue_morning(deps)
        run_queue(deps)
        replay.drop(deps, "RB-7811:after-1")
        replay.drop(deps, "RB-7811:after-2")
        run_queue(deps)
        how = (
            "a fake run, not a real bill: the 12-claim replay plus both RB-7811 replies, with a"
            " fake model reporting a fixed 1,800 tokens in and 100 out per call (the T34"
            " estimate), priced as if Nova Lite had made every call: an estimate, not measured."
            " The run pretends the labels were checked on known answers (they are not yet; until"
            " then the real graph makes no photo call at all and costs $0), so the last column"
            " only means something after a real known-answer run"
        )
    else:
        how = "read from the real stores in .local/storm/"
    costs = cost.claim_costs(deps.store_path, deps.report_db, replay.FIRST_12)
    text = HEAD + cost.render(costs, how, price_as=NOVA_LITE if args.fake else None)
    text += ASSISTANTS
    OUT.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
