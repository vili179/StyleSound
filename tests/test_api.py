import io
from uuid import uuid4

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
    [(b"not a photo", 415), (picture()[:60], 415), (b"x" * (10 * 1024 * 1024 + 1), 413)],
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
    songs = client.get("/api/songs", params={**MOOD, "genre": "Pop"}).json()
    assert songs[0]["tags"] == ["happy"]
    assert songs[0]["url"] == f"https://www.jamendo.com/track/{songs[0]['id']}"


@pytest.mark.parametrize("bad", [{"valence": 2}, {"valence": "nan"}, {"genre": "Polka"}])
def test_bad_song_requests_are_refused(client: TestClient, bad: dict[str, object]) -> None:
    assert client.get("/api/songs", params={**MOOD, **bad}).status_code == 422


def test_blind_test_does_not_leak_the_answer(client: TestClient) -> None:
    body = {"mood": MOOD, "genre": "Pop", "rater": str(uuid4())}
    response = client.post("/api/trials", json=body)
    assert response.status_code == 201
    trial = response.json()
    assert trial.keys() == {"id", "a", "b"}
    assert trial["a"][0].keys() == {"title", "artist", "license", "url"}

    vote = f"/api/trials/{trial['id']}/vote"
    assert client.post(vote, json={"choice": "a"}).json()["matched_side"] in ("a", "b")
    assert client.post(vote, json={"choice": "b"}).status_code == 409
    unknown = f"/api/trials/{uuid4()}/vote"
    assert client.post(unknown, json={"choice": "a"}).status_code == 404


def test_health_reports_a_missing_database(
    client: TestClient, client_without_database: TestClient
) -> None:
    assert client.get("/healthz").json() == {"songs": 12}
    assert client_without_database.get("/healthz").status_code == 503


def test_serves_the_page(client: TestClient) -> None:
    assert "StyleSound" in client.get("/").text
