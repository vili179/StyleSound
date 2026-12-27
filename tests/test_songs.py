import threading
from typing import Any
from uuid import uuid4

import psycopg
import pytest

from stylesound import songs
from stylesound.mood import TAG_MOODS, Mood
from tests.conftest import DATABASE_URL

HAPPY = TAG_MOODS["happy"]
Database = psycopg.Connection[Any]


def test_closest_mood_comes_first(connection: Database) -> None:
    found = songs.match(connection, HAPPY, "Pop", count=2)
    assert all(song.tags == ["happy"] for song in found)


def test_contradictory_tags_do_not_count_as_a_neutral_song(connection: Database) -> None:
    # "happy" and "sad" average out to almost exactly this mood; "dream" is further away.
    neutral = songs.match(connection, Mood(0.05, -0.05), "Latin", count=2)
    assert [s.id for s in neutral] == [12, 11]


def test_genre_is_respected(connection: Database) -> None:
    assert {s.id for s in songs.match(connection, HAPPY, "Jazz")} == {6, 7}


def test_one_song_per_artist(connection: Database) -> None:
    artists = [s.artist for s in songs.match(connection, HAPPY, "Pop", count=10)]
    assert len(artists) == len(set(artists)) == 6


def test_without_a_genre_the_list_is_mixed(connection: Database) -> None:
    # On distance alone, the four happy and lively pop and rock songs would fill the list.
    found = songs.match(connection, HAPPY, None, count=4)
    assert {"Jazz", "Latin"} <= {genre for song in found for genre in song.genres}


def test_the_seed_changes_ties_and_nothing_else(connection: Database) -> None:
    lists = {
        tuple(s.id for s in songs.match(connection, HAPPY, "Pop", count=1, seed=n))
        for n in range(20)
    }
    assert lists <= {(1,), (2,), (3,)}
    assert len(lists) > 1
    assert songs.match(connection, HAPPY, "Pop", seed=4) == songs.match(
        connection, HAPPY, "Pop", seed=4
    )


def test_a_trial_never_offers_the_same_song_twice(connection: Database) -> None:
    for _ in range(10):
        trial = songs.start_trial(connection, HAPPY, "Pop", uuid4(), count=2)
        ids = [s.id for s in trial.a + trial.b]
        assert len(ids) == len(set(ids)) == 4


def test_the_matched_side_is_random(connection: Database) -> None:
    for _ in range(40):
        songs.start_trial(connection, HAPPY, "Pop", uuid4())
    row = connection.execute(
        "SELECT count(*) FILTER (WHERE matched_side = 'a') FROM trials"
    ).fetchone()
    assert row is not None
    assert 0 < row[0] < 40


def test_a_vote_reveals_the_stored_side(connection: Database) -> None:
    trial = songs.start_trial(connection, HAPPY, "Pop", uuid4(), count=2)
    side = songs.vote(connection, trial.id, "a")
    shown = trial.a if side == "a" else trial.b
    row = connection.execute("SELECT matched, choice FROM trials").fetchone()
    assert row == ([s.id for s in shown], "a")


def test_only_the_first_of_two_simultaneous_votes_counts(connection: Database) -> None:
    trial = songs.start_trial(connection, HAPPY, "Pop", uuid4())
    results: list[str] = []
    barrier = threading.Barrier(2)

    def cast(choice: songs.Choice) -> None:
        assert DATABASE_URL
        with psycopg.connect(DATABASE_URL) as own:
            barrier.wait()
            try:
                songs.vote(own, trial.id, choice)
                results.append("counted")
            except songs.AlreadyVotedError:
                results.append("refused")

    threads = [threading.Thread(target=cast, args=(c,)) for c in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == ["counted", "refused"]


def test_voting_on_an_unknown_trial(connection: Database) -> None:
    with pytest.raises(songs.TrialNotFoundError):
        songs.vote(connection, uuid4(), "same")
