from __future__ import annotations

import pytest

from filters.localized_command_filter import parse_localized_command


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("бан", ""),
        ("Бан 1h spam", "1h spam"),
        ("  бан  \n1h\nspam  ", "1h\nspam"),
        ("бананів", None),
        ("не бан", None),
    ],
)
def test_parse(text: str, expected: str | None) -> None:
    assert parse_localized_command(text, "бан") == expected


def test_command_is_matched_literally() -> None:
    assert parse_localized_command("b.n", "b.n") == ""  # ruff: ignore[compare-to-empty-string]
    assert parse_localized_command("bxn", "b.n") is None
