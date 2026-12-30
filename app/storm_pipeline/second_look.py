"""The review assistant's one stronger photo look (T30, Bea's rule 3), on Claude Sonnet 5.6.

When the photo and the papers disagree, or the first look was unsure, the review assistant may ask
for one second look per claim. This is the only way it can: it names a photo id and says why.

- Only a masked copy a person has checked goes (T28): ``photos.load_for_model``. Any other photo
  is refused with no call, and the photo goes to a person.
- The first look must already be on file (the photo step's saved Haiku look for that masked copy).
  With none, there is nothing to compare: no call, a person looks.
- One call. The fixed photo prompt goes with the photo, never the reason or any claim text.
- Both answers and the reason are kept in our own store, so a rerun never repeats the call and
  the adjuster can see why it was asked. Only the parsed labels are kept, never the reply text.
- The stronger answer counts only when it is sure and not unclear; when it disagrees with a sure
  first answer, neither is taken and a person looks (``photo_look.settled_by_second_look``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.storm_pipeline import photo_look, photos
from app.storm_pipeline.assistant_loop import SWITCHED_OFF, ClaimBudget
from app.storm_pipeline.store import Store

LOG = logging.getLogger(__name__)
STEP = "review_assistant:second_look"
LABEL_KEYS = ("view", "long_standing_signs", "stories", "wall")

NOT_MASKED = "not sent: no masked copy checked by a person; a person looks at this photo"
NO_FIRST_LOOK = "not sent: no first look on file to compare with; a person looks at this photo"
NO_MODEL = "not sent: the stronger look is off; a person looks at this photo"
FAILED = "the stronger look didn't answer; a person looks at this photo"
ONE_A_CLAIM = "not sent: this claim has had its one stronger look; a person looks at this photo"
OVER_CAP = "not sent: the claim is over its token cap; a person looks at this photo"


@dataclass
class SecondLook:
    store: Store
    model: Any  # a PhotoModel (Sonnet 5.6); None or switched off = no call
    masked_dir: Path
    claim: str
    part: str  # the reported part label, the only claim fact in the prompt
    budget: ClaimBudget | None = None  # the claim's shared token cap, with the assistants

    def __call__(self, photo_id: str, reason: str) -> dict:
        saved = self.store.saved_second_look(self.claim, photo_id)
        if saved:  # a rerun never makes the call again, whether it answered or failed
            if "failed" in saved["second"]:
                return {"id": photo_id, "second_look": FAILED, "reason": saved["reason"]}
            return self._answer(photo_id, saved["first"], saved["second"], saved["reason"])
        if self.store.second_look_photos(self.claim):  # one a claim, across reruns too
            return {"id": photo_id, "second_look": ONE_A_CLAIM}
        try:
            checked = photos.load_for_model(photo_id, self.masked_dir)
        except (photos.NotAllowedForAgent, FileNotFoundError, ValueError):
            return {"id": photo_id, "second_look": NOT_MASKED}
        cached = self.store.cached_look(checked.sha256, self.part)
        if not cached or cached.get("view") in (None, "not_looked_at"):
            return {"id": photo_id, "second_look": NO_FIRST_LOOK}
        first = {k: cached[k] for k in LABEL_KEYS if k in cached}
        if self.model is None or self.model is SWITCHED_OFF:
            return {"id": photo_id, "second_look": NO_MODEL}
        held = self.budget.reserve() if self.budget else 0
        if held is None:  # the claim's shared cap (T33): no call, a person looks
            return {"id": photo_id, "second_look": OVER_CAP}
        call = {"claim": self.claim, "step": STEP, "photo_id": photo_id, "model": self.model.name}
        try:
            reply = self.model.look(
                photo_look.prompt_for(self.part), checked.data, checked.media_type
            )
        except Exception as error:  # noqa: BLE001 - the type only; a person looks
            LOG.warning("second_look_failed kind=%s", type(error).__name__)
            if self.budget:
                self.budget.release(held)
            outcome = f"error:{type(error).__name__}"
            self.store.record_call(**call, outcome=outcome, charged=0)
            self.store.save_second_look(self.claim, photo_id, reason, first, {"failed": outcome})
            return {"id": photo_id, "second_look": FAILED}
        tin, tout = reply.tokens_in or 0, reply.tokens_out or 0
        if self.budget:
            self.budget.spend(held, tin + tout)
        labels = photo_look.parse_reply(reply.text)
        self.store.record_call(
            **call,
            tokens_in=tin,
            tokens_out=tout,
            outcome="ok" if labels else "discarded",
            charged=tin + tout,
        )
        if labels is None:  # only the outcome is kept, never the reply's text
            self.store.save_second_look(
                self.claim, photo_id, reason, first, {"failed": "discarded"}
            )
            return {"id": photo_id, "second_look": FAILED}
        self.store.save_second_look(self.claim, photo_id, reason, first, labels)
        return self._answer(photo_id, first, labels, reason)

    @staticmethod
    def _answer(photo_id: str, first: dict, second: dict, reason: str) -> dict:
        # The saved first look keeps its labels, not its confidence: the two must agree.
        agree = photo_look.settled_by_second_look(second) and second["view"] == first.get("view")
        return {
            "id": photo_id,
            "first_look": first,
            "second_look": second,
            "reason": reason,
            "agree": agree,
            "next": (
                "the stronger look agrees with the first"
                if agree
                else "the two looks don't agree, or the stronger one isn't sure: a person looks"
            ),
        }
