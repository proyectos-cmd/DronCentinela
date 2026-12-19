from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from datetime import datetime, timezone
from collections import defaultdict
import ipaddress, os, math, random, secrets, time, hashlib, hmac, json, threading
from urllib.parse import urlparse
from .geo_trace import filter_fix, compute_target
from .security import sign_token, verify_token, geocell, now_iso
from . import db as dbmod
try:
    from pywebpush import webpush, WebPushException
except Exception:
    webpush = None
    WebPushException = Exception

DEMO_PUBLIC = os.getenv("DEMO_PUBLIC", "0") == "1"
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "https://droncentinela.zfcxengine.com,http://localhost:8010,http://127.0.0.1:8010").split(",") if o.strip()]
CONSENT_VERSION = os.getenv("CONSENT_VERSION", "v1-2026-12-14")
VAPID_PRIVATE = os.getenv("VAPID_PRIVATE_KEY_FILE", r"C:\Users\Usuario\Desktop\DronCentinela\infra\vapid_private.pem")
VAPID_PUBLIC = os.getenv("VAPID_PUBLIC_KEY", "BO_TTguuRHwc3wItl0l691JZ3gzoeq96RnRpUSyKsISquTDCDTxw_JU0I0ksXRMEvvh3VxQAiM_iBuhngtDRC9E")
VAPID_CLAIMS = {"sub": os.getenv("VAPID_SUB", "mailto:soporte@zfcxengine.com")}
PUSH_LAST = {"rojo": 0.0}
PUSH_COOLDOWN_S = int(os.getenv("PUSH_COOLDOWN_S", "45"))
TRUST_CF_HEADER = os.getenv("TRUST_CF_HEADER", "0") == "1"
ALLOW_SIM_GLOBAL = os.getenv("ALLOW_SIM_GLOBAL", "0") == "1"

app = FastAPI(title="DronCentinela API", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=False, allow_methods=["GET","POST"], allow_headers=["Authorization","Content-Type","X-DC-Device"])

DB_READY = False
TOKENS = {}  # fallback memory
RATE = {}
LAST_USER_FIX = {}
CELL_STATE = defaultdict(lambda: {"p": 0.02, "level": "verde", "count": 0, "last": None})

class Event(BaseModel):
    sensor: str = Field(min_length=1, max_length=30)
    confidence: float = Field(ge=0.0, le=1.0)
    note: str = Field(default="", max_length=120)
    source: str = Field(default="unknown", max_length=20)
    evidence: str = Field(default="", max_length=60)
    bearing: float | None = Field(default=None, ge=0, le=360)
    distance_m: float | None = Field(default=None, ge=0, le=50000)
    speed_mps: float | None = Field(default=None, ge=0, le=120)
    altitude_m: float | None = Field(default=None, ge=0, le=10000)
    user_lat: float | None = Field(default=None, ge=-90, le=90)
    user_lon: float | None = Field(default=None, ge=-180, le=180)
    user_accuracy_m: float | None = Field(default=None, ge=0, le=10000)
    target_lat: float | None = Field(default=None, ge=-90, le=90)
    target_lon: float | None = Field(default=None, ge=-180, le=180)

class Activate(BaseModel):
    consent: bool
    device_name: str = Field(default="movil", max_length=60)
    consent_version: str = Field(default=CONSENT_VERSION, max_length=30)
    # granular consents
    consent_location: bool = True
    consent_audio: bool = False
    consent_anonymous_cell: bool = True

class Revoke(BaseModel):
    confirm: bool = True

class Feedback(BaseModel):
    label: str = Field(max_length=20)
    note: str = Field(default="", max_length=200)

STATE = {"level": "verde", "p": 0.02, "last": None, "events": [], "targets": [], "cell": None}


def _logit(p): p=max(1e-6,min(1-1e-6,p)); return math.log(p/(1-p))
def _sig(x): return 1/(1+math.exp(-x))

