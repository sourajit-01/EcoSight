"""Datum-aware, bounded reads with one shared metric target grid."""
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from time import sleep
from uuid import uuid4

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.errors import RasterioIOError
from rasterio.features import geometry_mask
from rasterio.shutil import copy
from rasterio.transform import array_bounds, from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds, transform_geom

from geospatial.catalog import SENTINEL, SPECTRAL, sensor_assets, validate_bounds


@dataclass(frozen=True)
class Grid:
    crs: str
    transform: object
    height: int
    width: int

    @property
    def bounds(self):
        return array_bounds(self.height, self.width, self.transform)


def make_grid(bounds, resolution=30, max_pixels=3_000_000):
    w, s, e, n = validate_bounds(bounds)
    if not 10 <= resolution <= 240:
        raise ValueError("Resolution must be 10–240 m")
    zone = min(60, int(((w + e) / 2 + 180) // 6) + 1)
    crs = f"EPSG:{(32600 if (s + n) / 2 >= 0 else 32700) + zone}"
    left, bottom, right, top = transform_bounds("EPSG:4326", crs, w, s, e, n, densify_pts=21)
    width, height = ceil((right - left) / resolution), ceil((top - bottom) / resolution)
    if width * height > max_pixels:
        raise ValueError("Region too large for this resolution. Select a smaller area or coarser resolution.")
    return Grid(crs, from_origin(left, top, resolution, resolution), height, width)


def warp_band(href, grid: Grid, categorical=False):
    for attempt in range(3):
        try:
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="40",
                              GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_VERSION="1.1", VSI_CACHE="FALSE",
                              GDAL_HTTP_MULTIRANGE="SERIAL", GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="NO",
                              CPL_VSIL_CURL_CHUNK_SIZE="262144"):
                with rasterio.open(href, sharing=False) as overview_source:
                    if overview_source.crs is None or overview_source.count < 1:
                        raise ValueError("A georeferenced raster band is required")
                    steps = overview_source.overviews(1)
                    native = abs(overview_source.res[0])
                    if overview_source.crs.is_geographic:
                        native *= 111_000
                    # Maintain detail for the requested grid while avoiding unnecessary full-resolution I/O.
                    suitable = [index for index, factor in enumerate(steps)
                                if not categorical and native * factor <= abs(grid.transform.a)]
                    options = {"overview_level": suitable[-1]} if suitable else {}
                with rasterio.open(href, sharing=False, **options) as source:
                    with WarpedVRT(source, crs=grid.crs, transform=grid.transform, height=grid.height, width=grid.width,
                                   src_nodata=source.nodata if source.nodata is not None else 0,
                                   nodata=0 if categorical else np.nan, dtype="uint16" if categorical else "float32",
                                   resampling=Resampling.nearest if categorical else Resampling.bilinear) as vrt:
                        return vrt.read(1)
        except RasterioIOError:
            if attempt == 2 or not str(href).startswith("https://"):
                raise
            sleep(2 ** attempt)


def scene_stack(scene, grid: Grid, polygon=None):
    bands = {}
    for key, href, scale, offset in sensor_assets(scene):
        array = warp_band(href, grid, categorical=key == "qa")
        bands[key] = array if key == "qa" else array * scale + offset
    qa = bands.pop("qa")
    if scene["collection"] == SENTINEL:
        clear = np.isin(qa, [4, 5, 6, 7, 11])
    else:
        clear = (qa & 0b11111) == 0
    stack = np.stack([bands[key] for key in SPECTRAL]).astype("float32")
    valid = clear & np.isfinite(stack).all(axis=0)
    if polygon is not None:
        projected = transform_geom("EPSG:4326", grid.crs, polygon)
        valid &= geometry_mask([projected], out_shape=valid.shape, transform=grid.transform, invert=True)
    stack[:, ~valid] = np.nan
    return stack, valid


def write_cog(path: Path, array, grid: Grid, nodata, tags=None, categorical=False, descriptions=None):
    image = array if array.ndim == 3 else array[None]
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{uuid4().hex}.tif")
    cog = temp.with_suffix(".cog.tmp")
    try:
        with rasterio.open(temp, "w", driver="GTiff", height=grid.height, width=grid.width,
                           count=image.shape[0], dtype=image.dtype, crs=grid.crs, transform=grid.transform,
                           nodata=nodata, compress="deflate") as target:
            target.write(image)
            if tags:
                target.update_tags(**tags)
            if descriptions:
                for index, name in enumerate(descriptions, 1):
                    target.set_band_description(index, name)
        copy(temp, cog, driver="COG", compress="DEFLATE", blocksize=256,
             overview_resampling="NEAREST" if categorical else "AVERAGE")
        cog.replace(path)
    finally:
        temp.unlink(missing_ok=True)
        cog.unlink(missing_ok=True)
