"""Evaluate a multispectral Random Forest with spatially separated blocks."""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
from pyproj import Transformer
import rasterio
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score


def block_split(x: float, y: float, seed: int = 42) -> tuple[str, str]:
    block = 100_000
    padding = 3_000
    group = f"{int(x // block)}:{int(y // block)}"
    if any(min(value % block, block - value % block) < padding for value in (x, y)):
        return group, "buffer"
    digest = hashlib.blake2b(f"{seed}:{group}".encode(), digest_size=4).digest()
    slot = int.from_bytes(digest) % 10
    return group, "test" if slot < 2 else "validation" if slot < 4 else "train"


def features(image):
    values = image.astype("float32") / 10000
    channels = list(values)
    for a, b in ((7, 3), (2, 7), (10, 7), (7, 11)):
        denominator = values[a] + values[b]
        channels.append(np.divide(values[a] - values[b], denominator,
                                  out=np.zeros_like(denominator), where=np.abs(denominator) > 1e-6))
    values = np.stack(channels)
    axes = (1, 2)
    return np.concatenate((values.mean(axis=axes), values.std(axis=axes),
                           np.quantile(values, [0.1, 0.5, 0.9], axis=axes).ravel()))


def train(manifest_path: Path, destination: Path, seed: int = 42):
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    transformer = Transformer.from_crs(4326, 3035, always_xy=True)
    rows = []
    vectors, labels = [], []
    for item in data["items"]:
        west, south, east, north = item["bbox"]
        lon, lat = (west + east) / 2, (south + north) / 2
        group, split = block_split(*transformer.transform(lon, lat), seed)
        entry = dict(item, split=split, block=group, center=[lon, lat])
        rows.append(entry)
        if split == "buffer":
            continue
        with rasterio.open(manifest_path.parent / item["image"]) as source:
            if source.count != 13 or source.crs is None:
                raise ValueError(f"Invalid multispectral GeoTIFF: {item['id']}")
            vectors.append(features(source.read()))
        labels.append((item["label"], split, entry))
    names = sorted({item["label"] for item in rows})
    matrices = {}
    for partition in ("train", "validation", "test"):
        indices = [i for i, row in enumerate(labels) if row[1] == partition]
        if len({labels[i][0] for i in indices}) != len(names):
            raise ValueError(f"The {partition} split lacks a class. Increase --per-class.")
        matrices[partition] = (np.stack([vectors[i] for i in indices]), [labels[i][0] for i in indices])
    best, scores = None, []
    for depth in (12, None):
        candidate = RandomForestClassifier(n_estimators=180, max_depth=depth, class_weight="balanced",
                                           n_jobs=4, random_state=seed)
        candidate.fit(*matrices["train"])
        x, y = matrices["validation"]
        score = float(f1_score(y, candidate.predict(x), average="macro"))
        scores.append({"max_depth": depth, "validation_macro_f1": score})
        if best is None or score > best[0]:
            best = score, candidate
    classifier = best[1]
    x, y = matrices["test"]
    started = perf_counter()
    predictions = classifier.predict(x)
    elapsed = perf_counter() - started
    test_rows = [row[2] for row in labels if row[1] == "test"]
    report = {"dataset": data["dataset"], "source": data["doi"], "model": "Random Forest", "seed": seed,
              "split": "100 km EPSG:3035 cells with a 3 km internal edge buffer",
              "counts": {p: len(matrices[p][1]) for p in matrices}, "buffer": len(rows) - len(labels),
              "blocks": {p: len({row["block"] for row in rows if row["split"] == p}) for p in matrices},
              "accuracy": float(accuracy_score(y, predictions)), "macroF1": float(f1_score(y, predictions, average="macro")),
              "labels": names, "classification": classification_report(y, predictions, labels=names, zero_division=0, output_dict=True),
              "confusion": confusion_matrix(y, predictions, labels=names).tolist(),
              "feature_importance": dict(zip(data["bands"]+["NDVI","NDWI","NDBI","NBR"],
                                              classifier.feature_importances_.reshape(5,-1).sum(0).tolist())),
              "milliseconds_per_patch": elapsed * 1000 / len(x), "patches_per_second": len(x) / elapsed,
              "validation": scores, "failures": [dict(id=r["id"], block=r["block"], center=r["center"],
                                                     expected=truth, predicted=str(pred))
                                                  for r, truth, pred in zip(test_rows, y, predictions) if truth != pred]}
    destination.mkdir(parents=True, exist_ok=True)
    joblib.dump(classifier, destination / "eurosat-rf.joblib", compress=3)
    (destination / "eurosat-metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (destination / "eurosat-manifest.json").write_text(json.dumps(dict(data, items=rows), indent=2), encoding="utf-8")
    print(json.dumps({name: report[name] for name in ("accuracy", "macroF1", "counts", "blocks")}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest_path", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    train(**vars(parser.parse_args()))
