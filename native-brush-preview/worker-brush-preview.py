import argparse, os, shutil, subprocess, sys
from pathlib import Path
from collections import deque
from itertools import chain, islice
from time import perf_counter

def tracking_status(done, total, samples, reused=0):
    label = f"Tracked frame {done}/{total}" + (f" ({reused} reused)" if reused else "")
    if len(samples) < 4:
        return label
    first, last = samples[0], samples[-1]
    elapsed = last - first
    if elapsed < 0.5:
        return label
    fps = (len(samples) - 1) / elapsed
    label += f"  |  {fps:.1f} tracking FPS"
    if done < total:
        seconds = max(0.1, round((total - done) / fps, 1))
        minutes = int(seconds // 60)
        eta = f"{seconds:.1f}s" if not minutes else f"{minutes}m {seconds % 60:04.1f}s"
        label += f"  |  ETA ~{eta}"
    return label

def progress(text):
    sys.__stdout__.write(text + "\n")
    sys.__stdout__.flush()

def tools(name, base):
    for p in (base / "runtime" / (name + ".exe"), base / "runtime" / "bin" / (name + ".exe")):
        if p.is_file():
            return str(p)
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        winget = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet" / "Links" / (name + ".exe")
        if winget.is_file():
            return str(winget)
    raise RuntimeError(f"{name} is missing from AutoRoto runtime and PATH")

def pack_contours(shapes, width, height, work_w, work_h, start, lost=None):
    if not 0 <= start <= 9999999:
        raise ValueError("Invalid timeline start")
    n = len(shapes[0])
    has_loss = lost is not None and any(lost)
    if len(shapes) > 511 or has_loss:
        # Fixed-width ASCII, 18-bit coordinates; a full 1024 x 128 contour
        # fits the existing 1 MiB transport with room to spare.
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        magic = "ARV5" if has_loss else "ARV4"
        header = f"{magic}{width:05d}{height:05d}{start:07d}{len(shapes):04d}{n:03d}"
        def encode18(v):
            q = max(0, min(262143, round(v * 262143)))
            return alphabet[q >> 12] + alphabet[(q >> 6) & 63] + alphabet[q & 63]
        flags = "".join("1" if flag else "0" for flag in lost) if has_loss else ""
        return header + flags + "".join(encode18((x+.5)/work_w) + encode18(1-(y+.5)/work_h)
                                        for frame in shapes for x,y in frame)
    header = f"ARV3{width:05d}{height:05d}{start:07d}{len(shapes):03d}{n:03d}"
    def encode(v):
        return f"{max(0, min(10_000_000, round(v * 10_000_000))):08d}"
    return header + "".join(encode((x+.5)/work_w) + encode(1-(y+.5)/work_h)
                            for frame in shapes for x,y in frame)


def paint_reference(image, frame, on_ready=None):
    """Draw foreground/background prompts on an exact source frame."""
    import tkinter as tk
    from tkinter import ttk
    import cv2
    from time import monotonic

    root = tk.Tk()
    root.title(f"AutoRoto | Paint subject - Fusion frame {frame}")
    root.configure(padx=16, pady=14)
    root.resizable(False, False)
    h, w = image.shape[:2]
    scale = min(1.0, max(1, root.winfo_screenwidth()-80)/w,
                max(1, root.winfo_screenheight()-245)/h)
    dw, dh = max(1, round(w*scale)), max(1, round(h*scale))
    shown = cv2.resize(image,(dw,dh),interpolation=cv2.INTER_AREA)
    picture=tk.PhotoImage(data=f"P6\n{dw} {dh}\n255\n".encode("ascii")+shown.tobytes(),format="PPM")
    ttk.Label(root,text=f"Paint the subject  |  Frame {frame}",font=("Segoe UI", 13, "bold")).pack(anchor="w")
    ttk.Label(root,text="Draw a few strokes inside the subject. No precise outline needed.\nUse Background on anything the AI should leave out.").pack(anchor="w",pady=(3,8))
    toolbar=ttk.Frame(root)
    toolbar.pack(fill="x",pady=(0,8))
    mode=tk.StringVar(root,value="pen")
    for title,key in (("Pen","pen"),("Background","background"),("Eraser","eraser")):
        ttk.Radiobutton(toolbar,text=title,value=key,variable=mode).pack(side="left",padx=(0,10))
    canvas=tk.Canvas(root,width=dw,height=dh,highlightthickness=0,bd=0,cursor="crosshair")
    canvas.pack()
    canvas.create_image(0,0,image=picture,anchor="nw")
    # Keep one sample per small screen-space cell, then bound model prompts per label.
    marks={}
    history=[]
    last=None
    result=None
    step=max(6,round(max(dw,dh)/68))
    notice=tk.StringVar(root,value="Green = keep   |   Red = leave out")
    def draw():
        canvas.delete("hint")
        for x,y,label in marks.values():
            color="#4bffc1" if label else "#ff6d79"
            canvas.create_oval(x-3,y-3,x+3,y+3,fill=color,outline="#18242e",tags="hint")
        go.configure(state=("normal" if any(p[2] for p in marks.values()) else "disabled"))
    def save_history():
        history.append(marks.copy())
        if len(history)>32:
            history.pop(0)
    def undo():
        if history:
            marks.clear()
            marks.update(history.pop())
            draw()
    def clear():
        if marks:
            save_history()
            marks.clear()
            draw()
    def stroke(event, begin=False):
        nonlocal last
        if begin:
            save_history()
            last=None
        if not (0<=event.x<dw and 0<=event.y<dh):
            last=None
            return
        x,y=event.x,event.y
        x0,y0=last or (x,y)
        length=max(1,(max(abs(x-x0),abs(y-y0))+step-1)//step)
        for i in range(length+1):
            a=round(x0+(x-x0)*i/length)
            b=round(y0+(y-y0)*i/length)
            if mode.get()=="eraser":
                for cell,(px,py,_) in list(marks.items()):
                    if (a-px)**2+(b-py)**2<=(step*2)**2:
                        del marks[cell]
            else:
                marks[a//step,b//step]=(a,b,int(mode.get()=="pen"))
        last=(x,y)
        draw()
    def apply():
        nonlocal result
        entries=list(marks.values())
        if not any(p[2] for p in entries):
            return
        selected=[]
        for label in (1,0):
            group=sorted((p for p in entries if p[2]==label),key=lambda p:(p[1],p[0]))
            n=min(len(group),16)
            if n:
                selected.extend(group[min(len(group)-1, int((i+0.5)*len(group)/n))] for i in range(n))
        result=([[x*max(0,w-1)/max(1,dw-1),y*max(0,h-1)/max(1,dh-1)] for x,y,_ in selected],
                [label for _,_,label in selected])
        root.destroy()
    canvas.bind("<ButtonPress-1>",lambda e:stroke(e,True))
    canvas.bind("<B1-Motion>",stroke)
    actions=ttk.Frame(root)
    actions.pack(fill="x",pady=(10,0))
    ttk.Button(actions,text="Undo",command=undo).pack(side="left")
    ttk.Button(actions,text="Clear",command=clear).pack(side="left",padx=(5,0))
    go=ttk.Button(actions,text="Track and create MultiPoly",command=apply,state="disabled")
    go.pack(side="right")
    ttk.Button(actions,text="Cancel",command=root.destroy).pack(side="right",padx=(0,5))
    ttk.Label(root,textvariable=notice).pack(anchor="w",pady=(7,0))
    root.bind("<Escape>",lambda _:root.destroy())
    root.bind("<Control-z>",lambda _:undo())
    root.protocol("WM_DELETE_WINDOW",root.destroy)
    root.attributes("-topmost",True)
    root.lift()
    root.focus_force()
    started=monotonic()
    def heartbeat():
        progress(f"Waiting for subject marks ({int(monotonic()-started)}s) - see AutoRoto Paint")
        root.after(10000,heartbeat)
    heartbeat()
    try:
        if on_ready:
            root.after(0,lambda:on_ready(root,canvas,mode,apply))
        root.mainloop()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--media", type=Path, required=True)
    parser.add_argument("--source-start", type=int, required=True)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--timeline-start", type=int, required=True)
    parser.add_argument("--x", type=float, required=True)
    parser.add_argument("--y", type=float, required=True)
    parser.add_argument("--mask", type=Path)
    parser.add_argument("--polygon")
    parser.add_argument("--result", type=Path, required=True)
    args = parser.parse_args()
    base = Path(__file__).resolve().parent.parent
    os.environ.setdefault("HF_HOME", str(base / "model-cache"))
    sys.stdout = open(os.devnull, "w")
    progress("Checking media and local runtime")
    if not args.media.is_absolute() or not args.media.is_file() or not 1 <= args.count <= 1024 or args.source_start < 0:
        raise ValueError("Choose a local media file, zero-based source frame, and a range of 1â€“1024 frames")
    if not 0 <= args.x <= 1 or not 0 <= args.y <= 1:
        raise ValueError("Selection point must be normalized in the range 0â€“1")
    from engine import SubjectLost, load_tracker, track, polygon, setting, simplify_shapes, tracking_device
    import cv2, json, numpy as np
    device = tracking_device()
    # File paths are passed as arguments, never parsed by a command shell.
    probe = subprocess.run([tools("ffprobe", base), "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height:stream_side_data=rotation",
                            "-of", "json", str(args.media)], capture_output=True, check=True, timeout=30)
    stream = json.loads(probe.stdout)["streams"][0]
    width, height = stream["width"], stream["height"]
    if min(width, height) < 16 or max(width, height) > 16384:
        raise ValueError("Unsupported source dimensions")
    if any(entry.get("rotation", 0) % 360 for entry in stream.get("side_data_list", [])):
        raise ValueError("Rotated metadata: export a baked, unrotated clip first")
    scale = min(1.0, 960 / max(width, height))
    w, h = max(16, round(width * scale)), max(16, round(height * scale))
    mask = None
    reference_offset, detail, fast_gpu = 0, 65, False
    encoded = args.polygon or ""
    allow_gaps = encoded.startswith("@?")
    packed = allow_gaps or encoded.startswith("@!")
    if args.count > 240 and not packed:
        raise ValueError("Add a new AutoRoto One-Click node before tracking more than 240 frames.")
    if packed:
        encoded = "@" + encoded[2:]
    if encoded.startswith("@"):
        options, separator, encoded = encoded[1:].partition("|")
        offset, _, detail_config = options.partition(",")
        detail_text, _, mode = detail_config.partition(",")
        if mode not in ("", "0", "1"):
            raise ValueError("Invalid tracking precision")
        fast_gpu = mode == "1"
        if fast_gpu:
            import torch
            fast_gpu = device.type == "cuda" and torch.cuda.is_bf16_supported(including_emulation=False)
            if not fast_gpu:
                progress("Fast GPU unavailable; using standard precision")
        if not separator or not offset.isascii() or not offset.isdigit() or len(offset) > 3:
            raise ValueError("Invalid reference frame")
        if detail_text:
            if not detail_text.isascii() or not detail_text.isdigit() or len(detail_text) > 3:
                raise ValueError("Invalid contour detail")
            detail = int(detail_text)
            if not 0 <= detail <= 100:
                raise ValueError("Contour detail must be 0 to 100")
        reference_offset = int(offset)
        if not 0 <= reference_offset < args.count or (reference_offset and not encoded):
            raise ValueError("Reference frame must be inside the tracking range and have an outline")
    paint = encoded == "paint"
    if paint and not allow_gaps:
        raise ValueError("Update the AutoRoto node before using Paint")
    marker_points = None
    if encoded.startswith("points:"):
        if not allow_gaps:
            raise ValueError("Update the AutoRoto node before using viewer markers")
        try:
            markers = [tuple(map(float, piece.split(","))) for piece in encoded[7:].split(";")]
            if len(markers) not in (1, 2) or any(
                len(pair) != 2 or not all(0 <= v <= 1 for v in pair) for pair in markers
            ):
                raise ValueError()
            marker_points = [[round(x*(w-1)), round(y*(h-1))] for x,y in markers]
            if len(marker_points) == 2 and marker_points[0] == marker_points[1]:
                raise ValueError()
        except ValueError:
            raise ValueError("Place distinct subject and background markers inside the image") from None
    stroke_labels = None
    if encoded.startswith("strokes:"):
        if not allow_gaps:
            raise ValueError("Invalid native brush request")
        try:
            triples = [tuple(map(float, piece.split(","))) for piece in encoded[8:].split(";")]
            if not 1 <= len(triples) <= 13 or any(
                len(t) != 3 or t[0] not in (0, 1) or not all(0 <= v <= 1 for v in t[1:])
                for t in triples
            ):
                raise ValueError()
            stroke_labels = [int(label) for label, _, _ in triples]
            if 1 not in stroke_labels:
                raise ValueError()
            marker_points = [[round(x*(w-1)), round(y*(h-1))] for _,x,y in triples]
            for i, label in enumerate(stroke_labels):
                if label == 0 and any(other == 1 and marker_points[j] == marker_points[i]
                                      for j, other in enumerate(stroke_labels)):
                    raise ValueError()
        except ValueError:
            raise ValueError("Use separate subject strokes and background markers") from None
    if encoded and not paint and marker_points is None:
        parts = encoded.split(";")
        if not 3 <= len(parts) <= 128 or len(args.polygon) > 4096:
            raise ValueError("Invalid start polygon")
        try:
            coords = [tuple(map(float, piece.split(","))) for piece in parts]
            if any(len(pair) != 2 or not all(0 <= v <= 1 for v in pair) for pair in coords):
                raise ValueError("Invalid start polygon")
        except ValueError:
            raise ValueError("Invalid start polygon") from None
        mask = np.zeros((h,w),np.uint8)
        pts = [(round(px*(w-1)),round(py*(h-1))) for px,py in coords]
        cv2.fillPoly(mask,[np.asarray(pts,np.int32)],1)
        if mask.sum() < 8 or mask.all():
            raise ValueError("Start polygon is too small or covers the entire image")
    elif args.mask:
        if not args.mask.is_absolute() or not args.mask.is_file():
            raise ValueError("Start mask must be a local full-frame PNG")
        raw = cv2.imdecode(np.fromfile(args.mask, np.uint8), cv2.IMREAD_UNCHANGED)
        if raw is None or raw.shape[:2] != (height, width) or (raw.ndim == 3 and raw.shape[2] != 4):
            raise ValueError("Start mask must match original frame dimensions and contain grayscale or alpha")
        if raw.ndim == 3:
            raw = raw[:, :, 3]
        mask = (cv2.resize(raw, (w, h), interpolation=cv2.INTER_NEAREST) > np.iinfo(raw.dtype).max // 2).astype(np.uint8)
        if not mask.any() or mask.all():
            raise ValueError("Start mask is blank or covers the entire image")
    points = [[round(args.x*(w-1)),round(args.y*(h-1))]]
    labels = [1]
    if marker_points is not None:
        points = marker_points
        labels = stroke_labels if stroke_labels is not None else [1, 0][:len(points)]
    if paint:
        progress("Opening Paint at the selected reference frame")
        ref_index = args.source_start + reference_offset
        try:
            ref_frame = subprocess.run(
                [tools("ffmpeg",base),"-v","error","-nostdin","-noautorotate","-i",str(args.media),
                 "-map","0:v:0","-vf",f"trim=start_frame={ref_index},scale={w}:{h}:flags=area",
                 "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=100,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).stdout
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            raise RuntimeError("Could not decode the frame for Paint") from None
        if len(ref_frame) != w*h*3:
            raise RuntimeError("Could not decode the frame for Paint")
        try:
            answer=paint_reference(np.frombuffer(ref_frame,np.uint8).reshape(h,w,3),
                                   args.timeline_start+reference_offset)
        except ImportError:
            raise RuntimeError("Paint needs Tcl/Tk. Repair the AutoRoto Python runtime.") from None
        if answer is None:
            raise ValueError("Paint cancelled")
        points,labels=answer
    # Decode by source frame number, not approximate FPS/timestamp seeking. Never ask Resolve for pixels.
    command = [tools("ffmpeg", base), "-v", "error", "-nostdin", "-noautorotate", "-i", str(args.media),
               "-map", "0:v:0", "-vf", f"trim=start_frame={args.source_start},scale={w}:{h}:flags=area",
               "-fps_mode", "passthrough", "-frames:v", str(args.count), "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    progress(f"Loading {device.type.upper()} tracker")
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as decoder:
        def frames():
            for i in range(args.count):
                if i == 0:
                    progress(f"Decoding first frame of {args.count}")
                buf = decoder.stdout.read(w*h*3)
                if len(buf) != w*h*3:
                    raise RuntimeError("Source ended before the selected range or media could not be decoded")
                yield np.frombuffer(buf,np.uint8).reshape(h,w,3).copy()
        try:
            tracker = load_tracker(device)
            stream_frames = frames()
            prefix = list(islice(stream_frames, reference_offset + 1))
            if len(prefix) != reference_offset + 1:
                raise RuntimeError("Reference frame was not decoded")
            shapes = [None] * args.count
            lost = [False] * args.count
            samples = deque(maxlen=9)
            done = reused = 0
            def pass_track(images, indices, backward=False):
                nonlocal done, reused
                previous = previous_mask = None
                previous_lost = False
                for index, tracked in zip(indices, track(images, points, labels, mask, tracker=tracker, fast_gpu=fast_gpu), strict=True):
                    if backward and index == reference_offset:
                        previous, previous_mask = shapes[index], tracked
                        continue  # The backward pass must initialize at the same seed; count it once.
                    if tracked is previous_mask:
                        shapes[index], lost[index] = previous, previous_lost
                        reused += 1
                    else:
                        try:
                            previous = shapes[index] = polygon(tracked, previous)
                        except SubjectLost as exc:
                            if not allow_gaps or previous is None:
                                # The seed itself must be valid; only later gaps can be reviewed.
                                raise ValueError(str(exc)) from None
                            lost[index] = True
                            shapes[index] = previous  # Editable placeholder, hidden in Fusion.
                    previous_mask, previous_lost = tracked, lost[index]
                    done += 1
                    samples.append(perf_counter())
                    progress(tracking_status(done, args.count, samples, reused))
            pass_track(chain((prefix[-1],), stream_frames), range(reference_offset, args.count))
            if reference_offset:
                pass_track(reversed(prefix), range(reference_offset, -1, -1), backward=True)
            if decoder.wait(timeout=10) or any(shape is None for shape in shapes):
                raise RuntimeError("Video decode or tracking did not complete")
        finally:
            if decoder.poll() is None:
                decoder.kill()
    if reused:
        progress(f"Reused mask on {reused} identical frame(s); checking editable output")
    progress("Preparing editable MultiPoly")
    # Use original frame format; the polygon values are normalized within working resolution.
    before = len(shapes[0])
    shapes = simplify_shapes(shapes, detail)
    progress(f"Preparing MultiPoly: {len(shapes[0])}/{before} points per frame")
    if packed:
        if any(lost):
            progress(f"Review needed: subject lost on {sum(lost)} frame(s)")
        args.result.write_text(pack_contours(shapes,width,height,w,h,args.timeline_start,lost),encoding="ascii")
        return
    payload = setting(shapes,w,h,args.timeline_start)
    payload = payload.replace(f"MaskWidth=Input{{Value={w}}},MaskHeight=Input{{Value={h}}}",
                              f"MaskWidth=Input{{Value={width}}},MaskHeight=Input{{Value={height}}}",1)
    args.result.write_text(payload,encoding="ascii")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Keep status generic on import/library failures; never log source paths or private media.
        if isinstance(exc, (ValueError, RuntimeError)) and exc.__class__ in (ValueError, RuntimeError) and len(str(exc)) <= 160 and "\n" not in str(exc):
            progress("Stopped: " + str(exc))
        else:
            progress("Stopped: local runtime, model or decoder failed")
        sys.exit(1)

