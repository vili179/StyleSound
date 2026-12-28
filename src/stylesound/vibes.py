"""Occasions a person can pick, because people also choose a song for its title or the day."""

# Well-known songs list their vibes in known_songs.json. For independent songs only the title is
# known, so these whole words decide.
VIBES: dict[str, str] = {
    "Cold day": "cold|winter|snow|snowfall|snowflakes?|ice|frost|frozen|december|january",
    "Cozy": "cozy|home|warm|warmth|blanket|coffee|tea|fireplace|sunday",
    "Rainy day": "rain|raindrops?|rainy|raining|storm|clouds?",
    "Sunny day": "sun|sunny|sunshine|sunlight|summer|beach|spring",
    "Night out": "night|nights|tonight|midnight|party|club|dance|dancing",
    "Date": "love|lovers?|kiss|kisses|romance|valentine|together",
    "On the road": "road|roads|drive|driving|highway|car|train|travel|trip",
}


def title_patterns() -> list[str]:
    """Return one PostgreSQL regular expression for each vibe, in the order of `VIBES`."""
    return [rf"\y({words})\y" for words in VIBES.values()]
