"""Step 11: other claims on the policy, maker notices on the work, a policy that just started.

Claims are named by number, date, cause and location group only: never a status word, a
decision reason, a summary, an amount or a legacy reference. AS400-000000 is never matched.
A withdrawn notice, an empty batch or 000000 never counts. made_from is walked only when the
notice says it covers relabeled batches. Work done after the storm is skipped.
"""

from __future__ import annotations

from app.storm_pipeline import parts
from app.storm_pipeline.checks import finding, read_date

STEP = "history_checks"
UNKNOWN_BATCHES = ("", "000000")
OPEN_WINDOW_DAYS = 30
# product -> the location groups that product is part of
PRODUCT_GROUPS = {
    "roof shingles": {"roof"},
    "roof vent": {"roof"},
    "skylight unit": {"skylight"},
    "vinyl siding": {"outside wall"},
    "water supply connector": set(),  # plumbing: never a storm report's part
}


def _chain(batches: dict, batch_id: str) -> list[str]:
    chain, seen = [], set()
    while batch_id and batch_id not in UNKNOWN_BATCHES and batch_id not in seen:
        seen.add(batch_id)
        chain.append(batch_id)
        batch_id = (batches.get(batch_id) or {}).get("made_from", "")
    return chain


def notice_hits(files: dict, batch_id: str, group: str) -> list[tuple[str, list[str]]]:
    """(notice id, the batch chain walked to reach it) for active notices on this part's group."""
    batches = files["batches"]
    if batch_id in UNKNOWN_BATCHES or batch_id not in batches:
        return []
    if group not in PRODUCT_GROUPS.get(batches[batch_id]["product"], set()):
        return []
    by_batch: dict[str, list[str]] = {}
    for row in files["notice_batches"]:
        by_batch.setdefault(row["batch_id"], []).append(row["notice_id"])
    hits = []
    chain = _chain(batches, batch_id)
    for depth, step_batch in enumerate(chain):
        for notice_id in by_batch.get(step_batch, []):
            notice = files["notices"].get(notice_id) or {}
            if notice.get("status") != "ACTIVE":
                continue
            relabeled = "relabeled from it" in notice.get("subject", "").lower()
            if depth == 0 or relabeled:
                hits.append((notice_id, chain[: depth + 1]))
    return hits


def check(state: dict, files: dict, new_policy_days: int) -> list:
    version = state.get("evidence_version", "")
    group = state.get("location_group", "other")
    storm = read_date(state["storm_date"])
    out = []
    for past in state.get("past_claims", []):
        when = read_date(past["incident_date"])
        days = (storm - when).days if when else None
        about = f"{past['cause'].lower() or 'cause not given'}, {past['group']}"
        if past["open"] and days is not None and 0 < days <= OPEN_WINDOW_DAYS:
            same = parts.same_group(past["group"], group)
            lead = (
                "Open claim on the same policy and part"
                if same
                else "Another open claim on this policy"
            )
            out.append(
                finding(
                    f"open-claim:{past['claim_number']}",
                    "policy_note",
                    STEP,
                    f"{lead}: {past['claim_number']} ({about}), dated {past['incident_date']},"
                    f" {days} day{'s' if days != 1 else ''} before the storm.",
                    past["claim_number"],
                    version,
                )
            )
        elif not past["open"] and parts.same_group(past["group"], group):
            out.append(
                finding(
                    f"past-claim-same-part:{past['claim_number']}",
                    "policy_note",
                    STEP,
                    f"Past claim on the same policy and part: {past['claim_number']} ({about}),"
                    f" dated {past['incident_date']}. See that claim.",
                    past["claim_number"],
                    version,
                )
            )
    for work in state.get("work", []):
        done = read_date(work["done_on"])
        if done is None or done >= storm:
            continue
        for notice_id, chain in notice_hits(files, work["batch_id"], group):
            notice = files["notices"][notice_id]
            out.append(
                finding(
                    f"maker-notice:{work['work_id']}:{notice_id}",
                    "policy_note",
                    STEP,
                    f"Work {work['work_id']} ({work['done_on']}) used batch"
                    f" {' made from '.join(chain)}, named in active maker notice {notice_id}"
                    f" from {notice['maker']} ({notice['issued_on']}).",
                    work["work_id"],
                    version,
                )
            )
    started = read_date(state.get("policy_started"))
    if started is not None and 0 <= (storm - started).days <= new_policy_days:
        out.append(
            finding(
                "policy-new",
                "policy_note",
                STEP,
                f"The policy started on {started.isoformat()}, {(storm - started).days} days"
                " before the storm.",
                "policy",
                version,
            )
        )
    return out
