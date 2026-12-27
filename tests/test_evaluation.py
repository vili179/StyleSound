import numpy as np
import pytest

from ml.evaluate import bootstrap, wilson
from ml.fashionpedia import decode_counts, draw


def test_polygons_scale_to_the_working_size() -> None:
    square = {"segmentation": [[0, 0, 49, 0, 49, 99, 0, 99]]}
    mask = draw([square], full=(100, 100), size=(10, 20))
    assert mask.shape == (20, 10)
    assert mask[:, :5].all()
    assert not mask[:, 5:].any()


def test_run_lengths_go_down_columns() -> None:
    # Skip 3 pixels, fill 2: the last of column 0 and the first of column 1.
    shape = {"segmentation": {"size": [4, 3], "counts": "327"}}
    expected = np.zeros((4, 3), dtype=np.bool_)
    expected[3, 0] = expected[0, 1] = True
    assert np.array_equal(draw([shape], full=(3, 4), size=(3, 4)), expected)


def test_run_lengths_after_the_third_are_relative_to_the_one_two_before() -> None:
    # Digits hold 5 bits; "O" is -1 and "h0" is 24.
    assert decode_counts("327O") == [3, 2, 7, 1]
    assert decode_counts("h0") == [24]


def test_wilson_matches_a_textbook_value() -> None:
    assert wilson(8, 10) == pytest.approx([0.490, 0.943], abs=0.001)


def test_bootstrap_interval_contains_the_mean() -> None:
    low, high = bootstrap(np.random.default_rng(0).normal(0.1, 0.2, 400))
    assert low < 0.1 < high