def decay_p(p, last_iso, half_life_s=45.0, floor=0.02):
    if not last_iso: return p
    try:
        last = datetime.fromisoformat(last_iso.replace('Z','+00:00'))
        dt = max(0.0, (datetime.now(timezone.utc)-last).total_seconds())
    except Exception:
        return p
    k = math.pow(0.5, dt/half_life_s)
    return floor + (p-floor)*k

def kinematic_factor(distance_m, speed_mps, prev):
    # factor >1 when approaching/close, <1 when receding/far. Server-side only.
    factor = 1.0
    if distance_m <= 150: factor *= 1.35
    elif distance_m <= 300: factor *= 1.15
    elif distance_m >= 800: factor *= 0.75
    if prev and prev.get('ts') and prev.get('distance_m') is not None:
        try:
            last = datetime.fromisoformat(prev['ts'].replace('Z','+00:00'))
            dt = max(0.5, (datetime.now(timezone.utc)-last).total_seconds())
            closing = (float(prev['distance_m']) - float(distance_m)) / dt  # m/s positive = approaching
            if closing > 3: factor *= min(1.5, 1.0 + closing/40.0)
            elif closing < -3: factor *= 0.7  # moving away
        except Exception:
            pass
    if speed_mps >= 15 and distance_m <= 400: factor *= 1.1
    return max(0.4, min(1.8, factor))
def level_from_p(p):
    if p >= 0.75: return "rojo"
    if p >= 0.35: return "amarillo"
    return "verde"

def rate_ok(key, limit=60, window=60):
    now=time.time(); bucket=RATE.get(key,[]); bucket=[t for t in bucket if now-t<window]
    if len(bucket)>=limit: RATE[key]=bucket; return False
    bucket.append(now); RATE[key]=bucket; return True

def _push_payload(level, state):
    t = (state.get('targets') or [None])[0] or {}
    dist = t.get('distance_m'); alt=t.get('altitude_m'); eta=t.get('eta_s'); br=t.get('bearing')
    title = 'ALERTA DRONCENTINELA' if level=='rojo' else 'Precaución DronCentinela'
    body = f"Riesgo {level.upper()}"
    if dist is not None: body += f" · {int(dist)} m"
    if alt is not None: body += f" · {int(alt)} m alt"
    if eta is not None: body += f" · ETA {int(eta)} s"
    if br is not None: body += f" · rumbo {int(br)}°"
    return {
        "title": title,
        "body": body,
        "level": level,
        "url": "/",
        "target": t,
        "ts": now_iso(),
    }

