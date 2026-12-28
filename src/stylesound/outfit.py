"""From a photo to the colors and mood of the clothes in it."""

from contextlib import suppress
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from .mood import Mood, outfit_mood
from .palette import Swatch, erode, extract_palette
from .vision import GARMENTS, Clothes, Garment

# The model sees 256x256 pixels; 512 keeps color detail without slowing the request.
MAX_SIDE = 512
# Less clothing than this is usually a false detection or a person too far away to judge.
MIN_COVERAGE = 0.01
_EDGE_PASSES = 2


class NoClothesFoundError(Exception):
    """The photo has too little visible clothing to judge."""


@dataclass(frozen=True)
class Outfit:
    palette: list[Swatch]
    mood: Mood


def shrink(image: Image.Image) -> Image.Image:
    rgb = image.convert("RGB")
    rgb.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.BICUBIC)
    return rgb


def mask_palette(
    image: Image.Image, mask: NDArray[np.bool_], sure: NDArray[np.bool_] | None = None
) -> list[Swatch]:
    if mask.mean() < MIN_COVERAGE:
        raise NoClothesFoundError
    if sure is not None and (mask & sure).mean() >= MIN_COVERAGE:
        mask = mask & sure
    inner = erode(mask, _EDGE_PASSES)
    # Thin garments can vanish under erosion; a slightly noisy palette beats none.
    usable = inner if inner.mean() >= MIN_COVERAGE / 2 else mask
    return extract_palette(np.asarray(image), usable)


def analyze(
    image: Image.Image, mask: NDArray[np.bool_], sure: NDArray[np.bool_] | None = None
) -> Outfit:
    """Return the colors and mood of what the mask covers, from the pixels that are sure."""
    palette = mask_palette(image, mask, sure)
    return Outfit(palette, outfit_mood(palette))


def garment_palettes(image: Image.Image, clothes: Clothes) -> dict[Garment, list[Swatch]]:
    """Return the colors of each kind of garment that covers enough of the photo."""
    palettes: dict[Garment, list[Swatch]] = {}
    for index, garment in enumerate(GARMENTS, start=1):
        with suppress(NoClothesFoundError):
            palettes[garment] = mask_palette(image, clothes.labels == index, clothes.sure)
    return palettes
