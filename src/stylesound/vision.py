"""Find the garments in a photo with the fine-tuned segmentation model."""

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


class GarmentFinder(Protocol):
    def find(self, image: Image.Image) -> LabelMap:
        """Label each pixel: 0 for background, otherwise 1 + the index in GARMENTS."""
        ...


def argmax_at(scores: NDArray[np.float32], size: tuple[int, int]) -> LabelMap:
    """Scale (classes, H, W) scores to a (width, height) size, then pick the best class.

    Scaling the scores and not the finished labels keeps outlines smooth.
    """
    layers = [
        np.asarray(Image.fromarray(layer).resize(size, Image.Resampling.BILINEAR))
        for layer in scores
    ]
    return np.argmax(np.stack(layers), axis=0).astype(np.uint8)


class OnnxGarmentFinder:
    """GarmentNet on ONNX Runtime, so the service does not need PyTorch installed."""

    def __init__(self, model_path: Path, threads: int = 2) -> None:
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        # Idle worker threads otherwise spin and take CPU from requests in other threads.
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self._session = ort.InferenceSession(
            str(model_path), options, providers=["CPUExecutionProvider"]
        )
        self._input = self._session.get_inputs()[0].name
        _, _, height, width = self._session.get_inputs()[0].shape
        self._size = (int(width), int(height))

    def scores(self, image: Image.Image) -> NDArray[np.float32]:
        small = image.resize(self._size, Image.Resampling.BILINEAR)
        photo = np.asarray(small, dtype=np.float32).transpose(2, 0, 1)[None]
        # run() is safe to call from several threads at once.
        output = self._session.run(None, {self._input: photo})[0]
        result: NDArray[np.float32] = np.asarray(output, dtype=np.float32)[0]
        return result

    def find(self, image: Image.Image) -> LabelMap:
        return argmax_at(self.scores(image), image.size)
