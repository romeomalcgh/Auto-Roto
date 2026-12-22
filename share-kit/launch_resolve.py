"""Launch Resolve with AutoRoto's OFX path in this process only."""
import os
from pathlib import Path
import subprocess as sp
import sys
import winreg

def reg_value(hive,key,name=""):
    try:
        with winreg.OpenKey(hive,key) as k:
            return winreg.QueryValueEx(k,name)[0]
    except FileNotFoundError:
        return None

def launch(args):
    root=Path(__file__).resolve().parent.parent
    env=os.environ.copy()
    inp = [
        env.get("OFX_PLUGIN_PATH"),
        reg_value(winreg.HKEY_CURRENT_USER,"Environment","OFX_PLUGIN_PATH"),
        reg_value(winreg.HKEY_LOCAL_MACHINE,r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment","OFX_PLUGIN_PATH"),
        str(root/"OFX"),
    ]
    paths={}
    for value in inp:
        for path in (value or "").split(";"):
            raw=path.strip()
            if raw:
                paths.setdefault(os.path.normcase(os.path.normpath(os.path.expandvars(raw.strip('"')))),os.path.expandvars(raw))
    env["OFX_PLUGIN_PATH"]=";".join(paths.values())
    env["HF_HOME"]=str(root/"model-cache")
    env["HF_HUB_DISABLE_IMPLICIT_TOKEN"]="1"
    env["HF_HUB_DISABLE_TELEMETRY"]="1"
    default=Path(os.environ["ProgramFiles"])/"Blackmagic Design"/"DaVinci Resolve"/"Resolve.exe"
    registered=None
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        registered=reg_value(hive,r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Resolve.exe")
        if registered: break
    choices=[*args,os.environ.get("AUTOROTO_RESOLVE_EXE"),registered,default]
    resolve=next((Path(str(p).strip('"')) for p in choices if p and Path(str(p).strip('"')).is_file()),None)
    if resolve is None:
        raise FileNotFoundError("Resolve.exe was not found. Drag its executable onto Open Resolve With AutoRoto.cmd or supply its real path.")
    sp.Popen([str(resolve)],env=env,cwd=resolve.parent)

if __name__=="__main__":
    try: launch(sys.argv[1:])
    except OSError as e:
        print(f"Resolve could not open: {e}",file=sys.stderr)
        sys.exit(1)
