"""Week 2 day 6: chunking baseline for the policy documents library.

Load -> redact -> split. Embedding and indexing come later in the week; this module only turns
one policy document into chunks a retriever could store. Standard library only, no network.

Split is recursive: try markdown section headings first, then blank lines, then lines, then
words, then characters, and only go finer when a piece is still bigger than ``chunk_size``.
Pieces are then merged back up to ``chunk_size`` and each new chunk starts with up to
``chunk_overlap`` characters carried over from the end of the last one.

Policyholder details (named insured, addresses, vehicle reference) are withheld *before* the
split, so no chunk ever holds them. That keeps the rule that they never go to a model, a hosted
embedding service or a log line, no matter what we do with the chunks later.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

CHUNK_SIZE = 800
CHUNK_OVERLAP = 120  # 15% of CHUNK_SIZE
SEPARATORS = ("\n## ", "\n### ", "\n\n", "\n", " ", "")

WITHHELD = "[withheld]"
_PERSONAL_LABELS = ("named insured", "residence premises", "garaging address", "vehicle reference")
_LABEL = "|".join(re.escape(label) for label in _PERSONAL_LABELS)
# a table row whose first cell is a personal label, any number of columns, bold or not
_PERSONAL_ROW = re.compile(
    r"^(\|\s*\**\s*(?:" + _LABEL + r")\s*:?\s*\**\s*)((?:\|[^|\n]*)+?)\|?[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)
# a "label: value" line, plain or as a bullet, numbered item or quote, bold or not:
# "Named insured: ...", "- **Named insured:** ...", "1. Named insured: ...", "> Named insured: ..."
_PERSONAL_PAIR = re.compile(
    r"^([ \t]*(?:>[ \t]*)*(?:(?:[-*+]|\d+[.)])[ \t]+)?\**[ \t]*(?:" + _LABEL + r")"
    r"[ \t]*\**[ \t]*:[ \t]*\**)[^\n]*$",
    re.MULTILINE | re.IGNORECASE,
)
# fail-closed checks, run after redaction:
# a line that starts (after any markup) with a label and has a ":" or "|" after it, and
# a label followed by ":" anywhere in a line. Either way only [withheld] may follow.
_LABEL_LINE = re.compile(
    r"^[ \t>|*+\-\d.)]*(?:" + _LABEL + r")([^\n]*)$", re.MULTILINE | re.IGNORECASE
)
_LABEL_COLON = re.compile(r"(?:" + _LABEL + r")[ \t]*\**[ \t]*:([^\n]*)", re.IGNORECASE)
_HEADING = re.compile(r"^(#{2,3}) (.+)$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Chunk:
    doc_id: str
    seq: int
    section: str  # the section the chunk starts in
    sections: tuple[str, ...]  # every section the chunk touches, in order
    text: str
    start: int = -1  # where the chunk starts in the redacted document text


class RedactionError(ValueError):
    """A personal label was found in a shape the redactor doesn't handle."""


def _withhold_cells(match: re.Match[str]) -> str:
    cells = match.group(2).split("|")[1:]
    return match.group(1) + "".join(f"| {WITHHELD} " for _ in cells) + "|"


def _only_withheld(rest: str) -> bool:
    return not re.sub(r"[|*:\s]", "", rest.replace(WITHHELD, ""))


# the start of a new field or block: a heading, table row, bullet, quote, or "Something:" line
_NEW_BLOCK = re.compile(r"^(?:#|\||[-*+>]|\d+[.)]|[^\s:][^:\n]{0,40}:)")


def _withhold_continuations(text: str) -> str:
    """Withhold lines that carry on a personal "label: value" field onto the next lines.

    A value can wrap: "Named insured:" with the name indented on the next line, or an address
    split over two or three lines. After a personal label, every following line that is
    indented is withheld; if the label line had no value, the next non-blank line is too,
    unless it clearly starts a new field or block. A blank line ends the field.
    """
    out: list[str] = []
    in_field = False
    need_value = False
    for line in text.split("\n"):
        match = _PERSONAL_PAIR.match(line)
        if match:
            in_field = True
            need_value = not line[match.end(1) :].strip()
            out.append(line)
            continue
        if in_field and line.strip():
            prefix = re.match(r"[ \t>]*", line).group(0)  # indent and quote markers
            indented = bool(re.search(r"[ \t]{2,}|\t|^[ \t]", prefix))
            if indented or (need_value and not _NEW_BLOCK.match(line[len(prefix) :])):
                out.append(prefix + WITHHELD)
                need_value = False
                continue
        in_field = False
        need_value = False
        out.append(line)
    return "\n".join(out)