def send_push_to_all(level, state):
    if webpush is None or not os.path.exists(VAPID_PRIVATE):
        return {"sent":0, "failed":0, "skipped":"no-webpush-or-vapid"}
    subs = dbmod.list_push_subs(500) if DB_READY else []
    if not subs:
        return {"sent":0, "failed":0, "skipped":"no-subs"}
    payload = json.dumps(_push_payload(level, state))
    sent=0; failed=0
    for sub in subs:
        try:
            webpush(
                subscription_info={"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
                data=payload,
                vapid_private_key=VAPID_PRIVATE,
                vapid_claims=dict(VAPID_CLAIMS),
                ttl=60,
            )
            sent+=1
        except WebPushException as e:
            failed+=1
            status = getattr(getattr(e,'response',None),'status_code',None)
            if status in (404,410):
                try: dbmod.deactivate_push_sub(sub["endpoint"])
                except Exception: pass
        except Exception:
            failed+=1
    return {"sent":sent, "failed":failed}

def maybe_send_push(level, state, force=False):
    # send on red (throttled) or when forced
    now = time.time()
    if level != 'rojo' and not force:
        return None
    if not force and (now - PUSH_LAST.get('rojo',0)) < PUSH_COOLDOWN_S:
        return {"skipped":"cooldown"}
    PUSH_LAST['rojo'] = now
    result = send_push_to_all(level, state)
    return result

def require_admin(key: str | None):
    admin_key = os.getenv("ADMIN_KEY")
    if not admin_key:
        raise HTTPException(status_code=503, detail="admin_not_configured")
    if not key or not hmac.compare_digest(str(key), admin_key):
        raise HTTPException(status_code=401, detail="unauthorized")

def client_ip(request: Request):
    peer = (request.client.host if request.client else "unknown")[:80]
    # Solo se confia en CF-Connecting-IP si el peer es el tunel local y esta habilitado.
    if TRUST_CF_HEADER and peer in ("127.0.0.1", "::1"):
        cf = request.headers.get("cf-connecting-ip")
        if cf: return cf[:80]
    return peer

def _is_revoked(data):
    tid = str((data or {}).get("tid", ""))
    if not tid:
        return False
    if TOKENS.get(tid, {}).get("revoked"):
        return True
    return bool(DB_READY and dbmod.is_revoked(tid))

def require_device_auth(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="unauthorized")
    data = verify_token(authorization.split(" ",1)[1].strip())
    if not data or not data.get("tid"):
        raise HTTPException(status_code=401, detail="unauthorized")
    if _is_revoked(data):
        raise HTTPException(status_code=401, detail="revoked")
    return data

def require_auth(authorization: str | None):
    if DEMO_PUBLIC:
        # in demo accept missing token but prefer valid one
        if not authorization: return {"sub":"demo","mode":"demo"}
        if authorization.startswith("Bearer "):
            data = verify_token(authorization.split(" ",1)[1].strip())
            if data:
                if _is_revoked(data):
                    raise HTTPException(status_code=401, detail="revoked")
                return data
            return {"sub":"demo","mode":"demo"}
        return {"sub":"demo","mode":"demo"}
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="unauthorized")
    token = authorization.split(" ",1)[1].strip()
    data = verify_token(token)
    if not data: raise HTTPException(status_code=401, detail="unauthorized")
    if _is_revoked(data):
        raise HTTPException(status_code=401, detail="revoked")
    return data

@app.on_event("startup")
def startup():
    global DB_READY
    try:
        DB_READY = dbmod.init_db()
    except Exception as e:
        DB_READY = False
        print(f"[DronCentinela] DB not ready, running memory mode: {e}")

@app.get("/health")
def health():
    return {"ok": True, "product": "DronCentinela", "version": "1.0.0", "db": DB_READY, "demo": DEMO_PUBLIC}

@app.post("/api/activate")
def activate(body: Activate, request: Request):
    ip = client_ip(request)
    if not rate_ok("act:"+ip, limit=20, window=300):
        raise HTTPException(status_code=429, detail="rate_limit")
    if not body.consent:
        raise HTTPException(status_code=400, detail="consent_required")
    if body.consent_version and body.consent_version != CONSENT_VERSION:
        raise HTTPException(status_code=400, detail="invalid_consent_version")
    tid = secrets.token_urlsafe(24)
    ts = now_iso()
    token = sign_token({"sub":"device","tid":tid,"cv":body.consent_version or CONSENT_VERSION})
    rec = {"ts": ts, "device": body.device_name[:60], "consent_version": body.consent_version or CONSENT_VERSION,
           "consent_location": bool(body.consent_location), "consent_audio": bool(body.consent_audio),
           "consent_anonymous_cell": bool(body.consent_anonymous_cell), "revoked": False, "ip": ip}
    TOKENS[tid] = rec
    if DB_READY:
        try:
            dbmod.insert_device(tid, rec["device"], rec["consent_version"], ts, ip,
                                consent_location=rec["consent_location"],
                                consent_audio=rec["consent_audio"],
                                consent_anonymous_cell=rec["consent_anonymous_cell"],
                                user_agent=(request.headers.get("user-agent") or "")[:200],
                                ip=ip, ts=ts)
        except Exception as e:
            print(f"[DronCentinela] failed to persist activation: {e}")
            raise HTTPException(status_code=503, detail="consent_not_persisted")
    return {"ok": True, "token": token, "consent_version": rec["consent_version"], "rights": {"revoke": "/api/consent/revoke", "status": "/api/consent/status"}}

