"""Color space conversion and color names."""

import json
from importlib import resources
from typing import Literal, get_args

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]

ColorName = Literal[
    "black", "white", "gray", "red", "orange", "yellow", "green", "blue", "purple", "pink", "brown"
]
COLOR_NAMES: tuple[ColorName, ...] = get_args(ColorName)

_RGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ]
)
_XYZ_TO_RGB = np.linalg.inv(_RGB_TO_XYZ)
_WHITE = _RGB_TO_XYZ.sum(axis=1)
_EPSILON = 216 / 24389
_KAPPA = 24389 / 27


def rgb_to_lab(rgb: NDArray[np.uint8]) -> FloatArray:
    """Convert (..., 3) sRGB bytes to CIELAB, where distance tracks perceived difference."""
    c = np.asarray(rgb, dtype=np.float64) / 255
    linear = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    t = linear @ _RGB_TO_XYZ.T / _WHITE
    f = np.where(t > _EPSILON, np.cbrt(t), (_KAPPA * t + 16) / 116)
    x, y, z = f[..., 0], f[..., 1], f[..., 2]
    return np.stack([116 * y - 16, 500 * (x - y), 200 * (y - z)], axis=-1)


def lab_to_hex(lab: FloatArray) -> str:
    fy = (lab[0] + 16) / 116
    f = np.array([fy + lab[1] / 500, fy, fy - lab[2] / 200])
    xyz = np.where(f**3 > _EPSILON, f**3, (116 * f - 16) / _KAPPA) * _WHITE
    linear = np.clip(_XYZ_TO_RGB @ xyz, 0, 1)
    c = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
    red, green, blue = (round(float(v) * 255) for v in c)
    return f"#{red:02x}{green:02x}{blue:02x}"


def hex_to_lab(value: str) -> FloatArray:
    return rgb_to_lab(np.frombuffer(bytes.fromhex(value.removeprefix("#")), dtype=np.uint8))


# Half of the XKCD color survey terms that contain a basic color word.
# The other half is the test set in tests/color_names_test.json.
_REFERENCES: list[tuple[ColorName, str]] = [
    (name, value)
    for name, value in json.loads(
        resources.files(__package__).joinpath("color_names.json").read_text()
    )
]
_REFERENCE_LAB = np.stack([hex_to_lab(value) for _, value in _REFERENCES])

_NEIGHBOURS = 5
_NEUTRAL_CHROMA = 9
_BLACK_LIGHTNESS = 24
_WHITE_LIGHTNESS = 84
# Very dark colors read as black well before their chroma reaches zero.
_ALWAYS_BLACK_LIGHTNESS = 12


def name_color(lab: FloatArray) -> ColorName:
    """Return the basic color word people would most likely use.

    Neutral colors follow lightness. The rest take a distance-weighted vote of the
    nearest surveyed colors, because hue ranges alone cannot separate brown from
    orange or pink from red.
    """
    lightness = float(lab[0])
    chroma = float(np.hypot(lab[1], lab[2]))
    if chroma < _NEUTRAL_CHROMA or lightness < _ALWAYS_BLACK_LIGHTNESS:
        if lightness < _BLACK_LIGHTNESS:
            return "black"
        return "white" if lightness > _WHITE_LIGHTNESS else "gray"
    distances = np.linalg.norm(_REFERENCE_LAB - lab, axis=1)
    votes: dict[ColorName, float] = {}
    for i in np.argsort(distances, kind="stable")[:_NEIGHBOURS]:
        name = _REFERENCES[i][0]
        votes[name] = votes.get(name, 0.0) + 1 / (float(distances[i]) + 1)
    return max(votes, key=lambda name: votes[name])


def shown_name(lab: FloatArray) -> str:
    """Return the word shown to people: `name_color` with a few corrections.

    The survey's basic words have no beige or cream and call a cream bag gray. They also call
    bright mustard brown. Measurements keep using `name_color`, whose words were tested.
    """
    name = name_color(lab)
    if name == "brown" and lab[0] > 60 and lab[2] > 60:
        return "yellow"
    if name in ("gray", "white") and lab[0] > 65 and lab[1] > -3 and lab[2] > 5:
        return "cream" if lab[0] > 79 else "beige"
    return name
