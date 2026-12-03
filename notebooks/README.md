# Evaluation notebook entry points

The training commands produce JSON summaries and images in `artifacts/`. Load `eurosat-metrics.json` to inspect the patch-level confusion matrix and test failures with geographic coordinates. Load `segmentation-metrics.json` for the Mumbai confusion matrix, per-class area errors, test-site provenance and actual sliding-window latency. The `*-reference-and-prediction.png` product shows the held-out labels on the left and model predictions on the right.

For exploratory notebooks, use Pandas to normalize the per-class JSON into data frames and map the classification failure coordinates with GeoPandas. Dataset acquisition and training stay in the executable Python modules so the run can be reproduced without a notebook environment.
