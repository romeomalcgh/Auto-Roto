import os,sys
if sys.stdout is None:sys.stdout=open(os.devnull,"w")
if sys.stderr is None:sys.stderr=open(os.devnull,"w")
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"]="1"
from pathlib import Path
from functools import lru_cache
from contextlib import nullcontext
os.environ["HF_HUB_OFFLINE"]="1"
if os.environ.get("AUTOROTO_LEGACY_GPU") == "1": sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"gpu"))
import numpy as np, cv2
def tracking_device():
    import torch
    choice=os.environ.get("AUTOROTO_DEVICE","auto").lower()
    if choice not in ("auto","cpu","cuda"):
        raise ValueError("Invalid tracking device; choose auto, cpu or cuda")
    if choice=="cpu":
        return torch.device("cpu")
    if torch.cuda.is_available():
        try:
            # Verify the runtime can actually launch a kernel, not just see a card.
            torch.ones(1,device="cuda").sum().item()
            return torch.device("cuda")
        except RuntimeError:
            if choice=="cuda":
                raise RuntimeError("CUDA could not start; update the driver or choose CPU setup.") from None
    elif choice=="cuda":
        raise RuntimeError("CUDA is unavailable; update the driver or choose CPU setup.")
    return torch.device("cpu")

def load_tracker(device=None):
    import torch
    device=tracking_device() if device is None else torch.device(device)
    if device.type=="cpu":
        torch.set_num_threads(min(8,max(1,(os.cpu_count() or 2)//2)))
    from transformers import Sam2VideoModel, Sam2VideoProcessor
    pinned=Path(__file__).resolve().parent.parent/"model-cache"/"sam2.1-hiera-tiny"
    name=str(pinned) if (pinned/"config.json").is_file() else "facebook/sam2.1-hiera-tiny"
    p=Sam2VideoProcessor.from_pretrained(name,local_files_only=True)
    model=Sam2VideoModel.from_pretrained(name,local_files_only=True,use_safetensors=True).to(device).eval()
    return p, model

def track(frames, points, labels, reference=None, tracker=None, fast_gpu=False):
    import torch
    p, model = load_tracker() if tracker is None else tracker
    device=next(model.parameters()).device
    session=p.init_video_session(inference_device=device)
    # Reuse only pixel-identical decoded frames. Keep the model's own index
    # contiguous across distinct images, independent of Fusion frame numbers.
    reuse = device.type == "cpu" and os.environ.get("AUTOROTO_REUSE_IDENTICAL","1") != "0"
    previous_img = previous_mask = None
    i = 0
    for img in frames:
        if reuse and previous_img is not None and np.array_equal(img,previous_img):
            yield previous_mask
            continue
        h,w=img.shape[:2]
        amp=torch.autocast(device_type="cuda",dtype=torch.bfloat16) if fast_gpu and device.type=="cuda" else nullcontext()
        with torch.inference_mode(), amp:
            x=p(images=img,return_tensors="pt").pixel_values[0].to(device)
            if i==0:
                if reference is not None:
                    p.add_inputs_to_inference_session(session,0,1,input_masks=reference,original_size=(h,w))
                else:
                    p.add_inputs_to_inference_session(session,0,1,input_points=[[points]],input_labels=[[labels]],original_size=(h,w))
            out=model(inference_session=session,frame=x,frame_idx=i)
            logits=out.pred_masks[0,0].float().cpu().numpy()
            session.processed_frames.pop(i,None)
            mask=(cv2.resize(logits,(w,h))>0).astype(np.uint8)
        result = reference if i==0 and reference is not None else mask
        if reuse:
            previous_img, previous_mask = img.copy(), result
        i += 1
        yield result

class SubjectLost(ValueError):
    pass

def choose_contour(contours, previous):
    shapes = [(cv2.contourArea(c),c) for c in contours]
    shapes = sorted((item for item in shapes if item[0]>=8),key=lambda item:item[0],reverse=True)
    if not shapes:
        raise SubjectLost("Subject lost. Shorten the range or refine the selection.")
    best=shapes[0][1]
    if previous is None or len(shapes)==1:
        return best
    outline=np.rint(previous).astype(np.int32)
    previous_area=cv2.contourArea(outline)
    if previous_area<8:
        return best
    x,y,w,h=cv2.boundingRect(outline)
    if not w or not h:
        return best
    base=np.zeros((h,w),np.uint8)
    shift=np.array([x,y],dtype=np.int32)
    cv2.fillPoly(base,[outline-shift],1)
    nbase=cv2.countNonZero(base)
    if not nbase:
        return best
    scratch=np.zeros_like(base)
    score=0.0
    for area,candidate in shapes:
        if area<previous_area*0.18:
            break
        a,b,cw,ch=cv2.boundingRect(candidate)
        if a>=x+w or a+cw<=x or b>=y+h or b+ch<=y:
            continue
        scratch.fill(0)
        cv2.fillPoly(scratch,[candidate-shift],1)
        shared=cv2.countNonZero(cv2.bitwise_and(base,scratch))
        ratio=shared/(nbase+max(area,shared)-shared)
        if ratio>max(score,0.12):
            best,score=candidate,ratio
    return best

@lru_cache(maxsize=8)
def contour_shift_indices(count):
    indexes=np.arange(count)
    return (indexes[None,:]-indexes[:,None])%count

def polygon(mask,previous=None,count=128):
    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    xy=choose_contour(contours,previous).reshape(-1,2).astype(float)
    xy=np.vstack([xy,xy[0]])
    distance=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]
    u=np.arange(count)*distance[-1]/count
    pts=np.column_stack([np.interp(u,distance,col) for col in xy.T])
    if previous is not None:
        shift=int(np.argmin(np.square(pts[contour_shift_indices(count)]-previous).sum(axis=(1,2))))
        pts=np.roll(pts,shift,axis=0)
    return pts

def simplify_shapes(shapes, detail):
    # Keep one shared set of vertex indices: animated Fusion paths must keep topology.
    samples = np.asarray(shapes, dtype=float)
    n = samples.shape[1]
    if n < 8:
        return shapes
    tolerance_squared = (0.12 + 4.0 * (1.0 - detail / 100.0) ** 2) ** 2
    loop = np.concatenate((samples, samples[:, :1, :]), axis=1)
    anchors = sorted({i * n // 8 for i in range(8)})
    selected = set(anchors)
    pending = list(zip(anchors, anchors[1:] + [n]))
    while pending:
        left, right = pending.pop()
        if right <= left + 1:
            continue
        start = loop[:, left:left+1, :]
        delta = loop[:, right:right+1, :] - start
        interior = loop[:, left+1:right, :] - start
        scale = np.maximum(np.sum(delta * delta, axis=2), 1e-12)
        ratio = np.clip(np.sum(interior * delta, axis=2) / scale, 0, 1)
        error = interior - ratio[..., None] * delta
        error_by_vertex = np.max(np.sum(error * error, axis=2), axis=0)
        worst = int(np.argmax(error_by_vertex))
        if error_by_vertex[worst] > tolerance_squared:
            index = left + 1 + worst
            selected.add(index)
            pending.extend(((left, index), (index, right)))
    return list(samples[:, sorted(selected), :])

def setting(shapes,w,h,start):
    keys=[]
    for i,arr in enumerate(shapes):
        points=','.join('{Linear=true,X=%.7f,Y=%.7f}'%((x+.5)/w-.5,.5-(y+.5)/h) for x,y in arr)
        keys.append('[%d]={%d,Flags={Linear=true,LockedY=true},Value=Polyline{Closed=true,Points={%s}}}'%(start+i,i,points))
    end=start+len(keys)-1
    return """{Tools=ordered(){AutoRoto=MultiPoly{Inputs={
    ["PolyMask1.Level"]=Input{SourceOp="AutoRange",Source="Value"},
    ["PolyMask1.Polyline"]=Input{SourceOp="AutoContour",Source="Value"},
    ClippingMode=Input{Value=FuID{"None"}},
    PolyOrder=Input{Value=ScriptVal{{[0]=1}}},
    ["PolyMask1.Polyline2"]=Input{Disabled=true,Value=Polyline{}},
    MaskWidth=Input{Value=%d},MaskHeight=Input{Value=%d},
    PixelAspect=Input{Value={1,1}},UseFrameFormatSettings=Input{Value=1}},
    PolyMask1=PolyMaskInputs{DrawMode2="InsertAndModify",DrawMode="InsertAndModify"},
    ViewInfo=OperatorInfo{Pos={330,115}}},
    AutoRange=BezierSpline{KeyFrames={[%d]={0,Flags={Linear=true}},[%d]={1,Flags={Linear=true}},[%d]={0,Flags={StepIn=true}}}},
    AutoContour=BezierSpline{KeyFrames={%s}}}}"""%(w,h,start-1,start,end+1,','.join(keys))


def install_mask(value):
    import re
    directory=Path(os.environ["APPDATA"])/"Blackmagic Design/DaVinci Resolve/Support/Fusion/Scripts/Utility"
    target=directory/"AutoRoto.lua"
    # Serialize the generated Fusion constructors as plain Lua tables.
    literal=value.replace("ordered()","")
    literal=re.sub(r'([A-Za-z]+)\{',r'{__ctor="\1",',literal)
    script="""local c=fu:GetCurrentComp()
if not c then return end
local data="""+literal+"""
assert(c:Paste(data),"Open a Fusion composition before importing AutoRoto")
"""
    tmp=target.with_suffix(".lua.tmp")
    tmp.write_text(script,encoding="ascii")
    tmp.replace(target)


