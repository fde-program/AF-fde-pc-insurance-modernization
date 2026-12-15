"""T9: rerun the policy library check.

    uv run python -m scripts.policy_library_check

Prints counts, policy numbers, claim numbers and document ids only. It never
prints policyholder details, and it changes nothing.
"""

from __future__ import annotations

from pathlib import Path

from app.config import Settings
from app.db import connect
from app.modernization.policy_library import LibraryReport, build_report

ROOT = Path(__file__).resolve().parent.parent
DOCUMENT_FOLDERS = (ROOT / "fixtures/policy_documents", ROOT / "fixtures/policy_documents/corpus")
EXTRACT_DIR = ROOT / "fixtures/polaris"


def render(report: LibraryReport) -> str:
    out = [f"Policy documents read: {report.document_count}", ""]
    out.append("Policies in the desk and the Polaris extracts")
    for row in report.policies:
        docs = ", ".join(row.document_ids) or "none"
        note = f"  ({row.note})" if row.note else ""
        out.append(f"  {row.policy_number}  [{', '.join(row.sources)}]  {row.status}: {docs}{note}")
    counts: dict[str, int] = {}
    for row in report.policies:
        counts[row.status] = counts.get(row.status, 0) + 1
    out.append("  Totals: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))

    out += ["", "Extract rows the import sets aside (kept, not fixed)"]
    out += [f"  {ext}  {policy}  {reason}" for ext, policy, reason in report.set_aside_rows] or [
        "  none"
    ]

    unknown_terms = len(report.unknown_term_documents)
    out += [
        "",
        f"Documents for 2023/2024 terms, unknown until Agnes's team confirms: {unknown_terms}",
    ]

    out += ["", f"Policies with more than one document: {len(report.multi_document)}"]
    for policy, documents in report.multi_document:
        out.append(f"  {policy}")
        out += [f"    {doc}  in force {start} to {end}" for doc, start, end in documents]

    out += ["", "Claims and what the adjuster sees"]
    for claim in report.claims:
        out.append(
            f"  {claim.claim_number}  {claim.policy_number}  loss {claim.loss_date}  "
            f"coverage gen {claim.coverage_generation}  {claim.status}"
        )
        out.append(f"    {claim.adjuster_sees}")
    return "\n".join(out)


def main() -> None:
    settings = Settings.from_env()
    connection = connect(settings.database_path)
    try:
        print(render(build_report(connection, EXTRACT_DIR, DOCUMENT_FOLDERS)))
    finally:
        connection.close()


if __name__ == "__main__":
    main()
