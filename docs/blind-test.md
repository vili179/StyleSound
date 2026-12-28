# Blind test: do matched songs fit better than random ones?

Written before the first vote. Anything changed later is listed at the end with its date.

## Question

When people see an outfit and hear two songs, do they pick the one StyleSound matched to the
outfit more often than a random song from the same genre?

If the matching adds nothing, the matched song is picked half the time.

## What a voter sees

1. A link that opens on a phone. No name, no login.
2. Five outfits, one at a time. For each, two 15-second clips, A and B.
3. One tap on the clip that fits better. Both clips must have played for at least three seconds.

The page does not say that one song was matched, which one it was, or who made the songs.
It takes about two minutes.

## Fixed before voting

- **Outfits:** ten styled photos in a real place, the kind people post with music. Five show
  menswear and five womenswear, across tailoring, sporty and casual. Chosen by hand for a
  spread of colors before any songs were drawn.
- **Songs:** 766 tracks from the MTG-Jamendo dataset. These are the tracks in 12 of its 100
  audio folders (folders drawn at random) that StyleSound can place and whose license allows
  excerpts. Independent music, so few voters will know a song already.
- **Pairs:** three per outfit, each in a different genre drawn at random from the genres with at
  least 40 songs. The matched song is what the app's own search returns. The other is a random
  song of the same genre by a different artist. No song appears twice.
- **Clips:** every clip starts a third of the way into the song and is set to the same loudness.
- **Order:** which five outfits, which of the three pairs, and which side is A are drawn at
  random for each voter and stored on the server.

`scripts/build_study.py` made the selection with a fixed seed. No song was swapped
afterwards. The result is in `src/stylesound/study.json`.

## How the votes are read

- **Main result:** the share of all votes that went to the matched song, with a 95% interval
  from resampling voters (`results` in `src/stylesound/study.py`).
- **Claim:** "people preferred the matched songs" only if the whole interval is above 50%.
  Otherwise the result is reported as no measurable difference.
- **Nobody is excluded.** Votes of people who stop early count. Our own checks of the live site
  use reserved voter ids (`LAST_CHECK_VOTER`) that a browser never draws, and are not counted.
- **Closing time:** end of December 31, 2026, Chicago time. Later votes do not count. Until
  then `/api/study/results` shows only how many people voted.
- Results per outfit and genre have too few votes for claims and only suggest what to try next.

## Limits

- Voters are classmates and friends, not a random sample, and the report says how many they were.
- With 30 voters the interval is roughly 8 points wide on each side, so a small effect would be
  missed. With 20 it is about 10.
- One browser is one voter.
- The songs come from a pool of 766 and not the full catalog, so matches are looser here than
  in the app.
- It tests songs by independent artists. The well-known songs in the app got their mood tags in
  a different way and are not covered.

- There is no "neither" button. A voter who likes neither song still picks one, so the result says
  which song fits better, not that either one fits well.

## Changes before the first vote

- December 27, 2026: the voting screen now says "Like neither? Pick the closer fit." A forced choice
  keeps the comparison with 50% simple, and voters need to know what to do when both sound wrong.

## Changes after the first vote

None.
