"""Step 14b (T37): send the request for a missing photo or paper by itself, within limits.

The step reads a RequestView only (submission id and missing items); the yes/no gates it needs
(switch, decided, held, a flag open) are looked up by submission id, so no finding, flag text,
past claim, coverage or hold reaches it. The words are a fixed template; no model writes them.

For each missing item it decides once per job, and keeps the decision (`request_decisions`), so a
resumed job repeats it exactly. Then: record on the desk (claim_events + audit_log, through
app/services/storm_requests.py), then send through the runner's `send_once`. No retry is put
around the send. A send cut off between "about to send" and "sent" is `needs_check`: never
resent, shown to the adjuster. This week a "send" is a file in the local outbox.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.services import storm_requests
from app.storm_pipeline.config import Deps
from app.storm_pipeline.lookup import DeskUnavailable, claim_for_submission
from app.storm_pipeline.request_draft import ASKABLE, TEMPLATE, item_key
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import job_runner, report
from app.storm_pipeline.write import to_report

# The only requests the pipeline may send: one template per kind of missing item.
TEMPLATE_IDS = (
    ("photo-in-daylight", re.compile(r"^a photo of the [a-z ]+ in daylight$")),
    ("photo-that-shows", re.compile(r"^a photo that shows the [a-z ]+$")),
    ("photo-of-part", re.compile(r"^a photo of the [a-z ]+$")),
    ("clearer-photo", re.compile(r"^a clearer photo of the [a-z ]+$")),
    ("repair-paper", re.compile(r"^an estimate or invoice for the repair$")),
)
# Never in a request the pipeline sends: coverage, limits, payment, a decision, a suspicion.
NEVER = re.compile(
    r"\b(coverage|covered|deductible|limit|pay|paid|payment|settle\w*|approv\w*|den(y|ied)"
    r"|decision|decide\w*|fraud|flag\w*|suspic\w*|claim amount)\b",
    re.IGNORECASE,
)


# Gates that aren't limits: nothing can be recorded (no desk claim) or sending is off.
NOT_A_LIMIT = ("sending switched off", "no desk", "the claim isn't", "the desk can't")


class NotSendable(ValueError):
    """The text isn't exactly a template for an askable item, or holds a forbidden word."""


def template_id(item: str) -> str | None:
    if not ASKABLE.match(item):
        return None
    for tid, shape in TEMPLATE_IDS:
        if shape.match(item):
            return tid
    return None


def sendable_text(submission_id: str, item: str) -> tuple[str, str]:
    """(template id, the exact text) for an item, or NotSendable."""
    tid = template_id(item)
    if tid is None or NEVER.search(item):
        raise NotSendable(f"{item!r} is not an item the pipeline may ask for")
    text = TEMPLATE.format(submission_id=submission_id, item=item)
    if NEVER.search(text):
        raise NotSendable("the request text holds a word only an adjuster may use")
    return tid, text


def _open_flag(deps: Deps, claim: str) -> bool:
    view = report.claim_view(claim, db=deps.report_db)
    return any(
        f["kind"] == "fraud_flag" and f.get("status") != "rejected" for f in view["findings"]
    )


def claim_gate(deps: Deps, store: Store, claim: str) -> str | None:
    """Why nothing may be sent on this claim right now, or None."""
    if store.sending_switched_off():
        return "sending switched off by the storm lead"
    if deps.app_db is None:
        return "no desk to record it on"
    try:
        found = claim_for_submission(deps.app_db, claim)
    except DeskUnavailable:
        return "the desk can't be read"
    if found.status != "found":
        return "the claim isn't on the desk"
    if found.decided:
        return "the claim is decided"
    if store.active_hold(claim):
        return "the claim is held"
    if _open_flag(deps, claim):
        return "a flag is open; the request waits for the adjuster"
    return None


def _sends_status(deps: Deps, key: str) -> str | None:
    try:
        conn = sqlite3.connect(deps.report_db)
        try:
            row = conn.execute("SELECT status FROM storm_sends WHERE key = ?", (key,)).fetchone()
        finally:
            conn.close()
    except sqlite3.OperationalError:
        return None
    return row[0] if row else None


def item_gate(deps: Deps, store: Store, claim: str, key: str, now: datetime) -> str | None:
    """The limits (config.RequestLimits), in order. None = allowed."""
    limits = deps.request_limits
    local = now.astimezone(ZoneInfo(limits.timezone))
    if local.hour >= limits.quiet_from_hour or local.hour < limits.quiet_until_hour:
        return "quiet hours (8 PM to 8 AM); waits for the morning"
    sends = store.planned_sends(claim)
    if len(sends) >= limits.per_claim_total:
        return f"{limits.per_claim_total} requests on this claim already; an adjuster takes over"
    mine = [s for s in sends if s["item_key"] == key]
    if mine and now - datetime.fromisoformat(mine[-1]["at"]) < timedelta(
        hours=limits.same_item_hours
    ):
        return f"asked within {limits.same_item_hours} hours"
    today = [
        s
        for s in sends
        if datetime.fromisoformat(s["at"]).astimezone(local.tzinfo).date() == local.date()
    ]
    if len(today) >= limits.per_claim_per_day:
        return (
            "1 request already today"
            if limits.per_claim_per_day == 1
            else f"{limits.per_claim_per_day} requests already today"
        )
    return None


