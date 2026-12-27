CREATE TABLE IF NOT EXISTS tracks (
    id       integer PRIMARY KEY,
    title    text NOT NULL,
    artist   text NOT NULL,
    license  text NOT NULL,
    tags     text[] NOT NULL,
    valence  double precision NOT NULL CHECK (valence BETWEEN -1 AND 1),
    arousal  double precision NOT NULL CHECK (arousal BETWEEN -1 AND 1),
    -- How far apart the song's own tags are; see tags_mood in mood.py.
    spread   double precision NOT NULL CHECK (spread >= 0)
);

CREATE TABLE IF NOT EXISTS track_genres (
    track_id integer NOT NULL REFERENCES tracks (id) ON DELETE CASCADE,
    genre    text NOT NULL,
    PRIMARY KEY (genre, track_id)
);
-- Deleting a track looks its genres up by track, which the primary key cannot serve.
CREATE INDEX IF NOT EXISTS track_genres_track ON track_genres (track_id);

-- One blind comparison: songs matched to an outfit against random songs of the same genre.
CREATE TABLE IF NOT EXISTS trials (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at    timestamptz NOT NULL DEFAULT now(),
    rater         uuid NOT NULL,
    genre         text,
    valence       double precision NOT NULL,
    arousal       double precision NOT NULL,
    matched       integer[] NOT NULL,
    random        integer[] NOT NULL,
    matched_side  text NOT NULL CHECK (matched_side IN ('a', 'b')),
    choice        text CHECK (choice IN ('a', 'b', 'same')),
    voted_at      timestamptz,
    CHECK ((choice IS NULL) = (voted_at IS NULL))
);
