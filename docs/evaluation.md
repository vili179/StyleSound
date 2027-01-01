# Evaluation

Every table comes from a script here and a results file in [results/](results). Measured on
December 27 and 28, 2026.

## Finding the clothes

**Question.** Does the model find the clothes well enough to name the outfit's main color?

**Data.** The Fashionpedia validation split: 1,158 photos with garment outlines drawn by people.
The first 200 were used for every choice (color settings, input scaling, model format). The
other 958 were used only for the table below. One of them was skipped because the outlined
clothing was too small to judge. Training never read any of them.

**Reference.** The main color inside the human outline, found by the same color code. This
tests finding the clothes, not naming colors, which has its own section below.

| Method | Same main color | 95% interval | Mean IoU | Photos with IoU below 0.5 |
| --- | --- | --- | --- | --- |
| Fine-tuned model | 858 of 957, 89.7% | 87.6 to 91.4% | 0.834 | 30 |
| Pretrained MediaPipe model | 839, 87.7% | 85.4 to 89.6% | 0.843 | 62 |
| Middle of the photo | 538, 56.2% | 53.1 to 59.3% | 0.369 | 731 |
| Whole photo, as in the first prototype | 256, 26.8% | 24.0 to 29.6% | 0.137 | 957 |

**Reading.** Finding the clothes matters: the whole photo gives the right color in about one
photo of four. Between the fine-tuned and the pretrained model there is no clear winner. The IoU
difference is -0.009 with an interval of -0.019 to 0.002, and each names some colors right that the
other misses (66 and 47).

The fine-tuned model is used because it also tells top, bottom and full-length garments apart.
That is the harder part: IoU is 0.644 for tops, 0.585 for bottoms and 0.665 for full-length
garments.

Fashionpedia is mostly fashion photography. Mirror selfies in dim rooms will be harder, and that
is [not measured].

### Keeping the background out of the outfit

Two different things put the surroundings into the outfit's color.

**The outline.** The model sometimes takes a shadow on the wall for clothing. Colors now come only
from pixels it is at least 70% sure of. Before that, 4.8% of the pixels used lay outside
everything the person wears. Now it is 3.6%. Photos with more than 10% fell from 110 to 74 of 957.

**The light.** A lamp or a sunset turns a white jacket cream. `src/stylesound/light.py` estimates
the color of the light from the brightest surfaces and removes the part above a tolerated amount.
A pink wall must not count as pink light, so the estimate is made twice, with and without the
clothes, and the more neutral one is used. Strong green or pink tints are left alone.

Nobody recorded the true colors of these clothes. So `ml/light.py` adds a known light to each photo
and checks whether the main color stays what it was. Both changes together, on the 957 photos:

| Added light | Right before | Right after |
| --- | --- | --- |
| Warm | 60.4% | 78.0% |
| Very warm | 38.5% | 71.0% |
| Cool | 68.2% | 70.7% |
| Green | 69.9% | 71.4% |
| Pink | 61.9% | 69.2% |
| None | 89.7% | 87.8% |

The last row looks like a loss, and part of it is one. The correction also changes 27 photos where
no light was added. By eye, more of them got better than worse: most are runway shots under
colored lamps, where white dresses had been called gray or pink. A few got worse, such as an orange
dress that became pink. When the reference gets the same correction the result is
89.7%, the number in the first table.

### More photos beat more passes

| Training photos | Held-out loss, best | Test IoU | Same main color |
| --- | --- | --- | --- |
| 5,700, 8 passes | 0.53, flat from pass 4 | 0.796 | 88.5% |
| 15,000, 5 passes | 0.476 at pass 4 | 0.834 | 89.7% |

In the first run the training loss kept falling to 0.29 while the held-out loss stood still. That
is overfitting, so the next run got more photos instead of more passes.

### A bug that raised no error

MediaPipe's model expects pixel values from -1 to 1. An early version sent 0 to 1. Nothing failed,
and the masks looked plausible, but its IoU on the 200 development photos was 0.782. With the right
scale it is 0.835. Without that check the fine-tuned model would have looked better than the
baseline for a false reason. GarmentNet now does its own scaling inside the model file.

