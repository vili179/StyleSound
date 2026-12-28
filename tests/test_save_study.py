import json
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

from scripts import save_study
from stylesound.study import Results, load_pairs, open_ballot, results, vote


def final_result(connection: psycopg.Connection[Any]) -> Results:
    pairs = load_pairs()
    for number in range(6):
        voter = uuid.uuid4()
        for round_ in open_ballot(connection, voter, pairs)[: 5 - number % 2]:
            vote(connection, voter, round_.place, "a")
    found = results(connection, pairs)
    assert found is not None
    return found


def save(monkeypatch: pytest.MonkeyPatch, folder: Path, body: object) -> Path:
    source, target = folder / "api/study/results", folder / "saved.json"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(json.dumps(body))
    monkeypatch.setattr(save_study, "TARGET", target)
    monkeypatch.setattr("sys.argv", ["save_study.py", folder.as_uri()])
    save_study.main()
    return target


def test_the_final_result_is_saved_whole(
    connection: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    found = final_result(connection)
    target = save(monkeypatch, tmp_path, found.model_dump(mode="json"))
    assert Results.model_validate_json(target.read_text()) == found


def test_a_damaged_result_is_not_saved(
    connection: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    body = final_result(connection).model_dump(mode="json")
    body["ballots"].pop()
    with pytest.raises(AssertionError):
        save(monkeypatch, tmp_path, body)
    assert not (tmp_path / "saved.json").exists()


def test_nothing_is_saved_while_voting_is_open(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    with pytest.raises(SystemExit, match="still open"):
        save(monkeypatch, tmp_path, {"voters": 3, "votes": 15, "result_from": "2027-01-01"})
