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
_PERSONAL_ROWS = ("Named insured", "Residence premises", "Garaging address", "Vehicle reference")
_PERSONAL_ROW = re.compile(
    r"^(\|\s*(?:" + "|".join(map(re.escape, _PERSONAL_ROWS)) + r")\s*\|)[^|\n]*(\|)\s*$",
    re.MULTILINE,
)
_HEADING = re.compile(r"^(#{2,3}) (.+)$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class Chunk:
    doc_id: str
    seq: int
    section: str  # the section the chunk starts in
    sections: tuple[str, ...]  # every section the chunk touches, in order
    text: str


def redact_policy_document(text: str) -> str:
    """Replace the detail cell of every personal row in the declarations table."""
    return _PERSONAL_ROW.sub(rf"\1 {WITHHELD} \2", text)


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


def _merge(pieces: list[str], chunk_size: int, chunk_overlap: int) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for piece in pieces:
        if current and length + len(piece) > chunk_size:
            chunks.append("".join(current))
            # carry whole trailing pieces into the next chunk, up to chunk_overlap characters
            while current and (length > chunk_overlap or length + len(piece) > chunk_size):
                length -= len(current.pop(0))
        current.append(piece)
        length += len(piece)
    if current:
        chunks.append("".join(current))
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
        cursor = start + 1
        opening = [name for pos, name in headings if pos <= start]
        inside = [name for pos, name in headings if start < pos < end]
        first = opening[-1] if opening else "Document header"
        names = tuple(dict.fromkeys([first, *inside]))
        chunks.append(Chunk(doc_id=doc_id, seq=seq, section=first, sections=names, text=body))
    return chunks


def policy_document_paths(root: Path) -> list[Path]:
    """Every policy document under root, README files left out, in a stable order."""
    return sorted(p for p in root.rglob("*.md") if p.name != "README.md")
