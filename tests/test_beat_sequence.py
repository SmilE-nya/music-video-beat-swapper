import pytest

from beat_sequence import SequenceError, parse_sequence, reorder_groups


def test_parse_valid_sequence():
    assert parse_sequence("3, 2,1,4") == [3, 2, 1, 4]


@pytest.mark.parametrize(
    "text",
    ["", "1,,2", "1,2,2", "1,2,4", "1,2,a", "0,1"],
)
def test_parse_invalid_sequence(text):
    with pytest.raises(SequenceError):
        parse_sequence(text)


def test_reorder_groups_keeps_incomplete_tail():
    assert reorder_groups([1, 2, 3, 4, 5, 6, 7], [2, 1]) == [
        2,
        1,
        4,
        3,
        6,
        5,
        7,
    ]
