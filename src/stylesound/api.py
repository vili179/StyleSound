"""HTTP API and web page."""

import base64
import io
import mimetypes
import os
import threading
import warnings
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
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
from starlette.datastructures import Headers
from starlette.formparsers import MultiPartParser
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from . import songs, study
from .color import lab_to_hex, shown_name
from .genres import GENRES
from .light import neutralize
from .mood import Mood, compare, describe
from .outfit import MAX_SIDE, NoClothesFoundError, analyze, garment_palettes, shrink
from .palette import Swatch, extract_palette
from .vibes import VIBES
from .vision import (
    Accessory,
    ExtrasFinder,
    Garment,
    GarmentFinder,
    OnnxExtrasFinder,
    OnnxGarmentFinder,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000
# A decoded 50-megapixel photo takes about 150 MB, so only a few may be open at once.
_DECODE_SLOTS = threading.BoundedSemaphore(2)

# Starlette moves uploads above 1 MB to a temporary file. Photos must stay in memory, as the
# page promises; the body limit below keeps that affordable.
MultiPartParser.spool_max_size = MAX_UPLOAD_BYTES + 1
_MULTIPART_OVERHEAD = 4096


class LimitBody:
    """Refuse large bodies before reading them. The form parser would read them to the end."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in ("POST", "PUT"):
            length = Headers(scope=scope).get("content-length", "")
            problem = None
            if not length.isdecimal():
                problem = JSONResponse({"detail": "Content-Length is required."}, 411)
            elif int(length) > MAX_UPLOAD_BYTES + _MULTIPART_OVERHEAD:
                problem = JSONResponse({"detail": "The photo is larger than 10 MB."}, 413)
            if problem:
                await problem(scope, receive, send)
                return
        await self._app(scope, receive, send)


# Lab lightness. Through clear lenses the "color of the glasses" is the color of the face.
_CLEAR_LENSES = 45

# A list of artists the person wants more or none of.
Names = Annotated[list[Annotated[str, Field(max_length=100)]], Query(max_length=40)]
Unit = Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]


class MoodBody(BaseModel):
    valence: Unit
    arousal: Unit

    def to_mood(self) -> Mood:
        return Mood(self.valence, self.arousal)


class SwatchBody(BaseModel):
    hex: str
    name: str
    share: float

    @classmethod
    def of(cls, swatch: Swatch) -> "SwatchBody":
        return cls(
            hex=lab_to_hex(swatch.lab), name=shown_name(swatch.lab), share=round(swatch.weight, 3)
        )


class GarmentBody(BaseModel):
    kind: Garment
    palette: list[SwatchBody]


class AccessoryBody(BaseModel):
    kind: Accessory
    color: SwatchBody


class OutfitBody(BaseModel):
    palette: list[SwatchBody]
    garments: list[GarmentBody]
    accessories: list[AccessoryBody] = Field(description="Shown only; the mood ignores them")
    knit: bool = Field(description="A sweater or cardigan is worn")
    mood: MoodBody
    words: list[str]
    mask: str = Field(description="PNG data URL, opaque where the clothes are")


class SongBody(BaseModel):
    id: str
    title: str
    artist: str
    year: int | None
    tags: list[str]
    genres: list[str]
    license: str | None = Field(description="Creative Commons license of an independent song")
    comparison: str = Field(description="How the song's mood sits next to the outfit's")
    vibe: str | None = Field(description="The requested vibe, when the song has it")
    artists: list[str]
    liked: list[str] = Field(description="Credited artists the person asked for more of")
    start: int | None = Field(description="Second of the video to start at")
    video: str | None = Field(description="YouTube video id, for the official embedded player")
    url: str

    @classmethod
    def of(cls, song: songs.Song, outfit: Mood, vibe: str | None, more: list[str]) -> "SongBody":
        source, key = song.id.split(":", 1)
        video = key if source == "youtube" else None
        return cls(
            **{name: getattr(song, name) for name in cls.model_fields if hasattr(song, name)},
            comparison=compare(song.mood, outfit),
            liked=[name for name in song.artists if name in more],
            vibe=vibe if vibe in song.vibes else None,
            video=video,
            url=f"https://www.youtube.com/watch?v={key}"
            if video
            else f"https://www.jamendo.com/track/{key}",
        )


class GenresBody(BaseModel):
    known: list[str]
    independent: list[str]
    vibes: list[str]


class BallotRequest(BaseModel):
    voter: UUID


class RoundBody(BaseModel):
    """One comparison. It does not say which song was matched, and neither do file names."""

    place: int
    photo: str
    a: str
    b: str
    answered: bool


class ChoiceRequest(BaseModel):
    choice: study.Side


class TurnoutBody(BaseModel):
    voters: int
    votes: int
    result_from: datetime


class CreditBody(BaseModel):
    title: str
    artist: str
    license: str
    url: str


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
        # Lets the JPEG decoder skip detail that shrink() would throw away. No effect on PNG.
        image.draft("RGB", (2 * MAX_SIDE, 2 * MAX_SIDE))
        # Phones store portrait photos sideways with a rotation flag.
        return shrink(ImageOps.exif_transpose(image))
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as error:
        raise HTTPException(
            415, "That file can't be opened as a JPEG, PNG or WebP photo. Try a screenshot of it."
        ) from error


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


def create_app(database_url: str, finder: GarmentFinder, extras: ExtrasFinder) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Opened without waiting: colors still work while the database is down.
        with ConnectionPool(
            database_url, min_size=1, max_size=8, check=ConnectionPool.check_connection
        ) as pool:
            app.state.pool = pool
            yield

    pairs = study.load_pairs()
    app = FastAPI(title="StyleSound", lifespan=lifespan)
    app.add_middleware(LimitBody)

    @app.get("/healthz")
    def health(database: Database) -> dict[str, int]:
        row = database.execute("SELECT count(*) FROM tracks").fetchone()
        assert row is not None
        if row[0] == 0:
            raise HTTPException(503, "No songs are loaded.")
        return {"songs": row[0]}

    @app.get("/api/genres")
    def genres(database: Database) -> GenresBody:
        return GenresBody(
            known=songs.genres(database, known=True),
            independent=songs.genres(database, known=False),
            vibes=list(VIBES),
        )

    @app.get("/api/artists")
    def artists(database: Database) -> list[str]:
        return songs.artists(database)

    # Plain functions, not coroutines: FastAPI runs them in threads, so a slow photo or
    # query does not hold up other requests.
    @app.post("/api/outfits")
    def outfits(photo: UploadFile) -> OutfitBody:
        """Find the clothes in a photo. The photo is processed in memory and never stored."""
        with _DECODE_SLOTS:
            image = _open_photo(photo.file.read())
        clothes = finder.find(image)
        mask = clothes.labels > 0
        more = extras.find(image)
        image = neutralize(image, mask)
        try:
            outfit = analyze(image, mask, clothes.sure)
        except NoClothesFoundError as error:
            raise HTTPException(
                422, "No clothes found. Try a photo that shows more of them."
            ) from error
        pixels = np.asarray(image)
        return OutfitBody(
            palette=[SwatchBody.of(s) for s in outfit.palette],
            garments=[
                GarmentBody(kind=kind, palette=[SwatchBody.of(s) for s in palette])
                for kind, palette in garment_palettes(image, clothes).items()
            ],
            accessories=[
                AccessoryBody(kind=kind, color=SwatchBody.of(color))
                for kind, where in more.accessories.items()
                for color in extract_palette(pixels, where)[:1]
                if not (kind == "glasses" and color.lab[0] > _CLEAR_LENSES)
            ],
            knit=more.knit,
            mood=MoodBody(valence=outfit.mood.valence, arousal=outfit.mood.arousal),
            words=describe(outfit.mood),
            mask=_mask_png(mask),
        )

    @app.get("/api/songs")
    def list_songs(
        database: Database,
        valence: Annotated[float, Query(ge=-1, le=1, allow_inf_nan=False)],
        arousal: Annotated[float, Query(ge=-1, le=1, allow_inf_nan=False)],
        known: bool = True,
        genre: str | None = None,
        vibe: str | None = None,
        more: Names = [],  # noqa: B006
        never: Names = [],  # noqa: B006
        seed: Annotated[int, Query(ge=0, lt=2**31)] = 0,
    ) -> list[SongBody]:
        _check_genre(genre)
        if vibe is not None and vibe not in VIBES:
            raise HTTPException(422, f"Unknown vibe. Choose one of: {', '.join(VIBES)}")
        mood = Mood(valence, arousal)
        return [
            SongBody.of(song, mood, vibe, more)
            for song in songs.match(
                database, mood, genre, known, seed=seed, vibe=vibe, more=more, never=never
            )
        ]

    @app.post("/api/study")
    def open_ballot(body: BallotRequest, database: Database) -> list[RoundBody]:
        """Start the blind test, or continue it when this voter has been here before."""
        return [
            RoundBody(
                place=r.place,
                photo=f"photos/{r.outfit}.jpg",
                a=f"clips/{r.a.file}",
                b=f"clips/{r.b.file}",
                answered=r.answered,
            )
            for r in study.open_ballot(database, body.voter, pairs)
        ]

    @app.put("/api/study/{voter}/{place}", status_code=204)
    def vote(voter: UUID, place: int, body: ChoiceRequest, database: Database) -> None:
        try:
            study.vote(database, voter, place, body.choice)
        except study.UnknownRoundError as error:
            raise HTTPException(404, "No such comparison.") from error

    @app.get("/api/study/results")
    def study_results(database: Database) -> TurnoutBody | study.Results | None:
        """Show only the number of votes until voting closes, then the full result."""
        if datetime.now(UTC) >= study.CLOSES:
            return study.saved_result() or study.results(database, pairs)
        voters, votes = study.turnout(database, pairs)
        return TurnoutBody(voters=voters, votes=votes, result_from=study.CLOSES)

    @app.get("/api/study/credits")
    def credits() -> list[CreditBody]:
        """List every song in the blind test, sorted so the order gives nothing away."""
        clips = [clip for pair in pairs.values() for clip in (pair.matched, pair.random)]
        return [
            CreditBody(
                title=clip.title,
                artist=clip.artist,
                license=clip.license,
                url=f"https://www.jamendo.com/track/{clip.song.removeprefix('jamendo:')}",
            )
            for clip in sorted(clips, key=lambda clip: (clip.artist, clip.title))
        ]

    # The slim container image has no type for .m4a, and iPhones refuse audio without one.
    mimetypes.add_type("audio/mp4", ".m4a")
    static = Path(__file__).parent / "static"
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
    return app


def from_environment() -> FastAPI:
    """Entry point for uvicorn --factory."""
    models = Path(os.environ.get("MODEL_DIR", "models"))
    threads = int(os.environ.get("MODEL_THREADS", "1"))
    return create_app(
        os.environ["DATABASE_URL"],
        OnnxGarmentFinder(models / "garments.onnx", threads),
        OnnxExtrasFinder(models / "extras.onnx", threads),
    )
