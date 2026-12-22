local handle=assert(io.open(arg[1],"rb"))
local preset=assert(bmd.readstring(handle:read("*a")));handle:close()
local run=assert(loadstring(preset.Tools.AutoRotoGPU.UserControls.GenerateAndImport.BTNCS_Execute))
local c={CurrentTime=30}
function c:GetAttrs() return {COMPN_RenderStart=0,COMPN_RenderEnd=43,COMPN_GlobalStart=-5830} end
local item={}
function item:GetFusionCompCount() return 1 end
function item:GetFusionCompByIndex() return c end
function item:GetSourceStartFrame() return 5830 end
function item:GetSourceEndFrame() return 5873 end
function item:GetDuration() return 44 end
function item:GetMediaPoolItem() return {GetClipProperty=function(_,k) return ({FPS="30",["File Path"]=[[C:\Media\clip.mp4]]})[k] end} end
local tl={GetCurrentVideoItem=function()return item end,GetSetting=function()return "30" end}
local resolve={GetProjectManager=function()return {GetCurrentProject=function()return {GetCurrentTimeline=function()return tl end}end}end}
local keys,shapeframe,returned,pasted,err
local modifier={GetKeyFrames=function()return keys end}
local input={GetConnectedOutput=function()return keys and {GetTool=function()return modifier end} end}
local node={ID="MultiPoly",["PolyMask1.Polyline"]=input,GetInput=function(_,_,frame)
 shapeframe=frame
 return {Closed=true,{X=-.2,Y=-.2},{X=.2,Y=-.2},{X=.2,Y=.2},{X=-.2,Y=.2}}
end}
local values={}
local t={ID="ofx.com.romo.autoroto.brushpreview",Source={GetConnectedOutput=function()return {GetTool=function()return {ID="MediaIn"} end}end},Reference={GetConnectedOutput=function()return {GetTool=function()return node end} end}}
function t:GetInput(name)
 if name=="autoResult" then return returned and returned[1] or "" end
 local i=name:match("^autoResultChunk(%d+)$")
 if i then return returned and returned[1+tonumber(i)] end
 return values[name]
