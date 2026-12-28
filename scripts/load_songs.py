"""Load the songs into PostgreSQL. Safe to run again.

    uv run python scripts/load_songs.py [--if-empty]

Independent songs come from the MTG-Jamendo metadata, well-known ones from
src/stylesound/known_songs.json. With --if-empty, independent songs that are already there are
kept, which saves the download on every start. The blind test votes in the same database are
never touched.
"""

import html
import json
import os
import re
import sys
import urllib.request
from importlib import resources
from pathlib import Path

import psycopg

from stylesound.genres import families
from stylesound.mood import TAG_MOODS, tags_mood
from stylesound.songs import create_schema, credited
from stylesound.vibes import VIBES, title_patterns

COMMIT = "cafd8e20c265ed84f1e61f1c875327971f43a62f"
BASE = f"https://raw.githubusercontent.com/MTG/mtg-jamendo-dataset/{COMMIT}"
CACHE = Path("data")
# Seasonal music is a poor match for an outfit during most of the year.
SKIP = {"christmas", "holiday"}


def read(path: str) -> str:
    target = CACHE / Path(path).name
    if not target.exists():
        CACHE.mkdir(exist_ok=True)
        with urllib.request.urlopen(f"{BASE}/{path}", timeout=60) as response:
            # Rename only when complete, so an interrupted download is not reused.
            partial = target.with_suffix(".part")
            partial.write_bytes(response.read())
            partial.rename(target)
    return target.read_text(encoding="utf-8")


def read_tags(path: str) -> dict[str, list[str]]:
    rows = (line.split("\t") for line in read(path).splitlines()[1:])
    return {row[0]: [tag.split("---")[1].strip() for tag in row[5:]] for row in rows}


def read_licenses() -> dict[int, str]:
    pattern = re.compile(
        r"jamendo\.com/track/(\d+)\s+Available under .*?creativecommons\.org/licenses/([a-z-]+)/"
    )
    return {int(track): name for track, name in pattern.findall(read("audio_licenses.txt"))}


def independent() -> tuple[list[tuple[object, ...]], list[tuple[str, str]]]:
    moods = read_tags("data/autotagging_moodtheme.tsv")
    genres = read_tags("data/autotagging_genre.tsv")
    licenses = read_licenses()

    tracks: list[tuple[object, ...]] = []
    links: list[tuple[str, str]] = []
    for line in read("data/raw.meta.tsv").splitlines()[1:]:
        key, _, _, title, artist, *_ = line.split("\t")
        track = int(key.removeprefix("track_"))
        tags = moods.get(key, [])
        placed = tags_mood(tags)
        genre_names = families(genres.get(key, []))
        # A song nobody may legally play from the link is no use, so the license is required.
        if placed is None or not genre_names or SKIP.intersection(tags) or track not in licenses:
            continue
        placed_tags = [tag for tag in tags if tag in TAG_MOODS]
        id_ = f"jamendo:{track}"
        about = (html.unescape(title), html.unescape(artist), None, licenses[track], placed_tags)
        tracks.append((id_, *about, *placed.mood, placed.spread, [], None, []))
        links.extend((id_, name) for name in genre_names)
    return tracks, links


def well_known() -> tuple[list[tuple[object, ...]], list[tuple[str, str]]]:
    text = resources.files("stylesound").joinpath("known_songs.json").read_text(encoding="utf-8")
    tracks: list[tuple[object, ...]] = []
    links: list[tuple[str, str]] = []
    for song in json.loads(text):
        placed = tags_mood(song["tags"])
        assert placed is not None, song["title"]
        id_ = f"youtube:{song['video']}"
        about = (song["title"], song["artist"], song["year"], None, song["tags"])
        tracks.append(
            (
                id_,
                *about,
                *placed.mood,
                placed.spread,
                song["vibes"],
                song["start"],
                credited(song["artist"]),
            )
        )
        links.extend((id_, genre) for genre in song["genres"])
    return tracks, links


def main() -> None:
    # One transaction: readers see the old songs or the new ones, never an empty table.
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        # Two containers starting together must not both fill the tables.
        connection.execute("SELECT pg_advisory_xact_lock(1)")
        create_schema(connection)
        there = connection.execute("SELECT 1 FROM tracks WHERE id LIKE 'jamendo:%' LIMIT 1")
        keep = "--if-empty" in sys.argv and there.fetchone() is not None
        parts = [well_known()] if keep else [well_known(), independent()]
        tracks = [track for part, _ in parts for track in part]
        links = [link for _, part in parts for link in part]
        connection.execute(
            "DELETE FROM tracks WHERE NOT (%s AND starts_with(id, 'jamendo:'))", (keep,)
        )
        with connection.cursor() as cursor:
            columns = (
                "id, title, artist, year, license, tags, valence, arousal, spread,"
                " vibes, start, artists"
            )
            with cursor.copy(f"COPY tracks ({columns}) FROM STDIN") as copy:
                for row in tracks:
                    copy.write_row(row)
            with cursor.copy("COPY track_genres (track_id, genre) FROM STDIN") as copy:
                for link in links:
                    copy.write_row(link)
        connection.execute(
            """
            UPDATE tracks SET vibes = array(
                SELECT name FROM unnest(%s::text[], %s::text[]) AS v (name, pattern)
                WHERE title ~* pattern
            ) WHERE NOT known
            """,
            (list(VIBES), title_patterns()),
        )
    print(f"Loaded {len(tracks)} songs by {len({row[2] for row in tracks})} artists")


if __name__ == "__main__":
    main()
