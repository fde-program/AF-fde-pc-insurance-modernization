from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.modernization.chunking import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    WITHHELD,
    chunk_policy_document,
    policy_document_paths,
    redact_policy_document,
    split_text,
)
from scripts import corpus_inventory

DOCS = Path(__file__).resolve().parents[1] / "fixtures" / "policy_documents"
PERSONAL = re.compile(
    r"^\|\s*(Named insured|Residence premises|Garaging address|Vehicle reference)\s*\|"
    r"\s*([^|\n]+?)\s*\|",
    re.MULTILINE,
)


def _documents() -> list[tuple[Path, str]]:
    return [(p, p.read_text(encoding="utf-8")) for p in policy_document_paths(DOCS)]


def test_baseline_overlap_is_ten_to_twenty_percent():
    assert 0.10 * CHUNK_SIZE <= CHUNK_OVERLAP <= 0.20 * CHUNK_SIZE


def test_short_text_is_one_chunk():
    assert split_text("Coverage B covers a detached garage.") == [
        "Coverage B covers a detached garage."
    ]


def test_bad_settings_are_refused():
    with pytest.raises(ValueError):
        split_text("x", chunk_size=0)
    with pytest.raises(ValueError):
        split_text("x", chunk_size=10, chunk_overlap=10)


def test_recursive_split_keeps_a_sentence_whole():
    # the lesson's seam: a fixed cut would land inside "maximum retry count is 5, after which"
    text = (
        "A retry is attempted with exponential backoff. The base delay doubles each attempt "
        "and is capped at eight seconds.\n\nThe maximum retry count is 5, after which the job "
        "is marked failed and moved to the dead-letter queue."
    )
    chunks = split_text(text, chunk_size=160, chunk_overlap=20)
    assert any("maximum retry count is 5, after which the job" in c for c in chunks)


def test_overlap_repeats_the_tail_of_the_last_chunk():
    words = " ".join(f"w{i:03d}" for i in range(200))
    chunks = split_text(words, chunk_size=100, chunk_overlap=20)
    assert len(chunks) > 1
    for before, after in zip(chunks, chunks[1:], strict=False):
        assert before.split()[-1] in after.split()[:5]
        assert len(after) <= 100


def test_no_overlap_stores_each_word_once():
    words = " ".join(f"w{i:03d}" for i in range(200))
    chunks = split_text(words, chunk_size=100, chunk_overlap=0)
    assert " ".join(chunks).split() == words.split()


def test_chunks_never_exceed_the_size():
    for path, text in _documents():
        for chunk in chunk_policy_document(path.stem, text):
            assert len(chunk.text) <= CHUNK_SIZE, (path.name, chunk.seq)


def test_redaction_withholds_every_personal_row():
    for path, text in _documents():
        redacted = redact_policy_document(text)
        cells = [m.group(2) for m in PERSONAL.finditer(redacted)]
        assert cells and all(cell == WITHHELD for cell in cells), path.name


def test_no_chunk_holds_a_policyholder_detail():
    for path, text in _documents():
        details = [m.group(2) for m in PERSONAL.finditer(text)]
        assert details, path.name
        for chunk in chunk_policy_document(path.stem, text):
            for detail in details:
                assert detail not in chunk.text, (path.name, chunk.seq)


def test_coverage_limits_survive_whole_with_their_heading():
    text = (DOCS / "JVM-DOC-HO-20481-2026.md").read_text(encoding="utf-8")
    chunks = chunk_policy_document("JVM-DOC-HO-20481-2026", text)
    limits = [c for c in chunks if "| B. Other structures | $42,000 |" in c.text]
    assert limits
    assert all("Coverages and limits" in c.text for c in limits)


def test_chunks_carry_doc_id_order_and_section():
    text = (DOCS / "JVM-DOC-PA-18732-2026.md").read_text(encoding="utf-8")
    chunks = chunk_policy_document("JVM-DOC-PA-18732-2026", text)
    assert [c.seq for c in chunks] == list(range(len(chunks)))
    assert {c.doc_id for c in chunks} == {"JVM-DOC-PA-18732-2026"}
    assert all(c.section for c in chunks)


def test_inventory_says_the_library_needs_retrieval(capsys):
    assert corpus_inventory.main([]) == 0
    out = capsys.readouterr().out
    assert "needs retrieval" in out
    for _path, text in _documents()[:20]:
        for match in PERSONAL.finditer(text):
            assert match.group(2) not in out


def test_sections_list_every_heading_inside_the_chunk():
    heading = re.compile(r"^#{2,3} (.+)$", re.MULTILINE)
    for path, text in _documents():
        for chunk in chunk_policy_document(path.stem, text):
            assert chunk.sections[0] == chunk.section
            for name in heading.findall(chunk.text):
                assert name.strip() in chunk.sections, (path.name, chunk.seq, name)


def test_a_chunk_that_starts_mid_section_keeps_that_section():
    text = (DOCS / "JVM-DOC-HO-20481-2026.md").read_text(encoding="utf-8")
    chunks = chunk_policy_document("JVM-DOC-HO-20481-2026", text)
    mid = [c for c in chunks if not c.text.startswith("#")]
    assert mid
    for chunk in mid:
        assert chunk.section != "Document header"
        assert chunk.section not in heading_names(chunk.text)


def heading_names(text: str) -> list[str]:
    return [m.strip() for m in re.findall(r"^#{2,3} (.+)$", text, re.MULTILINE)]


