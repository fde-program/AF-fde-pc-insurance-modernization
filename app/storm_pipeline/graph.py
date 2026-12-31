"""The storm review graph (T27). build(checkpointer) is what the job runner calls.

Every route is an edge or a conditional edge here, never words in a model's reply. The
printed diagram is docs/week4/storm-graph.md (scripts/storm_graph.py writes it; a test checks
it matches). "Decided?" and "held?" are conditional edges, not nodes.
"""

from __future__ import annotations

import sqlite3
from functools import partial

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.storm_pipeline import complete as complete_mod
from app.storm_pipeline import (
    facts,
    holds,
    limits,
    parts,
    photo_look,
    photo_quality,
    photos,
    request_draft,
    send_request,
)
from app.storm_pipeline.checks import (
    history,
    instructions,
    papers,
    photo_facts,
    report_match,
    safety_first,
)
from app.storm_pipeline.config import STORM_DATE, Deps, deps_from_env
from app.storm_pipeline.lookup import (
    claim_for_submission,
    claim_record,
    desk_history,
    policy_on_file,
)
from app.storm_pipeline.state import NeedsPerson, PhotoLookTask, RequestView, StormReview
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import job_runner
from app.storm_pipeline.write import write

# A rejected finding can go back to these steps: plain code that reruns on the same facts.
RETURNABLE = (
    "photo_facts",
    "complete",
    "paper_checks",
    "history_checks",
    "instruction_check",
    "report_match",
)
LOOK_TEXT = {
    "shows_reported_damage": "shows the reported damage",
    "shows_part_no_damage": "shows the reported part with no damage visible",
    "shows_other_damage": "shows damage to something other than the reported part",
    "nothing_useful": "shows nothing useful for this report",
    "too_dark_or_blurred": "is too dark or blurred to show anything",
    "unclear": "is unclear; the adjuster looks",
}


def _steps(name: str) -> dict:
    return {"steps_ran": [name]}


def _is_return(state: dict) -> bool:
    return state.get("event_kind") == "return"


# ---- nodes ------------------------------------------------------------------------------------


def load(state: StormReview, deps: Deps) -> dict:
    deps.hit("load")
    sub = state["claim"]
    files = facts.storm_files(deps.fixtures)
    rep = facts.report_for(files, sub)
    out: dict = {**_steps("load"), "submission_id": sub, "storm_date": STORM_DATE}
    if rep is None:
        return {**out, "decided": False, "note": "not in the storm files; nothing to check"}
    claim_number = decided = None
    loaded = False
    if deps.app_db is not None:
        found = claim_for_submission(deps.app_db, sub)
        claim_number, decided = found.claim_number, found.decided
        loaded = found.status == "found"
    if decided:
        return {
            **out,
            "claim_number": claim_number,
            "decided": True,
            "note": "decided, nothing to check",
        }
    store = Store(deps.store_path)
    payload = state.get("payload") or {}
    as_of = store.as_of(sub, payload.get("as_of"))
    kind = state.get("event_kind")
    if kind == "photo" and payload.get("photo_id"):
        store.add_evidence(sub, "photo", payload["photo_id"])
    if kind == "reply":
        store.add_evidence(sub, "reply", payload.get("reply_id", ""))
        if payload.get("attach"):
            store.add_evidence(sub, "photo", payload["attach"])
    photo_ids = facts.report_photos(files, sub)
    photo_ids += sorted(store.evidence(sub, "photo") - set(photo_ids))
    listed = facts.agent_inputs(deps.masked_dir)
    refs = facts.photo_refs(files, photo_ids, facts.photo_facts(deps.photo_facts), listed)
    paper_list = facts.papers_on_file(files, sub, as_of)
    for reply_id in sorted(store.evidence(sub, "reply")):
        if reply_id in files["replies"]:
            paper_list.append(facts.reply_facts(reply_id, files["replies"][reply_id]))
    policy = rep.get("polNo", "")
    started = facts.policy_started(files, policy)
    lost_on = facts.loss_date(rep)  # T38: from the report, never created_at
    before = lost_on or STORM_DATE  # history is what came before the loss
    if deps.app_db is not None:
        rows, desk_started = desk_history(deps.app_db, policy, before)
        past = facts.past_claims_from_desk(rows)
        started = started or desk_started
    else:
        past = facts.past_claims_from_files(files, policy, before)
    policy_view = _policy_as_of_loss(deps, sub, policy, lost_on, loaded)
    version = facts.evidence_version(paper_list, refs)
    store.record_version(state.get("job_id"), sub, version)
    part = parts.reported_part(rep.get("lossLoc", ""), rep.get("lossDesc", ""))
    cached = []
    for ref in refs:
        hit = ref["masked_sha256"] and store.cached_look(ref["masked_sha256"], part)
        if hit:
            pid = ref["photo_id"]
            cached.append({**hit, "id": pid, "photo_id": pid, "cached": True})
    return {
        **out,
        "claim_number": claim_number,
        "decided": False,
        "report_words": parts.report_words(rep.get("lossDesc", "")),
        "report_safety": facts.safety_risk(rep.get("lossDesc", "")),
        "report_asks": facts.asks(rep.get("lossDesc", "")),
        "policy_started": started,
        "papers": paper_list,
        "money_elsewhere": facts.money_elsewhere(files, sub, as_of),
        "photos": refs,
        "past_claims": past,
        "work": facts.work_for(files, policy),
        "evidence_version": version,
        "photo_looks": cached,
        "loss_date": lost_on,
        "received_on": facts.received_on(files, sub),
        **policy_view,
    }


