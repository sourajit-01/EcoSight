"""Prepare real, attributable demonstration data and compact model training chips."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import shapes
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_geom

from geospatial.catalog import SENTINEL, scene_metadata, search
from geospatial.indices import DETAILS, indices, summary
from geospatial.visuals import CLASS_NAMES, WORLDCOVER, render
from ml.change_detection.change import residual_offset, semantic_change, spectral_change
from ml.preprocessing.raster import make_grid, scene_stack, warp_band, write_cog

BOUNDS = [88.54, 21.84, 88.87, 22.12]
WORLDCOVER_ROOT = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map"
AREAS = {"Sundarbans": BOUNDS, "Kolkata": [88.22, 22.42, 88.54, 22.72],
         "Bengaluru": [77.46, 12.82, 77.77, 13.13], "Delhi": [76.98, 28.42, 77.34, 28.76],
         "Mumbai": [72.72, 18.94, 73.04, 19.25], "Asansol": [86.80, 23.60, 87.15, 23.81]}


def scene_at(bounds, start, end, scene_file=None):
    if scene_file and scene_file.exists():
        candidates = json.loads(scene_file.read_text(encoding="utf-8"))["features"]
    else:
        candidates = search(bounds, start, end, max_cloud=38, limit=40)
    w, s, e, n = bounds
    from shapely.geometry import box, shape
    region = box(w, s, e, n)
    candidates = [scene for scene in candidates if shape(scene["geometry"]).covers(region)]
    if not candidates:
        raise ValueError(f"No scene fully covers region in {start} to {end}")
    return min(candidates, key=lambda scene: scene["properties"]["eo:cloud_cover"])


def worldcover(grid, bounds):
    west, south, east, north = bounds
    rows, cols = range(int(south // 3) * 3, int(north // 3) * 3 + 1, 3), range(int(west // 3) * 3, int(east // 3) * 3 + 1, 3)
    labels = np.full((grid.height, grid.width), 255, dtype="uint8")
    for y in rows:
        for x in cols:
            tile = f"{'N' if y >= 0 else 'S'}{abs(y):02d}{'E' if x >= 0 else 'W'}{abs(x):03d}"
            source = f"{WORLDCOVER_ROOT}/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
            values = warp_band(source, grid, categorical=True)
            for label, code in enumerate(WORLDCOVER):
                labels[values == code] = label
    return labels


def get_stack(scene, grid, cache, name):
    path = cache / f"{name}.npz"
    cache.mkdir(parents=True, exist_ok=True)
    if path.exists():
        with np.load(path) as data:
            if data["stack"].shape[1:] == (grid.height, grid.width) and str(data["scene"]) == scene["id"]:
                return data["stack"], data["valid"]
    stack, valid = scene_stack(scene, grid)
    np.savez_compressed(path, stack=stack, valid=valid, scene=scene["id"])
    return stack, valid


def export_labels(path, values, grid, valid, title):
    features = []
    for geometry, code in shapes(values.astype("uint8"), mask=valid, transform=grid.transform):
        if len(features) >= 15_000:
            raise ValueError("Too many polygons for the GeoJSON export")
        features.append({"type": "Feature", "geometry": transform_geom(grid.crs, "EPSG:4326", geometry, precision=6),
                         "properties": {"class": CLASS_NAMES[int(code)]}})
    path.write_text(json.dumps({"type": "FeatureCollection", "name": title, "features": features}),
                    encoding="utf-8")


def build_demo(output, cache, model=None):
    output.mkdir(parents=True, exist_ok=True)
    grid = make_grid(BOUNDS, 35)
    source_scenes = [scene_at(BOUNDS, a, b, cache / f"sentinel-{key}.json") for key, a, b in
                     (("first", "2021-06-01", "2021-12-31"), ("last", "2025-12-01", "2026-02-28"))]
    result = {"region": "Sundarbans, India", "bbox": BOUNDS, "resolution": 35, "indexDetails": DETAILS,
              "scenes": [], "areas": AREAS, "regionArea": grid.height * grid.width * .001225,
              "attribution": "Copernicus Sentinel-2 data via Element 84 Earth Search",
              "limitation": "Optical comparisons can reflect tide, season, sensor response, or residual cloud."}
    stacks, masks, measurements = [], [], []
    for position, scene in enumerate(source_scenes):
        key = "before" if position == 0 else "after"
        stack, valid = get_stack(scene, grid, cache, key)
        metric = indices(stack)
        coords = render(output / f"{key}.webp", stack[[2, 1, 0]], valid, grid)
        for index_name, index in metric.items():
            render(output / f"{key}-{index_name}.webp", index, valid, grid, index_name)
        tags = {"source": scene["id"], "units": "surface reflectance or index ratio"}
        write_cog(output / f"{key}-indices.tif", np.stack(list(metric.values())), grid, np.nan, tags, descriptions=list(metric))
        result["scenes"].append(dict(scene_metadata(scene), key=key, coordinates=coords,
                                     stats={name: summary(value) for name, value in metric.items()},
                                     validPercent=float(valid.mean() * 100)))
        stacks.append(stack)
        masks.append(valid)
        measurements.append(metric)
    both = masks[0] & masks[1]
    pixel_area = abs(grid.transform.a * grid.transform.e) / 1e6
    delta, change_mask, change_report = spectral_change(measurements[0]["NDVI"],measurements[1]["NDVI"],pixel_area)
    render(output / "change.webp", np.where(change_mask, delta, 0), both, grid, "greenness")
    write_cog(output / "ndvi-delta.tif", delta, grid, np.nan, {"threshold": "0.2", "kind": "NDVI difference"})
    result["change"] = change_report
    result["registrationDiagnostic"] = residual_offset(stacks[0][2],stacks[1][2],both)
    if model and model.exists():
        from ml.inference.sliding import predict_checkpoint
        labels, confidence, performance = predict_checkpoint(stacks[1], masks[1], model)
        prior, _, _ = predict_checkpoint(stacks[0], masks[0], model)
        comparable, transitions, areas = semantic_change(prior,labels,pixel_area)
        transition_tags = {"source":"Experimental U-Net estimates","dates":"/".join(row["date"] for row in result["scenes"])}
        for name, mask in transitions.items():
            render(output/(name+".webp"),mask.astype("uint8"),comparable,grid,"change")
            write_cog(output/(name+".tif"),np.where(comparable,mask,255).astype("uint8"),grid,255,
                      transition_tags,categorical=True)
        result["semanticChanges"] = areas
        valid = masks[1]
        result["landCoverSource"] = "EcoSight U-Net · WorldCover-trained estimates"
        result["segmentationPerformance"] = performance
        render(output / "confidence.webp", confidence, valid, grid, "NDVI")
        write_cog(output / "confidence.tif", confidence, grid, np.nan)
        baseline = worldcover(grid, BOUNDS)
        reference_valid = baseline != 255
        reference_source = "ESA WorldCover 2021 · reference"
        render(output/"worldcover.webp",baseline,reference_valid,grid,"classes")
        write_cog(output/"worldcover.tif",baseline,grid,255,{"source":reference_source},categorical=True)
        result["referenceCoverSource"]=reference_source
        result["referenceCover"]=cover_summary(baseline,reference_valid,pixel_area)
    else:
        labels = worldcover(grid, BOUNDS)
        valid = labels != 255
        result["landCoverSource"] = "ESA WorldCover 2021 · reference"
    render(output / "land-cover.webp", labels, valid, grid, "classes")
    write_cog(output / "land-cover.tif", labels, grid, 255, {"source": result["landCoverSource"]}, categorical=True)
    result["landCover"] = cover_summary(labels,valid,pixel_area)
    try:
        export_labels(output / "land-cover.geojson", labels, grid, valid, result["landCoverSource"])
    except ValueError:
        result["landCoverGeojson"] = False
    else:
        result["landCoverGeojson"] = True
    (output / "manifest.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def cover_summary(labels,valid,pixel_area):
    return [{"id":code,"name":name,"area":float(((labels==code)&valid).sum()*pixel_area),
             "percent":float(((labels==code)&valid).sum()/max(1,valid.sum())*100)}
            for code,name in enumerate(CLASS_NAMES)]


def prepare_training(output, only=None):
    output.mkdir(parents=True, exist_ok=True)
    locations = (
        ("Kolkata", "train", [88.30, 22.48, 88.44, 22.57]),
        ("Delhi", "train", [77.08, 28.50, 77.21, 28.61]),
        ("Bengaluru", "train", [77.53, 12.91, 77.68, 13.03]),
        ("Mumbai", "validation", [72.80, 19.03, 72.94, 19.17]),
        ("Sundarbans", "test", BOUNDS),
    )
    def prepare(location):
        name, partition, bounds = location
        grid = make_grid(bounds, 35)
        path = output / f"{name}.npz"
        if not path.exists():
            try:
                scene = scene_at(bounds, "2021-11-01", "2022-02-28")
            except ValueError:
                scene = scene_at(bounds, "2020-12-01", "2021-06-30")
            print(f"{name}: {scene['id']}", flush=True)
            stack, valid = get_stack(scene, grid, output / "cache", name)
            labels = worldcover(grid, bounds)
            labels[~valid] = 255
            np.savez_compressed(path, image=stack, labels=labels)
            metadata = scene_metadata(scene)
            path.with_suffix(".json").write_text(json.dumps(metadata), encoding="utf-8")
        return {"site": name, "split": partition, "file": path.name, "bounds": bounds,
                "scene": json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))}
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(prepare,[location for location in locations if not only or location[0]==only]))
    (output / "manifest.json").write_text(json.dumps({"source": "ESA WorldCover 2021 v200 / Sentinel-2",
                                                      "license": "CC BY 4.0 for WorldCover", "sites": rows}, indent=2),
                                           encoding="utf-8")


def build_context(output,cache):
    """Provide a dated map context around the analysis extent."""
    grid=make_grid([88.21,21.72,89.02,22.24],70)
    scenes=[scene_at(BOUNDS,a,b,cache/f"sentinel-{key}.json") for key,a,b in
            (("first","2021-06-01","2021-12-31"),("last","2025-12-01","2026-02-28"))]
    coordinates={}
    for key,scene in zip(("before","after"),scenes):
        href=scene["assets"]["visual"]["href"]
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_TIMEOUT="45",GDAL_HTTP_MAX_RETRY="3",
                          GDAL_HTTP_MULTIRANGE="SERIAL",CPL_VSIL_CURL_CHUNK_SIZE="262144"):
            with rasterio.open(href,overview_level=1) as source:
                with WarpedVRT(source,crs=grid.crs,transform=grid.transform,width=grid.width,height=grid.height,
                               src_nodata=0,nodata=0,resampling=Resampling.bilinear) as vrt:
                    image=vrt.read([1,2,3])
        coordinates[key]=render(output/f"{key}-context.webp",image,image.max(axis=0)>0,grid,"visual")
    (output/"context.json").write_text(json.dumps(coordinates),encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--training", action="store_true")
    parser.add_argument("--site",choices=["Kolkata","Delhi","Bengaluru","Mumbai","Sundarbans"])
    parser.add_argument("--context", action="store_true")
    args = parser.parse_args()
    if args.training:
        prepare_training(args.output,args.site)
    elif args.context:
        build_context(args.output,args.cache or args.output/"cache")
    else:
        build_demo(args.output, args.cache or args.output / "cache", args.model)
