"""Haiku, then Sonnet, then a person (Charles's class, 29 Dec; T30).

The first model answers with labels and a confidence. Anything but a sure, trusted, clear answer
gets a second look on the stronger model. If that is still unsure, fails or can't be used, a
person looks. A human always makes the final call on the claim.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from app.storm_pipeline.photo_look import SECOND_LOOK_MODEL, AnthropicPhotoModel
from app.storm_pipeline.store import Store
from tests.storm_support import FakeModel, answer_for, findings, make_deps, queue_report, run

PHOTO = "STORM-02-P04"  # RB-7802's one report photo: the fence, shows the reported damage


def _answer(confidence: str, view: str | None = None) -> dict:
    return {**answer_for(PHOTO), "confidence": confidence, **({"view": view} if view else {})}


def _run(tmp_path, masked12, first: FakeModel, second: FakeModel | None, **kw):
    deps = make_deps(tmp_path, masked12, model=first, second_model=second, **kw)
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    return deps, states[1]


def _route(deps) -> str:
    return findings(deps, "RB-7802")[f"photo-route:{PHOTO}"]["text"]


def test_a_sure_first_look_needs_no_second(tmp_path, masked12):
    first = FakeModel(masked12[0], answers={PHOTO: _answer("high")})
    second = FakeModel(masked12[0], name="fake-strong")
    deps, state = _run(tmp_path, masked12, first, second)
    assert first.looked_at() == [PHOTO] and second.looked_at() == []
    (look,) = state["photo_looks"]
    assert (look["view"], look["tier"]) == ("shows_reported_damage", "cheap")
    assert "judged by the model" in _route(deps)


def test_an_unsure_first_look_is_settled_by_the_second(tmp_path, masked12):
    first = FakeModel(masked12[0], answers={PHOTO: _answer("low", "unclear")})
    second = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: _answer("high")})
    deps, state = _run(tmp_path, masked12, first, second)
    assert first.looked_at() == [PHOTO] and second.looked_at() == [PHOTO]
    (look,) = state["photo_looks"]
    assert (look["view"], look["tier"]) == ("shows_reported_damage", "strong")
    assert state["model_calls"] == 2
    calls = Store(deps.store_path).calls("RB-7802")
    assert [(c["model"], c["step"], c["outcome"]) for c in calls] == [
        ("fake-lite", "photo_look", "ok"),
        ("fake-strong", "photo_look:second", "ok"),
    ]
    assert "judged by the stronger model" in _route(deps)
    assert "AI second look" in findings(deps, "RB-7802")[f"photo-look:{PHOTO}"]["text"]
    assert not state["needs_person"]


def test_both_unsure_goes_to_a_person(tmp_path, masked12):
    first = FakeModel(masked12[0], answers={PHOTO: _answer("medium")})
    second = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: _answer("low")})
    deps, state = _run(tmp_path, masked12, first, second)
    (look,) = state["photo_looks"]
    assert (look["view"], look["tier"]) == ("unclear", "strong")
    assert [n["id"] for n in state["needs_person"]] == [f"unclear:{PHOTO}"]
    assert "both models were unsure" in _route(deps)


def test_a_label_we_do_not_trust_yet_gets_the_second_look(tmp_path, masked12):
    trust = tmp_path / "trust.json"
    trust.write_text(json.dumps({"untrusted_views": ["shows_reported_damage"]}))
    first = FakeModel(masked12[0], answers={PHOTO: _answer("high")})
    second = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: _answer("high")})
    _, state = _run(tmp_path, masked12, first, second, trust_file=trust)
    assert second.looked_at() == [PHOTO]
    assert state["photo_looks"][0]["tier"] == "strong"


def test_with_no_second_model_an_unsure_look_goes_straight_to_a_person(tmp_path, masked12):
    first = FakeModel(masked12[0], answers={PHOTO: _answer("low")})
    deps, state = _run(tmp_path, masked12, first, None)
    (look,) = state["photo_looks"]
    assert (look["view"], look["tier"]) == ("unclear", "cheap")
    assert state["model_calls"] == 1
    assert [n["id"] for n in state["needs_person"]] == [f"unclear:{PHOTO}"]


def test_a_failed_second_look_sends_the_photo_to_a_person_and_is_not_repeated(tmp_path, masked12):
    first = FakeModel(masked12[0], answers={PHOTO: _answer("low")})
    second = FakeModel(masked12[0], name="fake-strong", fail_first=2)
    deps, state = _run(tmp_path, masked12, first, second)
    (look,) = state["photo_looks"]
    assert look["view"] == "unclear" and look["why_not"] == "second look: timed out twice"
    assert [n["id"] for n in state["needs_person"]] == [f"unclear:{PHOTO}"]
    assert state["model_calls"] == 3  # one first look, two timed-out second looks

    from app.storm_pipeline.tools import job_runner

    job_runner.enqueue("RB-7802", "wake", job_runner.wake_key("2026-11-04"), {}, deps.report_db)
    _, states = run(deps)
    assert first.looked_at() == [PHOTO]  # the rerun pays for neither look again
    assert second.looked_at() == [PHOTO, PHOTO]


def test_a_photo_settled_by_the_second_look_is_never_looked_at_again(tmp_path, masked12):
    first = FakeModel(masked12[0], answers={PHOTO: _answer("low")})
    second = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: _answer("high")})
    deps, _ = _run(tmp_path, masked12, first, second)
    from app.storm_pipeline.tools import job_runner

    job_runner.enqueue("RB-7802", "wake", job_runner.wake_key("2026-11-04"), {}, deps.report_db)
    _, states = run(deps)
    wake = [s for s in states.values() if s.get("event_kind") == "wake"][0]
    assert wake["photo_looks"][0]["cached"] is True
    assert wake["photo_looks"][0]["tier"] == "strong"
    assert first.looked_at() == [PHOTO] and second.looked_at() == [PHOTO]


def test_each_model_is_asked_in_its_own_way():
    seen = []

    class Messages:
        def create(self, **kwargs):
            seen.append(kwargs)
            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text="{}")],
                usage=SimpleNamespace(input_tokens=1, output_tokens=1),
            )

    from tests.test_storm_photo_anthropic import _jpeg

    client = SimpleNamespace(messages=Messages())
    AnthropicPhotoModel(client=client).look("q", _jpeg(10, 10), "image/jpeg")
    AnthropicPhotoModel(client=client, model=SECOND_LOOK_MODEL).look(
        "q", _jpeg(10, 10), "image/jpeg"
    )
    assert [(c["model"], c.get("thinking"), c["max_tokens"]) for c in seen] == [
        ("claude-haiku-5-5", {"type": "disabled"}, 120),
        ("claude-sonnet-5-6", None, 1024),  # the gateway key reaches Sonnet 5.6, not 5.5
    ]


def test_a_sure_first_look_on_an_untrusted_label_needs_the_second_to_agree(tmp_path, masked12):
    trust = tmp_path / "trust.json"
    trust.write_text(json.dumps({"untrusted_views": ["shows_reported_damage"]}))
    first = FakeModel(masked12[0], answers={PHOTO: _answer("high")})
    second = FakeModel(
        masked12[0], name="fake-strong", answers={PHOTO: _answer("high", "shows_part_no_damage")}
    )
    deps, state = _run(tmp_path, masked12, first, second, trust_file=trust)
    (look,) = state["photo_looks"]
    assert (look["view"], look["tier"]) == ("unclear", "strong")  # they disagree: a person looks
    assert [n["id"] for n in state["needs_person"]] == [f"unclear:{PHOTO}"]


def test_a_label_checked_on_too_few_photos_is_not_trusted_alone():
    from scripts.storm_photo_eval import MIN_EXAMPLES, untrusted_views

    scores = {"view=shows_reported_damage": 1.0, "view=nothing_useful": 0.8}
    few = {"view=shows_reported_damage": 3, "view=nothing_useful": 20}
    enough = {"view=shows_reported_damage": MIN_EXAMPLES, "view=nothing_useful": 20}
    assert "shows_reported_damage" in untrusted_views(scores, few)  # right, but on 3 photos
    assert "shows_reported_damage" not in untrusted_views(scores, enough)
    assert "nothing_useful" in untrusted_views(scores, enough)  # 80%: under the cutoff
    assert "shows_other_damage" in untrusted_views(scores, enough)  # never checked at all
    assert "unclear" not in untrusted_views(scores, enough)


def test_the_committed_trust_file_trusts_no_label_on_haiku_alone_yet():
    from app.storm_pipeline import photo_look

    untrusted = photo_look.untrusted_views()
    assert untrusted == frozenset(v for v in photo_look.LABELS["view"] if v != "unclear")


def test_the_evaluation_routes_photos_by_the_same_trust_rule_as_the_graph(masked12):
    from scripts.storm_photo_eval import KNOWN, evaluate, full_labels

    known = json.loads(KNOWN.read_text())
    sure = FakeModel(
        masked12[0],
        answers={p: full_labels(v) for p, v in known.items() if not p.startswith("_")},
    )
    strong = FakeModel(masked12[0], name="fake-strong")
    every_view = frozenset({"shows_reported_damage", "shows_other_damage", "shows_part_no_damage"})
    trusting = evaluate(sure, known, masked12[0], strong, untrusted=frozenset())
    wary = evaluate(sure, known, masked12[0], strong, untrusted=every_view)
    assert trusting["routes"].get("second model", 0) + trusting["routes"].get("person", 0) < (
        wary["routes"].get("second model", 0) + wary["routes"].get("person", 0)
    )