@app.post("/api/consent/revoke")
def revoke(body: Revoke, request: Request, authorization: str | None = Header(default=None)):
    data = require_auth(authorization)
    tid = data.get("tid")
    if not tid:
        raise HTTPException(status_code=400, detail="no_device")
    ts = now_iso(); ip = client_ip(request)
    if tid in TOKENS: TOKENS[tid]["revoked"] = True
    if DB_READY:
        dbmod.revoke_device(tid)
        dbmod.insert_audit(tid, "revoked", CONSENT_VERSION, ip, (request.headers.get("user-agent") or "")[:200], ts)
    return {"ok": True, "revoked": True}

@app.get("/api/consent/status")
def consent_status(authorization: str | None = Header(default=None)):
    data = require_auth(authorization)
    tid = data.get("tid")
    rec = TOKENS.get(tid, {})
    db_rec = dbmod.device_consents(tid) if (DB_READY and tid) else None
    return {"ok": True, "token_id": tid,
            "revoked": bool((db_rec or {}).get("revoked", rec.get("revoked", False))),
            "consent_version": rec.get("consent_version", CONSENT_VERSION),
            "consent_location": bool((db_rec or {}).get("consent_location", rec.get("consent_location", False))),
            "consent_anonymous_cell": bool((db_rec or {}).get("consent_anonymous_cell", rec.get("consent_anonymous_cell", False)))}

@app.get("/api/admin/stats")
def admin_stats(key: str = ""):
    require_admin(key)
    out = {"ok": True, "db": DB_READY, "users_active": 0, "consent_activations": 0, "events_total": 0, "recent_users": [], "devices": {"unique_devices":0,"total_hits":0,"recent":[]}}
    if DB_READY:
        out["users_active"] = dbmod.count_users()
        out["events_total"] = dbmod.count_events()
        out["devices"] = dbmod.device_activity_stats(24)
        ru = dbmod.recent_users(20)
        out["consent_activations"] = len(ru) if len(ru) < 20 else dbmod.count_users()  # approx when capped
        # better exact count
        try:
            with dbmod._lock:
                row = dbmod._conn.execute("SELECT COUNT(*) as n, SUM(CASE WHEN revoked=0 THEN 1 ELSE 0 END) as active FROM devices").fetchone()
            out["consent_activations"] = int(row["n"] or 0)
            out["users_active"] = int(row["active"] or 0)
        except Exception:
            pass
        # return only non-PII evidence (no full token, no IP)
        out["recent_users"] = [{"device": r.get("device_name"), "consent_at": r.get("consent_at"), "version": r.get("consent_version"), "revoked": bool(r.get("revoked"))} for r in ru]
        try:
            out["evidence"] = dbmod.evidence_counts(5)
        except Exception:
            out["evidence"] = {"sources":{}, "labels":{}, "recent":[]}
        try:
            with dbmod._lock:
                row = dbmod._conn.execute("SELECT COUNT(*) as n, SUM(hits) as h FROM device_activity").fetchone()
            out["devices"]["unique_devices_total"] = int(row["n"] or 0)
            out["devices"]["total_hits_all_time"] = int(row["h"] or 0)
        except Exception:
            pass
    else:
        out["users_active"] = len([t for t,v in TOKENS.items() if not v.get("revoked")])
        out["consent_activations"] = len(TOKENS)
    out["memory_tokens"] = len(TOKENS)
    out["state_last"] = STATE.get("last")
    out["push_subs"] = dbmod.count_push_subs() if DB_READY else 0
    # clarify metrics
    out["metrics_note"] = "consent_activations=registros de consentimiento (pueden repetirse por dispositivo). devices.unique_devices_24h=dispositivos anonimos activos en ventana 24h."
    return out

