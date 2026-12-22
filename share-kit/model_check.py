"""Load and exercise the real pinned SAM2 model inside the isolated runtime."""
from pathlib import Path
import hashlib
import os
import sys

MODEL_REPO = "facebook/sam2.1-hiera-tiny"
MODEL_REV = "de431c4043854a71d8101e17995dfe596bf101a5"
PATTERNS = ["config.json","model.safetensors","preprocessor_config.json",
            "processor_config.json","video_preprocessor_config.json"]

def run(path, *, offline=False, device='cuda'):
    os.environ["HF_HOME"] = str(path.parent)
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    # pip packages and model files are the only downloads; model inference is local.
    os.environ["HF_HUB_OFFLINE"] = "1" if offline else "0"
    import torch, torchvision, cv2, numpy as np
    suffix = "+cpu" if device == "cpu" else "+cu130"
    if torch.__version__ != "2.14.1"+suffix or torchvision.__version__ != "0.29.1"+suffix:
        raise RuntimeError("The installed PyTorch wheel is not the expected CPU or CUDA build for this setup.")
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("PyTorch cannot use an NVIDIA GPU. Update the NVIDIA driver or rerun setup in CPU mode.")
    if device == "cpu":
        torch.set_num_threads(min(8,max(1,(os.cpu_count() or 2)//2)))
    print("      Backend:",torch.cuda.get_device_name() if device=="cuda" else "CPU (no CUDA required)",flush=True)
    # This catches unsupported driver/device combinations before model download.
    assert int(torch.tensor([2],device=device).sum().item()) == 2
    from huggingface_hub import snapshot_download
    if not offline:
        snapshot_download(repo_id=MODEL_REPO, revision=MODEL_REV,
                          local_dir=path, allow_patterns=PATTERNS, token=False)
    for f in PATTERNS:
        assert (path/f).is_file() and (path/f).stat().st_size>0, f"Missing SAM2 file: {f}"
    from transformers import Sam2VideoModel, Sam2VideoProcessor
    processor=Sam2VideoProcessor.from_pretrained(path,local_files_only=True)
    model=Sam2VideoModel.from_pretrained(path,local_files_only=True,use_safetensors=True).to(device).eval()
    session=processor.init_video_session(inference_device=device)
    img=np.full((96,160,3),45,np.uint8)
    cv2.circle(img,(75,47),24,(240,80,40),-1)
    reference=np.zeros((96,160),np.uint8)
    cv2.circle(reference,(75,47),24,1,-1)
    with torch.inference_mode():
        inp=processor(images=img,return_tensors="pt").pixel_values[0].to(device)
        processor.add_inputs_to_inference_session(session,0,1,input_masks=reference,original_size=(96,160))
        result=model(inference_session=session,frame=inp,frame_idx=0)
        assert torch.isfinite(result.pred_masks).all().item(), "SAM2 smoke test returned bad pixels."
    print(f"      Real {device.upper()} SAM2 tracking smoke test passed.",flush=True)

if __name__=="__main__":
    run(Path(sys.argv[1]),offline="--offline" in sys.argv[2:],device="cpu" if "--cpu" in sys.argv[2:] else "cuda")
