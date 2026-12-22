local function cutout(c,t,node,w,h)
 local source=assert(t.Source:GetConnectedOutput())
 local dest=c:FindTool("MediaOut1")
 local saved=dest and dest.Input:GetConnectedOutput()
 local mask=assert(node:FindMainOutput(1))
 local id=t:GetData("AutoRoto.Cutout")
 local prior=type(id)=="string" and c:FindTool(id)
 if prior and prior.ID=="Merge" and saved==prior:FindMainOutput(1) then
  c:StartUndo("Update AutoRoto Cutout")
  local old=prior.EffectMask:GetConnectedOutput()
  local ok,err=pcall(function()
   prior.EffectMask:ConnectTo(mask)
   assert(prior.EffectMask:GetConnectedOutput()==mask,"Could not update the cutout mask.")
  end)
  if not ok then prior.EffectMask:ConnectTo(old) end
  c:EndUndo(ok)
  assert(ok,err)
  return dest,true
 end
 local attach=saved and (saved==source or saved:GetTool()==t)
 local foreground=attach and saved or source
 local bg,merge
 c:StartUndo("Apply AutoRoto Cutout")
 local ok,err=pcall(function()
  c:SetActiveTool(nil)
  bg=assert(c:AddTool("Background",-32768,-32768))
  bg:SetAttrs({TOOLS_Name="AutoRotoTransparent"})
  local at=c.CurrentTime
  bg:SetInput("UseFrameFormatSettings",0,at)
  bg:SetInput("Width",w,at); bg:SetInput("Height",h,at)
  bg:SetInput("TopLeftAlpha",0,at)
  assert(tonumber(bg:GetInput("TopLeftAlpha",at))==0,"Background is not transparent.")
  c:SetActiveTool(nil)
  merge=assert(c:AddTool("Merge",-32768,-32768))
  merge:SetAttrs({TOOLS_Name="AutoRotoCutout"})
  local clear=assert(bg:FindMainOutput(1))
  merge.Background:ConnectTo(clear); merge.Foreground:ConnectTo(foreground); merge.EffectMask:ConnectTo(mask)
  assert(merge.Background:GetConnectedOutput()==clear and merge.Foreground:GetConnectedOutput()==foreground and merge.EffectMask:GetConnectedOutput()==mask,"Could not wire the cutout.")
  if dest then
   local target=attach and assert(merge:FindMainOutput(1)) or saved
   if dest.Input:GetConnectedOutput()~=target then dest.Input:ConnectTo(target) end
   assert(dest.Input:GetConnectedOutput()==target,"Could not set MediaOut.")
  end
  if attach then t:SetData("AutoRoto.Cutout",merge.Name) end
 end)
 if not ok then
  if dest and dest.Input:GetConnectedOutput()~=saved then dest.Input:ConnectTo(saved) end
  if merge then merge:Delete() end
  if bg then bg:Delete() end
 end
 c:EndUndo(ok)
 assert(ok,err)
 return attach and dest or merge,attach
end
