"""Fix the songs and clips of the blind test. Run once per edition, before its first vote.

uv run python scripts/build_study.py <folder with the MTG-Jamendo audio tar files>

Needs ffmpeg, DATABASE_URL with the songs loaded, and the trained model.
"""

import hashlib
import json
import os
import random
import subprocess
import sys
import tarfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
import psycopg
from load_songs import read, read_tags
from PIL import Image

from stylesound import songs
from stylesound.light import neutralize
from stylesound.outfit import analyze, shrink
from stylesound.songs import Song
from stylesound.study import Clip, Pair
from stylesound.vision import OnnxGarmentFinder

SEED = 1
# Starts every pair id. Votes are counted by pair id, so a new edition starts from zero.
EDITION = 3
PAIRS_PER_OUTFIT = 3
CLIP_SECONDS = 15
# With only a handful of songs to choose from, even the closest one is a poor match.
MIN_SONGS = 40
PACKAGE = Path("src/stylesound")
STUDY = PACKAGE / "static/study"
# "nd" licenses forbid excerpts.
LICENSES = {"by", "by-sa", "by-nc", "by-nc-sa"}
# The test is for people around twenty who post their outfits, so it plays what they listen to.
WANTED = {
    *("pop", "poprock", "electropop", "synthpop", "indie", "alternative", "disco", "funk"),
    *("hiphop", "rap", "triphop", "rnb", "soul", "electronic", "electronica", "edm", "dance"),
    *("house", "deephouse", "club", "chillout", "lounge", "downtempo"),
}
UNWANTED = {
    *("classical", "orchestral", "symphonic", "medieval", "choir", "contemporary", "soundtrack"),
    *("folk", "popfolk", "country", "celtic", "chanson", "world", "worldfusion", "ethno"),
    *("oriental", "tribal", "newage", "ambient", "atmospheric", "darkambient", "darkwave"),
    *("gothic", "jazz", "swing", "blues", "classicrock", "rocknroll", "progressive"),
    *("easylistening", "instrumentalpop", "improvisation", "minimal", "techno", "trance"),
}
SINCE = "2010"
NOISY = {
    *("metal", "heavymetal", "hard", "hardrock", "punkrock", "grunge"),
    *("industrial", "dubstep", "drumnbass", "experimental"),
}


def available(folder: Path) -> dict[str, tuple[Path, str]]:
    """Map each track id to the archive and member that hold its audio."""
    found = {}
    for path in sorted(folder.glob("*.tar")):
        with tarfile.open(path) as archive:
            for name in archive.getnames():
                if name.endswith(".low.mp3"):
                    found["jamendo:" + Path(name).name.removesuffix(".low.mp3")] = (path, name)
    return found


@contextmanager
def excerpt(source: tuple[Path, str]) -> Iterator[list[str]]:
    """Unpack a song and give the ffmpeg input for its clip.

    Every clip starts a third of the way in, the same rule for every song.
    """
    archive_path, name = source
    with tarfile.open(archive_path) as archive, TemporaryDirectory() as folder:
        member = archive.extractfile(name)
        assert member is not None
        audio = Path(folder) / "song.mp3"
        audio.write_bytes(member.read())
        probe = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0"]
        length = float(subprocess.check_output([*probe, str(audio)]))
        yield ["-ss", str(length / 3), "-t", str(CLIP_SECONDS), "-i", str(audio)]


def harshness(source: tuple[Path, str]) -> float:
    """Return the share of the clip's energy above 2 kHz, where distortion and cymbals sit."""
    rate = 22050
    with excerpt(source) as clip:
        decode = ["ffmpeg", "-v", "error", *clip, "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"]
        sound = np.frombuffer(subprocess.check_output(decode), np.float32)
    power = np.abs(np.fft.rfft(sound)) ** 2
    high = np.fft.rfftfreq(len(sound), 1 / rate) > 2000
    return float(power[high].sum() / power.sum())


