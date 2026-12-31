"""T29 wording (Bea, 30 Dec): the missing repair paper reads "a repair estimate or an invoice"."""

from __future__ import annotations

from app.storm_pipeline import complete, request_draft, send_request

WORDING = "a repair estimate or an invoice"


def _state(*paper_kinds: str) -> dict:
    return {
        "reported_part": "other",
        "photos": [],
        "photo_looks": [],
        "papers": [{"kind": kind} for kind in paper_kinds],
    }


def test_neither_paper_lists_the_ticket_wording_as_one_item():
    assert complete.missing_items(_state()) == [WORDING]


def test_an_estimate_or_an_invoice_alone_means_no_paper_is_missing():
    assert WORDING not in complete.missing_items(_state("estimate"))
    assert WORDING not in complete.missing_items(_state("invoice"))


def test_the_ticket_wording_is_a_template_the_pipeline_may_send():
    assert request_draft.ASKABLE.match(WORDING)
    assert send_request.template_id(WORDING) == "repair-paper"
    text = request_draft.TEMPLATE.format(submission_id="RB-7802", item=WORDING)
    assert f"could you send us {WORDING}?" in text


def test_the_old_wording_is_no_longer_a_template():
    assert send_request.template_id("an estimate or invoice for the repair") is None
