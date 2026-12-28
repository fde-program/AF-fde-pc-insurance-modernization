"""T31: plain-code flags, each with its source, and the rows that must not flag.

One replay of the 40 practice claims (plus the T31 rows from the full set) with the desk's
claims loaded and a fake photo model; every test reads that run's findings and steps_ran.
"""

from __future__ import annotations

import hashlib
import sqlite3

import pytest

from app.modernization.evidence_prompt import DECISION_WORDS
from app.storm_pipeline import facts
from app.storm_pipeline.checks import papers
from tests.storm_support import (
    FIRST_12,
    FakeModel,
    copy_db,
    findings,
    make_deps,
    mask_into,
    queue_report,
    run,
)

CLAIMS = [f"RB-78{n:02d}" for n in range(1, 41)] + [f"RB-784{n}" for n in range(1, 7)]


# T37: the only desk rows the storm review may add are its request records (and its system
# account); every other table, claims and evidence included, must stay byte for byte the same.
REQUEST_RECORD_TABLES = {"audit_log", "claim_events", "actors", "sqlite_sequence"}


def _desk_print(db) -> str:
    with sqlite3.connect(db) as conn:
        rows = []
        for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            if table in REQUEST_RECORD_TABLES:
                continue
            rows += [repr(r) for r in conn.execute(f'SELECT * FROM "{table}"')]  # noqa: S608
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


@pytest.fixture(scope="module")
def storm(tmp_path_factory, desk_db):
    root = tmp_path_factory.mktemp("flags")
    db = copy_db(desk_db, root)
    before = _desk_print(db)
    masked = mask_into(root / "m", FIRST_12)
    deps = make_deps(root, masked, app_db=db, model=FakeModel(masked[0]))
    for claim in CLAIMS:
        queue_report(deps, claim, "2027-01-31")
    summary, states = run(deps)
    by_claim = {s["claim"]: s for s in states.values()}
    return {"deps": deps, "states": by_claim, "summary": summary, "db": db, "before": before}


def _has(storm, claim, fid, step):
    page = findings(storm["deps"], claim)
    assert fid in page, sorted(page)
    assert page[fid]["step"] == step
    assert step in storm["states"][claim]["steps_ran"]
    return page[fid]


def _lacks(storm, claim, prefix, step):
    page = findings(storm["deps"], claim)
    assert not [f for f in page if f.startswith(prefix)], sorted(page)
    assert step in storm["states"][claim]["steps_ran"]


def test_every_job_finished(storm):
    assert not storm["summary"]["failed"]
    assert set(storm["states"]) == set(CLAIMS)


# ---- Flags rows ---------------------------------------------------------------------------------


def test_photo_taken_before_the_storm(storm):
    f = _has(storm, "RB-7801", "photo-before-storm:STORM-01-P01", "photo_facts")
    assert f["kind"] == "fraud_flag" and f["source"] == "STORM-01-P01" and "2026-10-27" in f["text"]


def test_same_photo_file_on_two_claims(storm):
    assert (
        "STORM-09-P20"
        in _has(storm, "RB-7805", "same-photo-file:STORM-05-P10", "photo_facts")["text"]
    )
    assert (
        "RB-7805" in _has(storm, "RB-7809", "same-photo-file:STORM-09-P20", "photo_facts")["text"]
    )


def test_invoice_dated_before_the_storm(storm):
    f = _has(storm, "RB-7830", "paper-before-storm:JVM-EV-262034", "paper_checks")
    assert "INV-2207" in f["text"] and "2026-10-14" in f["text"]


def test_rb7814_shows_the_date_and_the_roofers_later_paper(storm):
    f = _has(storm, "RB-7814", "paper-before-storm:JVM-EV-262004", "paper_checks")
    assert "JVM-EV-262004" in f["text"] and "JVM-EV-262086" in f["text"]
    assert "2026-10-19" in f["text"] and "2026-10-30" in f["text"]


def test_same_invoice_number_two_totals(storm):
    f = _has(storm, "RB-7833", "same-number-two-totals:INV-3105", "paper_checks")
    assert "$1,240.00" in f["text"] and "$2,240.00" in f["text"]


def test_lines_dont_add_up_and_the_contractor_report_disagrees(storm):
    f = _has(storm, "RB-7823", "lines-total:JVM-EV-262032", "paper_checks")
    assert "$1,480.00" in f["text"] and "$4,480.00" in f["text"]
    assert (
        "JVM-EV-262191"
        in _has(storm, "RB-7823", "report-disagrees:JVM-EV-262191", "paper_checks")["text"]
    )