def test_size_holds_when_custom_separators_cannot_split():
    text = "x" * 250
    for separators in ((), ("\n\n",)):
        chunks = split_text(text, chunk_size=100, chunk_overlap=0, separators=separators)
        assert all(len(c) <= 100 for c in chunks)
        assert "".join(chunks) == text


def test_each_chunk_opens_with_the_end_of_the_one_before():
    for path, text in _documents():
        chunks = chunk_policy_document(path.stem, text)
        for before, after in zip(chunks, chunks[1:], strict=False):
            shared = max(
                (k for k in range(1, CHUNK_OVERLAP + 1) if before.text.endswith(after.text[:k])),
                default=0,
            )
            assert shared >= 10, (path.name, after.seq)


def test_overlap_costs_about_what_the_setting_says(capsys):
    corpus_inventory.main([])
    out = capsys.readouterr().out
    growth = int(re.search(r"\(([+-]\d+)% against", out).group(1))
    assert 10 <= growth <= 25


def test_overlap_cut_starts_at_a_word():
    words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima"
    chunks = split_text(words, chunk_size=30, chunk_overlap=12)
    for chunk in chunks[1:]:
        assert chunk.split()[0] in words.split()


@pytest.mark.parametrize(
    "row",
    [
        "| Named insured | Avery Holloway |",
        "| **Named insured** | Avery Holloway |",
        "| NAMED INSURED | Avery Holloway |",
        "| Named insured | Avery Holloway | since 2019 |",
        "| Garaging address | 92 Quarry Lane |",
        "- **Named insured:** Avery Holloway",
        "- Residence premises: 418 Lantern Pine Road",
        "Named insured: Avery Holloway",
        "**Garaging address:** 92 Quarry Lane",
    ],
)
def test_redaction_handles_other_row_shapes(row):
    clean = redact_policy_document(f"## Declarations\n\n{row}\n")
    assert WITHHELD in clean
    for secret in ("Avery", "Holloway", "Quarry", "Lantern", "2019"):
        assert secret not in clean


def test_prose_that_mentions_a_label_is_left_alone():
    for text in (
        "Coverage A covers the dwelling on the residence premises.",
        "Residence premises means the one-family dwelling where you reside.",
    ):
        assert redact_policy_document(text) == text


def test_inventory_refuses_an_empty_folder(tmp_path, capsys):
    assert corpus_inventory.main(["--docs", str(tmp_path)]) == 1
    assert "No policy documents" in capsys.readouterr().out


def test_an_unknown_row_shape_fails_instead_of_leaking():
    from app.modernization.chunking import RedactionError

    with pytest.raises(RedactionError):
        redact_policy_document("| Named insured (second) | Jordan Reyes |\n")


@pytest.mark.parametrize(
    "line",
    [
        "1. Named insured: Avery Holloway",
        "2) **Residence premises:** 418 Lantern Pine Road",
        "+ Garaging address: 92 Quarry Lane",
        "> Named insured: Avery Holloway",
    ],
)
def test_redaction_handles_numbered_and_other_list_shapes(line):
    clean = redact_policy_document(f"{line}\n")
    assert WITHHELD in clean
    for secret in ("Avery", "Holloway", "Quarry", "Lantern"):
        assert secret not in clean


def test_a_label_with_a_value_mid_line_fails_closed():
    from app.modernization.chunking import RedactionError

    with pytest.raises(RedactionError):
        redact_policy_document("Contact sheet. Named insured: Jordan Reyes\n")


def test_every_chunk_text_sits_at_its_recorded_place():
    # repeated text near a seam must not pull a chunk's section from the wrong position
    from app.modernization.chunking import _split_spans

    block = "Same boilerplate line here.\n\n"
    text = "## One\n\n" + block * 6 + "## Two\n\n" + block * 6
    for start, body in _split_spans(text, 120, 30, ("\n## ", "\n\n", "\n", " ", "")):
        assert text[start : start + len(body)] == body
    for path, doc in _documents():
        clean = redact_policy_document(doc)
        for start, body in _split_spans(
            clean, 800, 120, ("\n## ", "\n### ", "\n\n", "\n", " ", "")
        ):
            assert clean[start : start + len(body)] == body, path.name


# ---- Codex review on #22: values that wrap onto the next lines ------------------------------
@pytest.mark.parametrize(
    "doc",
    [
        "Named insured:\n    Riley North\n\nCoverage A: 300,000",
        "- **Named insured:**\n  Riley North\n",
        "Named insured:\nRiley North\n\nCoverage A: 300,000",
        "Garaging address: 92 Quarry Lane\n    Bellwether, PA 19000\n",
        "Residence premises:\n\t14 Elm Street\n\tSpringfield, PA\n\tUSA\n",
        "> Named insured:\n>   Riley North\n",
    ],
)
def test_multiline_personal_fields_never_reach_a_chunk(doc):
    clean = redact_policy_document(doc)
    for secret in ("Riley", "North", "Quarry", "Bellwether", "Elm Street", "Springfield"):
        assert secret not in clean
    assert all(secret not in c for c in split_text(clean) for secret in ("Riley", "Quarry"))


def test_text_after_a_wrapped_field_is_kept():
    clean = redact_policy_document("Named insured:\n    Riley North\n\nCoverage A: 300,000")
    assert "Coverage A: 300,000" in clean
    clean = redact_policy_document("Named insured:\nPolicy period: 2026")
    assert "Policy period: 2026" in clean
