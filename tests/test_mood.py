import pytest

from stylesound.color import hex_to_lab
from stylesound.mood import TAG_MOODS, color_mood, describe, outfit_mood, tags_mood
from stylesound.palette import Swatch


def test_corners_of_the_scale() -> None:
    white, black = color_mood(hex_to_lab("#ffffff")), color_mood(hex_to_lab("#000000"))
    assert white.valence == pytest.approx(0.69 / 0.91 * 2 - 1, abs=1e-3)
    assert white.arousal == pytest.approx(-1, abs=1e-3)
    assert black.valence == pytest.approx(-1)


def test_vivid_colors_are_livelier_and_light_colors_more_pleasant() -> None:
    vivid, pale, dark = (color_mood(hex_to_lab(c)) for c in ("#e53935", "#ffcdd2", "#4a1512"))
    assert vivid.arousal > pale.arousal
    assert pale.valence > dark.valence


def test_outfit_mood_follows_the_larger_color() -> None:
    red, black = hex_to_lab("#e53935"), hex_to_lab("#111111")
    mostly_red = outfit_mood([Swatch(red, 0.9), Swatch(black, 0.1)])
    mostly_black = outfit_mood([Swatch(black, 0.9), Swatch(red, 0.1)])
    assert mostly_red.valence > mostly_black.valence
    assert mostly_red.arousal > mostly_black.arousal


@pytest.mark.parametrize("value", ["#ffff00", "#000000", "#ffffff", "#0000ff"])
def test_outfit_mood_stays_on_the_plane(value: str) -> None:
    mood = outfit_mood([Swatch(hex_to_lab(value), 1.0)])
    assert -1 <= mood.valence <= 1
    assert -1 <= mood.arousal <= 1


def test_tags_without_a_position_are_ignored() -> None:
    assert tags_mood(["film", "happy"]) == (TAG_MOODS["happy"], 0)
    assert tags_mood(["film"]) is None


def test_a_mood_is_described_by_its_nearest_tag() -> None:
    assert describe(TAG_MOODS["romantic"])[0] == "romantic"