end
function t:SetInput(name,v)
 values[name]=v
 if name=="generate" then
  if values.failedWorker then values.status="Stopped: local tracker failed";return true end
  local start=values.timelineStart
  local finish=(values.endFrame and values.endFrame>=0) and values.endFrame or 43
  local count=finish-start+1
  local vertices=values.testVertices or 8
  local raw=string.format("ARV3%05d%05d%07d%03d%03d",1920,1080,start,count,vertices)..string.rep("0400000004000000",count*vertices)
  if count>511 then
   raw=string.format("ARV4%05d%05d%07d%04d%03d",1920,1080,start,count,vertices)
        ..string.rep("AAAB//",count*vertices)
   if values.badCompact then raw=raw:sub(1,-2).."!" end
  end
  if values.gapFlags then
   assert(#values.gapFlags==count)
   raw=string.format("ARV5%05d%05d%07d%04d%03d",1920,1080,start,count,vertices)
        ..values.gapFlags..string.rep("AAAB//",count*vertices)
  end
  if values.realPayload then
   local f=assert(io.open(values.realPayload,"rb"))
   raw=f:read("*a");f:close()
  end
  returned={("AR2:qa.tmp:%d:%d"):format(#raw,math.ceil(#raw/4096))}
  for i=1,math.ceil(#raw/4096) do returned[1+i]=("qa.tmp:%d:"):format(i)..raw:sub(1+(i-1)*4096,i*4096) end
 end
 return true
end
function c:GetToolList()return {} end
function c:StartUndo()end
function c:EndUndo()end
function c:SetActiveTool()end
function c:Paste(data) pasted=data; return true end
function c:AskUser(_,fields) err=fields[1].Default end
setfenv(run,setmetatable({comp=c,tool=t,fu={GetCurrentComp=function()return c end},resolve=resolve},{__index=getfenv(1)}))
local function check(ref,from,to)
 local m=pasted and pasted.Tools.AutoContour.KeyFrames
 assert(m and m[from] and m[to] and not m[from-1] and not m[to+1],err or "missing keyframes")
 assert(shapeframe==ref and values.sourceStart==5830+from)
 assert(values.seedPolygon:find("@?"..tostring(ref-from)..","..tostring(values.ARContourDetail or 65)..","..((values.ARFastGPU==1) and "1" or "0").."|",1,true)==1)
end
local function reset() returned,pasted,err=nil,nil,nil;values={} end
reset(); keys={[12]={},Value={}};run();check(12,0,43)
reset(); keys=nil;c.CurrentTime=22;run();check(22,0,43)
reset(); keys={[14]={},[22]={}};run();check(22,0,43)
reset(); keys={[13]={},[14]={}};run();assert(not pasted and err:find("multiple keyframes",1,true))
reset(); keys={[12]={}};values.ARStartFrame=13; values.AREndFrame=25;run();assert(not pasted and err:find("outside the tracking range",1,true))
reset(); keys={[12]={}};values.ARStartFrame=8;values.AREndFrame=18;run();check(12,8,18)
reset(); keys=nil;c.CurrentTime=17
local pin=assert(loadstring(preset.Tools.AutoRotoGPU.UserControls.ARMarkReference.BTNCS_Execute))
setfenv(pin,getfenv(run));pin()
c.CurrentTime=30; values.ARStartFrame=3; values.AREndFrame=33; values.ARFastGPU=1; values.ARContourDetail=30
run();check(17,3,33)
reset(); keys=nil;c.CurrentTime=19;values.endFrame=20;run();check(19,0,43)
reset();keys=nil
local function press(id)
 local button=assert(loadstring(preset.Tools.AutoRotoGPU.UserControls[id].BTNCS_Execute))
 setfenv(button,getfenv(run));button()
end
c.CurrentTime=3;press("ARMarkStart")
c.CurrentTime=33;press("ARMarkEnd")
c.CurrentTime=17;press("ARMarkReference")
c.CurrentTime=30;run();check(17,3,33)
print("Trimmed range, keyed reference, current-frame fallback, explicit range and Inspector marker buttons passed.")

c.CurrentTime=0
local a,b,d,global=2071,2282,421,-2071
function c:GetAttrs() return {COMPN_RenderStart=0,COMPN_RenderEnd=210,COMPN_GlobalStart=global} end
function item:GetSourceStartFrame() return a end
function item:GetSourceEndFrame() return b end
function item:GetDuration() return d end
function tl:GetSetting()return "60" end
local function userRange()
 reset(); keys={[0]={}}; values.ARStartFrame=0; values.AREndFrame=169; run()
end
userRange()
assert(pasted and values.sourceStart==2071 and pasted.Tools.AutoContour.KeyFrames[169] and not pasted.Tools.AutoContour.KeyFrames[170],err)
b=2281;userRange();assert(pasted and values.sourceStart==2071,err)
b=2284;userRange();assert(not pasted and err:find("disagree about the end",1,true))
b=2282;d=317;userRange();assert(not pasted and err:find("disagree about the end",1,true))
d=421;global=-2070;userRange();assert(not pasted and err:find("disagree about the source start",1,true))
print("Verified exact 30/60 trim values: both source end conventions pass; inconsistent edges and retiming denied.")

global=-2071
reset();c.CurrentTime=0;keys=nil;run()
local userKeys=assert(pasted,err).Tools.AutoContour.KeyFrames
assert(userKeys[0] and userKeys[210] and not userKeys[211] and values.sourceStart==2071)

local cap=1024
b=cap;d=2*cap;global=0;a=0
function c:GetAttrs() return {COMPN_RenderStart=0,COMPN_RenderEnd=cap-1,COMPN_GlobalStart=0} end
reset();c.CurrentTime=100;keys=nil;values.testVertices=128;run()
local k=assert(pasted,err).Tools.AutoContour.KeyFrames
assert(k[0] and k[1023] and not k[1024] and #k[1023].Value.Points==128 and k[1023].Value.Points[128].X==-0.5)
reset();values.testVertices=128;values.badCompact=true;run();assert(not pasted and err:find("Invalid tracked polygon point",1,true))
cap=1025;b=cap;d=2*cap
reset();run();assert(not pasted and err:find("up to 1024",1,true))
print("211-frame user mapping, 1024-frame full-size packed mask round-trip, bad byte rejection and 1025-frame rejection passed.")

if arg[2] then
 cap=1024;b=cap;d=2*cap
 reset();values.realPayload=arg[2];values.ARReferenceFrame=479;run()
 local frames=assert(pasted,err).Tools.AutoContour.KeyFrames
 local vertex=frames[1023].Value.Points[1]
 assert(frames[0] and frames[479] and not frames[1024] and vertex.X>=-0.5 and vertex.X<=0.5)
 print("Real GPU payload: Fusion Lua parsed all 1024 keyframes end to end.")
end

c.CurrentTime=12
function c:GetAttrs() return {COMPN_RenderStart=0,COMPN_RenderEnd=43,COMPN_GlobalStart=-5830} end
function item:GetSourceStartFrame() return 5830 end
function item:GetSourceEndFrame() return 5873 end
function item:GetDuration() return 44 end
function tl:GetSetting()return "30" end
reset();keys=nil;values.ARStartFrame=8;values.AREndFrame=18;values.gapFlags="10000110001";run()
check(12,8,18)
local level=pasted.Tools.AutoRange.KeyFrames
assert(level[7][1]==0 and level[8][1]==0 and level[9][1]==1 and level[13][1]==0 and level[15][1]==1 and level[18][1]==0 and level[19][1]==0)
assert(err:find("Subject lost at (Fusion frames): 8, 13 to 14, 18",1,true))
assert(err:find("4 frame(s) to review.",1,true))
reset();values.ARStartFrame=8;values.AREndFrame=18;values.gapFlags="00000x10001";run()
assert(not pasted and err:find("Invalid review flags",1,true))
reset();values.ARStartFrame=8;values.AREndFrame=18;values.failedWorker=true;run()
assert(not pasted and err:find("Stopped: local tracker failed",1,true))
print("Dropped frames are disabled, exact review ranges shown, malformed flags and real worker errors stop safely.")

if arg[3] then
 reset();values.ARStartFrame=0;values.AREndFrame=169;values.ARReferenceFrame=42;values.realPayload=arg[3]
 function c:GetAttrs() return {COMPN_RenderStart=0,COMPN_RenderEnd=210,COMPN_GlobalStart=-2071} end
 function item:GetSourceStartFrame()return 2071 end
 function item:GetSourceEndFrame()return 2282 end
 function item:GetDuration()return 421 end
 function tl:GetSetting()return "60" end
 run()
 local track=assert(pasted,err)
 local frameKeys=track.Tools.AutoContour.KeyFrames
 local levels=track.Tools.AutoRange.KeyFrames
 assert(frameKeys[0] and frameKeys[169] and not frameKeys[170] and levels[170][1]==0)
 assert(err:find("Subject lost at",1,true) and not err:find("Stopped:",1,true))
 print("Real GPU clip with a subject loss imported through the review callback.")
end

local viewer=preset.Tools.AutoRotoGPU.UserControls.ARSubjectPoint~=nil
local outlineOutput=t.Reference.GetConnectedOutput
t.Reference.GetConnectedOutput=function()return nil end
reset();c.CurrentTime=16;values.ARStartFrame=12;values.AREndFrame=20;values.realPayload=os.getenv('AUTOROTO_QA_PAINT_PAYLOAD')
if viewer then values.ARExternalPaint=1 end
run()
assert(pasted and values.seedPolygon=="@?4,65,0|paint",err)
assert(pasted.Tools.AutoContour.KeyFrames[12] and pasted.Tools.AutoContour.KeyFrames[20])
reset();c.CurrentTime=21;values.ARStartFrame=12;values.AREndFrame=20
run();assert(not pasted and err:find("outside the tracking range",1,true))
reset();c.CurrentTime=21;values.ARStartFrame=12;values.AREndFrame=20;values.ARReferenceFrame=16
if viewer then values.ARExternalPaint=1 end
run();assert(pasted and values.seedPolygon=="@?4,65,0|paint",err)
if viewer then
 reset();c.CurrentTime=16;values.ARStartFrame=12;values.AREndFrame=20
 values.ARSubjectPoint={X=0.25,Y=0.125}
 run();assert(pasted and values.seedPolygon=="@?4,65,0|points:0.2500000,0.8750000",err)
 reset();c.CurrentTime=16;values.ARStartFrame=12;values.AREndFrame=20
 values.ARSubjectPoint={0.25,0.125};values.ARExcludePoint={0.75,0.5};values.ARUseExclude=1
 run();assert(pasted and values.seedPolygon=="@?4,65,0|points:0.2500000,0.8750000;0.7500000,0.5000000",err)
 reset();c.CurrentTime=16;values.ARStartFrame=12;values.AREndFrame=20;values.ARSubjectPoint={-1,0}
 run();assert(not pasted and err:find("must be inside",1,true),err)
 print("Native viewer prompt, background marker, coordinate conversion and bounds passed.")
end
t.Reference.GetConnectedOutput=outlineOutput
print("Paint without Reference, current/pinned midpoint frame, and invalid range passed.")

local saved= t.Reference.GetConnectedOutput
t.Reference.GetConnectedOutput=function()return {GetTool=function()return {ID="PaintMask"} end}end
reset();c.CurrentTime=16;values.ARStartFrame=12;values.AREndFrame=20;values.ARReferenceFrame=16
run();assert(pasted and values.seedPolygon=="@?4,65,0|brush",err)
reset();c.CurrentTime=16;values.ARStartFrame=12;values.AREndFrame=20;values.ARReferenceFrame=16
values.ARUseExclude=1;values.ARExcludePoint={0.75,0.5}
run();assert(pasted and values.seedPolygon=="@?4,65,0|brush;0,0.7500000,0.5000000",err)
t.Reference.GetConnectedOutput=saved
print("Native Mask Paint request with pinned frame and optional background passed.")