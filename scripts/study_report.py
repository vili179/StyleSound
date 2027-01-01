"""Work the blind test result out again from the saved ballots. No database needed.

uv run python scripts/study_report.py
"""

from stylesound.study import interval, saved_result


def main() -> None:
    found = saved_result()
    assert found is not None
    votes = [list(ballot.values()) for ballot in found.ballots]
    matched, total = sum(map(sum, votes)), sum(map(len, votes))
    low, high = interval(votes)
    print(f"{len(votes)} people chose the matched song in {matched} of {total} rounds")
    print(f"{matched / total:.1%}, 95% interval {low:.1%} to {high:.1%}")


if __name__ == "__main__":
    main()
