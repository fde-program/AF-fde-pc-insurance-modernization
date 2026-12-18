"""T12: run the policy search questions and show every miss.

    uv run python -m scripts.eval_policy_search              # keyword, meaning and hybrid
    uv run --env-file .env python -m scripts.eval_policy_search --refresh-snapshot
    uv run python -m scripts.eval_policy_search --heldout     # the held-out caller questions

Meaning and hybrid use the committed vector snapshot, so the run needs no network.
--refresh-snapshot embeds anything missing (the question set's policy documents and the
questions) through the gateway and rewrites the snapshot.
Exits 1 if any passage comes from the wrong policy or version.
"""

from __future__ import annotations

import sys
import time

from app.modernization.policy_eval import HELDOUT, load_cases, recall_at_5, run, scorecard
from app.modernization.policy_search import (
    DOCUMENT_FOLDERS,
    VECTOR_CACHE,
    CachedEmbedder,
    EmbeddingUnavailable,
    PolicySearch,
    SnapshotEmbedder,
    TitanEmbedder,
    write_snapshot,
)
from app.seed import CLAIMS
from scripts.embed_policies import BATCH, PAUSE


def refresh_snapshot(search: PolicySearch) -> None:
    # Only what the question set touches: the gateway allows a limited number of calls a day.
    cache = CachedEmbedder(TitanEmbedder(), VECTOR_CACHE)
    every = load_cases() + load_cases(HELDOUT)  # one snapshot holds both sets
    policies = set()
    for case in every:
        policies.add(
            case.get("policy")
            or next(c["policy"] for c in CLAIMS if c["claim_number"] == case["claim"])
        )
    chunks = [c.text for p in policies for d in search.library.get(p, []) for c in search.chunks(d)]
    texts = chunks + [c["question"] for c in every]
    todo = list(dict.fromkeys(cache.missing(texts)))
    print(f"Still to embed: {len(todo)}", flush=True)
    done, wait = 0, 2.0
    while done < len(todo):
        batch = todo[done : done + BATCH]
        try:
            cache.embed(batch)
        except EmbeddingUnavailable as exc:
            if "429" not in str(exc) or wait > 600:
                cache.save()
                raise
            time.sleep(wait)  # the gateway's per-minute limit: back off, then retry
            wait *= 2
            continue
        done, wait = done + len(batch), 2.0
        cache.save()  # keep progress, so a rerun picks up where this stopped
        print(f"  {done}/{len(todo)}", flush=True)
        time.sleep(PAUSE)
    write_snapshot(cache.vectors, (CachedEmbedder.key(t) for t in texts))
    print(f"Snapshot written: {len(set(texts))} vectors")


def main(argv: list[str]) -> int:
    search = PolicySearch(DOCUMENT_FOLDERS)
    if "--refresh-snapshot" in argv:
        refresh_snapshot(search)
    search.embedder = SnapshotEmbedder()
    failed = False
    heldout = "--heldout" in argv
    cases = load_cases(HELDOUT) if heldout else None
    for mode in ("keyword", "meaning") if heldout else ("keyword", "meaning", "hybrid", "rrf"):
        rows = run(search, mode, cases)
        card = scorecard(rows)
        print(
            f"\n== {mode} retrieval scorecard: "
            + ", ".join(f"{k} {v:.2f}" for k, v in card.items() if v is not None)
        )
        print(
            f"\n== {mode}: recall@5 {recall_at_5(rows):.0%} "
            f"({sum(r.hit for r in rows)}/{len(rows)})"
        )
        for r in rows:
            flag = "HIT " if r.hit else "MISS"
            print(
                f"{flag} {r.case_id}  {r.question}\n"
                f"       expected: {r.expected}\n       got:      {r.got}"
            )
            if r.wrong_policy:
                print("       WRONG POLICY OR VERSION")
                failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
