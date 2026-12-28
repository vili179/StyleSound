"""Remove the color of the light from a photo, so a white jacket at sunset is still white."""

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from .color import FloatArray

_LUMINANCE = np.array([0.2126, 0.7152, 0.0722])
_LEVELS = np.arange(256) / 255
_LINEAR = np.where(_LEVELS <= 0.04045, _LEVELS / 12.92, ((_LEVELS + 0.055) / 1.055) ** 2.4)
# "Shades of gray" (Finlayson and Trezzi, 2004): the higher the power, the more the brightest
# surfaces decide, and those are the ones most likely to show the light's own color.
_POWER = 6
_EVERY = 7  # One pixel in seven is plenty for an average.
_LEAST_PIXELS = 200

# Both chosen on the 200 development photos in docs/evaluation.md. Casts up to the first are
# left alone, and only the excess of a stronger one is removed. Lamps and daylight differ from
# yellow to blue; a strong tint from green to pink is more likely a painted wall.
_TOLERATED = 0.2
_WALL = 0.3


def _cast(pixels: NDArray[np.uint8]) -> FloatArray:
    """Return the log of the light's red, green and blue. Zeros mean neutral."""
    peak = pixels.max(axis=1)
    # Clipped and black pixels have lost their color.
    usable = pixels[(peak < 250) & (peak > 20)]
    if len(usable) < _LEAST_PIXELS:
        return np.zeros(3)
    light = (_LINEAR[usable] ** _POWER).mean(axis=0) ** (1 / _POWER)
    light = np.maximum(light, 1e-4)
    return np.asarray(np.log(light / (light @ _LUMINANCE)))


def neutralize(image: Image.Image, clothes: NDArray[np.bool_]) -> Image.Image:
    """Return the photo as it would look under neutral light, or unchanged when unsure."""
    pixels = np.asarray(image)
    # A big red jacket tints the whole photo and a red wall tints the background. Light tints
    # both, so only what the two agree on counts.
    casts = [_cast(pixels.reshape(-1, 3)[::_EVERY]), _cast(pixels[~clothes][::_EVERY])]
    red, green, blue = cast = min(casts, key=lambda c: float(np.linalg.norm(c)))
    strength = float(np.linalg.norm(cast))
    if strength <= _TOLERATED or abs(green - (red + blue) / 2) > _WALL:
        return image
    light = np.exp(cast * (1 - _TOLERATED / strength))
    linear = np.clip(_LINEAR[:, None] / (light / (light @ _LUMINANCE)), 0, 1)
    tables = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
    return image.point((tables.T * 255).round().astype(int).ravel().tolist())
