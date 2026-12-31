"""Run the add-on storm files through the fixed checks and the two assistants (Bea, 29 Dec).

    uv run python -m scripts.storm_assistants RB-7903              # no model: checks only
    uv run python -m scripts.storm_assistants RB-7903 --live       # Claude Haiku 5.5, by hand
    uv run python -m scripts.storm_assistants --folder 1-clean-files --live
    uv run python -m scripts.storm_assistants --all --live --out docs/week4/assistant-runs.md

--folder reads the pack's folders.json here, only to pick claim ids; no folder name, folder
page or reply ever reaches an assistant. --live reads the gateway settings from .env (values are
never printed). Each claim's lines go on the adjuster page (tools/storm/report.py) and every
model call is kept in the pipeline store for the cost page (T34).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from app.config import PROJECT_ROOT, Settings
from app.modernization.llm_client import (
    ANTHROPIC_SECOND_LOOK_MODEL,
    model_prices,
)
from app.storm_pipeline.assistant_loop import (
    CLAIM_TOKEN_CAP,
    AnthropicAssistantModel,
    AssistantModelError,
)
from app.storm_pipeline.assistants_graph import AssistantDeps, page_findings, run_claim
from app.storm_pipeline.config import STORE_PATH
from app.storm_pipeline.photo_look import AnthropicPhotoModel, PhotoModelError
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import storage
from scripts.storm_addon import ADDON

FOLDERS = ADDON / "folders.json"
MASKED_DIR = storage.MASKED_DIR  # only masked copies a person has checked (T28)
REPORT_DB = storage.STORM_DB


def _load_dotenv(path: Path = PROJECT_ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() and not key.startswith("#") and value.strip():
            os.environ.setdefault(key.strip(), value.strip())


def claims_for(args) -> list[str]:
    known = json.loads(FOLDERS.read_text(encoding="utf-8"))
    if args.all:
        return [c for ids in known.values() for c in ids]
    if args.folder:
        if args.folder not in known:
            raise SystemExit(f"No folder {args.folder}. Pick one of: {', '.join(known)}")
        return list(known[args.folder])
    return args.claims


def usd(tokens_in: int, tokens_out: int, model: str | None) -> float | None:
    prices = model_prices(model) if model else None
    if prices is None:
        return None
    return (tokens_in * prices[0] + tokens_out * prices[1]) / 1_000_000


def summary(claim: str, state: dict, calls: list[dict]) -> dict:
    tin = sum(c["tokens_in"] or 0 for c in calls)
    tout = sum(c["tokens_out"] or 0 for c in calls)
    costs = [usd(c["tokens_in"] or 0, c["tokens_out"] or 0, c["model"]) for c in calls]
    file_result = state.get("file_result") or {}
    note = state.get("review_note") or {}
    return {
        "claim": claim,
        "ran": [s for s in state["steps_ran"] if s.endswith("assistant")],
        "file": file_result.get("outcome") or state.get("settled_file") or "",
        "drafts": len(file_result.get("drafts", [])),
        "flag": f"stopped: {note['stopped']}" if note.get("stopped") else note.get("flag"),
        "lookups": file_result.get("lookups", 0) + note.get("lookups", 0),
        "calls": len(calls),
        "tokens": (tin, tout),
        "usd": None if not calls or None in costs else sum(costs),
        "over_cap": bool(file_result.get("over_cap") or note.get("over_cap")),
        "models": sorted({c["model"] for c in calls if c["model"]}),
        "lines": page_findings(state),
    }


def table(rows: list[dict]) -> list[str]:
    out = [
        "| Claim | Assistants | File | Drafts | Flag | Look-ups | Calls | Tokens in/out | Cost |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        cost = "n/a" if r["usd"] is None else f"${r['usd']:.4f}"
        flag = {None: "", True: "yes", False: "no"}.get(r["flag"], str(r["flag"]))
        file = r["file"] if len(r["file"]) < 30 else r["file"][:27] + "..."
        out.append(
            f"| {r['claim']} | {', '.join(r['ran']) or 'none'} | {file} | {r['drafts']} | {flag}"
            f" | {r['lookups']} | {r['calls']} | {r['tokens'][0]}/{r['tokens'][1]} | {cost} |"
        )
    return out


def totals(rows: list[dict]) -> list[str]:
    """What finance asked to keep visible on every run (Harold Chen, 30 Dec)."""
    priced = [r["usd"] for r in rows if r["usd"] is not None]
    over = [r["claim"] for r in rows if r.get("over_cap")]
    stronger = [r["claim"] for r in rows if ANTHROPIC_SECOND_LOOK_MODEL in r.get("models", [])]
    average = f"${sum(priced) / len(priced):.4f}" if priced else "n/a"
    return [
        f"Average per file that used a model: {average}.",
        f"Over the limit ({CLAIM_TOKEN_CAP:,} tokens), sent to a person: {len(over)} of"
        f" {len(rows)}" + (f" ({', '.join(over)})." if over else "."),
        "Needed the stronger model: "
        + (", ".join(stronger) if stronger else "none")
        + f" ({ANTHROPIC_SECOND_LOOK_MODEL}).",
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("claims", nargs="*")
    parser.add_argument("--folder")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--live", action="store_true", help="use Claude Haiku 5.5 (costs money)")
    parser.add_argument("--out", type=Path, help="also write the table and lines to this file")
    parser.add_argument(
        "--review-sonnet", action="store_true", help="review assistant on Claude Sonnet 5.6"
    )
    args = parser.parse_args(argv)
    model = review_model = second_look_model = None
    if args.live:
        _load_dotenv()
        try:
            model = AnthropicAssistantModel()
            review_model = (
                AnthropicAssistantModel(model=ANTHROPIC_SECOND_LOOK_MODEL)
                if args.review_sonnet
                else None
            )
            # T30: the review assistant's one stronger photo look, on Sonnet 5.6. Only a masked
            # copy a person has checked, with a first look on file, is ever sent.
            second_look_model = AnthropicPhotoModel(model=ANTHROPIC_SECOND_LOOK_MODEL)
        except (AssistantModelError, PhotoModelError) as error:
            print(f"No model: {error}")
            return 1
    store_path = STORE_PATH
    deps = AssistantDeps(
        app_db=Settings.from_env().database_path,
        report_db=REPORT_DB,
        store_path=store_path,
        model=model,
        review_model=review_model,
        second_look_model=second_look_model,
        masked_dir=MASKED_DIR,
    )
    rows = []
    for claim in claims_for(args):
        before = {c["id"] for c in Store(store_path).calls(claim)}
        state = run_claim(deps, claim)
        calls = [c for c in Store(store_path).calls(claim) if c["id"] not in before]
        rows.append(summary(claim, state, calls))
        print(table(rows[-1:])[-1], flush=True)
    lines = table(rows)
    total = [r["usd"] for r in rows if r["usd"] is not None]
    if total:
        lines.append(f"\nTotal: ${sum(total):.4f} for {len(rows)} files.")
    lines += totals(rows)
    print("\n".join(lines))
    if args.out:
        body = ["# Storm assistants: real runs", "", *lines, "", "## What each file got", ""]
        for r in rows:
            body.append(f"### {r['claim']}")
            body += [f"- {line['kind']}: {line['text']}" for line in r["lines"]]
            body.append("")
        args.out.write_text("\n".join(body).rstrip() + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
