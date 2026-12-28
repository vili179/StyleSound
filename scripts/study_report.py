"""Print the blind test result as JSON. See docs/blind-test.md for how to read it.

DATABASE_URL=... uv run python scripts/study_report.py
"""

import os

import psycopg

from stylesound.study import load_pairs, results


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        found = results(connection, load_pairs())
    print(found.model_dump_json(indent=2) if found else "No votes yet")


if __name__ == "__main__":
    main()
