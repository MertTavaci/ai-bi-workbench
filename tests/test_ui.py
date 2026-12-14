"""UI tests: small helpers in ui/, and smoke tests that render each page with Streamlit's AppTest."""
from ui.data_explorer import _check_replacement

RANGE = {"puan": {"type": "range", "min": 1, "max": 5}}


def test_replacement_numbers_are_written_without_a_trailing_zero():
    assert _check_replacement("puan", "3", RANGE) == (None, "3")          # was "3.0" in a text column
    assert _check_replacement("puan", "3,5", RANGE) == (None, "3.5")      # Turkish decimal comma
    assert _check_replacement("x", " 7 ", {}, numeric=True) == (None, "7")
    assert _check_replacement("puan", "9", RANGE)[0] == "must be between 1 and 5"
    assert _check_replacement("puan", "abc", RANGE)[0] == "must be a number"
