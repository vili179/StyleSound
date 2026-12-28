import json
from pathlib import Path

import numpy as np
import pytest

from stylesound.color import COLOR_NAMES, hex_to_lab, lab_to_hex, name_color, shown_name


@pytest.mark.parametrize(
    ("value", "expected"),
    [("#ffffff", (100, 0, 0)), ("#000000", (0, 0, 0)), ("#ff0000", (53.24, 80.09, 67.20))],
)
def test_lab_matches_published_values(value: str, expected: tuple[float, ...]) -> None:
    assert hex_to_lab(value) == pytest.approx(expected, abs=0.05)


@pytest.mark.parametrize("value", ["#000000", "#ffffff", "#db7e25", "#2a4346", "#0000ff"])
def test_hex_survives_a_round_trip(value: str) -> None:
    assert lab_to_hex(hex_to_lab(value)) == value


@pytest.mark.parametrize(
    ("value", "name"),
    [
        ("#111111", "black"),
        ("#808080", "gray"),
        ("#fafafa", "white"),
        ("#e53935", "red"),
        ("#6d4c41", "brown"),
        ("#f48fb1", "pink"),
        ("#1a237e", "blue"),
    ],
)
def test_names_common_clothing_colors(value: str, name: str) -> None:
    assert name_color(hex_to_lab(value)) == name


def test_names_agree_with_the_held_out_survey_colors() -> None:
    rows = json.loads(Path(__file__).with_name("color_names_test.json").read_text())
    correct = sum(name_color(hex_to_lab(value)) == name for _, name, value in rows)
    # The measured value is in docs/evaluation.md; this only catches a regression.
    assert correct / len(rows) > 0.9


def test_every_color_gets_a_known_name() -> None:
    rng = np.random.default_rng(0)
    for lab in rng.uniform([0, -100, -100], [100, 100, 100], (300, 3)):
        assert name_color(lab) in COLOR_NAMES


@pytest.mark.parametrize(
    ("value", "name"),
    [("#f5e6d8", "cream"), ("#d8c3a5", "beige"), ("#a0a4a8", "gray"), ("#d69004", "yellow")],
)
def test_words_shown_to_people(value: str, name: str) -> None:
    assert shown_name(hex_to_lab(value)) == name
