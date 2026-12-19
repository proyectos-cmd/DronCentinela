import math

def haversine_m(lat1, lon1, lat2, lon2):
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2-lat1)
    dl = math.radians(lon2-lon1)
    a = math.sin(dphi/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*R*math.atan2(math.sqrt(a), math.sqrt(1-a))

def bearing_deg(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2-lon1)
    x = math.sin(dl)*math.cos(p2)
    y = math.cos(p1)*math.sin(p2)-math.sin(p1)*math.cos(p2)*math.cos(dl)
    return (math.degrees(math.atan2(x,y)) + 360) % 360

def filter_fix(fix, prev=None, max_accuracy_m=40, max_speed_mps=60):
    # adaptado de Dossier trace.ts: descarta por precision y por salto fisico imposible
    acc = fix.get("accuracy_m")
    if acc is not None and acc > max_accuracy_m:
        return False, f"accuracy {acc}m > {max_accuracy_m}m"
    if prev and fix.get("ts") and prev.get("ts"):
        dt = (fix["ts"] - prev["ts"]) / 1000.0
        if dt > 0:
            d = haversine_m(prev["lat"], prev["lon"], fix["lat"], fix["lon"])
            v = d/dt
            if v > max_speed_mps:
                return False, f"speed {v:.1f}m/s > {max_speed_mps}m/s"
    return True, "ok"

def compute_target(user_lat, user_lon, target_lat, target_lon, target_alt_m=None, speed_mps=None):
    dist = haversine_m(user_lat, user_lon, target_lat, target_lon)
    bear = bearing_deg(user_lat, user_lon, target_lat, target_lon)
    eta = int(dist / max(speed_mps or 12.0, 1.0))
    return {"distance_m": int(dist), "bearing": round(bear,1), "altitude_m": int(target_alt_m or 0), "eta_s": eta}
