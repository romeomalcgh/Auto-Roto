"""Install AutoRoto for the current Windows user; launched by Setup AutoRoto.exe."""
from __future__ import annotations
import ctypes
import io
import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import sysconfig
import tempfile
import time
import urllib.request
import winreg
import zipfile

HERE = Path(__file__).resolve().parent
PAYLOAD = HERE / "payload"
BUNDLE = "AutoRotoOneClick.ofx.bundle"
PRESET = "AutoRoto One-Click.setting"
ROOT = Path(os.environ["LOCALAPPDATA"]) / "AutoRoto"
MACRO = Path(os.environ["APPDATA"]) / "Blackmagic Design" / "DaVinci Resolve" / "Support" / "Fusion" / "Macros" / PRESET
RUNTIME = ROOT / "runtime"
MODEL = ROOT / "model-cache" / "sam2.1-hiera-tiny"
VENV_PY = RUNTIME / ".venv" / "Scripts" / "python.exe"
FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.0.2-essentials_build.zip"
FFMPEG_SHA = "60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba"
FFMPEG_PREFIX = "ffmpeg-9.0.2-essentials_build/bin/"
TORCH_INDEX = "https://download.pytorch.org/whl/"
PYPI_INDEX = "https://pypi.org/simple"
BUNDLE_REL = Path(BUNDLE) / "Contents" / "Win64" / "AutoRotoOneClick.ofx"

def report(msg: str) -> None:
    print(msg, flush=True)

def commands(args, **kw):
    sp.run([str(x) for x in args], check=True, **kw)

def resolve_running():
    result = sp.run(["tasklist.exe","/FI","IMAGENAME eq Resolve.exe","/FO","CSV","/NH"],
                    text=True,capture_output=True,check=True)
    return any(s.startswith('"resolve.exe",') for s in result.stdout.lower().splitlines())

def merge_paths(*values):
    entries = []
    normalized = set()
    for value in values:
        for path in (value or "").split(";"):
            raw = path.strip()
            if not raw:
                continue
            key = os.path.normcase(os.path.normpath(os.path.expandvars(raw.strip('"'))))
            if key not in normalized:
                normalized.add(key)
                entries.append(raw)
    return ";".join(entries)

def registry_env(name, *, machine=False):
    base = winreg.HKEY_LOCAL_MACHINE if machine else winreg.HKEY_CURRENT_USER
    keypath = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment" if machine else "Environment"
    try:
        with winreg.OpenKey(base,keypath) as key:
            return winreg.QueryValueEx(key,name)
    except FileNotFoundError:
        return None

def write_user_env(name, value):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,"Environment") as key:
        if value is not None:
            winreg.SetValueEx(key,name,0,value[1],value[0])
        else:
            try: winreg.DeleteValue(key,name)
            except FileNotFoundError: pass

def broadcast_env():
    result = ctypes.c_size_t()
    fn = ctypes.windll.user32.SendMessageTimeoutW
    fn.argtypes = [ctypes.c_void_p,ctypes.c_uint,ctypes.c_size_t,ctypes.c_wchar_p,ctypes.c_uint,ctypes.c_uint,ctypes.POINTER(ctypes.c_size_t)]
    fn.restype = ctypes.c_void_p
    fn(0xffff,0x1a,0,"Environment",2,1000,ctypes.byref(result))

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def download_verified(url,path,sha):
    if path.is_file() and digest(path)==sha:
        return
    part = path.with_suffix(".partial")
    with urllib.request.urlopen(url,timeout=60) as response, part.open("wb") as target:
        shutil.copyfileobj(response,target,1024*1024)
    if digest(part)!=sha:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Checksum mismatch: {path.name}. Nothing was installed.")
    part.replace(path)

