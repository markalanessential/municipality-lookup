from pathlib import Path

from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import auth, beacon, contract_needs, fcs_parse, gemini, lookup as lk, obit, uploads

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


@app.post("/api/first-call/parse", include_in_schema=False)
async def first_call_parse(request: Request):
    """Pasted call text -> First Call Sheet fields (Gemini). Nothing is stored or logged."""
    if not gemini.allowed(auth._ip(request)):
        return JSONResponse({"detail": "Too many requests this hour. Try again later."}, status_code=429)
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Bad request")
    text = str(body.get("text", "")).strip() if isinstance(body, dict) else ""
    try:
        images = uploads.decode_images(body.get("images") if isinstance(body, dict) else None)
    except uploads.UploadError as e:
        return JSONResponse({"detail": str(e)}, status_code=400)
    if len(text) < 5 and not images:
        raise HTTPException(400, "Paste the call text or add a photo first.")
    if len(text) > 8000:
        raise HTTPException(400, "That text is too long.")
    try:
        fields = await fcs_parse.parse_call(text, images)
    except gemini.AIError as e:
        return JSONResponse({"detail": str(e)}, status_code=e.status)
    return JSONResponse({"fields": fields}, headers={"Cache-Control": "no-store"})


def _no_store_json(content, status=200):
    return JSONResponse(content, status_code=status, headers={"Cache-Control": "no-store"})


@app.post("/api/obituary", include_in_schema=False)
async def obituary_api(request: Request):
    """Notes -> obituary (or revise a previous one). Nothing is stored or logged."""
    if not gemini.allowed(auth._ip(request)):
        return _no_store_json({"detail": "Too many requests this hour. Try again later."}, 429)
    try:
        b = await request.json()
        assert isinstance(b, dict)
    except Exception:
        raise HTTPException(400, "Bad request")
    g = lambda k, n: str(b.get(k) or "").strip()[:n]
    notes, previous, instruction = g("notes", 20000), g("previous", 20000), g("instruction", 2000)
    try:
        images = uploads.decode_images(b.get("images"))
    except uploads.UploadError as e:
        return _no_store_json({"detail": str(e)}, 400)
    if not notes and not images and not (previous and instruction):
        raise HTTPException(400, "Paste the family notes, or add a photo of the notes or obituary, first.")
    try:
        text = await obit.write(notes, g("tone", 20), g("length", 60), g("extra", 2000), previous, instruction, images)
    except gemini.AIError as e:
        return _no_store_json({"detail": str(e)}, e.status)
    if not text:
        return _no_store_json({"detail": "The AI returned an empty result. Try again."}, 502)
    return _no_store_json({"obituary": text})




@app.post("/api/contract-needs/autofill", include_in_schema=False)
async def contract_needs_autofill(request: Request):
    """Checklist PDFs, schedule/folder photos, screenshots -> Contract Needs case(s). Nothing is stored or logged."""
    if not gemini.allowed(auth._ip(request)):
        return _no_store_json({"detail": "Too many requests this hour. Try again later."}, 429)
    try:
        body = await request.json()
        assert isinstance(body, dict)
    except Exception:
        raise HTTPException(400, "Bad request")
    text = str(body.get("text") or "").strip()[:8000]
    try:
        files = uploads.decode_uploads(
            body.get("files"),
            allow_pdf=True,
            max_files=8,
            max_bytes_each=10 * 1024 * 1024,
            max_bytes_total=18 * 1024 * 1024,
        )
    except uploads.UploadError as e:
        return _no_store_json({"detail": str(e)}, 400)
    if not files and len(text) < 5:
        raise HTTPException(400, "Add a photo or checklist PDF, or enter some notes first.")
    try:
        cases = await contract_needs.autofill(text, files)
    except gemini.AIError as e:
        return _no_store_json({"detail": str(e)}, e.status)
    return _no_store_json({"cases": cases})


@app.get("/obituary", include_in_schema=False)
async def obituary_page():
    return FileResponse(STATIC / "obituary.html", headers=NOSTORE)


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


@app.get("/checklist", include_in_schema=False)
async def checklist_page():
    return FileResponse(STATIC / "checklist.html", headers=NOSTORE)


@app.get("/contract-needs", include_in_schema=False)
async def contract_needs_page():
    return FileResponse(STATIC / "contract-needs.html", headers=NOSTORE)
