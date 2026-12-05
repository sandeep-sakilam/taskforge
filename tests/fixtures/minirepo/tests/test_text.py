import pytest

from minirepo import slugify, truncate


def test_slugify_basic():
    assert slugify("Hello World") == "hello-world"


def test_slugify_sep():
    assert slugify("A b  C", sep="_") == "a_b_c"


def test_slugify_empty():
    assert slugify("") == ""


def test_truncate_short():
    assert truncate("abc", 5) == "abc"


def test_truncate_long():
    assert truncate("abcdefgh", 6) == "abc..."


def test_truncate_bad_width():
    with pytest.raises(ValueError):
        truncate("abc", 2)
