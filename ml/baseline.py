"""The pretrained model GarmentNet is compared with: MediaPipe SelfieMulticlass 256x256."""

from pathlib import Path

import numpy as np
from ai_edge_litert.interpreter import Interpreter
from PIL import Image

from .fashionpedia import Mask

_CLOTHES = 4  # 0 background, 1 hair, 2 body skin, 3 face skin, 4 clothes, 5 accessories


class MediaPipeClothesFinder:
    def __init__(self, model_path: Path, threads: int = 1) -> None:
        self._interpreter = Interpreter(model_path=str(model_path), num_threads=threads)
        self._interpreter.allocate_tensors()
        self._input = self._interpreter.get_input_details()[0]
        self._output = self._interpreter.get_output_details()[0]

    def find(self, image: Image.Image) -> Mask:
        _, height, width, _ = self._input["shape"]
        small = image.resize((int(width), int(height)), Image.Resampling.BILINEAR)
        # The model expects -1..1. Feeding it 0..1 raises no error; it only finds clothes worse.
        tensor = np.asarray(small, dtype=np.float32)[None] / 127.5 - 1
        self._interpreter.set_tensor(self._input["index"], tensor)
        self._interpreter.invoke()
        scores = self._interpreter.get_tensor(self._output["index"])[0]
        others = np.delete(scores, _CLOTHES, axis=2).max(axis=2)
        margin = Image.fromarray((scores[..., _CLOTHES] - others).astype(np.float32))
        return np.asarray(margin.resize(image.size, Image.Resampling.BILINEAR)) > 0
