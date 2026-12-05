"""Text helpers."""

from __future__ import annotations

import re


def slugify(text: str, sep: str = "-") -> str:
    """Lowercase `text` and join its words with `sep`.

    :param text: the text to convert.
    :param sep: the separator between words.
    """
    words = re.findall(r"[a-z0-9]+", text.lower())
    return sep.join(words)


def truncate(text: str, width: int, placeholder: str = "...") -> str:
    """Shorten `text` to at most `width` characters, ending with `placeholder`."""
    if width < len(placeholder):
        raise ValueError("width is smaller than the placeholder")
    if len(text) <= width:
        return text
    return text[: width - len(placeholder)] + placeholder
