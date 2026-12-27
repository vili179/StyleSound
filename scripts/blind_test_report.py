"""Report whether raters prefer the matched songs over random ones of the same genre."""

import os
from math import comb

import psycopg


def two_sided_p(wins: int, decided: int) -> float:
    """Exact binomial test against a coin flip."""
    tail = sum(comb(decided, k) for k in range(max(wins, decided - wins), decided + 1))
    return min(1.0, float(2 * tail / 2**decided))


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        row = connection.execute(
            """
            SELECT count(*) FILTER (WHERE choice = matched_side),
                   count(*) FILTER (WHERE choice IN ('a', 'b') AND choice <> matched_side),
                   count(*) FILTER (WHERE choice = 'same'),
                   count(DISTINCT rater) FILTER (WHERE choice IS NOT NULL),
                   count(*) FILTER (WHERE choice IS NULL)
            FROM trials
            """
        ).fetchone()
    assert row is not None
    matched, random, same, raters, abandoned = row
    print(f"{raters} raters: matched {matched}, random {random}, no preference {same}")
    print(f"{abandoned} trials were opened and never answered")
    decided = matched + random
    if decided == 0:
        print("No preferences recorded yet, so song quality is not measured.")
        return
    print(f"Matched preferred in {matched / decided:.0%}, p = {two_sided_p(matched, decided):.3f}")
    print("The test treats votes as independent; many votes from few raters overstate it.")


if __name__ == "__main__":
    main()
