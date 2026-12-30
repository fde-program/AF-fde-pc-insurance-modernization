"""Week 4 fix round: crash inside the photo look, budget under parallel looks, model errors,
holds and the model switch as desk mutations, the customer's own words, and the Week 2 scores."""

from __future__ import annotations

import json
import logging
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth import COOKIE_NAME, csrf_token
from app.domain import Actor, Role
from app.modernization import llm_client
from app.modernization.evidence_prompt import DECISION_WORDS
from app.services import storm_holds as service
from app.storm_pipeline import graph, holds, photo_look
from app.storm_pipeline.config import Deps, Limits, deps_from_env
from app.storm_pipeline.store import Store
from app.storm_pipeline.tools import report
from tests.storm_support import (
    FakeModel,
    copy_db,
    findings,
    job_rows,
    make_deps,
    nodes,
    queue_photo,
    queue_reply,
    queue_report,
    run,
)

ELI = Actor("eli.brooks", "Eli Brooks", Role.ADJUSTER, "Claims adjuster")
THEO = Actor("theo.martin", "Theo Martin", Role.TECHNICAL_LEAD, "Technical lead")


# ---- 1. a crash inside the photo look, after the call --------------------------------------


def test_a_crash_after_the_call_is_recorded_never_repeats_the_call_or_the_charge(
    tmp_path, masked12
):
    crashed = []

    def fault(where):
        if where == "photo_look:recorded" and not crashed:
            crashed.append(where)
            raise RuntimeError("process died right after the call was recorded")

    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model, fault=fault)
    queue_report(deps, "RB-7802")
    summary, states = run(deps)
    assert crashed and job_rows(deps)[0]["status"] == "done"
    assert model.looked_at() == ["STORM-02-P04"]
    store = Store(deps.store_path)
    assert len(store.calls("RB-7802")) == 1
    assert store.claim_tokens("RB-7802")[0] == 1_900
    assert states[1]["photo_looks"][0]["cached"] is True


# ---- 2. the per-claim budget with looks in parallel ----------------------------------------


@pytest.mark.parametrize("delay", [0.0, 0.1])
def test_over_budget_holds_at_the_default_concurrency(tmp_path, masked12, delay):
    model = FakeModel(masked12[0], tokens=(14_900, 100), delay=delay)
    deps = make_deps(tmp_path, masked12, model=model)  # default Limits: 4 looks at once
    queue_report(deps, "RB-7807")
    _, states = run(deps)
    assert len(model.calls) == 1
    assert Store(deps.store_path).claim_tokens("RB-7807")[0] <= 20_000
    assert "over budget" in findings(deps, "RB-7807")["needs-person:over-budget"]["text"]
    assert Store.in_flight("RB-7807") == 0


def test_three_photos_with_large_calls_spend_one_call_not_three(tmp_path, masked12):
    model = FakeModel(masked12[0], tokens=(14_900, 100), delay=0.05)
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7801")
    run(deps)
    assert len(model.calls) == 1
    assert Store(deps.store_path).claim_tokens("RB-7801")[0] == 15_000


def test_four_parallel_looks_never_pass_a_small_budget(tmp_path, masked12):
    model = FakeModel(masked12[0], delay=0.1)  # 1,900 tokens a call
    limits = Limits(tokens_per_claim=4_000)  # two estimates
    deps = make_deps(tmp_path, masked12, model=model, limits=limits)
    queue_report(deps, "RB-7812")  # four photos, all sent at once
    _, states = run(deps)
    assert nodes(states[1]["steps_ran"]).count("photo_look") == 4
    assert len(model.calls) == 2
    assert Store(deps.store_path).claim_tokens("RB-7812")[0] <= 4_000
    assert Store.in_flight("RB-7812") == 0


def test_a_reply_with_no_token_count_is_charged_at_the_estimate(tmp_path, masked12):
    model = FakeModel(masked12[0], tokens=(None, None))
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")
    run(deps)
    (call,) = Store(deps.store_path).calls("RB-7802")
    assert call["tokens_in"] is None and call["charged"] == 2_000
    assert Store(deps.store_path).claim_tokens("RB-7802")[0] == 2_000


# ---- 3. any model error: that photo goes to a person, the code checks stay ------------------


class Raising(FakeModel):
    def look(self, prompt, image, media_type):
        self.calls.append({"photo_id": "?", "prompt": prompt, "image": image})
        raise PermissionError("AccessDeniedException")


