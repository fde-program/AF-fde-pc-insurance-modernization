"""Personal details come out of claim text in code before an assistant reads it (Dana, 29 Dec)."""

from __future__ import annotations

import pytest

from app.config import Settings
from app.db import connect
from app.seed import seed_database
from app.storm_pipeline.redact import RedactionLeft, Redactor, redactor_for
from scripts import claims_set, storm_addon


def a_redactor() -> Redactor:
    return Redactor(
        holder_name="Merritt Oakshade",
        property_address="15 Lark Quarry Road, Sorrel Flats, WA",
        policy_number="JVM-HO-74371",
        people=[
            ("policyholder", "", "the customer"),
            ("contractor", "Wrenfield Carpentry", "rebuild"),
            ("contractor", "Dorrin Haulage", "clearing"),
            ("partner", "Saddle Creek Home Assist", "filed the report"),
        ],
    )


def test_names_become_roles_numbered_in_name_order():
    text = a_redactor().clean(
        "Merritt Oakshade called. Dorrin Haulage cleared it; Wrenfield Carpentry will rebuild. "
        "Saddle Creek Home Assist filed. Mr Oakshade says thanks."
    )
    assert text == (
        "[policyholder] called. [contractor 1] cleared it; [contractor 2] will rebuild. "
        "[partner] filed. Mr [policyholder] says thanks."
    )


def test_a_single_contractor_has_no_number():
    one = Redactor(
        holder_name="Sage Whitcomb",
        property_address="230 Old Orchard Way, Fernwick, OR",
        policy_number="JVM-HO-74346",
        people=[("contractor", "Fernwick Glass and Gutter", "glass")],
    )
    # The town inside the business name goes with the name, not as an address.
    assert one.clean("Fernwick Glass and Gutter came out.") == "[contractor] came out."


def test_address_phone_email_policy_and_as400_come_out():
    text = a_redactor().clean(
        "At 15 Lark Quarry Road, call 509-555-0142 or m.o@example.com about policy JVM-HO-74371 "
        "(also JVM-HO-11111). Old ref AS400-000000 and AS/400 123456. Next door: 17 Mill Pond Lane."
    )
    for gone in ("Lark", "509", "@", "74371", "11111", "AS400", "400 123456", "Mill Pond"):
        assert gone not in text
    assert text.count("[address]") == 2
    assert "[phone]" in text and "[email]" in text and text.count("[policy]") == 2


def test_lower_case_words_that_match_a_name_part_stay():
    holder = Redactor(
        holder_name="Avery Hill",
        property_address="1 Elm Road, Town, WA",
        policy_number="JVM-HO-1",
    )
    assert holder.clean("The tree fell down the hill.") == "The tree fell down the hill."


def test_check_fails_closed_and_names_only_the_kind():
    redactor = a_redactor()
    with pytest.raises(RedactionLeft) as stopped:
        redactor.check("Dorrin Haulage, 509-555-0142")
    assert "Dorrin" not in str(stopped.value) and "509" not in str(stopped.value)
    assert "contractor name" in str(stopped.value) and "phone" in str(stopped.value)


def test_restore_puts_business_names_back_but_never_the_policyholder():
    redactor = a_redactor()
    note = redactor.restore("[contractor 1] cleared it for [policyholder]; [partner] filed.")
    assert note == "Dorrin Haulage cleared it for [policyholder]; Saddle Creek Home Assist filed."


@pytest.fixture(scope="module")
def addon_db(tmp_path_factory):
    folder = tmp_path_factory.mktemp("redact")
    settings = Settings(database_path=folder / "desk.db", outbox_ledger_path=folder / "ledger.log")
    seed_database(settings.database_path)
    claims_set.load(settings, claims_set.DEFAULT_SET)
    storm_addon.load(settings)
    return settings.database_path


def test_every_addon_text_comes_out_clean(addon_db):
    """Every paper and history line of the 26 add-on claims and their older claims is clean."""
    with connect(addon_db) as connection:
        claims = [
            r[0] for r in connection.execute("SELECT DISTINCT submission_id FROM cs_storm_papers")
        ]
        assert sum(c.startswith("RB-") for c in claims) == 26  # plus the older claims' papers
        for claim in claims:
            redactor = redactor_for(connection, claim)
            texts = [
                r[0]
                for r in connection.execute(
                    "SELECT e.body FROM cs_storm_papers p "
                    "JOIN evidence e ON e.evidence_number = p.document_id "
                    "WHERE p.submission_id = ?",
                    (claim,),
                )
            ]
            texts += [
                f"{r[0]} {r[1]}"
                for r in connection.execute(
                    "SELECT name, text FROM cs_storm_history WHERE submission_id = ?", (claim,)
                )
            ]
            for text in texts:
                cleaned = redactor.safe(text)
                for party in redactor.parties:
                    if party.name:
                        assert party.name.lower() not in cleaned.lower()


def test_an_unknown_report_has_no_redactor(addon_db):
    with connect(addon_db) as connection, pytest.raises(LookupError):
        redactor_for(connection, "RB-0000")
