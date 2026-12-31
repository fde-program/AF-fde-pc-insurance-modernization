"""Personal details out of claim text, in plain code, before either assistant reads it.

Dana's rule (29 Dec): the AI may read the made-up claims, their notes, messages and papers,
once personal details are taken out in code first. This module is that step.

- The policyholder's name, and every name on the claim's people list, become a role token:
  ``[policyholder]``, ``[partner]``, ``[contractor]`` (``[contractor 1]``, ``[contractor 2]``
  when there are several, numbered in name order so the same claim always reads the same).
- The claim's street address, any other street address, phone numbers, email addresses and
  policy numbers become ``[address]``, ``[phone]``, ``[email]``, ``[policy]``.
- AS400 case references are removed outright (``AS400-000000`` included: it means "unknown"),
  and the archive's "[AS400 DMS migration ...]" stamp reads "[from the old system]".

``Redactor.check`` fails closed: every tool calls it on what it returns, so a new paper format
that slips past the cleaning stops the tool instead of reaching the model.
Business names (contractor, partner) can be put back with ``restore`` for the adjuster's note;
the policyholder's name never is.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from app.modernization.evidence_prompt import AS400_REF, EMAIL, PHONE

# The archive's migration stamp ("[AS400 DMS migration 2026-01-15]") is not a case reference,
# but it names the old system's id space, so it goes the same way.
MIGRATION_TAG = re.compile(r"\[\s*AS\s*(?:/\s*)?400\b[^\]]*\]", re.IGNORECASE)
POLICY = re.compile(r"\bJVM-HO-\d+\b", re.IGNORECASE)
STREET_WORDS = (
    "Street|St|Road|Rd|Lane|Ln|Avenue|Ave|Drive|Dr|Court|Ct|Way|Boulevard|Blvd|Place|Pl"
    "|Circle|Cir|Close|Terrace|Trail|Row|Crescent|Parkway|Pkwy|Highway|Hwy"
)
STREET = re.compile(rf"\b\d{{1,6}}\s+(?:[A-Z][\w'-]*\s+){{1,4}}(?:{STREET_WORDS})\b\.?")
ROLE_WORDS = {
    "policyholder": "policyholder",
    "partner": "partner",
    "contractor": "contractor",
    "public_adjuster": "public adjuster",
}


class RedactionLeft(RuntimeError):
    """Something personal is still in text that was about to reach a model."""


@dataclass(frozen=True, slots=True)
class Party:
    key: str  # the token the model sees, e.g. "[contractor 2]"
    role: str
    name: str  # never shown to a model
    about: str


# A courtesy title and the name after it ("Mrs Pell", "Dr. Ana Ruiz"): a person the people list
# doesn't name. Caught by shape, so a name nobody listed still doesn't reach a model.
TITLED_NAME = re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Mx|Dr)\.?\s+(?:[A-Z][\w'-]+)(?:\s+[A-Z][\w'-]+)?")


def _token(role: str, number: int | None, prefix: str = "") -> str:
    word = prefix + ROLE_WORDS.get(role, role.replace("_", " "))
    return f"[{word}]" if number is None else f"[{word} {number}]"


def _parties(holder_name: str, people: list[tuple[str, str, str]], prefix: str = "") -> list[Party]:
    by_role: dict[str, list[tuple[str, str]]] = {}
    for role, name, about in people:
        if role == "policyholder":
            continue
        by_role.setdefault(role, []).append((name.strip(), about))
    found = [
        Party(
            _token("policyholder", None, prefix),
            "policyholder",
            holder_name.strip(),
            "the customer",
        )
    ]
    for role in sorted(by_role):
        named = sorted(by_role[role])
        for number, (name, about) in enumerate(named, start=1):
            number_or_none = number if len(named) > 1 else None
            found.append(Party(_token(role, number_or_none, prefix), role, name, about))
    return found


class Redactor:
    def __init__(
        self,
        *,
        holder_name: str,
        property_address: str,
        policy_number: str,
        people: list[tuple[str, str, str]] = (),
        prefix: str = "",
    ) -> None:
        """``prefix`` marks tokens from another claim ("older claim " gives
        "[older claim contractor]"), so they never read as this claim's people."""
        self.parties = _parties(holder_name, list(people), prefix)
        self._street = property_address.split(",")[0].strip()
        self._address = property_address.strip()
        self._policy = policy_number.strip()
        holder = self.parties[0].name
        # Longest first, so "Saddle Creek Home Assist" goes before any shorter name inside it.
        names = sorted(
            ((p.name, p.key) for p in self.parties if p.name), key=lambda item: -len(item[0])
        )
        self._names = [(re.compile(rf"\b{re.escape(n)}\b", re.IGNORECASE), k) for n, k in names]
        # Parts of the policyholder's name, capitalised only, so "Hill" goes but "hill" stays.
        parts = [w if w[:1].isupper() else w.capitalize() for w in holder.split() if len(w) >= 3]
        self._holder_parts = [re.compile(rf"\b{re.escape(w)}\b") for w in parts]

    def clean(self, text: str | None) -> str:
        text = text or ""
        text = MIGRATION_TAG.sub("[from the old system]", text)
        text = AS400_REF.sub("", text)
        text = EMAIL.sub("[email]", text)
        text = PHONE.sub("[phone]", text)
        for literal in (self._address, self._street):
            if literal:
                text = re.sub(re.escape(literal), "[address]", text, flags=re.IGNORECASE)
        text = STREET.sub("[address]", text)
        for pattern, key in self._names:
            text = pattern.sub(key, text)
        for pattern in self._holder_parts:
            text = pattern.sub(self.parties[0].key, text)
        text = TITLED_NAME.sub("[person]", text)
        if self._policy:
            text = re.sub(re.escape(self._policy), "[policy]", text, flags=re.IGNORECASE)
        text = POLICY.sub("[policy]", text)
        return re.sub(r"[ \t]{2,}", " ", text).strip()

    def leftovers(self, text: str) -> list[str]:
        """What personal kinds are still in text (empty when clean)."""
        found = []
        lowered = text.lower()
        for party in self.parties:
            if party.name and party.name.lower() in lowered:
                found.append(f"{party.role} name")
        if any(p.search(text) for p in self._holder_parts):
            found.append("policyholder name")
        if TITLED_NAME.search(text):
            found.append("person's name")
        if self._street and self._street.lower() in lowered:
            found.append("street address")
        if STREET.search(text):
            found.append("street address")
        if self._policy and self._policy.lower() in lowered or POLICY.search(text):
            found.append("policy number")
        if PHONE.search(text):
            found.append("phone")
        if EMAIL.search(text):
            found.append("email")
        if AS400_REF.search(text) or "as400" in lowered:
            found.append("AS400 reference")
        return sorted(set(found))

    def check(self, text: str) -> str:
        left = self.leftovers(text)
        if left:
            # Names the kinds, never the values, so the error itself is safe to log.
            raise RedactionLeft("personal details left in text: " + ", ".join(left))
        return text

    def safe(self, text: str | None) -> str:
        """Clean, then check: what every assistant tool returns."""
        return self.check(self.clean(text))

    def restore(self, text: str) -> str:
        """Put contractor and partner names back for the adjuster. Never the policyholder's."""
        for party in sorted(self.parties, key=lambda p: -len(p.key)):
            if party.role != "policyholder" and party.name:
                text = text.replace(party.key, party.name)
        return text


