AUTOROTO ONE-CLICK SETUP (Windows x64)
====================================

1. Extract the complete ZIP to an ordinary folder.
2. Save your project and close DaVinci Resolve. Run Setup AutoRoto.exe.
3. Open Resolve normally, or use:
   %LOCALAPPDATA%\AutoRoto\Open Resolve With AutoRoto.cmd
4. In the Fusion node graph, press Shift+Space and choose AutoRoto One-Click,
   not the bare AutoRoto GPU Engine. If needed, the installed .setting can
   also be dragged into Fusion from %LOCALAPPDATA%\AutoRoto.
5. Trim a clip on the Edit or Cut page and open it in Fusion.
   Connect MediaIn to Source. Leave Reference empty to use Paint.
   Start Frame and End Frame default to -1 (the clip edges, up to 1024
   source frames per run). Move the playhead and use Mark Start or Mark End
   to set those frames without typing. Put the playhead on a clear view of
   your subject, then click Render MultiPoly. In the Paint window, mark
   the subject with Pen, mark things to exclude with Background, or erase
   marks with Eraser. Click Track and create MultiPoly.
   If you already have a closed Polygon or MultiPoly, connect it to Reference
   instead. Use Playhead as Reference can pin either workflow to that frame.
   Fast is NVIDIA-only and may slightly change mask edges.
   Advanced: Outline Points controls how closely the points follow the edge.
   Use fewer for a simpler mask, more to keep small edge details. Reference
   Frame lets you enter the outline frame manually (-1 means automatic).
   To update an existing project, add a fresh AutoRoto One-Click node after
   restarting Resolve. Embedded controls on older nodes do not update.
   The result is a separate editable mask. Save your project before tracking.
   If tracking loses the subject, it continues. The review dialog lists
   Fusion frame numbers where the new mask is turned off. Review those
   outlines and set their mask Level to 1 after correcting them.

The OpenFX controls work with direct file-backed MediaIn; a reference polygon is optional. For transitions/retimes or an ambiguous frame mapping, use a rendered clip. The separate status window shows tracked frames, measured tracking FPS, and an approximate tracking ETA after enough frames. Model loading and final import are not included in the estimate. Fusion itself may be busy until the job finishes or is cancelled.

Requirements: DaVinci Resolve with Fusion, Windows 10/11 x64, internet for
setup and 8 GB free disk space. AutoRoto tracks on NVIDIA CUDA or CPU.
AMD/Intel graphics do not accelerate the AI. Resolve itself still needs
graphics and a driver it supports. CPU mode is slower: start with short clips.
Setup selects CUDA if it detects an NVIDIA GPU, or CPU otherwise. To force
CPU, run the setup EXE with --cpu. To force CUDA, use --cuda.
On an existing CUDA installation AUTOROTO_DEVICE=cpu can be set for that
Resolve launch without reinstalling. The tested NVIDIA GPU is an RTX 5070.
No admin rights, full CUDA Toolkit, system Python changes, or login needed
for normal setup. The unsigned installer should only be used if you trust its
source. Don't disable Windows protections to install it.

Sources contacted on first setup:
* Python.org (official standard Windows Python 3.14.11 if one isn't available)
* PyPI (pinned Python dependencies)
* download.pytorch.org (PyTorch 2.14.1 / TorchVision 0.29.1 CPU or CUDA 13.0 wheels)
* huggingface.co (Meta SAM2.1 tiny, pinned revision de431c4043854a71d8101e17995dfe596bf101a5)
* gyan.dev (FFmpeg 9.0.2 for Windows, SHA-256 verified, only if missing)
No footage is uploaded. Tracking runs locally. No accounts or API keys are packed.

If setup stops:
* Read the step and error in setup, fix that issue, then run Setup AutoRoto.exe again.
* The environment and completed downloads are reused. Existing AutoRoto files
  are backed up in %LOCALAPPDATA%\AutoRoto\setup-backups before a replacement.
* Setup does not close Resolve or change your project. You can shorten a
  difficult shot or use a clean start mask if the subject leaves frame.
* Need a custom Resolve location? Drag Resolve.exe onto the launcher .cmd.
* If CUDA validation fails, update your NVIDIA driver through NVIDIA; setup
  will not install or change drivers for you.
* Removing this edition manually: with Resolve closed, remove the AutoRoto One-Click.setting from the per-user
  Fusion Macros folder and AutoRotoOneClick.ofx.bundle from %LOCALAPPDATA%\AutoRoto\OFX. Keep the OFX
  search path if any of your other AutoRoto modules still use it.

Third-party notices: PyTorch (BSD-style), Transformers and Hugging Face Hub
(Apache-2.0), Meta SAM2 (Apache-2.0), OpenCV (Apache-2.0), FFmpeg Gyan
essentials (GPLv3 binaries downloaded directly by the user).
FFmpeg corresponding source: https://github.com/FFmpeg/FFmpeg/tree/n9.0.2
Meta SAM2 model: https://huggingface.co/facebook/sam2.1-hiera-tiny


OpenFX SDK notice
BSD 3-Clause License

Copyright (c) 2025, OpenFX and contributors to the OpenFX project

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

CPU mode reuses masks only on consecutive pixel-identical tracking frames.
Every frame keeps its own editable keyframe. Changed images still run the AI.
Set AUTOROTO_REUSE_IDENTICAL=0 for a no-reuse comparison.
