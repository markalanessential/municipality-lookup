"""Simple passcode gate for the whole app.

PASSCODE_HASH (Render env var) = "pbkdf2$<salt-hex>$<hash-hex>" (PBKDF2-HMAC-SHA256, 200k rounds). The real
passcode is never in the repo. A successful login sets a signed ~30-day cookie. If PASSCODE_HASH is missing the app
fails closed (everything except /healthz shows the login page with a setup error).
Make a hash:  python -m app.auth 123456
"""
import hashlib
import hmac
import os
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

STATIC = Path(__file__).parent / "static"
COOKIE = "fb_session"
MAX_AGE = 30 * 24 * 3600
ITER = 200_000

# reachable without the passcode (no data): health check, PWA manifest/icons, login page assets
OPEN_EXACT = {"/healthz", "/login", "/manifest.webmanifest", "/favicon.ico", "/apple-touch-icon.png"}
OPEN_PREFIX = ("/static/icons/", "/static/css/")


def make_hash(passcode: str) -> str:
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", passcode.encode(), salt, ITER)
    return f"pbkdf2${salt.hex()}${h.hex()}"


def _stored() -> str:
    return os.environ.get("PASSCODE_HASH", "").strip()


def check_passcode(passcode: str) -> bool:
    st = _stored()
    try:
        _, salt, want = st.split("$")
        got = hashlib.pbkdf2_hmac("sha256", passcode.encode(), bytes.fromhex(salt), ITER).hex()
    except ValueError:
        return False
    return hmac.compare_digest(got, want)


def _token() -> str:
    st = _stored()
    return hmac.new(st.encode(), b"funeral-buddy-session-v1", hashlib.sha256).hexdigest() if st else ""


def authed(request: Request) -> bool:
    t = _token()
    c = request.cookies.get(COOKIE, "")
    return bool(t) and hmac.compare_digest(c, t)


async def gate(request: Request, call_next):
    path = request.url.path
    if path in OPEN_EXACT or path.startswith(OPEN_PREFIX) or authed(request):
        resp = await call_next(request)
        resp.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
        return resp
    if path.startswith("/api/"):
        return JSONResponse({"detail": "Passcode required"}, status_code=401)
    if request.method == "GET":
        return RedirectResponse("/login?next=" + path, status_code=303)
    return JSONResponse({"detail": "Passcode required"}, status_code=401)


# crude per-IP throttle: 8 wrong tries per 10 minutes
_fails = defaultdict(deque)


def _ip(request: Request) -> str:
    return (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "?"))


def login_page(request: Request, error: str = ""):
    html = (STATIC / "login.html").read_text()
    if not _stored():
        error = "Passcode isn’t configured on the server yet."
    html = html.replace("<!--ERR-->", f'<div class="bad">{error}</div>' if error else "")
    html = html.replace("__NEXT__", _safe_next(request.query_params.get("next", "/")))
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


def _safe_next(n: str) -> str:
    return n if n.startswith("/") and not n.startswith("//") and n.replace("-", "").replace("/", "").isalnum() else "/"


def login_submit(request: Request, passcode: str):
    ip = _ip(request)
    q = _fails[ip]
    now = time.time()
    while q and now - q[0] > 600:
        q.popleft()
    if len(q) >= 8:
        return login_page(request, "Too many tries. Wait a few minutes and try again.")
    if _stored() and check_passcode(passcode.strip().lower()):
        q.clear()
        nxt = _safe_next(request.query_params.get("next", "/"))
        r = RedirectResponse(nxt, status_code=303)
        r.set_cookie(COOKIE, _token(), max_age=MAX_AGE, httponly=True, secure=request.url.scheme == "https" or
                     request.headers.get("x-forwarded-proto") == "https", samesite="lax", path="/")
        return r
    q.append(now)
    return login_page(request, "That passcode isn’t right.")


def logout():
    r = RedirectResponse("/login", status_code=303)
    r.delete_cookie(COOKIE, path="/")
    return r


if __name__ == "__main__":
    print(make_hash(sys.argv[1]))
