Mohit Hingase
mohithingase04@gmail.com
Video: https://github.com/MOHIT247ij/mohit-hingase/blob/main/mohit_aeron_video.mp4
Run: python checker.py /path/to/ridgeline_data_pack

# Ridgeline network data checker

`checker.py` reads a data pack (`stations.csv`, `data/Sxx.csv`, `gps/Sxx.nmea`) and writes
`flags.csv` into the folder you run it from. It needs Python 3.9+ with pandas and numpy
(`pip install -r requirements.txt`). The data pack is not in this repository.

`report.html` is the one-page note for the network coordinator (it prints on A4).
`DECISIONS.md` explains the main calls I made. `ai_logs/` has my AI chat exports.

## Time convention

`start_utc` and `end_utc` are **true UTC**, after any clock correction. For example, S06's
rows after the battery swap carry logger times six hours behind. In flags.csv they appear
at their real UTC times, and the clock flag's note gives the logger times as written in the file.

## What each check does (in the order it runs)

| # | Check | How it decides | Action |
|---|---|---|---|
| 1 | Logger clock vs GPS | Parses `$GPRMC` (checksum-valid, status `A`). Offset = logger time − GPS time. A run of sentences ≥ 2 min off becomes one flag, and the rows are shifted before the other checks run. | correct |
| 2 | Position / height vs install sheet | Median GPS fix more than 0.5 km away, or GGA altitude more than 30 m away, from `stations.csv`. | correct (metadata) |
| 3 | Clock from sunlight | Only for stations with no GPS file. Daily sunlight-weighted centre time vs solar noon (longitude + equation of time). Off by ≥ 60 min: shift. | correct |
| 4 | Duplicates | Rows that exactly repeat an earlier row for the same time: drop. Different values for the same time: exclude. | correct / exclude |
| 5 | Gaps | Missing 10-minute records (≥ 30 min) inside the common period. | exclude |
| 6 | Impossible values | Physical limits per channel, plus common sensor error codes (−40 and 85 °C). | exclude |
| 7 | Stuck sensor | The same value for ≥ 3 h (temp, pressure, wind direction), ≥ 2 h (sunlight > 0) or ≥ 6 h (wind > 0). | exclude |
| 8 | Humidity saturation | RH ≥ 99 % for ≥ 12 h while the neighbours' median is below 80 % for over 30 % of that time: stuck wet sensor. Short spells while neighbours are also near 100 % or it rains: keep. | exclude / keep |
| 9 | Pressure step | Station pressure vs the other stations' pressure moved hydrostatically to its height. Finds the biggest abrupt step (≥ 3 hPa), measures it over 2 days either side, and corrects the side that disagrees with the neighbours. | correct |
| 10 | Wind scale change | Station wind ÷ neighbours' median. A lasting change of more than 1.8×: if the factor is 3.6 ± 15 % (m/s vs km/h), correct; otherwise exclude. | correct / exclude |
| 11 | Rain gauge | Dump: ≥ 4 mm in one record while neighbours are dry. Blocked: no tips on days when the other stations' median is ≥ 3 mm (at least 15 mm missed in total). The flag runs from the last tip to the next one. | exclude |
| 12 | Daytime warm bias | Temperature in sunshine (GHI > 500), compared with the lapse-rate-adjusted neighbours, against the station's own first two weeks. A 7-day median more than 1.5 °C above that for ≥ 10 days counts as a shield or siting problem. | exclude |

Neighbour comparisons always use the median of all *other* stations. The checker has no station
names or dates written into it, so it should also run on a pack it has not seen.

## Assumptions

* Logger timestamps are the end of each 10-minute interval, as the pack README says.
* "exclude" for a temperature warm bias means at least the daytime values. Nights at S04 still agree with the neighbours, but I flag the whole span to keep the file simple, and the note says so.
* For the blocked gauge I start the flag at the last tip before the first missed storm. The gauge may have blocked later than that, so this errs on the side of leaving data out.
* Pressure: when a board is swapped, the level that matches the neighbours (corrected for height) is treated as right.

## What I did not get to

* A cleaned output file with the corrections applied. The corrections are all described in `flags.csv`, but not applied.
* Checks between channels (for example dew point vs temperature, or sunlight vs a clear-sky model for a dirty pyranometer).
* Sunlight-based clock correction works to whole days only, so the day a clock jumps is not handled precisely.
* Tests on more than one synthetic variant of the pack.