def _write_to_outbox(deps: Deps, send_key: str, text: str) -> dict:
    deps.outbox_dir.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", send_key) + ".txt"
    (deps.outbox_dir / name).write_text(text + "\n", encoding="utf-8")
    deps.hit("send_request:written")  # tests: a crash after the send, before it is marked sent
    return {"outbox": name}


def send_requests(view: dict, thread: str, deps: Deps) -> list[dict]:
    claim, missing = view["submission_id"], view.get("missing")
    if missing is None:  # a return job doesn't check the file: send nothing
        return []
    store = Store(deps.store_path)
    wanted = [i for i in missing if ASKABLE.match(i)]
    if not wanted:
        return []
    now = deps.clock()
    stopped = claim_gate(deps, store, claim)
    out = []
    for item in wanted:
        key = item_key(item)
        plan = store.plan(thread, claim, key)
        if plan is None:
            earlier = [s for s in store.planned_sends(claim) if s["item_key"] == key]
            unsure = [s for s in earlier if _sends_status(deps, s["send_key"]) == "pending"]
            if unsure:
                decision, send_key = "needs_check", unsure[-1]["send_key"]
            else:
                reason = stopped or item_gate(deps, store, claim, key, now)
                decision = f"held:{reason}" if reason else "send"
                send_key = f"{claim}:request:{key}:{len(earlier) + 1}" if not reason else None
            plan = store.save_plan(thread, claim, key, item, decision, send_key, now.isoformat())
            deps.hit("send_request:planned")  # tests: a crash after the plan, before the send
        elif (
            plan["decision"] == "send" and stopped and _sends_status(deps, plan["send_key"]) is None
        ):
            # A resumed job whose send never started: the claim may have been decided, held or
            # flagged, or sending switched off, since the plan. Check again; never send blind.
            plan = store.hold_unsent_plan(thread, claim, key, stopped, now.isoformat())
        out.append(_carry_out(deps, store, claim, thread, plan))
    return out


def _carry_out(deps: Deps, store: Store, claim: str, thread: str, plan: dict) -> dict:
    item, key, decision = plan["item"], plan["item_key"], plan["decision"]
    result = {"item": item, "decision": decision, "send_key": plan["send_key"]}
    if decision == "needs_check":
        _tell_adjuster(deps, claim, key, item)
        return {**result, "status": "needs_check"}
    tid, text = sendable_text(claim, item)
    if decision.startswith("held:"):
        rule = decision.split(":", 1)[1]
        if rule.startswith(NOT_A_LIMIT):  # the draft stays as T29 wrote it; nothing to record
            return {**result, "status": "held_back", "rule": rule}
        storm_requests.record(
            deps.app_db,
            storm_requests.RequestRecord(
                f"held:{thread}:{key}", claim, tid, item, "held_back", rule, plan["at"]
            ),
        )
        _page(deps, claim, key, f"Draft request, held back ({rule}); the adjuster sends it: {text}")
        return {**result, "status": "held_back", "rule": rule}
    # Record the attempt first (a locked desk raises here and nothing is sent), then send
    # once, then append a second row with what really happened. The first row is never edited.
    send_key = plan["send_key"]
    storm_requests.record(
        deps.app_db,
        storm_requests.RequestRecord(
            f"attempt:{send_key}", claim, tid, item, "send_requested", "within limits", plan["at"]
        ),
    )
    sent = job_runner.send_once(
        plan["send_key"],
        _write_to_outbox,
        deps,
        plan["send_key"],
        text,
        db=deps.report_db,
        claim=claim,
    )
    deps.hit("send_request:sent")  # tests: a crash after the send was marked sent
    outcome = "needs_check" if sent.status == "needs_check" else "sent"
    storm_requests.record(
        deps.app_db,
        storm_requests.RequestRecord(
            f"{outcome}:{send_key}",
            claim,
            tid,
            item,
            outcome,
            "within limits",
            deps.clock().isoformat(),
        ),
    )
    if sent.status == "needs_check":
        _tell_adjuster(deps, claim, key, item)
    else:
        store.put_draft(claim, key, item, text, "sent")
        _page(deps, claim, key, f"Request sent to the customer by the storm review: {text}")
    return {**result, "status": sent.status, "template_id": tid}


def _page(deps: Deps, claim: str, key: str, text: str) -> None:
    """The draft's line on the adjuster's page, updated with what happened to it."""
    row = {"id": f"draft:{key}", "kind": "evidence", "step": "send_request"}
    report.save_findings(
        claim, [to_report({**row, "text": text, "source": "send_request"})], db=deps.report_db
    )


def _tell_adjuster(deps: Deps, claim: str, key: str, item: str) -> None:
    report.save_findings(
        claim,
        [
            {
                "id": f"request-check:{key}",
                "kind": "evidence",
                "step": "send_request",
                "text": f"A request for {item} may or may not have gone out (a crash cut it off)."
                " Check before anything is sent again; it is not resent by itself.",
                "source": key,
            }
        ],
        db=deps.report_db,
    )
