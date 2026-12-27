"""Song search and the blind test, both in PostgreSQL."""

import secrets
from dataclasses import dataclass
from importlib import resources
from typing import Any, Literal
from uuid import UUID

from psycopg import Connection
from psycopg.rows import class_row

from .mood import Mood

Side = Literal["a", "b"]
Choice = Literal["a", "b", "same"]


@dataclass(frozen=True)
class Song:
    id: int
    title: str
    artist: str
    license: str
    tags: list[str]
    genres: list[str]


@dataclass(frozen=True)
class Trial:
    id: UUID
    a: list[Song]
    b: list[Song]


class TrialNotFoundError(Exception):
    pass


class AlreadyVotedError(Exception):
    pass


def create_schema(connection: Connection[Any]) -> None:
    sql = resources.files(__package__).joinpath("schema.sql").read_text()
    connection.execute(sql.encode())


# The distance is the root mean square distance from the mood to each of the song's tags,
# so a song with contradictory tags is close to nothing.
#
# Tag positions are coarse, so hundreds of songs can share one distance. Distances are
# compared in steps of 0.1 and ties are ordered by a hash of the seed; otherwise the same
# few rows would win every time.
#
# Each song first competes within its artist, then the winners within their genre, so one
# artist cannot fill the list, and with no genre chosen the list covers several genres.
_MATCH = """
WITH candidates AS (
    SELECT t.id, t.artist, g.genre,
           round((sqrt((t.valence - %(valence)s) ^ 2 + (t.arousal - %(arousal)s) ^ 2
                       + t.spread ^ 2) / 0.1)::numeric) AS step,
           md5(t.id::text || ':' || %(seed)s::text) AS tie
    FROM tracks t
    JOIN LATERAL (
        SELECT genre FROM track_genres
        WHERE track_id = t.id AND (%(genre)s::text IS NULL OR genre = %(genre)s)
        ORDER BY md5(genre || t.id::text)
        LIMIT 1
    ) g ON true
    WHERE NOT t.id = ANY(%(exclude)s)
), per_artist AS (
    SELECT *, row_number() OVER (PARTITION BY artist ORDER BY step, tie) AS artist_place
    FROM candidates
), per_genre AS (
    SELECT *, row_number() OVER (PARTITION BY genre ORDER BY step, tie) AS genre_place
    FROM per_artist
    WHERE artist_place = 1
)
SELECT id FROM per_genre
ORDER BY CASE WHEN %(genre)s::text IS NULL THEN genre_place END, step, tie
LIMIT %(count)s
"""

# The control group follows the same rules (genre, one song per artist) and differs only in
# ignoring the mood. Any other difference could explain a preference.
_RANDOM = _MATCH.replace(
    "PARTITION BY artist ORDER BY step, tie", "PARTITION BY artist ORDER BY tie"
)
_RANDOM = _RANDOM.replace(
    "PARTITION BY genre ORDER BY step, tie", "PARTITION BY genre ORDER BY tie"
)
_RANDOM = _RANDOM.replace("END, step, tie", "END, tie")

_FETCH = """
SELECT t.id, t.title, t.artist, t.license, t.tags,
       array(SELECT genre FROM track_genres WHERE track_id = t.id ORDER BY genre) AS genres
FROM unnest(%s::integer[]) WITH ORDINALITY AS wanted (id, place)
JOIN tracks t USING (id)
ORDER BY wanted.place
"""


def _pick(
    connection: Connection[Any],
    query: str,
    mood: Mood,
    genre: str | None,
    count: int,
    seed: int,
    exclude: list[int],
) -> list[Song]:
    rows = connection.execute(
        query.encode(),
        {
            "valence": mood.valence,
            "arousal": mood.arousal,
            "genre": genre,
            "count": count,
            "seed": seed,
            "exclude": exclude,
        },
    ).fetchall()
    with connection.cursor(row_factory=class_row(Song)) as cursor:
        return cursor.execute(_FETCH, ([row[0] for row in rows],)).fetchall()


def match(
    connection: Connection[Any], mood: Mood, genre: str | None, count: int = 6, seed: int = 0
) -> list[Song]:
    """Return the songs whose tags sit closest to the mood."""
    return _pick(connection, _MATCH, mood, genre, count, seed, [])


def start_trial(
    connection: Connection[Any], mood: Mood, genre: str | None, rater: UUID, count: int = 3
) -> Trial:
    """Draw matched and random songs and store which side is which, unseen by the rater."""
    seed = secrets.randbelow(2**31)
    matched = _pick(connection, _MATCH, mood, genre, count, seed, [])
    random = _pick(connection, _RANDOM, mood, genre, count, seed + 1, [song.id for song in matched])
    side: Side = secrets.choice(("a", "b"))
    row = connection.execute(
        """
        INSERT INTO trials (rater, genre, valence, arousal, matched, random, matched_side)
        VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id
        """,
        (rater, genre, *mood, [s.id for s in matched], [s.id for s in random], side),
    ).fetchone()
    assert row is not None
    return Trial(row[0], matched, random) if side == "a" else Trial(row[0], random, matched)


def vote(connection: Connection[Any], trial: UUID, choice: Choice) -> Side:
    """Record the choice and reveal the matched side. Only the first vote counts."""
    row = connection.execute(
        """
        UPDATE trials SET choice = %s, voted_at = now()
        WHERE id = %s AND choice IS NULL RETURNING matched_side
        """,
        (choice, trial),
    ).fetchone()
    if row:
        side: Side = row[0]
        return side
    if connection.execute("SELECT 1 FROM trials WHERE id = %s", (trial,)).fetchone():
        raise AlreadyVotedError
    raise TrialNotFoundError
