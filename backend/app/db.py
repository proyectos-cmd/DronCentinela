from __future__ import annotations
import os, sqlite3, threading

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
_lock = threading.Lock()
_conn = None
DB_READY = False

def _db_path():
    # sqlite+pysqlite:///C:/... or sqlite:///...
    if DATABASE_URL.startswith("sqlite"):
        p = DATABASE_URL.split("///", 1)[-1]
        return p
    return ""

def _add_col(cur, table, col, ddl):
    cols = {r[1] for r in cur.execute(f"PRAGMA table_info({table})")}
    if col not in cols:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

def init_db():
    global _conn, DB_READY
    path = _db_path()
    if not path:
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True) if os.path.dirname(path) else None
    _conn = sqlite3.connect(path, check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    with _lock:
        cur = _conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS devices(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_id TEXT UNIQUE, device_name TEXT, consent_version TEXT,
            consent_at TEXT, consent_ip TEXT, revoked INTEGER DEFAULT 0, created_at TEXT)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS consent_audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_id TEXT, action TEXT, version TEXT, ip TEXT, user_agent TEXT, ts TEXT)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_id TEXT, sensor TEXT, confidence REAL, bearing REAL, distance_m INTEGER,
            altitude_m INTEGER, eta_s INTEGER, speed_mps REAL, level TEXT, p REAL,
            cell TEXT, geo INTEGER, note TEXT, ts TEXT)""")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_devices_token ON devices(token_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_events_cell ON events(cell)")
        cur.execute("""CREATE TABLE IF NOT EXISTS device_activity(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            anon_id TEXT, first_seen TEXT, last_seen TEXT,
            hits INTEGER DEFAULT 0, country TEXT DEFAULT '', city TEXT DEFAULT '', ip_hash TEXT DEFAULT '')""")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_device_activity_last ON device_activity(last_seen)")
        cur.execute("""CREATE TABLE IF NOT EXISTS push_subs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            anon_id TEXT,
            endpoint TEXT UNIQUE,
            p256dh TEXT,
            auth TEXT,
            created_at TEXT,
            last_seen TEXT,
            active INTEGER DEFAULT 1
        )""")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_push_subs_anon ON push_subs(anon_id)")
        # --- evidence/field migration (idempotent) ---
        _add_col(cur, "events", "uid", "TEXT")
        _add_col(cur, "events", "source", "TEXT NOT NULL DEFAULT 'unknown'")
        _add_col(cur, "events", "evidence", "TEXT NOT NULL DEFAULT ''")
        _add_col(cur, "events", "geo_target", "INTEGER NOT NULL DEFAULT 0")
        _add_col(cur, "devices", "consent_location", "INTEGER NOT NULL DEFAULT 0")
        _add_col(cur, "devices", "consent_audio", "INTEGER NOT NULL DEFAULT 0")
        _add_col(cur, "devices", "consent_anonymous_cell", "INTEGER NOT NULL DEFAULT 0")
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_events_uid ON events(uid)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_events_source_ts ON events(source, ts)")
        cur.execute("""CREATE TABLE IF NOT EXISTS ground_truth(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_uid TEXT NOT NULL,
            token_id TEXT NOT NULL,
            label TEXT NOT NULL CHECK(label IN ('verified','false_positive')),
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(event_uid, token_id)
        )""")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_gt_event ON ground_truth(event_uid)")
        _conn.commit()
    DB_READY = True
    return True

def insert_device(token_id, device_name, consent_version, consent_at, consent_ip,
                  consent_location=False, consent_audio=False, consent_anonymous_cell=False,
                  user_agent="", ip="", ts=None):
    if not _conn: return
    ts = ts or consent_at
    with _lock:
        try:
            _conn.execute("BEGIN")
            _conn.execute("""INSERT OR REPLACE INTO devices(
                token_id,device_name,consent_version,consent_at,consent_ip,revoked,created_at,
                consent_location,consent_audio,consent_anonymous_cell)
                VALUES(?,?,?,?,?,0,?,?,?,?)""",
                (token_id,device_name,consent_version,consent_at,consent_ip,consent_at,
                 int(bool(consent_location)),int(bool(consent_audio)),int(bool(consent_anonymous_cell))))
            _conn.execute("""INSERT INTO consent_audit(token_id,action,version,ip,user_agent,ts)
                VALUES(?,?,?,?,?,?)""",
                (token_id,"granted",consent_version,ip or consent_ip,(user_agent or "")[:200],ts))
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise

def revoke_device(token_id):
    if not _conn: return
    with _lock:
        _conn.execute("UPDATE devices SET revoked=1 WHERE token_id=?", (token_id,))
        _conn.commit()

def is_revoked(token_id):
    if not _conn: return False
    with _lock:
        row = _conn.execute("SELECT revoked FROM devices WHERE token_id=?", (token_id,)).fetchone()
    return bool(row and row["revoked"])

def insert_audit(token_id, action, version, ip, user_agent, ts):
    if not _conn: return
    with _lock:
        _conn.execute("""INSERT INTO consent_audit(token_id,action,version,ip,user_agent,ts) VALUES(?,?,?,?,?,?)""",
            (token_id,action,version,ip,user_agent,ts))
        _conn.commit()

def insert_event(**kw):
    if not _conn: return None
    cols = ["uid","token_id","sensor","confidence","bearing","distance_m","altitude_m","eta_s","speed_mps","level","p","cell","geo","geo_target","note","ts","source","evidence"]
    vals = [kw.get(c) for c in cols]
    with _lock:
        cur = _conn.execute(f"""INSERT INTO events({','.join(cols)}) VALUES({','.join(['?']*len(cols))})""", vals)
        _conn.commit()
        return cur.lastrowid

def device_consents(token_id):
    if not _conn: return None
    with _lock:
        row = _conn.execute("SELECT consent_location,consent_audio,consent_anonymous_cell,revoked FROM devices WHERE token_id=?", (token_id,)).fetchone()
    return dict(row) if row else None

def get_event(uid):
    if not _conn: return None
    with _lock:
        row = _conn.execute("SELECT * FROM events WHERE uid=?", (uid,)).fetchone()
    return dict(row) if row else None

def upsert_ground_truth(event_uid, token_id, label, note, created_at):
    if not _conn: return None
    with _lock:
        _conn.execute("""INSERT INTO ground_truth(event_uid,token_id,label,note,created_at)
            VALUES(?,?,?,?,?) ON CONFLICT(event_uid,token_id) DO UPDATE SET
            label=excluded.label, note=excluded.note, created_at=excluded.created_at""",
            (event_uid,token_id,label,(note or "")[:200],created_at))
        _conn.commit()

def evidence_counts(limit=10):
    if not _conn: return {"sources":{}, "labels":{}, "recent":[]}
    with _lock:
        src = {r["source"] or "unknown": int(r["n"]) for r in _conn.execute("SELECT COALESCE(source,'unknown') source, COUNT(*) n FROM events GROUP BY source")}
        lab = {r["label"]: int(r["n"]) for r in _conn.execute("SELECT label, COUNT(*) n FROM ground_truth GROUP BY label")}
        rows = _conn.execute("""SELECT e.uid,e.ts,e.source,e.evidence,e.sensor,e.level,e.confidence,e.cell,
            gt.label,gt.note FROM events e LEFT JOIN ground_truth gt ON gt.event_uid=e.uid
            ORDER BY e.id DESC LIMIT ?""", (limit,)).fetchall()
    return {"sources":src, "labels":lab, "recent":[dict(r) for r in rows]}

def count_users():
    if not _conn: return 0
    with _lock:
        row = _conn.execute("SELECT COUNT(*) as n FROM devices WHERE revoked=0").fetchone()
    return int(row["n"]) if row else 0

def count_events():
    if not _conn: return 0
    with _lock:
        row = _conn.execute("SELECT COUNT(*) as n FROM events").fetchone()
    return int(row["n"]) if row else 0

def recent_users(limit=10):
    if not _conn: return []
    with _lock:
        rows = _conn.execute("SELECT token_id,device_name,consent_version,consent_at,consent_ip,revoked,created_at FROM devices ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def upsert_device_activity(anon_id, ts, ip_hash="", country="", city=""):
    if not _conn: return
    with _lock:
        row = _conn.execute("SELECT id FROM device_activity WHERE anon_id=?", (anon_id,)).fetchone()
        if row:
            _conn.execute("UPDATE device_activity SET last_seen=?, hits=hits+1 WHERE id=?", (ts, row["id"]))
        else:
            _conn.execute("INSERT INTO device_activity(anon_id,first_seen,last_seen,hits,country,city,ip_hash) VALUES(?,?,?,1,?,?,?)", (anon_id,ts,ts,country,city,ip_hash))
        _conn.commit()

def device_activity_stats(window_hours=24):
    if not _conn: return {"unique_devices":0,"total_hits":0,"recent":[]}
    import datetime as _dt
    cutoff_s = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(hours=window_hours)).isoformat()
    with _lock:
        row = _conn.execute("SELECT COUNT(DISTINCT anon_id) as n, SUM(hits) as h FROM device_activity WHERE last_seen >= ?", (cutoff_s,)).fetchone()
        rr = _conn.execute("SELECT anon_id,first_seen,last_seen,hits,country,city FROM device_activity ORDER BY last_seen DESC LIMIT 20").fetchall()
    return {"unique_devices":int(row["n"] or 0), "total_hits":int(row["h"] or 0), "recent":[dict(r) for r in rr]}


def upsert_push_sub(anon_id, endpoint, p256dh, auth, ts):
    if not _conn: return
    with _lock:
        row = _conn.execute("SELECT id FROM push_subs WHERE endpoint=?", (endpoint,)).fetchone()
        if row:
            _conn.execute("UPDATE push_subs SET anon_id=?, p256dh=?, auth=?, last_seen=?, active=1 WHERE id=?", (anon_id,p256dh,auth,ts,row["id"]))
        else:
            _conn.execute("INSERT INTO push_subs(anon_id,endpoint,p256dh,auth,created_at,last_seen,active) VALUES(?,?,?,?,?,?,1)", (anon_id,endpoint,p256dh,auth,ts,ts))
        _conn.commit()

def deactivate_push_sub(endpoint):
    if not _conn: return
    with _lock:
        _conn.execute("UPDATE push_subs SET active=0 WHERE endpoint=?", (endpoint,))
        _conn.commit()

def deactivate_push_sub_owned(endpoint, anon_id):
    if not _conn: return
    with _lock:
        _conn.execute("UPDATE push_subs SET active=0 WHERE endpoint=? AND anon_id=?", (endpoint, anon_id))
        _conn.commit()

def list_push_subs(limit=500):
    if not _conn: return []
    with _lock:
        rows = _conn.execute("SELECT anon_id,endpoint,p256dh,auth FROM push_subs WHERE active=1 ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]

def count_push_subs():
    if not _conn: return 0
    with _lock:
        row = _conn.execute("SELECT COUNT(*) as n FROM push_subs WHERE active=1").fetchone()
    return int(row["n"]) if row else 0
