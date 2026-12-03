"""Build the compact CPU corpus from real Sundarbans and Mumbai raster products."""
import argparse
import json
from pathlib import Path
import shutil

import numpy as np
import rasterio
from rasterio.windows import Window, bounds as window_bounds
from rasterio.warp import transform_bounds


def prepare(cache: Path, demo: Path, mumbai: Path, output: Path):
    output.mkdir(parents=True,exist_ok=True)
    metadata=json.loads((demo/"manifest.json").read_text(encoding="utf-8"))
    if metadata["landCoverSource"] != "ESA WorldCover 2021 · reference":
        raise ValueError("Regenerate a reference-only demo before constructing the training corpus")
    with np.load(cache/"before.npz") as data:
        image,valid=data["stack"],data["valid"]
    label_path=demo/"land-cover.tif"
    with rasterio.open(label_path) as labels:
        if valid.shape!=(labels.height,labels.width):
            raise ValueError("Cached reflectance and labels are on different grids")
        targets=labels.read(1)
        h,w=targets.shape
        regions=[
            ("Sundarbans northwest","train",(0,0,w//2-28,h//2-28)),
            ("Sundarbans southwest","train",(0,h//2+28,w//2-28,h-h//2-28)),
            ("Sundarbans southeast","train",(w//2+28,h//2+28,w-w//2-28,h-h//2-28)),
            ("Sundarbans northeast","validation",(w//2+28,0,w-w//2-28,h//2-28)),
        ]
        rows=[]
        targets[~valid]=255
        for place,split,(x,y,width,height) in regions:
            path=output/(place.lower().replace(" ","-")+".npz")
            chip=np.s_[y:y+height,x:x+width]
            np.savez_compressed(path,image=image[(slice(None),)+chip],labels=targets[chip])
            coordinates=transform_bounds(labels.crs,"EPSG:4326",*window_bounds(Window(x,y,width,height),labels.transform))
            rows.append({"site":place,"split":split,"file":path.name,"bounds":coordinates,"scene":metadata["scenes"][0]})
    mumbai_scene=json.loads((mumbai/"Mumbai.json").read_text(encoding="utf-8"))
    shutil.copyfile(mumbai/"Mumbai.npz",output/"mumbai-holdout.npz")
    rows.append({"site":"Mumbai","split":"test","file":"mumbai-holdout.npz","bounds":[72.80,19.03,72.94,19.17],"scene":mumbai_scene})
    provenance={"source":"ESA WorldCover 2021 v200 / Sentinel-2","license":"CC BY 4.0 for WorldCover",
                "split":"Sundarbans training and validation rectangles separated by 1.96 km, Mumbai independent test",
                "sites":rows}
    (output/"manifest.json").write_text(json.dumps(provenance,indent=2),encoding="utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("cache","demo","mumbai","output"):
        parser.add_argument(name,type=Path)
    prepare(**vars(parser.parse_args()))
