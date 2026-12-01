"""
Turn raw Overpass elements into plain records. No database access here, so it is easy to test.

What OSM does NOT say is left as 'unknown'. A general `wheelchair=*` tag is recorded as
evidence for a step-free entrance, marked unverified, with the tag quoted as the source.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.contrib.gis.geos import LineString, MultiPolygon, Point, Polygon

from apps.buildings.models import BuildingCategory, FeatureType
from apps.core.choices import TriState

TRI_MAP = {"yes": TriState.YES, "designated": TriState.YES, "limited": TriState.LIMITED, "no": TriState.NO}


@dataclass
class FeatureRecord:
    feature_type: str
    value_state: str
    source_reference: str
    numeric_value: Decimal | None = None
    unit: str = ""
    text_value: str = ""


@dataclass
class PlaceRecord:
    osm_type: str
    osm_id: int
    name: str
    category: str
    location: Point
    footprint: MultiPolygon | None
    address: str
    website: str
    phone: str
    tags: dict
    features: list[FeatureRecord] = field(default_factory=list)


@dataclass
class EntranceRecord:
    osm_id: int
    location: Point
    is_main: bool
    name: str
    features: list[FeatureRecord] = field(default_factory=list)


@dataclass
class PathRecord:
    osm_type: str
    osm_id: int
    kind: str
    geometry: object
    tags: dict


def normalise_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def categorise(tags: dict) -> str:
    amenity, shop = tags.get("amenity", ""), tags.get("shop", "")
    if amenity == "toilets":
        return BuildingCategory.TOILETS
    if amenity in {"hospital", "clinic", "doctors", "pharmacy"}:
        return BuildingCategory.HOSPITAL
    if amenity in {"university", "college"}:
        return BuildingCategory.UNIVERSITY
    if amenity == "school":
        return BuildingCategory.SCHOOL
    if amenity == "bank":
        return BuildingCategory.BANK
    if amenity == "place_of_worship":
        return BuildingCategory.WORSHIP
    if amenity in {"library", "arts_centre"} or tags.get("tourism") == "museum":
        return BuildingCategory.LIBRARY
    if (amenity in {"townhall", "courthouse", "police", "post_office"} or tags.get("office") == "government"
            or "government" in tags):
        return BuildingCategory.GOVERNMENT
    if amenity == "marketplace" or shop in {"mall", "department_store", "supermarket"}:
        return BuildingCategory.SHOPPING
    if amenity == "bus_station" or tags.get("railway") == "station" or tags.get("public_transport") == "station":
        return BuildingCategory.TRANSPORT
    if tags.get("tourism") == "hotel":
        return BuildingCategory.HOTEL
    if amenity in {"restaurant", "cafe", "fast_food", "bar", "pub", "food_court", "ice_cream"}:
        return BuildingCategory.FOOD
    if shop:
        return BuildingCategory.SHOP
    if tags.get("building") in {"office", "commercial"} or "office" in tags:
        return BuildingCategory.OFFICE
    return BuildingCategory.OTHER


def _ref(el: dict, key: str) -> str:
    return f'{key}={el["tags"][key]} on {el["type"]}/{el["id"]}'


def _tri(el: dict, key: str, feature_type: str) -> FeatureRecord | None:
    value = el.get("tags", {}).get(key, "").strip().lower()
    if value in TRI_MAP:
        return FeatureRecord(feature_type, TRI_MAP[value], _ref(el, key))
    return None


def parse_width_cm(raw: str) -> Decimal | None:
    """OSM width is metres by default ('0.9'); '90 cm' is also seen. Returns centimetres."""
    m = re.fullmatch(r"\s*([0-9]+(?:[.,][0-9]+)?)\s*(cm|m)?\s*", raw or "")
    if not m:
        return None
    try:
        num = Decimal(m.group(1).replace(",", "."))
    except InvalidOperation:
        return None
    cm = num if m.group(2) == "cm" else num * 100
    return cm if Decimal("30") <= cm <= Decimal("1000") else None  # discard implausible values


def place_features(el: dict) -> list[FeatureRecord]:
    tags = el.get("tags", {})
    if tags.get("amenity") == "toilets":
        # On a public toilet, wheelchair=* describes the toilet itself (OSM wiki: Key:wheelchair).
        toilet = _tri(el, "toilets:wheelchair", FeatureType.ACCESSIBLE_TOILET) or \
            _tri(el, "wheelchair", FeatureType.ACCESSIBLE_TOILET)
        entry = _tri(el, "wheelchair", FeatureType.STEP_FREE_ENTRANCE)
        return [f for f in (toilet, entry) if f]
    out = [f for f in (
        _tri(el, "wheelchair", FeatureType.STEP_FREE_ENTRANCE),
        _tri(el, "toilets:wheelchair", FeatureType.ACCESSIBLE_TOILET),
        _tri(el, "ramp:wheelchair", FeatureType.RAMP),
    ) if f]
    desc = el.get("tags", {}).get("wheelchair:description", "").strip()
    if desc:
        for f in out:
            if f.feature_type == FeatureType.STEP_FREE_ENTRANCE:
                f.text_value = desc[:200]
    cap = el.get("tags", {}).get("capacity:disabled", "").strip()
    if cap.isdigit():
        out.append(FeatureRecord(FeatureType.ACCESSIBLE_PARKING, TriState.YES if int(cap) > 0 else TriState.NO,
                                 _ref(el, "capacity:disabled"), numeric_value=Decimal(cap), unit="spaces"))
    return out


def _geometry(el: dict) -> tuple[Point | None, MultiPolygon | None]:
    if el["type"] == "node":
        return Point(el["lon"], el["lat"], srid=4326), None
    coords = [(g["lon"], g["lat"]) for g in el.get("geometry") or [] if g]
    if el["type"] == "way" and len(coords) >= 4 and coords[0] == coords[-1]:
        poly = Polygon(coords, srid=4326)
        if not poly.valid:
            poly = poly.buffer(0)
        if poly.geom_type == "Polygon" and not poly.empty:
            return poly.point_on_surface, MultiPolygon(poly, srid=4326)
    if el["type"] == "way" and len(coords) >= 2:
        return LineString(coords, srid=4326).point_on_surface, None
    b = el.get("bounds")
    if b:
        return Point((b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2, srid=4326), None
    if "center" in el:
        return Point(el["center"]["lon"], el["center"]["lat"], srid=4326), None
    return None, None


def _address(tags: dict) -> str:
    if tags.get("addr:full"):
        return tags["addr:full"][:255]
    street = " ".join(p for p in (tags.get("addr:housenumber", ""), tags.get("addr:street", "")) if p)
    parts = [street, tags.get("addr:place", ""), tags.get("addr:city", "")]
    return ", ".join(p for p in parts if p)[:255]


def _website(tags: dict) -> str:
    for key in ("website", "contact:website", "url"):
        v = tags.get(key, "").strip()
        if v.startswith(("http://", "https://")):
            return v[:300]
    return ""


def transform_place(el: dict) -> PlaceRecord | None:
    tags = el.get("tags") or {}
    name = (tags.get("name") or "").strip()
    if not name and tags.get("amenity") == "toilets":
        name = "Public toilet"  # a label for an unnamed facility, not an invented name
    if not name:
        return None
    location, footprint = _geometry(el)
    if location is None:
        return None
    return PlaceRecord(
        osm_type=el["type"], osm_id=int(el["id"]), name=name[:200], category=categorise(tags),
        location=location, footprint=footprint, address=_address(tags), website=_website(tags),
        phone=(tags.get("phone") or tags.get("contact:phone") or "")[:40], tags=tags,
        features=place_features(el),
    )


def transform_entrance(el: dict) -> EntranceRecord | None:
    if el.get("type") != "node" or "lat" not in el:
        return None
    tags = el.get("tags") or {}
    features = [f for f in (_tri(el, "wheelchair", FeatureType.STEP_FREE_ENTRANCE),
                            _tri(el, "ramp:wheelchair", FeatureType.RAMP)) if f]
    width = parse_width_cm(tags.get("width", ""))
    if width is not None:
        features.append(FeatureRecord(FeatureType.ENTRANCE_WIDTH, TriState.YES, _ref(el, "width"),
                                      numeric_value=width.quantize(Decimal("1")), unit="cm"))
    door = tags.get("door", "")
    auto = tags.get("automatic_door", "")
    if door or auto:
        text = ", ".join(p for p in (door and f"door: {door}", auto and f"automatic: {auto}") if p)
        key = "door" if door else "automatic_door"
        features.append(FeatureRecord(FeatureType.DOOR_TYPE, TriState.UNKNOWN, _ref(el, key), text_value=text))
    kind = tags.get("entrance", "yes")
    label = tags.get("name") or tags.get("ref") or ("Main entrance" if kind == "main" else f"Entrance ({kind})")
    return EntranceRecord(osm_id=int(el["id"]), location=Point(el["lon"], el["lat"], srid=4326),
                          is_main=kind == "main", name=label[:120], features=features)


def transform_path(el: dict) -> PathRecord | None:
    tags = el.get("tags") or {}
    if el["type"] == "node" and "lat" in el:
        kind = "crossing" if tags.get("highway") == "crossing" else "kerb" if "kerb" in tags else None
        return PathRecord("node", int(el["id"]), kind, Point(el["lon"], el["lat"], srid=4326), tags) if kind else None
    if el["type"] == "way":
        kind = tags.get("highway")
        coords = [(g["lon"], g["lat"]) for g in el.get("geometry") or [] if g]
        if kind in {"footway", "pedestrian", "steps"} and len(coords) >= 2:
            return PathRecord("way", int(el["id"]), kind, LineString(coords, srid=4326), tags)
    return None


def transform_elevator(el: dict):
    """A mapped lift (highway=elevator). Usable by wheelchair users unless tagged otherwise."""
    if el.get("type") != "node" or "lat" not in el or el.get("tags", {}).get("highway") != "elevator":
        return None
    tags = el["tags"]
    state = TRI_MAP.get(tags.get("wheelchair", "").lower(), TriState.YES)
    ref = f'highway=elevator on node/{el["id"]}' + (f'; wheelchair={tags["wheelchair"]}' if "wheelchair" in tags else "")
    return Point(el["lon"], el["lat"], srid=4326), FeatureRecord(FeatureType.ELEVATOR, state, ref)
