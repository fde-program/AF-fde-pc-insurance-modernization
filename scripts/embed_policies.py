"""T10: embed the policy document chunks once and cache the vectors.

    uv run python -m scripts.embed_policies          # counts and cost estimate only
    uv run python -m scripts.embed_policies --yes    # embed what's missing, save the cache

Sends only redacted chunks (the Day 6 chunker withholds policyholder details first) to Titan
Text Embeddings V2 at 512 dimensions. The key is read from the environment, never printed.
Then start the desk with LOSS_DESK_POLICY_SEARCH=meaning to search by meaning.
"""

from __future__ import annotations

import sys

from app.modernization.chunking import WITHHELD
from app.modernization.policy_search import (
    DOCUMENT_FOLDERS,
    VECTOR_CACHE,
    CachedEmbedder,
    PolicySearch,
    TitanEmbedder,
)

PRICE_PER_MILLION_TOKENS = 0.02  # Titan Text Embeddings V2, on-demand


def main(argv: list[str]) -> None:
    texts = [chunk.text for chunk in PolicySearch(DOCUMENT_FOLDERS).all_chunks()]
    cache = CachedEmbedder(TitanEmbedder(), VECTOR_CACHE)
    todo = cache.missing(texts)
    tokens = sum(len(t) for t in todo) // 4
    cost = tokens / 1_000_000 * PRICE_PER_MILLION_TOKENS
    print(
        f"Chunks: {len(texts)}, still to embed: {len(todo)}, about {tokens:,} tokens, ${cost:.4f}"
    )
    if not todo or "--yes" not in argv:
        return
    assert all(WITHHELD in t or "Named insured" not in t for t in todo)
    cache.embed(todo)
    cache.save()
    print(f"Saved {len(cache.vectors)} vectors to {VECTOR_CACHE.name}")


if __name__ == "__main__":
    main(sys.argv[1:])
