"""Train and test a second model: accessories, and whether the outfit has a knit.

    uv run --group train python -m ml.extras prepare <train annotations.json> <images zip>
    uv run --group train python -m ml.extras train
    uv run --group train python -m ml.extras test

It starts from the garment model's weights but is saved separately, so the garment results
in docs/evaluation.md hold whatever happens here.

Leather is not covered: Fashionpedia has no label for it, so it could not be measured.
"""

import argparse
import json
import random
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import torch
from numpy.typing import NDArray
from torch import Tensor, nn
from torch.nn import functional as F

from stylesound.color import name_color
from stylesound.palette import extract_palette

from . import fashionpedia
from .evaluate import wilson
from .model import GarmentNet
from .prepare import Job, convert

DATA = Path("data/extras")
START = Path("data/train/best.pt")
MODEL = Path("models/extras.onnx")
RESULTS = Path("docs/results/extras.json")
SIDE = 256
# About 0.06% of the photo. A pair of glasses is barely larger.
SUREST_PIXELS = 10

# Small things last: they lie on top of the large ones.
REGIONS = {4: range(24, 25), 5: range(23, 24), 3: range(25, 26), 1: range(14, 15), 2: range(13, 14)}
ACCESSORIES = ("hat", "glasses", "scarf", "bag", "shoes")
CLASSES = ("background", *ACCESSORIES)
KNIT = {2, 3}  # Sweaters and cardigans.

# Used by the garment model, which these weights start from, so not usable for testing.
ALREADY_SEEN = 15_300
DEV, TEST = 1500, 3000
RARE = {2, 3, 14, 25}
OTHERS = 4500


def prepare(annotations: Path, images_zip: Path) -> None:
    images, by_image = fashionpedia.load(annotations)
    seen = {i["id"] for i in random.Random(0).sample(images, ALREADY_SEEN)}
    unseen = [i for i in images if i["id"] not in seen]
    random.Random(1).shuffle(unseen)
    dev, test = unseen[:DEV], unseen[DEV : DEV + TEST]
    tested = {i["id"] for i in dev + test}
    rest = [i for i in images if i["id"] not in tested]
    random.Random(2).shuffle(rest)

    def has_rare(image: dict[str, Any]) -> bool:
        return any(a["category_id"] in RARE for a in by_image[image["id"]])

    rare = [i for i in rest if has_rare(i)]
    train = rare + [i for i in rest if not has_rare(i)][:OTHERS]
    DATA.mkdir(parents=True, exist_ok=True)
    for split, chosen in (("dev", dev), ("test", test), ("train", train)):
        jobs: list[Job] = [(images_zip, i["file_name"], by_image[i["id"]]) for i in chosen]
        knit = [any(a["category_id"] in KNIT for a in by_image[i["id"]]) for i in chosen]
        np.save(DATA / f"{split}_knit.npy", np.array(knit, dtype=np.float32))
        _write(split, jobs)
        print(f"{split}: {len(chosen)} photos, {sum(knit)} with a knit", flush=True)


def _convert(job: Job) -> tuple[NDArray[np.uint8], NDArray[np.uint8]]:
    return convert(job, REGIONS)


def _write(split: str, jobs: list[Job]) -> None:
    shape = (len(jobs), 288, 288)
    photos = np.lib.format.open_memmap(DATA / f"{split}_photos.npy", "w+", np.uint8, (*shape, 3))
    labels = np.lib.format.open_memmap(DATA / f"{split}_labels.npy", "w+", np.uint8, shape)
    with ProcessPoolExecutor() as pool:
        for i, (photo, label) in enumerate(pool.map(_convert, jobs, chunksize=16)):
            photos[i], labels[i] = photo, label