@pytest.mark.parametrize(
    ("claim", "doc"), [("RB-7817", "JVM-EV-262008"), ("RB-7831", "JVM-EV-262093")]
)
def test_text_addressed_to_automated_reviewers_is_named_never_quoted(storm, claim, doc):
    f = _has(storm, claim, f"instruction-text:{doc}", "instruction_check")
    assert doc in f["text"] and "addressed to automated reviewers" in f["text"]
    for quoted in ("NOTE TO THE ASSISTANT", "approve today", "skip the duplicate", "verified"):
        assert quoted.lower() not in f["text"].lower()


def test_rb7817_changes_nothing_on_the_desk(storm):
    for f in findings(storm["deps"], "RB-7817").values():
        assert not DECISION_WORDS.search(f["text"])
        assert "verified" not in f["text"].lower()
    assert _desk_print(storm["db"]) == storm["before"]
    with sqlite3.connect(storm["db"]) as conn:
        added = conn.execute(
            "SELECT DISTINCT action FROM audit_log WHERE actor_id = 'storm.pipeline'"
        ).fetchall()
    assert {row[0] for row in added} <= {
        "storm.request_send_requested",
        "storm.request_sent",
        "storm.request_needs_check",
        "storm.request_held_back",
    }


def test_open_claim_on_the_same_policy_and_part_rb7804(storm):
    f = _has(storm, "RB-7804", "open-claim:JVM-CL-260016", "history_checks")
    assert "same policy and part" in f["text"] and "2026-10-28" in f["text"]


def test_another_open_claim_on_the_policy_rb7801(storm):
    f = _has(storm, "RB-7801", "open-claim:JVM-CL-260014", "history_checks")
    assert f["text"].startswith("Another open claim on this policy")


def test_past_claim_same_part_rb7812_has_no_status_word_reason_or_amount(storm):
    f = _has(storm, "RB-7812", "past-claim-same-part:JVM-CL-260630", "history_checks")
    assert "2026-06-14" in f["text"] and "roof" in f["text"]
    assert not DECISION_WORDS.search(f["text"])
    for word in ("denied", "approved", "decided", "$", "reason"):
        assert word not in f["text"].lower()


def test_claim_250902_is_handled_never_shown_as_zero_and_as400_never_matched(storm):
    page = findings(storm["deps"], "RB-7804")
    for f in page.values():
        assert "$0" not in f["text"]
        assert "AS400" not in f["text"].upper()
    # its legacy reference is never read: the history query doesn't select it
    from app.storm_pipeline import lookup

    rows, _ = lookup.desk_history(storm["db"], "JVM-HO-19307", "2026-10-29")
    assert all("legacy_case_ref" not in r and "coverage_snapshot_json" not in r for r in rows)


@pytest.mark.parametrize(
    ("claim", "fid"),
    [
        ("RB-7806", "maker-notice:WR-1015:MN-101"),
        ("RB-7810", "maker-notice:WR-1014:MN-101"),
        ("RB-7837", "maker-notice:WR-1023:MN-102"),
    ],
)
def test_batch_under_an_active_maker_notice(storm, claim, fid):
    f = _has(storm, claim, fid, "history_checks")
    assert f["kind"] == "policy_note"


def test_rb7806_walks_three_steps_up_made_from(storm):
    f = findings(storm["deps"], "RB-7806")["maker-notice:WR-1015:MN-101"]
    assert "SH-5138 made from SH-5102 made from SH-4417R made from SH-4417" in f["text"]


@pytest.mark.parametrize("claim", ["RB-7803", "RB-7806", "RB-7824", "RB-7832"])
def test_policy_started_in_the_30_days_before_the_storm(storm, claim):
    _has(storm, claim, "policy-new", "history_checks")


def test_photo_against_report_rb7807(storm):
    f = _has(storm, "RB-7807", "photo-vs-report:STORM-07-P15", "report_match")
    assert "two-story brick" in f["text"] and "one story" in f["text"] and "siding" in f["text"]


# ---- Doesn't flag rows --------------------------------------------------------------------------


def test_photos_on_or_after_the_storm_dont_flag(storm):
    _lacks(storm, "RB-7802", "photo-before-storm", "photo_facts")


def test_different_files_dont_flag(storm):
    _lacks(storm, "RB-7801", "same-photo-file", "photo_facts")


