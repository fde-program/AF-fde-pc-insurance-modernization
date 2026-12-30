"""T30 through the shipped entry point: scripts.storm_assistants --live hands the review assistant
its one stronger photo look (Codex, final review of #94). Stand-in models; no network call."""

from __future__ import annotations

from types import SimpleNamespace

from app.storm_pipeline import parts, second_look
from app.storm_pipeline.review_assistant import ReviewAssistant
from app.storm_pipeline.store import Store
from scripts import storm_assistants
from tests.storm_support import FakeModel, answer_for
from tests.test_storm_second_look import PHOTO, REASON, AsksForASecondLook, _first_look


def test_live_run_gives_the_review_assistant_the_sonnet_look(
    addon_db, tmp_path, masked12, monkeypatch
):
    store_path = tmp_path / "pipeline.sqlite"
    strong = FakeModel(masked12[0], name="fake-strong", answers={PHOTO: answer_for(PHOTO)})
    made: list[str] = []

    def photo_model(model):
        made.append(model)
        return strong

    monkeypatch.setattr(storm_assistants, "_load_dotenv", lambda: None)
    monkeypatch.setattr(
        storm_assistants, "AnthropicAssistantModel", lambda **_: AsksForASecondLook()
    )
    monkeypatch.setattr(storm_assistants, "AnthropicPhotoModel", photo_model)
    monkeypatch.setattr(storm_assistants, "STORE_PATH", store_path)
    monkeypatch.setattr(storm_assistants, "MASKED_DIR", masked12[0])
    monkeypatch.setattr(storm_assistants, "REPORT_DB", tmp_path / "storm.db")
    monkeypatch.setattr(
        storm_assistants.Settings, "from_env", lambda: SimpleNamespace(database_path=addon_db)
    )
    review = ReviewAssistant(addon_db, "RB-7909")
    _first_look(
        Store(store_path), masked12[0], part=parts.reported_part(review.part, review.reported)
    )

    assert storm_assistants.main(["RB-7909", "--live"]) == 0

    assert made == [storm_assistants.ANTHROPIC_SECOND_LOOK_MODEL]
    assert strong.looked_at() == [PHOTO]
    saved = Store(store_path).saved_second_look("RB-7909", PHOTO)
    assert saved["reason"] == REASON
    assert set(saved["first"]) == set(second_look.LABEL_KEYS)
    assert saved["second"]["view"] == answer_for(PHOTO)["view"]
