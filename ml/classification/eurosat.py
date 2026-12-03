"""Download a reproducible sample from the EuroSAT multispectral STAC mirror."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
from time import sleep
from urllib.parse import urljoin
from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen

ROOT = "https://data.source.coop/nlebovits/eurosat-ms/catalog.json"
DOI = "https://doi.org/10.5281/zenodo.7711810"


def fetch(url: str) -> bytes:
    for attempt in range(4):
        try:
            request = Request(url, headers={"User-Agent": "EcoSight/0.1", "Accept-Encoding": "gzip"})
            with urlopen(request, timeout=24) as response:
                payload = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    import gzip
                    payload = gzip.decompress(payload)
                return payload
        except (OSError, URLError) as error:
            if attempt == 3 or isinstance(error, HTTPError) and error.code == 404:
                raise
            sleep(1 + attempt * 2)


def acquire(output: Path, per_class: int, seed: int, workers: int):
    output.mkdir(parents=True, exist_ok=True)
    randomizer = random.Random(seed)
    catalog = json.loads(fetch(ROOT))
    plan = []
    collections = sorted(urljoin(ROOT, link["href"]) for link in catalog["links"] if link["rel"] == "child")
    with ThreadPoolExecutor(max_workers=min(workers, len(collections))) as pool:
        payloads = list(pool.map(fetch, collections))
    for collection_url, payload in zip(collections, payloads):
        collection = json.loads(payload)
        items = sorted(x["href"] for x in collection["links"] if x["rel"] == "item")
        if len(items) < per_class:
            raise ValueError(f"{collection['id']} contains only {len(items)} patches")
        for item in randomizer.sample(items, per_class):
            plan.append((collection["id"], urljoin(collection_url, item)))

    def download(task):
        label, url = task
        item_id = Path(url).stem
        target = output / label / f"{item_id}.tif"
        sidecar = target.with_suffix(".json")
        if target.exists() and sidecar.exists():
            return json.loads(sidecar.read_text(encoding="utf-8"))
        item = json.loads(fetch(url))
        asset = next(a for a in item["assets"].values() if a["href"].lower().endswith((".tif", ".tiff")))
        href = urljoin(url, asset["href"])
        if not href.startswith("https://"):
            raise ValueError("Expected an HTTPS GeoTIFF")
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(fetch(href))
        entry = {"id": item["id"], "label": label, "image": target.relative_to(output).as_posix(),
                 "stac_item": url, "asset": href, "bbox": item["bbox"]}
        sidecar.write_text(json.dumps(entry), encoding="utf-8")
        return entry

    print(f"Fetching {len(plan)} sample patches", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(download, plan))
    manifest = {"dataset": "EuroSAT-MS", "doi": DOI, "license": "MIT; Copernicus Sentinel data terms apply",
                "seed": seed, "bands": ["B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08",
                                        "B09", "B10", "B11", "B12", "B08A"], "items": rows}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Downloaded {len(rows)} patches to {output}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--per-class", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=12)
    acquire(**vars(parser.parse_args()))
