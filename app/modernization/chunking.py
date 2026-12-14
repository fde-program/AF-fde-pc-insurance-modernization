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
# a list item like "- **Named insured:** Avery Holloway"
_PERSONAL_ITEM = re.compile(
    r"^(\s*[-*]\s+\**\s*(?:" + _LABEL + r")\s*:?\s*\**\s*:?)[^\n]*$",
    re.MULTILINE | re.IGNORECASE,
)
_LABEL_AT_START = re.compile(r"^\s*(?:\||[-*]\s)?\s*\**\s*(?:" + _LABEL + r")", re.IGNORECASE)
# a plain key-value line like "Named insured: Avery Holloway" (the colon is required, so prose
# that happens to start with "Residence premises ..." is left alone)
_PERSONAL_PLAIN = re.compile(
    r"^(\s*\**\s*(?:" + _LABEL + r")\s*\**\s*:\s*\**)[^\n]*$",
    re.MULTILINE | re.IGNORECASE,
)
# anything that still looks like a label at the start of a row or list item after redaction
_LEFTOVER = re.compile(
    r"^\s*(?:(?:\||[-*]\s)\s*\**\s*(?:" + _LABEL + r")\b"
    r"|\**\s*(?:" + _LABEL + r")\s*\**\s*:)[^\n]*$",
    re.MULTILINE | re.IGNORECASE,
)
_HEADING = re.compile(r"^(#{2,3}) (.+)$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Chunk:
    doc_id: str
    seq: int
    section: str  # the section the chunk starts in
    sections: tuple[str, ...]  # every section the chunk touches, in order
    text: str


class RedactionError(ValueError):
    """A personal label was found in a shape the redactor doesn't handle."""


def _withhold_cells(match: re.Match[str]) -> str:
    cells = match.group(2).split("|")[1:]
    return match.group(1) + "".join(f"| {WITHHELD} " for _ in cells) + "|"


def redact_policy_document(text: str) -> str:
    """Withhold the value of every personal row (table) or item (list) in a document.

    Fails loudly instead of letting a new document format slip through: if a personal label
    still sits at the start of a row or list item afterwards with a value next to it, it raises.
    """
    clean = _PERSONAL_ROW.sub(_withhold_cells, text)
    clean = _PERSONAL_ITEM.sub(rf"\1 {WITHHELD}", clean)
    clean = _PERSONAL_PLAIN.sub(rf"\1 {WITHHELD}", clean)
    for line in _LEFTOVER.findall(clean):
        value = _LABEL_AT_START.sub("", line, count=1).replace(WITHHELD, "")
        if re.sub(r"[|*:\s]", "", value):
            raise RedactionError("a personal field is not redacted; check the document format")
    return clean


def split_text(
    text: str,
    *,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
    separators: tuple[str, ...] = SEPARATORS,
) -> list[str]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap must be at least 0 and smaller than chunk_size")
    pieces = _split_pieces(text, chunk_size, separators)
    return [c for c in (s.strip() for s in _merge(pieces, chunk_size, chunk_overlap)) if c]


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


def _merge(pieces: list[str], chunk_size: int, chunk_overlap: int) -> list[str]:
    """Pack pieces into chunks of at most chunk_size; each new chunk opens with the tail of
    the one before it (up to chunk_overlap characters) so a fact on the seam stays whole."""
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) > chunk_size:
            chunks.append(current)
            current = _tail(current, min(chunk_overlap, chunk_size - len(piece)))
        current += piece
    if current:
        chunks.append(current)
    return chunks


def chunk_policy_document(
    doc_id: str,
    text: str,
    *,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[Chunk]:
    clean = redact_policy_document(text)
    headings = [(m.start(), m.group(2).strip()) for m in _HEADING.finditer(clean)]
    chunks: list[Chunk] = []
    cursor = 0
    for seq, body in enumerate(
        split_text(clean, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    ):
        # chunks come out in document order and overlap only backwards, so search forward
        start = clean.find(body, cursor)
        if start < 0:  # pragma: no cover - split_text only strips, it never rewrites text
            raise ValueError(f"chunk {seq} of {doc_id} not found in its document")
        end = start + len(body)
        # the next chunk can only start inside this one's overlap or after it, so repeated
        # boilerplate earlier in the document can't be matched by mistake
        cursor = max(start + 1, end - chunk_overlap)
        opening = [name for pos, name in headings if pos <= start]
        inside = [name for pos, name in headings if start < pos < end]
        first = opening[-1] if opening else "Document header"
        names = tuple(dict.fromkeys([first, *inside]))
        chunks.append(Chunk(doc_id=doc_id, seq=seq, section=first, sections=names, text=body))
    return chunks


def policy_document_paths(root: Path) -> list[Path]:
    """Every policy document under root, README files left out, in a stable order."""
    return sorted(p for p in root.rglob("*.md") if p.name != "README.md")