@app.get("/api/status")
def status(request: Request, authorization: str | None = Header(default=None), cell: str | None = None):
    require_auth(authorization)
    # anonymous device activity evidence (no raw IP/PII persisted, only hash)
    anon_id = (request.headers.get("x-dc-device") or request.headers.get("user-agent") or "anon")[:80]
    ip_hash = hashlib.sha256(client_ip(request).encode()).hexdigest()[:16]
    if DB_READY:
        try:
            dbmod.upsert_device_activity(anon_id, now_iso(), ip_hash=ip_hash, country=(request.headers.get("cf-ipcountry") or "")[:8])
        except Exception:
            pass
    # decay over time so risk drops if no new evidence
    if STATE.get('last'):
        dp = round(decay_p(STATE.get('p',0.02), STATE.get('last')), 4)
        STATE['p'] = dp
        STATE['level'] = level_from_p(dp)
    if cell and cell in CELL_STATE:
        cs = CELL_STATE[cell]
        return {**STATE, "cell": cell, "cell_state": cs}
    return STATE

@app.post("/api/events")
def add_event(ev: Event, request: Request, authorization: str | None = Header(default=None)):
    tok=require_device_auth(authorization)
    tid=str(tok.get("tid",""))
    consents = dbmod.device_consents(tid) if DB_READY else None
    if consents and consents.get("revoked"):
        raise HTTPException(status_code=401, detail="revoked")
    source = (ev.source or "unknown").strip().lower()
    if source not in ("sim","sensor","unknown"):
        source = "unknown"
    evidence = (ev.evidence or "").strip().lower()[:60]
    allow_location = bool((consents or {}).get("consent_location", True))
    allow_cell = bool((consents or {}).get("consent_anonymous_cell", True))
    key = "ev:"+str(tok.get("tid","demo"))
    if not rate_ok(key, limit=30, window=60):
        raise HTTPException(status_code=429, detail="rate_limit")
    conf=max(0.0,min(1.0,ev.confidence))
    STATE["p"] = round(decay_p(STATE.get("p",0.02), STATE.get("last")), 4)
    # For real sensor events do not invent kinematic values; only use when provided.
    if source == "sensor" and (ev.distance_m is None or ev.speed_mps is None):
        kin = 1.0
        evidence = (evidence + " incomplete").strip()[:60]
    else:
        _dist_est = max(10,min(2000, ev.distance_m if ev.distance_m is not None else random.uniform(120,900)))
        _speed_est = max(1,min(60, ev.speed_mps if ev.speed_mps is not None else random.uniform(8,20)))
        prev_t = STATE["targets"][0] if STATE.get("targets") else None
        kin = kinematic_factor(_dist_est, _speed_est, prev_t)
    lr = 1.0 + conf * 8.0 * kin
    STATE["p"] = round(_sig(_logit(STATE["p"]) + math.log(lr)), 4)
    # Demo simulations must visibly escalate so alert tones/vibration can be verified.
    # Real sensor events keep the pure stochastic fusion above; sim is explicitly labelled.
    if source == "sim" and ALLOW_SIM_GLOBAL:
        STATE["p"] = round(max(STATE["p"], min(0.95, conf)), 4)
    STATE["level"] = level_from_p(STATE["p"])
    STATE["last"] = now_iso()
    bearing = ev.bearing if ev.bearing is not None else random.uniform(0,360)
    dist = max(10,min(2000, ev.distance_m if ev.distance_m is not None else random.uniform(120,900)))
    speed = max(1,min(60, ev.speed_mps if ev.speed_mps is not None else random.uniform(8,20)))
    alt = max(0,min(500, ev.altitude_m if ev.altitude_m is not None else random.uniform(30,180)))
    geo_ok = False
    geo_target = False
    cell = None
    user_geo = ev.user_lat is not None and ev.user_lon is not None and allow_location
    if user_geo:
        acc = ev.user_accuracy_m if ev.user_accuracy_m is not None else 0
        if acc <= 40:
            geo_ok = True
            if allow_cell:
                cell = geocell(ev.user_lat, ev.user_lon)
                STATE["cell"] = cell
    if user_geo and ev.target_lat is not None and ev.target_lon is not None:
        fix = {"lat":ev.user_lat,"lon":ev.user_lon,"accuracy_m":ev.user_accuracy_m,"ts":time.time()*1000}
        prev = LAST_USER_FIX.get(tid)
        ok,_reason = filter_fix(fix, prev)
        if ok:
            LAST_USER_FIX[tid] = fix
            calc = compute_target(ev.user_lat, ev.user_lon, ev.target_lat, ev.target_lon, alt, speed)
            bearing, dist, alt = calc["bearing"], calc["distance_m"], calc["altitude_m"] or alt
            geo_target = True
    eta = int(dist / max(speed,1))
    event_uid = secrets.token_urlsafe(9)
    target = {"id": event_uid, "uid": event_uid, "bearing": round(bearing,1), "distance_m": int(dist), "speed_mps": round(speed,1), "eta_s": eta, "altitude_m": int(alt), "confidence": conf, "sensor": ev.sensor[:20], "source": source, "evidence": evidence, "ts": STATE["last"], "geo": geo_ok, "geo_target": geo_target, "cell": cell}
    STATE["targets"] = ([target] + STATE["targets"])[:20]
    evt = {"uid": event_uid, "ts": STATE["last"], "sensor": ev.sensor[:20], "confidence": conf, "note": (ev.note or "")[:120], "bearing": round(bearing,1), "distance_m": int(dist), "eta_s": eta, "altitude_m": int(alt), "geo": geo_ok, "geo_target": geo_target, "source": source, "evidence": evidence, "cell": cell}
    STATE["events"] = ([evt] + STATE["events"])[:50]
    # collaborative geocell aggregation (team effect)
    if cell:
        cs = CELL_STATE[cell]
        def logit(p): p=max(1e-6,min(1-1e-6,p)); return math.log(p/(1-p))
        def sig(x): return 1/(1+math.exp(-x))
        cs["p"] = round(sig(logit(cs.get("p",0.02)) + math.log(1.0 + conf*5.0)), 3)
        cs["level"] = level_from_p(cs["p"])
        cs["count"] = cs.get("count",0) + 1
        cs["last"] = STATE["last"]
        # if cell confirms risk, lift global state (collaborative confirmation)
        if cs["p"] > STATE["p"]:
            STATE["p"] = cs["p"]
            STATE["level"] = level_from_p(STATE["p"])
    # persist
    if DB_READY:
        try:
            dbmod.insert_event(uid=event_uid, token_id=tid, sensor=ev.sensor[:20], confidence=conf, bearing=round(bearing,1), distance_m=int(dist), altitude_m=int(alt), eta_s=eta, speed_mps=round(speed,1), level=STATE["level"], p=STATE["p"], cell=cell or "", geo=1 if geo_ok else 0, geo_target=1 if geo_target else 0, note=(ev.note or "")[:120], ts=STATE["last"], source=source, evidence=evidence)
        except Exception as e:
            print(f"[DronCentinela] failed to persist event: {e}")
    # push alert (background, throttled) when risk is high
    if STATE["level"] == "rojo":
        try:
            threading.Thread(target=maybe_send_push, args=("rojo", dict(STATE)), daemon=True).start()
        except Exception:
            pass
    return STATE

