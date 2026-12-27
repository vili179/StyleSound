"""Make an 8-bit version of the model, calibrated on training photos.

uv run --group train python -m ml.quantize
"""

from collections.abc import Iterator

import numpy as np
from onnxruntime.quantization import (
    CalibrationDataReader,
    QuantFormat,
    QuantType,
    quant_pre_process,
    quantize_static,
)

from .train import DATA, HELD_OUT, MODEL, SIDE

QUANTIZED = MODEL.with_name("garments.int8.onnx")
CALIBRATION_PHOTOS = 200


class Photos(CalibrationDataReader):  # type: ignore[misc]
    """Typical inputs, from which the quantizer learns each layer's range of values."""

    def __init__(self) -> None:
        photos = np.load(DATA / "photos.npy", mmap_mode="r")
        margin = (photos.shape[1] - SIDE) // 2
        window = slice(margin, margin + SIDE)
        self._batches: Iterator[np.ndarray] = (
            photos[row, window, window].astype(np.float32).transpose(2, 0, 1)[None]
            for row in range(HELD_OUT, HELD_OUT + CALIBRATION_PHOTOS)
        )

    def get_next(self) -> dict[str, np.ndarray] | None:
        batch = next(self._batches, None)
        return None if batch is None else {"photo": batch}


def main() -> None:
    prepared = MODEL.with_name("garments.prepared.onnx")
    quant_pre_process(str(MODEL), str(prepared))
    quantize_static(
        str(prepared),
        str(QUANTIZED),
        Photos(),
        quant_format=QuantFormat.QDQ,
        per_channel=True,
        activation_type=QuantType.QUInt8,
        weight_type=QuantType.QInt8,
    )
    prepared.unlink()
    print(f"{MODEL.stat().st_size / 1e6:.1f} MB -> {QUANTIZED.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