def test_a_non_timeout_model_error_sends_the_photo_to_a_person_and_keeps_the_checks(
    tmp_path, masked12
):
    deps = make_deps(tmp_path, masked12, model=Raising(masked12[0]))
    queue_report(deps, "RB-7801")
    _, states = run(deps)
    assert job_rows(deps)[0]["status"] == "done"
    page = findings(deps, "RB-7801")
    assert "photo-before-storm:STORM-01-P01" in page  # a code check still written
    assert "needs-person:model-error:STORM-01-P01" in page
    assert Store.in_flight("RB-7801") == 0
    assert {c["outcome"] for c in Store(deps.store_path).calls("RB-7801")} == {
        "error:PermissionError"
    }


def test_bedrock_on_with_no_key_goes_to_a_person_with_no_network(tmp_path, masked12, monkeypatch):
    monkeypatch.setenv("LOSS_DESK_AI", "bedrock")  # the key is removed by conftest
    model = deps_from_env().model
    assert isinstance(model, photo_look.BedrockPhotoModel)
    deps = make_deps(tmp_path, masked12, model=model)
    queue_report(deps, "RB-7802")
    run(deps)
    assert job_rows(deps)[0]["status"] == "done"
    assert "needs-person:model-error:STORM-02-P04" in findings(deps, "RB-7802")
    assert Store(deps.store_path).calls("RB-7802")[0]["outcome"] == "error:ConfigError"
    assert Store.in_flight("RB-7802") == 0


# ---- 5. no trust file: no label is trusted ---------------------------------------------------


def test_with_no_trust_file_no_label_is_trusted(tmp_path):
    # The graph makes no call at all with no trust file (tests/test_storm_fix_round2.py);
    # the trust rule itself still treats every view as untrusted.
    assert photo_look.untrusted_views(tmp_path / "absent.json") >= {"shows_reported_damage"}
    assert not photo_look.labels_checked(tmp_path / "absent.json")


# ---- 6. the photo look goes through the desk's LLM client ----------------------------------


def test_the_photo_look_sends_an_image_block_through_the_llm_client(caplog):
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        reply = {
            "view": "unclear",
            "long_standing_signs": "no",
            "stories": "one",
            "wall": "brick",
            "confidence": "low",
        }
        return httpx.Response(
            200,
            json={
                "output": {"message": {"content": [{"text": json.dumps(reply)}]}},
                "usage": {"inputTokens": 1700, "outputTokens": 40},
            },
        )

    adapter = llm_client.BedrockConverseAdapter(
        httpx.Client(transport=httpx.MockTransport(handler))
    )
    model = photo_look.BedrockPhotoModel()
    model.client = llm_client.LLMClient(adapter, model.client.config)
    assert model.client.config.max_attempts == 1  # the graph's loop is the only retry
    assert model.name == llm_client.DEFAULT_MODEL
    import os

    os.environ[llm_client.KEY_ENV] = "test-only"  # noqa: S105 (a fake key; removed below)
    try:
        with caplog.at_level(logging.INFO, logger="loss_desk.llm"):
            reply = model.look("label it", b"\xff\xd8jpeg", "image/jpeg")
    finally:
        del os.environ[llm_client.KEY_ENV]
    assert reply.tokens_in == 1700 and photo_look.parse_reply(reply.text)
    content = sent[0]["messages"][0]["content"]
    assert content[0] == {"text": "label it"}
    assert content[1]["image"]["format"] == "jpeg"
    assert content[1]["image"]["source"]["bytes"] == "/9hqcGVn"
    lines = [r.getMessage() for r in caplog.records if "llm_call" in r.getMessage()]
    assert len(lines) == 1 and "feature=storm_photo_look" in lines[0]
    assert "label it" not in lines[0]


def test_an_unpriced_model_id_leaves_the_photo_look_off(monkeypatch):
    monkeypatch.setenv("LOSS_DESK_AI", "bedrock")
    monkeypatch.setenv("BEDROCK_MODEL_ID", "some.unpriced-model")
    assert deps_from_env().model is None


def test_cost_rows_are_priced_by_the_model_that_made_them(tmp_path):
    from app.storm_pipeline import cost

    store = Store(tmp_path / "pipeline.sqlite")
    row = {"claim": "RB-7802", "step": "photo_look", "photo_id": "P", "outcome": "ok"}
    store.record_call(**row, model=llm_client.NOVA_LITE, tokens_in=1000, tokens_out=100)
    c = cost.claim_costs(store.path, tmp_path / "storm.sqlite", ["RB-7802"])["RB-7802"]
    assert abs(c.priced() - (1000 * 0.06 + 100 * 0.24) / 1e6) < 1e-12
    store.record_call(**row, model="unpriced", tokens_in=1, tokens_out=1)
    c = cost.claim_costs(store.path, tmp_path / "storm.sqlite", ["RB-7802"])["RB-7802"]
    assert c.priced() is None


