"""A policyholder's street address never reaches the embedding model, house number included."""

from app.modernization.policy_search import withhold_from_question


def test_street_number_and_address_are_withheld():
    address = "57 Example Lane, Testville, OR"
    clean = withhold_from_question("roof leak at 57 Example Lane", ("Pat Sample", address))
    assert "57" not in clean
    assert "example" not in clean.lower()
    assert "roof leak" in clean


def test_other_numbers_stay():
    clean = withhold_from_question("is the $2,500 deductible per claim", ("57 Example Lane",))
    assert "2,500" in clean


def test_one_digit_house_number_is_withheld():
    clean = withhold_from_question("water at 7 Example Lane", ("7 Example Lane",))
    assert "7" not in clean
