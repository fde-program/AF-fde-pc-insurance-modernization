"""Run the hand-labelled known photos through the photo look and score each label (T30).

    uv run python -m scripts.storm_photo_eval            # dry run: a stand-in that returns the
                                                         # known answers, to check the plumbing
    LOSS_DESK_AI=anthropic uv run python -m scripts.storm_photo_eval --live   # real model, by hand

A label the model gets right on fewer than 9 in 10 of the known photos is written to
app/storm_pipeline/photo_trust.json as untrusted (live runs only), so the graph treats it as
unclear and sends that photo to a person. The result goes to docs/week4/photo-look-evaluation.md.
Only masked copies are sent (storage.agent_photo). Prices: llm_client.MODEL_PRICES.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from app.config import PROJECT_ROOT
from app.modernization.llm_client import model_prices
from app.storm_pipeline import facts, parts, photo_look, photos
from app.storm_pipeline.config import FIXTURES_DIR, deps_from_env
from app.storm_pipeline.tools import storage

KNOWN = PROJECT_ROOT / "tests" / "fixtures" / "storm" / "known_answers.json"
OUT = PROJECT_ROOT / "docs" / "week4" / "photo-look-evaluation.md"
CUTOFF = 0.9


class KnownAnswers:
    """Dry run: answers with the hand labels, so the scoring itself can be checked offline."""

    name = "known-answers (dry run)"
    metered_by_runner = False

    def __init__(self, by_sha: dict[str, dict]):
        self.by_sha = by_sha

    def look(self, prompt, image, media_type):
        labels = self.by_sha[storage.sha256_bytes(image)]
        return photo_look.ModelReply(json.dumps(labels), 0, 0)


def full_labels(known: dict) -> dict:
    base = {"view": "unclear", "long_standing_signs": "unclear", "stories": "unclear"}
    return {**base, "wall": "unclear", **known}


def evaluate(model, known: dict, masked_dir: Path) -> dict:
    files = facts.storm_files(FIXTURES_DIR / "claims_set")
    owner = {p["photo"]: p["claim_submission"] for p in files["photos"]}
    right, total = defaultdict(int), defaultdict(int)
    tokens_in = tokens_out = 0
    rows = []
    for pid, expected in known.items():
        if pid.startswith("_"):
            continue
        report = files["reports"][owner[pid]]
        part = parts.reported_part(report["lossLoc"], report["lossDesc"])
        checked = photos.load_for_model(pid, masked_dir)
        if "view" in expected and expected["view"] == "too_dark_or_blurred":
            got = {"view": "too_dark_or_blurred"} if photo_look.too_dark(checked.data) else {}
        else:
            reply = model.look(photo_look.prompt_for(part), checked.data, checked.media_type)
            tokens_in += reply.tokens_in or 0
            tokens_out += reply.tokens_out or 0
            got = photo_look.parse_reply(reply.text) or {}
        for key, value in expected.items():
            label = f"{key}={value}"
            total[label] += 1
            right[label] += got.get(key) == value
        rows.append((pid, part, expected, got))
    prices = model_prices(model.name)  # priced by the model that made the calls
    usd = None if prices is None else (tokens_in * prices[0] + tokens_out * prices[1]) / 1_000_000
    scores = {label: right[label] / total[label] for label in total}
    return {"rows": rows, "scores": scores, "tokens": (tokens_in, tokens_out), "usd": usd}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--live", action="store_true", help="use the real model (costs money)")
    args = parser.parse_args(argv)
    deps = deps_from_env()
    known = json.loads(KNOWN.read_text(encoding="utf-8"))
    if args.live:
        if deps.model is None:
            print(
                "Set LOSS_DESK_AI=anthropic, with FDE_GATEWAY_BASE_URL and FDE_GATEWAY_KEY "
                "in your environment, for --live."
            )
            return 1
        model = deps.model
    else:
        listed = storage.load_agent_inputs(deps.masked_dir)
        model = KnownAnswers(
            {listed[p]: full_labels(v) for p, v in known.items() if not p.startswith("_")}
        )
    result = evaluate(model, known, deps.masked_dir)
    untrusted = sorted(
        {label.split("=")[1] for label, s in result["scores"].items() if s < CUTOFF}
        & set(photo_look.LABELS["view"])
    )
    lines = [
        "# Photo look evaluation (T30)",
        "",
        f"Run {date.today().isoformat()} with `{model.name}`"
        f" ({'live' if args.live else 'dry run: no model called'}).",
        f"Tokens in/out: {result['tokens'][0]}/{result['tokens'][1]}; cost "
        + ("none (no model called)" if result["usd"] is None else f"${result['usd']:.5f}")
        + f" at {model.name} list prices.",
        "",
        "| Label | Right |",
        "| --- | --- |",
        *[f"| `{label}` | {score:.0%} |" for label, score in sorted(result["scores"].items())],
        "",
        f"Views under the {CUTOFF:.0%} cutoff (treated as unclear): {untrusted or 'none'}"
        + ("." if args.live else " in this dry run (the hand labels score themselves; not used)."),
    ]
    if not args.live:
        lines += [
            "",
            "A dry run only checks the scoring. The cutoff is not yet set on known answers: it",
            "is set from a live run. Until then `app/storm_pipeline/photo_trust.json` is absent",
            "and no label is trusted (fail safe): every photo the model labels goes to a person.",
        ]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if args.live:
        trust = {"untrusted_views": untrusted, "scores": result["scores"]}
        photo_look.TRUST_FILE.write_text(json.dumps(trust, indent=1), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
