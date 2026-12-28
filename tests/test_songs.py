from typing import Any

import psycopg
import pytest

from stylesound import songs
from stylesound.mood import TAG_MOODS, Mood

HAPPY = TAG_MOODS["happy"]
Database = psycopg.Connection[Any]


def test_closest_mood_comes_first(connection: Database) -> None:
    found = songs.match(connection, HAPPY, "Pop", False, count=2)
    assert all(song.tags == ["happy"] for song in found)


def test_contradictory_tags_do_not_count_as_a_neutral_song(connection: Database) -> None:
    # "happy" and "sad" average out to almost exactly this mood; "dream" is further away.
    neutral = songs.match(connection, Mood(0.05, -0.05), "Latin", False, count=2)
    assert [s.id for s in neutral] == ["jamendo:12", "jamendo:11"]


def test_genre_is_respected(connection: Database) -> None:
    assert {s.id for s in songs.match(connection, HAPPY, "Jazz", False)} == {
        "jamendo:6",
        "jamendo:7",
    }


def test_one_song_per_artist(connection: Database) -> None:
    artists = [s.artist for s in songs.match(connection, HAPPY, "Pop", False, count=10)]
    assert len(artists) == len(set(artists)) == 6


def test_without_a_genre_the_list_is_mixed(connection: Database) -> None:
    # On distance alone, the four happy and lively pop and rock songs would fill the list.
    found = songs.match(connection, HAPPY, None, False, count=4)
    assert {"Jazz", "Latin"} <= {genre for song in found for genre in song.genres}


def test_the_seed_changes_ties_and_nothing_else(connection: Database) -> None:
    lists = {
        tuple(s.id for s in songs.match(connection, HAPPY, "Pop", False, count=1, seed=n))
        for n in range(20)
    }
    assert lists <= {("jamendo:1",), ("jamendo:2",), ("jamendo:3",)}
    assert len(lists) > 1
    assert songs.match(connection, HAPPY, "Pop", False, seed=4) == songs.match(
        connection, HAPPY, "Pop", False, seed=4
    )


def test_well_known_and_independent_songs_stay_apart(connection: Database) -> None:
    assert [s.id for s in songs.match(connection, HAPPY, None, True)] == ["youtube:hit"]
    everything = songs.match(connection, HAPPY, None, False, count=20)
    assert everything
    assert not any(s.id.startswith("youtube:") for s in everything)


def test_only_genres_that_can_fill_a_list_are_offered(connection: Database) -> None:
    assert songs.genres(connection, known=False) == ["Pop"]
    assert songs.genres(connection, known=False, least=2) == ["Pop", "Rock", "Jazz", "Latin"]


def test_songs_for_the_vibe_come_first_and_the_rest_fill_the_list(connection: Database) -> None:
    connection.execute("UPDATE tracks SET vibes = '{Cold day}' WHERE id = 'jamendo:5'")
    found = songs.match(connection, HAPPY, "Pop", False, vibe="Cold day")
    assert found[0].id == "jamendo:5"
    assert len(found) == 5


@pytest.mark.parametrize(
    ("artist", "names"),
    [
        ("SZA", ["SZA"]),
        ("Kendrick Lamar, SZA", ["Kendrick Lamar", "SZA"]),
        ("Tyler, The Creator ft. Kali Uchis", ["Tyler, The Creator", "Kali Uchis"]),
        ("Earth, Wind & Fire", ["Earth, Wind & Fire"]),
        ("Ludovico Einaudi, played by Rousseau", ["Ludovico Einaudi", "Rousseau"]),
    ],
)
def test_credits_are_split_into_names(artist: str, names: list[str]) -> None:
    assert songs.credited(artist) == names


def test_a_blocked_artist_never_plays(connection: Database) -> None:
    connection.execute("UPDATE tracks SET artists = '{Lou, Mia}' WHERE id = 'youtube:hit'")
    assert songs.match(connection, HAPPY, None, True, never=["Mia"]) == []
    found = songs.match(connection, HAPPY, "Pop", False, count=20, never=["Ana"])
    assert found
    assert "Ana" not in {song.artist for song in found}


def test_taste_decides_between_songs_that_fit(connection: Database) -> None:
    connection.execute("UPDATE tracks SET artists = array[artist] WHERE NOT known")
    first = songs.match(connection, HAPPY, "Pop", False, more=["Gus"], seed=1)
    assert first[0].artist != "Gus"  # Energetic, too far from happy.
    party = Mood(0.6, 0.5)
    assert songs.match(connection, party, "Pop", False)[0].artist != "Gus"
    assert songs.match(connection, party, "Pop", False, more=["Gus"])[0].artist == "Gus"
