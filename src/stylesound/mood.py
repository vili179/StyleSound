"""Colours and music tags on one valence/arousal plane, so they can be compared."""

import math
from collections.abc import Iterable, Sequence
from typing import NamedTuple

import numpy as np

from .color import FloatArray
from .palette import Swatch


class Mood(NamedTuple):
    valence: float
    """Unpleasant (-1) to pleasant (1)."""
    arousal: float
    """Calm (-1) to energetic (1)."""


# Chroma of a vivid sRGB red or yellow; anything above counts as fully saturated.
_FULL_CHROMA = 100.0


def color_mood(lab: FloatArray) -> Mood:
    """Map a colour to a mood with the weights of Valdez and Mehrabian (1994).

    "Effects of color on emotions", J. Exp. Psychol. General 123(4):
      pleasure =  0.69 brightness + 0.22 saturation
      arousal  = -0.31 brightness + 0.60 saturation

    The weights come from the paper. Using CIELAB lightness and chroma as inputs, and
    rescaling each result from its possible range to -1..1, are choices made here.
    """
    brightness = float(np.clip(lab[0] / 100, 0, 1))
    saturation = min(1.0, float(np.hypot(lab[1], lab[2])) / _FULL_CHROMA)
    pleasure = 0.69 * brightness + 0.22 * saturation
    arousal = -0.31 * brightness + 0.60 * saturation
    return Mood(pleasure / 0.91 * 2 - 1, (arousal + 0.31) / 0.91 * 2 - 1)


# Mean and standard deviation of the raw outfit mood over the 200 development photos in
# docs/evaluation.md. Real clothes are mostly dark and muted, so raw moods crowd into one
# corner of the plane and nearly every outfit would get the same slow, sad songs.
_TYPICAL_OUTFIT = Mood(-0.307, -0.392)
_OUTFIT_SPREAD = Mood(0.387, 0.246)


def raw_outfit_mood(palette: Sequence[Swatch]) -> Mood:
    """Average the colours, each counted by how much of the clothing it covers."""
    total = sum(s.weight for s in palette)
    moods = [(color_mood(s.lab), s.weight / total) for s in palette]
    return Mood(sum(m.valence * w for m, w in moods), sum(m.arousal * w for m, w in moods))


def outfit_mood(palette: Sequence[Swatch]) -> Mood:
    """Place an outfit relative to other outfits: two standard deviations reach the edge."""
    raw = raw_outfit_mood(palette)
    valence, arousal = (
        max(-1.0, min(1.0, (value - mean) / (2 * spread)))
        for value, mean, spread in zip(raw, _TYPICAL_OUTFIT, _OUTFIT_SPREAD, strict=True)
    )
    return Mood(valence, arousal)


# Where each music tag sits on the plane. Placed by hand after Russell's circumplex
# model of affect; no listener has rated these positions. Tags that name a use rather
# than a feeling ("film", "advertising") are left out.
TAG_MOODS: dict[str, Mood] = {
    "happy": Mood(0.9, 0.3),
    "fun": Mood(0.8, 0.5),
    "party": Mood(0.6, 0.8),
    "upbeat": Mood(0.6, 0.65),
    "energetic": Mood(0.35, 0.85),
    "powerful": Mood(0.05, 0.8),
    "action": Mood(-0.1, 0.9),
    "epic": Mood(0.1, 0.6),
    "heavy": Mood(-0.45, 0.65),
    "dramatic": Mood(-0.35, 0.45),
    "dark": Mood(-0.75, 0.05),
    "sad": Mood(-0.8, -0.4),
    "melancholic": Mood(-0.6, -0.5),
    "deep": Mood(-0.3, -0.35),
    "meditative": Mood(0.1, -0.85),
    "calm": Mood(0.35, -0.85),
    "soft": Mood(0.3, -0.6),
    "relaxing": Mood(0.55, -0.7),
    "dream": Mood(0.2, -0.4),
    "romantic": Mood(0.5, -0.2),
    "hopeful": Mood(0.6, -0.05),
    "positive": Mood(0.75, 0.1),
    "uplifting": Mood(0.75, 0.35),
}


class TagMood(NamedTuple):
    mood: Mood
    spread: float
    """Root mean square distance of the tags from their centre."""


def tags_mood(tags: Iterable[str]) -> TagMood | None:
    """Return the centre and spread of the known tags, or None when no tag has a position.

    The spread matters: a song tagged both "sad" and "happy" has the same centre as a
    neutral song, but suits a neutral outfit far less.
    """
    known = [TAG_MOODS[t] for t in tags if t in TAG_MOODS]
    if not known:
        return None
    center = Mood(
        sum(m.valence for m in known) / len(known), sum(m.arousal for m in known) / len(known)
    )
    return TagMood(center, math.sqrt(sum(math.dist(m, center) ** 2 for m in known) / len(known)))


def describe(mood: Mood, count: int = 2) -> list[str]:
    """Return the closest tag words, for telling a person what the mood is."""
    return sorted(TAG_MOODS, key=lambda tag: math.dist(TAG_MOODS[tag], mood))[:count]


# On this plane, neighbouring tags such as "sad" and "melancholic" are about 0.2 apart.
_SAME = 0.3


def compare(song: Mood, outfit: Mood) -> str:
    """Say in a few words how a song sits next to the outfit it was picked for."""
    valence, arousal = song.valence - outfit.valence, song.arousal - outfit.arousal
    if math.hypot(valence, arousal) < _SAME:
        return "same mood as your outfit"
    if abs(valence) >= abs(arousal):
        word = "brighter" if valence > 0 else "darker"
    else:
        word = "livelier" if arousal > 0 else "calmer"
    return f"a bit {word} than your outfit"