def _policy_note(key: str, text: str, about: str) -> dict:
    return photo_facts.finding(f"policy-note:{key}", "evidence", "load", text, about, "")


def _policy_as_of_loss(deps: Deps, sub: str, policy: str, lost_on, loaded: bool) -> dict:
    """T38: the policy as it stood on the loss date. Read again on every job."""
    out: dict = {
        "policy_document": facts.policy_document(policy, lost_on),
        "coverage": [],
        "findings": [],
        "needs_person": [],
    }
    if out["policy_document"]["document_id"] is None:
        out["findings"].append(
            _policy_note(
                "no-document",
                f"No policy document in force on {lost_on} was found; nothing is cited.",
                policy,
            )
        )
    if deps.app_db is None:
        return out
    record = claim_record(deps.app_db, sub) if loaded else None
    if record is not None:
        out["coverage"] = record.coverage  # the frozen snapshot, through coverage_view
        changed_on = (record.mirror_updated_at or "")[:10]
        if record.mirror_differs or (record.mirror_updated_at or "") > (record.created_at or ""):
            out["findings"].append(
                _policy_note(
                    "mirror-changed",
                    f"The policy mirror changed on {changed_on}; this claim uses the policy as it"
                    f" stood on {lost_on} (its frozen snapshot).",
                    policy,
                )
            )
        return out
    on_file = policy_on_file(deps.app_db, policy)
    if on_file and lost_on:
        in_term = on_file["effective_date"] <= lost_on <= on_file["expiry_date"]
        changed_after = (on_file["mirror_updated_at"] or "")[:10] > lost_on
        if not in_term:
            out["findings"].append(
                _policy_note(
                    "not-in-force",
                    f"The desk's copy of the policy doesn't show it in force on {lost_on};"
                    " the adjuster checks.",
                    policy,
                )
            )
        elif on_file["status"] != "ACTIVE" and changed_after and not loaded:
            out["needs_person"].append(
                NeedsPerson(
                    id="policy-after-loss",
                    text="Needs a person: policy cancelled after the loss date; the bridge"
                    " checks today's mirror.",
                )
            )
    return out


