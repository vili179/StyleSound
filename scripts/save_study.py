"""Copy the final blind test result from the live site into the repository.

    uv run python scripts/save_study.py https://stylesound.onrender.com

Run it once voting has closed and before the voting database is retired. The file keeps every
counted ballot without voter ids, so the published numbers can be worked out again from it.
"""

import json
import sys
import urllib.request
from pathlib import Path

from stylesound.study import Results, interval, load_pairs

TARGET = Path("src/stylesound/study_result.json")


def check(found: Results) -> None:
    """Work the totals out again from the ballots, so a damaged copy is not published."""
    votes = [list(ballot.values()) for ballot in found.ballots]
    unknown = {pair for ballot in found.ballots for pair in ballot} - set(load_pairs())
    assert not unknown, f"votes on pairs that are not in study.json: {sorted(unknown)}"
    assert found.voters == len(votes)
    assert found.votes == sum(map(len, votes))
    assert found.matched_chosen == sum(map(sum, votes))
    assert found.share == round(found.matched_chosen / found.votes, 3)
    assert found.interval_95 == interval(votes)


def main() -> None:
    if TARGET.exists():
        sys.exit(f"{TARGET} is already there. Votes after closing do not count, so keep it.")
    with urllib.request.urlopen(f"{sys.argv[1]}/api/study/results", timeout=120) as response:
        body = json.load(response)
    if body is None or "ballots" not in body:
        sys.exit("Voting is still open or nobody voted. Nothing was saved.")
    found = Results.model_validate(body)
    check(found)
    TARGET.write_text(found.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(f"Saved {found.votes} votes by {found.voters} people to {TARGET}")


if __name__ == "__main__":
    main()
