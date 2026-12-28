"""The main colours of the clothing in a photo."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .color import FloatArray, rgb_to_lab

_CLUSTERS = 6
_MAX_ITERATIONS = 20
_MAX_SAMPLES = 6000
# Below this Lab distance two clusters are one garment under uneven light, not two colours.
_MERGE_DISTANCE = 12.0
# Folds and shadows change lightness far more than hue, so lightness counts for less.
# Unweighted, a burgundy sweater and black trousers can end up as one dark colour.
_AXIS_WEIGHTS = np.array([0.6, 1.0, 1.0])
# Smaller shares are mostly buttons, skin at the edge of the mask, or noise.
_MIN_WEIGHT = 0.04


@dataclass(frozen=True)
class Swatch:
    lab: FloatArray
    weight: float
    """Share of the clothing, 0 to 1."""


def erode(mask: NDArray[np.bool_], passes: int) -> NDArray[np.bool_]:
    """Shrink a mask by one pixel per pass.

    Pixels on the outline mix clothing with the background, which would add colours
    the outfit does not have.
    """
    for _ in range(passes):
        inner = np.zeros_like(mask)
        inner[1:-1, 1:-1] = (
            mask[1:-1, 1:-1] & mask[:-2, 1:-1] & mask[2:, 1:-1] & mask[1:-1, :-2] & mask[1:-1, 2:]
        )
        mask = inner
    return mask


def _seed(samples: FloatArray) -> FloatArray:
    """Pick starting centres by farthest point, not at random.

    The same photo must always give the same palette, and a small but distinct
    garment must get a centre of its own.
    """
    first = samples[np.argmin(np.linalg.norm(samples - samples.mean(axis=0), axis=1))]
    centers = [first]
    nearest = np.linalg.norm(samples - first, axis=1)
    while len(centers) < _CLUSTERS and nearest.max() > 0:
        center = samples[np.argmax(nearest)]
        centers.append(center)
        nearest = np.minimum(nearest, np.linalg.norm(samples - center, axis=1))
    return np.stack(centers)


def _merge_similar(swatches: list[Swatch]) -> list[Swatch]:
    swatches = list(swatches)
    while len(swatches) > 1:
        distance, i, j = min(
            (float(np.linalg.norm((p.lab - q.lab) * _AXIS_WEIGHTS)), i, j)
            for i, p in enumerate(swatches)
            for j, q in enumerate(swatches)
            if i < j
        )
        if distance >= _MERGE_DISTANCE:
            break
        q = swatches.pop(j)
        p = swatches[i]
        weight = p.weight + q.weight
        swatches[i] = Swatch((p.lab * p.weight + q.lab * q.weight) / weight, weight)
    return swatches


def extract_palette(rgb: NDArray[np.uint8], mask: NDArray[np.bool_]) -> list[Swatch]:
    """Cluster the masked pixels with k-means in Lab; largest colour first, weights sum to 1."""
    selected = rgb[mask]
    if len(selected) == 0:
        raise ValueError("the mask selects no pixels")
    samples = rgb_to_lab(selected[:: -(-len(selected) // _MAX_SAMPLES)]) * _AXIS_WEIGHTS

    centers = _seed(samples)
    owner = np.full(len(samples), -1)
    for _ in range(_MAX_ITERATIONS):
        # |s - c|^2 = |s|^2 - 2 s.c + |c|^2, and |s|^2 does not affect which centre is nearest.
        # One small matrix product replaces a (samples, centres, 3) array of differences.
        updated = np.argmin((centers**2).sum(axis=1) - 2 * samples @ centers.T, axis=1)
        if np.array_equal(updated, owner):
            break
        owner = updated
        sizes = np.bincount(owner, minlength=len(centers))
        sums = [np.bincount(owner, samples[:, axis], len(centers)) for axis in range(3)]
        filled = sizes > 0
        centers[filled] = np.stack(sums, axis=1)[filled] / sizes[filled, None]

    shares = np.bincount(owner, minlength=len(centers)) / len(samples)
    swatches = [
        Swatch(c / _AXIS_WEIGHTS, float(w)) for c, w in zip(centers, shares, strict=True) if w > 0
    ]
    main = [s for s in _merge_similar(swatches) if s.weight >= _MIN_WEIGHT]
    total = sum(s.weight for s in main)
    return sorted((Swatch(s.lab, s.weight / total) for s in main), key=lambda s: -s.weight)
