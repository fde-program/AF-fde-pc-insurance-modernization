"""An approved change that a claim rule stopped is shown as not applied, with no Finish."""

from __future__ import annotations

from app.db import connect
from tests.conftest import choose_role, csrf_from
from tests.test_week3_approvals_page import CLAIM, desk  # noqa: F401


def test_failed_approval_shows_not_applied_without_finish(app, client, desk):  # noqa: F811
    (draft,) = desk.drafts()
    # The claim moves on before the review, so the approved change can't be applied.
    with connect(app.state.settings.database_path) as c:
        c.execute("UPDATE claims SET status = 'READY_DECISION' WHERE claim_number = ?", (CLAIM,))
        c.commit()
    choose_role(client, "eli.brooks")
    token = csrf_from(client.get("/approvals"))
    client.post(f"/approvals/{draft['id']}", data={"decision": "approve", "csrf": token})
    page = client.get("/approvals")
    assert "Not applied" in page.text
    assert ">Finish</button>" not in page.text
