# SAM2.1 tracking benchmarks

**Development results.** Numbers describe the tested setup and are not guarantees of end-to-end Resolve render time or accuracy.

## Base+ vs Large: actual private short sequence

Test date: 2026-12-23. NVIDIA RTX 5070, PyTorch 2.14.1+cu130, installed AutoRoto SAM2.1/HF engine, 142 lossless RGB frames at 960 x 540, 30 fps. The same two subjects were separately seeded with identical first-frame masks in all cases. All four runs produced every output mask. Normal runs use FP32 with reuse disabled; Ultra Fast uses BF16 autocast on the same weights and the preview reuse policy. The source and reference-mask identities were checked against the earlier FP32 runs. The test sequence is private and is not included in the repository.

| Model | Precision / reuse | Output masks | Tracking time (both subjects) | Effective output FPS | Peak allocated VRAM | Peak reserved VRAM |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Base+ | FP32 / off | 284 | 79.48 s | 3.57 | 1,471.68 MiB | 1,928 MiB |
| Base+ Ultra Fast | BF16 autocast / exact + near | 284 | 27.68 s | 10.26 | 980.95 MiB | 1,166 MiB |
| Large | FP32 / off | 284 | 131.99 s | 2.15 | 2,124.54 MiB | 2,708 MiB |
| Large Ultra Fast | BF16 autocast / exact + near | 284 | 38.39 s | 7.40 | 1,557.21 MiB | 1,904 MiB |

For each 142-frame subject, Ultra Fast actually evaluated 83 frames through the model, reused 59 near-identical frames and skipped zero exact duplicates. That is 41.55% fewer model calls, while still producing all 284 output masks. Timing speedups over the matching Normal run: Base+ 2.87x (65.17% less tracking time); Large 3.44x (70.91% less tracking time). These results combine reduced precision and frame reuse; they do not isolate the effect of either optimization.

Tracking seconds include initial seed and output masks with CUDA synchronized; model loading, decoding, PNG export and benchmark verification/progress overhead are separate. The two subjects run sequentially, not simultaneous multi-object inference. Effective FPS is 284 / summed tracking time. VRAM is peak PyTorch allocated/reserved memory, not total driver allocation or Resolve usage.

### Quality interpretation

Base+ and Large FP32 predicted very similar masks on this sequence (mean IoU between predictions of 0.9731 for one subject and 0.9889 for the other). This is agreement, **not ground-truth accuracy**. Large appeared cleaner at portions of a close crossing; elsewhere differences were minor. A manual edge review is still required. The model tests do not establish that one model always wins.

The same-model FP32-versus-Ultra mask comparison is shown below. Values are intersection-over-union (IoU) of predicted binary masks; there are no hand-annotated truth masks. Equal frame weighting is used across each 142-frame subject.

| Model | Subject | Mean IoU | Worst-frame IoU | Empty frames (Normal / Ultra) |
| --- | --- | ---: | ---: | ---: |
| Base+ | A | 99.32% | 92.33% | 0 / 0 |
| Base+ | B | 99.73% | 96.51% | 0 / 0 |
| Large | A | 99.11% | 93.45% | 0 / 0 |
| Large | B | 99.56% | 96.13% | 0 / 0 |

Average agreement is high, but individual frames differ more substantially; review those frames carefully, especially during subtle motion, occlusion and changes in fine edges. Base+ Ultra was fastest in this measured sequence; Large Ultra may suit detail-heavy footage, but this test alone does not establish a universal quality advantage or real-world accuracy ranking. Keep Ultra Fast optional rather than assuming reused masks are always suitable.

Private media and private-sequence comparison renders are intentionally not included in this repository. A public four-way benchmark video should use an original or properly licensed reproducible sequence, with the same model settings and reference for every run. Do not confuse the [synthetic native brush QA visual](SMART_BRUSH.md) or three-frame raster prototype animation with a model accuracy leaderboard.

## Reproducing the comparison (development engine)

Keep all model weights pinned and use the exact same decoded RGB frames and seed for each variant. Close other GPU-intensive jobs and restart each model run. Compare on the same hardware, resolution, clip length and mask representation.

1. Base+, standard FP32, no reuse.
2. Base+, BF16 Fast with exact and near-identical frame reuse.
3. Large, standard FP32, no reuse.
4. Large, BF16 Fast with exact and near-identical frame reuse.

For each run, report model load time, frame decode time, tracking-only wall time and effective FPS, actual model call count, exact/approximate skipped frames, peak allocated and reserved VRAM, and output mask checks. Keep identical input and output frame indices. Compare each Ultra variant against its matching FP32 output; do not conflate effects of model size, precision and reuse. Keep the synthetic input, reproducible benchmark script and permissibly redistributable outputs together when publishing.

No SENTRY, anime clips or other third-party video/model artifacts are part of the public distribution.
