"""Week 1 demo: give it a claim and its policy, see what the model says.

    uv run python -m scripts.ask_claim JVM-CL-260014          # prints the prompt, no model call
    uv run python -m scripts.ask_claim JVM-CL-260014 --live   # calls Bedrock, gates the answer

--live needs AWS_BEARER_TOKEN_BEDROCK and AWS_REGION in the environment or .env (never printed).
BEDROCK_MODEL_ID picks the model (default: a Claude Haiku inference profile).
Nothing about the policyholder or the AS400 reference is sent; see evidence_prompt.claim_data_block.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

from app.config import Settings
from app.modernization.evidence_prompt import (
    build_messages,
    check_output,
    extract_json,
    privacy_problems,
)
from app.repositories import Repositories

DEFAULT_MODEL = "us.anthropic.claude-haiku-4-5-20251001-v1:0"


def _load_dotenv() -> None:
    path = Path(".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() and not key.startswith("#") and value.strip():
            os.environ.setdefault(key.strip(), value.strip())


def call_bedrock(built: dict) -> str:
    _load_dotenv()
    token = os.environ.get("AWS_BEARER_TOKEN_BEDROCK")
    region = os.environ.get("AWS_REGION") or "us-east-1"
    if not token:
        raise SystemExit("AWS_BEARER_TOKEN_BEDROCK is not set (put it in .env).")
    model = os.environ.get("BEDROCK_MODEL_ID") or DEFAULT_MODEL
    print(f"model: {model}", file=sys.stderr)
    body = {
        "system": [{"text": built["system"]}],
        "messages": [
            {"role": m["role"], "content": [{"text": m["content"]}]} for m in built["messages"]
        ],
        "inferenceConfig": {"temperature": 0, "maxTokens": 1200},  # deterministic lens
    }
    url = f"https://bedrock-runtime.{region}.amazonaws.com/model/{model}/converse"
    for attempt in range(4):
        response = httpx.post(
            url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=30
        )
        if response.status_code in (429, 500, 502, 503) and attempt < 3:
            time.sleep(2**attempt)
            continue
        response.raise_for_status()
        blocks = response.json()["output"]["message"]["content"]
        return "".join(b.get("text", "") for b in blocks)
    raise RuntimeError("unreachable")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("claim_number")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()

    claim = Repositories(Settings.from_env().database_path).get_claim(args.claim_number)
    if claim is None:
        print(f"No claim {args.claim_number}. Run: uv run python -m scripts.reset_db")
        return 1
    built = build_messages(claim)
    if not args.live:
        print(f"== {built['prompt_version']} ==\n--- system ---\n{built['system']}")
        print(f"--- user ---\n{built['messages'][0]['content']}")
        return 0

    blocked = privacy_problems(built, claim)
    if blocked:
        print("NOT SENT, prompt failed the pre-send check:\n- " + "\n- ".join(blocked))
        return 4
    raw = call_bedrock(built)
    try:
        answer = extract_json(raw)
    except ValueError as exc:
        print(f"structure gap: {exc}")
        return 2
    text, code = render(answer, claim)
    print(text)
    return code


def render(answer: dict, claim: dict) -> tuple[str, int]:
    """Gate first. The answer is shown only if it passes; a failure shows the problems only."""
    problems = check_output(answer, claim)
    if problems:
        return "GATE: fail (answer withheld)\n- " + "\n- ".join(problems), 3
    return json.dumps(answer, indent=2) + "\nGATE: pass", 0


if __name__ == "__main__":
    sys.exit(main())
