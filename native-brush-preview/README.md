# AutoRoto Brush Preview (Windows / Resolve Fusion)

This edition uses Resolve's native viewer brush or an existing closed outline.
Install the base runtime from the repository README first. Then close Resolve
and build this OFX from an x64 Visual Studio Native Tools prompt in the repo root:

    cl /nologo /std:c++17 /EHsc /O2 /MT /LD /Isdk\include native-brush-preview\plugin-brush-preview.cpp /link user32.lib gdi32.lib /OUT:native-brush-preview\AutoRotoBrushPreview.ofx

Run these in PowerShell in the repository root:

    $root = Join-Path $env:LOCALAPPDATA 'AutoRoto'
    if (!(Test-Path "$root\runtime\engine.py")) { throw 'Install the base AutoRoto runtime first.' }
    $bundle = Join-Path $root 'OFX\AutoRotoBrushPreview.ofx.bundle\Contents\Win64'
    $macros = Join-Path $env:APPDATA 'Blackmagic Design\DaVinci Resolve\Support\Fusion\Macros'
    New-Item -ItemType Directory -Force $bundle,$macros | Out-Null
    Copy-Item 'native-brush-preview\AutoRotoBrushPreview.ofx' $bundle
    Copy-Item 'native-brush-preview\worker-brush-preview.py' "$root\runtime"
    Copy-Item 'native-brush-preview\AutoRoto Brush Preview.setting' $macros

Launch Resolve with the installed AutoRoto launcher. In Fusion, add
**AutoRoto Brush Preview** via **Shift+Space**, on an empty part of the node
graph. The tool finds the clip automatically when there is one clear MediaIn;
otherwise connect the intended MediaIn to the yellow **Source** input.

- **Paint:** Park on the reference frame and click **Paint Subject**. Only this
  button creates the brush and green preview nodes. Paint inside the subject.
  Size and Erase are in the native Mask Paint inspector. Select AutoRoto again
  and click **Render MultiPoly**.
- **Your outline:** Connect a single closed native MultiPoly or Polygon to
  the green **Reference** input. Park on the outline frame and click **Use
  Playhead as Reference**, then **Render MultiPoly**. No brush nodes are needed.
- **Output:** The new MultiPoly is editable. On simple graphs the tool connects
  the transparent cutout to MediaOut. For an existing chain of other effects,
  it creates a separate cutout without replacing the existing output.
- Works on a direct, unretimed, file-backed MediaIn. The separate progress
  window shows tracked frames, not a live preview of moving contours.
  Review fine hair and any frames reported as losing the subject.

Run the callback tests with:

    & 'C:\Program Files\Blackmagic Design\DaVinci Resolve\fuscript.exe' -l lua 'native-brush-preview\test-brush-preview.lua' 'native-brush-preview\AutoRoto Brush Preview.setting'