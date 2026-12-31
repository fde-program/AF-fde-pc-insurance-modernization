"""The AS400 patterns stay fast on long runs of spaces (CodeQL polynomial-ReDoS alerts, #94),
and still match what they matched before."""

from __future__ import annotations

import time

import pytest

from app.modernization.evidence_prompt import AS400_REF
from app.storm_pipeline.redact import MIGRATION_TAG

LONG = "as" + " " * 50_000 + "x"


@pytest.mark.parametrize("pattern", [AS400_REF, MIGRATION_TAG])
def test_a_long_run_of_spaces_is_quick(pattern):
    start = time.perf_counter()
    pattern.search(LONG)
    pattern.search("[" + LONG)
    assert time.perf_counter() - start < 0.5


@pytest.mark.parametrize(
    "text",
    ["AS400-123456", "as 400 1234", "AS/400 #98765", "AS / 400: 55555", "as/400_00001234"],
)
def test_the_reference_shapes_still_match(text):
    assert AS400_REF.search(text)


@pytest.mark.parametrize("text", ["[AS400 case]", "[ as/400 migrated ]", "[AS / 400]"])
def test_the_migration_tags_still_match(text):
    assert MIGRATION_TAG.search(text)


def test_near_misses_still_dont_match():
    assert not AS400_REF.search("AS 4000")
    assert not AS400_REF.search("ASAP 400 1234")