def hold_check(state: StormReview, deps: Deps) -> dict:
    deps.hit("hold_check")
    out = _steps("hold_check")
    try:
        hold = Store(deps.store_path).active_hold(state["claim"])
    except (sqlite3.Error, OSError):
        return {**out, "held": True, "note": "the holds store can't be read; treated as held"}
    if hold:
        return {**out, "held": True, "note": f"held by {hold['set_by']}"}
    if _is_return(state):
        step = (state.get("payload") or {}).get("step")
        if step not in RETURNABLE:
            out["needs_person"] = [
                NeedsPerson(
                    id=f"return:{step}",
                    text=f"A finding from {step} was sent back; that step can't rework it, so"
                    " it stays with the adjuster.",
                )
            ]
    return {**out, "held": False}


def photo_gate(state: StormReview, deps: Deps) -> dict:
    deps.hit("photo_gate")
    version = state.get("evidence_version", "")
    held_back, found = [], []
    ran = photos.masking_ran(deps.masked_dir)
    for ref in state.get("photos", []):
        if ran and photos.gate(ref["photo_id"], ref["masked_sha256"], deps.masked_dir):
            continue
        held_back.append(ref["photo_id"])
        if ran:
            found.append(
                photo_facts.finding(
                    f"photo-not-masked:{ref['photo_id']}",
                    "evidence",
                    "photo_gate",
                    f"{ref['photo_id']} is not checked for private details. It stays with the"
                    " adjuster and no AI looks at it.",
                    ref["photo_id"],
                    version,
                )
            )
    if not ran and state.get("photos"):
        found.append(
            photo_facts.finding(
                "photos-not-masked",
                "evidence",
                "photo_gate",
                "The photos weren't masked yet. No photo goes to the AI; the claim is checked"
                " with code only.",
                "photos",
                version,
            )
        )
    return {**_steps("photo_gate"), "unmasked": held_back, "findings": found}


def reported_part(state: StormReview, deps: Deps) -> dict:
    deps.hit("reported_part")
    rep = facts.report_for(facts.storm_files(deps.fixtures), state["claim"]) or {}
    location = rep.get("lossLoc", "")
    part = parts.reported_part(location, rep.get("lossDesc", ""))
    return {
        **_steps("reported_part"),
        "reported_part": part,
        "location_group": parts.location_group(location) if part != "other" else "other",
        "part_phrase": parts.part_phrase(location, part),
    }


def _to_look(state: dict) -> list[str]:
    """Gated photos with no label yet, in order."""
    labelled = {look["photo_id"] for look in state.get("photo_looks", [])}
    held = set(state.get("unmasked") or [])
    return [
        p["photo_id"]
        for p in state.get("photos", [])
        if p["photo_id"] not in labelled and p["photo_id"] not in held and p["masked_sha256"]
    ]


def _quality_result(sha: str, pid: str, failed: photo_quality.Failed) -> dict:
    labels = {
        "view": photo_quality.VIEW.get(failed.code, "nothing_useful"),
        "long_standing_signs": "unclear",
        "stories": "unclear",
        "wall": "unclear",
    }
    return photo_look.result(sha, pid, labels, "none", why_not=failed.reason)


def _quality_finding(pid: str, reason: str, version: str) -> dict:
    if reason == photo_quality.REASONS["too_dark"]:
        return photo_facts.dark_finding(pid, version)  # the id T28 to T30 already use
    return photo_facts.finding(
        f"photo-quality:{pid}",
        "evidence",
        "photo_facts",
        f"{pid}: {reason} (checked by code on the masked copy, no AI call).",
        pid,
        version,
    )


