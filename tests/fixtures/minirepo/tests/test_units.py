import pytest

from minirepo import parse_size


@pytest.mark.parametrize(
    ("text", "expected"), [("10", 10), ("4k", 4096), ("2MB", 2 * 1024**2), (" 3b ", 3)]
)
def test_parse_size(text, expected):
    assert parse_size(text) == expected


def test_parse_size_bad_unit():
    with pytest.raises(ValueError):
        parse_size("3q")


class TestErrors:
    def test_not_a_number(self):
        with pytest.raises(ValueError, match="invalid size"):
            parse_size("abc")
