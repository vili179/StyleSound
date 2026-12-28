import hashlib
import random
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, tzinfo
from importlib import resources
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from stylesound import study
from stylesound.study import (
    ROUNDS,
    UnknownRoundError,
    draw,
    interval,
    load_pairs,
    open_ballot,
    results,
    vote,
)
from tests.conftest import DATABASE_URL

Database = psycopg.Connection[Any]
PAIRS = load_pairs()


def test_the_published_pairs_are_complete() -> None:
    clips = [clip for pair in PAIRS.values() for clip in (pair.matched, pair.random)]
    assert Counter(pair.outfit for pair in PAIRS.values()).most_common()[-1][1] == 3
    assert len({clip.song for clip in clips}) == len({clip.file for clip in clips}) == 60
    folder = resources.files("stylesound") / "static/study"
    assert all((folder / "clips" / clip.file).is_file() for clip in clips)
    assert all((folder / "photos" / f"{pair.outfit}.jpg").is_file() for pair in PAIRS.values())
    assert all(clip.license in {"by", "by-sa", "by-nc", "by-nc-sa"} for clip in clips)


def test_a_voter_sees_each_outfit_once_and_sides_are_balanced() -> None:
    rng = random.Random(0)
    sides: Counter[str] = Counter()
    for _ in range(400):
        rounds = draw(list(PAIRS.values()), ROUNDS, rng)
        assert len({pair.outfit for pair, _ in rounds}) == ROUNDS
        sides.update(side for _, side in rounds)
    assert abs(sides["a"] - sides["b"]) < 200  # Four standard deviations of 2,000 coin flips.


def test_coming_back_continues_the_same_ballot(connection: Database) -> None:
    voter = uuid.uuid4()
    first = open_ballot(connection, voter, PAIRS)
    vote(connection, voter, first[0].place, "b")
    second = open_ballot(connection, voter, PAIRS)
    assert [(r.a, r.b) for r in second] == [(r.a, r.b) for r in first]
    assert [r.answered for r in second] == [True] + [False] * (ROUNDS - 1)


def test_two_tabs_share_one_ballot(connection: Database) -> None:
    assert DATABASE_URL
    voter = uuid.uuid4()

    def enter(_: int) -> list[str]:
        with psycopg.connect(DATABASE_URL) as own:
            return [r.a.file for r in open_ballot(own, voter, PAIRS)]

    with ThreadPoolExecutor(8) as pool:
        ballots = list(pool.map(enter, range(8)))
    assert all(ballot == ballots[0] for ballot in ballots)


def test_only_the_first_vote_counts(connection: Database) -> None:
    voter = uuid.uuid4()
    open_ballot(connection, voter, PAIRS)
    vote(connection, voter, 0, "a")
    vote(connection, voter, 0, "b")
    assert connection.execute("SELECT choice FROM ballots WHERE place = 0").fetchone() == ("a",)


def test_voting_without_a_ballot(connection: Database) -> None:
    with pytest.raises(UnknownRoundError):
        vote(connection, uuid.uuid4(), 0, "a")


def test_the_page_cannot_tell_which_song_was_matched(client: TestClient) -> None:
    voter = str(uuid.uuid4())
    rounds = client.post("/api/study", json={"voter": voter}).json()
    assert len(rounds) == ROUNDS
    assert set(rounds[0]) == {"place", "photo", "a", "b", "answered"}
    for name in ("photo", "a", "b"):
        assert client.get(f"/study/{rounds[0][name]}").status_code == 200
    assert client.put(f"/api/study/{voter}/0", json={"choice": "a"}).content == b""
    assert client.put(f"/api/study/{voter}/9", json={"choice": "a"}).status_code == 404
    assert client.put(f"/api/study/{voter}/1", json={"choice": "c"}).status_code == 422


def test_credits_name_every_song_and_no_answers(client: TestClient) -> None:
    credits = client.get("/api/study/credits").json()
    assert len(credits) == 60
    assert set(credits[0]) == {"title", "artist", "license", "url"}


def test_the_interval_counts_people_and_not_votes() -> None:
    """Ten people who each always agree with themselves say less than fifty who don't."""
    stubborn = [[i % 2 == 0] * 5 for i in range(10)]
    mixed = [[i % 2 == 0] for i in range(50)]
    wide, narrow = interval(stubborn), interval(mixed)
    assert wide[1] - wide[0] > 1.5 * (narrow[1] - narrow[0])


