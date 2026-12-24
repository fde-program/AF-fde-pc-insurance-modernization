"""Five made-up open storm claims for the reading-time check (T3) and the note search (T4).

They live in their own fixture file and are not part of the desk's start-up data: changing
SEED_VERSION to add them would make every existing local desk reload and lose its records.
`add_storm_claims` only adds. It never deletes or changes a row, and it skips a claim that is
already there, so running it twice is harmless.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from app.config import FIXTURES_DIR
from app.db import transaction
from app.seed import MIRROR_GENERATED_AT

STORM_CLAIMS_FILE = FIXTURES_DIR / "storm_claims" / "storm_claims.json"


def load_storm_claims(path: Path = STORM_CLAIMS_FILE) -> dict[str, Any]:
    return json.loads(path.read_text())


def storm_notes(claim_number: str, path: Path = STORM_CLAIMS_FILE) -> list[dict[str, Any]]:
    data = load_storm_claims(path)
    claim = next(c for c in data["claims"] if c["claim_number"] == claim_number)
    return claim["evidence"]


def add_storm_claims(database_path: Path, path: Path = STORM_CLAIMS_FILE) -> list[str]:
    """Add the storm claims to an already seeded database. Returns the claim numbers added."""
    data = load_storm_claims(path)
    added: list[str] = []
    with transaction(database_path) as connection:
        for policy in data["policies"]:
            connection.execute(
                """
                INSERT OR IGNORE INTO policies(
                    policy_number, holder_name, property_address, effective_date,
                    expiry_date, status, coverage_json, mirror_updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    policy["policy_number"],
                    policy["holder_name"],
                    policy["property_address"],
                    policy["effective_date"],
                    policy["expiry_date"],
                    policy["status"],
                    json.dumps(policy["coverage"], sort_keys=True),
                    MIRROR_GENERATED_AT,
                ),
            )
        for claim in data["claims"]:
            exists = connection.execute(
                "SELECT 1 FROM claims WHERE claim_number = ?", (claim["claim_number"],)
            ).fetchone()
            if exists:
                continue
            policy = connection.execute(
                "SELECT id, coverage_json FROM policies WHERE policy_number = ?",
                (claim["policy"],),
            ).fetchone()
            cursor = connection.execute(
                """
                INSERT INTO claims(
                    claim_number, policy_id, incident_date, loss_type, summary, location,
                    coverage_snapshot_json, status, assigned_actor_id, created_by, created_at,
                    legacy_case_ref
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim["claim_number"],
                    policy["id"],
                    claim["incident_date"],
                    claim["loss_type"],
                    claim["summary"],
                    claim["location"],
                    policy["coverage_json"],  # coverage frozen at first notice, as the desk does
                    claim["status"],
                    data["assigned"],
                    data["created_by"],
                    claim["created_at"],
                    f"AS400-{885000 + int(claim['claim_number'][-3:])}",
                ),
            )
            claim_id = cursor.lastrowid
            for item in claim["evidence"]:
                connection.execute(
                    """
                    INSERT INTO evidence(
                        evidence_number, claim_id, title, category, body, source, status,
                        added_by, created_at, verified_by, verified_at, sha256
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["evidence_number"],
                        claim_id,
                        item["title"],
                        item["category"],
                        item["body"],
                        item["source"],
                        item["status"],
                        data["added_by"],
                        item["created_at"],
                        item["verified_by"],
                        item["verified_at"],
                        hashlib.sha256(item["body"].encode()).hexdigest(),
                    ),
                )
            connection.execute(
                """
                INSERT INTO claim_events(
                    claim_id, event_type, from_status, to_status, note, actor_id, created_at
                ) VALUES (?, 'CLAIM_CREATED', NULL, ?, ?, ?, ?)
                """,
                (
                    claim_id,
                    claim["status"],
                    "First notice recorded (made-up storm claim for the reading-time check).",
                    data["created_by"],
                    claim["created_at"],
                ),
            )
            added.append(claim["claim_number"])
    return added
