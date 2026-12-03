<h1 align="center">EcoSight</h1>
<p align="center"><strong>Satellite imagery and environmental change analysis</strong></p>

<p align="center">
  <a href="https://ecosight-atlas.vercel.app/"><img alt="Open the EcoSight Atlas demo" src="https://img.shields.io/badge/Live%20Demo-Vercel-F97316?style=for-the-badge&amp;logo=vercel&amp;logoColor=white"></a>
  <img alt="Next.js frontend" src="https://img.shields.io/badge/Frontend-Next.js-171717?style=for-the-badge&amp;logo=nextdotjs">
  <img alt="FastAPI backend" src="https://img.shields.io/badge/API-FastAPI-087F75?style=for-the-badge&amp;logo=fastapi&amp;logoColor=white">
  <img alt="PyTorch models" src="https://img.shields.io/badge/ML-PyTorch-C2410C?style=for-the-badge&amp;logo=pytorch&amp;logoColor=white">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-2563EB?style=for-the-badge"></a>
</p>

## Overview

EcoSight helps you compare satellite observations, explore indicators for vegetation and water, and export georeferenced results. The included Sundarbans workspace gives you two real Sentinel-2 observations to explore. You can also search live Sentinel-2 and Landsat catalogs from the browser. [Open EcoSight Atlas](https://ecosight-atlas.vercel.app/)

| 20 December 2021 | 14 December 2025 |
| --- | --- |
| <img src="frontend/public/demo/before.webp" alt="True-color Sentinel-2 image of the Sundarbans from December 2021" width="400"> | <img src="frontend/public/demo/after.webp" alt="True-color Sentinel-2 image of the Sundarbans from December 2025" width="400"> |

*Contains modified Copernicus Sentinel data (2021, 2025), processed by EcoSight.*

## What you can do

- **Compare satellite scenes.** Swipe between acquisition dates, switch map layers, and inspect areas of interest in an interactive MapLibre map.
- **Explore spectral indices.** View NDVI, NDWI, NDBI, NBR, and EVI in charts and map overlays, with area summaries for NDVI gain and loss.
- **Search live catalogs.** Find Sentinel-2 L2A and Landsat 8/9 Collection 2 Level-2 scenes by region, date, and scene cloud cover.
- **Export results.** Download available GeoTIFF rasters, GeoJSON features, and JSON summaries.
- **Run your own analysis locally.** Sign in, choose a bounding box or draw a polygon, and submit a background job for custom processing.
- **Explore the model experiments.** View ESA WorldCover reference layers, compare experimental U-Net outputs, and reproduce the EuroSAT classifier evaluations.

## Technology stack

| Layer | Tools |
| --- | --- |
| Interface | Next.js, React, TypeScript, MapLibre GL JS, ECharts |
| API and jobs | FastAPI, SQLite, local filesystem, optional Redis and Celery |
| Geospatial processing | Rasterio, NumPy, PyProj, Shapely, STAC catalogs |
| Machine learning | PyTorch, scikit-learn |
| Deployment and tests | Vercel, Docker Compose, GitHub Actions, pytest |

## Run locally

Use Python 3.12, Node.js 24, and npm. Clone the repository and open its root folder. Start the API and dashboard in separate terminals.

### 1. Start the API

```sh
python -m venv .venv
```

Activate the virtual environment with `.\.venv\Scripts\Activate.ps1` on Windows PowerShell or `source .venv/bin/activate` on macOS and Linux.

```sh
python -m pip install -r requirements.txt
```

Install PyTorch for your platform. [PyTorch installation guide](https://pytorch.org/get-started/locally/)

| Platform | Command |
| --- | --- |
| Windows and Linux | `python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.7,<3"` |
| macOS | `python -m pip install "torch>=2.7,<3"` |

```sh
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### 2. Start the dashboard

```sh
cd frontend
npm ci
npm run dev
```

Open the dashboard and create a local account to submit an analysis. [Local dashboard](http://localhost:3000/) · [API docs](http://127.0.0.1:8000/docs)

The included Docker Compose stack starts the frontend, API, Redis, and a Celery worker with shared local storage. [Deployment and operations](docs/deployment.md)

## Vercel demo

Deploy the `frontend/` directory as a Next.js project with `ECOSIGHT_HOSTED_DEMO=1` set for the build and runtime. The public demo provides the Sundarbans comparison, reference layers, raster downloads, and live catalog search. Accounts and custom analysis run in the local FastAPI service.

## Reproduce the model evaluations

The EuroSAT pipeline uses spatially separated training, validation, and test cells. The segmentation experiment uses ESA WorldCover labels and evaluates U-Net on a separate Mumbai site.

```sh
python -m ml.classification.official_archive data/eurosat
python -m ml.classification.baseline data/eurosat/manifest.json artifacts
python -m pip install -r requirements-ml.txt
python -m ml.classification.deep artifacts/eurosat-manifest.json data/eurosat artifacts --architecture resnet18 --pretrained
```

The project documents the measured accuracy, data splits, and reproducible segmentation recipe. Seasonal conditions, tides, and cloud cover can influence differences between satellite dates. Confirm model-derived transitions with independent imagery or reference data. [Methods and data](docs/methods.md) · [Project status and results](PROJECT_STATUS.md)

## Repository layout

| Path | Contents |
| --- | --- |
| `frontend/` | Dashboard, map, charts, public catalog endpoint, and demo assets |
| `backend/` | FastAPI, session ownership, job processing, and protected downloads |
| `geospatial/` | Catalog clients, raster processing, indices, and demo generation |
| `ml/` | Classification, segmentation, temporal comparison, and evaluation |
| `artifacts/` | Model weights, dataset manifests, metrics, and example results |
| `infrastructure/` | Docker definitions, monitoring, and MLflow configuration |
| `tests/` | API and geospatial regression tests |

## License and data credits

EcoSight source code is available under the [MIT License](LICENSE).

Third-party datasets and map services follow their own terms. The demo imagery contains modified Copernicus Sentinel data (2021, 2025), accessed via Element 84 Earth Search. [Copernicus data terms](https://dataspace.copernicus.eu/terms-and-conditions) · [Earth Search Sentinel-2 collection](https://github.com/Element84/earth-search/blob/main/docs/collections/sentinel-2-l2a.md)

The demo reference and model evaluations use © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium. EcoSight reprojects the reference raster and reindexes its labels. The WorldCover data are licensed under CC BY 4.0. [ESA WorldCover data access](https://esa-worldcover.org/en/data-access) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

The classifier evaluations use EuroSAT-MS by Patrick Helber and colleagues. The map’s satellite basemap is credited to Esri and its imagery providers in the dashboard. [EuroSAT-MS archive](https://zenodo.org/records/7711810) · [Data provenance](docs/methods.md)
