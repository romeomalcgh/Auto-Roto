local c=comp or fu:GetCurrentComp()
local t=tool
local function run()
 local src=t.Source:GetConnectedOutput()
 if not src then
  local output=c:FindTool("MediaOut1")
  local live=output and output.Input:GetConnectedOutput()
  if live and live:GetTool().ID=="MediaIn" then
   src=live
  else
   local candidate=nil
   for _,node in pairs(c:GetToolList(false,"MediaIn")) do
    assert(not candidate,"More than one MediaIn found. Connect the correct one to AutoRoto Source.")
    candidate=node
   end
   src=candidate and candidate:FindMainOutput(1)
  end
  assert(src,"No MediaIn found. Add AutoRoto to a Fusion clip with footage.")
  t.Source:ConnectTo(src)
  assert(t.Source:GetConnectedOutput()==src,"Could not connect the clip to AutoRoto Source.")
 end
 local media=src:GetTool()
 assert(media and media.ID=="MediaIn","Connect MediaIn directly to Source.")
 local ref=t.Reference:GetConnectedOutput()
 local p=ref and ref:GetTool()
 assert(not p or p.ID=="PaintMask","A different reference is connected. Disconnect it first to use the brush.")
 local old=t:GetData("AutoRoto.BrushPreview")
 local bg=type(old)=="table" and old.tint and c:FindTool(old.tint)
 local preview=type(old)=="table" and old.preview and c:FindTool(old.preview)
 if not (p and bg and bg.ID=="Background" and preview and preview.ID=="Merge"
    and preview.Background:GetConnectedOutput()==src
    and preview.Foreground:GetConnectedOutput()==bg:FindMainOutput(1)) then
  local r=resolve or (type(Resolve)=="function" and Resolve())
  local item=r and r:GetProjectManager():GetCurrentProject():GetCurrentTimeline():GetCurrentVideoItem()
  local pool=item and item:GetMediaPoolItem()
  local w,h
  if pool then w,h=tostring(pool:GetClipProperty("Resolution")):match("(%d+)%s*[xX]%s*(%d+)") end
  w,h=tonumber(w),tonumber(h)
  assert(w and h and w>=16 and h>=16,"Could not read the source size for the green preview.")
  local now=math.floor(c.CurrentTime+0.5)
  local existing=c:FindTool("MediaOut1")
  local saved=existing and existing.Input:GetConnectedOutput()
  local flow=c.CurrentFrame.FlowView
  local x,y=flow:GetPos(t)
  x,y=x or 5,y or 4
  c:StartUndo("Prepare AutoRoto Brush")
  local ok,err=pcall(function()
   if not p then c:SetActiveTool(nil); p=assert(c:AddTool("PaintMask",x-2,y+2),"Cannot add Mask Paint.") end
   local paint=assert(p:FindMainOutput(1))
   p:SetInput("UseFrameFormatSettings",0,now)
   p:SetInput("MaskWidth",w,now); p:SetInput("MaskHeight",h,now)
   t.Reference:ConnectTo(paint)
   c:SetActiveTool(nil); bg=assert(c:AddTool("Background",x,y+2))
   bg:SetInput("UseFrameFormatSettings",0,now)
   bg:SetInput("Width",w,now); bg:SetInput("Height",h,now)
   bg:SetInput("TopLeftRed",.10,now); bg:SetInput("TopLeftGreen",1,now)
   bg:SetInput("TopLeftBlue",.28,now); bg:SetInput("TopLeftAlpha",.40,now)
   bg.EffectMask:ConnectTo(paint)
   c:SetActiveTool(nil); preview=assert(c:AddTool("Merge",x+2,y+2))
   preview.Background:ConnectTo(src); preview.Foreground:ConnectTo(bg:FindMainOutput(1))
   t:SetData("AutoRoto.BrushPreview",{tint=bg.Name,preview=preview.Name})
  end)
  if saved and existing.Input:GetConnectedOutput()~=saved then existing.Input:ConnectTo(saved) end
  if t.Source:GetConnectedOutput()~=src then t.Source:ConnectTo(src) end
  c:EndUndo(ok)
  assert(ok,err)
 end
 bg.EffectMask:ConnectTo(p:FindMainOutput(1))
 t:SetInput("ARReferenceFrame",math.floor(c.CurrentTime+0.5),c.CurrentTime)
 c.CurrentFrame:ViewOn(preview,2)
 c:SetActiveTool(p)
end
local ok,err=pcall(run)
if not ok then c:AskUser("AutoRoto Brush",{{"Message","Text",Default=tostring(err),ReadOnly=true,Lines=3}}) end
