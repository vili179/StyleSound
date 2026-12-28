"""Find the garments in a photo with the fine-tuned segmentation model."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray
from PIL import Image

Garment = Literal["top", "bottom", "full"]
# Position 0 is the background. The order is fixed by ml/model.py.
GARMENTS: tuple[Garment, ...] = ("top", "bottom", "full")

LabelMap = NDArray[np.uint8]


# How sure the model must be that a pixel is clothing before its color counts. Chosen on the
# development photos: background colors get in less often, and few garments are lost.
_SURE = 0.7


@dataclass(frozen=True)
class Clothes:
    labels: LabelMap
    """0 for background, otherwise 1 + the index in GARMENTS."""
    sure: NDArray[np.bool_]
    """Pixels that can be trusted for color: no shadows on a wall, no gaps between arms."""


class GarmentFinder(Protocol):
    def find(self, image: Image.Image) -> Clothes: ...


def read_scores(scores: NDArray[np.float32], size: tuple[int, int]) -> Clothes:
    """Scale (classes, H, W) scores to a (width, height) size, then pick the best class.

    Scaling the scores and not the finished labels keeps outlines smooth.
    """
    layers = np.stack(
        [
            np.asarray(Image.fromarray(layer).resize(size, Image.Resampling.BILINEAR))
            for layer in scores
        ]
    )
    chances = np.exp(layers - layers.max(axis=0))
    background = chances[0] / chances.sum(axis=0)
    return Clothes(np.argmax(layers, axis=0).astype(np.uint8), background <= 1 - _SURE)


def _session(model_path: Path, threads: int) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    # Idle worker threads otherwise spin and take CPU from requests in other threads.
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(str(model_path), options, providers=["CPUExecutionProvider"])


def _run(session: ort.InferenceSession, image: Image.Image) -> list[NDArray[np.float32]]:
    """Run a model on one photo. Safe to call from several threads at once."""
    source = session.get_inputs()[0]
    height, width = source.shape[2:]
    small = image.resize((int(width), int(height)), Image.Resampling.BILINEAR)
    photo = np.asarray(small, dtype=np.float32).transpose(2, 0, 1)[None]
    return [
        np.asarray(output, dtype=np.float32)[0]
        for output in session.run(None, {source.name: photo})
    ]


class OnnxGarmentFinder:
    """GarmentNet on ONNX Runtime, so the service does not need PyTorch installed."""

    def __init__(self, model_path: Path, threads: int = 1) -> None:
        self._session = _session(model_path, threads)

    def scores(self, image: Image.Image) -> NDArray[np.float32]:
        return _run(self._session, image)[0]

    def find(self, image: Image.Image) -> Clothes:
        return read_scores(self.scores(image), image.size)


Accessory = Literal["hat", "glasses", "bag", "shoes"]

# Class index in ml/extras.py, and how sure the model must be. The thresholds were chosen on
# development photos for few false reports; docs/evaluation.md has what they give on others.
# The model also has a class for scarves, but two of three reports were wrong.
_ACCESSORIES: dict[Accessory, tuple[int, float]] = {
    "hat": (1, 0.999),
    "glasses": (2, 0.7605),
    "bag": (4, 0.9857),
    "shoes": (5, 0.1735),
}
_KNIT = 0.9733
_SUREST_PIXELS = 10


@dataclass(frozen=True)
class Extras:
    accessories: dict[Accessory, NDArray[np.bool_]]
    """Where each accessory is, at the size of the photo."""
    knit: bool
    """Whether a sweater or cardigan is worn. Misses most, but is rarely wrong."""


class ExtrasFinder(Protocol):
    def find(self, image: Image.Image) -> Extras: ...


def _enlarge(mask: NDArray[np.bool_], size: tuple[int, int]) -> NDArray[np.bool_]:
    """Good enough for a main color, and much cheaper than scaling every class score."""
    return np.asarray(Image.fromarray(mask).resize(size, Image.Resampling.NEAREST))


class OnnxExtrasFinder:
    """ExtrasNet on ONNX Runtime."""

    def __init__(self, model_path: Path, threads: int = 1) -> None:
        self._session = _session(model_path, threads)

    def find(self, image: Image.Image) -> Extras:
        scores, knit = _run(self._session, image)
        exponent = np.exp(scores - scores.max(axis=0))
        chances = (exponent / exponent.sum(axis=0)).reshape(len(scores), -1)
        sureness = np.partition(chances, -_SUREST_PIXELS, axis=1)[:, -_SUREST_PIXELS:].mean(axis=1)
        labels = scores.argmax(axis=0)
        found = {
            name: _enlarge(labels == index, image.size)
            for name, (index, least) in _ACCESSORIES.items()
            if sureness[index] >= least and (labels == index).any()
        }
        return Extras(found, bool(knit >= _KNIT))
