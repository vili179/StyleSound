# Blind test: do matched songs fit better than random ones?

Written before the first counted vote. Anything changed later is listed at the end with its date.

## Question

When people see an outfit and hear two songs, do they pick the one StyleSound matched to the
outfit more often than a random song from the same genre?

If the matching adds nothing, the matched song is picked half the time.

## Result

**No measurable preference.** 24 people voted in 115 rounds and picked the matched song in 58 of them.
That is 50.4%, with a 95% interval of 41.5 to 59.3%. The rule below asks for the whole interval to be
above 50%, and it is not.

The test rules out a large effect in either direction. It cannot tell a small one from none: a true
share of 55% would fit these votes too.

The test covers the last step, from colors to a song. Two parts of that step were weak from the start. The positions of the music tags were
placed by hand, and the color weights come from a study of color patches, not clothes. This test does
not show which of them is at fault, or whether color says much about a song at all.

The matched share ran from 3 of 12 to 7 of 8 between outfits and from 8 of 25 to 17 of 26 between
genres. Spreads this wide come up often by chance alone (in 13% and 26% of
simulated tests), so they are not a finding.

`src/stylesound/study_result.json` holds every counted ballot without voter ids, and
`python scripts/study_report.py` works the numbers out again from it. 22 people finished all five
rounds, one stopped after three and one after two.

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
- **Who it is for:** people around twenty who post their outfits with music. The songs come from
  genres they commonly choose.
- **Songs:** 285 tracks from the MTG-Jamendo dataset, by independent artists, so few voters will know
  a song already. They come from 30 of its 100 audio folders, drawn at random, and have a license
  that allows excerpts. These rules, in `scripts/build_study.py`, chose them before any pair was
  drawn:
  1. released in 2010 or later (the dataset ends in 2017);
  2. tagged with a genre such as pop, indie, hip-hop, R&B, electronic, house or chillout, and with
     none such as classical, folk, jazz, soundtrack or ambient;
  3. not tagged with a noisy genre such as metal, punk rock, industrial, dubstep or experimental;
  4. of the rest, not in the third with the largest share of sound energy above 2 kHz in the clip,
     where distortion and cymbals sit.
- **Pairs:** three per outfit, each in a different genre drawn at random from the genres with at
  least 40 songs: rock and indie, pop, electronic, hip-hop, and chill. The matched song is what the
  app's own search returns. The other is a random song of the same genre by a different artist. No
  song appears twice.
- **Clips:** every clip starts a third of the way into the song and is set to the same loudness.
- **Order:** which five outfits, which of the three pairs, and which side is A are drawn at
  random for each voter and stored on the server.

`scripts/build_study.py` made the selection with a fixed seed. No song was swapped
by hand afterwards. The result is in `src/stylesound/study.json`.

## How the votes are read

- **Main result:** the share of all votes that went to the matched song, with a 95% interval
  from resampling voters (`results` in `src/stylesound/study.py`).
- **Claim:** "people preferred the matched songs" only if the whole interval is above 50%.
  Otherwise the result is reported as no measurable difference.
- **No voter is left out.** Votes of people who stop early count. The owner's own tests from before the
  link went out do not (see the end of this page). Checks of the live site
  use reserved voter ids (`LAST_CHECK_VOTER`) that a browser never draws, and are not counted.
- **Closing time:** end of December 31, 2026, Chicago time. Later votes do not count. Until
  then `/api/study/results` shows only how many people voted.
- Results per outfit and genre have too few votes for claims and only suggest what to try next.

## Limits

- Voters are classmates and friends, not a random sample, and the report says how many they were.
- With 30 voters the interval is roughly 8 points wide on each side, so a small effect would be
  missed. With 20 it is about 10.
- One browser is one voter.
- The songs come from a pool of 285 and not the full catalog, so matches are looser here than
  in the app.
- Noisy songs are left out, and so are genres such as classical and folk. The result says nothing
  about them.
- It tests songs by independent artists. The well-known songs in the app got their mood tags in
  a different way and are not covered.
- One voter said that A and B sounded very alike in one round. That vote counts like the others.
- There is no "neither" button. A voter who likes neither song still picks one, so the result says
  which song fits better, not that either one fits well.

## Restarted on December 27, 2026

The first edition was open for a few hours and got 5 votes from one person. The test was then
restarted with new pairs, for three reasons. A second set was live for about 20 minutes and got no
votes; the ids of the current one start with 3.

- Some songs were noisy enough to be unpleasant whatever the outfit, and others were in genres that
  the people this app is for rarely post, such as baroque pieces. The rules above now decide, for
  matched and random songs alike.
- The last page asked voters to pass the test on. Voters are now invited directly.
- Voters did not know what to do when both songs sound wrong. The page now says "Like neither? Pick
  the closer fit."

The 5 votes stay in the database but are not counted. Nobody had looked at which songs they went to.

## Playback repair, late on December 27, 2026

The songs did not play on phones, so nobody could vote there. The server sent the clips without an
audio type. The clips now have the right type and start inside the tap, and a message appears when
they cannot play. The first screen also says "No sound? Turn off silent mode." Songs, pairs, the
question and the voter ids are the same, and votes given on computers in the meantime count.

Counting starts at 11:24:38 pm Chicago time that day (`OPENS` in `src/stylesound/study.py`), just
before the link went out. The 4 votes from before it are the owner's own tests. They are kept but not
counted, and nobody had looked at which songs they went to. The owner knows how the test works and
does not vote; later checks open the page with `?check`, which uses an id that is never counted.

## Changes since the repair

- December 28, 2026, shortly after midnight, with 7 voters and 32 votes: one voter could play the
  songs but not pick one. The pick buttons were locked until both songs had played for three
  seconds, and nothing said so. They now always answer a tap. When a song has not been heard yet,
  the tap saves no vote, plays that song and says "Listen to B first". A pick that fails to save can
  be tapped again, and listening now also counts on phones that report progress late. The
  three-second rule, songs, pairs, order and saved votes are the same.
- After voting closed: the page went from four buttons to two. A tester pointed out that Play A, Play
  B, Pick A and Pick B are "4 buttons for 2 choices". A tap now plays or pauses a song, and once
  both were heard the one that is playing shows "Pick this one". Every counted vote was made on the
  four-button page.