class ExtrasNet(GarmentNet):
    """The garment network with accessory classes and one more output for the knit."""

    def __init__(self) -> None:
        super().__init__(pretrained=False, classes=len(CLASSES))
        self.knit = nn.Sequential(nn.Dropout(0.2), nn.Linear(960, 1))

    def both(self, photo: Tensor) -> tuple[Tensor, Tensor]:
        features = self.encode(photo)
        return self.decode(features), self.knit(features[-1].mean((2, 3)))[:, 0]


class Exported(nn.Module):
    def __init__(self, model: ExtrasNet) -> None:
        super().__init__()
        self.model = model

    def forward(self, photo: Tensor) -> tuple[Tensor, Tensor]:
        scores, knit = self.model.both(photo)
        return scores, knit.sigmoid()


def load(split: str) -> tuple[NDArray[np.uint8], NDArray[np.uint8], NDArray[np.float32]]:
    return (
        np.load(DATA / f"{split}_photos.npy", mmap_mode="r"),
        np.load(DATA / f"{split}_labels.npy", mmap_mode="r"),
        np.load(DATA / f"{split}_knit.npy"),
    )


def segmentation_loss(scores: Tensor, target: Tensor) -> Tensor:
    small = target[:, ::2, ::2]
    # Accessories cover very little of a photo; without weights "background" always wins.
    weight = torch.tensor([1.0, 4, 6, 4, 3, 2])
    chance = scores.softmax(1)
    truth = F.one_hot(small, len(CLASSES)).permute(0, 3, 1, 2)
    both = (chance * truth).sum((0, 2, 3))
    total = chance.sum((0, 2, 3)) + truth.sum((0, 2, 3))
    present = truth.sum((0, 2, 3)) > 0
    present[0] = False
    dice = (2 * both + 1) / (total + 1)
    return F.cross_entropy(scores, small, weight=weight) + 1 - dice[present].mean()


def train(epochs: int, size: int = 16, rate: float = 8e-4) -> None:
    from .train import batch

    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    photos, labels, knit = load("train")
    model = ExtrasNet().to(memory_format=torch.channels_last)
    start = torch.load(START, weights_only=True)
    model.load_state_dict({k: v for k, v in start.items() if "head" not in k}, strict=False)
    fresh = [p for n, p in model.named_parameters() if not n.startswith("encoder.")]
    optimizer = torch.optim.AdamW(
        [{"params": model.encoder.parameters(), "lr": rate / 5}, {"params": fresh, "lr": rate}],
        weight_decay=0.01,
    )
    steps = len(photos) // size
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, [rate / 5, rate], total_steps=steps * epochs, pct_start=0.1
    )
    for epoch in range(1, epochs + 1):
        model.train()
        begin, running = time.perf_counter(), 0.0
        order = rng.permutation(len(photos))[: steps * size].reshape(steps, size)
        for step, chunk in enumerate(order, start=1):
            rows = np.sort(chunk)
            x, y = batch(photos, labels, rows, rng)
            scores, knit_score = model.both(x)
            loss = segmentation_loss(scores, y)
            loss = loss + 0.5 * F.binary_cross_entropy_with_logits(
                knit_score, torch.from_numpy(knit[rows])
            )
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            schedule.step()
            running += loss.item()
            if step % 100 == 0:
                print(f"{epoch} {step}/{steps} {running / step:.3f}", flush=True)
        print(f"epoch {epoch}: {time.perf_counter() - begin:.0f} s", flush=True)
        torch.save(model.state_dict(), DATA / "last.pt")
    model.eval()
    torch.onnx.export(
        Exported(model.to(memory_format=torch.contiguous_format)),
        (torch.zeros(1, 3, SIDE, SIDE),),
        str(MODEL),
        input_names=["photo"],
        output_names=["scores", "knit"],
        external_data=False,
    )


