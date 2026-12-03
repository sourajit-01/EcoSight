"""Blended batched sliding-window inference with optional disk-backed scores."""
from itertools import islice, product
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import torch

from ml.segmentation.models import build_model, normalize


def starts(length, size, stride):
    last = max(0, length-size)
    return sorted(set([*range(0,last+1,stride),last]))


@torch.inference_mode()
def predict(model, data, valid, classes, tile=128, overlap=32, batch=8, device="cpu", scratch=None):
    if not (0 <= overlap < tile and tile >= 16 and batch >= 1):
        raise ValueError("Invalid tile, overlap, or batch")
    if device == "cpu":
        torch.set_num_threads(min(torch.get_num_threads(), 4))
    channels, h, w = data.shape
    ph, pw = max(tile, h), max(tile, w)
    data = np.pad(data, ((0,0),(0,ph-h),(0,pw-w)), constant_values=np.nan)
    positions = iter(product(starts(ph,tile,tile-overlap),starts(pw,tile,tile-overlap)))
    taper = np.maximum(.025,np.hanning(tile)).astype("float32")
    weight = (taper[:,None]*taper[None,:])[None]
    model = model.to(device).eval()
    started = perf_counter()
    processed = 0
    mask = np.full((h,w),255,dtype="uint8")
    confidence = np.full((h,w),np.nan,dtype="float32")
    with TemporaryDirectory(dir=scratch) as temp:
        scores = np.memmap(Path(temp)/"scores.bin",mode="w+",dtype="float32",shape=(classes,ph,pw))
        try:
            while coords := list(islice(positions,batch)):
                samples = np.stack([data[:,y:y+tile,x:x+tile] for y,x in coords])
                batch_tensor = torch.from_numpy(normalize(samples)).to(device)
                output = model(batch_tensor).softmax(1).cpu().numpy()
                for (y,x), probabilities in zip(coords,output):
                    scores[:,y:y+tile,x:x+tile] += probabilities*weight
                processed += len(coords)
            for y in range(0,h,128):
                stop = min(h,y+128)
                block = scores[:,y:stop,:w]
                denominator = block.sum(0)
                good = valid[y:stop] & (denominator>0)
                mask[y:stop][good] = block.argmax(0)[good]
                confidence[y:stop][good] = block.max(0)[good] / denominator[good]
                del block
        finally:
            scores._mmap.close()
    elapsed = perf_counter()-started
    return mask, confidence, {"tiles":processed,"seconds":elapsed,"tiles_per_second":processed/elapsed,
                              "milliseconds_per_tile":elapsed*1000/processed}


def predict_checkpoint(data, valid, checkpoint_path, device="cpu", tile=128, overlap=32, batch=8):
    checkpoint = torch.load(checkpoint_path,map_location="cpu",weights_only=True)
    model = build_model(checkpoint["architecture"],checkpoint["classes"])
    model.load_state_dict(checkpoint["model"])
    return predict(model,data,valid,checkpoint["classes"],tile,overlap,batch,device)
