"""Read Fashionpedia annotations and turn garment outlines into masks."""

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

Mask = NDArray[np.bool_]
Annotation = dict[str, Any]

LAST_GARMENT = 12  # Categories 0-12 are whole garments, from shirts to capes.
FIRST_GARMENT_PART = 27  # Hoods, sleeves, pockets: already inside a garment.


def load(path: Path) -> tuple[list[dict[str, Any]], dict[int, list[Annotation]]]:
    """Return the images, sorted by file name, and their annotations by image id.

    File names are content hashes, so the order is arbitrary but the same for everyone.
    """
    dataset = json.loads(path.read_text())
    by_image: dict[int, list[Annotation]] = defaultdict(list)
    for annotation in dataset["annotations"]:
        by_image[annotation["image_id"]].append(annotation)
    return sorted(dataset["images"], key=lambda image: image["file_name"]), by_image


def decode_counts(text: str) -> list[int]:
    """Decode COCO run lengths: base-32 digits, each run relative to the one two before."""
    counts: list[int] = []
    position = 0
    while position < len(text):
        value = shift = 0
        while True:
            digit = ord(text[position]) - 48
            position += 1
            value |= (digit & 0x1F) << shift
            shift += 5
            if not digit & 0x20:
                break
        if digit & 0x10:
            value -= 1 << shift
        if len(counts) > 2:
            value += counts[-2]
        counts.append(value)
    return counts


def draw(annotations: list[Annotation], full: tuple[int, int], size: tuple[int, int]) -> Mask:
    """Rasterise the outlines at the photo's own size, then scale to the working size."""
    canvas = Image.new("L", full)
    pen = ImageDraw.Draw(canvas)
    for annotation in annotations:
        shape = annotation["segmentation"]
        if isinstance(shape, list):
            for points in shape:
                pen.polygon(points, fill=255)
            continue
        height, width = shape["size"]
        counts = decode_counts(shape["counts"])
        # Runs go down each column in turn.
        flat = np.repeat(np.arange(len(counts)) % 2 == 1, counts)
        canvas.paste(255, (0, 0), Image.fromarray(flat.reshape(width, height).T))
    return np.asarray(canvas.resize(size, Image.Resampling.BILINEAR)) > 127
