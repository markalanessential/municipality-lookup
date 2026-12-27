"""Server-side Gemini calls (text/images -> JSON). The API key comes from GEMINI_API_KEY and is never logged.
Request/response bodies (notes, photos, obituaries) are never logged or stored. Only status codes and model names
are logged, so quota problems can be diagnosed. Basic in-memory rate limiting."""
import asyncio
import base64
import json
import logging
import os
import time
from collections import defaultdict, deque

import httpx

# Most generous free-tier models first (Flash-Lite: ~15/min, ~500/day). Flash models allow only ~20/day.
MODELS = [m.strip() for m in os.environ.get(
    "GEMINI_MODEL", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash").split(",") if m.strip()]
URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
LIMIT_PER_HOUR = 60
TOTAL_BUDGET = 75.0  # seconds across all attempts (stay under proxy timeouts)
ATTEMPT_TIMEOUT = 22.0  # a slow model is abandoned so the next (also generous) model gets a turn
_hits = defaultdict(deque)
_client = None
log = logging.getLogger("funeral_buddy.ai")


class AIError(Exception):
    def __init__(self, msg, status=502):
        super().__init__(msg)
        self.status = status


def allowed(ip: str) -> bool:
    q = _hits[ip]
    now = time.time()
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= LIMIT_PER_HOUR:
        return False
    q.append(now)
    return True


def _quota_kind(r) -> str:
    try:
        for d in r.json().get("error", {}).get("details", []):
            for v in d.get("violations", []) or []:
                qid = v.get("quotaId", "")
                if "PerDay" in qid:
                    return "day"
                if "PerMinute" in qid:
                    return "minute"
    except Exception:
        pass
    return ""


async def generate_json(system: str, user: str, schema: dict, images=None, timeout: float = 50.0, models=None, attempt_timeout: float = ATTEMPT_TIMEOUT) -> dict:
    """images: list of (mime_type, bytes)."""
    global _client
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise AIError("The AI service isn’t set up yet (no API key on the server).", 503)
    if _client is None:
        _client = httpx.AsyncClient()
    parts = [{"text": user}]
    for mime, data in images or []:
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode("ascii")}})
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json", "responseSchema": schema},
    }
    start = time.monotonic()
    reasons = []  # per-model failure kinds
    for m in (models or MODELS):
        for attempt in range(2):
            left = min(attempt_timeout, TOTAL_BUDGET - (time.monotonic() - start))
            if left < 8:
                reasons.append("timeout")
                break
            try:
                r = await _client.post(URL.format(m=m), json=body, headers={"x-goog-api-key": key},
                                       timeout=min(timeout, left))
            except httpx.TimeoutException:
                log.warning("gemini %s timeout", m)
                reasons.append("timeout")
                break
            except httpx.HTTPError as e:
                log.warning("gemini %s network error %s", m, type(e).__name__)
                reasons.append("network")
                continue
            if r.status_code == 200:
                try:
                    d = r.json()
                    cand = d["candidates"][0]
                    txt = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
                    if not txt.strip():
                        log.warning("gemini %s empty (finish=%s)", m, cand.get("finishReason"))
                        reasons.append("empty")
                        break
                    return json.loads(txt)
                except Exception:
                    log.warning("gemini %s unreadable response", m)
                    reasons.append("unreadable")
                    break
            log.warning("gemini %s HTTP %s %s", m, r.status_code, _quota_kind(r))
            if r.status_code == 429:
                reasons.append("quota_" + (_quota_kind(r) or "minute"))
                break  # next model
            if r.status_code in (500, 503):
                reasons.append("busy")
                if attempt == 0:
                    await asyncio.sleep(1.5)
                    continue
                break
            if r.status_code == 404:
                reasons.append("model")
                break
            if r.status_code in (401, 403):
                raise AIError("The AI key on the server was rejected. The Gemini API key needs to be checked.", 502)
            reasons.append(f"http{r.status_code}")
            break
    if any(x == "quota_day" for x in reasons) and not any(x in ("busy", "timeout") for x in reasons):
        msg = "The AI service has reached its free daily limit. It resets overnight (around 3 AM Eastern). Please try again later."
    elif any(x.startswith("quota") for x in reasons):
        msg = "The AI service is busy (too many requests in the last minute). Please wait a minute and try again."
    elif "timeout" in reasons:
        msg = "The AI service took too long to answer. Please try again."
    elif "busy" in reasons:
        msg = "Google’s AI service is temporarily overloaded. Please try again in a minute."
    elif "network" in reasons:
        msg = "Couldn’t reach the AI service. Please try again."
    else:
        msg = "The AI service returned an error. Please try again."
    raise AIError(msg, 503)