@app.post("/api/reset")
def reset(authorization: str | None = Header(default=None)):
    require_auth(authorization)
    if not DEMO_PUBLIC:
        raise HTTPException(status_code=403, detail="disabled")
    STATE.update({"level":"verde","p":0.02,"last":None,"events":[],"targets":[],"cell":None})
    return STATE

@app.post("/api/events/{uid}/feedback")
def event_feedback(uid: str, body: Feedback, authorization: str | None = Header(default=None)):
    tok = require_device_auth(authorization)
    if body.label not in ("verified","false_positive"):
        raise HTTPException(status_code=400, detail="invalid_label")
    if not DB_READY:
        raise HTTPException(status_code=503, detail="db_not_ready")
    if not rate_ok("fb:"+str(tok.get("tid","")), limit=30, window=60):
        raise HTTPException(status_code=429, detail="rate_limit")
    row = dbmod.get_event(uid)
    if not row:
        raise HTTPException(status_code=404, detail="event_not_found")
    if row.get("source") == "sim":
        raise HTTPException(status_code=400, detail="sim_event")
    if str(row.get("token_id") or "") != str(tok.get("tid")):
        raise HTTPException(status_code=403, detail="not_owner")
    dbmod.upsert_ground_truth(uid, str(tok.get("tid")), body.label, body.note, now_iso())
    return {"ok": True, "event_uid": uid, "label": body.label}

