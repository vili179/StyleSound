"""Genre families offered to the user, and the dataset tags each one covers."""

GENRES: dict[str, frozenset[str]] = {
    "Pop": frozenset({"pop", "electropop", "synthpop", "instrumentalpop", "popfolk", "britpop"}),
    # No dataset tags: only the well-known songs use the next five.
    "K-pop": frozenset(),
    "Mandopop": frozenset(),
    "Cantopop": frozenset(),
    "J-pop": frozenset(),
    "Instrumental": frozenset(),
    "Rock": frozenset(
        {"rock", "poprock", "alternative", "indie", "punkrock", "postrock", "hardrock", "grunge"}
        | {"instrumentalrock", "classicrock"}
    ),
    "Hip-hop": frozenset({"hiphop", "rap", "triphop"}),
    "R&B and soul": frozenset({"rnb", "soul", "funk"}),
    "Electronic": frozenset(
        {"electronic", "house", "techno", "trance", "dance", "deephouse", "drumnbass", "dubstep"}
        | {"club", "edm", "electronica"}
    ),
    "Jazz": frozenset({"jazz", "acidjazz", "jazzfusion", "swing"}),
    "Classical": frozenset({"classical", "orchestral", "symphonic"}),
    "Folk": frozenset({"folk", "singersongwriter", "country", "bluegrass", "celtic"}),
    "Ambient": frozenset({"ambient", "chillout", "lounge", "downtempo", "newage"}),
    "Metal": frozenset({"metal", "heavymetal", "industrial"}),
    "Latin": frozenset({"latin", "salsa", "tango", "bossanova"}),
    "Reggae": frozenset({"reggae", "dub", "ska"}),
}


def families(tags: list[str]) -> list[str]:
    return [name for name, members in GENRES.items() if members.intersection(tags)]
