import numpy as np
import pytest
from PIL import Image

from stylesound.color import name_color, rgb_to_lab
from stylesound.light import neutralize

WHITE = (225, 225, 225)
RED = (200, 25, 35)


def scene(clothes: tuple[int, int, int], wall: tuple[int, int, int]) -> np.ndarray:
    """Clothes in the middle of a wall, with gray pavement below."""
    pixels = np.full((120, 100, 3), wall, dtype=np.uint8)
    pixels[80:] = (120, 120, 120)
    pixels[20:100, 30:70] = clothes
    return pixels


MASK = np.zeros((120, 100), dtype=np.bool_)
MASK[20:100, 30:70] = True


def chroma(pixels: np.ndarray) -> float:
    return float(np.hypot(*rgb_to_lab(pixels[60, 50])[1:]))


def test_a_lamp_colors_white_clothes_less_than_half_as_much() -> None:
    lamp = (scene(WHITE, WHITE) * np.array([1.0, 0.84, 0.6])).astype(np.uint8)
    corrected = np.asarray(neutralize(Image.fromarray(lamp), MASK))
    assert chroma(corrected) < chroma(lamp) / 2


@pytest.mark.parametrize("wall", [WHITE, (240, 150, 175), RED])
def test_white_clothes_stay_white_in_front_of_a_colored_wall(wall: tuple[int, int, int]) -> None:
    corrected = neutralize(Image.fromarray(scene(WHITE, wall)), MASK)
    assert name_color(rgb_to_lab(np.asarray(corrected)[60, 50])) == "white"


def test_colored_clothes_do_not_change_themselves() -> None:
    pixels = scene(RED, WHITE)
    assert np.array_equal(neutralize(Image.fromarray(pixels), MASK), pixels)
