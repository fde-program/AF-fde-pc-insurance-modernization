"""What one storm claim costs, photos and reruns included (T34). Plain code over our call log.

Every model call (each try, retries included) is a row in the store's model_calls table with the
step that made it. A call with no token count is "unknown", never $0.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from app.modernization.llm_client import model_prices
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import job_runner

PRICES_DATE = "2026-12-27"


@dataclass
class ClaimCost:
    claim: str
    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    unknown_calls: int = 0
    retries: int = 0
    photos: set = field(default_factory=set)
    jobs: int = 0
    reruns: int = 0
    unclear: int = 0
    steps: set = field(default_factory=set)
    by_model: dict = field(default_factory=dict)  # model -> [tokens in, tokens out]

    def usd(self, price_in: float, price_out: float) -> float | None:
        """At one given price for every call (what-if figures)."""
        if self.unknown_calls:
            return None
        return (self.tokens_in * price_in + self.tokens_out * price_out) / 1_000_000

    def priced(self, price_as: str | None = None) -> float | None:
        """Each call priced by the model that made it (or all as `price_as`, for a fake run).

        A call with no token count, or by a model with no price, makes the total unknown.
        """
        if self.unknown_calls:
            return None
        total = 0.0
        for model, (tokens_in, tokens_out) in self.by_model.items():
            prices = model_prices(price_as or model)
            if prices is None:
                return None
            total += (tokens_in * prices[0] + tokens_out * prices[1]) / 1_000_000
        return total

    @property
    def cheap_only(self) -> bool:
        return self.unclear == 0


def claim_costs(store_path: Path, runner_db: Path, claims) -> dict[str, ClaimCost]:
    store = Store(store_path)
    costs = {c: ClaimCost(c) for c in claims}
    for row in store.calls():
        cost = costs.setdefault(row["claim"], ClaimCost(row["claim"]))
        cost.calls += 1
        cost.steps.add(row["step"])
        if row["outcome"] == "timeout":
            cost.retries += 1
        if row["tokens_in"] is None or row["tokens_out"] is None:
            cost.unknown_calls += 1
        else:
            cost.tokens_in += row["tokens_in"]
            cost.tokens_out += row["tokens_out"]
            spent = cost.by_model.setdefault(row["model"] or "", [0, 0])
            spent[0] += row["tokens_in"]
            spent[1] += row["tokens_out"]
        if row["outcome"] == "ok":
            cost.photos.add(row["photo_id"])
    with store.connect() as conn:
        looks = [json.loads(r["result_json"]) for r in conn.execute("SELECT * FROM photo_looks")]
    unclear = {look["photo_id"] for look in looks if look["view"] == "unclear"}
    for cost in costs.values():
        cost.unclear = len(cost.photos & unclear)
    for job in job_runner.status(runner_db)["jobs"]:
        if job["claim"] in costs:
            costs[job["claim"]].jobs += 1
    for cost in costs.values():
        cost.reruns = max(0, cost.jobs - 1)
    return costs


def money(value: float | None) -> str:
    return "unknown" if value is None else f"${value:.5f}"


def render(
    costs: dict[str, ClaimCost],
    how: str,
    cap_tokens: int = 20_000,
    storm_claims=100,
    price_as: str | None = None,
):
    from app.modernization.llm_client import DEFAULT_MODEL

    price_model = price_as or DEFAULT_MODEL
    price_in, price_out = model_prices(price_model)
    used_model = any(c.calls for c in costs.values())
    lines = [
        "| Claim | Jobs (reruns) | Model calls (retries) | Tokens in / out | Photos looked at |"
        " Cost | Cheap model only? |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    total, unknown = 0.0, False
    for claim in sorted(costs):
        c = costs[claim]
        usd = c.priced(price_as)
        unknown |= usd is None
        total += usd or 0.0
        tokens = f"{c.tokens_in:,} / {c.tokens_out:,}" + (
            f" (+{c.unknown_calls} unknown)" if c.unknown_calls else ""
        )
        if not c.calls:
            alone = "no model used"
        else:
            alone = "cheap model only" if c.cheap_only else "sent to a person"
        lines.append(
            f"| {claim} | {c.jobs} ({c.reruns}) | {c.calls} ({c.retries}) | {tokens} |"
            f" {len(c.photos)} | {money(usd)} | {alone} |"
        )
    worst = cap_tokens * price_out / 1_000_000
    with_calls = [c for c in costs.values() if c.calls]
    per_claim = total / len(costs) if costs else 0.0
    storm = None if unknown else per_claim * storm_claims
    lines += [
        "",
        f"- How measured: {how}.",
        "- Prices: each call at its own model's list price"
        + (f" (this run's calls priced as {price_model})" if price_as else "")
        + f"; {price_model} is ${price_in} per million tokens in, ${price_out} out (checked"
        f" {PRICES_DATE}). A model with no price shows unknown. Plain-code steps cost nothing.",
        f"- Total for these {len(costs)} claims: {money(None if unknown else total)}"
        + (" (some calls have no token count)" if unknown else "")
        + f"; {len(with_calls)} of them made model calls.",
        f"- Average per claim: {money(None if unknown else per_claim)}. A storm of"
        f" {storm_claims} claims at that average: {money(storm)}.",
        f"- Worst case per claim at the {cap_tokens:,}-token cap (all of it priced as output):"
        f" ${worst:.4f}; {storm_claims} claims all at the cap: ${worst * storm_claims:.2f}.",
    ]
    if not used_model:
        lines.append("- No model was used: every claim is $0.")
    return "\n".join(lines) + "\n"
