from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

import pytest

from app.db import connect
from app.modernization.policy_library import (
    HAS_DOCUMENTS,
    UNKNOWN,
    build_report,
    document_in_force,
    load_documents,
)
from app.seed import seed_database
from scripts.policy_library_check import DOCUMENT_FOLDERS, EXTRACT_DIR, render


@pytest.fixture
def report(tmp_path):
    path = tmp_path / "t9.db"
    seed_database(path)
    connection = connect(path)
    try:
        yield build_report(connection, EXTRACT_DIR, DOCUMENT_FOLDERS)
    finally:
        connection.close()


def _policy(report, number):
    return next(row for row in report.policies if row.policy_number == number)


def _claim(report, number):
    return next(row for row in report.claims if row.claim_number == number)


def test_every_desk_and_extract_policy_is_listed(report):
    numbers = {row.policy_number for row in report.policies}
    assert numbers == {
        "JVM-HO-17254",
        "JVM-HO-19307",
        "JVM-HO-20481",
        "JVM-HO-22118",
        "JVM-PA-18732",
        "JVM-PA-21040",
    }
    assert report.document_count == 215


def test_22118_is_unknown_and_its_row_stays_set_aside(report):
    row = _policy(report, "JVM-HO-22118")
    assert row.status == UNKNOWN
    assert row.document_ids == []
    assert [(ext, policy) for ext, policy, _ in report.set_aside_rows] == [
        ("extract_0043", "JVM-HO-22118")
    ]


def test_2023_and_2024_terms_are_unknown_not_missing(report):
    assert len(report.unknown_term_documents) == 35
    assert _policy(report, "JVM-HO-17254").status == UNKNOWN
    claim = _claim(report, "JVM-CL-250871")
    assert claim.status == UNKNOWN
    assert claim.document_id is None
    assert "returns no passage" in claim.adjuster_sees


def test_amended_policy_uses_the_version_in_force_on_the_loss_date(report):
    claim = _claim(report, "JVM-CL-260014")
    assert claim.status == HAS_DOCUMENTS
    assert claim.document_id == "JVM-DOC-HO-20481-2026"
    documents = load_documents(DOCUMENT_FOLDERS)["JVM-HO-20481"]
    assert document_in_force(documents, date(2026, 10, 27)).document_id == "JVM-DOC-HO-20481-2026"
    assert (
        document_in_force(documents, date(2026, 10, 28)).document_id == "JVM-DOC-HO-20481-2026-A1"
    )
    multi = dict(report.multi_document)["JVM-HO-20481"]
    assert multi == [
        ("JVM-DOC-HO-20481-2026", date(2026, 1, 1), date(2026, 10, 27)),
        ("JVM-DOC-HO-20481-2026-A1", date(2026, 10, 28), date(2026, 12, 31)),
    ]


def test_old_format_coverage_is_called_out_without_an_amount(report):
    claim = _claim(report, "JVM-CL-250902")
    assert claim.coverage_generation == 1
    assert "Dwelling" in claim.lines_not_migrated
    assert "$0" not in claim.adjuster_sees


def test_no_document_on_the_loss_date_returns_no_passage(report):
    documents = load_documents(DOCUMENT_FOLDERS)["JVM-HO-20481"]
    assert document_in_force(documents, date(2025, 6, 1)) is None


def test_script_output_has_no_policyholder_details(report):
    text = render(report)
    for detail in (
        "Holloway",
        "Avery",
        "Lantern Pine",
        "Riley North",
        "Moss Harbor",
        "Ellery",
        "AS400",
    ):
        assert detail not in text


def test_check_changes_no_record(tmp_path):
    path = tmp_path / "t9.db"
    seed_database(path)
    before = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    connection = connect(path)
    try:
        build_report(connection, EXTRACT_DIR, DOCUMENT_FOLDERS)
    finally:
        connection.close()
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == before
