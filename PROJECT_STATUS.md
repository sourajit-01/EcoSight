# EcoSight project status

## Verified local deliverables

- The dashboard ships with two real Sentinel-2 observations of the Sundarbans. It provides map navigation, polygon drawing, acquisition selection, side-by-side swipe, display layers, index charts, regional summaries, a light theme, and GeoTIFF, GeoJSON, and JSON exports.
- The analysis service implements bounded Sentinel-2 and Landsat catalog search, normalized optical bands, cloud masking, georeferenced raster output, authenticated background processing, and per-user ownership of export files. A scene pair uses a shared metric grid with intersected clear pixels.
- The source contains a multispectral Random Forest, a fine-tuned multispectral ResNet-18, and a trained U-Net. The dashboard defaults to ESA WorldCover for the Sundarbans and labels U-Net and modeled changes as experimental. The U-Net checkpoint runs on CPU with disk-backed window blending.
- The production Next.js build and nine local regression tests passed. The browser preview displayed the actual map and measured results, and the comparison slider responded to keyboard input. A separate live test found the public Sentinel-2 acquisition, queued and completed a two-date CPU analysis, ran the U-Net, and fetched the resulting private difference GeoTIFF.

## Measured evaluation

| Model | Held-out data | Results |
| --- | --- | --- |
| Random Forest | 87 EuroSAT-MS patches, 35 geographic cells | 73.56% accuracy, 0.675 macro F1 |
| ResNet-18 initialized from ImageNet | Same 87 EuroSAT-MS patches | 65.52% accuracy, 0.640 macro F1 |
| Six-band U-Net | Mumbai, 191,282 reference-labeled pixels | 0.132 mean IoU, 0.158 mean Dice, 19.70% pixel accuracy |

The classifiers shared 204 training patches and 66 validation patches. Forty-three fell into spatial buffers and were excluded. The U-Net ran 168 training chips and 30 validation chips. Its Mumbai comparison measures agreement with ESA WorldCover labels. Built-up, trees, and several other test classes had zero IoU, so broad transfer claims and operational environmental use are unsupported. A 25-tile held-out CPU run took 2.22 seconds, about 11.24 tiles per second. The repository includes the confusion matrices, per-class scores and area errors, spatial classification failures, a Grad-CAM example, and a reference-versus-prediction image.

The demo analysis found 124.12 km² of pixels with an absolute NDVI difference of at least 0.2 on the common analysis grid. NDVI increased by at least 0.2 across 26.06 km² and decreased by at least 0.2 across 98.05 km². These differences alone cannot confirm forest loss or ecological damage.

## Deployment and remaining scope

The Vercel public demo serves the Sundarbans comparison, demo downloads, and live catalog search. User accounts and custom processing use the local API. [EcoSight Atlas](https://ecosight-atlas.vercel.app/)

This is a runnable local research prototype. The package includes Docker and CI definitions and optional MLflow, Redis/Celery, PostgreSQL/PostGIS for the experiment registry, Prometheus, and Grafana configuration. Docker and hosted services were unavailable for validation. The app's account and job store uses SQLite. Asset storage is on a shared filesystem, and the web map uses georeferenced previews. S3-backed job storage, geographic database querying, a dynamic raster tile server, a production identity provider, distributed throttles, and scheduled processing are future work.

The ViT, DeepLabV3+ and SegFormer entry points have no measured run. The Siamese design is defined in source and has no trained checkpoint, calibrated probability map or test F1. Measured temporal results therefore use spectral differences and U-Net label transitions. The local package does not ship Sentinel-1 ingestion, ONNX export, dataset-upload screens, a persistent external dataset registry, or automated cloud deployment. Live Landsat catalog and raster processing paths have less verification than the bundled Sentinel-2 path.

Tailwind, shadcn/ui, Deck.gl, TorchGeo, Albumentations, Xarray, and Rioxarray were deferred. The frontend uses custom CSS with MapLibre, ECharts, and TanStack Query. PyTorch, Rasterio/GDAL, PyProj and Shapely cover the implemented scientific paths. DVC and MLflow instructions are provided with reproducible manifests and configs.
