import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import psycopg
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from stylesound import study
from stylesound.api import create_app
from stylesound.mood import tags_mood
from stylesound.songs import create_schema
from stylesound.vision import Clothes, Extras

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

TRACKS = [
    # number, artist, tags, genres
    (1, "Ana", ["happy"], ["Pop"]),
    (2, "Ana", ["happy"], ["Pop"]),
    (3, "Ben", ["happy"], ["Pop", "Rock"]),
    (4, "Cam", ["happy"], ["Rock"]),
    (5, "Dee", ["sad"], ["Pop"]),
    (6, "Eli", ["sad"], ["Jazz"]),
    (7, "Fay", ["calm"], ["Jazz"]),
    (8, "Gus", ["energetic"], ["Pop"]),
    (9, "Hal", ["dark"], ["Pop"]),
    (10, "Ivy", ["calm"], ["Pop"]),
    (11, "Jo", ["happy", "sad"], ["Latin"]),
    (12, "Kim", ["dream"], ["Latin"]),
]


@pytest.fixture(autouse=True)
def voting_is_open(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real test is over, so votes cast now would otherwise not count."""
    monkeypatch.setattr(study, "CLOSES", datetime.now(UTC) + timedelta(hours=1))


@pytest.fixture
def connection() -> Iterator[psycopg.Connection[Any]]:
    if not DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    with psycopg.connect(DATABASE_URL, autocommit=True) as connection:
        name = connection.info.dbname
        # These tests delete everything, so refuse to run against real data by mistake.
        assert name.endswith("_test"), f"{name} does not look like a test database"
        create_schema(connection)
        connection.execute("TRUNCATE tracks, track_genres, ballots")
        for number, artist, tags, genres in TRACKS:
            placed = tags_mood(tags)
            assert placed is not None
            id_ = f"jamendo:{number}"
            connection.execute(
                "INSERT INTO tracks (id, title, artist, license, tags, valence, arousal, spread)"
                " VALUES (%s, %s, %s, 'by', %s, %s, %s, %s)",
                (id_, f"Song {number}", artist, tags, *placed.mood, placed.spread),
            )
            for genre in genres:
                connection.execute("INSERT INTO track_genres VALUES (%s, %s)", (id_, genre))
        connection.execute(
            "INSERT INTO tracks (id, title, artist, year, tags, valence, arousal, spread)"
            " VALUES ('youtube:hit', 'Hit', 'Lou', 2024, '{happy}', 0.9, 0.3, 0)"
        )
        connection.execute("INSERT INTO track_genres VALUES ('youtube:hit', 'Pop')")
        yield connection


class FakeFinder:
    """Calls the upper half of the photo a top and the lower half trousers."""

    def find(self, image: Image.Image) -> Clothes:
        labels = np.ones((image.height, image.width), dtype=np.uint8)
        labels[image.height // 2 :] = 2
        return Clothes(labels, labels > 0)


class NothingFinder:
    def find(self, image: Image.Image) -> Clothes:
        labels = np.zeros((image.height, image.width), dtype=np.uint8)
        return Clothes(labels, labels > 0)


class FakeExtras:
    """Always sees shoes along the bottom edge, and a knit."""

    def find(self, image: Image.Image) -> Extras:
        shoes = np.zeros((image.height, image.width), dtype=np.bool_)
        shoes[-10:] = True
        return Extras({"shoes": shoes}, knit=True)


@pytest.fixture
def client(connection: psycopg.Connection[Any]) -> Iterator[TestClient]:
    assert DATABASE_URL
    with TestClient(create_app(DATABASE_URL, FakeFinder(), FakeExtras())) as client:
        yield client


@pytest.fixture
def client_without_database() -> Iterator[TestClient]:
    with TestClient(
        create_app("postgresql://127.0.0.1:1/none", NothingFinder(), FakeExtras())
    ) as client:
        yield client
