local c=fu:GetCurrentComp()
local fx=c and c.ActiveTool
assert(fx and fx.ID=="ofx.com.romo.autoroto.brushpreview","Select AutoRoto GPU in Fusion.")
local run=[=[
local c=comp or fu:GetCurrentComp()
local t=tool
-- Maps only direct, unretimed, constant-rate Timeline MediaIn footage.
local function num(value)
  if type(value)=="number" then return value end
  if type(value)=="string" then return tonumber(value:match("^%s*([%d%.]+)")) end
end
local function getResolve()
  if type(resolve)=="userdata" or type(resolve)=="table" then return resolve end
  if type(Resolve)=="function" then return Resolve() end
end
local function mapMedia(c,t,frame,last)
  local source=assert(t.Source:GetConnectedOutput(),"Connect the clip directly to Source.")
  local media=source:GetTool()
  assert(media and media.ID=="MediaIn","Offline tracking supports a direct MediaIn, not a processed branch.")
  local r=assert(getResolve(),"Resolve's timeline API is unavailable.")
  local proj=assert(r:GetProjectManager():GetCurrentProject(),"No active Resolve project.")
  local tl=assert(proj:GetCurrentTimeline(),"No active timeline.")
  local item=assert(tl:GetCurrentVideoItem(),"Select the source clip under the timeline playhead.")
  local match=false
  for i=1,item:GetFusionCompCount() do if item:GetFusionCompByIndex(i)==c then match=true;break end end
  assert(match,"The selected timeline clip is not this Fusion composition.")
  local pool=assert(item:GetMediaPoolItem(),"This clip has no directly linked media file.")
  local path=pool:GetClipProperty("File Path")
  assert(type(path)=="string" and path:match("^%a:[/\\]") and path:match("%.[%a%d]+$"),
        "Offline tracking requires a directly linked video file on a local Windows drive.")
  local fps,tfps=num(pool:GetClipProperty("FPS")),num(tl:GetSetting("timelineFrameRate"))
  assert(fps and tfps and fps>0 and tfps>0,
        "Could not read the file and timeline frame rates.")
  local a,b,d=item:GetSourceStartFrame(),item:GetSourceEndFrame(),item:GetDuration()
  local function whole(v) return type(v)=="number" and v%1==0 end
  assert(whole(a) and whole(b) and whole(d) and a>=0 and b>=a and d>0,
         "Resolve did not return valid source and timeline frame bounds.")
  local at=c:GetAttrs()
  local first,lastAllowed=at.COMPN_RenderStart,at.COMPN_RenderEnd
  assert(whole(first) and whole(lastAllowed) and frame>=first and last<=lastAllowed and last>=frame,
         "Choose a range inside the clip.")
  local global=at.COMPN_GlobalStart
  assert(whole(global) and first-global==a,
         "Fusion and the trimmed clip disagree about the source start. Use an unretimed clip or Render in Place.")
  local lastSource=lastAllowed-global
  -- Resolve can report the source end as either the last frame or the next boundary.
  -- Fusion's render span and the FPS-normalized timeline duration must still agree.
  assert((lastSource==b or lastSource+1==b) and math.abs((lastAllowed-first+1)-d*fps/tfps)<=1.01,
         "Fusion and the trimmed clip disagree about the end or playback speed. Render retimed clips first.")
  local index=frame-global
  assert(index>=a and index%1==0 and last-global<=lastSource,
         "The chosen frames exceed the source clip.")
  return path,index
end
local function valueAt(node,id,frame)
  local input=node[id]
  if input then
    local ok,v=pcall(function() return input[frame] end)
    if ok and type(v)=="table" then return v end
  end
  local ok,v=pcall(function() return node:GetInput(id,frame) end)
  if ok and type(v)=="table" then return v end
end
local function directPolygon(ref,frame)
  if not ref then return "" end
  local node=ref:GetTool()
  assert(node and (node.ID=="MultiPoly" or node.ID=="PolylineMask" or node.ID=="PolygonMask"),
    "Offline tracking supports one closed Polygon or MultiPoly outline as Reference.")
  local shape=valueAt(node,"PolyMask1.Polyline",frame) or valueAt(node,"Polyline",frame)
  local polygonPoints=type(shape)=="table" and (shape.Points or shape)
  assert(polygonPoints and shape.Closed and #polygonPoints>=3 and #polygonPoints<=4096,
       "Draw one closed Polygon or MultiPoly outline on your reference frame.")
  local coords={}
  local n=#polygonPoints
  local total=math.min(n,128)
  for i=0,total-1 do
    local pt=polygonPoints[math.floor(i*n/total)+1]
    local x,y=tonumber(pt.X),tonumber(pt.Y)
    assert(x and y and x==x and y==y and math.abs(x)<4 and math.abs(y)<4,"Invalid reference polygon.")
    coords[#coords+1]=(string.format("%.7f",math.max(0,math.min(1,x+0.5))):gsub(",","."))..","..(string.format("%.7f",math.max(0,math.min(1,0.5-y))):gsub(",","."))
  end
  return table.concat(coords,";")
end

local function inferReference(ref,first,last,playhead)
 if not ref then return first end
 local node=ref:GetTool()
 local input=node and (node["PolyMask1.Polyline"] or node["Polyline"])
 local output=input and input:GetConnectedOutput()
 local modifier=output and output:GetTool()
 local keys
 if modifier then
  local ok,value=pcall(function() return modifier:GetKeyFrames() end)
  assert(ok and type(value)=="table","Cannot identify the shape keyframe. Use Use Playhead as Reference.")
  keys=value
 end
 local found,only,here=0,nil,false
 for k,v in pairs(keys or {}) do
  local frame=type(v)=="number" and v or (type(v)=="table" and type(k)=="number" and k)
  if frame and frame%1==0 then
   found=found+1
   only=frame
   if frame==playhead then here=true end
  end
 end
 if found==1 then return only end
 if found>1 then
  assert(here,"The shape has multiple keyframes. Go to the outline frame and click Use Playhead as Reference.")
  return playhead
 end
 assert(playhead>=first and playhead<=last,"Go to the frame where you drew the outline, then click Use Playhead as Reference.")
 return playhead
end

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
local function run()
 assert(c and t and t.ID=="ofx.com.romo.autoroto.brushpreview","Select AutoRoto GPU.")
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
 local original=math.floor(c.CurrentTime+0.5)
 local attr=c:GetAttrs()
 local start=tonumber(t:GetInput("ARStartFrame",original)) or -1
 local finish=tonumber(t:GetInput("AREndFrame",original)) or -1
 local frame=math.floor((start>=0 and start or assert(attr.COMPN_RenderStart,"Clip start unavailable."))+0.5)
 local last=math.floor((finish>=0 and finish or assert(attr.COMPN_RenderEnd,"Clip end unavailable."))+0.5)
 local expected=last-frame+1
 assert(expected>=1,"End Frame must be at or after Start Frame.")
 assert(expected<=1024,"This clipped range has "..expected.." frames. Set a smaller Start/End range (up to 1024 frames per run).")
 local path,index=mapMedia(c,t,frame,last)
 local ref=t.Reference:GetConnectedOutput()
 local reference=tonumber(t:GetInput("ARReferenceFrame",original))
 if reference and reference>=0 then
  reference=math.floor(reference+0.5)
 else
  reference=ref and inferReference(ref,frame,last,original) or original
 end
 assert(reference>=frame and reference<=last,"The outline's reference frame is outside the tracking range. Adjust Start/End or move the reference.")
 print("AutoRoto: tracking "..frame.." to "..last.."; reference "..reference..".")
 local function point(id, label)
  local p=valueAt(t,id,reference)
  local x,y=p and tonumber(p.X or p[1]),p and tonumber(p.Y or p[2])
  assert(x and y and x>=0 and x<=1 and y>=0 and y<=1,label.." must be inside the image. Select AutoRoto and show it in a Fusion viewer.")
  local function format(v) return (string.format("%.7f",v):gsub(",",".")) end
  return format(x)..","..format(1-y)
 end
 local polygon
 if ref and ref:GetTool() and ref:GetTool().ID=="PaintMask" then
  polygon="brush"
  if (tonumber(t:GetInput("ARUseExclude",original)) or 0)>0.5 then
   polygon=polygon..";0,"..point("ARExcludePoint","Background marker")
  end
 elseif ref then
  polygon=directPolygon(ref,reference)
 elseif (tonumber(t:GetInput("ARExternalPaint",original)) or 0)>0.5 then
  polygon="paint"
 else
  polygon="points:"..point("ARSubjectPoint","Subject marker")
  if (tonumber(t:GetInput("ARUseExclude",original)) or 0)>0.5 then
   polygon=polygon..";"..point("ARExcludePoint","Background marker")
  end
 end
 local detail=math.max(0,math.min(100,math.floor((tonumber(t:GetInput("ARContourDetail",original)) or 65)+0.5)))
 local fast=(tonumber(t:GetInput("ARFastGPU",original)) or 0)>0.5
 polygon="@?"..tostring(reference-frame)..","..tostring(detail)..","..(fast and "1" or "0").."|"..polygon
 local previous=t:GetInput("autoResult",frame)
 local function set(name,value)
   assert(t:SetInput(name,value,original),"AutoRoto offline engine is not loaded. Reopen Resolve using the AutoRoto launcher.")
 end
 set("mediaPath",path)
 set("sourceStart",index)
 set("timelineStart",frame)
 set("endFrame",last)
 set("seedPolygon",polygon)
 set("generate",1)
 local payload=t:GetInput("autoResult",frame)
 if type(payload)~="string" or #payload==0 or payload==previous then
  local status=t:GetInput("status",original)
  if type(status)=="string" and (status=="Cancelled" or status:match("^Stopped:")) then
   error(status.." No new mask was added.",0)
  end
  error("Tracking did not return a mask. Existing masks were kept.",0)
 end
 if fu:GetCurrentComp()~=c then error("Composition changed. No mask was added.",0) end
 local token,bytes,count=payload:match("^AR2:([%w_.-]+):(%d+):(%d+)$")
 bytes,count=tonumber(bytes),tonumber(count)
 assert(token and #token<=64 and bytes and bytes>0 and bytes<=1048576 and count==math.ceil(bytes/4096),"Tracker result header missing or invalid. Check that the new engine is loaded.")
 local parts={}
 for i=1,count do
  local part=t:GetInput(string.format("autoResultChunk%03d",i),frame)
  local prefix=token..":"..tostring(i)..":"
  local expect=math.min(4096,bytes-(i-1)*4096)
  assert(type(part)=="string" and #part==#prefix+expect and part:sub(1,#prefix)==prefix,"Tracker data missing, truncated, or stale in chunk "..tostring(i)..". No mask was added.")
  parts[i]=part:sub(#prefix+1)
 end
 local data=table.concat(parts)
 assert(#data==bytes,"Tracker result was incomplete.")
 -- Parse tracker points as numbers and build only known Fusion constructors.
 -- Do not execute returned text as Lua or ask Fusion to parse a long settings line.
 local startKey=math.floor(frame+0.5)
 local w,h,keys
 local missing={}
 local magic=data:sub(1,4)
 if magic=="ARV4" or magic=="ARV5" then
  local function readInt(first,last)
   local s=data:sub(first,last)
   assert(#s==last-first+1 and s:match("^%d+$"),"Malformed tracking result.")
   return tonumber(s)
  end
  w,h=readInt(5,9),readInt(10,14)
  local base,count,vertices=readInt(15,21),readInt(22,25),readInt(26,28)
  assert(w>=16 and w<=16384 and h>=16 and h<=16384,"Invalid tracker dimensions.")
  local flagCount=magic=="ARV5" and count or 0
  assert(base==startKey and count==expected and vertices>=8 and vertices<=128 and #data==28+flagCount+6*vertices*count,
         "Tracking result does not match the requested frame range.")
  local chars="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
  local lut={}
  for i=1,64 do lut[chars:byte(i)]=i-1 end
  local function coord(pos)
   local a,b,c=data:byte(pos,pos+2)
   a,b,c=lut[a],lut[b],lut[c]
   assert(a and b and c,"Invalid tracked polygon point.")
   return (a*4096+b*64+c)/262143-0.5
  end
  keys={}
  if flagCount>0 then
   local flags=data:sub(29,28+flagCount)
   assert(#flags==flagCount and not flags:find("[^01]") and flags:find("0",1,true),"Invalid review flags.")
   for i=0,count-1 do if flags:byte(i+1)==49 then missing[startKey+i]=true end end
  end
  local pos=29+flagCount
  for i=0,count-1 do
   local points={}
   for j=1,vertices do
    points[j]={Linear=true,X=coord(pos),Y=coord(pos+3)}
    pos=pos+6
   end
   keys[startKey+i]={i,Flags={Linear=true,LockedY=true},Value={__ctor="Polyline",Closed=true,Points=points}}
  end
 elseif data:sub(1,4)=="ARV3" then
  local function readInt(first,last)
   local s=data:sub(first,last)
   assert(#s==last-first+1 and s:match("^%d+$"),"Malformed tracking result.")
   return tonumber(s)
  end
  w,h=readInt(5,9),readInt(10,14)
  local base,count,vertices=readInt(15,21),readInt(22,24),readInt(25,27)
  assert(w>=16 and w<=16384 and h>=16 and h<=16384,"Invalid tracker dimensions.")
  assert(base==startKey and count==expected and vertices>=8 and vertices<=128 and #data==27+16*vertices*count,
         "Tracking result does not match the requested frame range.")
  keys={}
  local pos=28
  for i=0,count-1 do
   local points={}
   for j=1,vertices do
    local x,y=readInt(pos,pos+7),readInt(pos+8,pos+15)
    assert(x<=10000000 and y<=10000000,"Invalid tracked polygon point.")
    points[j]={Linear=true,X=x/10000000-0.5,Y=y/10000000-0.5}
    pos=pos+16
   end
   keys[startKey+i]={i,Flags={Linear=true,LockedY=true},Value={__ctor="Polyline",Closed=true,Points=points}}
  end
 else
  w,h=data:match("MaskWidth=Input{Value=(%d+)},MaskHeight=Input{Value=(%d+)}")
 w,h=tonumber(w),tonumber(h)
 assert(w and h and w>=1 and w<=16384 and h>=1 and h<=16384,"Invalid tracker dimensions.")
 local marker="AutoContour=BezierSpline{KeyFrames={"
 local plainStart,plainEnd=data:find(marker,1,true)
 local contourPos=data:match("AutoContour%s*=%s*BezierSpline%s*{%s*KeyFrames%s*=%s*{()")
 if not contourPos and plainStart then contourPos=plainStart+#marker end
 assert(contourPos,"Tracker result missing the contour header. Existing masks were kept.")
 assert(expected>0 and expected<=4096,"Tracking range is invalid.")
 keys={}
 local pos=contourPos
 for i=0,expected-1 do
  local a,b,k,n=data:find("%[(-?%d+)%]=%{(%d+),Flags=%{Linear=true,LockedY=true%},Value=Polyline%{Closed=true,Points=%{",pos)
  assert(a==pos and tonumber(k)==startKey+i and tonumber(n)==i,"Missing or misnumbered contour at frame "..tostring(startKey+i)..".")
  pos=b+1
  local points={}
  while true do
   local p,q,x,y=data:find("%{Linear=true,X=(-?%d+%.%d+),Y=(-?%d+%.%d+)%}",pos)
   x,y=tonumber(x),tonumber(y)
   assert(p==pos and x and y and math.abs(x)<=0.50001 and math.abs(y)<=0.50001 and #points<4096,"Invalid polygon point at frame "..tostring(k)..".")
   points[#points+1]={Linear=true,X=x,Y=y}
   pos=q+1
   if data:sub(pos,pos)~="," then break end
   pos=pos+1
  end
  assert(#points>=3 and data:sub(pos,pos+2)=="}}}","Incomplete contour at frame "..tostring(k)..".")
  pos=pos+3
  keys[startKey+i]={i,Flags={Linear=true,LockedY=true},Value={__ctor="Polyline",Closed=true,Points=points}}
  if i<expected-1 then
   assert(data:sub(pos,pos)==",","Missing contour separator.")
   pos=pos+1
  end
 end
 assert(data:sub(pos)=="}}}}","Extra or truncated data at end of track.")
 end
 local levelKeys={[startKey-1]={0,Flags={Linear=true}}}
 local state=0
 local ranges={}
 local missingCount=0
 local firstLost
 for at=startKey,startKey+expected do
  local nextState=at<startKey+expected and not missing[at] and 1 or 0
  if at==startKey or nextState~=state or at==startKey+expected then
   levelKeys[at]={nextState,Flags={StepIn=true}}
  end
  state=nextState
  if missing[at] then
   missingCount=missingCount+1
   firstLost=firstLost or at
  elseif firstLost then
   ranges[#ranges+1]=firstLost==at-1 and tostring(firstLost) or (tostring(firstLost).." to "..tostring(at-1))
   firstLost=nil
  end
 end
 local settings={Tools={
  AutoRoto={__ctor="MultiPoly",Inputs={
   ["PolyMask1.Level"]={__ctor="Input",SourceOp="AutoRange",Source="Value"},
   ["PolyMask1.Polyline"]={__ctor="Input",SourceOp="AutoContour",Source="Value"},
   ClippingMode={__ctor="Input",Value={__ctor="FuID","None"}},
   PolyOrder={__ctor="Input",Value={__ctor="ScriptVal",{[0]=1}}},
   ["PolyMask1.Polyline2"]={__ctor="Input",Disabled=true,Value={__ctor="Polyline"}},
   MaskWidth={__ctor="Input",Value=w},MaskHeight={__ctor="Input",Value=h},
   PixelAspect={__ctor="Input",Value={1,1}},UseFrameFormatSettings={__ctor="Input",Value=1}},
   PolyMask1={__ctor="PolyMaskInputs",DrawMode2="InsertAndModify",DrawMode="InsertAndModify"},
   ViewInfo={__ctor="OperatorInfo",Pos={330,115}}},
  AutoRange={__ctor="BezierSpline",KeyFrames=levelKeys},
  AutoContour={__ctor="BezierSpline",KeyFrames=keys}}}
 local before={}
 for _,node in pairs(c:GetToolList(false,"MultiPoly") or {}) do before[node.Name]=true end
 c:StartUndo("Generate MultiPoly")
 c:SetActiveTool(nil)
 local ok,pasted=pcall(function() return c:Paste(settings) end)
 c:EndUndo(ok and pasted==true)
 assert(ok and pasted==true,"Fusion could not add the MultiPoly node.")
 for _,node in pairs(c:GetToolList(false,"MultiPoly") or {}) do
  if not before[node.Name] then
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
   local ok,display,linked=pcall(cutout,c,t,node,w,h)
   if ok and display then
    c.CurrentFrame:ViewOn(node,2)
    c.CurrentFrame:ViewOn(display,2)
    if not linked then print("AutoRoto: standalone cutout created; existing output preserved.") end
   elseif not ok then
    print("AutoRoto: mask imported; cutout failed: "..tostring(display))
    c:AskUser("AutoRoto: Mask ready",{{"Message","Text",Default="Editable MultiPoly imported. Automatic cutout failed: "..tostring(display),ReadOnly=true,Lines=3}})
   end
   c:SetActiveTool(node); break
  end
 end
 print("AutoRoto: editable MultiPoly added.")
 if missingCount>0 then
  local parts={}
  for i=1,#ranges,8 do parts[#parts+1]=table.concat(ranges,", ",i,math.min(i+7,#ranges)) end
  local msg="Subject lost at (Fusion frames): "..table.concat(parts,"\n").."\n\n"
    ..tostring(missingCount).." frame(s) to review. The mask is off on those frames. Edit the outline and set its Level back to 1 after fixing it."
  print("AutoRoto: "..msg)
  c:AskUser("AutoRoto: Review tracking",{{"Message","Text",Default=msg,ReadOnly=true,Lines=7}})
 end
end
local ok,err=pcall(run)
if not ok then
 print("AutoRoto: "..tostring(err))
 if c then c:AskUser("AutoRoto",{{"Message","Text",Default=tostring(err),ReadOnly=true,Lines=3}}) end
end
]=]
local controls={}
controls.ARStartFrame={LINKS_Name="Start Frame (-1 = auto)",INPID_InputControl="SliderControl",INP_Default=-1,INP_Integer=true,INP_MinAllowed=-1,INP_MaxAllowed=1000000,INP_MinScale=-1,INP_MaxScale=1024,INP_Animates=false,LINKID_DataType="Number",ICS_ControlPage="Controls"}
controls.ARMarkStart={LINKS_Name="Mark Start",INPID_InputControl="ButtonControl",INP_Default=0,BTNCS_Execute="local c=comp or fu:GetCurrentComp(); tool:SetInput('ARStartFrame',math.floor(c.CurrentTime+0.5),c.CurrentTime)",LINKID_DataType="Number",ICS_ControlPage="Controls"}
controls.AREndFrame={LINKS_Name="End Frame (-1 = auto)",INPID_InputControl="SliderControl",INP_Default=-1,INP_Integer=true,INP_MinAllowed=-1,INP_MaxAllowed=1000000,INP_MinScale=-1,INP_MaxScale=1024,INP_Animates=false,LINKID_DataType="Number",ICS_ControlPage="Controls"}
controls.ARMarkEnd={LINKS_Name="Mark End",INPID_InputControl="ButtonControl",INP_Default=0,BTNCS_Execute="local c=comp or fu:GetCurrentComp(); tool:SetInput('AREndFrame',math.floor(c.CurrentTime+0.5),c.CurrentTime)",LINKID_DataType="Number",ICS_ControlPage="Controls"}
controls.ARReferenceFrame={LINKS_Name="Reference Frame (-1 = auto)",INPID_InputControl="SliderControl",INP_Default=-1,INP_Integer=true,INP_MinAllowed=-1,INP_MaxAllowed=1000000,INP_Animates=false,LINKID_DataType="Number",ICS_ControlPage="Advanced"}
controls.ARMarkReference={LINKS_Name="Use Playhead as Reference",INPID_InputControl="ButtonControl",INP_Default=0,BTNCS_Execute="local c=comp or fu:GetCurrentComp(); tool:SetInput('ARReferenceFrame',math.floor(c.CurrentTime+0.5),c.CurrentTime)",LINKID_DataType="Number",ICS_ControlPage="Controls"}
controls.ARFastGPU={LINKS_Name="Fast",INPID_InputControl="CheckboxControl",INP_Default=0,INP_Integer=true,INP_MinAllowed=0,INP_MaxAllowed=1,INP_Animates=false,LINKID_DataType="Number",ICS_ControlPage="Controls"}
controls.ARPaintSubject={LINKS_Name="Paint Subject",INPID_InputControl="ButtonControl",INP_Default=0,LINKID_DataType="Number",ICS_ControlPage="Controls",BTNCS_Execute=[==[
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
]==]}
controls.GenerateAndImport={LINKS_Name="Render MultiPoly",LINKS_ToolTip="Track from the subject marker in the Fusion viewer, or from a connected outline.",INPID_InputControl="ButtonControl",INP_Default=0,BTNCS_Execute=run,LINKID_DataType="Number",ICS_ControlPage="Controls"}
controls.ARSubjectPoint={LINKS_Name="Subject Marker",INPID_InputControl="OffsetControl",INPID_PreviewControl="CrosshairControl",INP_DefaultX=0.5,INP_DefaultY=0.5,INP_Animates=false,LINKID_DataType="Point",ICS_ControlPage="Controls"}
controls.ARUseExclude={LINKS_Name="Use Background Marker",INPID_InputControl="CheckboxControl",INP_Default=0,INP_Animates=false,LINKID_DataType="Number",ICS_ControlPage="Advanced"}
controls.ARExcludePoint={LINKS_Name="Background Marker",INPID_InputControl="OffsetControl",INPID_PreviewControl="CrosshairControl",INP_DefaultX=0.8,INP_DefaultY=0.5,INP_Animates=false,LINKID_DataType="Point",ICS_ControlPage="Advanced"}
controls.ARExternalPaint={LINKS_Name="Use External Brush Window",INPID_InputControl="CheckboxControl",INP_Default=0,INP_Animates=false,LINKID_DataType="Number",ICS_ControlPage="Advanced"}
controls.ARContourDetail={LINKS_Name="Outline Points",INPID_InputControl="SliderControl",INP_Default=65,INP_Integer=true,INP_MinAllowed=0,INP_MaxAllowed=100,INP_MinScale=0,INP_MaxScale=100,INP_Animates=false,LINKID_DataType="Number",ICS_ControlPage="Advanced"}
fx.UserControls=controls
fx=fx:Refresh() or fx
c:SetActiveTool(fx)
print("AR_INSPECTOR_READY",fx.Name)
