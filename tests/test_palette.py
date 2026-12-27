import numpy as np
import pytest

from stylesound.color import lab_to_hex, name_color
from stylesound.palette import erode, extract_palette


def photo(*bands: tuple[tuple[int, int, int], int]) -> np.ndarray:
    return np.concatenate([np.full((rows, 40, 3), rgb, dtype=np.uint8) for rgb, rows in bands])


def everything(rgb: np.ndarray) -> np.ndarray:
    return np.ones(rgb.shape[:2], dtype=np.bool_)


def test_reports_colors_by_area() -> None:
    rgb = photo(((200, 30, 30), 70), ((20, 30, 120), 30))
    palette = extract_palette(rgb, everything(rgb))
    assert [name_color(s.lab) for s in palette] == ["red", "blue"]
    assert [s.weight for s in palette] == pytest.approx([0.7, 0.3], abs=0.02)


def test_ignores_pixels_outside_the_mask() -> None:
    rgb = photo(((255, 255, 255), 90), ((200, 30, 30), 10))
    mask = everything(rgb)
    mask[:90] = False
    palette = extract_palette(rgb, mask)
    assert [lab_to_hex(s.lab) for s in palette] == ["#c81e1e"]


def test_folds_and_shadows_do_not_split_one_garment() -> None:
    rng = np.random.default_rng(0)
    light = rng.uniform(0.75, 1.0, (100, 40, 1))
    rgb = (np.array([60, 90, 160]) * light).astype(np.uint8)
    assert len(extract_palette(rgb, everything(rgb))) == 1


def test_dark_red_and_black_stay_apart() -> None:
    rgb = photo(((90, 25, 40), 50), ((25, 25, 28), 50))
    assert len(extract_palette(rgb, everything(rgb))) == 2


def test_the_same_photo_always_gives_the_same_palette() -> None:
    rgb = np.random.default_rng(1).integers(0, 256, (80, 40, 3), dtype=np.uint8)
    first, second = (extract_palette(rgb, everything(rgb)) for _ in range(2))
    assert [(s.lab.tolist(), s.weight) for s in first] == [
        (s.lab.tolist(), s.weight) for s in second
    ]


def test_an_empty_mask_is_an_error() -> None:
    rgb = photo(((0, 0, 0), 10))
    with pytest.raises(ValueError, match="no pixels"):
        extract_palette(rgb, ~everything(rgb))


def test_erode_removes_the_outline_only() -> None:
    mask = np.zeros((7, 7), dtype=np.bool_)
    mask[1:6, 1:6] = True
    expected = np.zeros((7, 7), dtype=np.bool_)
    expected[2:5, 2:5] = True
    assert np.array_equal(erode(mask, 1), expected)