@app.get("/api/admin/evidence")
def admin_evidence(key: str = "", limit: int = 20):
    require_admin(key)
    if not DB_READY:
        raise HTTPException(status_code=503, detail="db_not_ready")
    return {"ok": True, **dbmod.evidence_counts(max(1,min(limit,100)))}

class PushSub(BaseModel):
    endpoint: str = Field(min_length=10, max_length=512)
    keys: dict
    anon_id: str | None = Field(default=None, max_length=120)

def valid_push_endpoint(endpoint: str) -> bool:
    try:
        p = urlparse(endpoint)
    except Exception:
        return False
    if p.scheme != "https" or not p.hostname:
        return False
    host = p.hostname.lower().strip("[]")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".test")):
        return False
    try:
        if not ipaddress.ip_address(host).is_global:
            return False
    except ValueError:
        pass
    return len(endpoint) <= 512

@app.get("/api/push/vapid")
def push_vapid():
    return {"ok": True, "publicKey": VAPID_PUBLIC}

@app.post("/api/push/subscribe")
def push_subscribe(sub: PushSub, request: Request, authorization: str | None = Header(default=None)):
    tok = require_device_auth(authorization)
    if not DB_READY:
        raise HTTPException(status_code=503, detail="db_not_ready")
    if not valid_push_endpoint(sub.endpoint):
        raise HTTPException(status_code=400, detail="invalid_endpoint")
    keys = sub.keys or {}
    p256dh = str(keys.get('p256dh',''))[:300]
    auth = str(keys.get('auth',''))[:200]
    if not p256dh or not auth:
        raise HTTPException(status_code=400, detail="invalid_keys")
    anon = str(tok.get("tid", ""))[:120]
    dbmod.upsert_push_sub(anon, sub.endpoint[:512], p256dh, auth, now_iso())
    return {"ok": True, "subs": dbmod.count_push_subs()}

@app.post("/api/push/unsubscribe")
def push_unsubscribe(sub: PushSub, authorization: str | None = Header(default=None)):
    tok = require_device_auth(authorization)
    anon = str(tok.get("tid", ""))[:120]
    if DB_READY:
        dbmod.deactivate_push_sub_owned(sub.endpoint[:512], anon)
    return {"ok": True}

@app.post("/api/push/test")
def push_test(x_admin_key: str | None = Header(default=None)):
    require_admin(x_admin_key)
    res = maybe_send_push('rojo', STATE, force=True)
    return {"ok": True, "result": res, "subs": dbmod.count_push_subs() if DB_READY else 0}

@app.get("/api/push/status")
def push_status(x_admin_key: str | None = Header(default=None)):
    require_admin(x_admin_key)
    return {"ok": True, "db": DB_READY, "subs": dbmod.count_push_subs() if DB_READY else 0, "vapid": bool(VAPID_PUBLIC)}

static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")


