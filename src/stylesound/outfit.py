"""From a photo to the colours and mood of the clothes in it."""

from contextlib import suppress
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from .mood import Mood, outfit_mood
from .palette import Swatch, erode, extract_palette
from .vision import GARMENTS, Garment, LabelMap

# The model sees 256x256 pixels; 512 keeps colour detail without slowing the request.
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


def mask_palette(image: Image.Image, mask: NDArray[np.bool_]) -> list[Swatch]:
    if mask.mean() < MIN_COVERAGE:
        raise NoClothesFoundError
    inner = erode(mask, _EDGE_PASSES)
    # Thin garments can vanish under erosion; a slightly noisy palette beats none.
    usable = inner if inner.mean() >= MIN_COVERAGE / 2 else mask
    return extract_palette(np.asarray(image), usable)


def analyze(image: Image.Image, mask: NDArray[np.bool_]) -> Outfit:
    """Return the colours and mood of everything the mask covers."""
    palette = mask_palette(image, mask)
    return Outfit(palette, outfit_mood(palette))


def garment_palettes(image: Image.Image, labels: LabelMap) -> dict[Garment, list[Swatch]]:
    """Return the colours of each kind of garment that covers enough of the photo."""
    palettes: dict[Garment, list[Swatch]] = {}
    for index, garment in enumerate(GARMENTS, start=1):
        with suppress(NoClothesFoundError):
            palettes[garment] = mask_palette(image, labels == index)
    return palettes
