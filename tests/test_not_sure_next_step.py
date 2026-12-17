"""Gareth, 17 Dec: on a "not sure" result with nothing shown, tell the adjuster where to go next,
with a link they can open. The line never appears next to a passage."""

import re

from tests.conftest import choose_role, csrf_from

LINE = "Try the caller"
QUESTIONS = [
    "zzqx vrrk plom",  # matches no word in any policy
    "what's a good pizza place near the office",
    "water came through the ceiling",
    "rain came in after the wind tore a hole in the roof",
    "how much is the house itself insured for",
]


def _search(client, claim, question):
    token = csrf_from(client.get(f"/claims/{claim}"))
    page = client.post(f"/claims/{claim}/policy-search", data={"pq": question, "csrf": token})
    return page.text.replace("&#39;", "'")


def test_line_and_link_on_a_result_with_nothing_shown(client):
    choose_role(client, "eli.brooks")
    page = _search(client, "JVM-CL-260014", "zzqx vrrk plom")
    assert "No clear match in this policy." in page
    assert "policy-hits" not in page
    assert LINE in page
    link = re.search(r'href="(/claims/JVM-CL-260014/policy/JVM-DOC-HO-20481-2026\?seq=\d+)"', page)
    assert link, "the line links to the version in force on the loss date"
    assert client.get(link.group(1)).status_code == 200


def test_line_never_appears_next_to_a_passage(client):
    choose_role(client, "eli.brooks")
    for claim in ("JVM-CL-260014", "JVM-CL-250902"):
        for question in QUESTIONS:
            page = _search(client, claim, question)
            assert ("policy-hits" in page) != (LINE in page), (claim, question)


def test_line_never_points_at_a_withheld_section_on_250902(client):
    choose_role(client, "eli.brooks")
    page = _search(client, "JVM-CL-250902", "zzqx vrrk plom")
    assert LINE in page
    link = re.search(r'href="(/claims/JVM-CL-250902/policy/[A-Z0-9-]+\?seq=\d+)"', page).group(1)
    opened = client.get(link)
    assert opened.status_code == 200
    assert "$365,000" not in opened.text and "$1,500" not in opened.text


def test_line_not_shown_for_unknown_documents(client):
    choose_role(client, "eli.brooks")
    page = _search(client, "JVM-CL-250871", "zzqx vrrk plom")
    assert LINE not in page
