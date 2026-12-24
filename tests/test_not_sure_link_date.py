"""Dana, 18 Dec: on a "not sure" result, show the in-force version's date next to the link, so
the adjuster can see on the call which version they are about to read."""

import re

from tests.conftest import choose_role, csrf_from


def _search(client, claim, question):
    token = csrf_from(client.get(f"/claims/{claim}"))
    page = client.post(f"/claims/{claim}/policy-search", data={"pq": question, "csrf": token})
    return page.text.replace("&#39;", "'")


def _link_line(page):
    line = re.search(r"Try the caller's words another way.*?</p>", page, re.S)
    assert line, "the not-sure line is shown"
    return line.group(0)


def test_link_shows_the_in_force_date_on_260014(client):
    choose_role(client, "eli.brooks")
    line = _link_line(_search(client, "JVM-CL-260014", "zzqx vrrk plom"))
    assert "JVM-DOC-HO-20481-2026" in line
    assert "(in force from Jan 1, 2026)" in line
    # the original version, never the amendment that came after the loss date
    assert "2026-10-28" not in line and "-A1" not in line
    assert "Oct 28" not in line  # nor the amendment's date in the display format


def test_link_date_matches_the_version_searched(client):
    choose_role(client, "eli.brooks")
    for claim in ("JVM-CL-260014", "JVM-CL-250902"):
        page = _search(client, claim, "zzqx vrrk plom")
        searched = re.search(
            r"<code>([A-Z0-9-]+)</code> \(effective ([A-Z][a-z]{2} \d{1,2}, \d{4})\)", page
        )
        assert searched, claim
        line = _link_line(page)
        assert f"<code>{searched.group(1)}</code>" in line, claim
        assert f"(in force from {searched.group(2)})" in line, claim
