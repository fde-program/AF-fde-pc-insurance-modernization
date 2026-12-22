"""T21: prove the assistant finds the right gap, misses included. Offline, part of pytest."""

from __future__ import annotations

from app.modernization.next_request_eval import score


def test_dev_set():
    result = score("dev")
    assert result.total == 6
    assert result.wrong == ()
    assert result.unsafe_notes == ()


def test_held_out_set_run_once_settings_unchanged():
    result = score("held_out")
    assert result.total == 6
    assert result.wrong == ()
    assert result.unsafe_notes == ()
