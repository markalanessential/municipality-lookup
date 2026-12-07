"""Address -> real municipality lookup (free public NYS + Census services, no keys)."""
from __future__ import annotations

import asyncio
import re
import time
from collections import OrderedDict

import httpx

from . import beacon as beacon_mod
from .propclass import describe as describe_class

NYS_GEOHUB = "https://nysgeohub.ny.gov/arcgis/rest/services"
NYS_GEOCODER = f"{NYS_GEOHUB}/Geocoder/NYS_Geocoder/GeocodeServer/findAddressCandidates"
CIVIL = f"{NYS_GEOHUB}/Boundaries/NYS_Civil_Boundaries/MapServer"
PARCELS = f"{NYS_GEOHUB}/Parcels/NYS_Tax_Parcels_Public/FeatureServer/1/query"
CENSUS_ONELINE = "https://geocoding.geo.census.gov/geocoder/geographies/onelineaddress"
CENSUS_COORD = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"
CENSUS_LAYERS = "County Subdivisions,Incorporated Places,Counties"

PARCEL_FIELDS = ("COUNTY_NAME,MUNI_NAME,SWIS,PARCEL_ADDR,PRINT_KEY,SBL,CITYTOWN_NAME,CITYTOWN_SWIS,"
                 "PROP_CLASS,LOC_ST_NBR,LOC_STREET,LOC_UNIT,LOC_ZIP,PRIMARY_OWNER,ROLL_YR,SCHOOL_NAME,"
                 "ACRES,TOTAL_AV,FULL_MARKET_VAL,YR_BLT")

_client: httpx.AsyncClient | None = None


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(8.0, connect=4.0),
            headers={"User-Agent": "municipality-lookup/0.1 (funeral-director death-certificate helper)"},
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            follow_redirects=True,
        )
    return _client


# ---------------------------------------------------------------- tiny TTL cache
_CACHE: OrderedDict[str, tuple[float, dict]] = OrderedDict()
CACHE_TTL = 3600
CACHE_MAX = 500


def cache_get(k):
    v = _CACHE.get(k)
    if v and time.time() - v[0] < CACHE_TTL:
        _CACHE.move_to_end(k)
        return v[1]
    return None


def cache_put(k, val):
    _CACHE[k] = (time.time(), val)
    while len(_CACHE) > CACHE_MAX:
        _CACHE.popitem(last=False)


async def _get_json(url, params, retries=1):
    last = None
    for i in range(retries + 1):
        try:
            r = await client().get(url, params=params)
            r.raise_for_status()
            d = r.json()
            if isinstance(d, dict) and "error" in d and "features" not in d and "candidates" not in d:
                raise RuntimeError(str(d["error"])[:200])
            return d
        except Exception as e:  # noqa: BLE001
            last = e
            await asyncio.sleep(0.15)
    raise last


# ---------------------------------------------------------------- helpers
def norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).strip()


SUFFIX = {"street": "st", "avenue": "ave", "road": "rd", "drive": "dr", "boulevard": "blvd", "lane": "ln",
          "court": "ct", "place": "pl", "north": "n", "south": "s", "east": "e", "west": "w", "route": "rt",
          "highway": "hwy", "circle": "cir", "terrace": "ter", "parkway": "pkwy", "square": "sq"}


def street_key(s: str | None) -> str:
    toks = [SUFFIX.get(t, t) for t in norm(s).split()]
    return " ".join(toks)


def house_number(s: str | None) -> str | None:
    m = re.match(r"\s*(\d+[a-zA-Z]?)\b", s or "")
    return m.group(1).lower() if m else None


def title_muni(name: str, mtype: str) -> str:
    return f"{'City' if mtype == 'city' else 'Town'} of {name}"


