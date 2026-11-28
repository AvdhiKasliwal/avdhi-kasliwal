#!/usr/bin/env python3
"""Build report.html:  python make_report.py <pack_folder>   (run check.py first).

The grid, strips and charts come from flags.csv and the pack. The wording of the
recommendation is a human judgement about THIS pack and is typed below.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

pack = Path(sys.argv[1])
flags = pd.read_csv("flags.csv", parse_dates=["start_utc", "end_utc"])
meta = pd.read_csv(pack / "stations.csv").set_index("station_id")
raw = {s: pd.read_csv(pack / "data" / f"{s}.csv", parse_dates=["timestamp_utc"]) for s in meta.index}


def series(ch):
    out = {}
    for s, d in raw.items():
        x = d.drop_duplicates("timestamp_utc").set_index("timestamp_utc")[ch].sort_index()
        out[s] = x
    return pd.DataFrame(out)


days = pd.date_range("2025-03-01", "2025-04-11")
bad = flags[flags.action != "keep"]


def d(t):
    return f"{t.day} {t:%b}"


# ---- six-week strip ------------------------------------------------------------
def strip():
    L, W, H = 190, 12, 17
    o = [f'<svg viewBox="0 0 {L + W * len(days) + 4} {H * len(meta) + 18}" width="100%" role="img" aria-label="Problems by station and day">']
    for i, t in enumerate(days):
        if t.dayofweek == 5 or i == 0:
            o.append(f'<text x="{L + i * W}" y="9" class="ax">{d(t)}</text>')
    for r, (s, m) in enumerate(meta.iterrows()):
        y = 14 + r * H
        o.append(f'<text x="0" y="{y + 11}" class="lab"><tspan font-weight="700">{s}</tspan> {m["name"]}</text>')
        f = bad[(bad.station_id == s) & (bad.channel != "metadata")]
        for i, t in enumerate(days):
            hit = f[(f.start_utc < t + pd.Timedelta("1D")) & (f.end_utc >= t)]
            cls = "ex" if (hit.action == "exclude").any() else "co" if len(hit) else "ok"
            o.append(f'<rect x="{L + i * W}" y="{y}" width="{W - 1.5}" height="{H - 3}" class="{cls}"/>')
            if cls == "co":
                o.append(f'<line x1="{L + i * W + 1}" y1="{y + H - 4}" x2="{L + i * W + W - 2.5}" y2="{y + 1}" class="hatch"/>')
    return "".join(o) + "</svg>"


# ---- small evidence charts -----------------------------------------------------
def chart(lines, title, caption, mark=None, zero=False):
    W, H, L, B, T = 340, 112, 34, 16, 6
    vals = pd.concat([l[0] for l in lines])
    lo, hi = float(vals.min()), float(vals.max())
    if zero:
        lo = min(lo, 0)
    raw_step = (hi - lo) / 3 or 1
    mag = 10 ** np.floor(np.log10(raw_step))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw_step)
    lo, hi = np.floor(lo / step) * step, np.ceil(hi / step) * step
    X = lambda t: L + (W - L - 4) * (t - days[0]) / (days[-1] - days[0])
    Y = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo))
    o = [f'<figure><h4>{title}</h4><svg viewBox="0 0 {W} {H}" width="100%">']
    for v in np.arange(lo, hi + step / 2, step):
        o.append(f'<line x1="{L}" x2="{W}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/><text x="{L - 4}" y="{Y(v) + 3:.1f}" class="ax" text-anchor="end">{v:g}</text>')
    for t in (days[0], pd.Timestamp("2025-03-15"), pd.Timestamp("2025-04-01")):
        o.append(f'<text x="{X(t):.1f}" y="{H - 4}" class="ax">{d(t)}</text>')
    if mark is not None:
        o.append(f'<line x1="{X(mark):.1f}" x2="{X(mark):.1f}" y1="{T}" y2="{H - B}" class="mark"/>')
    for s, cls in lines:
        pts = " ".join(f"{X(t):.1f},{Y(v):.1f}" for t, v in s.dropna().items())
        o.append(f'<polyline points="{pts}" class="{cls}"/>')
    return "".join(o) + f"</svg><figcaption>{caption}</figcaption></figure>"


T, G, V, P, R = (series(c) for c in ["temp_c", "ghi_wm2", "wind_kmh", "pressure_hpa", "rain_mm"])
sun = G.median(axis=1) > 500
near = [s for s in meta.index if s != "S04" and abs(meta.elevation_m[s] - meta.elevation_m["S04"]) <= 600]
heat = (T.S04 - T[near].median(axis=1))[sun].resample("D").mean()
heat -= heat.median()
rain_own = R.S04.resample("D").sum().cumsum()
rain_net = R.drop(columns="S04").resample("D").sum().median(axis=1).cumsum()
wind = V.S07.resample("D").mean() / V.drop(columns="S07").median(axis=1).resample("D").mean()
press = (P.S02 - P.S05).resample("D").median()

charts = "".join([
    chart([(heat, "bad")], "S04: extra warmth in sunshine (°C)",
          "Compared with similar stations, above S04's own normal. It climbs in the last week. Nights do not.", zero=False),
    chart([(rain_net, "ref"), (rain_own, "bad")], "S04: rain total so far (mm)",
          "Red is S04, grey the other stations. Flat through the 29 Mar storm, then a jump when cleaned on 2 Apr."),
    chart([(wind, "bad")], "S07: wind ÷ the other stations’ wind",
          "Drops to about a quarter on 26 Mar, the day the new anemometer went on.", mark=pd.Timestamp("2025-03-26"), zero=True),
    chart([(press, "bad")], "S02 minus S05 pressure (hPa)",
          "A clean step on 21 Mar, the day the pressure board was swapped.", mark=pd.Timestamp("2025-03-21")),
])

# ---- usability grid ------------------------------------------------------------
U = '<td class="u">use</td>'
C = lambda t: f'<td class="c">{t}</td>'
X_ = lambda t: f'<td class="x">{t}</td>'
cols = ["Temp.", "Humidity", "Pressure", "Wind speed", "Wind dir.", "Rain", "Sunlight"]
grid = {s: [U] * 7 for s in meta.index}
grid["S02"][2] = C("−6.7 hPa from 21 Mar")
grid["S03"][0] = X_("drop 18–21 Mar + 4 spikes")
grid["S04"][0] = X_("drop 7–11 Apr")
grid["S04"][5] = X_("drop 29 Mar – 2 Apr")
grid["S05"][1] = X_("drop 7–11 Mar")
grid["S06"] = [C("+6 h from 24 Mar")] * 7
grid["S07"][3] = C("×3.6 from 26 Mar")
table = "<table><tr><th>Station</th>" + "".join(f"<th>{c}</th>" for c in cols) + "</tr>" + "".join(
    f'<tr><th>{s}</th>{"".join(v)}</tr>' for s, v in grid.items()) + "</table>"

# The typed text above and below must still agree with the checker.
expected = {("S02", "pressure_hpa"), ("S03", "temp_c"), ("S04", "temp_c"), ("S04", "rain_mm"), ("S05", "rh_pct"),
            ("S05", "metadata"), ("S06", "all"), ("S07", "wind_kmh"), ("S08", "all")}
found = set(zip(bad.station_id, bad.channel))
if found != expected:
    sys.exit(f"flags.csv no longer matches the written report; update the text. Difference: {found ^ expected}")

CSS = """
@page{size:A4;margin:11mm 12mm}
*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font:9.6pt/1.38 'Source Sans 3','Segoe UI',Helvetica,Arial,sans-serif;color:#1c2321;margin:0 auto;max-width:186mm;background:#fff}
h1,h2{font-family:Georgia,'Times New Roman',serif;font-weight:600;margin:0}
h1{font-size:19pt} h2{font-size:12.5pt;margin:11px 0 5px;border-bottom:1.5px solid #1c2321;padding-bottom:2px}
h4{margin:0 0 2px;font-size:9.2pt} p{margin:4px 0}
.sub{color:#5b635f;margin:1px 0 8px}
.order{border:2px solid #1c2321;padding:8px 11px;display:grid;grid-template-columns:36% 1fr;gap:12px}
.order .big{font:600 25pt/1.05 Georgia,serif;color:#9b2d20;margin:2px 0 4px}
.order ol{margin:2px 0;padding-left:17px} .order li{margin-bottom:3px}
table{border-collapse:collapse;width:100%;table-layout:fixed;font-size:8.4pt}
th,td{border:1px solid #fff;padding:3px 4px;text-align:left;vertical-align:middle}
th{font-weight:700}
td.u{background:#e8eeea;color:#4c5a52} td.c{background:#f6dfa4} td.x{background:#9b2d20;color:#fff}
svg text.ax{font-size:8px;fill:#5b635f} svg text.lab{font-size:9px;fill:#1c2321}
rect.ok{fill:#e8eeea} rect.co{fill:#f0cd6c} rect.ex{fill:#9b2d20} .hatch{stroke:#6b4e00;stroke-width:1}
.key span{display:inline-block;width:9px;height:9px;margin:0 3px 0 10px}
.page2{break-before:page}
.charts{display:grid;grid-template-columns:1fr 1fr;gap:8px 14px} figure{margin:0} figcaption{font-size:8.3pt;color:#454d49}
polyline{fill:none;stroke-width:1.6} polyline.bad{stroke:#9b2d20} polyline.ref{stroke:#8b928e;stroke-dasharray:4 2}
line.grid{stroke:#e3e6e4} line.mark{stroke:#1c2321;stroke-dasharray:2 2}
ul{margin:3px 0;padding-left:16px} li{margin-bottom:2px}
@media screen{body{padding:16px}}
"""

html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Ridgeline network health, 1 Mar to 11 Apr 2025</title><style>{CSS}</style></head><body>
<h1>Ridgeline weather network: what to do on Monday</h1>
<p class="sub">Eight stations, 1 March to 11 April 2025. This is six weeks, not the whole spring, so any summary should say so.</p>

<div class="order">
 <div>
  <div>Send the technician to</div>
  <div class="big">S04<br><span style="font-size:13pt">Foothills Community Garden</span></div>
  <p>Its temperature reads <b>increasingly hot in sunshine</b>, up to the last day we have. We do not know why, and it
  <b>cannot be repaired afterwards</b> on a computer. Every sunny day until it is fixed is lost.</p>
 </div>
 <div>
  <b>One hour, in this order</b>
  <ol>
   <li><b>Before touching anything,</b> photograph the radiation shield, the post and everything within 2 m.</li>
   <li>Is the shield cracked, tilted, dirty, blocked by plants or nesting material, or next to something new that reflects or gives off heat?</li>
   <li>Hold a trusted thermometer, shaded, beside the shield for 15 minutes in sun. Write down both readings and the time.</li>
   <li>Ask the garden committee what changed around 6 April. The post was painted white on 15 March; that may add reflected heat, but does not by itself explain why it worsened three weeks later.</li>
   <li>Rain gauge: it was cleaned on 2 April. Check it is clear and level, and that a slowly poured, measured cup of water registers. Tell us the time so the test rain can be removed.</li>
  </ol>
 </div>
</div>

<h2>Which data can go in the spring summary?</h2>
{table}
<p class="key"><span style="background:#e8eeea;margin-left:0"></span>use as recorded<span style="background:#f6dfa4"></span>use after the stated correction<span style="background:#9b2d20"></span>leave out those dates (the rest of the period is fine)</p>
<ul>
 <li><b>All stations:</b> where data is missing, do not quote a total or average as if it were complete. S08 has nothing from 16 Mar 14:00 to 18 Mar 01:30 UTC, and sent 5 Apr twice (delete one copy).</li>
 <li><b>S01 is a mountain station</b> (2,913 m). Report it on its own; do not average it with the others. Its rain gauge is probably unheated and 50 of its 80 mm were recorded below −1 °C, so treat its precipitation as uncertain.</li>
 <li><b>S05 map position is wrong</b> on the install sheet: its GPS says 39.7540, −104.8957, about 20 km north.</li>
 <li><b>The 29 March rain and the windy days in mid-March are real.</b> Several stations agree. Do not delete them for looking extreme.</li>
</ul>

<h2>When each problem happened</h2>
{strip()}
<p class="key"><span style="background:#f0cd6c;margin-left:0"></span>needs a correction<span style="background:#9b2d20"></span>something must be left out that day (one variable or all)</p>

<div class="page2">
<h2 style="margin-top:0">Why we say so</h2>
<div class="charts">{charts}</div>

<h2>Jobs that need no visit</h2>
<table style="table-layout:auto">
<tr><th>Who / where</th><th>Do this</th></tr>
<tr><td class="u">Fire station, S06</td><td class="u">Phone them: set the logger clock to <b>UTC</b>, not local time, and check why GPS is not correcting it. It has been 6 hours behind since the battery swap on 24 Mar. Still wrong on 11 Apr.</td></tr>
<tr><td class="u">Riverbend Farm, S07</td><td class="u">Ask for the new anemometer’s model and its output unit. The data suggest metres per second recorded as km/h. Set the logger accordingly, and tell us the date so ×3.6 stops then.</td></tr>
<tr><td class="u">Whoever handles data</td><td class="u">Apply the corrections in the grid, fix S05’s coordinates, delete S08’s duplicate day. Keep the original files.</td></tr>
<tr><td class="u">Next visit with a kit</td><td class="u">Calibrate S02’s replacement pressure board. Our −6.7 hPa assumes the old board was right before the swap.</td></tr>
<tr><td class="u">Keep watching</td><td class="u">S03 temperature: four one-off impossible readings (latest 8 Apr) and one 80-hour freeze. Check its cable and connector on the next trip.</td></tr>
</table>

<h2>Why not another station first?</h2>
<p><b>S06</b> and <b>S07</b> are both still recording wrongly, but their errors are regular, so the numbers can be corrected, and a phone call may fix the cause.
<b>S03</b>’s bad readings are obvious and few. S04’s heat error blends in with real warm weather and has no known correction.</p>

<h2>How sure are we?</h2>
<ul>
 <li><b>Confident:</b> S06 clock (GPS time), S05 position (GPS), S07 wind and S02 pressure (sharp steps matching logged work), S04 rain, S05 humidity, S03 faults.</li>
 <li><b>Least sure: S04 temperature.</b> A warm, sunny, sheltered spot could produce part of this. A side-by-side thermometer reading on a sunny day would settle it. A milder excess may have started in mid-March; we have left those days in.</li>
 <li><b>Not tested:</b> slow drift smaller than our limits, and any fault shared by all stations. Wind direction was only checked for being stuck. Sunlight was not checked against a clear-sky calculation. “Use” means nothing was found, not that the sensor is calibrated.</li>
</ul>
<p class="sub">Times are UTC. Row-by-row evidence is in flags.csv. Underlying weather values derive from ERA5 (Copernicus Climate Change Service, via Open-Meteo, CC BY 4.0).</p>
</div></body></html>"""
Path("report.html").write_text(html, encoding="utf-8")
print("report.html written")
