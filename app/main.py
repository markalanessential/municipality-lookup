from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import beacon, lookup as lk

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="NY Municipality Lookup", version="0.1.0",
              description="Type a NY address, get the real town/city/village/county + tax parcel info.")


@app.get("/api/lookup")
async def api_lookup(address: str = Query(..., min_length=3, max_length=200)):
    try:
        return await lk.lookup(address)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))


@app.get("/api/beacon")
async def api_beacon():
    """Which counties have a known Beacon site (links only; Beacon is never fetched)."""
    return {"counties": beacon.coverage_table(),
            "note": "Beacon sits behind a bot challenge, so this app only builds links. 'listed' = URL seen in public "
                    "search results; 'reported' = county uses Beacon per NY directories, App name inferred."}


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.on_event("shutdown")
async def _shutdown():
    if lk._client:
        await lk._client.aclose()



@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse(STATIC / "favicon.ico", media_type="image/x-icon")


@app.get("/apple-touch-icon.png", include_in_schema=False)
async def apple_touch_icon():
    return FileResponse(STATIC / "icons" / "apple-touch-icon.png", media_type="image/png")


@app.get("/manifest.webmanifest", include_in_schema=False)
async def web_manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")
