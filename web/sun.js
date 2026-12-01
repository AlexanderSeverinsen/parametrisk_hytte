// Sun position at the site (NOAA's simplified algorithm, same as model/sun.py) and the
// terrain horizon, for the sun controls on the page. All angles in degrees;
// azimuth is compass (0 = north, 90 = east).

const rad = (d) => (d * Math.PI) / 180, deg = (r) => (r * 180) / Math.PI;

export function solarPosition(dateUtc, lat, lon) {
  const jd = dateUtc.getTime() / 86400000 + 2440587.5;
  const T = (jd - 2451545) / 36525;
  const L0 = (280.46646 + T * (36000.76983 + 0.0003032 * T)) % 360;
  const M = 357.52911 + T * (35999.05029 - 0.0001537 * T);
  const e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T);
  const Mr = rad(M);
  const C = Math.sin(Mr) * (1.914602 - T * (0.004817 + 0.000014 * T)) + Math.sin(2 * Mr) * (0.019993 - 0.000101 * T)
    + Math.sin(3 * Mr) * 0.000289;
  const lam = L0 + C - 0.00569 - 0.00478 * Math.sin(rad(125.04 - 1934.136 * T));
  const eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60;
  const eps = rad(eps0 + 0.00256 * Math.cos(rad(125.04 - 1934.136 * T)));
  const decl = Math.asin(Math.sin(eps) * Math.sin(rad(lam)));
  const y = Math.tan(eps / 2) ** 2, L0r = rad(L0);
  const eot = 4 * deg(y * Math.sin(2 * L0r) - 2 * e * Math.sin(Mr) + 4 * e * y * Math.sin(Mr) * Math.cos(2 * L0r)
    - 0.5 * y * y * Math.sin(4 * L0r) - 1.25 * e * e * Math.sin(2 * Mr));
  const minutes = dateUtc.getUTCHours() * 60 + dateUtc.getUTCMinutes() + dateUtc.getUTCSeconds() / 60;
  const tst = (((minutes + eot + 4 * lon) % 1440) + 1440) % 1440;
  const ha = rad(tst / 4 - 180), la = rad(lat);
  const cz = Math.sin(la) * Math.sin(decl) + Math.cos(la) * Math.cos(decl) * Math.cos(ha);
  let el = 90 - deg(Math.acos(Math.max(-1, Math.min(1, cz))));
  const az = (deg(Math.atan2(Math.sin(ha), Math.cos(ha) * Math.sin(la) - Math.tan(decl) * Math.cos(la))) + 180 + 360) % 360;
  if (el > -0.575) el += 1.02 / Math.tan(rad(el + 10.3 / (el + 5.11))) / 60;
  return { az, el };
}

export function horizonAt(az, horizon) {
  const pts = [...horizon].sort((a, b) => a[0] - b[0]);
  for (let i = 0; i < pts.length; i++) {
    const [a0, h0] = pts[i];
    const [a1r, h1] = pts[(i + 1) % pts.length];
    const a1 = i + 1 < pts.length ? a1r : a1r + 360;
    const aa = az >= a0 ? az : az + 360;
    if (aa >= a0 && aa <= a1) return a1 === a0 ? h0 : h0 + ((h1 - h0) * (aa - a0)) / (a1 - a0);
  }
  return pts[0][1];
}

// Norwegian local time → UTC (CET +1, CEST +2 from the last Sunday in March to the last Sunday in October, 01:00 UTC)
function lastSunday(year, month) {          // month 0-based
  const d = new Date(Date.UTC(year, month + 1, 0));
  d.setUTCDate(d.getUTCDate() - d.getUTCDay());
  return d;
}
export function localToUtc(year, dayOfYear, minutes) {
  const base = Date.UTC(year, 0, dayOfYear, 0, minutes);       // the local clock reading, as if it were UTC
  const start = lastSunday(year, 2).getTime() + 3600000, end = lastSunday(year, 9).getTime() + 3600000;
  const t = base - 3600000;                                       // UTC if it is winter time
  const dst = t >= start && t < end;
  return new Date(base - (dst ? 2 : 1) * 3600000);
}

export function sunAt(site, dayOfYear, minutes) {
  const { az, el } = solarPosition(localToUtc(site.year ?? 2026, dayOfYear, minutes), site.lat, site.lon);
  const terrain = horizonAt(az, site.horizon);
  return { az, el, terrain, visible: el > 0 && el > terrain };
}

// Intervals ([start, end] in minutes) when the sun is above the terrain on a day
export function dayIntervals(site, dayOfYear, pred = (s) => s.visible, step = 5) {
  const out = [];
  let start = null;
  for (let m = 0; m <= 1440; m += step) {
    const on = m < 1440 && pred(sunAt(site, dayOfYear, m));
    if (on && start === null) start = m;
    if (!on && start !== null) { out.push([start, m]); start = null; }
  }
  return out;
}

export const hhmm = (m) => `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

const DIRS = ["N", "NNØ", "NØ", "ØNØ", "Ø", "ØSØ", "SØ", "SSØ", "S", "SSV", "SV", "VSV", "V", "VNV", "NV", "NNV"];
export const compass = (az) => DIRS[Math.round(az / 22.5) % 16];

// Compass direction + elevation → unit vector in scene coordinates (y up).
// Model: front (-y) faces frontAz; +x faces frontAz - 90. Scene = (x, z, -y).
export function sunVector(az, el, frontAz) {
  const ce = Math.cos(rad(el));
  const xm = Math.cos(rad(az - (frontAz - 90))) * ce;
  const ym = Math.cos(rad(az - (frontAz + 180))) * ce;
  return [xm, Math.sin(rad(el)), -ym];
}
