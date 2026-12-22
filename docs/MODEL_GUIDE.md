# Choosing a SAM2.1 model

## Check which AutoRoto version you have

The public source at commit [fbf08c5](https://github.com/romeomalcgh/Auto-Roto/commit/fbf08c53005f44ad04a97144d2ddd6c6f1578102) contains the original **SAM2.1 Hiera Tiny** runtime and the documented [AutoRoto Brush Preview](../native-brush-preview/README.md) variant. That installer **does not have a model picker**. Reinstalling the original package cannot change it to Base+ or Large.

The **Hardware Setup Preview 1.4** is a separate development build with a model picker, not part of that public commit. Use the steps below only if your installer actually shows the **Segmentation model (SAM 2.1)** field. Do not copy model files or binaries from an unrelated release into your live installation.

## Which model should I choose?

| SAM2.1 variant | Parameters | Approx. weights download | Typical choice |
| --- | ---: | ---: | --- |
| Tiny | 38.9 M | 156 MB | CPU/limited memory, quick first pass |
| Small | 46.0 M | 184 MB | Lightweight GPU tracking |
| Base+ | 80.8 M | 323 MB | Balanced default on suitable GPUs |
| Large | 224.4 M | 898 MB | Complex edges and difficult occlusions when time allows |

The sizes are approximate weights only, **not** total runtime RAM or VRAM. Larger models can be slower and are not guaranteed to win on every clip. Source: Meta's [official SAM2 repository](https://github.com/facebookresearch/sam2) and the model manifest used by the preview installer.

The preview recommends Tiny on CPU or low-memory systems, Small at 6+ GiB VRAM, Base+ at 10+ GiB VRAM and 16+ GiB system RAM, and Large at 16+ GiB VRAM and 24+ GiB system RAM. These are conservative recommendations, **not minimum requirements**. A 12 GB RTX 5070 can run Large on the tested short clip, even though its recommended model is Base+.

## Switch the model (Hardware Setup Preview 1.4 only)

1. Save your Resolve project and close Resolve. Do not switch while tracking.
2. Extract the complete matching preview setup archive to a normal folder. Run **Setup AutoRoto.exe** and confirm the console prompt.
3. In **AutoRoto Setup**, review the detected GPU/RAM and choose the **Processing device**. Use NVIDIA CUDA on supported NVIDIA cards or CPU otherwise. AMD ROCm is experimental.
4. Open **Segmentation model (SAM 2.1)**, select `tiny`, `small`, `base-plus` or `large`, and click **Install selected model**.
5. The setup downloads the matching pinned model/runtime and performs an inference check. Let setup finish; an unsuccessful model check should not activate the new profile. No global Python or driver changes are needed.
6. Reopen Resolve. In Fusion, search Shift+Space for **AutoRoto Brush Preview**, not the bare engine. Add a fresh node if an older embedded macro does not expose the new controls. Track a short clip first and review the edges.
7. To switch back, save and close Resolve again and rerun the matching setup. Pick the previous model. Previously rendered masks are not retroactively retracked.

First-time setup requires internet; actual tracking is local. The preview installer has not been qualified on a fully clean Windows profile or physical AMD GPU. Don't bypass Windows protections to run an unsigned executable. Keep sufficient free storage for the selected runtime, cached models and previous backups (the preview recommends 8 GB for CPU/NVIDIA and 15 GB for experimental ROCm, with additional retained-runtime space as needed).

## Normal / Fast / Ultra Fast

The original public setup exposes **Fast** for NVIDIA tracking. The preview/in-development engine additionally supports experimental near-identical frame reuse:

- **Normal:** use standard precision for the highest-fidelity baseline. CPU mode in the public version reuses exact duplicate decoded frames by default.
- **Fast (preview NVIDIA):** uses BF16 autocast with an FP32 model. It may change edge details.
- **Ultra Fast (development benchmark name):** Fast + exact and conservative near-identical frame reuse. It compares with the last inferred frame and forces inference after four approximate skips. The tool can be much quicker on repeated drawings or motionless areas, but small moving edges can be missed. It is not guaranteed faster on unique-motion footage.

In the matching development engine, near-identical reuse is off by default. It requires the Fast GPU switch enabled and `AUTOROTO_REUSE_NEAR_IDENTICAL=1` for the process. Do not expect this option to work in the older public engine, and do not infer that a separate **Ultra Fast** button already exists in Resolve. Release documentation should name the final control once the implemented UI is verified.

For a **matching installed preview** that exposes its documented launcher, a process-only opt-in is possible after saving and closing all Resolve instances:

```powershell
$env:AUTOROTO_REUSE_IDENTICAL = '1'
$env:AUTOROTO_REUSE_NEAR_IDENTICAL = '1'
& "$env:LOCALAPPDATA\AutoRoto\Open Resolve With AutoRoto.cmd"
```

Set **Fast** in the AutoRoto Inspector. To revert, fully close Resolve and launch without the approximate reuse flag (or set `AUTOROTO_REUSE_NEAR_IDENTICAL=0`). For a no-reuse FP32 comparison, turn **Fast** off and launch with `AUTOROTO_REUSE_IDENTICAL=0`. These variables are process-scoped when set in PowerShell; do not make global system settings. This launch flow is documented from preview source, not a confirmed configuration on every installation. If the launcher or model picker isn't installed, use the supported original setup instead.

See the [benchmark methodology](BENCHMARKS.md) for what the timing includes.
