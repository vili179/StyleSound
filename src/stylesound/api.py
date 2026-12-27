"""HTTP API and web page."""

import base64
import io
import os
import threading
import warnings
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Query, Request, UploadFile
from fastapi.staticfiles import StaticFiles
from numpy.typing import NDArray
from PIL import Image, ImageOps, UnidentifiedImageError
from psycopg import Connection, OperationalError
from psycopg_pool import ConnectionPool, PoolTimeout
from pydantic import BaseModel, Field

from . import songs
from .color import ColorName, lab_to_hex, name_color
from .genres import GENRES
from .mood import Mood, describe
from .outfit import NoClothesFoundError, analyze, garment_palettes, shrink
from .palette import Swatch
from .vision import Garment, GarmentFinder, OnnxGarmentFinder

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000
# A decoded 50-megapixel photo takes about 150 MB, so only a few may be open at once.
_DECODE_SLOTS = threading.BoundedSemaphore(2)

Unit = Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]


class MoodBody(BaseModel):
    valence: Unit
    arousal: Unit

    def to_mood(self) -> Mood:
        return Mood(self.valence, self.arousal)


class SwatchBody(BaseModel):
    hex: str
    name: ColorName
    share: float

    @classmethod
    def of(cls, swatch: Swatch) -> "SwatchBody":
        return cls(
            hex=lab_to_hex(swatch.lab), name=name_color(swatch.lab), share=round(swatch.weight, 3)
        )


class GarmentBody(BaseModel):
    kind: Garment
    palette: list[SwatchBody]


class OutfitBody(BaseModel):
    palette: list[SwatchBody]
    garments: list[GarmentBody]
    mood: MoodBody
    words: list[str]
    mask: str = Field(description="PNG data URL, opaque where the clothes are")


class SongBody(BaseModel):
    id: int
    title: str
    artist: str
    license: str
    tags: list[str]
    genres: list[str]
    url: str

    @classmethod
    def of(cls, song: songs.Song) -> "SongBody":
        return cls(**vars(song), url=f"https://www.jamendo.com/track/{song.id}")


class TrialRequest(BaseModel):
    mood: MoodBody
    genre: str | None = None
    rater: UUID


class BlindSong(BaseModel):
    """A song without its tags, which would give away the matched side."""

    title: str
    artist: str
    license: str
    url: str


class TrialBody(BaseModel):
    id: UUID
    a: list[BlindSong]
    b: list[BlindSong]


class VoteRequest(BaseModel):
    choice: songs.Choice


class VoteBody(BaseModel):
    matched_side: songs.Side


def _check_genre(genre: str | None) -> None:
    if genre is not None and genre not in GENRES:
        raise HTTPException(422, f"Unknown genre. Choose one of: {', '.join(GENRES)}")


def _open_photo(data: bytes) -> Image.Image:
    try:
        with warnings.catch_warnings():
            # Pillow only warns about mid-sized decompression bombs; the check below refuses them.
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"])
        if image.width * image.height > MAX_PIXELS:
            raise HTTPException(413, "The photo has more than 50 megapixels.")
        # Phones store portrait photos sideways with a rotation flag.
        return shrink(ImageOps.exif_transpose(image))
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as error:
        raise HTTPException(415, "The file is not a readable JPEG, PNG or WebP photo.") from error


def _mask_png(mask: NDArray[np.bool_]) -> str:
    alpha = Image.fromarray(mask.astype(np.uint8) * 255)
    image = Image.new("LA", alpha.size)
    image.putalpha(alpha)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def _connection(request: Request) -> Iterator[Connection[Any]]:
    pool: ConnectionPool = request.app.state.pool
    try:
        with pool.connection(timeout=5) as connection:
            yield connection
    except (PoolTimeout, OperationalError) as error:
        raise HTTPException(503, "The song database is not available.") from error


Database = Annotated[Connection[Any], Depends(_connection)]


def create_app(database_url: str, finder: GarmentFinder) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Opened without waiting: colours still work while the database is down.
        with ConnectionPool(
            database_url, min_size=1, max_size=8, check=ConnectionPool.check_connection
        ) as pool:
            app.state.pool = pool
            yield

    app = FastAPI(title="StyleSound", lifespan=lifespan)

    @app.get("/healthz")
    def health(database: Database) -> dict[str, int]:
        row = database.execute("SELECT count(*) FROM tracks").fetchone()
        assert row is not None
        if row[0] == 0:
            raise HTTPException(503, "No songs are loaded.")
        return {"songs": row[0]}

    @app.get("/api/genres")
    def genres() -> list[str]:
        return list(GENRES)

    # Plain functions, not coroutines: FastAPI runs them in threads, so a slow photo or
    # query does not hold up other requests.
    @app.post("/api/outfits")
    def outfits(photo: UploadFile) -> OutfitBody:
        """Find the clothes in a photo. The photo is processed in memory and never stored."""
        data = photo.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "The photo is larger than 10 MB.")
        with _DECODE_SLOTS:
            image = _open_photo(data)
        labels = finder.find(image)
        mask = labels > 0
        try:
            outfit = analyze(image, mask)
        except NoClothesFoundError as error:
            raise HTTPException(
                422, "No clothes found. Try a photo that shows more of them."
            ) from error
        return OutfitBody(
            palette=[SwatchBody.of(s) for s in outfit.palette],
            garments=[
                GarmentBody(kind=kind, palette=[SwatchBody.of(s) for s in palette])
                for kind, palette in garment_palettes(image, labels).items()
            ],
            mood=MoodBody(valence=outfit.mood.valence, arousal=outfit.mood.arousal),
            words=describe(outfit.mood),
            mask=_mask_png(mask),
        )

    @app.get("/api/songs")
    def list_songs(
        database: Database,
        valence: Annotated[float, Query(ge=-1, le=1, allow_inf_nan=False)],
        arousal: Annotated[float, Query(ge=-1, le=1, allow_inf_nan=False)],
        genre: str | None = None,
        seed: Annotated[int, Query(ge=0, lt=2**31)] = 0,
    ) -> list[SongBody]:
        _check_genre(genre)
        return [
            SongBody.of(s) for s in songs.match(database, Mood(valence, arousal), genre, seed=seed)
        ]

    @app.post("/api/trials", status_code=201)
    def start_trial(body: TrialRequest, database: Database) -> TrialBody:
        """Start a blind comparison. The response does not say which side was matched."""
        _check_genre(body.genre)
        trial = songs.start_trial(database, body.mood.to_mood(), body.genre, body.rater)

        def blind(side: list[songs.Song]) -> list[BlindSong]:
            return [BlindSong(**SongBody.of(song).model_dump()) for song in side]

        return TrialBody(id=trial.id, a=blind(trial.a), b=blind(trial.b))

    @app.post("/api/trials/{trial}/vote")
    def vote(trial: UUID, body: VoteRequest, database: Database) -> VoteBody:
        try:
            return VoteBody(matched_side=songs.vote(database, trial, body.choice))
        except songs.TrialNotFoundError as error:
            raise HTTPException(404, "No such comparison.") from error
        except songs.AlreadyVotedError as error:
            raise HTTPException(409, "This comparison already has a vote.") from error

    static = Path(__file__).parent / "static"
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
    return app


def from_environment() -> FastAPI:
    """Entry point for uvicorn --factory."""
    model = Path(os.environ.get("MODEL_PATH", "models/garments.onnx"))
    threads = int(os.environ.get("MODEL_THREADS", "2"))
    return create_app(os.environ["DATABASE_URL"], OnnxGarmentFinder(model, threads))
