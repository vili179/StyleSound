"""Turn part of the Fashionpedia training split into fixed-size arrays.

    uv run python -m ml.prepare <train annotations.json> <image folder or zip>

Decoding photos once here keeps the four CPU cores busy with training instead.
"""

import argparse
import io
import random
import zipfile
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from . import fashionpedia
from .fashionpedia import Annotation

OUT = Path("data/train")
SIDE = 288  # Larger than the 256 the model sees, so training can crop at random.
# Drawn in this order, so a jacket covers the dress under it.
REGIONS = {3: range(9, 13), 2: range(6, 9), 1: range(0, 6)}

Job = tuple[Path, str, list[Annotation]]


@lru_cache(maxsize=1)
def _archive(path: Path) -> zipfile.ZipFile:
    """Open once per worker: reading the index of 45,000 names costs more than a photo."""
    return zipfile.ZipFile(path)


def convert(
    job: Job, regions: Mapping[int, range] = REGIONS
) -> tuple[NDArray[np.uint8], NDArray[np.uint8]]:
    source, name, annotations = job
    if source.is_dir():
        data = (source / name).read_bytes()
    else:
        data = _archive(source).read(f"train/{name}")
    with Image.open(io.BytesIO(data)) as original:
        full = original.size
        small = original.convert("RGB").resize((SIDE, SIDE), Image.Resampling.BILINEAR)
    label = np.zeros((SIDE, SIDE), dtype=np.uint8)
    for region, categories in regions.items():
        chosen = [a for a in annotations if a["category_id"] in categories]
        if chosen:
            label[fashionpedia.draw(chosen, full, (SIDE, SIDE))] = region
    return np.asarray(small), label


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("--count", type=int, default=6000)
    args = parser.parse_args()

    images, by_image = fashionpedia.load(args.annotations)
    chosen = random.Random(0).sample(images, args.count)
    jobs = [(args.images, i["file_name"], by_image[i["id"]]) for i in chosen]
    del images, by_image
    OUT.mkdir(parents=True, exist_ok=True)
    shape = (args.count, SIDE, SIDE)
    photos = np.lib.format.open_memmap(OUT / "photos.npy", "w+", np.uint8, (*shape, 3))
    labels = np.lib.format.open_memmap(OUT / "labels.npy", "w+", np.uint8, shape)
    with ProcessPoolExecutor() as pool:
        for i, (photo, label) in enumerate(pool.map(convert, jobs, chunksize=16)):
            photos[i], labels[i] = photo, label
    print(f"Wrote {args.count} photos to {OUT}")


if __name__ == "__main__":
    main()