## Naming colors

188 color terms from the XKCD survey were held out. The names agree on 176 (93.6%). Fixed
hue ranges written by hand agree on 157 (83.5%).

Very dark colors are the weak spot: midnight blue is called black. The screenshot in the README shows
it, where a navy top came out black.

## Speed

One Intel Xeon at 2.30 GHz, 4 cores, no GPU. Clients and server share the machine.

| Model alone, one thread | Median |
| --- | --- |
| PyTorch | 27.4 ms |
| ONNX Runtime | 10.4 ms |
| ONNX Runtime, int8 | 11.5 ms |

Int8 was slower on this CPU and lowered IoU on the development photos from 0.830 to 0.797, so it
is not used.

| Photo requests, 8 clients | Commit | Requests per second | Median | 95th percentile |
| --- | --- | --- | --- | --- |
| First version, 1 process | `c4ee267` | 10.7 | 743 ms | 822 ms |
| Faster color code, 1 process | `868ab44` | 22.3 | 357 ms | 391 ms |
| Faster color code, 4 processes | `868ab44` | 57.2 | 133 ms | 255 ms |
| With the accessory model, 4 processes | `0cec542` | 39.7 | 147 ms | 407 ms |
| With the light correction, 4 processes (current) | `77ca3a9` | **36.7** | 219 ms | 290 ms |

The four versions ran in turn on the same machine, three times, with no failed request. Each number
is the middle one of three. The current version ranged from 35.2 to 38.6. A run ten minutes earlier
gave 44.7 (`speed.json`), so speeds are only compared within one session.

Profiling the first version showed that the model was not the bottleneck. Grouping colors took
about 78 of 108 ms. Rewriting the k-means distance step as one matrix product fixed that.

The accessory model costs about 31% of the throughput and the light correction about 8% of what is
left. Both are acceptable for a demo with few visitors.

The first table is in `speed.json`, the second in `speed_history.json`. All versions use the final
garment model.

## Accessories and knitwear

A second model starts from the garment model's weights and learns five accessories, plus whether
a sweater or cardigan is worn. It is a separate file, so the results above did not change.

It was trained on 9,867 Fashionpedia photos. Thresholds were set on 1,500 others so that nine of
ten reports are right, and the table comes from 3,000 more. No photo is in two of these groups.

| | Reports that were right | Items that were found | Main color also right |
| --- | --- | --- | --- |
| Shoes | 1395 of 1506, 93% | 1395 of 1527, 91% | 76% |
| Hat | 103 of 119, 87% | 103 of 169, 61% | 84% |
| Glasses | 199 of 236, 84% | 199 of 298, 67% | 82% |
| Bag | 146 of 168, 87% | 146 of 473, 31% | 82% |
| Sweater or cardigan | 27 of 29, 93% | 27 of 140, 19% | - |
| Scarf | never reported | 0 of 81, 0% | - |

**Reading.** No threshold made scarves reliable, so the app does not show them. It finds one knit
in five, so it only offers softer songs as an option and never switches by itself. Accessories are
shown but do not change the mood. Glasses with clear lenses are left out, because the color read
there is the skin behind them.

The first rule counted labeled pixels. It found 31% of hats and 13% of bags. Going by the model's
ten most confident pixels raised that to 61% and 31%. The second rule was picked on the 1,500
photos, but the test photos had been scored once before with the first rule.

Leather was part of the original idea. Fashionpedia has no label for leather, so it could not be
measured and was not built.

## Do the songs suit the outfit?

Not measurably. In a blind test, 24 people picked the matched song over a random one of the same genre
in 58 of 115 rounds: 50.4%, 95% interval 41.5 to 59.3%. The design and the full result are in
[blind-test.md](blind-test.md).

Possible reasons: the color weights come from a 1994 study of color patches, not clothes. The
positions of the music tags were placed by hand. Mood tags are coarse, so many songs tie.