def photo_facts_node(state: StormReview, deps: Deps) -> dict:
    deps.hit("photo_facts")
    version = state.get("evidence_version", "")
    found = photo_facts.check(state)
    store = Store(deps.store_path)
    shas = {p["photo_id"]: p["masked_sha256"] for p in state.get("photos", [])}
    judged = []
    for look in state.get("photo_looks", []):
        if photo_quality.code_judged(look):
            found.append(
                _quality_finding(look["photo_id"], photo_quality.code_reason(look), version)
            )
    first_with: dict[str, str] = {}  # masked hash -> the first photo on this claim with it
    for p in state.get("photos", []):
        if p["masked_sha256"]:
            first_with.setdefault(p["masked_sha256"], p["photo_id"])
    for pid in _to_look(state):
        if first_with.get(shas[pid]) not in (pid, None):  # the same picture twice on one claim
            failed = photo_quality.same_picture(first_with[shas[pid]])
            judged.append(_quality_result(shas[pid], pid, failed))
            found.append(_quality_finding(pid, failed.reason, version))
            continue  # not cached: "the same as X" belongs to this claim only
        try:
            checked = photos.load_for_model(pid, deps.masked_dir, shas[pid])
        except (photos.NotAllowedForAgent, FileNotFoundError):
            continue
        failed = photo_quality.check(checked.data)
        if failed:
            result = _quality_result(shas[pid], pid, failed)
            store.save_look(state.get("reported_part", "other"), result)
            judged.append(result)
            found.append(_quality_finding(pid, failed.reason, version))
    left = _to_look({**state, "photo_looks": state.get("photo_looks", []) + judged})
    over = left[deps.limits.photos_per_run :]
    return {**_steps("photo_facts"), "findings": found, "photo_looks": judged, "over_cap": over}


def route_photos(state: StormReview, deps: Deps):
    if _is_return(state):
        return "write_findings"
    over = set(state.get("over_cap") or [])
    shas = {p["photo_id"]: p["masked_sha256"] for p in state.get("photos", [])}
    # One look per distinct masked copy: photos with identical bytes share one call, and each
    # photo id still gets its own result and finding.
    by_sha: dict[str, list[str]] = {}
    for pid in _to_look(state):
        if pid not in over:
            by_sha.setdefault(shas[pid], []).append(pid)
    sends = [
        Send(
            "photo_look",
            PhotoLookTask(
                request={
                    "photo_id": pids[0],
                    "masked_sha256": sha,
                    "reported_part": state.get("reported_part", "other"),
                    "tier": "cheap",
                    "tokens_left": deps.limits.tokens_per_claim,
                    "same_bytes": pids[1:],
                },
                claim=state["claim"],
                job_id=state.get("job_id"),
            ),
        )
        for sha, pids in by_sha.items()
    ]
    return sends or "complete"


def _look_finding(result: dict, part: str, version: str) -> dict:
    pid = result["photo_id"]
    if result["view"] == "not_looked_at":
        text = f"{pid}: {photo_look.NOT_LOOKED} ({result['why_not']})."
    else:
        look = "AI second look" if result.get("tier") == "strong" else "AI look"
        text = f"{pid} {LOOK_TEXT[result['view']]} (reported part: {part}; {look})."
        if result["long_standing_signs"] == "yes":
            text += " It shows signs that look older than the storm (shown as a fact)."
    return photo_facts.finding(f"photo-look:{pid}", "evidence", "photo_look", text, pid, version)


NOT_CHECKED = "labels not yet checked on known answers"
PERSON_REASONS = {  # why_not -> (needs-person id prefix, words for the adjuster)
    "model error": ("model-error", "the model call failed"),
    "reply discarded": ("reply-discarded", "the model's answer couldn't be used"),
    NOT_CHECKED: ("labels-not-checked", "its labels aren't checked on known answers yet"),
}


def _report_to_runner(
    store: Store, deps: Deps, claim: str, pid: str, job_id, metered: bool = False
) -> None:
    """Tell the runner's per-claim meter about every answered call on this photo it hasn't
    heard of yet, including one cut off by a crash right after it was recorded. A reply with
    no token count is told as its charge, so the runner's cap never undercounts."""
    for row in store.unreported(claim, pid):
        if row["outcome"] not in ("ok", "discarded"):
            continue
        if deps.record_runner_usage and not metered:
            known = row["tokens_in"] is not None and row["tokens_out"] is not None
            job_runner.record_usage(
                claim,
                row["tokens_in"] if known else row["charged"] or 0,
                row["tokens_out"] if known else 0,
                row["model"],
                job_id,
                db=deps.report_db,
            )
        store.mark_reported(row["id"])


