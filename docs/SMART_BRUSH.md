# Smart Brush and binary mattes (development preview)

**Status:** The existing public [Brush Preview](../native-brush-preview/README.md) produces editable MultiPoly outlines and uses Fusion's native Paint-based selection. The new native stroke-to-SAM Smart Brush and direct raster cutout are a separate in-development pipeline. The Smart Brush input, real GPU mask preview, eraser and commit were tested in Resolve 21. The three-frame tracking and raster output bridge has passed an isolated mock-host test with CPU SAM2.1; the full live Resolve raster workflow and project reopen remain unverified. It is not a new public installer or a promise of stable production support.

## Synthetic example

![Synthetic source, actual brush worker preview, exact committed binary mask and illustrative alpha composite](assets/smart-brush-binary-comparison.png)

In the native live QA, a short include stroke selected the orange rectangle. The exclude stroke removed a capsule-shaped region inside it and left the nearby blue circle unselected. The exact committed binary matte was 960 x 640 (614,400 bytes, 8-bit values 0 or 255). Its payload was checked against the worker's SHA-256 digest. The source picture in panel 1 is the independently decoded original synthetic frame. Panel 2 is the real generated worker preview after the native strokes; panel 3 is the byte-exact committed mask rendered as PNG, and panel 4 is an illustrative CPU alpha composite, not a screenshot of the final Resolve output.

[Download the original binary matte PNG](assets/smart-brush-binary-mask.png).

## Binary mask vs MultiPoly

| Binary raster matte | Editable MultiPoly |
| --- | --- |
| One foreground/background sample per source pixel. White is selected, black is excluded. | Vector-based outlines with control points and keyframes. |
| Can represent holes, thin detached details, multiple disconnected islands and exact eraser edits at the stored resolution. | Useful for hand-adjusting curves, simplifying outlines, feathering and native Fusion mask workflows. |
| Preserves the committed reference pixel-for-pixel if the image identity and geometry are verified. | Polygon conversion and point limits may change corners, tiny shapes and holes. |
| Not itself a set of editable vector points. | Can approximate a raster mask. It is not automatically equivalent to an arbitrary bitmap. |

The intended model is that the full bitmap is authoritative and any editable vector representation is optional. **Exact preservation of an input matte does not imply perfect predictions on later frames.** A lost subject or a wrong edge still needs review.

## Tracking prototype

![Actual CPU SAM2.1 three-frame test showing source frames, binary predictions and alpha composites](assets/raster-tracking-comparison.png)

![Slow 3-frame synthetic raster QA preview](assets/raster-tracking-preview.gif)

[Download the same synthetic demo as an MP4](assets/raster-tracking-preview.mp4).

This synthetic CPU test tracked three 200 x 120 frames around a manually selected middle reference. SAM2.1 Tiny produced the adjacent predictions and the middle reference (2,048 foreground pixels) was preserved exactly. The left/right predictions changed the outline and do not carry the same small erased hole as the reference; this is a deliberate example of why raw predictions are still reviewed. These illustrations use the actual saved masks and synthetic source frames from the isolated worker test. The GIF intentionally displays the three frames slowly, so **it does not indicate the model's real tracking speed**.

## Intended live workflow (DEV, subject to change)

1. Park on the clearest full-resolution frame.
2. Enable Smart Brush and mark the foreground. Add more strokes or use exclude/erase to refine the preview. The current native prototype may need Refresh after the first cold model load.
3. Commit the selected mask, verify its subject and source-frame identity, mark the tracking range, and capture the source frames.
4. Track in both directions around the chosen reference. Review the result on a short clip first, then handle the production cutout and editable export as supported by the installed version.

The current development raster path has explicit capture limits (up to 16 frames/64 MiB in the QA build) and depends on host support for full-resolution temporal source frames. Save/reopen persistence and live output verification remain release gates. Do not assume it supports retimes, proxies, arbitrary source changes, or the complete 1024-frame legacy workflow yet.

Synthetic assets are our own test shapes. No anime footage, private projects, model weights, licensed third-party clips, or production user data are included.
