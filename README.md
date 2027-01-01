# StyleSound

Upload an outfit photo. StyleSound finds the clothes, reads their colors and suggests five songs with
the same mood. Tap one and it goes on the photo like a music sticker, ready to share as a story.

**[Try it](https://stylesound.onrender.com)** (the free server sleeps when idle and takes
about a minute to wake)

![An outfit photo with a song on it, the colors StyleSound read, and the songs it suggests](docs/screenshot.png)

Built with Python, FastAPI, PostgreSQL, PyTorch, ONNX Runtime and Docker. The page is plain HTML, CSS
and JavaScript.

## Results

| Question | Result | Run it again |
| --- | --- | --- |
| Does it read the right main color? | On 89.7% of 957 unseen photos, against 26.8% without finding the clothes first | `python -m ml.evaluate` |
| How good is the fine-tuned model? | IoU 0.834 on finding clothes. Google's pretrained model gets 0.843 but can't tell a top from a bottom | `python -m ml.evaluate` |
| Does it hold up under yellow light? | Right on 78.0% of the same photos tinted yellow, up from 60.4% before the light correction | `python -m ml.light` |
| How fast is the model? | 10.4 ms on one CPU thread, down from 27.4 ms in PyTorch | `python -m ml.benchmark` |
| How many photos can it handle? | 36.7 requests per second on 4 CPU cores, up from 10.7 in the first version | `python -m ml.benchmark` |
| Do people prefer the songs it picks? | No measurable preference. 24 people picked the matched song over a random one in 58 of 115 rounds, 50.4% (95% interval 41.5 to 59.3%) | `python scripts/study_report.py` |

