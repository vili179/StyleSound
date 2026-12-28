"""The two trained models on example photos, so a bad export or a wrong threshold is noticed."""

from pathlib import Path

import pytest
from PIL import Image

from stylesound.vision import GARMENTS, OnnxExtrasFinder, OnnxGarmentFinder

MODELS = Path("models")
SAMPLES = Path("src/stylesound/static/samples")


def test_garments_are_told_apart() -> None:
    image = Image.open(SAMPLES / "orange-jacket.jpg").convert("RGB")
    labels = OnnxGarmentFinder(MODELS / "garments.onnx").find(image)
    assert labels.shape == (image.height, image.width)
    height = {
        name: (labels == i).nonzero()[0].mean() for i, name in enumerate(GARMENTS, 1) if i < 3
    }
    assert height["top"] < height["bottom"]


@pytest.mark.parametrize(
    ("sample", "worn"), [("orange-jacket", "shoes"), ("red-coat", "hat")], ids=str
)
def test_accessories_are_found(sample: str, worn: str) -> None:
    image = Image.open(SAMPLES / f"{sample}.jpg").convert("RGB")
    found = OnnxExtrasFinder(MODELS / "extras.onnx").find(image).accessories
    assert worn in found
    assert all(mask.shape == (image.height, image.width) for mask in found.values())
