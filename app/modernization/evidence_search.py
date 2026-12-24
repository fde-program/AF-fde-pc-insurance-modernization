"""T4: find the right evidence note when the question uses different words.

Runs entirely on the desk's own machine: no network, no AI service, no new libraries, and the
same question always gives the same answer. Nothing here logs a question or a note.

How it ranks one claim's notes:

- Words are cut to a simple stem, so "roofing" meets "roof" and "replaced" meets "replace".
- A small claims vocabulary groups words that mean the same thing to an adjuster ("outbuilding",
  "shed", "detached garage"; "repair", "fix", "replace"). A note gets full credit for the
  question's own word and part credit (CONCEPT_WEIGHT) for a word from the same group.
- Negatives: opposite states sit in the same group ("moving" and "stationary", "broken" and
  "intact", "wet" and "dry"), so "was the vehicle moving?" finds the note that says it was
  stationary. Words like "not", "no" and "never" are never used to drop a note: a note that
  says "no water got in" is the answer to "did water get in?".
- Scores use BM25 over the claim's own notes, so a word that appears in every note counts for
  little. Notes from other claims are never read.
- Only notes scoring at least RELATIVE_CUTOFF of the best note come back, so a note that
  merely shares one common word with the question is left out.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from app.modernization.contracts import EvidenceRetriever, RetrievalHit
from app.repositories import Repositories

CONCEPT_WEIGHT = 0.5  # a same-meaning word counts half as much as the question's own word
RELATIVE_CUTOFF = 0.5  # return notes scoring at least half the best note's score
K1 = 1.2
B = 0.75

_WORD = re.compile(r"[a-z0-9]+")
NEGATIONS = frozenset({"not", "no", "never", "none", "nothing", "without", "nor"})
# The common English stop-word list (the one NLTK ships), plus question filler. A word in the
# claims vocabulary below is never treated as a stop word, and negations are handled apart.
_STOP_WORDS = frozenset(
    """a about above after again against all am an and any are as at be because been before
    being below between both but by can could did do does doing down during each few for from
    further had has have having he her here hers herself him himself his how i if in into is it
    its itself just me might more most my myself now of off on once only or other our ours
    ourselves out over own same she should so some such than that the their theirs them
    themselves then there these they this those through to too under until up very was we were
    what when where which while who whom whose why will with would yet you your yours yourself
    yourselves""".split()
)

# Words an adjuster treats as the same thing. Opposite states share a group on purpose.
CONCEPTS: dict[str, str] = {
    "outbuilding": "detached structure structures outbuilding outbuildings garage shed barn "
    "carport workshop",
    "attachment": "attached attach joined join connected connect detached freestanding "
    "free-standing standalone",
    "roof": "roof roofs roofing shingle shingles sheathing decking rafter rafters purlin "
    "purlins underlayment",
    "repair": "repair repairs repaired fix fixing fixed mend replace replaced replacement "
    "restore rebuild patch",
    "cost": "cost costs price total estimate quote quoted bid invoice amount charge",
    "motion": "moving move moved motion stationary stopped parked driving driven travelling "
    "traveling rolling",
    "start": "begin began begun start started starting onset",
    "time": "time hour hours morning evening night overnight",
    "wind": "wind winds windy gust gusts gale storm windstorm blew blown",
    "tree": "tree trees branch branches limb limbs oak maple trunk",
    "water": "water wet dry dried drying rain rained leak leaking leaks moisture damp soaked "
    "saturated flood flooding seepage",
    "interior": "inside interior indoors",
    "dwelling": "home house dwelling residence",
    "window": "window windows glass pane panes glazing",
    "breakage": "broken broke break smashed shattered cracked intact undamaged fine works working",
    "condition": "sound solid rot rotted rotten decayed weak worn wear",
    "electricity": "power electricity electric electrical outage blackout",
    "pump": "pump sump",
    "fence": "fence fencing",
    "age": "old age aged older newer since installed",
    "stain": "stain stains stained discoloration",
    "mold": "mold mould mildew fungus",
    "food": "food freezer fridge refrigerator groceries spoiled spoilage meat",
    "basement": "basement cellar",
    "furnace": "furnace boiler hvac heating heater",
    "lodging": "staying stay living live hotel lodging displaced relocated",
    "ownership": "belong belongs belonged own owner owned owns",
    "inspection": "inspect inspected inspection inspector survey assessment",
    "photo": "photo photos picture pictures image images",
    "vehicle": "vehicle car auto truck",
    "impact": "hit struck strike contact collision impact crash",
    "removal": "remove removal removed lift lifted haul",
    "covering": "tarp tarped tarping cover covered covering sheeting",
}


def stem(word: str) -> str:
    """A small, predictable suffix trim; not a full stemmer."""
    for suffix in ("ings", "ing", "ies", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)] + ("y" if suffix == "ies" else "")
            break
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    return word


def _build_concepts() -> dict[str, tuple[str, ...]]:
    found: dict[str, set[str]] = {}
    for name, members in CONCEPTS.items():
        for member in members.split():
            for part in (member, member.replace("-", "")):
                found.setdefault(stem(part), set()).add(name)
    return {key: tuple(sorted(value)) for key, value in found.items()}


CONCEPT_OF = _build_concepts()
_STOP = frozenset(
    w
    for w in _STOP_WORDS
    if stem(w) not in CONCEPT_OF and stem(w.replace("-", "")) not in CONCEPT_OF
)


def tokens(text: str) -> list[str]:
    """Stemmed content words. Negation words and filler words are dropped from scoring."""
    text = (
        text.lower().replace("\u2019", "'").replace("can't", "can not").replace("won't", "will not")
    )
    text = text.replace("n't", " not").replace("free-standing", "freestanding")
    return [stem(w) for w in _WORD.findall(text) if w not in _STOP and w not in NEGATIONS]


def features(stems: Iterable[str]) -> Counter[tuple[str, str]]:
    out: Counter[tuple[str, str]] = Counter()
    for word in stems:
        out[("w", word)] += 1
        for concept in CONCEPT_OF.get(word, ()):
            out[("c", concept)] += 1
    return out


def note_text(note: dict[str, Any]) -> str:
    return f"{note['title']} {note['category']} {note['body']}"


def score_notes(question: str, notes: Sequence[dict[str, Any]]) -> list[tuple[float, str]]:
    """BM25 score of each note for the question: (score, evidence_number), best first."""
    asked = set(features(tokens(question)))
    if not asked or not notes:
        return []
    docs = [(note["evidence_number"], tokens(note_text(note))) for note in notes]
    counts = [(number, features(words), len(words)) for number, words in docs]
    n = len(counts)
    avg_len = sum(length for _, _, length in counts) / n or 1.0
    df: Counter[tuple[str, str]] = Counter()
    for _, feats, _ in counts:
        df.update(set(feats))
    scored: list[tuple[float, str]] = []
    for number, feats, length in counts:
        norm = K1 * (1 - B + B * length / avg_len)
        total = 0.0
        for feature in asked:
            tf = feats.get(feature, 0)
            if not tf:
                continue
            idf = math.log(1 + (n - df[feature] + 0.5) / (df[feature] + 0.5))
            weight = 1.0 if feature[0] == "w" else CONCEPT_WEIGHT
            total += weight * idf * tf * (K1 + 1) / (tf + norm)
        scored.append((round(total, 3), number))
    return sorted(scored, key=lambda item: (-item[0], item[1]))


@dataclass(slots=True)
class ConceptEvidenceRetriever(EvidenceRetriever):
    """Local note search for one claim: stems, a claims vocabulary, BM25 and negatives."""

    repositories: Repositories

    def search(self, claim_number: str, query: str, *, limit: int = 5) -> list[RetrievalHit]:
        claim = self.repositories.get_claim(claim_number)
        if claim is None:
            return []
        notes = {note["evidence_number"]: note for note in claim["evidence"]}
        scored = [item for item in score_notes(query, list(notes.values())) if item[0] > 0]
        if not scored:
            return []
        best = scored[0][0]
        return [
            RetrievalHit(
                evidence_number=number,
                title=notes[number]["title"],
                excerpt=notes[number]["body"][:180],
                score=score,
            )
            for score, number in scored
            if score >= RELATIVE_CUTOFF * best
        ][:limit]
