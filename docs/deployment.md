# Deployment and operations

## Local services

The default Compose stack keeps the frontend on the local loopback and leaves the API and broker inside the container network. The API and worker share the job directory and local SQLite database. In the Windows environment used to verify this project, Docker was unavailable. The Compose build and optional services require a Docker host for verification.

```sh
docker compose --profile tracking --profile monitoring up --build
```

MLflow is available on port 5000 and Grafana on 3001. Change the demo database and Grafana secrets before deployment. Pass `--tracking http://127.0.0.1:5000` to the segmentation trainer to send parameters, measured scores and artifacts to MLflow. Promote the chosen checkpoint with the registry after reviewing data provenance and evaluation. The serving path is configured with `ECOSIGHT_CHECKPOINT`.

## Public deployment work

Deploy behind TLS with secure cookies, trusted host validation, request size and compute limits, registration abuse controls, account recovery, backup testing and a storage lifecycle. The implemented API limits users to one active analysis, three submissions per hour, and twenty saved results. The local pool limits total queued/running jobs. Public catalog and auth throttles are per-process and should move to a shared store for a scaled deployment. Use a fully qualified deployment origin and forward headers only through a trusted proxy.

Broad-area batch services should co-locate processing with provider buckets. The current API limits individual jobs to 3 million grid cells. Raster previews are georeferenced WebP served by authenticated routes. Cloud Optimized GeoTIFFs remain available for analysis and future tile-server integration.

## Data versioning

```sh
git init
dvc init
dvc add data/eurosat data/segmentation
dvc remote add -d datasets s3://YOUR-BUCKET/ecosight
dvc push
```

Use the dataset manifests and hashed inputs to reproduce artifacts. The command uses an operator-owned storage destination. No cloud bucket is provisioned by this repository.
