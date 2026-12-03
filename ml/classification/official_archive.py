"""Create a small EuroSAT sample from the authors' official multispectral ZIP."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import random
import re
import struct
import subprocess
from tempfile import TemporaryDirectory
from time import sleep
import zlib
import zipfile

import rasterio
from rasterio.warp import transform_bounds

from ml.classification.eurosat import DOI

URL = "https://zenodo.org/records/7711810/files/EuroSAT_MS.zip?download=1"
SLUGS = dict(AnnualCrop="annual-crop", Forest="forest", HerbaceousVegetation="herbaceous-vegetation",
             Highway="highway", Industrial="industrial", Pasture="pasture", PermanentCrop="permanent-crop",
             Residential="residential", River="river", SeaLake="sea-lake")


def read_range(start, end):
    with TemporaryDirectory() as tmp:
        header, output = Path(tmp) / "headers", Path(tmp) / "payload"
        for attempt in range(4):
            result = subprocess.run(["curl", "-fsSL", "--max-time", "55", "--range", f"{start}-{end}",
                                     "--dump-header", str(header), "--output", str(output),
                                     URL + f"&subset={start}"], capture_output=True, check=False)
            match = re.search(r"content-range:\s*bytes (\d+)-(\d+)/(\d+)", header.read_text(errors="ignore"), re.I) if header.exists() else None
            if result.returncode == 0 and match and (int(match[1]), int(match[2])) == (start, end):
                return output.read_bytes(), int(match[3])
            sleep(1 + attempt * 2)
        raise OSError(f"Archive server did not return byte range {start}-{end}")


class RangeArchive(io.RawIOBase):
    def __init__(self):
        _, self.size = read_range(0, 0)
        self.position = 0
        self.cache_at = max(0, self.size-5_000_000)
        self.cache, _ = read_range(self.cache_at, self.size-1)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = (0, self.position, self.size)[whence] + offset
        return self.position

    def read(self, length=-1):
        start = self.position
        finish = self.size if length < 0 else min(self.size, start + length)
        self.position = finish
        if finish <= start:
            return b""
        return self.cache[start-self.cache_at:finish-self.cache_at] if start >= self.cache_at else read_range(start, finish-1)[0]


def acquire(output, groups=8, group_size=5, workers=10, seed=42):
    output.mkdir(parents=True, exist_ok=True)
    archives = RangeArchive()
    grouped = defaultdict(list)
    with zipfile.ZipFile(archives) as source:
        for entry in sorted(source.infolist(), key=lambda row: row.header_offset):
            path = Path(entry.filename)
            if path.suffix.lower() == ".tif" and path.parent.name in SLUGS:
                grouped[SLUGS[path.parent.name]].append(entry)
    if set(grouped) != set(SLUGS.values()):
        raise ValueError(f"Archive class names differed: {sorted(grouped)}")
    rng = random.Random(seed)
    plan = []
    for label, members in sorted(grouped.items()):
        label_dir = output / label
        label_dir.mkdir(exist_ok=True)
        for group in sorted(rng.sample(range(len(members)//group_size), groups)):
            plan.append((label, members[group*group_size:(group+1)*group_size]))
    print(f"Reading {len(plan)} ranges for {len(plan)*group_size} patches", flush=True)

    def download(group):
        label, entries = group
        files = [output / label / Path(entry.filename).name for entry in entries]
        if not all(file.exists() for file in files):
            start = entries[0].header_offset
            finish = min(archives.size-1, entries[-1].header_offset + entries[-1].compress_size + 512)
            blob, _ = read_range(start, finish)
            for entry, target in zip(entries, files):
                local = entry.header_offset-start
                if blob[local:local+4] != b"PK\x03\x04":
                    raise ValueError("Invalid ZIP local header")
                name, extra = struct.unpack_from("<HH", blob, local+26)
                offset = local+30+name+extra
                compressed = blob[offset:offset+entry.compress_size]
                payload = zlib.decompress(compressed, -15) if entry.compress_type == 8 else compressed
                if len(payload) != entry.file_size or zlib.crc32(payload) != entry.CRC:
                    raise ValueError(f"Checksum mismatch for {entry.filename}")
                target.write_bytes(payload)
        rows = []
        for entry, target in zip(entries, files):
            with rasterio.open(target) as raster:
                bounds = transform_bounds(raster.crs, "EPSG:4326", *raster.bounds)
            rows.append({"id":target.stem,"label":label,"image":target.relative_to(output).as_posix(),
                         "archive_entry":entry.filename,"asset":URL,"bbox":bounds})
        return rows

    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = [row for group in pool.map(download, plan) for row in group]
    data = {"dataset":"EuroSAT-MS", "doi":DOI, "license":"MIT; Copernicus Sentinel data terms apply",
            "seed":seed, "images_per_class":groups*group_size,
            "bands":["B01","B02","B03","B04","B05","B06","B07","B08","B09","B10","B11","B12","B8A"], "items":rows}
    (output / "manifest.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Saved {len(rows)} real EuroSAT patches", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--groups", type=int, default=8)
    parser.add_argument("--group-size", type=int, default=5)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    acquire(**vars(args))
