from __future__ import annotations
import os, time, math, hmac, hashlib, base64, json, secrets
from datetime import datetime, timezone, timedelta
from typing import Optional

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY requerido; fail-fast (sin fallback inseguro)")
TOKEN_TTL_HOURS = int(os.getenv("TOKEN_TTL_HOURS", "24"))

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def _b64d(s: str) -> bytes:
    pad = '=' * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)

def sign_token(payload: dict) -> str:
    body = payload.copy()
    body["iat"] = int(time.time())
    body["exp"] = int(time.time()) + TOKEN_TTL_HOURS * 3600
    raw = _b64(json.dumps(body, separators=(",",":")).encode())
    sig = hmac.new(SECRET_KEY.encode(), raw.encode(), hashlib.sha256).digest()
    return raw + "." + _b64(sig)

def verify_token(token: str) -> Optional[dict]:
    try:
        raw, sig = token.split(".", 1)
        expected = hmac.new(SECRET_KEY.encode(), raw.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64(expected), sig):
            return None
        data = json.loads(_b64d(raw))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None

def geocell(lat: float, lon: float, precision: int = 3) -> str:
    # ~110m (3 decimals) aggregation cell; swap to H3 in prod for real hex cells
    return f"{round(lat, precision)}:{round(lon, precision)}"

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
