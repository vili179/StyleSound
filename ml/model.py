"""A small network that labels each pixel as top, bottom, full-body garment or background."""

import hashlib
from pathlib import Path

import timm
import torch
from torch import Tensor, nn
from torch.nn import functional as F

CLASSES = ("background", "top", "bottom", "full")
ENCODER = "mobilenetv3_large_100.ra_in1k"
WEIGHTS = (
    "https://github.com/rwightman/pytorch-image-models/releases/download/"
    "v0.1-weights/mobilenetv3_large_100_ra-f55367f5.pth"
)
WEIGHTS_SHA256 = "f55367f56f62fa6115a03033835fd60ef3094a1e0fdce6f38a5c97cbab27295f"


def _imagenet_weights() -> dict[str, Tensor]:
    """Download the encoder's ImageNet weights.

    The file predates PyTorch's safe format, and loading the old one can run code. This
    exact file was checked to hold nothing but tensors, so the hash is the safeguard.
    """
    path = Path(torch.hub.get_dir()) / "checkpoints" / WEIGHTS.rsplit("/", 1)[1]
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.hub.download_url_to_file(WEIGHTS, str(path))
    if hashlib.sha256(path.read_bytes()).hexdigest() != WEIGHTS_SHA256:
        raise RuntimeError(f"{path} is not the file that was checked; refusing to load it")
    weights: dict[str, Tensor] = torch.load(path, map_location="cpu", weights_only=False)
    return weights


def _smooth(channels: int) -> nn.Sequential:
    """Depthwise then pointwise: a 3x3 convolution at a fraction of the cost."""
    return nn.Sequential(
        nn.Conv2d(channels, channels, 3, padding=1, groups=channels, bias=False),
        nn.Conv2d(channels, channels, 1, bias=False),
        nn.BatchNorm2d(channels),
        nn.ReLU(inplace=True),
    )


class GarmentNet(nn.Module):
    """MobileNetV3 encoder with a feature-pyramid decoder.

    Deep layers know what an object is but not exactly where; shallow layers are the
    reverse. The decoder adds them together from deep to shallow.
    """

    mean: Tensor
    std: Tensor

    def __init__(
        self, pretrained: bool = True, width: int = 64, classes: int = len(CLASSES)
    ) -> None:
        super().__init__()
        self.encoder = timm.create_model(ENCODER, pretrained=False, features_only=True)
        if pretrained:
            # The classifier layers are not used here, so extra keys are expected; missing are not.
            missing = self.encoder.load_state_dict(_imagenet_weights(), strict=False).missing_keys
            if missing:
                raise RuntimeError(f"ImageNet weights lack {missing[:3]}")
        channels = self.encoder.feature_info.channels()
        self.lateral = nn.ModuleList(nn.Conv2d(c, width, 1) for c in channels)
        self.smooth = nn.ModuleList(_smooth(width) for _ in channels[:-1])
        self.head = nn.Conv2d(width, classes, 1)
        # Part of the model, so no caller can feed it the wrong scale without noticing.
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1) * 255)
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1) * 255)

    def forward(self, photo: Tensor) -> Tensor:
        """Map (N, 3, H, W) RGB values from 0 to 255 to (N, classes, H/2, W/2) scores."""
        return self.decode(self.encode(photo))

    def encode(self, photo: Tensor) -> list[Tensor]:
        features: list[Tensor] = self.encoder((photo - self.mean) / self.std)
        return features

    def decode(self, features: list[Tensor]) -> Tensor:
        x = self.lateral[-1](features[-1])
        for i in range(len(features) - 2, -1, -1):
            x = F.interpolate(x, scale_factor=2.0, mode="nearest") + self.lateral[i](features[i])
            x = self.smooth[i](x)
        scores: Tensor = self.head(x)
        return scores
