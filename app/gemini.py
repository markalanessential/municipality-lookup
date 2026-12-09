"""Server-side Gemini calls (text -> JSON). The API key comes from GEMINI_API_KEY and is never logged.
Request/response bodies are not logged or stored. Basic in-memory rate limiting."""
import json
import os
import time
from collections import defaultdict, deque

import httpx

MODELS = [m.strip() for m in os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite,gemini-3.6-flash").split(",") if m.strip()]
URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
LIMIT_PER_HOUR = 60
_hits = defaultdict(deque)
_client = None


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


async def generate_json(system: str, user: str, schema: dict, timeout: float = 45.0) -> dict:
    global _client
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise AIError("The AI service isn’t set up yet (no API key on the server).", 503)
    if _client is None:
        _client = httpx.AsyncClient(timeout=timeout)
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json", "responseSchema": schema},
    }
    last = None
    for m in MODELS:
        for attempt in range(2):
            try:
                r = await _client.post(URL.format(m=m), json=body, headers={"x-goog-api-key": key}, timeout=timeout)
            except httpx.HTTPError:
                last = "The AI service didn’t respond. Try again."
                continue
            if r.status_code == 200:
                d = r.json()
                try:
                    txt = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
                    return json.loads(txt)
                except Exception:
                    last = "The AI returned something unreadable. Try again."
                    break
            if r.status_code in (429,):
                last = "The AI service is busy or hit its free limit. Wait a minute and try again."
                break  # try next model
            if r.status_code in (500, 503, 404):
                last = "The AI service is busy right now. Try again in a moment."
                if r.status_code >= 500 and attempt == 0:
                    continue
            last = f"The AI service returned an error ({r.status_code})."
            break
    raise AIError(last or "The AI service failed.", 503 if last and "busy" in last else 502)