def choose(audio: dict[str, tuple[Path, str]], pool: list[str]) -> list[str]:
    """Keep recent songs in genres young people listen to, without the noisy ones.

    Noisy means tagged with a noisy genre, or in the harshest third of what is left.
    """
    tags = read_tags("data/autotagging_genre.tsv")
    lines = read("data/raw.meta.tsv").splitlines()[1:]
    released = {row[0]: row[6] for row in (line.split("\t") for line in lines)}

    def fits(id_: str) -> bool:
        key = f"track_{int(id_.removeprefix('jamendo:')):07}"
        genres = set(tags[key])
        wanted = genres & WANTED and not genres & (UNWANTED | NOISY)
        return bool(wanted) and released[key] >= SINCE

    kept = sorted(filter(fits, pool))
    with ThreadPoolExecutor() as threads:
        measured = dict(
            zip(kept, threads.map(lambda id_: harshness(audio[id_]), kept), strict=True)
        )
    return sorted(kept, key=measured.__getitem__)[: len(kept) * 2 // 3]


def cut(source: tuple[Path, str], target: Path) -> None:
    fades = f"afade=t=in:d=0.3,afade=t=out:st={CLIP_SECONDS - 0.7}:d=0.7"
    # Louder clips tend to be preferred, so all are brought to the same loudness.
    filters = f"loudnorm=I=-16:TP=-1.5,{fades}"
    form = ["-map_metadata", "-1", "-vn", "-ac", "1", "-ar", "44100", "-b:a", "64k"]
    write = [*form, "-movflags", "+faststart", str(target)]
    with excerpt(source) as clip:
        subprocess.run(["ffmpeg", "-v", "error", "-y", *clip, "-af", filters, *write], check=True)


def random_song(
    connection: psycopg.Connection[Any], genre: str, excluded: set[str], artist: str, seed: int
) -> str:
    """Pick any song of the genre, choosing the artist first as the matcher does."""
    rows = connection.execute(
        "SELECT t.artist, t.id FROM tracks t JOIN track_genres g ON g.track_id = t.id"
        " WHERE g.genre = %s AND NOT t.id = ANY(%s) AND t.artist <> %s ORDER BY t.artist, t.id",
        (genre, list(excluded), artist),
    ).fetchall()
    rng = random.Random(seed)
    chosen = rng.choice(sorted({row[0] for row in rows}))
    return str(rng.choice([row[1] for row in rows if row[0] == chosen]))


def main() -> None:
    audio = available(Path(sys.argv[1]))
    finder = OnnxGarmentFinder(Path("models/garments.onnx"))
    clips = STUDY / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    for old in clips.iterdir():
        old.unlink()
    rng = random.Random(SEED)
    pairs: list[Pair] = []
    cuts: list[tuple[str, Path]] = []

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        catalog = connection.execute("SELECT id, license FROM tracks").fetchall()
        pool = choose(audio, [id_ for id_, name in catalog if id_ in audio and name in LICENSES])
        excluded = {id_ for id_, _ in catalog} - set(pool)
        counts = connection.execute(
            "SELECT genre, count(*) FROM track_genres WHERE NOT track_id = ANY(%s) GROUP BY genre",
            (list(excluded),),
        ).fetchall()
        genres = sorted(genre for genre, count in counts if count >= MIN_SONGS)
        print(f"{len(pool)} songs to choose from, in {', '.join(genres)}")

        def clip(song: Song) -> Clip:
            assert song.license is not None
            # The name must not hint at which of the two songs was matched.
            file = hashlib.sha256(f"{SEED}:{song.id}".encode()).hexdigest()[:12] + ".m4a"
            cuts.append((song.id, clips / file))
            return Clip(
                file=file, song=song.id, title=song.title, artist=song.artist, license=song.license
            )

        for photo in sorted((STUDY / "photos").glob("*.jpg")):
            image = shrink(Image.open(photo))
            clothes = finder.find(image)
            mask = clothes.labels > 0
            mood = analyze(neutralize(image, mask), mask, clothes.sure).mood
            for number, genre in enumerate(rng.sample(genres, PAIRS_PER_OUTFIT)):
                seed = rng.randrange(2**31)
                (matched,) = songs.match(connection, mood, genre, False, 1, seed, list(excluded))
                excluded.add(matched.id)
                other = random_song(connection, genre, excluded, matched.artist, seed)
                excluded.add(other)
                (control,) = songs.fetch(connection, [other])
                pairs.append(
                    Pair(
                        id=f"{EDITION}-{photo.stem}-{number + 1}",
                        outfit=photo.stem,
                        genre=genre,
                        matched=clip(matched),
                        random=clip(control),
                    )
                )
    for id_, target in cuts:
        cut(audio[id_], target)
    text = json.dumps([pair.model_dump() for pair in pairs], indent=2, ensure_ascii=False)
    (PACKAGE / "study.json").write_text(text + "\n", encoding="utf-8")
    print(f"Wrote {len(pairs)} pairs and {len(cuts)} clips")


if __name__ == "__main__":
    main()
