"""Charles, 18 Dec: withhold the policyholder's address as a whole, or as its house number and
street name, never word by word, so ordinary words in a question are still searched."""

from app.modernization.policy_search import WITHHELD, withhold_from_question

ADDRESS = "418 Lantern Pine Road, Alder Fork, OR"
NAME = "Avery Holloway"


def test_ordinary_words_from_the_address_stay():
    question = "a tree fell across the road near the fork in the lane"
    assert withhold_from_question(question, (NAME, ADDRESS)) == question


def test_one_word_street_name_on_its_own_stays():
    question = "the oak by the street came down on the roof"
    assert withhold_from_question(question, ("12 Oak Street, Testville, OR",)) == question


def test_full_address_and_street_line_go():
    for question in (
        "roof leak at 418 Lantern Pine Road, Alder Fork, OR",
        "roof leak at 418 Lantern Pine Road",
    ):
        clean = withhold_from_question(question, (ADDRESS,))
        assert "418" not in clean and "Lantern" not in clean, clean
        assert clean.startswith("roof leak at")


def test_house_number_and_street_name_go():
    clean = withhold_from_question("water at 418 Lantern Pine", (ADDRESS,))
    assert "418" not in clean and "Lantern" not in clean and "Pine" not in clean
    clean = withhold_from_question("water at 418 Lantern", (ADDRESS,))
    assert "418" not in clean and "Lantern" not in clean


def test_street_name_without_the_number_goes():
    clean = withhold_from_question("water came in at Lantern Pine", (ADDRESS,))
    assert "Lantern" not in clean and "Pine" not in clean
    assert WITHHELD in clean


def test_name_parts_still_go():
    clean = withhold_from_question("Avery says Holloway's roof leaked", (NAME, ADDRESS))
    assert "Avery" not in clean and "Holloway" not in clean
    assert "roof leaked" in clean


def test_extra_spaces_and_case_do_not_let_the_address_through():
    for question in (
        "water at 418   Lantern  Pine",
        "water at 418 LANTERN PINE ROAD",
        "water at 418 Lantern Pine Road,   Alder Fork,  OR",
        "water came in at lantern\tpine",
    ):
        clean = withhold_from_question(question, (ADDRESS,))
        assert "418" not in clean and "lantern" not in clean.lower(), clean


def test_a_number_on_its_own_stays():
    question = "is the 418 day waiting period in the policy"
    assert withhold_from_question(question, (ADDRESS,)) == question


def test_underscores_do_not_let_the_address_through():
    for question in ("water at 418_Lantern_Pine", "roof at 418_Lantern", "leak at lantern_pine"):
        clean = withhold_from_question(question, (ADDRESS,))
        assert "lantern" not in clean.lower(), clean