def test_results_count_choices_of_the_matched_song(connection: Database) -> None:
    assert results(connection, PAIRS) is None
    for _ in range(4):
        voter = uuid.uuid4()
        open_ballot(connection, voter, PAIRS)
        for place in range(3):
            row = connection.execute(
                "SELECT matched_side FROM ballots WHERE voter = %s AND place = %s", (voter, place)
            ).fetchone()
            assert row is not None
            vote(connection, voter, place, row[0] if place else {"a": "b", "b": "a"}[row[0]])
    found = results(connection, PAIRS)
    assert found is not None
    assert (found.voters, found.votes, found.matched_chosen, found.share) == (4, 12, 8, 0.667)
    assert sum(tally.shown for tally in found.by_outfit.values()) == 12
    assert sum(tally.matched_chosen for tally in found.by_genre.values()) == 8


def test_votes_on_retired_outfits_are_dropped(connection: Database) -> None:
    voter = uuid.uuid4()
    retired = {f"old-{id_}": pair for id_, pair in PAIRS.items()}
    old = {id_: pair.model_copy(update={"id": id_}) for id_, pair in retired.items()}
    vote(connection, voter, open_ballot(connection, voter, old)[0].place, "a")
    assert study.turnout(connection, PAIRS) == (0, 0)
    assert results(connection, PAIRS) is None
    assert not any(r.answered for r in open_ballot(connection, voter, PAIRS))


def test_ballots_from_before_the_opening_are_not_counted(
    connection: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    voter = uuid.uuid4()
    vote(connection, voter, open_ballot(connection, voter, PAIRS)[0].place, "a")
    monkeypatch.setattr(study, "OPENS", datetime.now(UTC) + timedelta(hours=1))
    assert study.turnout(connection, PAIRS) == (0, 0)
    assert results(connection, PAIRS) is None


def test_clips_are_served_as_audio(client: TestClient) -> None:
    """iPhones refuse a clip sent as application/octet-stream."""
    clip = next(iter(PAIRS.values())).matched.file
    assert client.get(f"/study/clips/{clip}").headers["content-type"] == "audio/mp4"


def test_checks_of_the_live_site_are_not_counted(connection: Database) -> None:
    for voter in (uuid.UUID(int=1), study.LAST_CHECK_VOTER):
        vote(connection, voter, open_ballot(connection, voter, PAIRS)[0].place, "a")
    assert study.turnout(connection, PAIRS) == (0, 0)
    assert results(connection, PAIRS) is None


def test_the_result_stays_hidden_until_voting_closes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    voter = str(uuid.uuid4())
    client.post("/api/study", json={"voter": voter})
    client.put(f"/api/study/{voter}/0", json={"choice": "a"})
    now = datetime.now(UTC)
    monkeypatch.setattr(study, "CLOSES", now + timedelta(days=1))
    early = client.get("/api/study/results").json()
    assert set(early) == {"voters", "votes", "result_from"}
    assert early["votes"] == 1

    monkeypatch.setattr(study, "CLOSES", now + timedelta(seconds=30))
    monkeypatch.setattr("stylesound.api.datetime", _Later)
    monkeypatch.setattr(study, "saved_result", lambda: None)
    final = client.get("/api/study/results").json()
    assert final["votes"] == 1
    assert "share" in final

    saved = study.Results.model_validate(final).model_copy(update={"votes": 150})
    monkeypatch.setattr(study, "saved_result", lambda: saved)
    assert client.get("/api/study/results").json()["votes"] == 150


class _Later(datetime):
    @classmethod
    def now(cls, tz: tzinfo | None = None) -> "_Later":
        return cls.fromtimestamp(datetime.now(tz).timestamp() + 60, tz)


def test_the_voting_page_does_not_change_while_votes_are_open() -> None:
    """Every push to main is deployed, so a change here would reach voters halfway through.

    Remove this test after `CLOSES`.
    """
    package = Path("src/stylesound")
    pages = [p for p in (package / "static/study").rglob("*") if p.is_file()]
    digest = hashlib.sha256()
    for path in sorted([*pages, package / "study.json"]):
        if path.name != "credits.html":
            digest.update(path.relative_to(package).as_posix().encode() + path.read_bytes())
    assert digest.hexdigest() == "053433bac496cf9251e80fb3c83a14f8a110010d496f360cf3964eb823a35b03"