def find_ffmpeg():
    bin_dir = RUNTIME / "bin"
    selected = []
    for name in ("ffmpeg.exe","ffprobe.exe"):
        existing = bin_dir / name
        discovered = shutil.which(name)
        if existing.is_file():
            selected.append(existing)
        elif discovered:
            selected.append(Path(discovered))
        else:
            selected = []
            break
    if len(selected)==2 and selected[0].parent == selected[1].parent:
        for executable in selected:
            commands([executable,"-version"],stdout=sp.DEVNULL,stderr=sp.STDOUT,timeout=15)
        report("      Using FFmpeg and FFprobe already available.")
        return
    report("      Downloading the verified Windows FFmpeg build (~109 MB).")
    dest = ROOT / "downloads"
    dest.mkdir(exist_ok=True,parents=True)
    archive = dest / "ffmpeg-9.0.2-essentials_build.zip"
    download_verified(FFMPEG_URL,archive,FFMPEG_SHA)
    bin_dir.mkdir(exist_ok=True,parents=True)
    # Copy only two exact trusted members; don't extract arbitrary archive paths.
    with zipfile.ZipFile(archive) as z:
        for name in ("ffmpeg.exe","ffprobe.exe"):
            src = z.getinfo(FFMPEG_PREFIX + name)
            if not 1024*1024 < src.file_size < 200*1024*1024:
                raise RuntimeError("Unexpected FFmpeg archive contents.")
            pending = bin_dir / (".new-"+name)
            with z.open(src) as f, pending.open("wb") as out:
                shutil.copyfileobj(f,out)
            commands([pending,"-version"],stdout=sp.DEVNULL,stderr=sp.STDOUT,timeout=15)
            pending.replace(bin_dir/name)

def setup_device():
    args = sys.argv[1:]
    if args in (["--cpu"],["--cuda"]):
        return args[0][2:]
    if args:
        raise ValueError("Choose either --cpu or --cuda.")
    for smi in (Path(os.environ["SystemRoot"])/"System32"/"nvidia-smi.exe",
                Path(os.environ["ProgramFiles"])/"NVIDIA Corporation"/"NVSMI"/"nvidia-smi.exe"):
        if smi.is_file():
            try:
                result=sp.run([str(smi),"-L"],capture_output=True,timeout=8)
                if result.returncode==0 and b"GPU " in result.stdout:
                    return "cuda"
            except (OSError,sp.TimeoutExpired):
                continue
    return "cpu"

def run_install():
    device=setup_device()
    flavor="cpu" if device=="cpu" else "cu130"
    if os.name!="nt" or sysconfig.get_platform()!="win-amd64" or sys.version_info[:2]!=(3,14) or sysconfig.get_config_var("Py_GIL_DISABLED"):
        raise RuntimeError("Use standard 64-bit Windows Python 3.14.")
    needed = ["worker.py","engine.py",PRESET,str(BUNDLE_REL)]
    for p in needed:
        if not (PAYLOAD/p).is_file():
            raise FileNotFoundError(PAYLOAD/p)
    if resolve_running():
        raise RuntimeError("Save your project and close Resolve before running setup.")
    if shutil.disk_usage(ROOT.parent).free < 8 * 1024**3:
        raise RuntimeError("At least 8 GB of free disk space is required for installation.")
    RUNTIME.mkdir(exist_ok=True,parents=True)
    cache = ROOT/"downloads"/"pip-cache"
    cache.mkdir(exist_ok=True,parents=True)
    if not VENV_PY.is_file():
        report("[2/5] Creating the private Python environment.")
        commands([sys.executable,"-I","-m","venv",VENV_PY.parent.parent])
    else:
        report("[2/5] Reusing the private Python environment.")
    commands([VENV_PY,"-I","-c","import sys,sysconfig,tkinter; tkinter.Tcl().eval('info patchlevel'); assert sys.prefix != sys.base_prefix and sys.version_info[:2]==(3,14) and sysconfig.get_platform()=='win-amd64' and not sysconfig.get_config_var('Py_GIL_DISABLED')"])
    p = [VENV_PY,"-I","-m","pip","--isolated","--disable-pip-version-check","--cache-dir",cache]
    report("[3/5] Installing pinned CPU or CUDA inference runtime and Python packages.")
    commands([*p,"install","--only-binary=:all:","--index-url",PYPI_INDEX,"-r",HERE/"requirements-pypi.txt"])
    commands([*p,"install","--only-binary=:all:","--no-deps","--index-url",TORCH_INDEX+flavor,
              f"torch==2.14.1+{flavor}",f"torchvision==0.29.1+{flavor}"])
    commands([*p,"check"])
    report("[4/5] Preparing SAM2 locally and checking inference.")
    commands([VENV_PY,"-I",HERE/"model_check.py",MODEL,*(["--cpu"] if device=="cpu" else [])])
    find_ffmpeg()
    report("[5/5] Installing the plug-in, preset and launchers for your account.")
    publish()
    report("Setup complete. Close and reopen Resolve if it was open earlier.")
    report("In the Fusion node graph, press Shift+Space and select AutoRoto One-Click.")
    report(f"Preset folder: {ROOT}")