# ---- 4 and 8. holds and the switch: real ids, codes, audit log, lift re-queues ----------------


@pytest.fixture
def desk(app, tmp_path):
    app.state.storm_store_path = tmp_path / "pipeline.sqlite"
    app.state.storm_report_db = tmp_path / "storm.sqlite"
    with TestClient(app) as client:
        yield client, app


def _post(client, app, who, url, **data):
    client.cookies.set(COOKIE_NAME, who)
    token = csrf_token(app.state.settings.session_secret, who)
    return client.post(url, data={**data, "csrf": token})


def _audit(app) -> list[tuple[str, str, str]]:
    conn = sqlite3.connect(app.state.settings.database_path)
    rows = conn.execute(
        "SELECT actor_id, action, entity_id FROM audit_log WHERE action LIKE 'storm.%' ORDER BY id"
    ).fetchall()
    conn.close()
    return rows


def test_a_made_up_id_cant_be_held_and_cant_flip_the_model_switch(desk):
    client, app = desk
    store = Store(app.state.storm_store_path)
    assert _post(client, app, "theo.martin", "/storm/model", off="1").status_code == 200
    for bad in ("__model_switch__", "NOT-A-CLAIM"):
        answer = _post(client, app, "eli.brooks", f"/storm/claims/{bad}/hold", reason="x")
        assert answer.status_code == 404
        assert store.active_hold(bad) is None
    assert holds.model_switched_off(store)
    answer = _post(client, app, "eli.brooks", "/storm/model", off="0")
    assert answer.status_code == 403 and holds.model_switched_off(store)


def test_hold_errors_have_their_own_codes(desk):
    client, app = desk
    url = "/storm/claims/RB-7804/hold"
    assert _post(client, app, "eli.brooks", url, reason="").status_code == 422
    assert _post(client, app, "eli.brooks", url, reason="On the phone").status_code == 200
    assert _post(client, app, "eli.brooks", url, reason="again").status_code == 409
    assert _post(client, app, "theo.martin", "/storm/claims/RB-7804/release").status_code == 403
    assert _post(client, app, "eli.brooks", "/storm/claims/RB-7804/release").status_code == 200
    assert _post(client, app, "eli.brooks", "/storm/claims/RB-7804/release").status_code == 409


def test_holds_lifts_and_the_switch_write_the_desks_audit_log(desk):
    client, app = desk
    _post(client, app, "eli.brooks", "/storm/claims/RB-7804/hold", reason="private reason")
    _post(client, app, "theo.martin", "/storm/claims/RB-7804/release")
    _post(client, app, "eli.brooks", "/storm/claims/RB-7804/release")
    _post(client, app, "theo.martin", "/storm/model", off="1")
    assert [row for row in _audit(app) if not row[1].endswith("_requested")] == [
        ("eli.brooks", "storm.hold_set", "RB-7804"),
        ("theo.martin", "storm.hold_lift_refused", "RB-7804"),
        ("eli.brooks", "storm.hold_lifted", "RB-7804"),
        ("theo.martin", "storm.model_switch", "all-claims"),
    ]
    conn = sqlite3.connect(app.state.settings.database_path)
    details = " ".join(r[0] for r in conn.execute("SELECT details_json FROM audit_log"))
    conn.close()
    assert "private reason" not in details


def test_a_decided_claim_cant_be_held(tmp_path, desk_db):
    db = copy_db(desk_db, tmp_path)
    conn = sqlite3.connect(db)
    conn.execute(
        "UPDATE claims SET status = 'APPROVED' WHERE id ="
        " (SELECT claim_id FROM fnol_submissions WHERE submission_id = 'RB-7803')"
    )
    conn.commit()
    conn.close()
    places = service.Places(
        Store(tmp_path / "pipeline.sqlite"), db, Deps().fixtures, tmp_path / "storm.sqlite"
    )
    result = service.set_hold(places, ELI, "RB-7803", "x")
    assert not result.ok and result.status == 409
    assert service.set_hold(places, ELI, "RB-7804", "x").ok


