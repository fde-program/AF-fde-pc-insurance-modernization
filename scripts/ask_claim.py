"""Week 1 demo: give it a claim and its policy, see what the model says.

    uv run python -m scripts.ask_claim JVM-CL-260014          # prints the prompt, no model call
    uv run python -m scripts.ask_claim JVM-CL-260014 --live   # calls Bedrock, gates the answer

--live needs AWS_BEARER_TOKEN_BEDROCK and AWS_REGION in the environment or .env (never printed).
BEDROCK_MODEL_ID picks the model (default: llm_client.DEFAULT_MODEL, Amazon Nova Lite).
The call goes through app.modernization.llm_client, the same seam the app uses.
Unlike the app, it doesn't check MODEL_PRICES: it's a manual script and tracks no spend, so
it will call any BEDROCK_MODEL_ID you give it.
Nothing about the policyholder or the AS400 reference is sent; see evidence_prompt.claim_data_block.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from app.config import Settings
from app.modernization.evidence_prompt import (
    build_messages,
    check_output,
    extract_json,
    privacy_problems,
)
from app.modernization.llm_client import (
    DEFAULT_MODEL,
    KEY_ENV,
    BedrockConverseAdapter,
    ClientConfig,
    ClientError,
    LLMClient,
    LLMRequest,
)
from app.repositories import Repositories


def _load_dotenv() -> None:
    path = Path(".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() and not key.startswith("#") and value.strip():
            os.environ.setdefault(key.strip(), value.strip())


def call_bedrock(built: dict, client: LLMClient | None = None) -> str:
    """One model call through the shared LLM client: same retries, deadlines and logging."""
    _load_dotenv()
    if not os.environ.get(KEY_ENV):
        raise SystemExit(f"{KEY_ENV} is not set (put it in .env).")
    model = os.environ.get("BEDROCK_MODEL_ID") or DEFAULT_MODEL
    print(f"model: {model}", file=sys.stderr)
    client = client or LLMClient(
        BedrockConverseAdapter(),
        ClientConfig(
            model_id=model,
            region=os.environ.get("AWS_REGION") or "us-east-1",
            timeout_seconds=30,
            max_attempts=4,
        ),
    )
    request = LLMRequest(
        feature="ask_claim",
        prompt_version=str(built.get("prompt_version", "")),
        system=built["system"],
        messages=tuple({"role": m["role"], "content": m["content"]} for m in built["messages"]),
    )
    try:
        response = client.complete(request).response
    except ClientError as exc:
        raise SystemExit(f"model call failed: {type(exc).__name__}: {exc}") from None
    assert response is not None
    return response.text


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
