"""Step 10: dates and amounts in each paper's fields. The paper's text is never read here."""

from __future__ import annotations

from collections import defaultdict

from app.storm_pipeline.checks import dollars, finding, read_date

STEP = "paper_checks"
MONEY_PAPERS = ("estimate", "invoice", "receipt")


def check(state: dict) -> list:
    storm = read_date(state["storm_date"])
    version = state.get("evidence_version", "")
    papers = state.get("papers", [])
    out = []
    money = [p for p in papers if p["kind"] in MONEY_PAPERS]
    reports = [p for p in papers if p["kind"] == "contractor_report"]
    for p in money:
        doc, label = p["document_id"], p["number"] or p["document_id"]
        dated = read_date(p["dated"])
        if dated is None:
            out.append(
                finding(
                    f"paper-unreadable-date:{doc}",
                    "evidence",
                    STEP,
                    f"Couldn't read the date on {doc}; check by hand.",
                    doc,
                    version,
                )
            )
        elif dated < storm:
            text = (
                f"{p['kind'].capitalize()} {label} ({doc}) is dated {dated.isoformat()},"
                f" before the storm on {storm.isoformat()}."
            )
            for r in reports:
                if r["corrected_date"] and r["issued_by"] and r["issued_by"] == p["issued_by"]:
                    text += (
                        f" A later paper from {r['issued_by']} ({r['document_id']}, dated"
                        f" {r['dated']}) gives {r['corrected_date']} as the date of the work."
                    )
            text += _later_paper(p, money, papers, storm)
            out.append(finding(f"paper-before-storm:{doc}", "fraud_flag", STEP, text, doc, version))
        if p["total_cents"] is None:
            out.append(
                finding(
                    f"paper-unreadable-total:{doc}",
                    "evidence",
                    STEP,
                    f"Couldn't read the total on {doc}; check by hand.",
                    doc,
                    version,
                )
            )
        elif p["lines_cents"] and sum(p["lines_cents"]) != p["total_cents"]:
            out.append(
                finding(
                    f"lines-total:{doc}",
                    "fraud_flag",
                    STEP,
                    f"{label} ({doc}): the lines add up to {dollars(sum(p['lines_cents']))} but"
                    f" the total says {dollars(p['total_cents'])}.",
                    doc,
                    version,
                )
            )
    groups = defaultdict(list)
    for p in money:
        if p["number"] and p["total_cents"] is not None:
            groups[(p["issued_by"], p["number"])].append(p)
    for (issuer, number), copies in groups.items():
        if len({c["total_cents"] for c in copies}) > 1:
            listed = "; ".join(
                f"{dollars(c['total_cents'])} ({c['document_id']}, arrived {c['arrives_on']})"
                for c in copies
            )
            out.append(
                finding(
                    f"same-number-two-totals:{number}",
                    "fraud_flag",
                    STEP,
                    f"{number} from {issuer} is on file {len(copies)} times with different"
                    f" totals: {listed}.",
                    copies[-1]["document_id"],
                    version,
                )
            )
    elsewhere = state.get("money_elsewhere", [])
    for p in money:
        if not p["number"] or not p["issued_by"]:
            continue
        # Same number from the same firm on another claim (T31). The same firm with different
        # numbers is ordinary (RB-7815's roofer works on many claims) and never matches.
        others = [
            e for e in elsewhere if e["number"] == p["number"] and e["issued_by"] == p["issued_by"]
        ]
        if others:
            listed = ", ".join(f"{e['submission_id']} ({e['document_id']})" for e in others)
            out.append(
                finding(
                    f"same-number-other-claim:{p['document_id']}",
                    "fraud_flag",
                    STEP,
                    f"{p['kind'].capitalize()} {p['number']} from {p['issued_by']}"
                    f" ({p['document_id']}) is also on file on another claim: {listed}.",
                    p["document_id"],
                    version,
                )
            )
    for r in reports:
        if not r["number"] or r["total_cents"] is None:
            continue
        for p in money:
            if p["number"] == r["number"] and p["total_cents"] not in (None, r["total_cents"]):
                out.append(
                    finding(
                        f"report-disagrees:{r['document_id']}",
                        "fraud_flag",
                        STEP,
                        f"{r['issued_by']}'s report {r['document_id']} gives"
                        f" {dollars(r['total_cents'])} for {r['number']}; the paper"
                        f" {p['document_id']} gives a total of {dollars(p['total_cents'])}.",
                        r["document_id"],
                        version,
                    )
                )
    return out


def _later_paper(p: dict, money: list, papers: list, storm) -> str:
    """The customer's correction, as facts (RB-7816): a later paper of the same kind from the
    same firm, dated after the storm, and the customer's message that came with it, named by id.
    Neither message text nor paper text is read."""
    arrived = p["arrives_on"] or ""
    for later in money:
        dated = read_date(later["dated"])
        if (
            later is p
            or later["kind"] != p["kind"]
            or not p["issued_by"]
            or later["issued_by"] != p["issued_by"]
            or dated is None
            or dated < storm
            or (later["arrives_on"] or "") < arrived
        ):
            continue
        label = later["number"] or later["document_id"]
        text = (
            f" A later {later['kind']} {label} from {later['issued_by']} ({later['document_id']},"
            f" dated {dated.isoformat()}) is on file"
        )
        notes = [
            m["document_id"]
            for m in papers
            if m["kind"] == "customer_message" and m["arrives_on"] == later["arrives_on"]
        ]
        if notes:
            text += f", with a customer message sent the same day ({', '.join(notes)})"
        return text + "."
    return ""
