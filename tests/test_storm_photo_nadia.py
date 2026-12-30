"""Nadia's three checks on photos going to a model (T30, 29 Dec).

1. The request the gateway receives holds the masked image and the fixed question only.
2. The model's reply and any failure stay out of the records and logs beyond a verdict and the
   record key; the reply is never kept as free text.
3. The model's output can only mark a photo clear or unclear for a person. It never changes a
   claim's state and never suggests a decision.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from app.storm_pipeline import photo_look
from app.storm_pipeline.photo_look import AnthropicPhotoModel
from app.storm_pipeline.store import Store
from tests.storm_support import (
    FakeModel,
    answer_for,
    copy_db,
    findings,
    make_deps,
    queue_report,
    run,
)

PLATE = "JVX-4471"  # stands for a plate or a name the model might repeat back
NAME = "Rosalind Okafor"
DECISION_WORDS = ("approve", "deny", "denied", "reject", "pay ", "payout", "settle", "decline")


def _rb7811_all_photos(deps) -> None:
    store = Store(deps.store_path)
    for pid in ("STORM-11-P25", "STORM-11-P26"):
        store.add_evidence("RB-7811", "photo", pid)


def _holders(desk: Path) -> list[str]:
    conn = sqlite3.connect(desk)
    rows = conn.execute("SELECT holder_name, property_address FROM policies").fetchall()
    conn.close()
    return [value for row in rows for value in row if value]


def _all_text(*paths: Path) -> str:
    """Every text value in every table of these SQLite files, as one string."""
    out: list[str] = []
    for path in paths:
        if not path.exists():
            continue
        conn = sqlite3.connect(path)
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        for table in tables:
            for row in conn.execute(f'SELECT * FROM "{table}"'):  # noqa: S608 - our own tables
                out.extend(str(v) for v in row if isinstance(v, str))
        conn.close()
    return "\n".join(out)


class RecordingMessages:
    """A stand-in for the gateway: records every request body, answers with the known labels."""

    def __init__(self, masked_dir: Path):
        self.fake = FakeModel(masked_dir)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=json.dumps(answer_for("STORM-11-P25")))],
            usage=SimpleNamespace(input_tokens=1300, output_tokens=40),
        )


def test_the_gateway_receives_the_masked_image_and_the_fixed_question_only(
    tmp_path, masked12, desk_db
):
    desk = copy_db(desk_db, tmp_path)
    messages = RecordingMessages(masked12[0])
    model = AnthropicPhotoModel(client=SimpleNamespace(messages=messages))
    deps = make_deps(tmp_path, masked12, model=model, app_db=desk)
    _rb7811_all_photos(deps)
    queue_report(deps, "RB-7811")
    run(deps)

    assert len(messages.calls) == 2  # P25 and P26; P24 was caught by code
    for call in messages.calls:
        assert set(call) == {"model", "max_tokens", "thinking", "system", "messages"}
        assert call["system"] == photo_look.SYSTEM_PROMPT
        (message,) = call["messages"]
        image, text = message["content"]
        assert set(image) == {"type", "source"}
        assert set(image["source"]) == {"type", "media_type", "data"}
        assert text == {"type": "text", "text": photo_look.prompt_for("siding")}
        words = json.dumps({**call, "messages": [text]})  # everything but the image bytes
        for leak in ("RB-78", "STORM-", "JVM-", "AS400", "@", "west wall"):
            assert leak not in words
        for value in _holders(desk):
            assert value not in words


def test_a_reply_and_a_failure_are_never_kept_as_free_text(tmp_path, masked12, caplog):
    chatty = json.dumps({**answer_for("STORM-02-P04"), "note": f"plate {PLATE}, owner {NAME}"})
    model = FakeModel(masked12[0], reply_text=chatty)
    deps = make_deps(tmp_path, masked12, model=model)
    caplog.set_level(logging.DEBUG)
    queue_report(deps, "RB-7802")
    _, states = run(deps)
    assert states[1]["photo_looks"][0]["why_not"] == "reply discarded"

    class Leaky(FakeModel):
        def look(self, prompt, image, media_type):
            raise RuntimeError(f"gateway said: {NAME} {PLATE}")

    other = tmp_path / "second"
    other.mkdir()
    deps2 = make_deps(other, masked12, model=Leaky(masked12[0]))
    queue_report(deps2, "RB-7802")
    _, states2 = run(deps2)
    assert states2[1]["photo_looks"][0]["why_not"] == "model error"
    (call,) = Store(deps2.store_path).calls("RB-7802")
    assert call["outcome"] == "error:RuntimeError"  # the kind of failure only, not its message

    stored = _all_text(deps.store_path, deps.report_db, deps2.store_path, deps2.report_db)
    logged = caplog.text
    for secret in (PLATE, NAME, "plate ", "gateway said"):
        assert secret not in stored
        assert secret not in logged


def test_the_model_marks_photos_for_a_person_and_never_touches_the_claim(
    tmp_path, masked12, desk_db
):
    desk = copy_db(desk_db, tmp_path)
    conn = sqlite3.connect(desk)
    before = conn.execute(
        "SELECT claim_number, status, decision, decision_reason FROM claims ORDER BY id"
    ).fetchall()
    last_audit = conn.execute("SELECT COALESCE(MAX(id), 0) FROM audit_log").fetchone()[0]
    conn.close()

    model = FakeModel(masked12[0])  # answers "shows_reported_damage" where the photo does
    deps = make_deps(tmp_path, masked12, model=model, app_db=desk)
    _rb7811_all_photos(deps)
    queue_report(deps, "RB-7811")
    _, states = run(deps)

    conn = sqlite3.connect(desk)
    after = conn.execute(
        "SELECT claim_number, status, decision, decision_reason FROM claims ORDER BY id"
    ).fetchall()
    actions = [
        r[0] for r in conn.execute("SELECT action FROM audit_log WHERE id > ?", (last_audit,))
    ]
    conn.close()
    assert after == before  # no status, decision or reason changed
    assert not [a for a in actions if "decision" in a or "transition" in a or "approv" in a]

    views = {look["photo_id"]: look["view"] for look in states[1]["photo_looks"]}
    assert set(views.values()) <= set(photo_look.LABELS["view"]) | {"not_looked_at"}
    for f in findings(deps, "RB-7811").values():
        text = f["text"].lower()
        for word in DECISION_WORDS:
            assert word not in text, (f["id"], word)
