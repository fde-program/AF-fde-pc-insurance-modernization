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
import os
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
MIN_EXAMPLES = 10  # a label checked on fewer hand-labelled photos than this isn't trusted alone


class KnownAnswers:
    """Dry run: answers with the hand labels, so the scoring itself can be checked offline."""

    name = "known-answers (dry run)"
    metered_by_runner = False

    def __init__(self, by_sha: dict[str, dict]):
        self.by_sha = by_sha

    def look(self, prompt, image, media_type):
        labels = self.by_sha[storage.sha256_bytes(image)]
        return photo_look.ModelReply(json.dumps(labels), 0, 0)


def _load_dotenv(path: Path = PROJECT_ROOT / ".env") -> None:
    """Live runs read the gateway settings from .env, as scripts/ask_claim.py does. Values are
    never printed; a setting already in the environment wins."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() and not key.startswith("#") and value.strip():
            os.environ.setdefault(key.strip(), value.strip())


def full_labels(known: dict) -> dict:
    base = {"view": "unclear", "long_standing_signs": "unclear", "stories": "unclear"}
    return {**base, "wall": "unclear", "confidence": "high", **known}


def _cost(name: str, tokens: tuple[int, int]) -> float | None:
    prices = model_prices(name)
    return None if prices is None else (tokens[0] * prices[0] + tokens[1] * prices[1]) / 1e6


def evaluate(
    model, known: dict, masked_dir: Path, second=None, untrusted: frozenset[str] | None = None
) -> dict:
    """Score the first model's labels, and count where each photo ends up: settled by code, by
    the first model, by the second model (when the first wasn't sure), or with a person."""
    # Routes follow the policy the graph runs with: the trust file as it stands before this run.
    untrusted = photo_look.untrusted_views() if untrusted is None else untrusted
    files = facts.storm_files(FIXTURES_DIR / "claims_set")
    owner = {p["photo"]: p["claim_submission"] for p in files["photos"]}
    right, total = defaultdict(int), defaultdict(int)
    tokens_in = tokens_out = 0
    second_tokens = [0, 0]
    routes: dict[str, int] = defaultdict(int)
    rows = []
    for pid, expected in known.items():
        if pid.startswith("_"):
            continue
        report = files["reports"][owner[pid]]
        part = parts.reported_part(report["lossLoc"], report["lossDesc"])
        checked = photos.load_for_model(pid, masked_dir)
        if "view" in expected and expected["view"] == "too_dark_or_blurred":
            got = {"view": "too_dark_or_blurred"} if photo_look.too_dark(checked.data) else {}
            routes["code"] += 1
        else:
            reply = model.look(photo_look.prompt_for(part), checked.data, checked.media_type)
            tokens_in += reply.tokens_in or 0
            tokens_out += reply.tokens_out or 0
            got = photo_look.parse_reply(reply.text) or {}
            if got and not photo_look.needs_second_look(got, untrusted):
                routes["first model"] += 1
            elif got and second is not None:
                again = second.look(photo_look.prompt_for(part), checked.data, checked.media_type)
                second_tokens[0] += again.tokens_in or 0
                second_tokens[1] += again.tokens_out or 0
                settled = photo_look.parse_reply(again.text)
                ok = settled is not None and photo_look.settled_by_second_look(
                    settled, got, untrusted
                )
                routes["second model" if ok else "person"] += 1
            else:
                routes["person"] += 1
        for key, value in expected.items():
            label = f"{key}={value}"
            total[label] += 1
            right[label] += got.get(key) == value
        rows.append((pid, part, expected, got))
    usd = _cost(model.name, (tokens_in, tokens_out))  # priced by the model that made the calls
    second_usd = _cost(second.name, tuple(second_tokens)) if second is not None else None
    scores = {label: right[label] / total[label] for label in total}
    return {
        "examples": dict(total),
        "rows": rows,
        "scores": scores,
        "tokens": (tokens_in, tokens_out),
        "usd": usd,
        "second_tokens": tuple(second_tokens),
        "second_usd": second_usd,
        "routes": dict(routes),
    }


def untrusted_views(scores: dict[str, float], examples: dict[str, int]) -> list[str]:
    """Views Haiku can't be trusted on alone: under the cutoff, or checked on too few photos.
    A view never checked at all is untrusted too. They get the second look, never a free pass."""
    trusted = {
        label.split("=")[1]
        for label, score in scores.items()
        if score >= CUTOFF and examples.get(label, 0) >= MIN_EXAMPLES
    }
    return sorted(v for v in photo_look.LABELS["view"] if v != "unclear" and v not in trusted)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--live", action="store_true", help="use the real model (costs money)")
    args = parser.parse_args(argv)
    if args.live:
        _load_dotenv()
    deps = deps_from_env()
    known = json.loads(KNOWN.read_text(encoding="utf-8"))
    if args.live:
        if deps.model is None:
            print(
                "Set LOSS_DESK_AI=anthropic, with FDE_GATEWAY_BASE_URL and FDE_GATEWAY_KEY "
                "in your environment, for --live."
            )
            return 1
        model, second = deps.model, deps.second_model
    else:
        second = None
        listed = storage.load_agent_inputs(deps.masked_dir)
        model = KnownAnswers(
            {listed[p]: full_labels(v) for p, v in known.items() if not p.startswith("_")}
        )
    result = evaluate(model, known, deps.masked_dir, second)
    untrusted = untrusted_views(result["scores"], result["examples"])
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
        "Where each photo ended up: "
        + ", ".join(f"{route} {n}" for route, n in sorted(result["routes"].items()))
        + ".",
        *(
            [
                f"Second look `{second.name}`: tokens in/out {result['second_tokens'][0]}/"
                f"{result['second_tokens'][1]}; cost "
                + (
                    "unknown (no price)"
                    if result["second_usd"] is None
                    else f"${result['second_usd']:.5f}"
                )
                + "."
            ]
            if second is not None
            else []
        ),
        "",
        f"Views not trusted on Haiku alone (under {CUTOFF:.0%}, or fewer than {MIN_EXAMPLES}"
        f" hand-labelled photos; they get the second look): {untrusted or 'none'}"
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
        trust = {
            "untrusted_views": untrusted,
            "scores": result["scores"],
            "examples": result["examples"],
        }
        photo_look.TRUST_FILE.write_text(json.dumps(trust, indent=1), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
