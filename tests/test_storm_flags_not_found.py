"""T35's flag pages answer a 404 in fixed words, never an exception's text (CodeQL, #94)."""

from __future__ import annotations

from app.routes.storm_flags import NO_SUCH_FLAG, NOT_A_STORM_CLAIM
from tests.test_storm_t35_question_box import _post, _sign_in, desk, storm  # noqa: F401


def test_a_claim_that_isnt_a_storm_claim_gets_fixed_words(desk):  # noqa: F811
    client, app = desk
    _sign_in(client, "eli.brooks")
    reply = client.get("/storm/claims/NOT-A-CLAIM/flags")
    assert reply.status_code == 404
    assert reply.json() == {"ok": False, "message": NOT_A_STORM_CLAIM}


def test_a_flag_that_isnt_on_the_claim_gets_fixed_words(desk):  # noqa: F811
    client, app = desk
    _sign_in(client, "eli.brooks")
    reply = client.get("/storm/claims/RB-7833/flags/no-such-flag")
    assert reply.status_code == 404
    assert reply.json()["message"] == NO_SUCH_FLAG
    sent = _post(
        client,
        app,
        "eli.brooks",
        "/storm/claims/RB-7833/reject",
        finding="no-such-flag",
        reason="x",
    )
    assert sent.status_code == 404
    assert "Traceback" not in sent.text and "Error" not in sent.text