def redact_policy_document(text: str) -> str:
    """Withhold the value of every personal field in a document (table row or label: value).

    Fails closed: if a personal label is still followed by anything but [withheld] in a shape
    that looks like a field, it raises instead of letting a new document format slip through.
    """
    clean = _PERSONAL_ROW.sub(_withhold_cells, text)
    clean = _withhold_continuations(clean)
    clean = _PERSONAL_PAIR.sub(rf"\1 {WITHHELD}", clean)
    for match in _LABEL_LINE.finditer(clean):
        rest = match.group(1)
        if (":" in rest or "|" in rest) and not _only_withheld(rest):
            raise RedactionError("a personal field is not redacted; check the document format")
    for match in _LABEL_COLON.finditer(clean):
        if not _only_withheld(match.group(1)):
            raise RedactionError("a personal field is not redacted; check the document format")
    return clean


def _check_sizes(chunk_size: int, chunk_overlap: int) -> None:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap must be at least 0 and smaller than chunk_size")


def split_text(
    text: str,
    *,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
    separators: tuple[str, ...] = SEPARATORS,
) -> list[str]:
    _check_sizes(chunk_size, chunk_overlap)
    return [body for _, body in _split_spans(text, chunk_size, chunk_overlap, separators)]


def _split_spans(
    text: str, chunk_size: int, chunk_overlap: int, separators: tuple[str, ...]
) -> list[tuple[int, str]]:
    """Chunks with the offset where each one starts in text, worked out while splitting."""
    spans = []
    for start, raw in _merge(
        _split_pieces(text, chunk_size, separators), chunk_size, chunk_overlap
    ):
        body = raw.strip()
        if body:
            spans.append((start + len(raw) - len(raw.lstrip()), body))
    return spans


def _split_pieces(text: str, chunk_size: int, separators: tuple[str, ...]) -> list[str]:
    """Cut text into pieces no bigger than chunk_size, at the coarsest separator that works.

    The separator stays on the front of the piece that follows it, so joining the pieces gives
    back the original text exactly.
    """
    if len(text) <= chunk_size:
        return [text]
    for i, sep in enumerate(separators):
        if sep == "":
            return [text[j : j + chunk_size] for j in range(0, len(text), chunk_size)]
        if sep not in text:
            continue
        parts = text.split(sep)
        pieces = [parts[0]] + [sep + p for p in parts[1:]]
        out: list[str] = []
        for piece in pieces:
            if not piece:
                continue
            if len(piece) <= chunk_size:
                out.append(piece)
            else:
                out.extend(_split_pieces(piece, chunk_size, separators[i + 1 :]))
        return out
    # no separator left that splits it: cut by characters so the size limit still holds
    return [text[j : j + chunk_size] for j in range(0, len(text), chunk_size)]


def _tail(text: str, limit: int) -> str:
    """The last `limit` characters of text, starting at a line or word break when there is one."""
    if limit <= 0:
        return ""
    tail = text[-limit:]
    if len(text) > limit and not text[-limit - 1].isspace():
        breaks = [i for i, ch in enumerate(tail) if ch.isspace()]
        if breaks:
            tail = tail[breaks[0] + 1 :]
    return tail


def _merge(pieces: list[str], chunk_size: int, chunk_overlap: int) -> list[tuple[int, str]]:
    """Pack pieces into chunks of at most chunk_size; each new chunk opens with the tail of
    the one before it (up to chunk_overlap characters) so a fact on the seam stays whole.

    Pieces join back to the original text exactly, so each chunk's start offset is known
    without searching for it.
    """
    chunks: list[tuple[int, str]] = []
    current, start, pos = "", 0, 0
    for piece in pieces:
        if current and len(current) + len(piece) > chunk_size:
            chunks.append((start, current))
            tail = _tail(current, min(chunk_overlap, chunk_size - len(piece)))
            start += len(current) - len(tail)
            current = tail
        if not current:
            start = pos
        current += piece
        pos += len(piece)
    if current:
        chunks.append((start, current))
    return chunks


def chunk_policy_document(
    doc_id: str,
    text: str,
    *,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[Chunk]:
    _check_sizes(chunk_size, chunk_overlap)
    clean = redact_policy_document(text)
    headings = [(m.start(), m.group(2).strip()) for m in _HEADING.finditer(clean)]
    chunks: list[Chunk] = []
    spans = _split_spans(clean, chunk_size, chunk_overlap, SEPARATORS)
    for seq, (start, body) in enumerate(spans):
        end = start + len(body)
        opening = [name for pos, name in headings if pos <= start]
        inside = [name for pos, name in headings if start < pos < end]
        first = opening[-1] if opening else "Document header"
        names = tuple(dict.fromkeys([first, *inside]))
        chunks.append(
            Chunk(doc_id=doc_id, seq=seq, section=first, sections=names, text=body, start=start)
        )
    return chunks


def policy_document_paths(root: Path) -> list[Path]:
    """Every policy document under root, README files left out, in a stable order."""
    return sorted(p for p in root.rglob("*.md") if p.name != "README.md")
