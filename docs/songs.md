# Where the songs come from

The app needs two things for a song: its mood, and a legal way to play it. The first version of
the project planned to get both from Spotify. The rules no longer allow that, so each source was
checked against its own documents on December 27, 2026.

| Source | Used? | Why |
| --- | --- | --- |
| [YouTube embedded player](https://developers.google.com/youtube/terms/required-minimum-functionality) | Yes, to play well-known songs | Free, no login, full songs. The player has to be visible and at least 200 by 200 pixels, so it opens under the song instead of hiding behind a custom button. |
| [MTG-Jamendo](https://github.com/MTG/mtg-jamendo-dataset) | Yes, for new artists and the blind test | 10,292 usable songs with mood tags. Creative Commons, so the blind test may play excerpts. |
| Search links to Spotify, Apple Music and YouTube Music | Yes | A plain link needs no agreement and opens the listener's own app. |
| [Spotify Web API](https://developer.spotify.com/policy) | No | The policy forbids analysing Spotify content and building games on it. |
| [Spotify embeds](https://developer.spotify.com/documentation/embeds/terms) | No | Allowed on a non-commercial page, but adds nothing over YouTube here, where songs play without an account. |
| [Apple Music previews](https://performance-partners.apple.com/search-api) | No | Previews may only promote the store. [Developers asking about other uses](https://developer.apple.com/forums/thread/836910) have no answer from Apple. |
| [Deezer API](https://developers.deezer.com/guidelines) | No | 30-second previews exist, but the published pages do not say that a site like this may use them. |
| [Instagram audio API](https://developers.facebook.com/docs/instagram-platform/content-publishing/audio-api/) | No | For business and creator accounts adding audio to Reels. The page does not cover Stories. The app makes a story picture instead, and the person adds the song in Instagram. |
| [AcousticBrainz](https://acousticbrainz.org/) | Only to check tags | Open mood estimates for 7.5 million recordings, but collection ended in 2022, so recent hits are missing. |
| [ListenBrainz](https://listenbrainz.org/) charts | No | The top 15 of its 2026 chart are all by BTS, so it does not show what most people know. |
| Unofficial YouTube or Spotify libraries on GitHub | No | They work around the services' terms. |

## Well-known songs

`src/stylesound/known_songs.json` holds 209 songs from 1969 to 2025. The list and the mood tags
were written by an AI assistant from general knowledge of the songs, with recent entries taken
from the Billboard year-end charts of 2025 and 2026. No listener has rated the tags.

Every video id was looked up through YouTube's own oEmbed service, which confirmed the title and
the channel. Fan uploads were dropped. A video can still be blocked in some countries, and then
the links to other apps remain.

The tags were compared with AcousticBrainz for 20 of the older songs. (`results/known_song_tags.jsonl`). The
agreement is weak: a
rank correlation of 0.67 between energy here and "not sad" there, 0.47 for pleasantness, and 0.27
between pleasantness and "happy". AcousticBrainz makes clear mistakes of its own and rates "Take
On Me" as aggressive, so this does not settle which side is right. Whether the tags match what
people hear is [not measured].

