## 01. The Visit
If the volunteer technician has one hour at a single station next week, I am sending them to **Station S04**.

When they get there, they should first inspect and clear the rain gauge funnel and tipping mechanism, which is completely blocked. With the remaining time, they should check the temperature sensor's radiation shield and take a side-by-side reference reading in direct sunlight to verify why daytime readings are running artificially hot.

I chose S04 over the second-best option (S07 or S03) because S04's daytime temperature drift is still actively happening and depends on solar heating, which means I cannot fix that data later in software. By contrast, S07's 3.6× wind drop and S06's 6-hour clock offset are fixed systematic errors that can be corrected in post-processing, and S03's stuck temperature segment can simply be excluded from the spring summary.

## 02. Your Least Certain Call
The flag I am least certain about is **S04 `temp_c` (daytime solar heating bias)**.

The evidence for it being a real hardware issue is that daytime temperatures at S04 climb noticeably higher than the rest of the network starting around 7 April, while nighttime temperatures stay completely normal—which points to solar radiation trapping rather than a constant sensor drift. The evidence against it is that the maintenance log mentions the station post was painted on 15 March, which is three weeks before the 7 April shift and does not explain why the bias suddenly got worse then.

The single piece of information that would settle this is a side-by-side measurement with a calibrated reference thermometer in direct sunlight at S04.

## 03. Where the AI Was Wrong
1. **Misreading the S02 pressure step:** From an initial comparison chart, the AI estimated S02's pressure jump after the board swap as roughly `"about 3.5 hPa"`. When I checked the actual station values, the step was **`+6.7 hPa`**—the visual comparison had thrown off the estimate because the network median we were comparing against had also shifted.
2. **Smoothing over the S07 wind onset:** Using a smoothed series made the AI place the start of S07's wind speed drop at `"17:30"`. Checking the unsmoothed raw timestamps showed the drop actually happened at **`15:40`**, which lined up directly with the sensor replacement note in the maintenance log.

## 04. Next Year (500 Stations)
If this checker has to run unattended across 500 stations next year:
- **What I would change:** I would replace thresholds tuned on this single 8-station pack with dynamic peer baselines (comparing each station against nearby stations at similar elevation) and add explicit ratio/unit checks so smaller unit changes like `km/h` to `mph` do not slip through undetected.
- **What I would drop:** Manual visual inspection of every individual flag and hardcoded single-pack step cutoffs.
- **What I would refuse to automate:** Automatically deleting raw data or applying permanent calibration multipliers (`correct`) without maintenance-log confirmation or human sign-off, because an automated rule could easily wipe out a real localized weather event.

## 05. By Hand
- From `stations.csv`, station S04 is at longitude **−105.146° West**.
- On 20 March 2025 (vernal equinox), solar noon at 0° longitude is roughly 12:00 UTC (or ~12:07 UTC including the ~7-minute Equation of Time).
- Since Earth rotates 15° per hour (4 minutes per degree), the longitude offset is **105.146 × 4 = 420.584 minutes**, approximately **7 hours and 35 seconds** (add for West).
- So the sun is highest at S04 at roughly **19:00 UTC** (or **19:07 UTC** using the 12:07 UTC reference).
- **Why this is useful here:** Comparing each station's peak `sunlight` timestamp against its expected UTC solar noon lets us verify clock accuracy (catching shifted clocks like S06's 6-hour offset) and identify when solar radiation peaks during the day, helping diagnose daytime heating bias like S04's temperature drift.