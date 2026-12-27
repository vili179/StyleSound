import os
from collections.abc import Iterator
from typing import Any

import numpy as np
import psycopg
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from stylesound.api import create_app
from stylesound.mood import tags_mood
from stylesound.songs import create_schema
from stylesound.vision import LabelMap

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

TRACKS = [
    # id, artist, tags, genres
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


@pytest.fixture
def connection() -> Iterator[psycopg.Connection[Any]]:
    if not DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    with psycopg.connect(DATABASE_URL, autocommit=True) as connection:
        name = connection.info.dbname
        # These tests delete everything, so refuse to run against real data by mistake.
        assert name.endswith("_test"), f"{name} does not look like a test database"
        create_schema(connection)
        connection.execute("TRUNCATE tracks, track_genres, trials")
        for id_, artist, tags, genres in TRACKS:
            placed = tags_mood(tags)
            assert placed is not None
            connection.execute(
                "INSERT INTO tracks VALUES (%s, %s, %s, 'by', %s, %s, %s, %s)",
                (id_, f"Song {id_}", artist, tags, *placed.mood, placed.spread),
            )
            for genre in genres:
                connection.execute("INSERT INTO track_genres VALUES (%s, %s)", (id_, genre))
        yield connection


class FakeFinder:
    """Calls the upper half of the photo a top and the lower half trousers."""

    def find(self, image: Image.Image) -> LabelMap:
        labels = np.ones((image.height, image.width), dtype=np.uint8)
        labels[image.height // 2 :] = 2
        return labels


class NothingFinder:
    def find(self, image: Image.Image) -> LabelMap:
        return np.zeros((image.height, image.width), dtype=np.uint8)


@pytest.fixture
def client(connection: psycopg.Connection[Any]) -> Iterator[TestClient]:
    assert DATABASE_URL
    with TestClient(create_app(DATABASE_URL, FakeFinder())) as client:
        yield client


@pytest.fixture
def client_without_database() -> Iterator[TestClient]:
    with TestClient(create_app("postgresql://127.0.0.1:1/none", NothingFinder())) as client:
        yield client
