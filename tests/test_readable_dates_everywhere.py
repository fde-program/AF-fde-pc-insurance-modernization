"""End-to-end pass (22 Dec): every page shows readable dates, never raw timestamps."""

from __future__ import annotations

import re

from tests.conftest import choose_role

RAW = re.compile(r">\s*20\d\d-\d\d-\d\d(T\d\d:[^<]*)?\s*<|\b20\d\d-\d\d-\d\dT\d\d:\d\d")


def visible(html):
    html = re.sub(r"<(script|style)[\s\S]*?</\1>", "", html)
    return re.sub(r'datetime="[^"]*"', "", html)


def test_policy_pages_use_readable_dates(client):
    choose_role(client, "eli.brooks")
    for path in ("/policies", "/policies/JVM-HO-19307"):
        assert not RAW.search(visible(client.get(path).text)), path


def test_system_page_uses_readable_dates(client):
    choose_role(client, "theo.martin")
    assert not RAW.search(visible(client.get("/system").text))
