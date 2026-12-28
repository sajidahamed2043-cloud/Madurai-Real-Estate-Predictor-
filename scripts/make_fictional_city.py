"""Generate a deterministic fictional demonstration pack into a new directory."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import random

from city_training.pack import LOCAL_FIELDS, PARCEL_FIELDS


def generate(destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    manifest = {"city_id": "sundara_demo", "name": "Sundara Demo (fictional)",
        "data_basis": "synthetic", "as_of_date": "2026-01-01", "source": "fictional_demo_v1"}
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    names = ["Fictional Grove", "Fictional Ridge", "Fictional Meadow", "Fictional Creek", "Fictional Vale"]
    zones = ["core", "developed", "developing", "peripheral", "developing"]
    rng = random.Random(42)
    with (destination / "localities.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(LOCAL_FIELDS)
        for i, name in enumerate(names):
            writer.writerow([name, 11 + i * .01, 77 + i * .01, zones[i]])
    with (destination / "parcels.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(PARCEL_FIELDS)
        for i, name in enumerate(names):
            for j in range(32):
                key = hashlib.sha256(f"fictional:{i}:{j}".encode()).hexdigest()[:16]
                area = 800 + j * 35 + rng.randrange(40)
                road = 18 + (j % 7) * 2
                lat = round(11 + i * .01 + j * .00003, 6)
                lon = round(77 + i * .01 + (j % 9) * .00005, 6)
                land = "commercial" if j % 4 == 0 else "residential"
                price = round(1800 + i * 350 + road * 24 + area * .12
                              + (400 if land == "commercial" else 0) + rng.uniform(-90, 90), 2)
                writer.writerow([key, name, lat, lon, area, road, land, price])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination")
    generate(parser.parse_args().destination)
