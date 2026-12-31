"""T38: each storm claim's policy read as it stood on the day of the loss."""

from __future__ import annotations

import json
import sqlite3

import pytest

from app.config import FIXTURES_DIR, Settings
from app.storm_pipeline import facts
from tests.storm_support import (
    FakeModel,
    copy_db,
    findings,
    make_deps,
    queue_reply,
    queue_report,
    run,
)


def _claim(desk, sub):
    conn = sqlite3.connect(desk)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT c.id, c.created_at, p.id AS policy_id FROM fnol_submissions s"
        " JOIN claims c ON c.id = s.claim_id JOIN policies p ON p.id = c.policy_id"
        " WHERE s.submission_id = ?",
        (sub,),
    ).fetchone()
    conn.close()
    return dict(row)


def test_the_loss_date_comes_from_the_report_never_created_at(tmp_path, masked12, desk_db):
    desk = copy_db(desk_db, tmp_path)
    conn = sqlite3.connect(desk)
    conn.execute(
        "UPDATE claims SET created_at = '2031-05-05T05:05:05Z' WHERE id = ?",
        (_claim(desk, "RB-7802")["id"],),
    )
    conn.commit()
    conn.close()
    deps = make_deps(tmp_path, masked12, app_db=desk, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    state = states[1]
    assert state["loss_date"] == "2026-10-29"
    assert state["received_on"] == "2026-10-30"
    assert "load" in state["steps_ran"]


def test_the_cited_policy_document_is_the_one_in_force_on_the_loss_date(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    cited = states[1]["policy_document"]
    assert cited["on"] == "2026-10-29"
    assert cited["lookup"] == "policy_library.document_in_force"
    assert cited["document_id"] == "JVM-DOC-HO-37112-2026-A1"
    # The same Week 2 lookup on an earlier date gives the earlier version.
    earlier = facts.policy_document("JVM-HO-37112", "2026-06-15")["document_id"]
    assert earlier == "JVM-DOC-HO-37112-2026"  # before the 31 Jul amendment


def test_a_later_mirror_change_keeps_the_snapshot_and_notes_it_once(tmp_path, masked12, desk_db):
    desk = copy_db(desk_db, tmp_path)
    deps = make_deps(tmp_path, masked12, app_db=desk, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    before = states[1]["coverage"]
    assert before and "policy-note:mirror-changed" not in findings(deps, "RB-7802")
    claim = _claim(desk, "RB-7802")
    conn = sqlite3.connect(desk)
    raw = json.loads(
        conn.execute(
            "SELECT coverage_json FROM policies WHERE id = ?", (claim["policy_id"],)
        ).fetchone()[0]
    )
    raw = {
        k: (v * 2 if isinstance(v, int) and not isinstance(v, bool) else v) for k, v in raw.items()
    }
    conn.execute(
        "UPDATE policies SET coverage_json = ?, mirror_updated_at = '2031-01-02T00:00:00Z'"
        " WHERE id = ?",
        (json.dumps(raw), claim["policy_id"]),
    )
    conn.commit()
    conn.close()
    queue_reply(deps, "RB-7802", 1)
    _, states = run(deps)
    reply = max(states)
    assert states[reply]["coverage"] == before  # the frozen snapshot, not today's mirror
    assert "load" in states[reply]["steps_ran"]
    page = findings(deps, "RB-7802")
    note = page["policy-note:mirror-changed"]["text"]
    assert note == (
        "The policy mirror changed on 2031-01-02; this claim uses the policy as it stood on"
        " 2026-10-29 (its frozen snapshot)."
    )
    ids = [f for f in page if f.startswith("policy-note:")]
    assert ids == ["policy-note:mirror-changed"]


@pytest.fixture(scope="module")
def desk_after_0043(tmp_path_factory):
    """A desk where Polaris extract 0043 (RB-7804's policy cancelled 30 Oct) came in before the
    storm reports were replayed, so the bridge refused RB-7804 with NOPOLICY."""
    from app.legacy.polaris import import_extract
    from app.seed import seed_database
    from scripts import claims_set

    root = tmp_path_factory.mktemp("desk0043")
    settings = Settings(database_path=root / "desk.db", outbox_ledger_path=root / "ledger.log")
    seed_database(settings.database_path)
    claims_set.load(settings, claims_set.DEFAULT_SET)
    assert import_extract(settings.database_path, FIXTURES_DIR / "polaris" / "extract_0043.psv")
    outcomes = claims_set.storm(settings, claims_set.DEFAULT_SET, "first", papers=False)
    assert ("RB-7804", "NOPOLICY") in outcomes
    return settings.database_path


def test_rb7804_refused_after_extract_0043_is_listed_for_a_person_and_nothing_is_sent(
    tmp_path, masked12, desk_after_0043
):
    desk = copy_db(desk_after_0043, tmp_path)
    deps = make_deps(
        tmp_path, masked12, app_db=desk, model=FakeModel(masked12[0]), outbox_dir=tmp_path / "o"
    )
    queue_report(deps, "RB-7804")
    _, states = run(deps)
    page = findings(deps, "RB-7804")
    assert page["needs-person:policy-after-loss"]["text"] == (
        "Needs a person: policy cancelled after the loss date; the bridge checks today's mirror."
    )
    assert all(s["status"] != "sent" for s in states[1]["sends"])
    assert not (tmp_path / "o").exists()


def test_a_generation_1_limit_of_0_reads_as_not_migrated(tmp_path, masked12, desk_db):
    desk = copy_db(desk_db, tmp_path)
    gen1 = {  # claim 250902's shape: a 0 limit means "not migrated"
        "schemaVersion": 1,
        "covLines": [{"cd": "DWEL", "lim": 0}, {"cd": "OS", "lim": 1500000}],
    }
    conn = sqlite3.connect(desk)
    conn.execute(
        "UPDATE claims SET coverage_snapshot_json = ? WHERE id = ?",
        (json.dumps(gen1), _claim(desk, "RB-7802")["id"]),
    )
    conn.commit()
    conn.close()
    deps = make_deps(tmp_path, masked12, app_db=desk)
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    by_code = {line["code"]: line for line in states[1]["coverage"]}
    assert by_code, states[1]["coverage"]
    assert by_code["DWEL"]["amount_usd"] is None  # not migrated, never $0
    assert by_code["OS"]["amount_usd"] == 15000  # integer cents read as dollars