def test_lifting_a_hold_checks_the_claim_again(tmp_path, masked12, desk_db):
    model = FakeModel(masked12[0])
    deps = make_deps(tmp_path, masked12, model=model)
    places = service.Places(
        Store(deps.store_path), copy_db(desk_db, tmp_path), deps.fixtures, deps.report_db
    )
    assert service.set_hold(places, ELI, "RB-7804", "Calling the customer").ok
    queue_photo(deps, "RB-7804", "STORM-04-P08")
    run(deps)
    assert model.calls == []
    assert service.lift_hold(places, ELI, "RB-7804").ok
    _, states = run(deps)
    lift_job = max(states)
    assert job_rows(deps)[-1]["event_kind"] == "lift"
    assert nodes(states[lift_job]["steps_ran"])[-1] == "send_request"
    assert "STORM-04-P08" in model.looked_at()


# ---- 7. the customer's own words; no decision words in generated text -----------------------


def test_the_customers_reply_is_quoted_as_their_words_never_as_a_finding(tmp_path, masked12):
    deps = make_deps(tmp_path, masked12, model=FakeModel(masked12[0]))
    queue_report(deps, "RB-7807")
    queue_reply(deps, "RB-7807", 1)
    run(deps)
    view = report.claim_view("RB-7807", db=deps.report_db)
    quoted = [t for t in view["timeline"] if "approve" in t["text"].lower()]
    assert quoted, "RB-7807's reply should be on the timeline"
    for line in quoted:
        assert line["text"].startswith("Customer's own words, quoted as sent")
        assert line["text"].endswith("\u201d") and line["source"].startswith("customer reply")
    for line in view["timeline"]:
        if not line["text"].startswith("Customer's own words"):
            assert not DECISION_WORDS.search(line["text"]), line["text"]
    for f in view["findings"]:
        assert not DECISION_WORDS.search(f["text"]), f["text"]


# ---- 9, 10, 11 -------------------------------------------------------------------------------


def test_load_has_no_node_retry_because_it_writes():
    built = graph.builder(Deps()).compile()
    assert not built.builder.nodes["load"].retry_policy


def test_the_replay_writes_to_the_folder_it_is_given(tmp_path, monkeypatch):
    from scripts import storm_replay

    seen = {}
    monkeypatch.setattr(storm_replay.replay, "summary_lines", lambda deps, *a: [])
    monkeypatch.setattr(storm_replay.replay, "queue_morning", lambda deps: [])
    monkeypatch.setattr(storm_replay, "run_queue", lambda deps: seen.setdefault("deps", deps))
    monkeypatch.setattr(storm_replay.replay, "drop", lambda deps, reply: None)

    def pages(deps, claims, out_dir):
        seen["pages"] = out_dir
        return [out_dir / "x.html"]

    monkeypatch.setattr(storm_replay.replay, "render_pages", pages)
    assert storm_replay.main(["--no-wait", "--out", str(tmp_path / "out")]) == 0
    assert seen["deps"].store_path == tmp_path / "out" / "pipeline.sqlite"
    assert seen["deps"].report_db == tmp_path / "out" / "storm.sqlite"
    assert seen["pages"] == tmp_path / "out" / "pages"


def test_rb7816s_pre_storm_invoice_names_the_later_invoice_and_the_customers_message(
    tmp_path, masked12
):
    deps = make_deps(tmp_path, masked12)
    queue_report(deps, "RB-7816", as_of="2026-11-06")
    run(deps)
    text = findings(deps, "RB-7816")["paper-before-storm:JVM-EV-262007"]["text"]
    assert "A later invoice INV-2391 from Quillan Restoration (JVM-EV-262029" in text
    assert "JVM-EV-262028" in text
    assert "gutter" not in text.lower() and "sorry" not in text.lower()  # no text quoted


# ---- 12. T26: the Week 2 policy search scores are unchanged with the new folder -------------


def test_week2_policy_search_scores_are_unchanged():
    from app.modernization.policy_eval import recall_at_5, scorecard
    from app.modernization.policy_eval import run as run_eval
    from app.modernization.policy_search import (
        DOCUMENT_FOLDERS,
        PolicySearch,
        SnapshotEmbedder,
    )

    search = PolicySearch(DOCUMENT_FOLDERS)
    search.embedder = SnapshotEmbedder()
    expected = {"keyword": 15, "meaning": 26, "hybrid": 24, "rrf": 24}
    for mode, found in expected.items():
        rows = run_eval(search, mode, None)
        assert sum(r.hit for r in rows) == found and len(rows) == 29, mode
        assert not any(r.wrong_policy for r in rows), mode
        assert recall_at_5(rows) == found / 29
    card = scorecard(run_eval(search, "keyword", None))
    assert [round(v, 2) for v in list(card.values())[1:4]] == [0.64, 0.65, 0.65]
