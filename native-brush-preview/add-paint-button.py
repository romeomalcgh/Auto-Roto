
from pathlib import Path
import json,re
d=Path.home()/'Documents/AutoRoto/Source/Auto-Roto/native-brush-preview'
brush=(d/'paint-subject.lua').read_text(encoding='utf-8-sig')
setting=d/'AutoRoto Brush Preview.setting'
s=setting.read_text(encoding='utf-8')
p='\t\t\t\tGenerateAndImport = {'
assert s.count(p)==1
ctrl='''ARPaintSubject = {
 LINKS_Name = "Paint Subject",
 LINKS_ToolTip = "Open the adjustable Fusion brush with a green preview. Pick the reference frame first.",
 INPID_InputControl = "ButtonControl", INP_Default = 0, LINKID_DataType = "Number",
 ICS_ControlPage = "Controls", BTNCS_Execute = '''+json.dumps(brush,ensure_ascii=True)+'''
},
'''
s=s.replace(p,ctrl+p)
setting.write_text(s,encoding='utf-8')
cfg=d/'configure-brush-preview.lua'
c=cfg.read_text(encoding='utf-8')
insert='controls.ARPaintSubject={LINKS_Name="Paint Subject",INPID_InputControl="ButtonControl",INP_Default=0,LINKID_DataType="Number",ICS_ControlPage="Controls",BTNCS_Execute=[==[\n'+brush+']==]}\n'
c=c.replace('controls.GenerateAndImport=',insert+'controls.GenerateAndImport=')
cfg.write_text(c,encoding='utf-8')

