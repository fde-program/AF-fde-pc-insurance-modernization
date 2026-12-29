"""LOSS_DESK_AI=anthropic is a known mode, and startup says loudly what it is missing (T30)."""

from __future__ import annotations

import pytest

from app.modernization.llm_client import GATEWAY_ENV, GATEWAY_KEY_ENV, check_at_boot


def test_anthropic_mode_with_both_settings_has_no_problems(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(GATEWAY_ENV, "https://gateway.example")
    monkeypatch.setenv(GATEWAY_KEY_ENV, "test-key")
    assert check_at_boot("anthropic") == []


@pytest.mark.parametrize("missing", [GATEWAY_ENV, GATEWAY_KEY_ENV])
def test_anthropic_mode_names_each_missing_setting(
    monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.setenv(GATEWAY_ENV, "https://gateway.example")
    monkeypatch.setenv(GATEWAY_KEY_ENV, "test-key")
    monkeypatch.delenv(missing)
    problems = check_at_boot("anthropic")
    assert len(problems) == 1
    assert missing in problems[0]
    assert "is not off" not in problems[0]  # not reported as an unknown mode


def test_a_typo_is_still_called_out() -> None:
    assert "AI stays off" in check_at_boot("anthropik")[0]
