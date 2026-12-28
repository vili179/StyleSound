CREATE TABLE IF NOT EXISTS tracks (
    -- "youtube:<video>" for well-known songs, "jamendo:<track>" for independent ones.
    id       text PRIMARY KEY,
    known    boolean NOT NULL GENERATED ALWAYS AS (starts_with(id, 'youtube:')) STORED,
    title    text NOT NULL,
    artist   text NOT NULL,
    year     integer,
    license  text,
    tags     text[] NOT NULL,
    valence  double precision NOT NULL CHECK (valence BETWEEN -1 AND 1),
    arousal  double precision NOT NULL CHECK (arousal BETWEEN -1 AND 1),
    -- How far apart the song's own tags are; see tags_mood in mood.py.
    spread   double precision NOT NULL CHECK (spread >= 0)
);

-- Added later, so databases made before them get them here.
ALTER TABLE tracks ADD COLUMN IF NOT EXISTS vibes text[] NOT NULL DEFAULT '{}';
-- Second of the video to start at.
ALTER TABLE tracks ADD COLUMN IF NOT EXISTS start integer;
-- Everyone credited on a well-known song, one by one, so a person can ask for more of them or
-- for none. Empty for independent songs, where `artist` is one name.
ALTER TABLE tracks ADD COLUMN IF NOT EXISTS artists text[] NOT NULL DEFAULT '{}';

CREATE TABLE IF NOT EXISTS track_genres (
    track_id text NOT NULL REFERENCES tracks (id) ON DELETE CASCADE,
    genre    text NOT NULL,
    PRIMARY KEY (genre, track_id)
);
-- Deleting a track looks its genres up by track, which the primary key cannot serve.
CREATE INDEX IF NOT EXISTS track_genres_track ON track_genres (track_id);

-- The blind test: one row for each comparison shown to a voter. The songs behind a pair are
-- fixed in study.json; only the side each one appears on is drawn per voter.
CREATE TABLE IF NOT EXISTS ballots (
    voter        uuid NOT NULL,
    place        integer NOT NULL,
    pair         text NOT NULL,
    matched_side text NOT NULL CHECK (matched_side IN ('a', 'b')),
    choice       text CHECK (choice IN ('a', 'b')),
    created_at   timestamptz NOT NULL DEFAULT now(),
    voted_at     timestamptz,
    PRIMARY KEY (voter, place),
    CHECK ((choice IS NULL) = (voted_at IS NULL))
);
