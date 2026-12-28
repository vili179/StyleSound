# Evaluation

Every table comes from a script here and a results file in [results/](results). Measured on
December 27, 2026.

## Finding the clothes

**Question.** Does the model find the clothes well enough to name the outfit's main colour?

**Data.** The Fashionpedia validation split: 1,158 photos with garment outlines drawn by people.
The first 200 were used for every choice (colour settings, input scaling, model format). The
other 958 were used only for the table below. One of them was skipped because the outlined
clothing was too small to judge. Training never read any of them.

**Reference.** The main colour inside the human outline, found by the same colour code. So this
measures finding the clothes. It does not measure whether a person would use the same colour word.

| Method | Same main colour | 95% interval | Mean IoU | Photos with IoU below 0.5 |
| --- | --- | --- | --- | --- |
| Fine-tuned model | 858 of 957, 89.7% | 87.6 to 91.4% | 0.834 | 30 |
| Pretrained MediaPipe model | 841, 87.9% | 85.7 to 89.8% | 0.843 | 62 |
| Middle of the photo | 543, 56.7% | 53.6 to 59.8% | 0.369 | 731 |
| Whole photo, as in the first prototype | 261, 27.3% | 24.5 to 30.2% | 0.137 | 957 |

**Reading.** Finding the clothes matters: the whole photo gives the right colour in about one
photo of four. The fine-tuned and pretrained models are tied. The IoU difference is -0.009 with an
interval of -0.019 to 0.002, and each names some colours right that the other misses (62 and 45).

The fine-tuned model is used because it also tells top, bottom and full-length garments apart.
That is the harder part: IoU is 0.644 for tops, 0.585 for bottoms and 0.665 for full-length
garments.

Fashionpedia is mostly fashion photography. Mirror selfies in dim rooms will be harder, and that
is [not measured].

### More photos beat more passes

| Training photos | Held-out loss, best | Test IoU | Same main colour |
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

## Naming colours

188 colour terms from the XKCD survey were held out. The names agree on 176 (93.6%). Fixed
hue ranges written by hand agree on 157 (83.5%).

## Speed

One Intel Xeon at 2.30 GHz, 4 cores, no GPU. Clients and server share the machine, so real
capacity is higher than shown. One run each.

| Model alone, one thread | Median |
| --- | --- |
| PyTorch | 26.3 ms |
| ONNX Runtime | 9.7 ms |
| ONNX Runtime, int8 | 10.9 ms |

Int8 was slower on this CPU and lowered IoU on the development photos from 0.830 to 0.797, so it
is not used.

| Photo requests, 8 clients | Requests per second | Median | 95th percentile |
| --- | --- | --- | --- |
| First version, 1 process | 10.7 | 746 ms | 813 ms |
| Faster colour code, 1 process | 22.8 | 351 ms | 393 ms |
| Faster colour code, 4 processes | 60.2 | 116 ms | 252 ms |

Profiling the first version showed that the model was not the bottleneck. Grouping colours took
about 78 of 108 ms. Rewriting the k-means distance step as one matrix product fixed that.

The speed test ran with the model trained on 5,700 photos. The final one has the same structure
and size, only different weights.

## Do the songs suit the outfit?

[not measured] until the blind test closes. The design is in [blind-test.md](blind-test.md).

What is uncertain: the colour weights come from a 1994 study of colour patches, not clothes. The
positions of the music tags were placed by hand. Mood tags are coarse, so many songs tie.
