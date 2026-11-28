Name: Avdhi Kasliwal
Email: avdhikasliwal@gmail.com
Video: https://drive.google.com/file/d/1ZKSCyGr77CwSqC7duVkQXA3esTQkHCAg/view?usp=sharing
Run: python check.py <pack_folder>

Setup once: `pip install -r requirements.txt` (Python 3.9+). `flags.csv` is written to the folder you run from.
The data pack is not in this repository.

## Files
- `check.py`: the checker. No station ids or dates are hard-coded; thresholds are at the top.
- `flags.csv`: output for the given pack.
- `report.html`: the coordinator's report (prints as two A4 pages).
- `make_report.py`: rebuilds the report (`python make_report.py <pack_folder>`). Its charts and strip are computed,
  but the grid and wording are typed for this pack. It stops if the set of flagged station/channels changes
  (it does not detect changed dates or sizes).

## What each check does
Order: clocks are repaired first, so that stations are compared at the same true time.

| Check | Rule | Action |
|---|---|---|
| Logger clock | GPS time vs logger differs by more than 5 min on 3+ valid fixes (checksum and status A) | correct |
| Position | median GPS fix more than 0.5 km from `stations.csv` | correct |
| Duplicates, gaps | identical rows repeated; more than 30 min missing | exclude |
| Temperature range | below -35 or above 55 C | exclude |
| Humidity | above 100.5% | exclude |
| Stuck sensor | identical value for 6 h (saturated humidity exempt) | exclude |
| Pressure step | level shift of 2 hPa or more against other stations | correct |
| Wind scale | ratio to other stations changes 2x or more | correct if it matches a unit factor, else exclude |
| Rain | near zero while neighbours total 10 mm or more; 5 mm or more in 10 min while they are dry | exclude |
| Hot in sunshine | 1.8 C above the station's own normal on 3 sunny days, nights not warmer | exclude |
| Keep | storms, gales and smooth local temperature departures that a naive test might reject | keep |

`maintenance_log.md` is only quoted as supporting evidence. It never triggers a flag.

## Assumptions
- Times in flags are UTC, except the clock flag, whose start and end are the (wrong) logger stamps.
  The logger repeats 10:10-16:00 on 24 Mar at S06; only the second block in file order is shifted.
- Pressure: the level before the step is taken as correct.
- GPS time is the reference clock.

## Testing
Faults added to a copy of the pack: a -4 hPa step, a stuck wind direction and a blocked rain gauge were found.
A km/h to mph change (factor 1.61) was **not** found. The pack cut to two weeks, with no notes and one GPS file
missing, ran without error. Only this one pack's layout has been tried.

## Known limits and not done
- Wind scale changes smaller than about 2x are missed (lowering the limit to 1.5x did not catch the mph test).
- No slow-drift test, no clear-sky check on sunlight, no wind-direction offset test.
- Network comparisons assume most stations are healthy at any time; a shared fault is invisible.
- Pressure and wind tests find only one change per station.
- Thresholds were chosen while looking at this pack and are not validated on independent data.
- A lone high station has no comparable neighbours for the local temperature test.

## Data
Weather values are based on ERA5 (Copernicus Climate Change Service) via Open-Meteo, CC BY 4.0.
