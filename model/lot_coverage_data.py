"""Lot coverage for single family parcels: how much of each lot the buildings take up.

Used by scripts/calibrate_adu_lots.py. Pure Python (no GIS libraries, which the
submission environment leaves out): parcels and building footprints are read as
GeoJSON in WGS84, areas use a local equirectangular projection, and each footprint is
assigned to the parcel containing its centroid through a grid index.

Raw files come from sources.d/adu_lots.toml. Only county aggregates leave this module.
"""

from __future__ import annotations

import gzip
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Iterator

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON_EQUATOR = 111_320.0
SQFT_PER_M2 = 10.763_910_4
CELL_DEG = 0.002   # grid cell, about 200 m

SUBURBS = {"42017": "bucks", "42029": "chester", "42045": "delaware", "42091": "montgomery"}


def ring_area_centroid(ring: list, cos_lat: float) -> tuple[float, float, float]:
    """Signed area (sq ft) and centroid (lon, lat) of one ring, shoelace formula."""
    a = cx = cy = 0.0
    x0, y0 = ring[0]
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        # Coordinates relative to the first vertex keep the products small.
        u1, v1, u2, v2 = x1 - x0, y1 - y0, x2 - x0, y2 - y0
        cross = u1 * v2 - u2 * v1
        a += cross
        cx += (u1 + u2) * cross
        cy += (v1 + v2) * cross
    if a == 0:
        return 0.0, x0, y0
    scale = M_PER_DEG_LON_EQUATOR * cos_lat * M_PER_DEG_LAT * SQFT_PER_M2
    return a / 2 * scale, x0 + cx / (3 * a), y0 + cy / (3 * a)


def polygons(geometry: dict) -> list[list]:
    """A Polygon or MultiPolygon as a list of polygons (each a list of rings), without
    empty or degenerate rings."""
    if geometry is None:
        return []
    if geometry["type"] == "Polygon":
        polys = [geometry["coordinates"]]
    elif geometry["type"] == "MultiPolygon":
        polys = geometry["coordinates"]
    else:
        return []
    return [rings for rings in polys if rings and len(rings[0]) >= 4]


def area_sqft(polys: list[list], cos_lat: float) -> float:
    """Outer rings minus holes."""
    total = 0.0
    for rings in polys:
        outer = abs(ring_area_centroid(rings[0], cos_lat)[0])
        holes = sum(abs(ring_area_centroid(r, cos_lat)[0]) for r in rings[1:])
        total += outer - holes
    return total


def inside(lon: float, lat: float, polys: list[list]) -> bool:
    """Even-odd ray casting over every ring, so holes count as outside."""
    hit = False
    for rings in polys:
        for ring in rings:
            j = len(ring) - 1
            for i in range(len(ring)):
                xi, yi = ring[i]
                xj, yj = ring[j]
                if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                    hit = not hit
                j = i
    return hit


def read_parcels(county: str) -> list[dict]:
    """Parcel polygons with their properties from the paged GeoJSON download."""
    out = []
    for page in sorted((RAW / f"adu_parcels_{county}").glob("page_*.geojson")):
        for f in json.loads(page.read_text(encoding="utf-8"))["features"]:
            polys = polygons(f["geometry"])
            if polys:
                out.append({"props": f["properties"], "polys": polys})
    return out


def read_footprints(bbox: tuple[float, float, float, float]) -> Iterator[tuple[float, float, list]]:
    """(centroid lon, centroid lat, polygons) for every footprint whose first vertex is in bbox."""
    west, south, east, north = bbox
    for path in sorted((RAW / "adu_footprints_ms").glob("*.csv.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as lines:
            for line in lines:
                f = json.loads(line)
                polys = polygons(f["geometry"])
                if not polys:
                    continue
                lon, lat = polys[0][0][0]
                if west <= lon <= east and south <= lat <= north:
                    yield lon, lat, polys


def cells(west: float, south: float, east: float, north: float) -> Iterator[tuple[int, int]]:
    for i in range(math.floor(west / CELL_DEG), math.floor(east / CELL_DEG) + 1):
        for j in range(math.floor(south / CELL_DEG), math.floor(north / CELL_DEG) + 1):
            yield i, j


def bbox_of(polys: list[list]) -> tuple[float, float, float, float]:
    xs = [x for rings in polys for x, _ in rings[0]]
    ys = [y for rings in polys for _, y in rings[0]]
    return min(xs), min(ys), max(xs), max(ys)


def measure(county: str) -> list[dict]:
    """One row per parcel: area, number and total area of footprints, largest footprint.

    A footprint that covers the centroids of two or more parcels (attached rowhouses and
    twins, which footprint data merges into one outline) is split equally among them;
    any other footprint goes to the parcel that contains its centroid.
    """
    parcels = read_parcels(county)
    boxes = [bbox_of(p["polys"]) for p in parcels]
    west = min(b[0] for b in boxes); south = min(b[1] for b in boxes)
    east = max(b[2] for b in boxes); north = max(b[3] for b in boxes)
    cos_lat = math.cos(math.radians((south + north) / 2))
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    for k, b in enumerate(boxes):
        for c in cells(*b):
            grid[c].append(k)
    # Parcel centroids (of the largest polygon), indexed by cell.
    centroids = []
    by_centroid: dict[tuple[int, int], list[int]] = defaultdict(list)
    for k, p in enumerate(parcels):
        main = max(p["polys"], key=lambda rings: abs(ring_area_centroid(rings[0], cos_lat)[0]))
        _, x, y = ring_area_centroid(main[0], cos_lat)
        centroids.append((x, y))
        by_centroid[(math.floor(x / CELL_DEG), math.floor(y / CELL_DEG))].append(k)
    rows = [{"props": p["props"], "area": area_sqft(p["polys"], cos_lat),
             "buildings": 0, "footprint": 0.0, "largest": 0.0, "shared": False}
            for p in parcels]

    def add(k: int, fa: float, shared: bool) -> None:
        r = rows[k]
        r["buildings"] += 1
        r["footprint"] += fa
        r["largest"] = max(r["largest"], fa)
        r["shared"] = r["shared"] or shared

    for _, _, polys in read_footprints((west, south, east, north)):
        fa, cx, cy = ring_area_centroid(polys[0][0], cos_lat)
        fa = abs(fa)
        fb = bbox_of(polys)
        covered = [k for c in cells(*fb) for k in by_centroid.get(c, ())
                   if fb[0] <= centroids[k][0] <= fb[2] and fb[1] <= centroids[k][1] <= fb[3]
                   and inside(*centroids[k], polys)]
        if len(covered) >= 2:
            for k in covered:
                add(k, fa / len(covered), True)
            continue
        cell = (math.floor(cx / CELL_DEG), math.floor(cy / CELL_DEG))
        for k in grid.get(cell, ()):
            b = boxes[k]
            if b[0] <= cx <= b[2] and b[1] <= cy <= b[3] and inside(cx, cy, parcels[k]["polys"]):
                add(k, fa, False)
                break
    return rows
