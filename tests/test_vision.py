"""The two trained models on example photos, so a bad export or a wrong threshold is noticed."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from stylesound.api import create_app
from stylesound.vision import GARMENTS, OnnxExtrasFinder, OnnxGarmentFinder

MODELS = Path("models")
PHOTOS = Path("tests/photos")


def test_garments_are_told_apart() -> None:
    image = Image.open(PHOTOS / "orange-jacket.jpg").convert("RGB")
    labels = OnnxGarmentFinder(MODELS / "garments.onnx").find(image).labels
    assert labels.shape == (image.height, image.width)
    height = {
        name: (labels == i).nonzero()[0].mean() for i, name in enumerate(GARMENTS, 1) if i < 3
    }
    assert height["top"] < height["bottom"]


@pytest.mark.parametrize(
    ("sample", "worn"), [("orange-jacket", "shoes"), ("red-coat", "hat")], ids=str
)
def test_accessories_are_found(sample: str, worn: str) -> None:
    image = Image.open(PHOTOS / f"{sample}.jpg").convert("RGB")
    found = OnnxExtrasFinder(MODELS / "extras.onnx").find(image).accessories
    assert worn in found
    assert all(mask.shape == (image.height, image.width) for mask in found.values())


def test_clear_glasses_get_no_color() -> None:
    """Behind clear lenses is skin, which the page once reported as pink glasses."""
    photo = Path("src/stylesound/static/samples/blue-suit.jpg")
    extras = OnnxExtrasFinder(MODELS / "extras.onnx")
    assert "glasses" in extras.find(Image.open(photo).convert("RGB")).accessories
    app = create_app("", OnnxGarmentFinder(MODELS / "garments.onnx"), extras)
    body = TestClient(app).post("/api/outfits", files={"photo": photo.read_bytes()}).json()
    assert "glasses" not in {item["kind"] for item in body["accessories"]}
