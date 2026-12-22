
from pathlib import Path
import json,re
d=Path.home()/'Documents/AutoRoto/Source/Auto-Roto/native-brush-preview'
g=d/'configure-brush-preview.lua'
s=g.read_text(encoding='utf-8')
old='  if not before[node.Name] then c:SetActiveTool(node); break end'
new='''  if not before[node.Name] then
   -- Green preview is a separate branch; never alter MediaOut.
   if t.GetData then
    pcall(function()
     local info=t:GetData("AutoRoto.BrushPreview")
     local tint=type(info)=="table" and info.tint and c:FindTool(info.tint)
     local preview=type(info)=="table" and info.preview and c:FindTool(info.preview)
     if tint and tint.ID=="Background" and preview and preview.ID=="Merge"
       and preview.Foreground:GetConnectedOutput()==tint:FindMainOutput(1)
       and tint.EffectMask:GetConnectedOutput()==t.Reference:GetConnectedOutput() then
      tint.EffectMask:ConnectTo(node:FindMainOutput(1))
      c.CurrentFrame:ViewOn(preview,2)
     end
    end)
   end
   c:SetActiveTool(node); break
  end'''
assert s.count(old)==1
s=s.replace(old,new)
g.write_text(s,encoding='utf-8')
run=s.split('local run=[=[\n',1)[1].split(']=]\nlocal controls=',1)[0]
p=d/'AutoRoto Brush Preview.setting'
s=p.read_text(encoding='utf-8')
s,n=re.subn(r'BTNCS_Execute = "local c=comp or fu:GetCurrentComp\(\)\\nlocal t=tool\\n-- Maps.*?",\n',lambda _: 'BTNCS_Execute = '+json.dumps(run)+',\n',s,count=1)
assert n==1
p.write_text(s,encoding='utf-8')

