import pytest

from agent_state_mapper.services.file import FileUtil


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Avaya 01", "Avaya 01"),
        ("  Équipe 東京  ", "Équipe 東京"),
        ("North.East... . ", "North.East"),
        ("", "unnamed"),
        (" \t ", "unnamed"),
        (".", "unnamed"),
        ("..", "unnamed"),
        (" . . ", "unnamed"),
        (r"../West\ACD", ".._West_ACD"),
        ("CON", "_CON"),
        ("nul.txt", "_nul.txt"),
        (" LpT1... ", "_LpT1"),
        ("COM9.log", "_COM9.log"),
        ("CONnections", "CONnections"),
    ],
)
def test_sanitize_filename(value, expected):
    assert FileUtil.sanitize_filename(value) == expected


@pytest.mark.parametrize("character", list('<>:"/\\|?*') + ["\x00", "\t", "\n", "\x1f"])
def test_sanitize_filename_replaces_invalid_character(character):
    assert FileUtil.sanitize_filename(f"North{character}East") == "North_East"
