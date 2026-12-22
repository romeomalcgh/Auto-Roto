import importlib.util
from pathlib import Path
import tempfile
spec=importlib.util.spec_from_file_location("ar_install",Path(__file__).parent/"install.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
assert m.merge_paths(r"C:\other;C:\AutoRoto\OFX",r"C:\Other;D:\plugins",r"E:\AutoRoto\OFX")==r"C:\other;C:\AutoRoto\OFX;D:\plugins;E:\AutoRoto\OFX"
with tempfile.TemporaryDirectory(prefix="autoroto-installer-mock-",dir=Path(__file__).parent) as temp:
 m.ROOT=Path(temp)/"mock-root";m.RUNTIME=m.ROOT/"runtime";m.ROOT.mkdir()
 m.MACRO=Path(temp)/"mock-fusion"/m.PRESET
 m.resolve_running=lambda:False
 values={"value":(r"C:\Other\OFX", m.winreg.REG_EXPAND_SZ)}
 m.registry_env=lambda n,machine=False: (r"D:\System\OFX",m.winreg.REG_EXPAND_SZ) if machine else values["value"]
 m.write_user_env=lambda n,v:values.update(value=v)
 m.broadcast_env=lambda:None
 m.publish()
 assert (m.ROOT/m.PRESET).is_file()
 assert m.MACRO.read_bytes()==(m.ROOT/m.PRESET).read_bytes()
 assert (m.RUNTIME/"engine.py").is_file()
 assert (m.RUNTIME/"worker.py").is_file()
 assert (m.ROOT/"OFX"/m.BUNDLE_REL).is_file()
 assert (m.ROOT/"Open Resolve With AutoRoto.cmd").is_file()
 assert r"C:\Other\OFX" in values["value"][0] and r"D:\System\OFX" in values["value"][0]
 assert str(m.ROOT/"OFX") in values["value"][0]
 print("Mock publish verified assets, current-user environment merge and launchers.")
