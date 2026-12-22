from __future__ import annotations

import json
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.auth import (
    COOKIE_NAME,
    current_actor,
    require_actor,
    require_permission,
    verify_csrf,
)
from app.domain import ClaimStatus, DomainError, EvidenceStatus, Permission, Role
from app.legacy.coverage import coverage_view
from app.modernization.claim_summary import search_notes, summarize_claim
from app.modernization.evidence_prompt import required_coverage_note
from app.modernization.missing_item import not_migrated_messages
from app.modernization.next_request import REFUSED, Suggestion, Unavailable, suggest_next_step
from app.modernization.next_step_note import NEXT_STEPS
from app.modernization.policy_search import LIMIT_SECTIONS
from app.routes.context import page_context
from app.services.next_step_audit import Refused, record_draft_discarded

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
    actor = request.app.state.repositories.get_actor(actor_id)
    if actor is None:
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
    policy = request.app.state.repositories.get_policy(policy_number) if policy_number else None
    return templates(request).TemplateResponse(
        request,
        "claim_new.html",
        page_context(
            request,
            title="Record first notice",
            selected_policy=policy,
            policies=request.app.state.repositories.list_policies(),
        ),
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
        return redirect("/claims/new", error=str(exc))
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


def _claim_page(request: Request, claim_number: str, *, q: str, pq: str):
    actor = require_permission(request, Permission.VIEW_CLAIM)
    claim = request.app.state.repositories.get_claim(claim_number)
    if claim is None:
        raise HTTPException(status_code=404, detail=REFUSED)
    # Supervisors use the adjuster role until Dana names one (README question 7). Checked here
    # on the server; other roles never get a summary, AI or not.
    snapshot_view = coverage_view(claim["coverage_snapshot"])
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
            not_migrated=not_migrated_messages(claim["coverage_snapshot"]),
            uw_request=uw_request,
            note_search=note_search,
            policy_search=policy_search,
            transitions=transitions,
            evidence_statuses=[EvidenceStatus.VERIFIED.value, EvidenceStatus.REJECTED.value],
        ),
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
        return redirect(f"/claims/{claim_number}", error=str(exc))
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
            tool_specs=request.app.state.tool_specs,
            operations=request.app.state.repositories.operations(),
        ),
    )


@router.post("/claims/{claim_number}/next-step/discard")
def discard_next_step(request: Request, claim_number: str, csrf: str = Form(...)):
    """T22: note in the audit log that the adjuster turned the suggested note down.

    Who comes from the sign-in; the missing items are worked out on the server. The draft text
    is never sent here or stored, and the claim is not changed.
    """
    actor = require_actor(request)
    verify_csrf(request.app.state.settings.session_secret, actor.id, csrf)
    try:
        record_draft_discarded(request.app.state.repositories, actor.id, claim_number)
    except Refused as refused:
        return JSONResponse({"recorded": False, "message": str(refused)}, status_code=404)
    return JSONResponse({"recorded": True})
