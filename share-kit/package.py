from pathlib import Path
import zipfile
base=Path(__file__).parent
files=[
 "Setup AutoRoto.exe","Bootstrap.cs","README.txt","install.py","model_check.py","launch_resolve.py","requirements-pypi.txt",
 "payload/worker.py","payload/engine.py","payload/AutoRoto One-Click.setting",
 "payload/AutoRotoOneClick.ofx.bundle/Contents/Win64/AutoRotoOneClick.ofx"]
out=base/"AutoRoto-One-Click-Windows-x64.zip"
with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
 for name in files: z.write(base/name,name)
with zipfile.ZipFile(out) as z:
 assert z.namelist()==files and z.testzip() is None
 for n in files: assert z.getinfo(n).file_size>0
print(out, out.stat().st_size)
