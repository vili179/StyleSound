"""Compare clothes finders on photos with human-drawn garment outlines.

    uv run python -m ml.evaluate <validation annotations.json> <image folder> [--split dev|test]

Uses the Fashionpedia validation split, which training never reads. The first 200 photos
(dev) were used to make choices; the other 958 (test) only to report results.
The photos carry their own licenses, so the repository holds only the results.
"""

import argparse
import csv
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from math import sqrt
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from stylesound.color import name_color
from stylesound.light import neutralize
from stylesound.mood import raw_outfit_mood
from stylesound.outfit import NoClothesFoundError, analyze, shrink
from stylesound.vision import GARMENTS, OnnxGarmentFinder

from . import fashionpedia
from .baseline import MediaPipeClothesFinder
from .fashionpedia import FIRST_GARMENT_PART, LAST_GARMENT, Annotation, Mask
from .prepare import REGIONS

BASELINE = Path("models/selfie_multiclass_256x256.tflite")
RESULTS = Path("docs/results")
DEV_SIZE = 200
METHODS = ("fine_tuned", "pretrained", "center_crop", "whole_photo")


@dataclass(frozen=True)
class Scored:
    iou: float
    color: str | None
    """Name of the main color, or None when too little clothing was found."""
    color_error: float | None
    """Lab distance from the main color inside the human outline."""


@dataclass(frozen=True)
class Outcome:
    file: str
    reference: str
    raw_mood: tuple[float, float]
    methods: dict[str, Scored]
    garment_pixels: NDArray[np.int64]
    """Per garment: pixels in both masks, pixels in either."""


@lru_cache(maxsize=1)
def finders(model: Path) -> tuple[OnnxGarmentFinder, MediaPipeClothesFinder]:
    return OnnxGarmentFinder(model, threads=1), MediaPipeClothesFinder(BASELINE)


def center_rectangle(width: int, height: int) -> Mask:
    """The middle 40% by 60%: what "the person is in the middle" gives without a model."""
    mask = np.zeros((height, width), dtype=np.bool_)
    mask[int(height * 0.2) : int(height * 0.8), int(width * 0.3) : int(width * 0.7)] = True
    return mask


def evaluate(job: tuple[Path, Path, list[Annotation]]) -> Outcome | str:
    model, path, annotations = job
    fine_tuned, pretrained = finders(model)
    with Image.open(path) as original:
        full = original.size
        image = shrink(original)

    def drawn(categories: range) -> Mask:
        chosen = [a for a in annotations if a["category_id"] in categories]
        return fashionpedia.draw(chosen, full, image.size)

    truth = drawn(range(LAST_GARMENT + 1))
    # Shoes, scarves, tights: worn, but models disagree on whether they are "clothes".
    scored = truth | ~drawn(range(LAST_GARMENT + 1, FIRST_GARMENT_PART))
    clothes = fine_tuned.find(image)
    labels = clothes.labels
    lit = image
    image = neutralize(image, labels > 0)
    try:
        reference = analyze(image, truth)
    except NoClothesFoundError:
        return path.name
    main = reference.palette[0].lab

    def score(mask: Mask, sure: Mask | None = None) -> Scored:
        iou = float((truth & mask & scored).sum() / ((truth | mask) & scored).sum())
        try:
            found = analyze(image, mask, sure).palette[0].lab
        except NoClothesFoundError:
            return Scored(iou, None, None)
        return Scored(iou, name_color(found), float(np.linalg.norm(found - main)))

    true_labels = np.zeros_like(labels)
    for region, categories in REGIONS.items():
        true_labels[drawn(categories)] = region
    pixels = np.array(
        [
            [
                ((labels == k) & (true_labels == k) & scored).sum(),
                (((labels == k) | (true_labels == k)) & scored).sum(),
            ]
            for k in range(1, len(GARMENTS) + 1)
        ]
    )
    return Outcome(
        file=path.name,
        reference=name_color(main),
        raw_mood=raw_outfit_mood(reference.palette),
        methods={
            "fine_tuned": score(labels > 0, clothes.sure),
            "pretrained": score(pretrained.find(lit)),
            "center_crop": score(center_rectangle(*image.size)),
            "whole_photo": score(np.ones_like(truth)),
        },
        garment_pixels=pixels,
    )


