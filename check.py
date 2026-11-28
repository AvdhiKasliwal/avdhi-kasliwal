#!/usr/bin/env python3
"""Weather-network data checker.  Usage: python check.py <pack_folder>   -> ./flags.csv

No station ids or dates are hard-coded; every finding is derived from the pack.
Order matters: logger clocks are repaired in memory first, so that the
cross-station comparisons that follow line up in true time.
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

STEP = pd.Timedelta("10min")
CHANNELS = ["temp_c", "rh_pct", "pressure_hpa", "wind_kmh", "wind_dir_deg", "rain_mm", "ghi_wm2"]

# ---- thresholds (all in one place so they can be challenged) -----------------
CLOCK_TOL_S = 300          # GPS vs logger: normal jitter here is a few seconds
CLOCK_MIN_FIXES = 3
POS_TOL_KM = 0.5           # install sheet vs median GPS position
TEMP_LIMITS = (-35, 55)    # outside this is a fault code at these elevations
RH_OVER = 100.5
FLAT_HOURS = 6             # identical value this long = stuck
P_STEP_HPA = 2.0
WIND_RATIO = 2.0           # change in station/network wind ratio
RAIN_MISSED_MM = 10.0      # neighbours' rain while this gauge reads ~0
RAIN_DUMP_MM = 5.0         # one 10-min interval
HEAVY_RAIN_MM = 15.0       # daily total worth an explicit "keep"
GALE_KMH = 50.0            # 10-min mean wind worth an explicit "keep"
LOCAL_TEMP_C = 6.0         # departure from comparable stations worth explaining
SUN_BIAS_C = 1.8           # extra sunny-hour warmth over the station's own normal
SUN_BIAS_DAYS = 3
CHANGE_MIN_DAYS = 5

flags = []


def add(sid, channel, start, end, issue, action, note):
    note = note.replace(". Log ", "; log ")
    flags.append(dict(station_id=sid, channel=channel,
                      start_utc=pd.Timestamp(start).strftime("%Y-%m-%d %H:%M"),
                      end_utc=pd.Timestamp(end).strftime("%Y-%m-%d %H:%M"),
                      issue=issue, action=action, note=note))


def runs(mask, max_gap="0min"):
    """(start, end) of each run of True in a boolean time series."""
    t = mask.index[mask.fillna(False).values]
    out = []
    for x in t:
        if out and x - out[-1][1] <= STEP + pd.Timedelta(max_gap):
            out[-1][1] = x
        else:
            out.append([x, x])
    return out


# ---- loading ------------------------------------------------------------------
def nmea_ok(s):
    m = re.fullmatch(r"\$(.*)\*([0-9A-Fa-f]{2})", s.strip())
    if not m:
        return False
    c = 0
    for ch in m.group(1):
        c ^= ord(ch)
    return c == int(m.group(2), 16)


def degrees(v, hemi):
    v = float(v)
    d = int(v // 100)
    return (d + (v - 100 * d) / 60) * (-1 if hemi in "SW" else 1)


def read_gps(path):
    """Valid RMC fixes only: checksum correct and status 'A'."""
    rows = []
    if path.exists():
        for line in path.read_text(errors="replace").splitlines():
            logged, _, s = line.partition(",")
            if not s.startswith(("$GPRMC", "$GNRMC")) or not nmea_ok(s):
                continue
            f = s.split("*")[0].split(",")
            try:
                if f[2] != "A":
                    continue
                gps = pd.to_datetime(f[9] + f[1][:6], format="%d%m%y%H%M%S")
                rows.append((pd.Timestamp(logged), gps, degrees(f[3], f[4]), degrees(f[5], f[6])))
            except (ValueError, IndexError):
                continue
    return pd.DataFrame(rows, columns=["logged", "gps", "lat", "lon"])


def read_notes(pack):
    path = pack / "maintenance_log.md"
    if not path.exists():
        return []
    return [(pd.Timestamp(m[1]), m[2], m[3].strip()) for m in
            re.finditer(r"^(\d{4}-\d\d-\d\d)\s+(\S+)\s+(.*)$", path.read_text(errors="replace"), re.M)]


def cite(notes, sid, t, days=2):
    hit = [n for n in notes if n[1] == sid and abs((n[0] - t.normalize()).days) <= days]
    return f" Log {hit[0][0]:%d %b}: '{hit[0][2]}'" if hit else ""


# ---- per-station checks -------------------------------------------------------
def check_clock(sid, d, gps, notes):
    """Compare logger stamps with GPS time; shift affected rows (in file order)."""
    d["utc"] = d["timestamp_utc"]
    if gps.empty:
        return d
    off = (gps.gps - gps.logged).dt.total_seconds()          # + means logger is behind
    bad = off.abs() > CLOCK_TOL_S
    group = (bad != bad.shift()).cumsum()
    for _, g in gps[bad].groupby(group[bad]):
        if len(g) < CLOCK_MIN_FIXES:
            continue
        shift = pd.Timedelta(seconds=round(off[g.index].median() / 600) * 600)
        if shift == pd.Timedelta(0):
            continue
        first, last = g.logged.iloc[0], g.logged.iloc[-1]
        # Row range in file order. A backwards/forwards jump in the stamps marks the true onset.
        step = d.timestamp_utc.diff()
        jump = step[(step - (STEP - shift)).abs() <= STEP]
        jump = jump[[abs(d.timestamp_utc[i] - first) < pd.Timedelta("12h") for i in jump.index]]
        start = jump.index[0] if len(jump) else d.index[d.timestamp_utc >= first][0]
        end = d.index[d.timestamp_utc <= last + pd.Timedelta("2h")][-1]
        d.loc[start:end, "utc"] = d.loc[start:end, "timestamp_utc"] + shift
        h = shift.total_seconds() / 3600
        add(sid, "all", d.timestamp_utc[start], d.timestamp_utc[end], "logger clock wrong", "correct",
            f"GPS time differs from logger by {h:+.2f} h on {len(g)} fixes; add {h:+.2f} h to rows in this "
            f"file-order block (start/end are logger stamps)." + cite(notes, sid, d.timestamp_utc[start]))
    return d


def check_position(sid, meta, gps, start, end):
    if gps.empty:
        return
    lat, lon = gps.lat.median(), gps.lon.median()
    km = 111.2 * np.hypot(lat - meta.lat, (lon - meta.lon) * np.cos(np.radians(lat)))
    if km > POS_TOL_KM:
        add(sid, "metadata", start, end, "station coordinates wrong", "correct",
            f"Median of {len(gps)} GPS fixes is {lat:.4f},{lon:.4f}, {km:.1f} km from stations.csv "
            f"({meta.lat},{meta.lon}); use the GPS position.")


def check_records(sid, d, notes):
    """Duplicates and gaps. Returns the de-duplicated, true-time indexed frame."""
    repeat = d.duplicated(["utc"] + CHANNELS, keep="first")
    if repeat.any():
        for day, g in d[repeat].groupby(d[repeat].utc.dt.date):
            add(sid, "all", g.utc.min(), g.utc.max(), "records uploaded twice", "exclude",
                f"{len(g)} rows are exact copies of earlier rows; drop the second copy only." + cite(notes, sid, g.utc.min(), 1))
    x = d[~repeat].drop_duplicates("utc").set_index("utc").sort_index()
    gap = x.index.to_series().diff()
    for t, size in gap[gap > pd.Timedelta("30min")].items():
        a, b = t - size + STEP, t - STEP
        add(sid, "all", a, b, "no data received", "exclude",
            f"{int(size / STEP) - 1} intervals missing; treat as gaps, do not infill totals." + cite(notes, sid, a))
    return x[CHANNELS]


def check_values(sid, x, notes):
    """Impossible and stuck values. Bad samples are blanked so later tests ignore them."""
    t = x.temp_c
    for a, b in runs((t < TEMP_LIMITS[0]) | (t > TEMP_LIMITS[1]), "20min"):
        add(sid, "temp_c", a, b, "impossible temperature spike", "exclude",
            f"Reads {t[a]:.1f} C between ordinary neighbouring values (fault code, not weather).")
        x.loc[a:b, "temp_c"] = np.nan
    rh = x.rh_pct
    for a, b in runs(rh > RH_OVER, "6h"):
        add(sid, "rh_pct", a, b, "humidity above 100%", "exclude",
            f"Reaches {rh[a:b].max():.0f}%, which a working sensor cannot report." + cite(notes, sid, a, 5))
        x.loc[a:b, "rh_pct"] = np.nan
    for ch in ["temp_c", "rh_pct", "pressure_hpa", "wind_kmh", "wind_dir_deg"]:
        v = x[ch]
        block = (v != v.shift()).cumsum()
        for _, g in v.dropna().groupby(block):
            hours = (g.index[-1] - g.index[0]).total_seconds() / 3600
            saturated = ch == "rh_pct" and g.iloc[0] >= 99
            if hours >= FLAT_HOURS and not saturated:
                add(sid, ch, g.index[0], g.index[-1], "sensor stuck", "exclude",
                    f"Exactly {g.iloc[0]} for {hours:.0f} h while time of day and neighbours changed.")
                x.loc[g.index, ch] = np.nan


# ---- network checks -----------------------------------------------------------
def best_split(s):
    """Largest level shift in a series: (first index after, before median, after median, fit gain)."""
    s = s.dropna()
    n = len(s)
    if n < 2 * CHANGE_MIN_DAYS:
        return None
    total = (s - s.median()).abs().sum()
    best = None
    for i in range(CHANGE_MIN_DAYS, n - CHANGE_MIN_DAYS + 1):
        a, b = s.iloc[:i], s.iloc[i:]
        cost = (a - a.median()).abs().sum() + (b - b.median()).abs().sum()
        if best is None or cost < best[0]:
            best = (cost, s.index[i], a.median(), b.median())
    gain = 1 - best[0] / total if total else 0
    return best[1], best[2], best[3], gain


def refine(series, around, before, after):
    """Pin a daily change point to the sample that best separates the two levels."""
    w = series[around - pd.Timedelta("48h"): around + pd.Timedelta("48h")].dropna()
    if w.empty:
        return around
    ca = np.minimum((w - before).abs(), abs(after - before)).values
    cb = np.minimum((w - after).abs(), abs(after - before)).values
    cost = np.r_[0, ca.cumsum()] + np.r_[cb[::-1].cumsum()[::-1], 0]
    return w.index[min(int(cost.argmin()), len(w) - 1)]


def check_pressure(W, notes):
    P = W["pressure_hpa"]
    for sid in P:
        others = [o for o in P if o != sid]
        if len(others) < 3:
            return
        pairs = pd.DataFrame({o: P[sid] - P[o] for o in others})
        pairs = pairs - pairs.iloc[: 7 * 144].median()           # remove elevation difference
        diff = pairs.median(axis=1)
        sp = best_split(diff.resample("D").median())
        if not sp or abs(sp[2] - sp[1]) < P_STEP_HPA or sp[3] < 0.5:
            continue
        t = refine(diff.rolling(7, center=True, min_periods=1).median(), sp[0], sp[1], sp[2])
        jump = sp[2] - sp[1]
        add(sid, "pressure_hpa", t, P[sid].last_valid_index(), "step offset in pressure", "correct",
            f"Offset against the other stations steps by {jump:+.1f} hPa and stays; subtract {jump:.1f} hPa "
            f"from this point." + cite(notes, sid, t))


def check_wind(W, notes):
    V = W["wind_kmh"]
    for sid in V:
        ref = V.drop(columns=sid).median(axis=1)
        ratio = np.log((V[sid].resample("D").mean() + 0.5) / (ref.resample("D").mean() + 0.5))
        sp = best_split(ratio)
        if not sp or abs(sp[2] - sp[1]) < np.log(WIND_RATIO) or sp[3] < 0.35:
            continue
        fine = np.log((V[sid] + 0.5) / (ref + 0.5))
        t = refine(fine, sp[0], sp[1], sp[2])
        a, b = V[sid][:t - STEP], V[sid][t:]
        factor = (a.sum() / ref[a.index].sum()) / (b.sum() / ref[b.index].sum())
        unit = next((f" (close to {n}, {u})" for u, n in
                     (("m/s logged as km/h", 3.6), ("mph logged as km/h", 1.609), ("knots logged as km/h", 1.852))
                     if abs(factor / n - 1) < 0.08), "")
        fix = next((n for n in (3.6, 1.852, 1.609) if abs(factor / n - 1) < 0.08), factor)
        action = "correct" if unit else "exclude"
        how = f"multiply by {fix:.2f}" if unit else "no known unit explains it, so do not rescale"
        add(sid, "wind_kmh", t, V[sid].last_valid_index(), "wind speed scale changed", action,
            f"Ratio to the other stations changed by a factor of {factor:.2f}{unit}; {how}." + cite(notes, sid, t))


def check_rain(W, notes):
    R = W["rain_mm"]
    for sid in R:
        ref = R.drop(columns=sid).median(axis=1)
        own_day = R[sid].resample("D").sum(min_count=1)
        net_day = R.drop(columns=sid).resample("D").sum(min_count=1).median(axis=1)
        dumps = (R[sid] >= RAIN_DUMP_MM) & (ref.rolling(13, center=True, min_periods=1).sum() < 1)
        for a, b in runs(dumps, "60min"):
            add(sid, "rain_mm", a, b, "false rain burst", "exclude",
                f"{R[sid][a:b].sum():.1f} mm in {int((b - a) / STEP) + 1} intervals while the other stations "
                f"were dry." + cite(notes, sid, a, 1))
        # blocked gauge: successive wet days (for neighbours) on which this one records almost nothing
        missed, first, last = 0.0, None, None

        def close():
            if missed >= RAIN_MISSED_MM:
                hours = ref[first:last + pd.Timedelta("1D") - STEP]
                start = hours[hours > 0].index.min()
                dumped = dumps[first:]
                end = dumped[dumped].index.min() - STEP if dumped.any() else last + pd.Timedelta("1D") - STEP
                if pd.notna(end) and end - last > pd.Timedelta("5D"):
                    end = last + pd.Timedelta("1D") - STEP
                add(sid, "rain_mm", start, end, "rain gauge not registering", "exclude",
                    f"Recorded about zero while the median of the other stations had {missed:.0f} mm."
                    + cite(notes, sid, end, 3))

        for day in own_day.index:
            if net_day[day] >= 1 and own_day[day] <= 0.1 * net_day[day]:
                first = first or day
                last, missed = day, missed + net_day[day]
            elif own_day[day] > 0.2 or (net_day[day] >= 1):
                close()
                missed, first, last = 0.0, None, None
        close()


def neighbours(sid, meta, cols):
    """Stations at a comparable elevation (within 600 m); all others if fewer than three."""
    near = [o for o in cols if o != sid and abs(meta.elevation_m[o] - meta.elevation_m[sid]) <= 600]
    return near if len(near) >= 3 else [o for o in cols if o != sid]


def check_sun_bias(W, meta, notes):
    """Temperature that runs hot only in sunshine (shield or siting problem)."""
    T, G = W["temp_c"], W["ghi_wm2"].median(axis=1)
    for sid in T:
        if sum(abs(meta.elevation_m[o] - meta.elevation_m[sid]) <= 600 for o in T.columns if o != sid) < 3:
            continue                        # no comparable station (e.g. a lone mountain site)
        res = T[sid] - T[neighbours(sid, meta, T.columns)].median(axis=1)
        day = res[G > 500].resample("D").agg(["mean", "count"])
        day = day["mean"].where(day["count"] >= 12).dropna()
        night = res[G < 5].resample("D").mean()
        if len(day) < 10:
            continue
        excess = day - day.median()
        hot = excess[(excess > SUN_BIAS_C) & (night.reindex(excess.index) < night.median() + 1)]
        groups = []
        for t in hot.index:
            # days without enough sun do not break a run; cool sunny days do
            if groups and len(excess[groups[-1][-1]:t]) == 2:
                groups[-1].append(t)
            else:
                groups.append([t])
        for g in groups:
            if len(g) >= SUN_BIAS_DAYS:
                add(sid, "temp_c", g[0], g[-1] + pd.Timedelta("1D") - STEP, "reads hot in sunshine", "exclude",
                    f"Sunny-hour excess over other stations averages {excess[g].mean():.1f} C above this station's "
                    f"normal (peak day {excess[g].max():.1f} C) while nights are not warmer."
                    + "".join(f" Log {n[0]:%d %b}: '{n[2]}'" for n in notes if n[1] == sid and 'paint' in n[2].lower()))


def check_keep(W, meta, notes):
    """Things a simple range or spike test would reject but the evidence supports."""
    def merged(mask_by_day, sid, channel, issue, note_for):
        for a, b in runs_daily(mask_by_day):
            end = b + pd.Timedelta("1D") - STEP
            add(sid, channel, a, end, issue, "keep", note_for(a, end))

    def runs_daily(mask):
        out = []
        for t in mask[mask].index:
            if out and t - out[-1][1] == pd.Timedelta("1D"):
                out[-1][1] = t
            else:
                out.append([t, t])
        return out

    R = W["rain_mm"].resample("D").sum(min_count=1)
    wet = R.median(axis=1)
    for sid in R:
        merged((R[sid] >= HEAVY_RAIN_MM) & (wet >= RAIN_MISSED_MM), sid, "rain_mm", "heavy rain",
               lambda a, b: f"{R[sid][a:b].sum():.1f} mm; network median over the same days "
                            f"{wet[a:b].sum():.1f} mm, so it is a real storm.")
    V = W["wind_kmh"]
    net = (V.rolling("6h").max() > 30).sum(axis=1) >= len(V.columns) / 2
    for sid in V:
        merged(((V[sid] > GALE_KMH) & net).resample("D").sum() > 0, sid, "wind_kmh", "strong wind",
               lambda a, b: f"Peak {V[sid][a:b].max():.0f} km/h while at least half the network was also windy.")
    # smooth local temperature departures (cold pools, downslope warmth): odd, but physical
    T = W["temp_c"]
    for sid in T:
        if sum(abs(meta.elevation_m[o] - meta.elevation_m[sid]) <= 600 for o in T.columns if o != sid) < 3:
            continue                        # no comparable station (e.g. a lone mountain site)
        res = T[sid] - T[neighbours(sid, meta, T.columns)].median(axis=1)
        res = res - res.median()
        for a, b in runs(res.abs() > LOCAL_TEMP_C, "30min"):
            seg = T[sid][a - STEP:b + STEP]
            hot_flag = any(f["station_id"] == sid and f["channel"] in ("temp_c", "all") and f["action"] != "keep"
                           and pd.Timestamp(f["start_utc"]) <= b and pd.Timestamp(f["end_utc"]) >= a for f in flags)
            if b - a >= pd.Timedelta("2h") and seg.diff().abs().max() < 3 and seg.nunique() > 5 and not hot_flag:
                add(sid, "temp_c", a, b, "local temperature departure", "keep",
                    f"Up to {res[a:b].abs().max():.1f} C from comparable stations, but it builds and fades smoothly "
                    f"(largest 10-min step {seg.diff().abs().max():.1f} C): local weather such as pooled cold air.")


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python check.py <pack_folder>")
    pack = Path(sys.argv[1])
    if not (pack / "stations.csv").exists():          # allow one level of nesting after unzip
        found = list(pack.glob("*/stations.csv"))
        if not found:
            sys.exit(f"no stations.csv in {pack}")
        pack = found[0].parent
    meta = pd.read_csv(pack / "stations.csv").set_index("station_id")
    notes = read_notes(pack)
    X = {}
    for sid, m in meta.iterrows():
        path = pack / "data" / f"{sid}.csv"
        if not path.exists():
            print(f"warning: no data file for {sid}", file=sys.stderr)
            continue
        d = pd.read_csv(path, parse_dates=["timestamp_utc"])
        for ch in CHANNELS:
            d[ch] = pd.to_numeric(d.get(ch), errors="coerce")
        gps = read_gps(pack / "gps" / f"{sid}.nmea")
        d = check_clock(sid, d, gps, notes)
        check_position(sid, m, gps, d.utc.min(), d.utc.max())
        x = check_records(sid, d, notes)
        check_values(sid, x, notes)
        X[sid] = x
    W = {ch: pd.DataFrame({s: x[ch] for s, x in X.items()}).sort_index() for ch in CHANNELS}
    if len(X) >= 3:
        check_pressure(W, notes)
        check_wind(W, notes)
        check_rain(W, notes)
        check_sun_bias(W, meta, notes)
        check_keep(W, meta, notes)
    cols = ["station_id", "channel", "start_utc", "end_utc", "issue", "action", "note"]
    out = pd.DataFrame(flags, columns=cols).sort_values(["station_id", "start_utc", "channel"])
    out.to_csv("flags.csv", index=False)
    print(f"flags.csv: {len(out)} rows  " + out.action.value_counts().to_dict().__str__())


if __name__ == "__main__":
    main()
