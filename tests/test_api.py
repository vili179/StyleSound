import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

MOOD = {"valence": 0.9, "arousal": 0.3}


def picture(size: tuple[int, int] = (100, 200), kind: str = "PNG", **options: object) -> bytes:
    image = Image.new("RGB", size, (200, 30, 30))
    image.paste((20, 30, 120), (0, size[1] // 2, size[0], size[1]))
    buffer = io.BytesIO()
    image.save(buffer, kind, **options)
    return buffer.getvalue()


def test_describes_each_garment(client: TestClient) -> None:
    body = client.post("/api/outfits", files={"photo": picture()}).json()
    garments = {g["kind"]: g["palette"][0]["name"] for g in body["garments"]}
    assert garments == {"top": "red", "bottom": "blue"}
    assert [(a["kind"], a["color"]["name"]) for a in body["accessories"]] == [("shoes", "blue")]
    assert body["knit"] is True
    assert sum(s["share"] for s in body["palette"]) == pytest.approx(1, abs=0.01)
    assert body["mask"].startswith("data:image/png;base64,")


def test_sideways_phone_photos_are_turned_upright(client: TestClient) -> None:
    upright = Image.open(io.BytesIO(picture()))
    exif = Image.Exif()
    exif[0x0112] = 6  # Rotate 90 degrees clockwise to view.
    buffer = io.BytesIO()
    upright.rotate(90, expand=True).save(buffer, "PNG", exif=exif)
    body = client.post("/api/outfits", files={"photo": buffer.getvalue()}).json()
    assert body["garments"][0]["palette"][0]["name"] == "red"


@pytest.mark.parametrize(
    ("data", "status"),
    [(b"not a photo", 415), (picture()[:60], 415), (b"x" * (11 * 1024 * 1024), 413)],
    ids=["not an image", "cut short", "too large"],
)
def test_bad_uploads_are_refused(client: TestClient, data: bytes, status: int) -> None:
    assert client.post("/api/outfits", files={"photo": data}).status_code == status


def test_a_small_file_with_too_many_pixels_is_refused(client: TestClient) -> None:
    buffer = io.BytesIO()
    Image.new("1", (10_000, 6_000)).save(buffer, "PNG")
    assert len(buffer.getvalue()) < 100_000
    assert client.post("/api/outfits", files={"photo": buffer.getvalue()}).status_code == 413


def test_no_clothes_is_explained(client_without_database: TestClient) -> None:
    response = client_without_database.post("/api/outfits", files={"photo": picture()})
    assert response.status_code == 422
    assert "No clothes found" in response.json()["detail"]


def test_songs_link_to_their_source(client: TestClient) -> None:
    (hit,) = client.get("/api/songs", params=MOOD).json()
    assert hit["video"] == "hit"
    assert hit["url"] == "https://www.youtube.com/watch?v=hit"
    assert hit["comparison"] == "same mood as your outfit"

    first, *_ = client.get("/api/songs", params={**MOOD, "genre": "Pop", "known": False}).json()
    assert first["video"] is None
    assert first["url"] == f"https://www.jamendo.com/track/{first['id'].removeprefix('jamendo:')}"


@pytest.mark.parametrize(
    "bad",
    [
        {"valence": 2},
        {"valence": "nan"},
        {"genre": "Polka"},
        {"vibe": "Meh"},
        {"never": ["x"] * 41},
    ],
)
def test_bad_song_requests_are_refused(client: TestClient, bad: dict[str, object]) -> None:
    assert client.get("/api/songs", params={**MOOD, **bad}).status_code == 422


def test_health_reports_a_missing_database(
    client: TestClient, client_without_database: TestClient
) -> None:
    assert client.get("/healthz").json() == {"songs": 13}
    assert client_without_database.get("/healthz").status_code == 503


def test_serves_the_page(client: TestClient) -> None:
    assert "StyleSound" in client.get("/").text


def test_a_body_of_unknown_length_is_refused(client: TestClient) -> None:
    response = client.post("/api/outfits", content=iter([b"part", b"part"]))
    assert response.status_code == 411


def test_uploads_never_touch_the_disk(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(self: object) -> None:
        raise AssertionError("the upload was written to a temporary file")

    monkeypatch.setattr("tempfile.SpooledTemporaryFile.rollover", refuse)
    noise = np.random.default_rng(0).integers(0, 256, (1200, 1200, 3), dtype=np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(noise).save(buffer, "PNG")
    assert len(buffer.getvalue()) > 4_000_000
    assert client.post("/api/outfits", files={"photo": buffer.getvalue()}).status_code == 200


def test_a_large_jpeg_gives_the_same_colors_as_a_small_one(client: TestClient) -> None:
    names = []
    for size in ((400, 600), (3000, 4500)):
        photo = picture(size, "JPEG", quality=90)
        body = client.post("/api/outfits", files={"photo": photo}).json()
        names.append([g["palette"][0]["name"] for g in body["garments"]])
    assert names == [["red", "blue"]] * 2
