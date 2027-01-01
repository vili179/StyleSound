"""The blind test: does a matched song suit an outfit better than a random one?

The outfits, songs and clips were fixed by scripts/build_study.py before the first counted vote.
docs/blind-test.md holds the design and how the votes are read.
"""

import random
import secrets
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from importlib import resources
from typing import Any, Literal
from uuid import UUID

import numpy as np
from psycopg import Connection
from pydantic import BaseModel, TypeAdapter

Side = Literal["a", "b"]

LAST_CHECK_VOTER = UUID(int=0xFF)
"""Voters up to this id are our own checks of the live site and never count.

Browsers draw version 4 ids, which are always far above it.
"""

OPENS = datetime.fromisoformat("2026-12-27T23:24:38-06:00")
"""Just before the link went out. The only votes from before it are the owner's own tests."""

CLOSES = datetime.fromisoformat("2027-01-01T00:00:00-06:00")
"""Fixed in advance, so nobody can stop at the moment the result looks best."""

ROUNDS = 5
"""Outfits per voter. Five take about two minutes, and people leave longer tests unfinished."""


class Clip(BaseModel):
    file: str
    song: str
    title: str
    artist: str
    license: str


class Pair(BaseModel):
    id: str
    outfit: str
    genre: str
    matched: Clip
    random: Clip


@dataclass(frozen=True)
class Round:
    place: int
    outfit: str
    a: Clip
    b: Clip
    answered: bool


class UnknownRoundError(Exception):
    pass


def load_pairs() -> dict[str, Pair]:
    text = resources.files(__package__).joinpath("study.json").read_text(encoding="utf-8")
    return {pair.id: pair for pair in TypeAdapter(list[Pair]).validate_json(text)}


def draw(pairs: Sequence[Pair], rounds: int, rng: random.Random) -> list[tuple[Pair, Side]]:
    """Choose different outfits, one of the pairs made for each, and the matched side."""
    outfits = sorted({pair.outfit for pair in pairs})
    chosen = rng.sample(outfits, min(rounds, len(outfits)))
    return [
        (rng.choice([p for p in pairs if p.outfit == outfit]), rng.choice(("a", "b")))
        for outfit in chosen
    ]


def open_ballot(connection: Connection[Any], voter: UUID, pairs: Mapping[str, Pair]) -> list[Round]:
    """Return the voter's rounds, drawing them on the first call only.

    Opening the page again therefore continues the same test instead of adding a second one.
    """
    with connection.transaction():
        # Two tabs opening at once must not each draw a ballot.
        connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (str(voter),))
        # A ballot drawn before the outfits were last changed cannot be shown any more.
        connection.execute(
            "DELETE FROM ballots WHERE voter = %s AND pair <> ALL(%s)", (voter, list(pairs))
        )
        exists = connection.execute("SELECT 1 FROM ballots WHERE voter = %s LIMIT 1", (voter,))
        if exists.fetchone() is None:
            drawn = draw(list(pairs.values()), ROUNDS, secrets.SystemRandom())
            with connection.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO ballots (voter, place, pair, matched_side)"
                    " VALUES (%s, %s, %s, %s)",
                    [(voter, place, pair.id, side) for place, (pair, side) in enumerate(drawn)],
                )
        rows = connection.execute(
            "SELECT place, pair, matched_side, choice IS NOT NULL FROM ballots"
            " WHERE voter = %s ORDER BY place",
            (voter,),
        ).fetchall()
    rounds = []
    for place, pair_id, side, answered in rows:
        pair = pairs[pair_id]
        a, b = (pair.matched, pair.random) if side == "a" else (pair.random, pair.matched)
        rounds.append(Round(place, pair.outfit, a, b, answered))
    return rounds


def vote(connection: Connection[Any], voter: UUID, place: int, choice: Side) -> None:
    """Store the choice. A repeated request changes nothing: the first vote counts."""
    updated = connection.execute(
        """
        UPDATE ballots SET choice = coalesce(choice, %s), voted_at = coalesce(voted_at, now())
        WHERE voter = %s AND place = %s
        """,
        (choice, voter, place),
    )
    if updated.rowcount == 0:
        raise UnknownRoundError


class Tally(BaseModel):
    shown: int = 0
    matched_chosen: int = 0


class Results(BaseModel):
    voters: int
    votes: int
    matched_chosen: int
    share: float
    interval_95: tuple[float, float]
    by_outfit: dict[str, Tally]
    by_genre: dict[str, Tally]
    ballots: list[dict[str, bool]]
    """Per voter, in random order: pair id, and whether the matched song was chosen."""


def saved_result() -> Results | None:
    """Return the final result that scripts/save_study.py stored, once there is one."""
    file = resources.files(__package__).joinpath("study_result.json")
    return Results.model_validate_json(file.read_text(encoding="utf-8")) if file.is_file() else None


def turnout(connection: Connection[Any], pairs: Mapping[str, Pair]) -> tuple[int, int]:
    """Return how many people voted and how many votes there are, without the result."""
    row = connection.execute(
        "SELECT count(DISTINCT voter), count(*) FROM ballots"
        " WHERE created_at >= %s AND voted_at < %s AND voter > %s AND pair = ANY(%s)",
        (OPENS, CLOSES, LAST_CHECK_VOTER, list(pairs)),
    ).fetchone()
    assert row is not None
    return row[0], row[1]


def interval(voters: Sequence[Sequence[bool]], draws: int = 10_000) -> tuple[float, float]:
    """95% interval of the matched share, from resampling people.

    One person's votes resemble each other, so treating every vote as independent would
    make the interval too narrow.
    """
    matched = np.array([sum(votes) for votes in voters])
    total = np.array([len(votes) for votes in voters])
    rows = np.random.default_rng(0).integers(0, len(voters), (draws, len(voters)))
    shares = matched[rows].sum(axis=1) / total[rows].sum(axis=1)
    low, high = np.quantile(shares, [0.025, 0.975])
    return round(float(low), 3), round(float(high), 3)


def results(connection: Connection[Any], pairs: Mapping[str, Pair]) -> Results | None:
    """Count the votes the way docs/blind-test.md fixed before the first one."""
    rows = connection.execute(
        "SELECT voter, pair, choice = matched_side FROM ballots"
        " WHERE created_at >= %s AND voted_at < %s AND voter > %s AND pair = ANY(%s)"
        # Hashed, so the order does not follow when people voted.
        " ORDER BY md5(voter::text), place",
        (OPENS, CLOSES, LAST_CHECK_VOTER, list(pairs)),
    ).fetchall()
    ballots: dict[UUID, dict[str, bool]] = defaultdict(dict)
    shown: Counter[tuple[str, str]] = Counter()
    chosen: Counter[tuple[str, str]] = Counter()
    for voter, pair, matched in rows:
        ballots[voter][pair] = matched
        for group in (("outfit", pairs[pair].outfit), ("genre", pairs[pair].genre)):
            shown[group] += 1
            chosen[group] += matched
    if not ballots:
        return None

    def tallies(kind: str) -> dict[str, Tally]:
        return {
            name: Tally(shown=count, matched_chosen=chosen[kind, name])
            for (group, name), count in sorted(shown.items())
            if group == kind
        }

    total = sum(matched for _, _, matched in rows)
    return Results(
        voters=len(ballots),
        votes=len(rows),
        matched_chosen=total,
        share=round(total / len(rows), 3),
        interval_95=interval([list(ballot.values()) for ballot in ballots.values()]),
        by_outfit=tallies("outfit"),
        by_genre=tallies("genre"),
        ballots=list(ballots.values()),
    )
