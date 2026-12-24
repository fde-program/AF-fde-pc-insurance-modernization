"""T22 (Nadia): turning a draft down writes the audit row and nothing to the application log."""

from __future__ import annotations

import logging

from tests.conftest import choose_role, csrf_from
from tests.test_t22_discarded_draft_audit import URL


def test_discard_writes_no_application_log_line(client, caplog):
    choose_role(client, "eli.brooks")
    token = csrf_from(client.get("/claims/JVM-CL-260015"))
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    assert client.post(URL, data={"csrf": token, "reason": "other"}).json() == {"recorded": True}
    assert [r for r in caplog.records if r.name.startswith("loss_desk")] == []
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "Eli Brooks" not in text and "eli.brooks" not in text
