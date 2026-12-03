# Methods and data

## Data provenance

- EuroSAT-MS by Helber and colleagues contains 27,000 georeferenced optical patches with 13 Sentinel-2 bands. The authors' release lists the MIT license. Copernicus Sentinel data terms also apply. [EuroSAT archive](https://zenodo.org/records/7711810)
- The bundled Sundarbans demonstration uses Copernicus Sentinel-2 acquisitions `S2A_T45QXE_20211220T044214_L2A` and `S2B_T45QXE_20251214T044608_L2A` indexed by Element 84. The map credits both the dated scenes and the Esri visualization basemap. [Earth Search collection](https://github.com/Element84/earth-search/blob/main/docs/collections/sentinel-2-l2a.md)
- ESA WorldCover 2021 v200 provides the weak segmentation labels under CC BY 4.0. Credit ESA WorldCover project, with analysis and label reindexing by EcoSight. [ESA WorldCover access and attribution](https://esa-worldcover.org/en/data-access)
- USGS Landsat 8/9 Collection 2 Level-2 item search and signed COG URLs use Microsoft Planetary Computer. Surface reflectance is scaled by 0.0000275 with a −0.2 offset. [USGS scaling and fill values](https://www.usgs.gov/faqs/how-do-i-use-a-scale-factor-landsat-level-2-science-products) [Planetary Computer documentation](https://planetarycomputer.microsoft.com/docs/)

## Observation and index processing

The raster pipeline chooses the WGS84 UTM zone covering the center of the requested region. It aligns the bands to an explicit grid, uses bilinear resampling for continuous reflectance and nearest-neighbor for categorical QA, masks missing bands and cloud-related flags, and clips polygon requests. Sentinel scale and offsets come from the selected Collection 1 STAC asset. Cloud percentages in search results describe the entire source scene. Clear-pixel percentages in the dashboard describe the analysis grid after masking.

| Index | Formula using surface reflectance | Interpretation limit |
| --- | --- | --- |
| NDVI | (NIR − Red) / (NIR + Red) | Dense canopies can saturate |
| NDWI | (Green − NIR) / (Green + NIR) | Turbidity, shadow, and built-up land can affect water screening |
| NDBI | (SWIR1 − NIR) / (SWIR1 + NIR) | Dry soil can be confused with built-up areas |
| NBR | (NIR − SWIR2) / (NIR + SWIR2) | Vegetation moisture and season also influence the result |
| EVI | 2.5 × (NIR − Red) / (NIR + 6 × Red − 7.5 × Blue + 1) | Blue-band noise and small denominators can amplify errors |

Both temporal scenes share one spatial grid. The NDVI difference product requires clear pixels in both scenes. The change overlay flags an absolute NDVI difference of at least 0.2. The residual registration estimate is a diagnostic. It can be influenced by real changes in the landscape and therefore does not automatically shift the images. Areas use the affine grid axes in metres. Values are local planar estimates.

## Segmentation and change

The U-Net ingests blue, green, red, NIR, SWIR1 and SWIR2 reflectance. It uses spatial flips, brightness jitter, class-weighted cross entropy and soft Dice. The classifier probabilities are blended from overlapping windows and accumulated on disk. Max softmax is an uncalibrated score. It can remain high on new sensors, seasons, or regions where model accuracy falls.

The compact training run uses four non-overlapping Sundarbans rectangles with a 1.96 km gap between them. Three are training regions and the fourth is validation. Mumbai is the separate test site. The test metrics quantify agreement with WorldCover rather than field validation. Classes absent from the test reference have no recall estimate. Mapped changes can reflect tide, seasonal differences, and classification errors. Potential inundation is experimental decision support. Where the data show a greenness anomaly, they do not identify a crop disease or yield effect.

The included checkpoint targets Sentinel-2 on the same 35 m analysis grid. Landsat processing uses the spectral indices. This release does not run cross-sensor U-Net inference or harmonize Sentinel-2 and Landsat pairs.

```sh
python -m geospatial.demodata data/reference --cache data/cache
python -m geospatial.demodata data/training-full --training --site Mumbai
python -m geospatial.segmentation_sample data/cache data/reference data/training-full data/segmentation
python -m ml.segmentation.train configs/unet-cpu.yaml data/segmentation artifacts
python -m geospatial.demodata frontend/public/demo --cache data/cache --model artifacts/unet.pt
```

Use `--device cuda` to enable GPU training with mixed precision. Install `segmentation-models-pytorch` to try `deeplabv3plus` or `segformer` in a copy of the YAML. For classification, `ml.classification.deep --architecture vit --pretrained` prepares a 13-band ViT-B/16. Those optional architectures have no committed measured run.

## Interpret the outputs

- Newly gained modeled water can reflect tide, standing water, a permanent change, or model error. Inspect the acquisition dates and clear pixels before interpreting the result.
- Forest and built-up transitions are model-derived estimates. Confirm events using reliable independent labels, imagery, or official data.
- The timeline shows only dates with actual acquisitions. Its chart connects regional averages from those observations. The line does not interpolate environmental conditions for unobserved dates.
- The Random Forest feature importance is impurity-based and can reflect correlation between inputs. ResNet Grad-CAM illustrates which parts of one held-out patch contribute to the predicted class.
