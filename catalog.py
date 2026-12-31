"""Verified product details for the public Valencia catalogue only."""
import csv
from pathlib import Path

DETAILS = Path(__file__).with_name("catalog.csv")


def _sku(item):
    return item.get("shop_url"), item.get("volume_ml"), item.get("container")


def enrich_catalog(rows):
    products = {}
    with DETAILS.open(encoding="utf-8", newline="") as file:
        for p in csv.DictReader(file):
            volume = p.pop("volume_ml")
            sku = p.pop("shop_url"), int(volume) if volume else None, p.pop("container") or None
            # Non-rating sources can differ by bottle size.
            if not p["rating"]:
                p.pop("source")
            products[sku] = p
    for row in rows:
        if row.get("badge") != "shop" or row.get("source") not in {"cervezasonline", "estucerveza"}:
            continue
        # A single card can list multiple SKUs. Every one must have the same verified details.
        product = products.get(_sku(row))
        if not product or row.get("name") != product["name"]:
            continue
        if any(products.get(_sku(item)) != product for item in row.get("servings", [])):
            continue
        if (row.get("match_via") or row.get("untappd_blocked") or row.get("url") != row["shop_url"]
                or row.get("group_key") != row.get("beer_key")):
            continue
        if row.get("brewery") and row["brewery"] != product["brewery"]:
            continue
        abv = float(product["abv"]) if product["abv"] else None
        if row.get("abv") is not None and row["abv"] != abv:
            continue
        if row.get("style") and not row.get("style_inferred") and row["style"] != product["style"]:
            continue
        if product["brewery"]:
            row["brewery"] = product["brewery"]
        if product["style"]:
            row.update(style=product["style"], style_group=product["style_group"])
            row.pop("style_inferred", None)
        if abv is not None:
            row["abv"] = abv
        if product["rating"] and row.get("rating") is None:
            row.update(rating=float(product["rating"]), rating_at=product["rating_at"],
                       rating_url=product["source"])
