"""Load the MTG-Jamendo song metadata into PostgreSQL. Safe to run again.

uv run python scripts/load_songs.py [folder with already downloaded files]
"""

import os
import re
import sys
import urllib.request
from pathlib import Path

import psycopg

from stylesound.genres import families
from stylesound.mood import TAG_MOODS, tags_mood
from stylesound.songs import create_schema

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


def main() -> None:
    moods = read_tags("data/autotagging_moodtheme.tsv")
    genres = read_tags("data/autotagging_genre.tsv")
    licenses = read_licenses()

    tracks: list[tuple[object, ...]] = []
    links: list[tuple[int, str]] = []
    for line in read("data/raw.meta.tsv").splitlines()[1:]:
        key, _, _, title, artist, *_ = line.split("\t")
        track = int(key.removeprefix("track_"))
        tags = moods.get(key, [])
        placed = tags_mood(tags)
        genre_names = families(genres.get(key, []))
        # A song nobody may legally play from the link is no use, so the licence is required.
        if placed is None or not genre_names or SKIP.intersection(tags) or track not in licenses:
            continue
        known = [tag for tag in tags if tag in TAG_MOODS]
        tracks.append((track, title, artist, licenses[track], known, *placed.mood, placed.spread))
        links.extend((track, name) for name in genre_names)

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        create_schema(connection)
        # One transaction: readers see the old songs or the new ones, never an empty table.
        connection.execute("DELETE FROM tracks")
        with (
            connection.cursor() as cursor,
            cursor.copy(
                "COPY tracks (id, title, artist, license, tags, valence, arousal, spread)"
                " FROM STDIN"
            ) as copy,
        ):
            for row in tracks:
                copy.write_row(row)
        with (
            connection.cursor() as cursor,
            cursor.copy("COPY track_genres (track_id, genre) FROM STDIN") as copy,
        ):
            for link in links:
                copy.write_row(link)
    if not tracks:
        sys.exit("No songs loaded")
    print(f"Loaded {len(tracks)} songs by {len({row[2] for row in tracks})} artists")


if __name__ == "__main__":
    main()
