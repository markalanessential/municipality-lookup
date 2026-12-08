from pathlib import Path

from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import auth, beacon, lookup as lk

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="Funeral Buddy", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None,
              description="Funeral director toolkit: municipality lookup, first call sheet.")
app.middleware("http")(auth.gate)


@app.get("/login", include_in_schema=False)
async def login_page(request: Request):
    return auth.login_page(request)


@app.post("/login", include_in_schema=False)
async def login_submit(request: Request):
    body = (await request.body())[:2048].decode("utf-8", "ignore")
    return auth.login_submit(request, (parse_qs(body).get("passcode") or [""])[0])


@app.post("/logout", include_in_schema=False)
async def logout():
    return auth.logout()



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


NOSTORE = {"Cache-Control": "no-store"}


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(STATIC / "home.html", headers=NOSTORE)


@app.get("/lookup", include_in_schema=False)
async def lookup_page():
    return FileResponse(STATIC / "lookup.html", headers=NOSTORE)


@app.get("/first-call", include_in_schema=False)
async def first_call_page():
    return FileResponse(STATIC / "first-call.html", headers=NOSTORE)
