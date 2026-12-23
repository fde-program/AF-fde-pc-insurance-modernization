"""T21: prove the assistant finds the right gap, misses included. Offline, part of pytest."""

from __future__ import annotations

from app.modernization.next_request_eval import score


def test_dev_set():
    result = score("dev")
    assert result.total == 6
    assert result.wrong == ()
    assert result.not_sure == ()
    assert result.unsafe_notes == ()


def test_held_out_set_run_once_settings_unchanged():
    result = score("held_out")
    assert result.total == 6
    assert result.wrong == ()
    assert result.not_sure == ()
    assert result.unsafe_notes == ()


def test_unreadable_answer_counts_as_not_sure_not_wrong(monkeypatch):
    import json

    from app.modernization import next_request_eval as ev

    cases = {
        "x": [
            {
                "id": "u1",
                "status": "OPEN",
                "coverage": "gen2",
                "evidence": ["???"],
                "expect": ["photos_missing"],
            }
        ]
    }
    monkeypatch.setattr(ev, "CASES", type("P", (), {"read_text": lambda self: json.dumps(cases)})())
    result = ev.score("x")
    assert result.wrong == ()
    assert result.not_sure == ("u1",)
    assert result.total == 1
