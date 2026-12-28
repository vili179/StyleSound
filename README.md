# StyleSound

**[Try it](https://stylesound.onrender.com)** or [take the two-minute blind test](https://stylesound.onrender.com/study/).

For when you have a good outfit photo and no idea which song to put on it. Upload the photo and
StyleSound finds the clothes, reads their colors and suggests five songs with the same mood.

![A white blazer over a navy top, its colors, and the songs StyleSound picked](docs/screenshot.png)

Tap a song and it goes on the photo like an Instagram music sticker, ready to share as a story. It
also reads the colors of hats, bags and shoes, offers softer songs when you wear a knit, and keeps
past outfits in your own browser. You can pick a vibe such as "Cold day", ask for more of an artist or
block one.

| Measured | Result | Run it again |
| --- | --- | --- |
| Main color right, on 957 unseen photos | 89.7%, against 26.8% when reading the whole photo | `python -m ml.evaluate` |
| Fine-tuned model against a pretrained one | Tied on finding clothes; it also separates top and bottom | `python -m ml.evaluate` |
| Photo requests per second on a 4-core CPU | 36.7, up from 10.7 in the first version, with an accessory model and light correction added since | `python -m ml.benchmark` |
| Hats reported correctly, on 3,000 unseen photos | 87% of reports right, 61% of hats found | `python -m ml.extras test` |
| Main color still right when the same photos are tinted yellow | 78.0%, up from 60.4% before the light correction | `python -m ml.light` |
| Do people prefer the matched songs? | [not measured], votes are open until December 31, 2026 | `python scripts/study_report.py` |

The photo tests need the dataset first: see [Train and test the models](#train-and-test-the-models).
Methods are in [docs/evaluation.md](docs/evaluation.md).

## How it works

1. **Find the clothes.** GarmentNet, a small segmentation network fine-tuned for this project,
   labels each pixel as top, bottom, full-length garment or background.
2. **Read the colors.** K-means in CIELAB groups the clothing pixels into at most six colors.
   Each gets the name people would use, learned from the XKCD color survey.
3. **Turn colors into a mood.** Published weights
   ([Valdez and Mehrabian, 1994](https://pubmed.ncbi.nlm.nih.gov/7996122/)) map lightness and
   saturation to two numbers: how pleasant and how energetic.
4. **Pick songs.** PostgreSQL ranks 355 well-known and 10,292 independent songs by how close their
   mood tags are to those two numbers, within the genre you choose.

The API is Python and FastAPI. The model runs on ONNX Runtime, on a CPU. Photos are processed in
memory and never stored on the server. The page is plain HTML, CSS and JavaScript.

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

**Serve with ONNX Runtime.** The service needs no PyTorch, and one session safely handles requests
from several threads.

**Rank songs in SQL, without a vector index.** A mood is two numbers and there are about 10,500 songs,
so PostgreSQL compares them all. pgvector would add an extension and approximate results for a search
that is already small.

**Compare each outfit with other outfits.** Most clothes are dark or muted. With raw moods, nearly
every photo got slow, sad songs. The mood is now relative to 200 typical outfits.

**Play well-known songs in YouTube's own player.** Spotify's rules forbid analyzing its catalog.
[docs/songs.md](docs/songs.md) lists every source that was checked and why it was or was not used.

**Keep history on the device.** Saved outfits are photos of people. They live in the browser's
IndexedDB, so there is no account and no server copy to leak.

**Fix the blind test before the first vote.** The songs, the closing time and the way votes are
counted were written down first. The result stays hidden until voting closes.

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

**Clear glasses came out pink.** One of the example photos shows wire-frame glasses, and the page said
"Glasses: pink". The model had found them correctly. The color came from the skin behind the lenses.
The accuracy table could not show this, because it counted whether glasses were found and scored
their color separately, at 82%. Light-colored glasses are now left out, and
`test_clear_glasses_get_no_color` runs both real models on that photo.

**The blind test was silent on phones.** It worked on every computer I had tried. The production image
did not know the file type of `.m4a`, so the clips went out without one and phones would not play
them. A tester's message found it in minutes. `test_clips_are_served_as_audio` now covers it.

## What testers changed

| What they said | What changed |
| --- | --- |
| The background's color ends up in the outfit | [Light correction, and only confident pixels count](docs/evaluation.md) |
| "4 buttons for 2 choices" on the voting page | Two song cards. The one that is playing offers "Pick this one" |
| Same problem on the main page, found while checking for it | One choice in view; genre, indie songs and artists sit under "More options" |

Whether the new layouts are easier has not been measured.

## History

The idea and the first prototype were the work of a team of four students, with Vili as project
manager. The prototype counted the most common color in the whole photo and looked it up in a
hand-written table. The team also planned the history page, the monthly recap and song suggestions
by accessory and material.

This repository is a rewrite from December 2026 and shares no code with the prototype. Most of the
code was written with an AI assistant.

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