def census_geo(d: dict) -> dict:
    """Pull town/village/county names out of a Census geographies payload."""
    g = d.get("geographies", {}) if d else {}
    out = {"county": None, "subdivision": None, "subdivision_type": None, "village": None, "city_place": None, "cdp": None}
    for c in g.get("Counties", [])[:1]:
        out["county"] = c.get("BASENAME")
    for s in g.get("County Subdivisions", [])[:1]:
        out["subdivision"] = s.get("BASENAME")
        nm = (s.get("NAME") or "").lower()
        out["subdivision_type"] = "city" if nm.endswith(" city") else ("town" if nm.endswith(" town") else None)
    for p in g.get("Incorporated Places", []):
        nm = (p.get("NAME") or "").lower()
        if nm.endswith(" village"):
            out["village"] = p.get("BASENAME")
        elif nm.endswith(" city"):
            out["city_place"] = p.get("BASENAME")
        elif "cdp" in nm:
            out["cdp"] = p.get("BASENAME")
    return out


# ---------------------------------------------------------------- geocoding
async def geocode_nys(address: str):
    d = await _get_json(NYS_GEOCODER, {
        "SingleLine": address, "outFields": "Match_addr,Addr_type,Score,City,ZIP,Loc_name",
        "maxLocations": 6, "f": "json", "outSR": 4326})
    cands = []
    for c in d.get("candidates", []):
        a = c.get("attributes", {})
        cands.append({
            "address": c.get("address"), "lat": c["location"]["y"], "lon": c["location"]["x"],
            "score": c.get("score"), "type": a.get("Addr_type"), "source": "NYS ITS Geocoder",
        })
    return cands


async def geocode_census(address: str):
    d = await _get_json(CENSUS_ONELINE, {
        "address": address, "benchmark": "Public_AR_Current", "vintage": "Current_Current",
        "layers": CENSUS_LAYERS, "format": "json"})
    res = []
    for m in d.get("result", {}).get("addressMatches", []):
        res.append({
            "address": m["matchedAddress"].title().replace(", Ny,", ", NY,"),
            "lat": m["coordinates"]["y"], "lon": m["coordinates"]["x"], "score": None,
            "type": "Census", "source": "US Census Geocoder", "census": census_geo(m)})
    return res


def _with_state(a: str) -> str:
    if re.search(r"\b(ny|new york)\b\s*(\d{5})?(-\d{4})?\s*$", a, re.I) or re.search(r",\s*(ny|new york)\b", a, re.I):
        return a
    return a.rstrip(", ") + ", NY"


