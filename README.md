# StyleSound

**[Try it](https://stylesound.onrender.com)** or [take the two-minute blind test](https://stylesound.onrender.com/study/).

Upload a photo of your outfit and get five songs that go with it, for people who can never decide
which song to put on a story.

![A blue suit, its colours, and the songs StyleSound picked](docs/screenshot.png)

- Five songs with a short reason for each, from hits you know or from new artists
- Colours of hats, glasses, bags and shoes, and softer songs for knitwear
- A story card with your photo, its colours and the song
- My outfits: past looks and a monthly recap, kept only on your own device
- A [two-minute blind test](docs/blind-test.md) of matched songs against random ones

| Measured | Result |
| --- | --- |
| Main colour right, on 957 unseen photos | 89.7%, against 27.3% when reading the whole photo |
| Fine-tuned model against a pretrained one | Tied on finding clothes; it also separates top and bottom |
| Photo requests per second on a 4-core CPU | 10.7 before profiling, 60.2 after, 36.0 with accessories added |
| Hats reported correctly, on 3,000 unseen photos | 87% of reports right, 61% of hats found |
| Do people prefer the matched songs? | [not measured], votes are open until December 31, 2026 |

Methods are in [docs/evaluation.md](docs/evaluation.md).

## How it works

1. **Find the clothes.** GarmentNet, a small segmentation network fine-tuned for this project,
   labels each pixel as top, bottom, full-length garment or background.
2. **Read the colours.** K-means in CIELAB groups the clothing pixels into at most six colours.
   Each gets the name people would use, learned from the XKCD colour survey.
3. **Turn colours into a mood.** Published weights
   ([Valdez and Mehrabian, 1994](https://pubmed.ncbi.nlm.nih.gov/7996122/)) map lightness and
   saturation to two numbers: how pleasant and how energetic.
4. **Pick songs.** PostgreSQL ranks 209 well-known and 10,292 independent songs by how close their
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

**Play well-known songs in YouTube's own player.** Spotify's rules forbid analysing its catalogue.
[docs/songs.md](docs/songs.md) lists every source that was checked and why it was or was not used.

**Keep history on the device.** Saved outfits are photos of people. They live in the browser's
IndexedDB, so there is no account and no server copy to leak.

**Fix the blind test before the first vote.** The songs, the closing time and the way votes are
counted were written down first. The result stays hidden until voting closes.

## Train the model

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

## History

The idea and the first prototype were the work of a team of four students, with Vili as project
manager. The prototype counted the most common colour in the whole photo and looked it up in a
hand-written table. The team also planned the history page, the monthly recap and song suggestions
by accessory and material.

This repository is a rewrite from December 2026 and shares no code with the prototype. Most of the
code was written with an AI assistant.

## Licences

| Part | Licence |
| --- | --- |
| Code | [MIT](LICENSE) |
| Song titles and tags, [MTG-Jamendo](https://github.com/MTG/mtg-jamendo-dataset) | CC BY-NC-SA 4.0, non-commercial use only |
| Songs, on Jamendo | A Creative Commons licence each, shown beside the song |
| Garment outlines, [Fashionpedia](https://fashionpedia.github.io/home/) | CC BY 4.0 |
| Training and test photos, Fashionpedia | Each photographer's own licence, many non-commercial; not redistributed here |
| Well-known songs | Played by YouTube; only titles and video ids are stored |
| Clips in the blind test | The Creative Commons licence of each song, listed on the credits page |
| Example and blind test photos | [Unsplash licence](https://unsplash.com/license); photographers are named on the [credits page](https://stylesound.onrender.com/study/credits.html) |
| Colour names, XKCD colour survey | CC0 |
| Pretrained baseline, [MediaPipe](https://developers.google.com/edge/mediapipe/solutions/vision/image_segmenter) | Apache 2.0 |

Because of the song data and training photos, treat the project and its trained model as
non-commercial.
