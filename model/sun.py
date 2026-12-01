"""Sun position at the site, the terrain horizon, and when each wall gets sun.

Solar position: NOAA's simplified algorithm (good to ~0.1° – plenty for shading).
Horizon: compass azimuth → elevation (°) of the terrain, e.g. from PVGIS, optionally
calibrated against observations ("the sun goes behind the mountain at 18:30 at midsummer").
"""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def solar_position(dt: datetime, lat: float, lon: float) -> tuple[float, float]:
    """(azimuth from north, clockwise, elevation incl. refraction) in degrees for an aware datetime."""
    u = dt.astimezone(timezone.utc)
    jd = (u - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400 + 2451545.0
    T = (jd - 2451545.0) / 36525
    L0 = (280.46646 + T * (36000.76983 + 0.0003032 * T)) % 360
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    Mr = math.radians(M)
    C = (math.sin(Mr) * (1.914602 - T * (0.004817 + 0.000014 * T)) + math.sin(2 * Mr) * (0.019993 - 0.000101 * T)
         + math.sin(3 * Mr) * 0.000289)
    lam = L0 + C - 0.00569 - 0.00478 * math.sin(math.radians(125.04 - 1934.136 * T))
    eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60
    eps = math.radians(eps0 + 0.00256 * math.cos(math.radians(125.04 - 1934.136 * T)))
    decl = math.asin(math.sin(eps) * math.sin(math.radians(lam)))
    y = math.tan(eps / 2) ** 2
    L0r = math.radians(L0)
    eot = 4 * math.degrees(y * math.sin(2 * L0r) - 2 * e * math.sin(Mr) + 4 * e * y * math.sin(Mr) * math.cos(2 * L0r)
                           - 0.5 * y * y * math.sin(4 * L0r) - 1.25 * e * e * math.sin(2 * Mr))   # minutes
    minutes = u.hour * 60 + u.minute + u.second / 60
    tst = (minutes + eot + 4 * lon) % 1440
    ha = math.radians(tst / 4 - 180)
    la = math.radians(lat)
    cz = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    zen = math.acos(max(-1, min(1, cz)))
    el = 90 - math.degrees(zen)
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(la) - math.tan(decl) * math.cos(la))) + 180
    if el > -0.575:                                  # atmospheric refraction (Saemundsson, simplified)
        el += 1.02 / math.tan(math.radians(el + 10.3 / (el + 5.11))) / 60
    return az % 360, el


def horizon_at(az: float, horizon: list) -> float:
    """Terrain elevation (°) in compass direction az, linear between the profile points."""
    pts = sorted(horizon)
    for (a0, h0), (a1, h1) in zip(pts, pts[1:] + [(pts[0][0] + 360, pts[0][1])]):
        aa = az if az >= a0 else az + 360
        if a0 <= aa <= a1:
            return h0 + (h1 - h0) * (aa - a0) / (a1 - a0) if a1 != a0 else h0
    return pts[0][1]


def calibrate(horizon: list, observations: list, lat: float, lon: float, tz: ZoneInfo) -> tuple[list, list]:
    """Raise/lower the terrain around each observed sunset/sunrise so the sun meets the
    horizon at the observed time. Within ±spread° of the observed azimuth the profile is
    scaled smoothly (full at the centre, fading to zero at the edges)."""
    out = [list(p) for p in horizon]
    notes = []
    for ob in observations:
        mo, dd = (int(v) for v in ob["date"].split("-"))
        hh, mm = (int(v) for v in ob["time"].split(":"))
        dt = datetime(ob.get("year", 2026), mo, dd, hh, mm, tzinfo=tz)
        az, el = solar_position(dt, lat, lon)
        h0 = horizon_at(az, out)
        factor = el / h0 if h0 > 0.5 else 1.0
        spread = ob.get("spread", 60)
        for p in out:
            d = min(abs(p[0] - az), 360 - abs(p[0] - az))
            if d < spread:
                w = 0.5 * (1 + math.cos(math.pi * d / spread))
                p[1] = round(p[1] * (1 + (factor - 1) * w), 1)
        notes.append(dict(observation=ob, azimuth=az, sun_elevation=el, before=h0, factor=factor))
    return [tuple(p) for p in out], notes


def day_profile(day: date, lat: float, lon: float, horizon: list, tz: ZoneInfo, step_min: int = 5):
    """Samples over one local day: (time, azimuth, elevation, above_terrain)."""
    t = datetime.combine(day, time(0, 0), tzinfo=tz)
    out = []
    for k in range(0, 24 * 60, step_min):
        dt = t + timedelta(minutes=k)
        az, el = solar_position(dt, lat, lon)
        out.append((dt, az, el, el > horizon_at(az, horizon) and el > 0))
    return out


def intervals(samples, pred) -> list[tuple[datetime, datetime]]:
    res, start = [], None
    for s in samples:
        if pred(s) and start is None:
            start = s[0]
        elif not pred(s) and start is not None:
            res.append((start, s[0])); start = None
    if start is not None:
        res.append((start, samples[-1][0] + timedelta(minutes=5)))
    return res


def fmt(iv) -> str:
    if not iv:
        return "ingen sol"
    if len(iv) == 1 and iv[0][0].hour == 0 and iv[0][0].minute == 0 and (iv[0][1] - iv[0][0]) >= timedelta(hours=23, minutes=50):
        return "hele døgnet"
    return ", ".join(f"{a:%H:%M}–{b:%H:%M}".replace("00:00–", "00:00–") for a, b in iv)


def site_summary(cfg) -> dict | None:
    """Key dates: when the sun is above the terrain, and when each wall is in sun."""
    site = cfg.get("site")
    if not site:
        return None
    tz = ZoneInfo(site.get("timezone", "Europe/Oslo"))
    lat, lon = site["lat"], site["lon"]
    horizon, notes = calibrate(site["horizon"], site.get("observations", []), lat, lon, tz)
    fa = site["front_azimuth"]
    walls = {"front": fa, "bakside": fa + 180, "venstre gavl": fa + 90, "høyre gavl": fa - 90}
    year = site.get("year", 2026)
    days = [("21. mars", date(year, 3, 21)), ("1. mai", date(year, 5, 1)), ("21. juni", date(year, 6, 21)),
            ("1. august", date(year, 8, 1)), ("21. sept", date(year, 9, 21)), ("1. nov", date(year, 11, 1)),
            ("21. des", date(year, 12, 21))]
    rows = []
    for label, d in days:
        s = day_profile(d, lat, lon, horizon, tz)
        sun = intervals(s, lambda x: x[3])
        max_el = max(x[2] for x in s)
        wall = {}
        for name, n in walls.items():
            wall[name] = intervals(s, lambda x, n=n: x[3] and math.cos(math.radians(x[1] - n)) > 0.05)
        geo = intervals(s, lambda x: x[2] > 0)
        rows.append(dict(label=label, date=d, sun=sun, max_el=max_el, walls=wall, geo=geo))
    return dict(lat=lat, lon=lon, horizon=horizon, notes=notes, rows=rows, walls=walls, tz=str(tz))
