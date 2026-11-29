import math
import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()

UA = {"User-Agent": "EventRescueAgent/1.0 (student project)"}

GOOGLE_QUERIES = {
    "catering": "wedding and event caterers",
    "decor": "event decorators",
    "photography": "wedding photographers",
}
PRICE = {
    "PRICE_LEVEL_INEXPENSIVE": 1, "PRICE_LEVEL_MODERATE": 2,
    "PRICE_LEVEL_EXPENSIVE": 3, "PRICE_LEVEL_VERY_EXPENSIVE": 4,
}
OSM_TAGS = {
    "catering": ['"craft"="caterer"', '"shop"="catering"', '"amenity"="restaurant"'],
    "decor": ['"shop"="florist"', '"shop"="party"', '"shop"="interior_decoration"'],
    "photography": ['"craft"="photographer"', '"shop"="photo"'],
}


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def geocode(place):
    r = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": place, "format": "json", "limit": 1},
        headers=UA, timeout=15,
    )
    r.raise_for_status()
    data = r.json()
    if not data:
        return None
    return float(data[0]["lat"]), float(data[0]["lon"]), data[0].get("display_name", place)


def _maps_url(lat, lon):
    return f"https://www.google.com/maps/search/?api=1&query={lat},{lon}"


def _google(lat, lon, radius_km, key):
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": (
            "places.displayName,places.rating,places.formattedAddress,places.location,"
            "places.nationalPhoneNumber,places.googleMapsUri,places.priceLevel,places.businessStatus"
        ),
    }
    out = []
    for cat, q in GOOGLE_QUERIES.items():
        body = {
            "textQuery": q,
            "maxResultCount": 10,
            "locationBias": {"circle": {
                "center": {"latitude": lat, "longitude": lon},
                "radius": float(min(radius_km * 1000, 50000)),
            }},
        }
        r = requests.post("https://places.googleapis.com/v1/places:searchText",
                          json=body, headers=headers, timeout=20)
        r.raise_for_status()
        for p in r.json().get("places", []):
            if p.get("businessStatus") == "CLOSED_PERMANENTLY":
                continue
            loc = p.get("location", {})
            if "latitude" not in loc:
                continue
            out.append({
                "name": p.get("displayName", {}).get("text", "Unknown"),
                "category": cat,
                "rating": p.get("rating"),
                "price": None,
                "price_level": PRICE.get(p.get("priceLevel")),
                "available": True,
                "phone": p.get("nationalPhoneNumber", ""),
                "address": p.get("formattedAddress", ""),
                "maps_url": p.get("googleMapsUri") or _maps_url(loc["latitude"], loc["longitude"]),
                "lat": loc["latitude"], "lon": loc["longitude"],
                "source": "Google Places",
            })
    return out


def _osm(lat, lon, radius_km):
    out, seen = [], set()
    r_m = int(radius_km * 1000)
    for cat, tags in OSM_TAGS.items():
        found = 0
        for tag in tags:
            q = f"[out:json][timeout:25];nwr[{tag}](around:{r_m},{lat},{lon});out center 25;"
            try:
                resp = requests.post("https://overpass-api.de/api/interpreter",
                                     data={"data": q}, headers=UA, timeout=40)
                resp.raise_for_status()
                elements = resp.json().get("elements", [])
            except Exception:
                continue
            for el in elements:
                t = el.get("tags", {})
                name = t.get("name")
                c = el.get("center") or {}
                elat, elon = el.get("lat", c.get("lat")), el.get("lon", c.get("lon"))
                if not name or elat is None or (cat, name.lower()) in seen:
                    continue
                seen.add((cat, name.lower()))
                found += 1
                addr = ", ".join(x for x in [
                    t.get("addr:housenumber"), t.get("addr:street"),
                    t.get("addr:suburb"), t.get("addr:city")] if x)
                out.append({
                    "name": name, "category": cat, "rating": None, "price": None,
                    "price_level": None, "available": True,
                    "phone": t.get("phone") or t.get("contact:phone") or "",
                    "address": addr, "maps_url": _maps_url(elat, elon),
                    "lat": elat, "lon": elon, "source": "OpenStreetMap",
                })
            time.sleep(1)
            if found >= 4:
                break
    return out


def get_live_vendors(place, radius_km=15):
    place = (place or "").strip()
    if not place:
        return {"vendors": [], "source": "none",
                "note": "Add your event location in the Agenda tab to load nearby vendors."}
    try:
        geo = geocode(place)
    except Exception as e:
        return {"vendors": [], "source": "none",
                "note": f"Could not look up the location ({type(e).__name__}). Check your internet connection."}
    if not geo:
        return {"vendors": [], "source": "none",
                "note": "That location was not found. Try a more specific area or address."}
    lat, lon, label = geo

    vendors, source, note = [], "none", ""
    key = os.getenv("GOOGLE_PLACES_API_KEY")
    if key:
        try:
            vendors, source = _google(lat, lon, radius_km, key), "Google Places"
        except Exception as e:
            note = f"Google Places failed ({type(e).__name__}); used OpenStreetMap instead. "
    if not vendors:
        try:
            vendors, source = _osm(lat, lon, radius_km), "OpenStreetMap"
        except Exception as e:
            note += f"OpenStreetMap failed ({type(e).__name__})."
    for v in vendors:
        v["distance_km"] = round(haversine_km(lat, lon, v["lat"], v["lon"]), 1)
    vendors.sort(key=lambda v: v["distance_km"])
    if not vendors:
        note += " No vendors found nearby, so sample vendors will be used as a backup."
    return {"vendors": vendors, "source": source, "note": note.strip(), "place": label}