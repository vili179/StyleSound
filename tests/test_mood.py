import json
from importlib import resources

import pytest

from stylesound.color import hex_to_lab
from stylesound.genres import GENRES
from stylesound.mood import TAG_MOODS, Mood, color_mood, compare, describe, outfit_mood, tags_mood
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


def test_a_song_is_compared_on_the_axis_where_it_differs_most() -> None:
    outfit = Mood(0, 0)
    assert compare(Mood(0.1, 0.1), outfit) == "same mood as your outfit"
    assert compare(Mood(-0.6, 0.2), outfit) == "a bit darker than your outfit"
    assert compare(Mood(0.2, 0.6), outfit) == "a bit livelier than your outfit"


def test_every_known_song_has_a_place_and_its_own_video() -> None:
    text = resources.files("stylesound").joinpath("known_songs.json").read_text(encoding="utf-8")
    songs = json.loads(text)
    assert len({song["video"] for song in songs}) == len(songs)
    for song in songs:
        assert set(song["tags"]) <= set(TAG_MOODS), song["title"]
        assert set(song["genres"]) <= set(GENRES), song["title"]
        assert len(song["video"]) == 11
