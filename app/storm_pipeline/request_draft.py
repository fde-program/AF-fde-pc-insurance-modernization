"""Step 14: a fixed-template draft asking the customer for what's missing (T29).

It is the only step that writes words for a customer, so it gets a RequestView (submission id
and missing items) and nothing else: no finding, past claim or hold. Nothing is sent: the
draft waits on the adjuster's page. A draft the latest check no longer needs is withdrawn.
Safe to repeat: drafts are keyed by claim and item.
"""

from __future__ import annotations

import re

from app.storm_pipeline.store import Store

ASKABLE = re.compile(r"^(a photo|a clearer photo|a repair estimate)")
TEMPLATE = (
    "Hello, this is Juniper Vale about storm report {submission_id}. To keep your file moving,"
    " could you send us {item}? You can reply to this message with it. Thank you."
)


def item_key(item: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", item.lower()).strip("-")


def drafts_for(store: Store, view: dict) -> list[dict]:
    claim = view["submission_id"]
    missing = view.get("missing")
    if missing is None:  # this run didn't check the file (a return job): change nothing
        return []
    wanted = {item_key(i): i for i in missing if ASKABLE.match(i)}
    out = []
    for key, item in wanted.items():
        text = TEMPLATE.format(submission_id=claim, item=item)
        store.put_draft(claim, key, item, text, "draft")
        out.append({"id": f"draft:{key}", "item": item, "text": text, "status": "draft"})
    for key, row in store.drafts(claim).items():
        if key not in wanted:
            if row["status"] != "withdrawn":
                store.put_draft(claim, key, row["item"], row["text"], "withdrawn")
            out.append(
                {
                    "id": f"draft:{key}",
                    "item": row["item"],
                    "text": row["text"],
                    "status": "withdrawn",
                }
            )
    return out