def wilson(successes: int, n: int) -> list[float]:
    """95% Wilson score interval."""
    z = 1.96
    p = successes / n
    middle = p + z**2 / (2 * n)
    spread = z * sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    return [round((middle + side * spread) / (1 + z**2 / n), 3) for side in (-1, 1)]


def bootstrap(differences: NDArray[np.float64]) -> list[float]:
    """95% interval of the mean, from resampling photos."""
    rng = np.random.default_rng(0)
    rows = rng.integers(0, len(differences), (5000, len(differences)))
    low, high = np.quantile(differences[rows].mean(axis=1), [0.025, 0.975])
    return [round(float(low), 3), round(float(high), 3)]


def summarize(outcomes: list[Outcome]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    # A photo with no answer counts as wrong, so refusing cannot raise the score.
    right = {m: np.array([o.methods[m].color == o.reference for o in outcomes]) for m in METHODS}
    ious = {m: np.array([o.methods[m].iou for o in outcomes]) for m in METHODS}
    for method in METHODS:
        errors = [e for o in outcomes if (e := o.methods[method].color_error) is not None]
        correct = int(right[method].sum())
        summary[method] = {
            "mean_iou": round(float(ious[method].mean()), 3),
            "median_iou": round(float(np.median(ious[method])), 3),
            "photos_with_iou_below_0.5": int((ious[method] < 0.5).sum()),
            "same_color_name": correct,
            "same_color_rate": round(correct / len(outcomes), 3),
            "same_color_interval_95": wilson(correct, len(outcomes)),
            "no_answer": sum(o.methods[method].color is None for o in outcomes),
            "median_color_error": round(float(np.median(errors)), 2),
        }
    both, either = np.sum([o.garment_pixels for o in outcomes], axis=0).T
    summary["fine_tuned"]["garment_iou"] = {
        g: round(float(b / e), 3) for g, b, e in zip(GARMENTS, both, either, strict=True)
    }
    summary["fine_tuned_vs_pretrained"] = {
        "mean_iou_difference": round(float((ious["fine_tuned"] - ious["pretrained"]).mean()), 3),
        "interval_95": bootstrap(ious["fine_tuned"] - ious["pretrained"]),
        "color_right_only_fine_tuned": int((right["fine_tuned"] & ~right["pretrained"]).sum()),
        "color_right_only_pretrained": int((right["pretrained"] & ~right["fine_tuned"]).sum()),
    }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("--split", choices=["dev", "test"], default="test")
    parser.add_argument("--model", type=Path, default=Path("models/garments.onnx"))
    parser.add_argument("--name", help="result file name, default photos_<split>")
    args = parser.parse_args()

    images, by_image = fashionpedia.load(args.annotations)
    chosen = images[:DEV_SIZE] if args.split == "dev" else images[DEV_SIZE:]
    jobs = [(args.model, args.images / i["file_name"], by_image[i["id"]]) for i in chosen]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(evaluate, jobs, chunksize=8))
    outcomes = [r for r in results if isinstance(r, Outcome)]
    moods = np.array([o.raw_mood for o in outcomes])
    report = {
        "split": args.split,
        "model": args.model.name,
        "photos": len(outcomes),
        "skipped_annotated_clothing_too_small": [r for r in results if isinstance(r, str)],
        **summarize(outcomes),
        "raw_reference_mood": {
            "mean": moods.mean(axis=0).round(3).tolist(),
            "standard_deviation": moods.std(axis=0).round(3).tolist(),
        },
    }

    RESULTS.mkdir(parents=True, exist_ok=True)
    name = args.name or f"photos_{args.split}"
    (RESULTS / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n")
    with (RESULTS / f"{name}.csv").open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            ["file", "reference_color"] + [f"{m}_{c}" for m in METHODS for c in ("color", "iou")]
        )
        for o in outcomes:
            cells = [v for m in METHODS for v in (o.methods[m].color, f"{o.methods[m].iou:.3f}")]
            writer.writerow([o.file, o.reference, *cells])
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