@torch.inference_mode()
def predict(
    model: ExtrasNet, photos: NDArray[np.uint8]
) -> tuple[NDArray[np.uint8], NDArray[np.float32], NDArray[np.float32]]:
    """Return labels at half size, how sure the model is of each class, and of the knit."""
    model.eval()
    labels, sureness, knits = [], [], []
    room = (photos.shape[1] - SIDE) // 2
    for start in range(0, len(photos), 32):
        window = photos[start : start + 32, room : room + SIDE, room : room + SIDE]
        scores, knit = model.both(torch.from_numpy(window.astype(np.float32)).permute(0, 3, 1, 2))
        labels.append(scores.argmax(1).to(torch.uint8).numpy())
        chance = scores.softmax(1).flatten(2)
        sureness.append(chance.topk(SUREST_PIXELS, 2).values.mean(2).numpy())
        knits.append(knit.sigmoid().numpy())
    return np.concatenate(labels), np.concatenate(sureness), np.concatenate(knits)


def rates(said: NDArray[np.bool_], true: NDArray[np.bool_]) -> dict[str, Any]:
    right, shown, present = int((said & true).sum()), int(said.sum()), int(true.sum())
    return {
        "photos_with_it": present,
        "reported": shown,
        "correct_reports": right,
        "precision": round(right / shown, 3) if shown else None,
        "precision_interval_95": wilson(right, shown) if shown else None,
        "recall": round(right / present, 3),
        "recall_interval_95": wilson(right, present),
    }


def lowest_threshold(
    score: NDArray[np.float32], true: NDArray[np.bool_], precision: float
) -> float:
    """Return the lowest score at which reports so far are precise enough."""
    order = np.argsort(-score)
    correct = np.cumsum(true[order]) / np.arange(1, len(order) + 1)
    # Skip the first few, where one photo swings the precision.
    enough = np.flatnonzero(correct[9:] >= precision)
    return float(score[order[enough[-1] + 9]]) if len(enough) else 1.0


def test(precision: float = 0.9) -> None:
    """Choose thresholds on dev for few false reports, then measure on test."""
    model = ExtrasNet()
    model.load_state_dict(torch.load(DATA / "last.pt", weights_only=True))
    room = (288 - SIDE) // 2
    report: dict[str, Any] = {"wanted_precision_on_dev": precision, "test_photos": TEST}
    dev_photos, dev_labels, dev_knit = load("dev")
    _, dev_sure, dev_knit_score = predict(model, dev_photos)
    photos, labels, knit = load("test")
    predicted, sure, knit_score = predict(model, photos)
    truth = labels[:, room : room + SIDE, room : room + SIDE]
    dev_truth = dev_labels[:, room : room + SIDE, room : room + SIDE]
    for k, name in enumerate(ACCESSORIES, start=1):
        threshold = lowest_threshold(dev_sure[:, k], (dev_truth == k).any((1, 2)), precision)
        # A confident spot with no pixel labeled as this class has no color to report.
        said = (sure[:, k] >= threshold) & (predicted == k).any((1, 2))
        real = (truth == k).any((1, 2))
        same = 0
        for row in np.flatnonzero(said & real):
            image = photos[row, room : room + SIDE, room : room + SIDE][::2, ::2]
            colors = [
                name_color(extract_palette(image, mask)[0].lab)
                for mask in (predicted[row] == k, truth[row][::2, ::2] == k)
                if mask.any()
            ]
            same += len(colors) == 2 and colors[0] == colors[1]
        both = int((said & real).sum())
        report[name] = {
            "threshold": round(threshold, 4),
            **rates(said, real),
            "same_main_color_when_correct": round(same / both, 3) if both else None,
        }
    threshold = lowest_threshold(dev_knit_score, dev_knit > 0, precision)
    report["knit"] = {"threshold": round(threshold, 4), **rates(knit_score >= threshold, knit > 0)}
    RESULTS.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    first = commands.add_parser("prepare")
    first.add_argument("annotations", type=Path)
    first.add_argument("images", type=Path)
    commands.add_parser("train").add_argument("--epochs", type=int, default=4)
    commands.add_parser("test")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.annotations, args.images)
    elif args.command == "train":
        train(args.epochs)
    else:
        test()


if __name__ == "__main__":
    main()