def _needs_for(result: dict) -> list[NeedsPerson]:
    pid = result["photo_id"]
    if result["view"] == "unclear":
        return [NeedsPerson(id=f"unclear:{pid}", text=f"Needs a person: {pid} is unclear.")]
    if result["view"] == "not_looked_at" and result["why_not"] in PERSON_REASONS:
        key, why = PERSON_REASONS[result["why_not"]]
        return [
            NeedsPerson(
                id=f"{key}:{pid}",
                text=f"Needs a person: {pid} wasn't looked at by the AI ({why}).",
            )
        ]
    return []


def photo_look_node(task: PhotoLookTask, deps: Deps) -> dict:
    deps.hit("photo_look")
    req, claim = task["request"], task["claim"]
    pid, sha, part = req["photo_id"], req["masked_sha256"], req["reported_part"]
    store = Store(deps.store_path)
    out = {"steps_ran": [f"photo_look:{pid}"], "tokens_used": 0, "model_calls": 0}

    def done(result: dict) -> dict:
        twins = [
            {**result, "id": other, "photo_id": other, "cached": True}
            for other in req.get("same_bytes") or []
        ]
        looks = [result, *twins]
        return {
            **out,
            "photo_looks": looks,
            "findings": [_look_finding(r, part, "") for r in looks],
            "needs_person": [n for r in looks for n in _needs_for(r)],
        }

    # A look saved by an earlier try of this step (a crash after the call) is used as it is:
    # the photo is never sent twice and its tokens are never charged twice.
    cached = store.cached_look(sha, part)
    if cached:
        _report_to_runner(store, deps, claim, pid, task.get("job_id"))  # if a crash cut it off
        return done({**cached, "id": pid, "photo_id": pid, "cached": True})
    model = deps.model
    if model is None or holds.model_switched_off(store):
        return done(photo_look.result(sha, pid, None, "none", why_not="model off"))
    if not photo_look.labels_checked(deps.trust_file):
        # No paid call whose answer would be thrown away: until the known-answer run writes
        # the trust file, the photo goes to a person with no call.
        return done(photo_look.result(sha, pid, None, "none", why_not=NOT_CHECKED))
    call = {"claim": claim, "job_id": task.get("job_id"), "step": "photo_look", "photo_id": pid}
    untrusted = photo_look.untrusted_views(deps.trust_file)
    second = deps.second_model

    second_call = {**call, "step": "photo_look:second"}
    escalated: dict = {}  # the first model's labels, for the second look to agree with

    def record(one_model, reply, charged, outcome: str, result: dict | None) -> None:
        row = second_call if one_model is second and one_model is not model else call
        tokens = {"tokens_in": reply.tokens_in, "tokens_out": reply.tokens_out}
        if result is None:  # the first look, not the last word: a call row, nothing cached
            store.record_call(
                **row, model=one_model.name, **tokens, outcome=outcome, charged=charged
            )
        else:
            store.record_look(
                part,
                result,
                **row,
                model=one_model.name,
                **tokens,
                outcome=outcome,
                charged=charged,
            )

    def first_reply(reply, charged):
        labels = photo_look.parse_reply(reply.text)
        if labels is None:
            result = photo_look.result(
                sha,
                pid,
                None,
                "cheap",
                reply.tokens_in,
                reply.tokens_out,
                why_not="reply discarded",
            )
            record(model, reply, charged, "discarded", result)  # cached: a crash doesn't repeat it
            return result
        if not photo_look.needs_second_look(labels, untrusted):
            result = photo_look.result(sha, pid, labels, "cheap", reply.tokens_in, reply.tokens_out)
            record(model, reply, charged, "ok", result)
            return result
        if second is None:  # not sure, and no second look: straight to a person
            unsure = {**labels, "view": "unclear"}
            result = photo_look.result(sha, pid, unsure, "cheap", reply.tokens_in, reply.tokens_out)
            record(model, reply, charged, "ok", result)
            return result
        record(model, reply, charged, "ok", None)
        return {"escalate": labels, "tokens_in": reply.tokens_in, "tokens_out": reply.tokens_out}

    def second_reply(reply, charged):
        labels = photo_look.parse_reply(reply.text)
        if labels is None:
            result = photo_look.result(
                sha,
                pid,
                None,
                "strong",
                reply.tokens_in,
                reply.tokens_out,
                why_not="reply discarded",
            )
            record(second, reply, charged, "discarded", result)
            return result
        if not photo_look.settled_by_second_look(labels, escalated["labels"], untrusted):
            labels = {**labels, "view": "unclear"}  # both models unsure: a person looks
        result = photo_look.result(sha, pid, labels, "strong", reply.tokens_in, reply.tokens_out)
        record(second, reply, charged, "ok", result)
        return result

    first, why = _look_with_retry(store, deps, model, call, claim, pid, sha, part, out, first_reply)
    if first is None:
        tier = "cheap" if why == "timed out twice" else "none"
        return done(photo_look.result(sha, pid, None, tier, None, None, why_not=why))
    if "escalate" in first:
        escalated["labels"] = first["escalate"]
        deps.hit("photo_look:second")
        result, why = _look_with_retry(
            store,
            deps,
            second,
            second_call,
            claim,
            pid,
            sha,
            part,
            out,
            second_reply,
        )
        if result is None:  # the second look failed: the first wasn't sure, so a person looks
            unsure = {**first["escalate"], "view": "unclear"}
            result = photo_look.result(
                sha,
                pid,
                unsure,
                "cheap",
                first["tokens_in"],
                first["tokens_out"],
                why_not=f"second look: {why}",
            )
            store.save_look(part, result)  # neither call is made again on a rerun
        first = result
    deps.hit("photo_look:recorded")
    _report_to_runner(
        store, deps, claim, pid, task.get("job_id"), getattr(model, "metered_by_runner", False)
    )
    return done(first)


