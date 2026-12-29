"""Measure how fast the model runs, alone and behind the HTTP API.

    DATABASE_URL=... uv run --group train python -m ml.benchmark

Needs the output of ml.train and ml.quantize. Run it on an idle machine.
Numbers from different machines cannot be compared.
"""

import http.client
import json
import os
import platform
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import torch
from numpy.typing import NDArray
from PIL import Image

from stylesound.outfit import shrink
from stylesound.vision import OnnxGarmentFinder

from .model import GarmentNet
from .train import DATA, MODEL

QUANTIZED = MODEL.with_name("garments.int8.onnx")
PHOTO = Path("tests/photos/orange-jacket.jpg")
RESULT = Path("docs/results/speed.json")
WARM_UP, RUNS = 20, 200
CLIENTS, SECONDS = 8, 12
PORT = 8123


def spread(milliseconds: list[float]) -> dict[str, float]:
    p50, p95 = np.quantile(milliseconds, [0.5, 0.95])
    return {"p50_ms": round(float(p50), 1), "p95_ms": round(float(p95), 1)}


def time_calls(call: Callable[[], object]) -> dict[str, float]:
    for _ in range(WARM_UP):
        call()
    times = []
    for _ in range(RUNS):
        start = time.perf_counter()
        call()
        times.append((time.perf_counter() - start) * 1000)
    return spread(times)


def pytorch_call(image: Image.Image, threads: int) -> Callable[[], object]:
    torch.set_num_threads(threads)
    model = GarmentNet(pretrained=False)
    model.load_state_dict(torch.load(DATA / "best.pt", weights_only=True))
    model.eval()

    def call() -> object:
        small = image.resize((256, 256), Image.Resampling.BILINEAR)
        photo: NDArray[np.float32] = np.asarray(small, dtype=np.float32).transpose(2, 0, 1)
        with torch.inference_mode():
            return model(torch.from_numpy(photo.copy())[None]).numpy()

    return call


def request(connection: http.client.HTTPConnection, body: bytes, kind: str) -> int:
    connection.request("POST", "/api/outfits", body, {"Content-Type": kind})
    response = connection.getresponse()
    response.read()
    return response.status


def load_test(threads: int, workers: int) -> dict[str, Any]:
    """Send photos from several clients at once and time the answers."""
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "--factory", "stylesound.api:from_environment"]  # noqa: RUF005
        + ["--port", str(PORT), "--log-level", "warning", "--workers", str(workers)],
        env={**os.environ, "MODEL_THREADS": str(threads), "OPENBLAS_NUM_THREADS": "1"},
    )
    kind = "multipart/form-data; boundary=x"
    head = b'--x\r\nContent-Disposition: form-data; name="photo"; filename="p"\r\n\r\n'
    body = head + PHOTO.read_bytes() + b"\r\n--x--\r\n"
    try:
        for _ in range(100):
            try:
                request(http.client.HTTPConnection("127.0.0.1", PORT), body, kind)
                break
            except ConnectionError:
                time.sleep(0.2)
        times: list[float] = []
        failures = 0
        begin = time.perf_counter()
        measure_from, stop_at = begin + 2, begin + 2 + SECONDS

        def client() -> None:
            nonlocal failures
            connection = http.client.HTTPConnection("127.0.0.1", PORT)
            while (start := time.perf_counter()) < stop_at:
                status = request(connection, body, kind)
                if start >= measure_from:
                    times.append((time.perf_counter() - start) * 1000)
                    failures += status != 200

        clients = [threading.Thread(target=client) for _ in range(CLIENTS)]
        for thread in clients:
            thread.start()
        for thread in clients:
            thread.join()
    finally:
        server.terminate()
        server.wait()
    return {
        "workers": workers,
        "model_threads": threads,
        "requests": len(times),
        "failures": failures,
        "requests_per_second": round(len(times) / SECONDS, 1),
        **spread(times),
    }


def cpu_name() -> str:
    info = Path("/proc/cpuinfo")
    lines = info.read_text().splitlines() if info.exists() else []
    names = [line.split(":")[1].strip() for line in lines if line.startswith("model name")]
    return names[0] if names else platform.processor()


def main() -> None:
    with Image.open(PHOTO) as original:
        image = shrink(original)
    alone = {}
    for threads in (1, 4):
        alone[f"pytorch_{threads}_threads"] = time_calls(pytorch_call(image, threads))
        for name, path in (("onnx", MODEL), ("onnx_int8", QUANTIZED)):
            finder = OnnxGarmentFinder(path, threads)
            alone[f"{name}_{threads}_threads"] = time_calls(lambda f=finder: f.scores(image))  # type: ignore[misc]
    report = {
        "machine": {
            "cpu": cpu_name(),
            "cores": os.cpu_count(),
            "gpu": None,
            "note": "clients and server share this machine",
        },
        "model_alone": {"runs": RUNS, **alone},
        "http_api": {
            "clients": CLIENTS,
            "seconds": SECONDS,
            "rows": [load_test(t, w) for t, w in ((4, 1), (1, 1), (1, 4))],
        },
    }
    RESULT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
