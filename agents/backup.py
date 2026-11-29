import json


def _load_sample(path="data/vendors.json"):
    vendors = json.load(open(path))
    for v in vendors:
        v.setdefault("source", "Sample data")
    return vendors


def _price_part(v, max_price):
    if v.get("price") and max_price:
        return 1 - v["price"] / max_price
    if v.get("price_level"):
        return 1 - (v["price_level"] - 1) / 3
    return 0.5


def rank_backups(category, current_vendor, vendors=None, top_n=3):
    cur = (current_vendor or "").strip().lower()

    def pick(source):
        return [v for v in source
                if v.get("category") == category
                and v.get("name", "").strip().lower() != cur
                and v.get("available", True)]

    pool = pick(vendors or [])
    if not pool:
        pool = pick(_load_sample())
    if not pool:
        return []

    dists = [v["distance_km"] for v in pool if v.get("distance_km") is not None]
    max_dist = max(dists) if dists else 0
    max_price = max([v["price"] for v in pool if v.get("price")] or [0])

    ranked = []
    for v in pool:
        rating = v.get("rating") or 3.5
        d = v.get("distance_km")
        if d is None:
            dist_part = 0.5
        elif max_dist:
            dist_part = 1 - d / max_dist
        else:
            dist_part = 1.0
        score = 0.4 * (rating / 5) + 0.3 * dist_part + 0.3 * _price_part(v, max_price)

        bits = []
        if v.get("rating"):
            bits.append(f"Rating {v['rating']}")
        if d is not None:
            bits.append(f"{d} km away")
        if v.get("price"):
            bits.append(f"Rs.{v['price']}")
        item = dict(v)
        item["score"] = round(score, 3)
        item["reason"] = ", ".join(bits) or "Nearby vendor"
        item.setdefault("phone", "")
        item.setdefault("address", "")
        item.setdefault("maps_url", "")
        ranked.append(item)

    ranked.sort(key=lambda x: x["score"], reverse=True)
    return ranked[:top_n]