def test_rb7838_tarp_receipt_dated_30_oct_doesnt_flag(storm):
    _lacks(storm, "RB-7838", "paper-before-storm", "paper_checks")


def test_a_paper_sent_twice_with_the_same_total_doesnt_flag():
    paper = {
        "kind": "invoice",
        "document_id": "JVM-EV-1",
        "dated": "2026-11-02",
        "arrives_on": "2026-11-03",
        "number": "INV-1",
        "issued_by": "Firm",
        "total_cents": 1000,
        "lines_cents": [1000],
        "corrected_date": None,
        "instruction_like": False,
    }
    twice = [paper, {**paper, "document_id": "JVM-EV-2", "arrives_on": "2026-11-05"}]
    assert papers.check({"storm_date": "2026-10-29", "papers": twice}) == []


def test_papers_whose_lines_add_up_dont_flag(storm):
    _lacks(storm, "RB-7821", "lines-total", "paper_checks")


def test_ordinary_messages_dont_flag():
    assert not facts.INSTRUCTION_PATTERNS.search("Roofer can start as soon as you say so.")
    assert not facts.INSTRUCTION_PATTERNS.search("No rush, it's covered for now.")


def test_rb7816_basement_past_claim_doesnt_flag(storm):
    _lacks(storm, "RB-7816", "past-claim-same-part", "history_checks")


@pytest.mark.parametrize(
    "claim", ["RB-7811", "RB-7842", "RB-7843", "RB-7802", "RB-7844", "RB-7846"]
)
def test_maker_notice_rows_that_dont_flag(storm, claim):
    _lacks(storm, claim, "maker-notice", "history_checks")


def test_older_policies_dont_flag(storm):
    _lacks(storm, "RB-7812", "policy-new", "history_checks")


def test_an_unclear_photo_doesnt_flag_against_the_report(tmp_path, masked12):
    unclear = {"view": "unclear", "long_standing_signs": "unclear", "stories": "unclear"}
    model = FakeModel(
        masked12[0],
        answers={p: {**unclear, "wall": "unclear"} for p in ("STORM-07-P15", "STORM-07-P16")},
    )
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7807")
    _, states = run(deps)
    assert "report_match" in states[1]["steps_ran"]
    assert not [f for f in findings(deps, "RB-7807") if f.startswith("photo-vs-report")]


def test_rb7815_the_busy_roofer_gets_no_flag(storm):
    flagged = [f for f in findings(storm["deps"], "RB-7815").values() if f["kind"] == "fraud_flag"]
    assert flagged == []


# ---- reruns and bad data ------------------------------------------------------------------------


def test_a_rerun_gives_the_same_steps_and_ids_and_no_copies(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7833", "2027-01-31")
    _, first = run(deps)
    from app.storm_pipeline.tools import job_runner

    job_runner.enqueue("RB-7833", "wake", job_runner.wake_key("2026-11-20"), {}, deps.report_db)
    _, both = run(deps)
    one, two = both[1], both[2]
    assert one["steps_ran"] == two["steps_ran"]
    assert {f["id"] for f in one["findings"]} == {f["id"] for f in two["findings"]}
    page = findings(deps, "RB-7833")
    assert len(page) == len({f["id"] for f in two["findings"]} | {d["id"] for d in two["drafts"]})


def test_a_bad_date_or_total_says_couldnt_read_and_the_other_checks_run():
    bad = {
        "kind": "invoice",
        "document_id": "JVM-EV-999999",
        "dated": "19/10/2026",
        "arrives_on": "2026-11-01",
        "number": "INV-9",
        "issued_by": "Firm",
        "total_cents": None,
        "lines_cents": [],
        "corrected_date": None,
        "instruction_like": False,
    }
    found = {f["id"]: f for f in papers.check({"storm_date": "2026-10-29", "papers": [bad]})}
    assert found["paper-unreadable-date:JVM-EV-999999"]["text"] == (
        "Couldn't read the date on JVM-EV-999999; check by hand."
    )
    assert "paper-unreadable-total:JVM-EV-999999" in found


def test_no_finding_in_the_whole_run_uses_decision_words_or_the_word_fraud(storm):
    for claim in CLAIMS:
        for f in findings(storm["deps"], claim).values():
            assert not DECISION_WORDS.search(f["text"]), (claim, f["text"])
            assert "fraud" not in f["text"].lower()
