"""Render transparent previews in an axis-aligned Web Mercator grid."""
from pathlib import Path

import numpy as np
from PIL import Image
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform, transform_bounds

CLASS_NAMES = ("Water", "Trees", "Grassland", "Cropland", "Built-up", "Bare ground", "Wetland", "Snow / ice",
               "Shrubland", "Mangroves", "Moss / lichen")
CLASS_COLORS = ("#32a9f2", "#20bd70", "#a4dc5d", "#e8c576", "#f38c67", "#c39577", "#46d8ce", "#e6f5ff",
                "#b7a947", "#137c53", "#bc86ab")
WORLDCOVER = (80, 10, 30, 40, 50, 60, 90, 70, 20, 95, 100)


def render(path: Path, array, valid, grid, style="rgb"):
    values = array[None] if array.ndim == 2 else array
    bounds = transform_bounds(grid.crs, "EPSG:3857", *grid.bounds, densify_pts=21)
    factor = min(1, 1200 / max(grid.height, grid.width))
    h, w = max(1, round(grid.height * factor)), max(1, round(grid.width * factor))
    affine = from_bounds(*bounds, w, h)
    preview = np.full((values.shape[0], h, w), np.nan, dtype="float32")
    is_categorical = style in ("classes", "change", "greenness")
    for i, band in enumerate(values):
        reproject(np.where(valid, band, np.nan).astype("float32"), preview[i],
                  src_transform=grid.transform, src_crs=grid.crs, src_nodata=np.nan,
                  dst_transform=affine, dst_crs="EPSG:3857", dst_nodata=np.nan,
                  resampling=Resampling.nearest if is_categorical else Resampling.bilinear)
    mask = np.isfinite(preview).all(axis=0)
    safe = np.nan_to_num(preview, nan=0)
    if style == "rgb":
        colored = np.clip(safe * np.array([3.4, 3.55, 3.5])[:, None, None], 0, 1) ** .71
        rgb = np.moveaxis((colored * 255).astype("uint8"), 0, -1)
    elif style == "visual":
        rgb = np.moveaxis(np.clip(safe*.96,0,255).astype("uint8"),0,-1)
    elif style == "classes":
        rgb = np.zeros((h, w, 3), dtype="uint8")
        for code, color in enumerate(CLASS_COLORS):
            rgb[safe[0] == code] = tuple(bytes.fromhex(color[1:]))
    elif style == "change":
        rgb = np.full((h, w, 3), (249, 172, 86), dtype="uint8")
        mask &= safe[0] > 0
    elif style == "greenness":
        rgb = np.full((h, w, 3), (255, 135, 89), dtype="uint8")
        rgb[safe[0] > 0] = (83, 223, 184)
        mask &= safe[0] != 0
    else:
        rgb = np.empty((h, w, 3), dtype="uint8")
        stops = [-1, -.25, 0, .35, .65, 1] if style in ("NDVI", "EVI") else [-1, -.4, 0, .25, .6, 1]
        colors = ((44, 112, 155), (62, 151, 172), (226, 194, 116), (169, 207, 91), (42, 153, 82), (10, 83, 59))
        if style in ("NDWI", "NDBI", "NBR", "delta"):
            colors = ((165, 74, 45), (222, 146, 85), (233, 228, 184), (118, 195, 176), (39, 143, 172), (22, 73, 135))
        for channel, vector in enumerate(zip(*colors)):
            rgb[..., channel] = np.interp(safe[0], stops, vector)
    opacity = np.where(mask, 255, 0).astype("uint8")
    Image.fromarray(np.dstack((rgb, opacity))).save(path, format="WEBP", quality=90)
    l, b, r, t = bounds
    x, y = transform("EPSG:3857", "EPSG:4326", [l, r, r, l], [t, t, b, b])
    return list(map(list, zip(x, y)))