def publish():
    if resolve_running():
        raise RuntimeError("Resolve opened during setup. Save, close Resolve and re-run setup.")
    previous = registry_env("OFX_PLUGIN_PATH")
    system = registry_env("OFX_PLUGIN_PATH",machine=True)
    resolved_ofx = ROOT / "OFX"
    path_updates = merge_paths(previous[0] if previous else "",system[0] if system else "",str(resolved_ofx))
    assets = {
        PAYLOAD/"engine.py":RUNTIME/"engine.py",
        PAYLOAD/"worker.py":RUNTIME/"worker.py",
        PAYLOAD/BUNDLE_REL:resolved_ofx/BUNDLE_REL,
        PAYLOAD/PRESET:ROOT/PRESET,
        HERE/"launch_resolve.py":RUNTIME/"launch_resolve.py",
        HERE/"README.txt":ROOT/"AutoRoto instructions.txt",
    }
    backups = ROOT / "setup-backups" / (time.strftime("%Y%m%d-%H%M%S")+"-"+str(os.getpid()))
    backups.mkdir(exist_ok=False,parents=True)
    (backups/"previous-ofx-path.json").write_text(json.dumps(previous),encoding="utf-8")
    applied = []
    with tempfile.TemporaryDirectory(prefix="setup-",dir=ROOT) as temp:
        temp = Path(temp)
        for i,(src,dst) in enumerate(assets.items()):
            shutil.copyfile(src,temp/f"asset-{i}")
        launcher=(
            '@echo off\n'
            'setlocal\n'
            '"%~dp0runtime\\.venv\\Scripts\\python.exe" -I "%~dp0runtime\\launch_resolve.py" %*\n'
            'if errorlevel 1 pause\n'
        )
        preset="@echo off\nexplorer.exe \"%~dp0.\"\n"
        assets_extra = ((ROOT/"Open Resolve With AutoRoto.cmd",launcher),(ROOT/"Open AutoRoto Preset Folder.cmd",preset))
        numbered = [(i,dst) for i,(_,dst) in enumerate(assets.items())]
        for j,(dst,content) in enumerate(assets_extra,len(assets)):
            (temp/f"asset-{j}").write_text(content,encoding="ascii")
            numbered.append((j,dst))
        try:
            for i,dst in numbered:
                dst.parent.mkdir(exist_ok=True,parents=True)
                bak = backups/dst.relative_to(ROOT)
                if dst.is_file():
                    bak.parent.mkdir(exist_ok=True,parents=True)
                    shutil.copyfile(dst,bak)
                (temp/f"asset-{i}").replace(dst)
                applied.append((dst,bak))
            MACRO.parent.mkdir(exist_ok=True,parents=True)
            macro_backup = backups / "Fusion-Macros" / PRESET
            if MACRO.is_file():
                macro_backup.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(MACRO, macro_backup)
            with tempfile.TemporaryDirectory(prefix="autoroto-macro-",dir=MACRO.parent) as macro_temp:
                staged_macro=Path(macro_temp)/PRESET
                shutil.copyfile(PAYLOAD/PRESET,staged_macro)
                staged_macro.replace(MACRO)
            applied.append((MACRO,macro_backup))
            kind = previous[1] if previous else winreg.REG_EXPAND_SZ
            if system and system[1] == winreg.REG_EXPAND_SZ:
                kind = winreg.REG_EXPAND_SZ
            write_user_env("OFX_PLUGIN_PATH",(path_updates,kind))
        except BaseException:
            for dst,bak in reversed(applied):
                if bak.is_file():
                    shutil.copyfile(bak,dst)
                else:
                    dst.unlink(missing_ok=True)
            write_user_env("OFX_PLUGIN_PATH",previous)
            raise
    try:
        broadcast_env()
    except OSError:
        report("      Use the included Resolve launcher if a normal restart does not find the plug-in.")

if __name__=="__main__":
    try:
        run_install()
    except BaseException as e:
        print(f"Setup failed: {e}\nFix the issue above, then re-run setup. Completed downloads and the previous plug-in are retained.", file=sys.stderr,flush=True)
        sys.exit(1)