def _look_with_retry(store, deps, model, call, claim, pid, sha, part, out, on_reply):
    """One model's look at one photo, with the graph's own retry (Limits.model_tries).

    on_reply(reply, charged) records the call while its tokens are still reserved and returns
    what the step keeps. Returns (that, "") or (None, the reason no answer came back).
    """
    for _ in range(deps.limits.model_tries):
        reserved = store.reserve(
            claim, deps.limits.tokens_per_claim, deps.limits.tokens_per_look_estimate
        )
        if reserved is None:
            return None, "over budget"
        try:  # the reservation is held until the call is recorded, then always released
            try:
                checked = photos.load_for_model(pid, deps.masked_dir, sha)
                reply = model.look(photo_look.prompt_for(part), checked.data, checked.media_type)
            except photos.NotAllowedForAgent:
                return None, "not masked"
            except photo_look.TransientModelError:
                out["model_calls"] += 1
                # No reply and no token count: charged at the reservation, never as free.
                store.record_call(**call, model=model.name, outcome="timeout", charged=reserved)
                continue
            except Exception as error:  # no key, access denied, bad request, anything else
                out["model_calls"] += 1
                store.record_call(
                    **call, model=model.name, outcome=f"error:{type(error).__name__}", charged=0
                )
                return None, "model error"
            out["model_calls"] += 1
            known = reply.tokens_in is not None and reply.tokens_out is not None
            charged = reply.tokens_in + reply.tokens_out if known else reserved
            out["tokens_used"] += charged
            return on_reply(reply, charged), ""
        finally:
            store.release(claim, reserved)
    return None, "timed out twice"


def complete_node(state: StormReview, deps: Deps) -> dict:
    deps.hit("complete")
    items, found = complete_mod.check(state)
    version = state.get("evidence_version", "")
    found = found + [
        photo_facts.finding(
            f"photo-route:{pid}", "evidence", "complete", f"{pid} {line}.", pid, version
        )
        for pid, line in photo_quality.route_lines(state)
    ]
    return {**_steps("complete"), "missing": items, "findings": found}


