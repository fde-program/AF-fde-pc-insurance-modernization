"""UX pass (22 Dec): guidance before the action form, no empty action box, plain legacy ref."""

from __future__ import annotations

from tests.conftest import choose_role


def page(client, path, who="eli.brooks"):
    choose_role(client, who)
    return client.get(path).text


def test_next_step_comes_before_the_action_form(client):
    text = page(client, "/claims/JVM-CL-260015")
    assert text.index('id="next-step-title"') < text.index('id="action-title"')


def test_decided_claim_has_no_empty_action_box(client):
    text = page(client, "/claims/JVM-CL-250902")
    assert 'id="action-title"' not in text
    assert "No changes are open on this claim." in text


def test_placeholder_legacy_ref_reads_as_unknown(client):
    text = page(client, "/claims/JVM-CL-250902")
    assert "Unknown (pre-migration)" in text


def test_real_legacy_ref_is_shown_as_is(client):
    text = page(client, "/claims/JVM-CL-260015")
    assert "Unknown (pre-migration)" not in text


def test_missing_limit_sentences_are_not_repeated_in_the_summary(client):
    text = page(client, "/claims/JVM-CL-250902")
    assert text.count("The dwelling limit never came over from the old system") == 1


def test_lists_use_readable_dates_and_skip_decided_claims_on_open_work(client):
    dashboard = page(client, "/")
    assert "Oct 28, 2026" in dashboard and ">2026-10-28<" not in dashboard
    assert "JVM-CL-250902" not in dashboard and "JVM-CL-250871" not in dashboard
    assert "Oct 28, 2026" in page(client, "/claims")
