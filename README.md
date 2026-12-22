# Auto-Roto

Auto-Roto adds editable, tracked MultiPoly masks to DaVinci Resolve Fusion.
Select the subject with Paint or connect a hand-drawn reference outline.
The tracking model runs locally on NVIDIA CUDA or CPU. AMD and Intel
graphics do not accelerate this model. Resolve itself still has its own
graphics requirements.

## Guides and development benchmarks

- [Model selection and switching](docs/MODEL_GUIDE.md) (public vs preview setup)
- [SAM2.1 Normal / Ultra Fast benchmark](docs/BENCHMARKS.md)
- [Native Smart Brush and binary mattes](docs/SMART_BRUSH.md) (development preview)

## Build the Windows x64 setup

Use an x64 Visual Studio Native Tools command prompt with the C++ and Windows SDK tools installed.
From that prompt, run this in the repository root:

    cl /nologo /std:c++17 /EHsc /O2 /MT /LD /Isdk\include responsive-engine\plugin.cpp /link user32.lib gdi32.lib /OUT:responsive-engine\AutoRotoOneClick.ofx

Run these in PowerShell from the repository root:

    $csc = Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    $src = Join-Path $PWD 'share-kit\Bootstrap.cs'
    $dst = Join-Path $PWD 'share-kit\Setup AutoRoto.exe'
    & $csc /nologo /target:exe /platform:x64 "/out:$dst" "$src"
    $bundle = 'share-kit\payload\AutoRotoOneClick.ofx.bundle\Contents\Win64'
    New-Item -ItemType Directory -Force $bundle | Out-Null
    Copy-Item 'responsive-engine\AutoRotoOneClick.ofx' $bundle
    Copy-Item 'responsive-engine\worker.py','responsive-engine\engine.py' 'share-kit\payload'
    Copy-Item 'offline-integration\AutoRoto One-Click Offline.setting' 'share-kit\payload\AutoRoto One-Click.setting'
    python share-kit\test_install_mock.py
    python share-kit\package.py

The source archive does not include third-party binaries, model weights, user
projects, or input video. Setup downloads pinned dependencies and the SAM2
model from the sources described in [Setup and controls](share-kit/README.txt).
For the Lua callback regression, run:

    & 'C:\Program Files\Blackmagic Design\DaVinci Resolve\fuscript.exe' -l lua 'offline-integration\test-trim-reference.lua' 'offline-integration\AutoRoto One-Click Offline.setting'

The OpenFX headers are from AcademySoftwareFoundation/openfx revision
51de5a7e26d2e1c47c14fa28785a5216158d2199 and are covered by [their BSD
license](sdk/LICENSE.md). Third-party licenses remain applicable. The original
Auto-Roto code is shared as public source, without an additional reuse license.

CPU mode reuses masks only on consecutive pixel-identical tracking frames.
Every frame keeps its own editable keyframe. Changed images still run the AI.
Set AUTOROTO_REUSE_IDENTICAL=0 for a no-reuse comparison.

## Native brush and automatic cutout

See [AutoRoto Brush Preview](native-brush-preview/README.md) for the current
Fusion viewer workflow, a connected outline and the automatic transparent cutout.

## Optional Fusion Viewer variant

Install the matching `worker.py` and copy
`offline-integration/AutoRoto Viewer.setting` into Fusion's user Macros folder.
Restart Resolve, then search for **AutoRoto Viewer** with Shift+Space. Add it on
an empty part of the node graph and make a separate connection from MediaIn to
its yellow Source input. Leave the existing MediaOut connection alone.
Select the node, press 1 or 2 to show it in a Fusion viewer, and drag **Subject
Marker** onto the subject on the chosen **Reference** frame. Click
**Render MultiPoly**. The resulting editable MultiPoly is selected in Fusion.
For a tricky selection, enable **Use Background Marker** under Advanced and
place the second handle on the background. A connected outline still takes
priority. **Use External Brush Window** is an explicit fallback; the small
tracking progress window is separate from the optional brush window.
