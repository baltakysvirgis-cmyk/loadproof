"""Find candidate recent clear-cuts in a forest area (helper for picking a demo plot).

Takes the clearest summer scene of year Y1 and of year Y2 over a box, and keeps areas that
were forest (NDVI >= 0.7) then and are bare (NDVI < 0.4) now, both cloud-free per SCL.
Writes plots/candidates.geojson (lon/lat) sorted by area, and a quick-look PNG.

  python scout.py --lon 23.55 --lat 54.75 --km 6 --y1 2025 --y2 2026
"""
import argparse
import json
from pathlib import Path

import numpy as np
from shapely.geometry import Point, mapping, shape
from shapely.ops import transform

import satellite as s

OUT = Path(__file__).parent / "plots"


def best_scene(geom_ll, year, months=("06-01", "09-15")):
    items = s.search(geom_ll, f"{year}-{months[0]}", f"{year}-{months[1]}", max_cloud=10)
    epsg = s.Counter(s.item_epsg(i) for i in items).most_common(1)[0][0]
    items = [i for i in items if s.item_epsg(i) == epsg and shape(i.geometry).contains(geom_ll)]
    items.sort(key=lambda i: i.properties["eo:cloud_cover"])
    return items[:3], epsg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--km", type=float, default=6)
    ap.add_argument("--y1", type=int, default=2025)
    ap.add_argument("--y2", type=int, default=2026)
    a = ap.parse_args()

    import rasterio
    from pyproj import Transformer
    from rasterio.features import shapes

    utm = s.to_crs(Point(a.lon, a.lat), 32634 if a.lon < 24 else 32635)
    box_utm = utm.buffer(a.km * 500, cap_style=3)
    back = Transformer.from_crs(32634 if a.lon < 24 else 32635, 4326, always_xy=True).transform
    box_ll = transform(back, box_utm)

    with rasterio.Env(**s.GDAL_ENV):
        scenes = []
        for y in (a.y1, a.y2):
            cands, epsg = best_scene(box_ll, y)
            grid = s.Grid(box_ll, epsg, pad_m=0)
            best = None
            for it in cands:
                d, ndvi, clear = s.read_scene(it, grid)
                print(f"  {y}: {it.id} clear={clear:.2f}")
                if best is None or clear > best[2]:
                    best = (d, ndvi, clear, it)
            scenes.append((grid, best))

    (g1, (d1, n1, _, _)), (g2, (d2, n2, _, _)) = scenes
    assert g1.epsg == g2.epsg, "scenes in different UTM zones - move the box"
    cut = (n1 >= 0.75) & (n1 - n2 >= 0.25)  # summer after a cut: grass/slash ~0.5, not bare soil
    feats = []
    to_ll = Transformer.from_crs(g1.epsg, 4326, always_xy=True).transform
    for geom, val in shapes(cut.astype("uint8"), mask=cut, transform=g1.transform):
        poly = shape(geom).buffer(10).buffer(-10)  # tidy pixel stair-steps
        ha = poly.area / 10_000
        if 1.0 <= ha <= 15:
            ll = transform(to_ll, poly.simplify(10))
            feats.append({"type": "Feature", "geometry": mapping(ll),
                          "properties": {"area_ha": round(ha, 2), "before": str(d1), "after": str(d2),
                                         "centroid": [round(ll.centroid.x, 5), round(ll.centroid.y, 5)]}})
    feats.sort(key=lambda f: -f["properties"]["area_ha"])
    for i, f in enumerate(feats):
        f["properties"]["rank"] = i + 1
    OUT.mkdir(exist_ok=True)
    (OUT / "candidates.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}),
                                            encoding="utf-8")
    print(f"{len(feats)} candidate cuts between {d1} and {d2}:")
    for f in feats[:10]:
        p = f["properties"]
        print(f"  #{p['rank']}: {p['area_ha']} ha at lon/lat {p['centroid']}")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(15, 5))
    ax[0].imshow(n1, cmap="RdYlGn", vmin=0, vmax=0.9); ax[0].set_title(f"NDVI {d1}")
    ax[1].imshow(n2, cmap="RdYlGn", vmin=0, vmax=0.9); ax[1].set_title(f"NDVI {d2}")
    ax[2].imshow(cut, cmap="Reds"); ax[2].set_title("forest -> bare")
    inv = ~g1.transform
    for f in feats[:10]:
        poly = transform(lambda x, y: (x, y), shape(f["geometry"]))
        utm_poly = s.to_crs(poly, g1.epsg)
        cx, cy = inv * (utm_poly.centroid.x, utm_poly.centroid.y)
        ax[2].annotate(str(f["properties"]["rank"]), (cx, cy), color="blue", fontsize=12, weight="bold")
    for x in ax:
        x.set_axis_off()
    fig.tight_layout()
    fig.savefig(OUT / "candidates.png", dpi=90)
    print(f"Saved {OUT / 'candidates.png'}")


if __name__ == "__main__":
    main()
