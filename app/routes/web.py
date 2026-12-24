from __future__ import annotations

import json
import logging
import sqlite3
import threading
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.auth import (
    COOKIE_NAME,
    current_actor,
    is_person,
    require_actor,
    require_permission,
    verify_csrf,
)
from app.db import connect
from app.domain import ClaimStatus, DomainError, EvidenceStatus, Permission, Role
from app.legacy.coverage import CoverageView, UnknownCoverageShape, coverage_view
from app.modernization.claim_summary import search_notes, summarize_claim
from app.modernization.evidence_prompt import required_coverage_note
from app.modernization.missing_item import not_migrated_messages
from app.modernization.next_request import REFUSED, Suggestion, Unavailable, suggest_next_step
from app.modernization.next_step_note import NEXT_STEPS
from app.modernization.policy_search import LIMIT_SECTIONS
from app.routes.context import page_context
from app.services.next_step_audit import (
    CONTACT_REFUSED,
    NOT_ADJUSTER,
    NOTE_MAX,
    REASONS,
    ContactInNote,
    NotAdjuster,
    Refused,
    discard_notes,
    reason_counts,
    record_draft_discarded,
)

router = APIRouter()


def templates(request: Request):
    return request.app.state.templates


def redirect(path: str, *, notice: str = "", error: str = "") -> RedirectResponse:
    if notice:
        path = f"{path}?notice={quote(notice)}"
    if error:
        path = f"{path}?error={quote(error)}"
    return RedirectResponse(path, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/welcome", response_class=HTMLResponse)
def welcome(request: Request):
    if current_actor(request):
        return redirect("/")
    return templates(request).TemplateResponse(
        request, "welcome.html", page_context(request, title="Choose a role")
    )


@router.post("/session")
def set_session(request: Request, actor_id: str = Form(...)):
    repositories = request.app.state.repositories
    actor = repositories.get_actor(actor_id) if is_person(repositories, actor_id) else None
    if actor is None:  # unknown, or a system account: same answer
        raise HTTPException(status_code=400, detail="Unknown local role.")
    response = redirect("/", notice=f"Working as {actor.name}.")
    response.set_cookie(
        COOKIE_NAME,
        actor.id,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=60 * 60 * 8,
    )
    return response


@router.post("/session/clear")
def clear_session(request: Request, csrf: str = Form(...)):
    actor = require_actor(request)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    response = redirect("/welcome")
    response.delete_cookie(COOKIE_NAME)
    return response


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    actor = current_actor(request)
    if actor is None:
        return redirect("/welcome")
    data = request.app.state.repositories.dashboard()
    return templates(request).TemplateResponse(
        request,
        "dashboard.html",
        page_context(request, title="Open work", dashboard=data),
    )


@router.get("/policies", response_class=HTMLResponse)
def policies(request: Request, q: str = ""):
    require_permission(request, Permission.VIEW_POLICY)
    rows = request.app.state.repositories.list_policies(q)
    return templates(request).TemplateResponse(
        request,
        "policies.html",
        page_context(request, title="Policy register", policies=rows, query=q),
    )


@router.get("/policies/{policy_number}", response_class=HTMLResponse)
def policy_detail(request: Request, policy_number: str):
    require_permission(request, Permission.VIEW_POLICY)
    policy = request.app.state.repositories.get_policy(policy_number)
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found.")
    return templates(request).TemplateResponse(
        request,
        "policy_detail.html",
        page_context(request, title=policy_number, policy=policy),
    )


@router.get("/claims", response_class=HTMLResponse)
def claims(request: Request, q: str = "", status_filter: str = ""):
    require_permission(request, Permission.VIEW_CLAIM)
    rows = request.app.state.repositories.list_claims(q, status_filter)
    return templates(request).TemplateResponse(
        request,
        "claims.html",
        page_context(
            request,
            title="Claim register",
            claims=rows,
            query=q,
            status_filter=status_filter,
            claim_statuses=[item.value for item in ClaimStatus],
        ),
    )


@router.get("/claims/new", response_class=HTMLResponse)
def new_claim(request: Request, policy_number: str = ""):
    require_permission(request, Permission.CREATE_CLAIM)
    return _new_claim_page(request, {"policy_number": policy_number})


def _new_claim_page(request: Request, form: dict[str, str], *, error: str = ""):
    """The first-notice form. After a refusal it is shown again (422) with what was typed and
    the reason next to the form: nothing typed ever goes into a URL."""
    policies = [
        policy
        for policy in request.app.state.repositories.list_policies()
        if policy["status"] == "ACTIVE"  # an expired or cancelled policy can't take a new notice
    ]
    return templates(request).TemplateResponse(
        request,
        "claim_new.html",
        page_context(
            request,
            title="Record first notice",
            policies=policies,
            form=form,
            form_error=error,
        ),
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT if error else status.HTTP_200_OK,
    )


@router.post("/claims")
def create_claim(
    request: Request,
    policy_number: str = Form(...),
    incident_date: str = Form(...),
    loss_type: str = Form(...),
    summary: str = Form(...),
    location: str = Form(...),
    csrf: str = Form(...),
):
    actor = require_permission(request, Permission.CREATE_CLAIM)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    try:
        claim_number = request.app.state.claim_service.create_claim(
            actor=actor,
            policy_number=policy_number,
            incident_date=incident_date,
            loss_type=loss_type,
            summary=summary,
            location=location,
        )
    except DomainError as exc:
        typed = {
            "policy_number": policy_number,
            "incident_date": incident_date,
            "loss_type": loss_type,
            "summary": summary,
            "location": location,
        }
        return _new_claim_page(request, typed, error=str(exc))
    return redirect(f"/claims/{claim_number}", notice="First notice recorded.")


@router.get("/claims/{claim_number}/policy/{document_id}", response_class=HTMLResponse)
def claim_policy_passage(request: Request, claim_number: str, document_id: str, seq: int = 0):
    require_permission(request, Permission.VIEW_CLAIM)
    claim = request.app.state.repositories.get_claim(claim_number)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    missing = required_coverage_note(claim["coverage_snapshot"])
    view = request.app.state.policy_search.open_passage(
        claim["policy_number"],
        date.fromisoformat(claim["incident_date"][:10]),
        document_id,
        seq,
        # a limit that never came over is never shown, not even from the document (250902)
        withhold_sections=LIMIT_SECTIONS if missing else (),
        note=missing or "",
    )
    if view is None:
        raise HTTPException(status_code=404, detail="Passage not found for this claim's policy.")
    return templates(request).TemplateResponse(
        request,
        "policy_passage.html",
        page_context(request, title=document_id, claim=claim, view=view),
    )


@router.get("/claims/{claim_number}", response_class=HTMLResponse)
def claim_detail(request: Request, claim_number: str, q: str = ""):
    return _claim_page(request, claim_number, q=q, pq="")


@router.post("/claims/{claim_number}/policy-search", response_class=HTMLResponse)
def claim_policy_search(
    request: Request, claim_number: str, pq: str = Form(""), csrf: str = Form(...)
):
    """POST, not GET: the question may hold personal details, so it never goes in a URL or log."""
    actor = require_permission(request, Permission.VIEW_CLAIM)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    return _claim_page(request, claim_number, q="", pq=pq)


def _claim_page(
    request: Request,
    claim_number: str,
    *,
    q: str,
    pq: str,
    decision_form: dict[str, str] | None = None,
    decision_error: str = "",
):
    actor = require_permission(request, Permission.VIEW_CLAIM)
    claim = request.app.state.repositories.get_claim(claim_number)
    if claim is None:
        raise HTTPException(status_code=404, detail=REFUSED)
    # Supervisors use the adjuster role until Dana names one (README question 7). Checked here
    # on the server; other roles never get a summary, AI or not.
    try:
        snapshot_view = coverage_view(claim["coverage_snapshot"])
    except UnknownCoverageShape:  # show the page; the coverage block says it can't be read
        snapshot_view = CoverageView(generation=0, lines=(), deductibles=())
    ai_summary = note_search = policy_search = next_step = None
    if actor.role is Role.ADJUSTER:
        state = request.app.state
        if pq.strip():
            missing = required_coverage_note(claim["coverage_snapshot"]) or ""
            policy_search = state.policy_search.search(
                claim["policy_number"],
                date.fromisoformat(claim["incident_date"][:10]),
                pq.strip()[:200],
                personal=(claim["holder_name"], claim["property_address"]),
                # a limit that never came over is never shown, not even from the document
                withhold_sections=LIMIT_SECTIONS if missing else (),
                note=missing,
            )
        ai_summary = summarize_claim(claim, state.ai_model, state.ai_spend, state.ai_cache)
        # The page shows the rules-only note: no model call (and no cost) on every page view.
        found = suggest_next_step(state.repositories, actor.id, claim_number)
        next_step = found if isinstance(found, (Suggestion, Unavailable)) else None
        if q.strip():
            note_search = search_notes(claim_number, q, state.retriever)
    try:
        current = ClaimStatus(claim["status"])
    except ValueError:  # unknown status: show the page and the manual-check warning, no actions
        transitions = []
    else:
        transitions = [item.value for item in request.app.state.allowed_transitions[current]]
    missing_coverage = [
        f"{line.label.lower()} limit" for line in snapshot_view.lines if line.amount_usd is None
    ] + [line.label.lower() for line in snapshot_view.deductibles if line.amount_usd is None]
    uw_request = (
        ", ".join(missing_coverage[:-1]) + " and " + missing_coverage[-1]
        if len(missing_coverage) > 1
        else "".join(missing_coverage)
    )
    mirror_diverged = (
        claim["policy_status"] != "ACTIVE"
        or json.loads(claim["policy_coverage_json"]) != claim["coverage_snapshot"]
    )
    return templates(request).TemplateResponse(
        request,
        "claim_detail.html",
        page_context(
            request,
            title=claim_number,
            claim=claim,
            snapshot_view=snapshot_view,
            mirror_diverged=mirror_diverged,
            ai_summary=ai_summary,
            next_step=next_step,
            next_actions=NEXT_STEPS,
            discard_reasons=REASONS,
            note_max=NOTE_MAX,
            # T23: the turn-down notes show here, on the claim's own page, and nowhere else.
            discard_notes=(
                discard_notes(request.app.state.repositories, claim["claim_number"])
                if actor.role is Role.ADJUSTER
                else []
            ),
            not_migrated=not_migrated_messages(claim["coverage_snapshot"]),
            uw_request=uw_request,
            note_search=note_search,
            policy_search=policy_search,
            transitions=transitions,
            evidence_statuses=[EvidenceStatus.VERIFIED.value, EvidenceStatus.REJECTED.value],
            decision_form=decision_form or {},
            decision_error=decision_error,
            # no decision form to show it next to (say, decided meanwhile): show it at the top
            **(
                {"error": decision_error}
                if decision_error and claim["status"] != ClaimStatus.READY_DECISION.value
                else {}
            ),
        ),
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT if decision_error else status.HTTP_200_OK,
    )


@router.post("/claims/{claim_number}/evidence")
def add_evidence(
    request: Request,
    claim_number: str,
    title: str = Form(...),
    category: str = Form(...),
    source: str = Form(...),
    body: str = Form(...),
    csrf: str = Form(...),
):
    actor = require_permission(request, Permission.ADD_EVIDENCE)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    try:
        request.app.state.evidence_service.add(
            actor=actor,
            claim_number=claim_number,
            title=title,
            category=category,
            source=source,
            body=body,
        )
    except DomainError as exc:
        return redirect(f"/claims/{claim_number}", error=str(exc))
    return redirect(f"/claims/{claim_number}", notice="Evidence record added.")


@router.post("/evidence/{evidence_number}/review")
def review_evidence(
    request: Request,
    evidence_number: str,
    review_status: str = Form(...),
    note: str = Form(...),
    csrf: str = Form(...),
):
    actor = require_permission(request, Permission.VERIFY_EVIDENCE)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    try:
        claim_number = request.app.state.evidence_service.review(
            actor=actor,
            evidence_number=evidence_number,
            status=EvidenceStatus(review_status),
            note=note,
        )
    except (DomainError, ValueError) as exc:
        evidence = request.app.state.repositories.get_evidence(evidence_number)
        target = f"/claims/{evidence['claim_number']}" if evidence else "/claims"
        return redirect(target, error=str(exc))
    return redirect(f"/claims/{claim_number}", notice="Evidence review recorded.")


@router.post("/claims/{claim_number}/transition")
def transition_claim(
    request: Request,
    claim_number: str,
    target: str = Form(...),
    note: str = Form(...),
    csrf: str = Form(...),
):
    actor = require_permission(request, Permission.TRANSITION_CLAIM)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    try:
        request.app.state.claim_service.transition(
            actor=actor,
            claim_number=claim_number,
            target=ClaimStatus(target),
            note=note,
        )
    except (DomainError, ValueError) as exc:
        return redirect(f"/claims/{claim_number}", error=str(exc))
    return redirect(f"/claims/{claim_number}", notice="Claim state updated.")


@router.post("/claims/{claim_number}/decision")
def decide_claim(
    request: Request,
    claim_number: str,
    decision: str = Form(...),
    reason: str = Form(...),
    csrf: str = Form(...),
    approved_amount: str = Form(""),
):
    actor = require_permission(request, Permission.DECIDE_CLAIM)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    try:
        request.app.state.claim_service.decide(
            actor=actor,
            claim_number=claim_number,
            decision=ClaimStatus(decision),
            reason=reason,
            approved_amount=approved_amount,
        )
    except (DomainError, ValueError) as exc:
        # Show the claim again with what was typed and the reason next to the form (422); the
        # rationale is never put in a URL.
        typed = {"decision": decision, "approved_amount": approved_amount, "reason": reason}
        return _claim_page(
            request, claim_number, q="", pq="", decision_form=typed, decision_error=str(exc)
        )
    return redirect(f"/claims/{claim_number}", notice="Human decision recorded.")


@router.get("/system", response_class=HTMLResponse)
def system_evidence(request: Request):
    require_permission(request, Permission.VIEW_SYSTEM)
    return templates(request).TemplateResponse(
        request,
        "system.html",
        page_context(
            request,
            title="System evidence",
            audit=request.app.state.repositories.list_audit(),
            discard_reason_counts=reason_counts(request.app.state.repositories),
            ai_today=request.app.state.ai_spend.today(),
            ai_on=request.app.state.ai_model is not None,
            tool_specs=request.app.state.tool_specs,
            operations=request.app.state.repositories.operations(),
        ),
    )


DRAFT_COLUMNS = """
    d.id, d.claim_number, d.proposed_json, d.status, d.reason, d.created_at, d.decided_at,
    d.reviewer_id, requester.name AS requester_name, reviewer.name AS reviewer_name,
    d.thread_id, d.interrupt_id, c.status AS claim_status
    FROM agent_drafts d
    LEFT JOIN claims c ON c.claim_number = d.claim_number
    JOIN actors requester ON requester.id = d.requester_id
    LEFT JOIN actors reviewer ON reviewer.id = d.reviewer_id
"""


def _draft_rows(request: Request) -> tuple[list[dict], list[dict]]:
    """Waiting and recently decided drafts, read from agent_drafts; no model is used."""
    with connect(request.app.state.settings.database_path) as connection:
        waiting = connection.execute(
            f"SELECT {DRAFT_COLUMNS} WHERE d.status = 'waiting' ORDER BY d.id"  # noqa: S608
        ).fetchall()
        decided = connection.execute(
            f"SELECT {DRAFT_COLUMNS} WHERE d.status IN ('approved', 'rejected')"  # noqa: S608
            " ORDER BY d.decided_at DESC, d.id DESC LIMIT 10"
        ).fetchall()

    from app.modernization.claim_review import checkpoint_path_for, paused_interrupt_ids

    checkpoints = checkpoint_path_for(request.app.state.settings.database_path)

    def view(row) -> dict:
        proposed = json.loads(row["proposed_json"])
        target = str(proposed.get("target_status", "")).replace("_", " ").capitalize()
        not_applied = row["status"] == "approved" and row["claim_status"] != proposed.get(
            "target_status"
        )
        # Only a run that is still paused can be finished; one that ended on a business
        # rule (say, missing verified evidence) is shown as not applied, with no button.
        paused = not_applied and row["interrupt_id"] in paused_interrupt_ids(
            checkpoints, row["thread_id"]
        )
        return {
            **dict(row),
            "change": f"Move to {target}",
            "proposed_reason": proposed.get("reason", ""),
            "unfinished": paused,
            "not_applied": not_applied and not paused,
        }

    return [view(row) for row in waiting], [view(row) for row in decided]


_DESK_LOCK = threading.Lock()


def _claim_desk(request: Request):
    """The claim desk, built the first time an adjuster decides (it needs the model)."""
    with _DESK_LOCK:  # concurrent first decisions share one desk and one checkpointer
        if request.app.state.claim_desk is None:
            from app.modernization.claim_review import ClaimDesk, checkpoint_path_for

            database_path = request.app.state.settings.database_path
            request.app.state.claim_desk = ClaimDesk(
                database_path, checkpoint_path_for(database_path)
            )
    return request.app.state.claim_desk


@router.get("/approvals", response_class=HTMLResponse)
def approvals(request: Request):
    require_permission(request, Permission.TRANSITION_CLAIM)
    waiting, decided = _draft_rows(request)
    return templates(request).TemplateResponse(
        request,
        "approvals.html",
        page_context(request, title="Agent approvals", waiting=waiting, decided=decided),
    )


@router.post("/approvals/{draft_id}")
def decide_draft(
    request: Request,
    draft_id: int,
    decision: str = Form(...),
    reason: str = Form(""),
    csrf: str = Form(...),
):
    actor = require_permission(request, Permission.TRANSITION_CLAIM)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    from app.modernization.claim_review import ReviewError

    if decision not in ("approve", "reject"):
        return redirect("/approvals", error="Choose approve or reject.")
    if decision == "reject" and not reason.strip():
        return redirect("/approvals", error="Give a reason to reject this change.")
    try:
        _claim_desk(request).review(
            draft_id=draft_id, reviewer_id=actor.id, decision=decision, reason=reason
        )
    except (ReviewError, DomainError) as exc:
        return redirect("/approvals", error=str(exc))
    except Exception:  # the model or checkpoint store failed
        logging.getLogger("loss_desk.approvals").exception("draft %s review failed", draft_id)
        with connect(request.app.state.settings.database_path) as connection:
            row = connection.execute(
                "SELECT status FROM agent_drafts WHERE id = ?", (draft_id,)
            ).fetchone()
        if row is not None and row["status"] != "waiting":
            return redirect(
                "/approvals",
                error="Your decision is saved, but the agent could not finish it. "
                "Use Finish under Recently decided to try again.",
            )
        return redirect(
            "/approvals", error="The agent is not available right now. Nothing was changed."
        )
    if decision == "reject":
        return redirect("/approvals", notice="Rejected. The claim was not changed.")
    draft = _claim_desk(request)._draft(draft_id)
    target = json.loads(draft["proposed_json"]).get("target_status")
    claim = request.app.state.repositories.get_claim(draft["claim_number"])
    if claim is not None and claim["status"] == target:
        return redirect("/approvals", notice=f"Approved. {draft['claim_number']} moved.")
    return redirect(
        "/approvals",
        error=f"Approved, but {draft['claim_number']} could not move; open the claim to check.",
    )


@router.post("/claims/{claim_number}/next-step/discard")
def discard_next_step(
    request: Request,
    claim_number: str,
    csrf: str = Form(...),
    reason: str = Form(""),
    note: str = Form(""),
):
    """T22: note in the audit log that the adjuster turned the suggested note down.

    Who comes from the sign-in; the missing items are worked out on the server. The draft text
    is never sent here or stored, and the claim is not changed. T23: the reason and the optional
    note come in the form body (never the URL); a bad reason or a long note gets the same refusal.
    """
    actor = require_actor(request)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    try:
        record_draft_discarded(request.app.state.repositories, actor.id, claim_number, reason, note)
    except ContactInNote:
        return JSONResponse({"recorded": False, "message": CONTACT_REFUSED}, status_code=422)
    except NotAdjuster:
        return JSONResponse({"recorded": False, "message": NOT_ADJUSTER}, status_code=403)
    except Refused:
        return JSONResponse({"recorded": False, "message": REFUSED}, status_code=404)
    except sqlite3.Error:
        # The desk couldn't write it: say so plainly, nothing about the request or the note.
        return JSONResponse(
            {"recorded": False, "message": "The desk couldn't note that right now. Try again."},
            status_code=503,
        )
    return JSONResponse({"recorded": True})