def redactor_for(connection: sqlite3.Connection, submission_id: str, prefix: str = "") -> Redactor:
    """The redactor for one storm report (RB-...) or an older claim (JVM-CL-...).

    Built from the claim's policy and its report's people list. An older claim uses the people
    list of any storm report filed for it; with none, the policy alone (its papers then still go
    through the current claim's redactor and the courtesy-title catch).
    """
    if submission_id.upper().startswith("JVM-CL-"):
        query = (
            "SELECT p.holder_name, p.property_address, p.policy_number, c.id FROM claims c "
            "JOIN policies p ON p.id = c.policy_id WHERE c.claim_number = ?"
        )
    else:
        query = (
            "SELECT p.holder_name, p.property_address, p.policy_number, c.id"
            " FROM fnol_submissions s JOIN claims c ON c.id = s.claim_id"
            " JOIN policies p ON p.id = c.policy_id WHERE s.submission_id = ?"
        )
    row = connection.execute(query, (submission_id,)).fetchone()
    if row is None:
        raise LookupError(f"no claim for report {submission_id}")
    people = connection.execute(
        "SELECT sp.role, sp.name, sp.about FROM cs_storm_people sp"
        " JOIN fnol_submissions s ON s.submission_id = sp.submission_id WHERE s.claim_id = ?",
        (row[3],),
    ).fetchall()
    return Redactor(
        holder_name=row[0],
        property_address=row[1],
        policy_number=row[2],
        people=[(r[0], r[1], r[2]) for r in people],
        prefix=prefix,
    )
