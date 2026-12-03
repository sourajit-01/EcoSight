"""Bounded requests to fixed public STAC collections."""
from datetime import date
import re
from urllib.parse import urlparse

import requests

EARTH_SEARCH = "https://earth-search.aws.element84.com/v1"
PLANETARY = "https://planetarycomputer.microsoft.com/api"
SENTINEL = "sentinel-2-c1-l2a"
LANDSAT = "landsat-c2-l2"
COLLECTIONS = {SENTINEL, LANDSAT}
SPECTRAL = ("blue", "green", "red", "nir", "swir16", "swir22")
SENTINEL_ASSETS = dict(zip(SPECTRAL, SPECTRAL)) | {"qa": "scl"}
SENTINEL_ASSETS["nir"] = "nir"
LANDSAT_ASSETS = dict(zip(SPECTRAL, ("blue", "green", "red", "nir08", "swir16", "swir22"))) | {"qa": "qa_pixel"}


def validate_bounds(bounds):
    w, s, e, n = bounds
    if not (-180 <= w < e <= 180 and -80 <= s < n <= 84):
        raise ValueError("Expected west, south, east, north within the supported latitude range")
    if e - w > 4 or n - s > 4:
        raise ValueError("Choose a region with each side at most four degrees")
    return bounds


def search(bounds, start, end, max_cloud=35, collection=SENTINEL, limit=20):
    validate_bounds(bounds)
    if collection not in COLLECTIONS:
        raise ValueError("Unsupported collection")
    if date.fromisoformat(start) > date.fromisoformat(end) or not 0 <= max_cloud <= 100:
        raise ValueError("Invalid dates or cloud threshold")
    base = EARTH_SEARCH if collection == SENTINEL else f"{PLANETARY}/stac/v1"
    response = requests.get(f"{base}/search", params={
        "collections": collection, "bbox": ",".join(map(str, bounds)),
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z", "limit": 100,
    }, timeout=25)
    response.raise_for_status()
    scenes = [scene for scene in response.json()["features"]
              if scene["properties"].get("eo:cloud_cover") is not None
              and scene["properties"]["eo:cloud_cover"] <= max_cloud
              and (collection == SENTINEL or scene["properties"].get("platform") in ("landsat-8", "landsat-9"))]
    return sorted(scenes, key=lambda scene: (scene["properties"]["eo:cloud_cover"], scene["id"]))[:limit]


def item(collection, item_id):
    if collection not in COLLECTIONS or not re.fullmatch(r"[A-Za-z0-9_-]{1,180}", item_id):
        raise ValueError("Invalid collection or scene ID")
    base = EARTH_SEARCH if collection == SENTINEL else f"{PLANETARY}/stac/v1"
    response = requests.get(f"{base}/collections/{collection}/items/{item_id}", timeout=25)
    response.raise_for_status()
    return response.json()


def scene_metadata(scene):
    properties = scene["properties"]
    sentinel = scene["collection"] == SENTINEL
    return {"id": scene["id"], "collection": scene["collection"], "date": properties["datetime"][:10],
            "cloud": properties.get("eo:cloud_cover"), "platform": properties.get("platform"),
            "resolution": "10 m native RGB · 20 m SWIR" if sentinel else "30 m native optical",
            "bbox": scene["bbox"][:4], "geometry": scene.get("geometry"),
            "source": "Copernicus Sentinel-2 / Element 84" if sentinel else "USGS Landsat / Microsoft Planetary Computer"}


def sensor_assets(scene):
    sentinel = scene["collection"] == SENTINEL
    names = SENTINEL_ASSETS if sentinel else LANDSAT_ASSETS
    for band, asset_key in names.items():
        asset = scene["assets"].get(asset_key)
        if not asset and asset_key == "nir" and sentinel:
            asset = scene["assets"].get("nir08")
        if not asset:
            raise ValueError(f"Scene has no {asset_key} asset")
        href = asset["href"]
        if href.startswith("s3://"):
            host, _, key = href[5:].partition("/")
            if host != "e84-earth-search-sentinel-data":
                raise ValueError("Unexpected S3 bucket")
            href = f"https://{host}.s3.us-west-2.amazonaws.com/{key}"
        if not sentinel:
            token = requests.get(f"{PLANETARY}/sas/v1/sign", params={"href": href}, timeout=15)
            token.raise_for_status()
            href = token.json()["href"]
        parsed = urlparse(href)
        host = parsed.hostname or ""
        if parsed.scheme != "https" or not host.endswith((".amazonaws.com", ".blob.core.windows.net")):
            raise ValueError("Unexpected raster asset host")
        metadata = (asset.get("raster:bands") or [{}])[0]
        if band == "qa":
            yield band, href, 1.0, 0.0
        else:
            scale = metadata.get("scale", 0.0001 if sentinel else 0.0000275)
            offset = metadata.get("offset", 0.0) if sentinel else -0.2
            yield band, href, scale, offset
