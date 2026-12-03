"""Spectral products on scaled surface reflectance, respecting the valid mask."""
import numpy as np

DETAILS = {
    "NDVI": "Vegetation greenness. Saturates in dense canopies and responds to season, soil and atmospheric residuals.",
    "NDWI": "Open-water indicator (green and NIR). Turbid water, wet soil, shadows and built-up pixels may be confused.",
    "NDBI": "Built-up indicator (SWIR1 and NIR). Dry bare soil can produce a similar response.",
    "NBR": "Canopy and burn-sensitive contrast. Moisture and seasonal differences can also shift NBR.",
    "EVI": "Canopy greenness with soil and aerosol corrections. Blue-band noise and small denominators reduce reliability.",
}


def indices(stack):
    blue, green, red, nir, swir1, swir2 = stack
    pairs = {"NDVI": (nir-red, nir+red), "NDWI": (green-nir, green+nir),
             "NDBI": (swir1-nir, swir1+nir), "NBR": (nir-swir2, nir+swir2),
             "EVI": (2.5*(nir-red), nir+6*red-7.5*blue+1)}
    return {key: np.divide(a, b, out=np.full(a.shape, np.nan, dtype="float32"),
                           where=np.isfinite(a) & np.isfinite(b) & (np.abs(b) > 1e-6))
            for key, (a, b) in pairs.items()}


def summary(array):
    valid = array[np.isfinite(array)]
    return {"mean": float(valid.mean()), "p10": float(np.quantile(valid, .1)),
            "p90": float(np.quantile(valid, .9)), "pixels": int(valid.size)} if valid.size else None