# ---------------------------------------------------------------- layer queries
def _pt(lat, lon):
    return {"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "returnGeometry": "false", "f": "json"}


async def civil_layer(layer: int, lat, lon):
    p = _pt(lat, lon)
    p["outFields"] = "*"
    d = await _get_json(f"{CIVIL}/{layer}/query", p)
    return [f["attributes"] for f in d.get("features", [])]


async def parcels_at(lat, lon, distance_m: int | None = None):
    p = _pt(lat, lon)
    p["outFields"] = PARCEL_FIELDS
    if distance_m:
        p["distance"] = distance_m
        p["units"] = "esriSRUnit_Meter"
    d = await _get_json(PARCELS, p)
    return [f["attributes"] for f in d.get("features", [])]


async def census_coords(lat, lon):
    d = await _get_json(CENSUS_COORD, {
        "x": lon, "y": lat, "benchmark": "Public_AR_Current", "vintage": "Current_Current",
        "layers": CENSUS_LAYERS, "format": "json"})
    return census_geo(d.get("result", {}))


async def _safe(coro, label, errs):
    try:
        return await coro
    except Exception as e:  # noqa: BLE001
        errs.append(f"{label}: {type(e).__name__}")
        return None


_DIR_SUF = set(SUFFIX.values()) | {"state", "county", "us", "rt", "route", "hwy"}


def _core(s: str | None) -> set[str]:
    return {t for t in street_key(s).split() if t not in _DIR_SUF and not t.isdigit()} or set(street_key(s).split())


def _num_matches(parcel_nbr: str | None, hn: str | None) -> bool:
    """Parcel numbers can be ranges like '213-17' (covers 213..217)."""
    if not parcel_nbr or not hn:
        return False
    pn = parcel_nbr.lower().replace(" ", "")
    if pn == hn:
        return True
    m = re.match(r"^(\d+)-(\d+)$", pn)
    h = re.match(r"^(\d+)", hn)
    if m and h:
        lo, hi, n = m.group(1), m.group(2), int(h.group(1))
        hi_full = int(lo[: len(lo) - len(hi)] + hi) if len(hi) <= len(lo) else int(hi)
        return int(lo) <= n <= hi_full
    return False


def _parcel_match_score(p, hn, sk):
    s = 0
    if _num_matches((p.get("LOC_ST_NBR") or "") or (house_number(p.get("PARCEL_ADDR")) or ""), hn):
        s += 2
    pstreet = p.get("LOC_STREET") or re.sub(r"^\s*[\d-]+\w*\s+", "", p.get("PARCEL_ADDR") or "")
    ic, pc = _core(sk), _core(pstreet)
    if ic and pc and (ic <= pc or pc <= ic):
        s += 2
    return s


def format_parcel(p, input_addr):
    code = p.get("PROP_CLASS")
    return {
        "print_key": p.get("PRINT_KEY"), "sbl": p.get("SBL"), "swis": p.get("SWIS"),
        "swis_municipality": p.get("MUNI_NAME"), "swis_town": p.get("CITYTOWN_NAME"),
        "address": p.get("PARCEL_ADDR"), "owner": p.get("PRIMARY_OWNER"),
        "property_class": code, "property_class_desc": describe_class(code),
        "school_district": p.get("SCHOOL_NAME"), "acres": p.get("ACRES"),
        "year_built": p.get("YR_BLT") or None, "total_assessed_value": p.get("TOTAL_AV"),
        "full_market_value": p.get("FULL_MARKET_VAL"), "roll_year": p.get("ROLL_YR"),
    }


# ---------------------------------------------------------------- main
async def lookup(address: str) -> dict:
    t0 = time.perf_counter()
    address = " ".join((address or "").split())
    if len(address) < 4:
        raise ValueError("Enter a street address (e.g. 105 N Main St, North Syracuse NY)")
    key = norm(address)
    hit = cache_get(key)
    if hit:
        out = dict(hit)
        out["cached"] = True
        out["timings_ms"] = {"total": round((time.perf_counter() - t0) * 1000)}
        return out

    q = _with_state(address)
    errs: list[str] = []
    warnings: list[str] = []
    timings = {}

    # 1) geocode: NYS (address points) first; Census in parallel as fallback / cross-check
    tg = time.perf_counter()
    nys_task = asyncio.create_task(_safe(geocode_nys(q), "NYS geocoder", errs))
    cen_task = asyncio.create_task(_safe(geocode_census(q), "Census geocoder", errs))
    nys = await nys_task or []
    best = None
    hn_in = house_number(address)
    good = [c for c in nys if (c["score"] or 0) >= 80]
    if hn_in:  # prefer candidates that kept the house number
        good = [c for c in good if house_number(c["address"]) == hn_in] or good
    if good:
        best = good[0]
    cen = await cen_task or []
    if not best and cen:
        best = cen[0]
        warnings.append("NYS geocoder had no confident match; used the US Census geocoder.")
    timings["geocode"] = round((time.perf_counter() - tg) * 1000)
    if not best:
        raise LookupError("No match found. Try adding the street number, town and ZIP.")
    if best["source"].startswith("NYS") and best["type"] not in ("PointAddress", "StreetAddress", "Subaddress"):
        warnings.append("Geocode is approximate (street/ZIP level), not an exact address point.")
    elif best["type"] == "StreetAddress":
        warnings.append("Location interpolated along the street (no exact address point) - near a boundary, double-check.")
    lat, lon = best["lat"], best["lon"]
    alternatives = [c for c in (nys + cen) if c is not best and (c["lat"], c["lon"]) != (lat, lon)]
    seen, alts = set(), []
    for c in alternatives:
        k = norm(c["address"])
        if k in seen or k == norm(best["address"]):
            continue
        seen.add(k)
        alts.append({"address": c["address"], "source": c["source"], "score": c["score"]})
    alts = alts[:4]

    # 2) everything that needs lat/lon, in parallel
    tl = time.perf_counter()
    r_city, r_county, r_village, r_parcel, r_cen = await asyncio.gather(
        _safe(civil_layer(6, lat, lon), "NYS boundaries (city/town)", errs),
        _safe(civil_layer(2, lat, lon), "NYS boundaries (county)", errs),
        _safe(civil_layer(7, lat, lon), "NYS boundaries (village)", errs),
        _safe(parcels_at(lat, lon), "NYS tax parcels", errs),
        _safe(census_coords(lat, lon), "Census geographies", errs),
    )
    timings["layers"] = round((time.perf_counter() - tl) * 1000)

    # parcel: pick the one matching the typed house number / street; widen search if needed
    parcel_raw = None
    street_in = re.sub(r"^\s*\d+\w*\s+", "", address.split(",")[0])
    sk = street_key(street_in)
    if r_parcel:
        parcel_raw = r_parcel[0]
        if hn_in and _parcel_match_score(parcel_raw, hn_in, sk) < 3:
            near = await _safe(parcels_at(lat, lon, 100), "NYS tax parcels (nearby)", errs) or []
            ranked = sorted(near, key=lambda p: -_parcel_match_score(p, hn_in, sk))
            if ranked and _parcel_match_score(ranked[0], hn_in, sk) >= 3:
                parcel_raw = ranked[0]
    elif r_parcel is not None and hn_in:
        near = await _safe(parcels_at(lat, lon, 100), "NYS tax parcels (nearby)", errs) or []
        ranked = sorted(near, key=lambda p: -_parcel_match_score(p, hn_in, sk))
        if ranked and _parcel_match_score(ranked[0], hn_in, sk) >= 3:
            parcel_raw = ranked[0]
            warnings.append("Point fell in the street/right-of-way; parcel chosen by address match.")
    parcel_addr_ok = None
    if parcel_raw and hn_in:
        parcel_addr_ok = _parcel_match_score(parcel_raw, hn_in, sk) >= 3
        if not parcel_addr_ok:
            warnings.append(f"Parcel found at that spot is '{parcel_raw.get('PARCEL_ADDR')}', which doesn't match the "
                            "address typed - verify the parcel in Beacon.")

    city_town = (r_city or [None])[0]
    county_b = (r_county or [None])[0]
    village_b = (r_village or [None])[0]

    # --- decide the answer (priority: NYS civil boundaries -> parcel roll -> Census)
    cen_chk = r_cen or (best.get("census") if best.get("census") else None)
    if cen_chk is None and cen:
        cen_chk = cen[0].get("census")

    muni_name = muni_type = swis = None
    basis = []
    if city_town:
        muni_name, muni_type, swis = city_town["NAME"], city_town["MUNI_TYPE"], city_town.get("SWIS")
        basis.append("NYS civil boundaries")
    elif parcel_raw:
        muni_name = parcel_raw.get("CITYTOWN_NAME")
        muni_type = (cen_chk or {}).get("subdivision_type") if cen_chk and norm(cen_chk.get("subdivision")) == norm(muni_name) else "town"
        muni_type = muni_type or "town"
        swis = parcel_raw.get("CITYTOWN_SWIS")
        basis.append("tax parcel roll")
    elif cen_chk and cen_chk["subdivision"]:
        muni_name, muni_type = cen_chk["subdivision"], cen_chk["subdivision_type"] or "town"
        basis.append("Census county subdivision")

    county = None
    if county_b:
        county = county_b["NAME"]
    elif parcel_raw:
        county = parcel_raw.get("COUNTY_NAME")
    elif cen_chk:
        county = cen_chk["county"]

    village_name = None
    if village_b:
        village_name = village_b["NAME"]
    elif parcel_raw and (parcel_raw.get("SWIS") or "")[4:6] not in ("", "00") and \
            norm(parcel_raw.get("MUNI_NAME")) != norm(muni_name):
        village_name = parcel_raw.get("MUNI_NAME")
    elif cen_chk and cen_chk.get("village"):
        village_name = cen_chk["village"]
    in_city = bool(muni_type == "city")

    # --- cross-checks
    checks = []
    if parcel_raw and muni_name:
        pt = norm(parcel_raw.get("CITYTOWN_NAME"))
        ok = pt == norm(muni_name)
        checks.append({"source": "NYS tax parcel roll", "says": f"{parcel_raw.get('CITYTOWN_NAME')} (parcel muni: {parcel_raw.get('MUNI_NAME')})", "agrees": ok})
        if not ok:
            warnings.append("Tax roll municipality differs from the boundary layer - verify in Beacon.")
        pv = bool(village_name)
        pvv = (parcel_raw.get("SWIS") or "")[4:6] not in ("", "00") and norm(parcel_raw.get("MUNI_NAME")) != norm(parcel_raw.get("CITYTOWN_NAME"))
        if pv != pvv:
            warnings.append("Village status differs between boundary layer and tax roll - verify in Beacon.")
            checks[-1]["agrees"] = False
    if cen_chk and cen_chk.get("subdivision"):
        ok = norm(cen_chk["subdivision"]) == norm(muni_name) and \
            (bool(cen_chk.get("village")) == bool(village_name))
        checks.append({"source": "US Census (independent)",
                       "says": f"{cen_chk['subdivision']} {cen_chk['subdivision_type'] or ''}" +
                               (f"; village {cen_chk['village']}" if cen_chk.get("village") else "") +
                               (f"; county {cen_chk['county']}" if cen_chk.get("county") else ""),
                       "agrees": ok})
        if not ok:
            warnings.append("Census disagrees with NYS data (Census boundaries/geocode can lag annexations) - verify in Beacon.")

    if not muni_name:
        raise LookupError("Located the address but couldn't determine its municipality (outside NY?).")

    county_clean = (county or "").replace(" County", "")
    parcel = format_parcel(parcel_raw, address) if parcel_raw else None
    parcels_covered = r_parcel is not None
    if parcel is None:
        warnings.append("No public tax-parcel record for this spot (county may not share parcel data with NYS). "
                        "Municipality is from boundary data - use the Beacon link to confirm.")
    bk = beacon_mod.beacon_for(county_clean, parcel["print_key"] if parcel else None)

    display_muni = title_muni(muni_name, muni_type)
    lines = [
        f"{'City' if muni_type == 'city' else 'Town'}: {muni_name}",
        f"County: {county_clean}",
        f"Inside city limits: {'Yes' if in_city else 'No'}",
        f"Inside village limits: {'Yes - Village of ' + village_name if village_name else 'No'}",
    ]
    cert_text = (f"{display_muni}, {county_clean} County, NY"
                 + (f" (inside Village of {village_name})" if village_name else "")
                 + (" - inside city limits" if in_city else ""))

    out = {
        "input": address,
        "matched_address": best["address"], "lat": round(lat, 6), "lon": round(lon, 6),
        "geocoder": best["source"], "geocode_score": best["score"], "geocode_type": best["type"],
        "county": county_clean,
        "municipality": {"name": muni_name, "type": muni_type, "display": display_muni, "swis": swis},
        "in_city": in_city,
        "village": {"inside": bool(village_name), "name": village_name,
                    "spans_towns": (village_b or {}).get("TOWN") if village_b else None},
        "certificate": {"text": cert_text, "lines": lines},
        "parcel": parcel, "parcel_address_matches_input": parcel_addr_ok,
        "beacon": bk,
        "checks": checks, "warnings": warnings, "alternatives": alts,
        "basis": basis, "source_errors": errs,
        "cached": False,
    }
    timings["total"] = round((time.perf_counter() - t0) * 1000)
    out["timings_ms"] = timings
    if not errs:
        cache_put(key, out)
    return out
