"""Week 2 day 6: size the policy documents library and show the chunking baseline.

    uv run python -m scripts.corpus_inventory
    uv run python -m scripts.corpus_inventory --chunk-size 500 --overlap 75

Prints counts only (documents, characters, estimated tokens, chunks). It never prints document
text, so no policyholder detail ends up in a terminal or a log. No network, no model.
"""

from __future__ import annotations

import argparse
import re
import statistics
from collections import Counter
from pathlib import Path

from app.modernization.chunking import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    chunk_policy_document,
    policy_document_paths,
)

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "fixtures" / "policy_documents"
CHARS_PER_TOKEN = 4  # rough rule for English prose; good enough to compare with a 200K window
WHOLE_CORPUS_LIMIT = 200_000  # tokens: under this, put it all in the prompt and skip RAG
SECTION = re.compile(r"\n(?=#{2,3} )")


def kind(path: Path) -> str:
    name = path.stem
    product = "homeowners" if "-HO-" in name else "auto" if "-PA-" in name else "other"
    return f"{product} (amended)" if re.search(r"-A\d+$", name) else product


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chunk-size", type=int, default=CHUNK_SIZE)
    parser.add_argument("--overlap", type=int, default=CHUNK_OVERLAP)
    parser.add_argument("--docs", type=Path, default=DOCS, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    paths = policy_document_paths(args.docs)
    if not paths:
        print(f"No policy documents found under {args.docs}")
        return 1
    texts = {p: p.read_text(encoding="utf-8") for p in paths}
    chars = sum(len(t) for t in texts.values())
    tokens = chars // CHARS_PER_TOKEN
    kinds = Counter(kind(p) for p in paths)
    sections = [len(s) for t in texts.values() for s in SECTION.split(t)]

    chunks = [
        c
        for p, t in texts.items()
        for c in chunk_policy_document(
            p.stem, t, chunk_size=args.chunk_size, chunk_overlap=args.overlap
        )
    ]
    sizes = [len(c.text) for c in chunks]
    stored = sum(sizes)

    print(f"Policy documents: {len(paths)}")
    for name, count in sorted(kinds.items()):
        print(f"  {name}: {count}")
    print(f"Characters: {chars:,}")
    print(f"Estimated tokens (chars / {CHARS_PER_TOKEN}): {tokens:,}")
    fits = "yes, skip RAG" if tokens < WHOLE_CORPUS_LIMIT else "no, needs retrieval"
    print(f"Fits a {WHOLE_CORPUS_LIMIT:,}-token window whole: {fits}")
    print(
        f"Sections: {len(sections)}, median {statistics.median(sections):.0f} chars, "
        f"largest {max(sections)}"
    )
    print(f"Chunking: size {args.chunk_size}, overlap {args.overlap}")
    print(
        f"  chunks: {len(chunks)}, median {statistics.median(sizes):.0f} chars, "
        f"largest {max(sizes)}, smallest {min(sizes)}"
    )
    print(f"  stored characters: {stored:,} ({stored / chars - 1:+.0%} against the documents)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
