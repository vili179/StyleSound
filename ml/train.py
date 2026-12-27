"""Fine-tune GarmentNet and export it to ONNX.

    uv run --group train python -m ml.train [--epochs 12]

Needs the arrays from ml.prepare. 300 of the prepared photos are held out to watch
for overfitting; the evaluation photos in ml.evaluate are never read here.
"""

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
from numpy.typing import NDArray
from torch import Tensor
from torch.nn import functional as F

from .model import CLASSES, GarmentNet

DATA = Path("data/train")
MODEL = Path("models/garments.onnx")
LOG = Path("docs/results/training.json")
SIDE = 256
HELD_OUT = 300


def batch(
    photos: NDArray[np.uint8],
    labels: NDArray[np.uint8],
    rows: NDArray[np.int64],
    rng: np.random.Generator | None,
) -> tuple[Tensor, Tensor]:
    """Load rows; with a generator, also crop, mirror and shift brightness at random."""
    room = photos.shape[1] - SIDE
    images, targets = [], []
    for row in rows:
        top, left = rng.integers(0, room + 1, 2) if rng else (room // 2, room // 2)
        window = np.s_[row, top : top + SIDE, left : left + SIDE]
        image: NDArray[Any] = photos[window].astype(np.float32)
        target = labels[window]
        if rng:
            if rng.random() < 0.5:
                image, target = image[:, ::-1], target[:, ::-1]
            image = (image - 128) * rng.uniform(0.7, 1.3) + 128 + rng.uniform(-30, 30)
            image = np.clip(image, 0, 255)
        images.append(image.transpose(2, 0, 1))
        targets.append(target)
    x = torch.from_numpy(np.stack(images).astype(np.float32))
    y = torch.from_numpy(np.stack(targets).astype(np.int64))
    return x.contiguous(memory_format=torch.channels_last), y


def loss_of(scores: Tensor, target: Tensor) -> Tensor:
    """Cross-entropy plus Dice. Dice keeps small garments from being outvoted by background."""
    # Score at the output's resolution; upsampling to 256 here would double the training time.
    small = target[:, ::2, ::2]
    cross_entropy = F.cross_entropy(scores, small)
    chance = scores.softmax(1)
    truth = F.one_hot(small, len(CLASSES)).permute(0, 3, 1, 2)
    both = (chance * truth).sum((0, 2, 3))
    dice = 2 * both / (chance.sum((0, 2, 3)) + truth.sum((0, 2, 3)) + 1)
    return cross_entropy + 1 - dice[1:].mean()


@torch.inference_mode()
def validate(
    model: GarmentNet,
    photos: NDArray[np.uint8],
    labels: NDArray[np.uint8],
    rows: NDArray[np.int64],
) -> tuple[float, list[float]]:
    """Return the loss and the IoU of each garment class over all held-out pixels."""
    model.eval()
    both = torch.zeros(len(CLASSES))
    either = torch.zeros(len(CLASSES))
    total = 0.0
    for chunk in np.array_split(rows, max(1, len(rows) // 32)):
        x, y = batch(photos, labels, chunk, None)
        scores = model(x)
        total += float(loss_of(scores, y)) * len(chunk)
        predicted, truth = scores.argmax(1), y[:, ::2, ::2]
        for k in range(len(CLASSES)):
            both[k] += ((predicted == k) & (truth == k)).sum()
            either[k] += ((predicted == k) | (truth == k)).sum()
    return total / len(rows), [round(v, 4) for v in (both / either)[1:].tolist()]


def export(model: GarmentNet) -> None:
    MODEL.parent.mkdir(exist_ok=True)
    model.eval()
    torch.onnx.export(
        model.to(memory_format=torch.contiguous_format),
        (torch.zeros(1, 3, SIDE, SIDE),),
        str(MODEL),
        input_names=["photo"],
        output_names=["scores"],
        external_data=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--rate", type=float, default=1e-3)
    args = parser.parse_args()

    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    photos = np.load(DATA / "photos.npy", mmap_mode="r")
    labels = np.load(DATA / "labels.npy", mmap_mode="r")
    held_out, rows = np.arange(HELD_OUT), np.arange(HELD_OUT, len(photos))

    model = GarmentNet().to(memory_format=torch.channels_last)
    fresh = [p for n, p in model.named_parameters() if not n.startswith("encoder.")]
    # The encoder already knows edges and shapes from ImageNet; large steps would erase that.
    optimizer = torch.optim.AdamW(
        [
            {"params": model.encoder.parameters(), "lr": args.rate / 5},
            {"params": fresh, "lr": args.rate},
        ],
        weight_decay=0.01,
    )
    steps = len(rows) // args.batch
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, [args.rate / 5, args.rate], total_steps=steps * args.epochs, pct_start=0.15
    )

    history = []
    best = 0.0
    for epoch in range(1, args.epochs + 1):
        model.train()
        start, running = time.perf_counter(), 0.0
        order = rng.permutation(rows)[: steps * args.batch].reshape(steps, args.batch)
        for chunk in order:
            x, y = batch(photos, labels, np.sort(chunk), rng)
            loss = loss_of(model(x), y)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            schedule.step()
            running += loss.item()
        held_out_loss, ious = validate(model, photos, labels, held_out)
        history.append(
            {
                "epoch": epoch,
                "train_loss": round(running / steps, 4),
                "held_out_loss": round(held_out_loss, 4),
                "held_out_iou": dict(zip(CLASSES[1:], ious, strict=True)),
                "seconds": round(time.perf_counter() - start),
            }
        )
        print(json.dumps(history[-1]), flush=True)
        if sum(ious) > best:
            best = sum(ious)
            torch.save(model.state_dict(), DATA / "best.pt")

    model.load_state_dict(torch.load(DATA / "best.pt", weights_only=True))
    export(model)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    settings = {"photos": len(rows), "held_out": HELD_OUT, **vars(args)}
    LOG.write_text(json.dumps({"settings": settings, "history": history}, indent=2) + "\n")
    print(f"Exported {MODEL}")


if __name__ == "__main__":
    main()