def paper_checks(state: StormReview, deps: Deps) -> dict:
    deps.hit("paper_checks")
    return {**_steps("paper_checks"), "findings": papers.check(state)}


def history_checks(state: StormReview, deps: Deps) -> dict:
    deps.hit("history_checks")
    files = facts.storm_files(deps.fixtures)
    found = history.check(state, files, deps.limits.new_policy_days)
    return {**_steps("history_checks"), "findings": found}


def instruction_check(state: StormReview, deps: Deps) -> dict:
    deps.hit("instruction_check")
    found = instructions.check(state) + safety_first.check(state)
    return {**_steps("instruction_check"), "findings": found}


def report_match_node(state: StormReview, deps: Deps) -> dict:
    deps.hit("report_match")
    return {**_steps("report_match"), "findings": report_match.check(state)}


def limits_node(state: StormReview, deps: Deps) -> dict:
    deps.hit("limits")
    return {**_steps("limits"), "needs_person": limits.reasons(state, deps.limits)}


def route_limits(state: StormReview) -> str:
    return "needs_person" if state.get("needs_person") else "request_draft"


def needs_person(state: StormReview, deps: Deps) -> dict:
    deps.hit("needs_person")
    version = state.get("evidence_version", "")
    found = [
        photo_facts.finding(
            f"needs-person:{n['id']}",
            "evidence",
            "needs_person",
            n["text"],
            n["id"].split(":", 1)[-1],
            version,
        )
        for n in state.get("needs_person", [])
    ]
    return {**_steps("needs_person"), "findings": found}


def request_draft_node(view: RequestView, deps: Deps) -> dict:
    deps.hit("request_draft")
    drafts = request_draft.drafts_for(Store(deps.store_path), view)
    return {**_steps("request_draft"), "drafts": drafts}


def customer_words(reply: dict, reply_id: str | None, job_id: int) -> dict:
    """The customer's reply for the adjuster, labelled as their own words and in quotes.

    It is a timeline line, never a finding, so no generated text carries it. The client's page
    escapes timeline text and has no quote-block style (tools/storm is not ours to edit), so the
    quote is marked in the text itself: a label, then the words inside quotation marks.
    """
    words = " ".join(str(reply.get("text", "")).split())
    return {
        "at": f"job {job_id:06d}",
        "text": "Customer's own words, quoted as sent (not checked, not a finding):"
        f" \u201c{words}\u201d",
        "source": f"customer reply {reply_id}",
    }


def write_findings(state: StormReview, deps: Deps) -> dict:
    deps.hit("write_findings")
    claim = state["claim"]
    version = state.get("evidence_version", "")
    found = [
        {**f, "evidence_version": f.get("evidence_version") or version}
        for f in state.get("findings", [])
    ]
    count = write(claim, found, state.get("drafts", []), deps.report_db, deps.hit)
    from app.storm_pipeline.tools import report

    gated = [
        p["photo_id"]
        for p in state.get("photos", [])
        if p["photo_id"] not in set(state.get("unmasked") or [])
    ]
    report.add_photos(claim, gated, db=deps.report_db)
    event = state.get("event_kind", "event")
    lines = [
        {
            "at": f"job {state.get('job_id', 0):06d}",
            "text": f"Background check ({event}) on evidence version {version}:"
            f" {count} findings written.",
            "source": "storm review",
        }
    ]
    payload = state.get("payload") or {}
    if event == "reply":
        reply = facts.storm_files(deps.fixtures)["replies"].get(payload.get("reply_id", ""))
        if reply:
            lines.append(customer_words(reply, payload.get("reply_id"), state.get("job_id", 0)))
    report.add_timeline(claim, lines, db=deps.report_db)
    return _steps("write_findings")


def send_request_node(view: RequestView, config: RunnableConfig, deps: Deps) -> dict:
    """T37: after the findings are written, send each missing-item request within limits."""
    deps.hit("send_request")
    thread = (config.get("configurable") or {}).get("thread_id") or "no-thread"
    return {**_steps("send_request"), "sends": send_request.send_requests(view, thread, deps)}


