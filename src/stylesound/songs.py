"""Song search in PostgreSQL."""

from collections.abc import Sequence
from dataclasses import dataclass
from importlib import resources
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from .genres import GENRES
from .mood import Mood


@dataclass(frozen=True)
class Song:
    id: str
    title: str
    artist: str
    year: int | None
    license: str | None
    """Creative Commons license, for independent songs only."""
    tags: list[str]
    genres: list[str]
    vibes: list[str]
    start: int | None
    """Second of the video to start at, for well-known songs only."""
    mood: Mood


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
#
# Songs for the chosen vibe come before all others. The rest fill the list when they run out.
_MATCH = """
WITH candidates AS (
    SELECT t.id, t.artist, g.genre,
           round((sqrt((t.valence - %(valence)s) ^ 2 + (t.arousal - %(arousal)s) ^ 2
                       + t.spread ^ 2) / 0.1)::numeric) AS step,
           md5(t.id || ':' || %(seed)s::text) AS tie,
           (%(vibe)s::text IS NOT NULL AND NOT %(vibe)s = ANY(t.vibes)) AS off
    FROM tracks t
    JOIN LATERAL (
        SELECT genre FROM track_genres
        WHERE track_id = t.id AND (%(genre)s::text IS NULL OR genre = %(genre)s)
        ORDER BY md5(genre || t.id)
        LIMIT 1
    ) g ON true
    WHERE t.known = %(known)s AND NOT t.id = ANY(%(exclude)s)
), per_artist AS (
    SELECT *, row_number() OVER (PARTITION BY artist ORDER BY off, step, tie) AS artist_place
    FROM candidates
), per_genre AS (
    SELECT *, row_number() OVER (PARTITION BY genre ORDER BY off, step, tie) AS genre_place
    FROM per_artist
    WHERE artist_place = 1
)
SELECT id FROM per_genre
ORDER BY off, CASE WHEN %(genre)s::text IS NULL THEN genre_place END, step, tie
LIMIT %(count)s
"""

_FETCH = """
SELECT t.id, t.title, t.artist, t.year, t.license, t.tags, t.vibes, t.start, t.valence, t.arousal,
       array(SELECT genre FROM track_genres WHERE track_id = t.id ORDER BY genre) AS genres
FROM unnest(%s::text[]) WITH ORDINALITY AS wanted (id, place)
JOIN tracks t USING (id)
ORDER BY wanted.place
"""


def fetch(connection: Connection[Any], ids: Sequence[str]) -> list[Song]:
    """Return the songs in the order given."""
    with connection.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(_FETCH, (list(ids),)).fetchall()
    return [Song(mood=Mood(r.pop("valence"), r.pop("arousal")), **r) for r in rows]


def match(
    connection: Connection[Any],
    mood: Mood,
    genre: str | None,
    known: bool,
    count: int = 5,
    seed: int = 0,
    exclude: Sequence[str] = (),
    vibe: str | None = None,
) -> list[Song]:
    """Return the songs whose tags sit closest to the mood."""
    rows = connection.execute(
        _MATCH.encode(),
        {
            "valence": mood.valence,
            "arousal": mood.arousal,
            "genre": genre,
            "known": known,
            "count": count,
            "seed": seed,
            "exclude": list(exclude),
            "vibe": vibe,
        },
    ).fetchall()
    return fetch(connection, [row[0] for row in rows])


def genres(connection: Connection[Any], known: bool, least: int = 5) -> list[str]:
    """Return the genres with enough songs to fill a list, in the order people expect them."""
    rows = connection.execute(
        """
        SELECT genre FROM track_genres JOIN tracks ON id = track_id
        WHERE known = %s GROUP BY genre HAVING count(DISTINCT artist) >= %s
        """,
        (known, least),
    ).fetchall()
    found = {row[0] for row in rows}
    return [genre for genre in GENRES if genre in found]
