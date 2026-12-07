"""County -> Schneider Beacon links.

IMPORTANT: beacon.schneidercorp.com sits behind a Cloudflare challenge, so this
app NEVER fetches Beacon. It only builds *links* the funeral director opens in
his own browser. The URL pattern
    https://beacon.schneidercorp.com/Application.aspx?App=<Name>CountyNY&PageType=Search
(and ...&Layer=Parcels&PageType=Map) is the public pattern Beacon uses for NY
counties (seen in public search-engine results for many NY counties).

`status`:
  "listed"  - an indexed Beacon URL for this exact App name was seen in public
              search results, or the county itself links to it.
  "reported"- the NY open-data directory / a city or county site says the county
              uses Beacon, but the exact App name is inferred from the pattern.
  None      - no Beacon site known; `alt` gives another public lookup.
"""
BASE = "https://beacon.schneidercorp.com/Application.aspx"
ADV = "https://beacon.schneidercorp.com/Search/Advanced"

# county name (as NYS data spells it) -> (App name, status)
BEACON = {
    "Allegany": ("AlleganyCountyNY", "listed"),
    "Franklin": ("FranklinCountyNY", "reported"),
    "Fulton": ("FultonCountyNY", "reported"),
    "Hamilton": ("HamiltonCountyNY", "listed"),
    "Herkimer": ("HerkimerCountyNY", "listed"),
    "Lewis": ("LewisCountyNY", "listed"),
    "Madison": ("MadisonCountyNY", "listed"),
    "Oneida": ("OneidaCountyNY", "listed"),
    "Onondaga": ("OnondagaCountyNY", "listed"),
    "Otsego": ("OtsegoCountyNY", "listed"),
    "Putnam": ("PutnamCountyNY", "listed"),
    "Schenectady": ("SchenectadyCountyNY", "listed"),
    "Schoharie": ("SchoharieCountyNY", "reported"),
    "Seneca": ("SenecaCountyNY", "reported"),
    "Steuben": ("SteubenCountyNY", "reported"),
    "Wyoming": ("WyomingCountyNY", "listed"),
}
# Jefferson is published with numeric IDs rather than an App name.
JEFFERSON_URL = "https://beacon.schneidercorp.com/Application.aspx?AppID=1336&LayerID=45587&PageTypeID=1"

# Counties with no (known) Beacon site -> another public lookup / note.
ALT = {
    "Onondaga": ("Onondaga ImageMate (county assessment lookup)", "https://ocfintax.ongov.net/imate/index.aspx"),
    "Madison": ("Madison County ImageMate", "https://property.madisoncounty.ny.gov/"),
    "Oneida": ("Oneida County Tax Parcel Viewer (ArcGIS)", "https://experience.arcgis.com/experience/228579a27118422f85af50361048145b"),
    "Herkimer": ("Herkimer County Real Property Tax Service", "https://application.herkimercounty.org/government/real-property-tax-service/"),
}
# Official statewide (free) parcel viewer fallback for everything else
NYS_PARCEL_INFO = "https://gis.ny.gov/parcels"


def beacon_for(county: str, print_key: str | None = None):
    """Return dict describing Beacon coverage for a county (+ optional parcel deep link)."""
    c = (county or "").replace(" County", "").strip()
    out = {"county": c, "uses_beacon": False, "status": None}
    if c == "Jefferson":
        out.update(uses_beacon=True, status="listed", search_url=JEFFERSON_URL, map_url=JEFFERSON_URL, parcel_url=None)
    elif c in BEACON:
        app, status = BEACON[c]
        out.update(
            uses_beacon=True, status=status,
            search_url=f"{BASE}?App={app}&PageType=Search",
            map_url=f"{BASE}?App={app}&Layer=Parcels&PageType=Map",
            # Experimental: Beacon "Report" pages are keyed by the county's own
            # KeyValue (usually the parcel ID). Not verifiable from here.
            parcel_url=(f"{BASE}?App={app}&Layer=Parcels&PageType=Report&KeyValue={print_key}" if print_key else None),
        )
    else:
        out.update(search_url=ADV, map_url=None, parcel_url=None)
    if c in ALT:
        out["alt_name"], out["alt_url"] = ALT[c]
    elif not out["uses_beacon"]:
        out["alt_name"], out["alt_url"] = ("NYS parcel program: county viewers & data", NYS_PARCEL_INFO)
    return out


def coverage_table():
    rows = []
    for c, (app, st) in sorted(BEACON.items()):
        rows.append({"county": c, "app": app, "status": st, "url": f"{BASE}?App={app}&PageType=Search"})
    rows.append({"county": "Jefferson", "app": "AppID=1336", "status": "listed", "url": JEFFERSON_URL})
    return sorted(rows, key=lambda r: r["county"])