"The right color" means the color inside an outline of the clothes drawn by a person. How each number
was measured, with intervals and what failed, is in [docs/evaluation.md](docs/evaluation.md). The photo tests
need [the dataset](#train-and-test-the-models) first.

The last row is the one that matters most, and it says the color matching is unproven: a random song of
the same genre did as well. [What the blind test shows and what it can't](docs/blind-test.md#result).

## How it works

1. **Find the clothes.** GarmentNet, a MobileNetV3 segmentation network fine-tuned on
   15,000 photos, labels each pixel as top, bottom, full-length garment or background.
2. **Read the colors.** K-means in CIELAB groups the clothing pixels into at most six colors.
   Each gets the name people would use, learned from the XKCD color survey.
3. **Turn colors into a mood.** Published weights
   ([Valdez and Mehrabian, 1994](https://pubmed.ncbi.nlm.nih.gov/7996122/)) map lightness and
   saturation to two numbers: how pleasant and how energetic.
4. **Pick songs.** PostgreSQL ranks 355 well-known and 10,292 independent songs by how close their
   mood tags are to those two numbers, within the genre you choose.

A second small model reads the colors of hats, glasses, bags and shoes, and offers softer songs when it
sees a knit. You can also pick a vibe such as "Cold day", ask for more of an artist, or block one.

Everything runs on a CPU. Photos are processed in memory and never stored on the server.

## Run it

You need Docker.

```sh
docker compose up --build --wait
open http://127.0.0.1:8000
```

The first start downloads the song list from GitHub.

To run the tests you need [uv](https://docs.astral.sh/uv/) and PostgreSQL:

```sh
createdb stylesound_test
TEST_DATABASE_URL=postgresql:///stylesound_test uv run pytest
```

Without `TEST_DATABASE_URL`, the tests that need PostgreSQL are skipped.

## Decisions

**Fine-tune a small network instead of using the pretrained one as it is.** The pretrained model
only knows "clothes". This one separates top, bottom and full-length garments. The cost is a
training pipeline to maintain.

**Serve with ONNX Runtime.** It is 2.6 times as fast as PyTorch here, and the service needs no PyTorch.
An 8-bit version of the model was slower on this CPU and less accurate, so it is not used.

**Rank songs in SQL, without a vector index.** A mood is two numbers and there are about 10,600 songs,
so PostgreSQL compares them all. pgvector would add an extension and approximate results for a search
that is already small.

**Compare each outfit with other outfits.** Most clothes are dark or muted. With raw moods, nearly
every photo got slow, sad songs. The mood is now relative to 200 typical outfits.

**Play well-known songs in YouTube's own player.** Spotify's rules forbid analyzing its catalog.
[docs/songs.md](docs/songs.md) lists every source that was checked and why it was or was not used.

**Keep history on the device.** Saved outfits are photos of people. They live in the browser's
IndexedDB, so there is no account and no server copy to leak.

**Write the blind test's rules before the first counted vote.** The songs, the closing time and the way
votes are counted were fixed first, and the result stayed hidden until voting closed.
[docs/blind-test.md](docs/blind-test.md) lists every change made on the way.

## Train and test the models

Fashionpedia's [download page](https://github.com/cvdfoundation/fashionpedia) has the photos and
annotations (about 4 GB).

```sh
uv sync --all-groups
uv run python -m ml.prepare instances_attributes_train2020.json train2020.zip --count 15300
uv run python -m ml.train --epochs 5
uv run python -m ml.extras prepare instances_attributes_train2020.json train2020.zip
uv run python -m ml.extras train
uv run python -m ml.fetch_baseline
uv run python -m ml.evaluate instances_attributes_val2020.json test --split test
```

## What went wrong

**Clear glasses came out pink.** The model had found the wire-frame glasses in an example photo, but the
color it reported came from the skin behind the lenses. The accuracy table could not show this,
because it counted whether glasses were found and scored their color separately. Light-colored
glasses are now left out, and `test_clear_glasses_get_no_color` runs both real models on that photo.

**The blind test was silent on phones.** It worked on my computer. I opened it on a phone just as the
link went out to friends, and heard nothing. The production image did not know the file type of
`.m4a`, so the clips went out without one. `test_clips_are_served_as_audio` now covers it.

**The background leaked into the outfit.** Warm light turned white clothes cream and shadows
on a wall counted as fabric. Colors are now corrected for the light and read only where the model is
sure. [What that fixed, and what it made worse](docs/evaluation.md#keeping-the-background-out-of-the-outfit).

## What voters changed

| What they said | What changed |
| --- | --- |
| "I can't pick A or B, I can only replay the songs" (translated) | The buttons were locked until both songs had played, and nothing said so. A tap now says which song to hear first |
| "4 buttons for 2 choices" | One card per song. The one that is playing offers "Pick this one" |

The main page had too many controls as well, so genre, indie songs and artists moved under "More
options". Whether the new layouts are easier is [not measured].

## History

StyleSound began at a hackathon in Fall 2025, where I led a team of four students. We took it on to a
datathon in Spring 2026, with me as project manager. The team's prototype counted the most common
color in the whole photo and looked it up in a hand-written table. The team also planned the history page, the monthly
recap and song suggestions by accessory and material.

This repository is my rewrite from December 2026 and shares no code with the prototype.

## Licenses

| Part | License |
| --- | --- |
| Code | [MIT](LICENSE) |
| Song titles and tags, [MTG-Jamendo](https://github.com/MTG/mtg-jamendo-dataset) | CC BY-NC-SA 4.0, non-commercial use only |
| Songs, on Jamendo | A Creative Commons license each, shown beside the song |
| Garment outlines, [Fashionpedia](https://fashionpedia.github.io/home/) | CC BY 4.0 |
| Training and test photos, Fashionpedia | Each photographer's own license, many non-commercial; not redistributed here |
| Well-known songs | Played by YouTube; only titles and video ids are stored |
| Clips in the blind test | The Creative Commons license of each song, listed on the credits page |
| Example and blind test photos | [Unsplash license](https://unsplash.com/license); photographers are named on the [credits page](https://stylesound.onrender.com/study/credits.html) |
| Color names, XKCD color survey | CC0 |
| Pretrained baseline, [MediaPipe](https://developers.google.com/edge/mediapipe/solutions/vision/image_segmenter) | Apache 2.0 |

Because of the song data and training photos, treat the project and its trained model as
non-commercial.
