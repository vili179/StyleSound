"""Check what the light correction and the "sure" pixels do to the main color.

    uv run python -m ml.light <validation annotations.json> <image folder> [--split dev|test]

Nobody recorded the true colors of these clothes. So known colored lights are added to each photo,
and the main color should stay what it was without them.
"""

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from stylesound.color import name_color
from stylesound.light import neutralize
from stylesound.outfit import NoClothesFoundError, analyze, shrink
from stylesound.palette import erode
from stylesound.vision import Clothes, OnnxGarmentFinder

from . import fashionpedia
from .evaluate import DEV_SIZE, RESULTS
from .fashionpedia import FIRST_GARMENT_PART, LAST_GARMENT, Annotation

# How much of the red, green and blue light arrives, before brightness is evened out.
LIGHTS = {
    "none": (1.0, 1.0, 1.0),
    "warm": (1.25, 1.0, 0.72),
    "very warm": (1.45, 1.0, 0.5),
    "cool": (0.82, 1.0, 1.25),
    "green": (0.9, 1.08, 0.85),
    "pink": (1.15, 0.92, 1.1),
}


@lru_cache(maxsize=1)
def finder() -> OnnxGarmentFinder:
    return OnnxGarmentFinder(Path("models/garments.onnx"))


def under(image: Image.Image, light: tuple[float, float, float]) -> Image.Image:
    levels = np.arange(256) / 255
    linear = np.where(levels <= 0.04045, levels / 12.92, ((levels + 0.055) / 1.055) ** 2.4)
    gains = np.array(light) / (np.array(light) @ [0.2126, 0.7152, 0.0722])
    lit = np.clip(linear[:, None] * gains, 0, 1)
    tables = np.where(lit <= 0.0031308, lit * 12.92, 1.055 * lit ** (1 / 2.4) - 0.055)
    return image.point((tables.T * 255).round().astype(int).ravel().tolist())


def main_color(image: Image.Image, clothes: Clothes, corrected: bool) -> str | None:
    mask = clothes.labels > 0
    try:
        if corrected:
            found = analyze(neutralize(image, mask), mask, clothes.sure)
        else:
            found = analyze(image, mask)
    except NoClothesFoundError:
        return None
    return name_color(found.palette[0].lab)


def measure(job: tuple[Path, list[Annotation]]) -> dict[str, float] | None:
    path, annotations = job
    with Image.open(path) as original:
        full = original.size
        image = shrink(original)

    def drawn(last: int) -> fashionpedia.Mask:
        chosen = [a for a in annotations if a["category_id"] in range(last)]
        return fashionpedia.draw(chosen, full, image.size)

    try:
        reference = name_color(analyze(image, drawn(LAST_GARMENT + 1)).palette[0].lab)
    except NoClothesFoundError:
        return None
    row: dict[str, float] = {}
    for name, light in LIGHTS.items():
        lit = under(image, light)
        clothes = finder().find(lit)
        for corrected in (False, True):
            key = f"{name}, {'after' if corrected else 'before'}"
            row[key] = main_color(lit, clothes, corrected) == reference

    clothes = finder().find(image)
    outside = ~drawn(FIRST_GARMENT_PART)
    mask = clothes.labels > 0
    for key, used in (("before", mask), ("after", mask & clothes.sure)):
        inner = erode(used, 2)
        row[f"background, {key}"] = float((inner & outside).sum()) / max(1, int(inner.sum()))
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("--split", choices=["dev", "test"], default="test")
    args = parser.parse_args()

    images, by_image = fashionpedia.load(args.annotations)
    chosen = images[:DEV_SIZE] if args.split == "dev" else images[DEV_SIZE:]
    jobs = [(args.images / i["file_name"], by_image[i["id"]]) for i in chosen]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        rows = [row for row in pool.map(measure, jobs, chunksize=8) if row]

    report: dict[str, object] = {"split": args.split, "photos": len(rows)}
    for light in LIGHTS:
        report[light] = {
            when: int(sum(row[f"{light}, {when}"] for row in rows)) for when in ("before", "after")
        }
    for when in ("before", "after"):
        shares = np.array([row[f"background, {when}"] for row in rows])
        report[f"background pixels, {when}"] = {
            "mean_share": round(float(shares.mean()), 4),
            "photos_above_10_percent": int((shares > 0.1).sum()),
        }
    (RESULTS / f"light_{args.split}.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
