# Funeral Buddy

Multi-tool web app for a funeral director's workday (mobile-first PWA, passcode-protected):
* **Municipality Lookup** – legal NY town/city/village for an address (details below).
* **First Call Sheet** – form → the NFSGI first-call sheet as a PDF. Rendered **in the browser** (`app/static/js/fcs-render.js`
  is a port of `generate.py`; the sheet is laid out with the same template/CSS, rasterized at 300 dpi and wrapped in a PDF).
  Case data never leaves the device and is not stored (no localStorage, no cookies, no server calls with case data).
  PDFs are named `First Call - <Surname>.pdf` (title `First Call Sheet - <Full name>`).
* **Digital Checklist** (`/checklist`) – tap list for the NFSGI Case Record Checklist; taps stamp `initials m/d/yy`
  (Caveat, ink #1a2a6c) onto the **original** 2-page form with pdf-lib in the browser (`app/static/js/ck-core.js`,
  `ck-app.js`). Coordinates live in `app/static/checklist/map.js`, generated from the form by
  `tools/build_checklist_map.py` (ruled lines + text boxes). `form.pdf` is the original with the stray filled-in text
  removed from its content stream. Two views: tap list (form shown after "Make PDF") or live preview. Only the
  initials are kept (localStorage). PDFs are named `Checklist - <Surname>.pdf` (title the same).

Add a tool: add a card to `TOOLS` in `app/static/home.html` and a page route in `app/main.py`.

**Passcode:** `PASSCODE_HASH` env var (`python -m app.auth <passcode>` prints the value); login sets a 30-day cookie.
Never commit the passcode or any case data.

# NY Municipality Lookup (the lookup tool)

Type a New York address, get the **real** municipality for a death certificate — e.g. a "North Syracuse, NY"
mailing address that is actually in the **Town of Cicero** (and/or inside the **Village of North Syracuse**).
Also returns county, city-limits flag, tax parcel details (print key / SBL / SWIS / owner / class) and a link
to that county's Schneider Beacon site. Typical response: 0.3–0.6 s.

## Run locally
```bash
cd municipality-lookup
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8077        # open http://127.0.0.1:8077
.venv/bin/python tests/live_check.py              # 23-address live check against the running server
.venv/bin/pip install pytest && .venv/bin/python -m pytest tests/test_helpers.py
```
API: `GET /api/lookup?address=...` (JSON), `GET /api/beacon` (county coverage), `GET /healthz`.

## How it works (all free, public, no API key)
1. **Geocode** – NYS ITS Geocoder (`nysgeohub.ny.gov/.../Geocoder/NYS_Geocoder`, built on NYS Address Points; ~0.2 s)
   with the US Census Geocoder run in parallel as fallback/cross-check.
2. **Boundaries** (point-in-polygon at the geocoded location) – NYS Civil Boundaries: *Cities Towns*, *Villages*, *Counties*.
   This is what decides the Town/City and whether the point is inside an incorporated village (villages that
   straddle towns, like North Syracuse, are resolved by the town polygon).
3. **Parcel** – NYS Tax Parcels Public (2025 roll; 38 counties incl. Onondaga & Oneida). Gives print key, SBL,
   SWIS, owner, property class, school district, values. The parcel is chosen by address match, widening to 100 m
   if the geocoded point lands in the street.
4. **Independent cross-check** – US Census geographies for the same coordinates (different boundary vintage/source).
   If anything disagrees, the UI shows an amber warning instead of silently picking one.
Layers 2–4 run in parallel; results are cached 1 h in memory.

## Beacon links
`beacon.schneidercorp.com` is behind a Cloudflare bot challenge, so the app **never fetches Beacon** – it only builds
links that open in the user's browser: `.../Application.aspx?App=<County>CountyNY&PageType=Search` (+ map link).
A "parcel report (experimental)" deep link (`PageType=Report&KeyValue=<print key>`) is included but **could not be
verified**; the reliable path is to copy the print key (button) into Beacon's parcel-ID search.
See `app/beacon.py` for the county list (status `listed` vs `reported`). Counties without Beacon get an alternate link.

## Limitations
* Parcel data only for counties NYS is allowed to publish (38; e.g. **not** Madison, Herkimer, Jefferson, Franklin…).
  There the municipality still comes from boundaries + Census, but no owner/print key.
* Parcel roll is annual (2025); boundary data can lag annexations. Near a boundary, interpolated geocodes
  (warning shown) can land on the wrong side – confirm in Beacon.
* Beacon URL patterns can't be machine-verified (bot challenge). Verify a link once per county.
* NYS/Census services are free but "as is"; no SLA. For planning/general use – confirm before filing.
* Owner names are public assessment-roll data; deploy behind a login if you don't want it publicly reachable.

## Deploy (not done yet)
`render.yaml` is a Render Blueprint (Python web service, health check `/healthz`). Push the folder to a Git repo, then
Render Dashboard → New → Blueprint. Free plan sleeps when idle; use Starter for always-on.