# ---- routes -----------------------------------------------------------------------------------


def route_load(state: StormReview) -> str:
    return END if state.get("decided") or state.get("note") else "hold_check"


def route_hold(state: StormReview) -> str:
    if state.get("held"):
        return END
    if _is_return(state):
        step = (state.get("payload") or {}).get("step")
        return step if step in RETURNABLE else "needs_person"
    return "photo_gate"


def _next_or_write(nxt: str):
    def route(state: StormReview) -> str:
        return "write_findings" if _is_return(state) else nxt

    route.__name__ = f"to_{nxt}"
    return route


CHAIN = (
    ("complete", "paper_checks"),
    ("paper_checks", "history_checks"),
    ("history_checks", "instruction_check"),
    ("instruction_check", "report_match"),
    ("report_match", "limits"),
)


def builder(deps: Deps | None = None) -> StateGraph:
    deps = deps or deps_from_env()
    g = StateGraph(StormReview)
    # No node retry on load: it writes (as-of date, evidence seen, version). A locked desk
    # raises DeskUnavailable and the runner tries the whole job again later.
    g.add_node("load", partial(load, deps=deps))
    g.add_node("hold_check", partial(hold_check, deps=deps))
    g.add_node("photo_gate", partial(photo_gate, deps=deps))
    g.add_node("reported_part", partial(reported_part, deps=deps))
    g.add_node("photo_facts", partial(photo_facts_node, deps=deps))
    g.add_node("photo_look", partial(photo_look_node, deps=deps), input_schema=PhotoLookTask)
    g.add_node("complete", partial(complete_node, deps=deps))
    g.add_node("paper_checks", partial(paper_checks, deps=deps))
    g.add_node("history_checks", partial(history_checks, deps=deps))
    g.add_node("instruction_check", partial(instruction_check, deps=deps))
    g.add_node("report_match", partial(report_match_node, deps=deps))
    g.add_node("limits", partial(limits_node, deps=deps))
    g.add_node("needs_person", partial(needs_person, deps=deps))
    g.add_node("request_draft", partial(request_draft_node, deps=deps), input_schema=RequestView)
    g.add_node("write_findings", partial(write_findings, deps=deps))
    g.add_node("send_request", partial(send_request_node, deps=deps), input_schema=RequestView)

    g.add_edge(START, "load")
    g.add_conditional_edges("load", route_load, ["hold_check", END])
    g.add_conditional_edges(
        "hold_check", route_hold, ["photo_gate", *RETURNABLE, "needs_person", END]
    )
    g.add_edge("photo_gate", "reported_part")
    g.add_edge("reported_part", "photo_facts")
    g.add_conditional_edges(
        "photo_facts",
        partial(route_photos, deps=deps),
        ["photo_look", "complete", "write_findings"],
    )
    g.add_edge("photo_look", "complete")
    for here, nxt in CHAIN:
        g.add_conditional_edges(here, _next_or_write(nxt), [nxt, "write_findings"])
    g.add_conditional_edges("limits", route_limits, ["needs_person", "request_draft"])
    g.add_edge("needs_person", "request_draft")
    g.add_edge("request_draft", "write_findings")
    g.add_edge("write_findings", "send_request")
    g.add_edge("send_request", END)
    return g


def compile_graph(graph: StateGraph, checkpointer, deps: Deps):
    """Compile with the limits set on the graph itself, so they hold however it is invoked."""
    return graph.compile(checkpointer=checkpointer).with_config(
        recursion_limit=deps.limits.recursion_limit,
        max_concurrency=deps.limits.max_concurrency,
    )


def build(checkpointer=None, deps: Deps | None = None):
    """What the runner calls: `JobRunner(lambda saver: build(saver, deps))`."""
    deps = deps or deps_from_env()
    return compile_graph(builder(deps), checkpointer, deps)
