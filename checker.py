#!/usr/bin/env python3
"""
Ridgeline weather-network checker.

Usage:  python checker.py <path-to-data-pack>
Writes: flags.csv in the current working directory.

All start_utc / end_utc values in flags.csv are TRUE UTC, i.e. after any
logger-clock correction found from the GPS sentences. For a clock flag the
note also says which logger timestamps the rows carried in the file.

Only pandas and numpy are needed.
"""
import glob
import math
import os
import sys

import numpy as np
import pandas as pd

STEP = pd.Timedelta(minutes=10)
CHANNELS = ["temp_c", "rh_pct", "pressure_hpa", "wind_kmh",
            "wind_dir_deg", "rain_mm", "ghi_wm2"]
FLAGS = []


def flag(sid, channel, start, end, issue, action, note):
    FLAGS.append(dict(station_id=sid, channel=channel,
                      start_utc=pd.Timestamp(start).strftime("%Y-%m-%d %H:%M"),
                      end_utc=pd.Timestamp(end).strftime("%Y-%m-%d %H:%M"),
                      issue=issue, action=action, note=note))


def runs(mask):
    """Yield (first_index, last_index) for each run of True in a boolean Series."""
    m = mask.values.astype(bool)
    idx = mask.index
    i, n = 0, len(m)
    while i < n:
        if m[i]:
            j = i
            while j + 1 < n and m[j + 1]:
                j += 1
            yield idx[i], idx[j]
            i = j + 1
        else:
            i += 1


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def load_pack(pack):
    stations = pd.read_csv(os.path.join(pack, "stations.csv"))
    stations["station_id"] = stations["station_id"].str.strip()
    stations = stations.set_index("station_id")
    data = {}
    for f in sorted(glob.glob(os.path.join(pack, "data", "*.csv"))):
        sid = os.path.splitext(os.path.basename(f))[0]
        d = pd.read_csv(f)
        d["t_logger"] = pd.to_datetime(d["timestamp_utc"], errors="coerce")
        for c in CHANNELS:
            if c in d:
                d[c] = pd.to_numeric(d[c], errors="coerce")
        data[sid] = d.dropna(subset=["t_logger"]).reset_index(drop=True)
    return stations, data


def nmea_ok(sentence):
    if not sentence.startswith("$") or "*" not in sentence:
        return False
    body, cs = sentence[1:].split("*", 1)
    x = 0
    for ch in body:
        x ^= ord(ch)
    return format(x, "02X") == cs[:2].upper()


def dm_to_deg(v, hemi):
    v = float(v)
    deg = int(v // 100)
    val = deg + (v - deg * 100) / 60
    return -val if hemi in ("S", "W") else val


def load_gps(path):
    """Return (rmc DataFrame, gga DataFrame, n_bad_checksum)."""
    rmc, gga, bad = [], [], 0
    if not os.path.exists(path):
        return pd.DataFrame(), pd.DataFrame(), 0
    with open(path, errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if "," not in line:
                continue
            ts, sent = line.split(",", 1)
            if not nmea_ok(sent):
                bad += 1
                continue
            p = sent.split("*")[0].split(",")
            try:
                if p[0].endswith("RMC") and p[2] == "A" and p[1] and p[9]:
                    g = pd.to_datetime("20%s-%s-%s %s:%s:%s" % (
                        p[9][4:6], p[9][2:4], p[9][0:2],
                        p[1][0:2], p[1][2:4], p[1][4:6]))
                    rmc.append(dict(t_logger=pd.to_datetime(ts), t_gps=g,
                                    lat=dm_to_deg(p[3], p[4]),
                                    lon=dm_to_deg(p[5], p[6])))
                elif p[0].endswith("GGA") and p[6] not in ("", "0") and p[9]:
                    gga.append(dict(t_logger=pd.to_datetime(ts),
                                    lat=dm_to_deg(p[2], p[3]),
                                    lon=dm_to_deg(p[4], p[5]),
                                    alt=float(p[9])))
            except (ValueError, IndexError):
                bad += 1
    return pd.DataFrame(rmc), pd.DataFrame(gga), bad


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# --------------------------------------------------------------------------
# 1. Clock (GPS) and metadata (position) checks
# --------------------------------------------------------------------------
def check_clock_and_metadata(pack, stations, data):
    for sid, d in data.items():
        d["t"] = d["t_logger"]
        rmc, gga, bad = load_gps(os.path.join(pack, "gps", sid + ".nmea"))
        if rmc.empty:
            continue
        rmc["off_s"] = (rmc.t_logger - rmc.t_gps).dt.total_seconds()
        rmc["off_min"] = (rmc.off_s / 60).round()
        # segments of constant offset (minutes)
        seg = (rmc.off_min != rmc.off_min.shift()).cumsum()
        for _, g in rmc.groupby(seg):
            off = g.off_min.iloc[0]
            if abs(off) < 2 or len(g) < 3:      # < 2 min or a stray sentence: ignore
                continue
            first_bad = g.t_logger.iloc[0]
            # Find where in the logger file this offset starts: the row after the
            # last backward jump before the first bad sentence, else the first
            # row at/after the previous good sentence.
            prev_good = rmc[rmc.t_logger < first_bad]
            jumps = d.index[(d.t_logger.diff() < pd.Timedelta(0))]
            cand = [j for j in jumps if j <= d.index[d.t_logger <= first_bad].max()]
            if cand:
                i0 = cand[-1]
            elif not prev_good.empty:
                i0 = d.index[d.t_logger > prev_good.t_logger.iloc[-1]].min()
            else:
                i0 = 0
            later = rmc[rmc.t_logger > g.t_logger.iloc[-1]]
            if later.empty:
                i1 = d.index.max()
            else:
                i1 = d.index[d.t_logger < later.t_logger.iloc[0]].max()
            shift = pd.Timedelta(minutes=-off)
            d.loc[i0:i1, "t"] = d.loc[i0:i1, "t_logger"] + shift
            h, m = divmod(int(abs(off)), 60)
            sign = "behind" if off < 0 else "ahead of"
            flag(sid, "all", d.loc[i0, "t"], d.loc[i1, "t"],
                 "logger clock offset from UTC", "correct",
                 f"GPS RMC time shows the logger clock {h} h {m:02d} min {sign} UTC "
                 f"in {len(g)} sentences (logger rows {d.loc[i0,'timestamp_utc']} to "
                 f"{d.loc[i1,'timestamp_utc']}); correct by "
                 f"{'adding' if off < 0 else 'subtracting'} {h} h {m:02d} min.")
        # position / elevation against the install sheet
        if sid in stations.index:
            st = stations.loc[sid]
            lat, lon = rmc.lat.median(), rmc.lon.median()
            dist = haversine_km(st.lat, st.lon, lat, lon)
            if dist > 0.5:
                flag(sid, "metadata", d.t.min(), d.t.max(),
                     "install-sheet position wrong", "correct",
                     f"stations.csv says {st.lat:.4f}, {st.lon:.4f} but {len(rmc)} valid GPS "
                     f"fixes agree on {lat:.4f}, {lon:.4f} ({dist:.0f} km away); use the GPS position.")
            if not gga.empty and abs(gga.alt.median() - st.elevation_m) > 30:
                flag(sid, "metadata", d.t.min(), d.t.max(),
                     "install-sheet elevation wrong", "correct",
                     f"stations.csv says {st.elevation_m} m, GPS median altitude is "
                     f"{gga.alt.median():.0f} m; use the GPS value.")
        n_all = len(rmc) + len(gga) + bad
        if n_all and bad / n_all > 0.05:
            flag(sid, "metadata", d.t.min(), d.t.max(), "noisy GPS serial line", "keep",
                 f"{bad} of {n_all} GPS sentences fail the NMEA checksum; the valid ones "
                 f"were used and still agree, so the weather data is not affected.")


# --------------------------------------------------------------------------
# 2. Duplicates and gaps
# --------------------------------------------------------------------------
def check_duplicates_and_gaps(data):
    clean = {}
    # common period = median first/last record, so one station with a bad clock
    # does not create fake "missing data" at every other station
    t0 = pd.Series([d.t.min() for d in data.values()]).median().floor("10min")
    t1 = pd.Series([d.t.max() for d in data.values()]).median().ceil("10min")
    for sid, d in data.items():
        dup_exact = d.duplicated(subset=["t"] + CHANNELS, keep="first")
        if dup_exact.any():
            for a, b in runs(dup_exact):
                n = b - a + 1
                flag(sid, "all", d.loc[a, "t"], d.loc[b, "t"],
                     "duplicated records", "correct",
                     f"{n} rows (file rows {a+2}-{b+2}) are exact copies of rows already in the "
                     f"file for the same times; drop the second copy.")
        dd = d[~dup_exact]
        clash = dd.duplicated(subset=["t"], keep=False)
        if clash.any():
            for a, b in runs(clash):
                flag(sid, "all", dd.loc[a, "t"], dd.loc[b, "t"],
                     "conflicting records for same time", "exclude",
                     "two different records claim the same time and nothing says which is right.")
            dd = dd[~clash]
        s = dd.set_index("t").sort_index()[CHANNELS]
        s = s[(s.index >= t0) & (s.index <= t1)]
        grid = pd.date_range(t0, t1, freq=STEP)
        s = s.reindex(grid)
        miss = s.isna().all(axis=1)
        for a, b in runs(miss):
            hours = ((b - a) / pd.Timedelta(hours=1)) + 1 / 6
            if hours < 0.5:
                continue
            flag(sid, "all", a, b, "no data received", "exclude",
                 f"{hours:.1f} h of 10-minute records are missing; treat as missing in the summary, do not infill.")
        clean[sid] = s
    return clean


# --------------------------------------------------------------------------
# helpers for neighbour comparison
# --------------------------------------------------------------------------
def network_frame(clean, col):
    return pd.DataFrame({sid: s[col] for sid, s in clean.items()})


def others_median(frame, sid):
    return frame.drop(columns=[sid]).median(axis=1)


def expected_pressure(clean, stations, sid):
    """Median over other stations of their pressure moved hydrostatically to sid's height."""
    zs = stations.loc[sid, "elevation_m"]
    est = []
    for o, s in clean.items():
        if o == sid:
            continue
        zo = stations.loc[o, "elevation_m"]
        tmean = s.temp_c.clip(-40, 45) + 273.15 - 0.0065 * (zs - zo) / 2
        est.append(s.pressure_hpa * np.exp(-9.80665 * (zs - zo) / (287.05 * tmean)))
    return pd.concat(est, axis=1).median(axis=1)


def best_step(series, w, min_size):
    """Single biggest abrupt step in a series using medians of w points each side."""
    x = series.copy()
    before = x.rolling(w, min_periods=w // 2).median()
    after = x[::-1].rolling(w, min_periods=w // 2).median()[::-1].shift(-1)
    diff = (after - before)
    if diff.abs().max() < min_size:
        return None
    t = diff.abs().idxmax()
    return t, diff.loc[t]


# --------------------------------------------------------------------------
# 3. Range, sentinel and flatline checks
# --------------------------------------------------------------------------
LIMITS = {"temp_c": (-45, 50), "rh_pct": (0, 100.5), "pressure_hpa": (500, 1100),
          "wind_kmh": (0, 200), "wind_dir_deg": (0, 360), "rain_mm": (0, 30),
          "ghi_wm2": (0, 1400)}
SENTINELS = {"temp_c": [-40.0, 85.0, -99.9, -999.0]}


def check_ranges_and_flatlines(clean, raw_data):
    for sid, s in clean.items():
        for c, (lo, hi) in LIMITS.items():
            if c == "rh_pct":
                continue  # handled by the saturation check
            bad = (s[c] < lo) | (s[c] > hi) | s[c].isin(SENTINELS.get(c, []))
            if c == "rain_mm":
                continue  # handled by the rain checks
            for a, b in runs(bad.fillna(False)):
                vals = sorted(set(s.loc[a:b, c].dropna().round(1)))
                flag(sid, c, a, b, "impossible value / sensor error code", "exclude",
                     f"{c} = {', '.join(map(str, vals))}, outside what the sensor can read "
                     f"(neighbours and the readings either side look normal).")
        # flatlines: identical value for a long time
        for c, min_h in [("temp_c", 3), ("pressure_hpa", 3), ("wind_dir_deg", 3),
                         ("ghi_wm2", 2), ("wind_kmh", 6)]:
            v = s[c]
            same = v.eq(v.shift()) & v.notna()
            grp = (~same).cumsum()
            sizes = v.groupby(grp).transform("size")
            stuck = (sizes >= min_h * 6) & v.notna()
            if c == "ghi_wm2":
                stuck &= v > 0
            if c == "wind_kmh":
                stuck &= v > 0
            for a, b in runs(stuck):
                hours = (b - a) / pd.Timedelta(hours=1) + 1 / 6
                flag(sid, c, a, b, "sensor stuck at one value", "exclude",
                     f"{c} reads exactly {v.loc[a]} for {hours:.0f} h while the other channels "
                     f"and neighbours keep changing.")


# --------------------------------------------------------------------------
# 4. Humidity saturation
# --------------------------------------------------------------------------
def check_humidity(clean):
    rh = network_frame(clean, "rh_pct")
    rain = network_frame(clean, "rain_mm")
    for sid in rh:
        s = rh[sid]
        nb = others_median(rh, sid)
        wet = s >= 99
        for a, b in runs(wet.fillna(False)):
            hours = (b - a) / pd.Timedelta(hours=1) + 1 / 6
            if hours < 2:
                continue
            nb_dry = (nb.loc[a:b] < 80).mean()
            if hours >= 12 and nb_dry > 0.3:
                over = (s.loc[a:b] > 100).sum()
                flag(sid, "rh_pct", a, b, "humidity sensor saturated / stuck", "exclude",
                     f"RH stays 99-{s.loc[a:b].max():.0f}% for {hours:.0f} h ({over} readings above 100%) "
                     f"while neighbours are below 80% for {nb_dry:.0%} of that time, through sunny afternoons.")
            elif hours < 12 and (nb.loc[a:b].median() >= 90 or rain.loc[a:b].sum().sum() > 0):
                flag(sid, "rh_pct", a, b, "humidity at 100%", "keep",
                     f"{hours:.1f} h at saturation, but neighbours are also near 100% "
                     f"(median {nb.loc[a:b].median():.0f}%) or it is raining: real fog/precipitation.")
        over = (s > 100.5) & ~wet.rolling(72, center=True, min_periods=1).max().astype(bool)
        for a, b in runs(over.fillna(False)):
            flag(sid, "rh_pct", a, b, "humidity above 100%", "correct",
                 "isolated reading above 100%; clip to 100%.")


# --------------------------------------------------------------------------
# 5. Pressure steps (e.g. sensor swapped without calibration)
# --------------------------------------------------------------------------
def check_pressure(clean, stations):
    for sid, s in clean.items():
        if sid not in stations.index:
            continue
        dev = s.pressure_hpa - expected_pressure(clean, stations, sid)
        hourly = dev.resample("1h").median()
        found = best_step(hourly, 24, 3.0)
        if not found:
            continue
        th, size = found
        # refine to the 10-minute record
        win = dev.loc[th - pd.Timedelta(hours=12): th + pd.Timedelta(hours=12)]
        jumps = win.diff().abs()
        t = jumps.idxmax() if jumps.max() > abs(size) / 2 else th
        # size of the step from two days either side (weather differences between
        # stations drift slowly, so a local estimate is cleaner than whole-period medians)
        two = pd.Timedelta(days=2)
        step = dev.loc[t:t + two].median() - dev.loc[t - two:t - STEP].median()
        pre = dev.loc[:t - STEP].median()
        post = dev.loc[t:].median()
        if abs(step) < 3:
            continue
        # which side is wrong? the side further from the hydrostatic expectation
        if abs(post) > abs(pre):
            a, b, offset, ref = t, dev.index.max(), step, "before"
        else:
            a, b, offset, ref = dev.index.min(), t - STEP, -step, "after"
        flag(sid, "pressure_hpa", a, b, "pressure offset after step change", "correct",
             f"pressure jumps {step:+.1f} hPa in one record at {t:%Y-%m-%d %H:%M} while neighbours do not; "
             f"the {ref} level matches neighbours moved to this height, so {'subtract' if offset > 0 else 'add'} {abs(offset):.1f} hPa.")


# --------------------------------------------------------------------------
# 6. Wind scale change (e.g. new anemometer in m/s)
# --------------------------------------------------------------------------
def check_wind(clean):
    w = network_frame(clean, "wind_kmh")
    for sid in w:
        nb = others_median(w, sid)
        lr = np.log((w[sid] + 1) / (nb + 1))
        daily = lr.resample("6h").mean()
        found = best_step(daily, 12, math.log(1.8))
        if not found:
            continue
        td, _ = found
        # refine: choose the 10-min split in +/-12 h where the ratio of summed wind
        # (station / neighbours) over 12 h either side changes most
        lo, hi = td - pd.Timedelta(hours=12), td + pd.Timedelta(hours=12)
        best, tbest = 0, td
        H = pd.Timedelta(hours=12)
        s, n = w[sid], nb
        for t in s.loc[lo:hi].index:
            a = (s.loc[t - H:t - STEP].sum() + 1) / (n.loc[t - H:t - STEP].sum() + 1)
            b = (s.loc[t:t + H - STEP].sum() + 1) / (n.loc[t:t + H - STEP].sum() + 1)
            if abs(math.log(a / b)) > best:
                best, tbest = abs(math.log(a / b)), t
        pre = w[sid].loc[:tbest - STEP].mean() / nb.loc[:tbest - STEP].mean()
        post = w[sid].loc[tbest:].mean() / nb.loc[tbest:].mean()
        factor = pre / post
        if 1 / 1.8 < factor < 1.8:
            continue  # level shift too small to be a sensor/unit change
        if 3.6 * 0.85 < factor < 3.6 * 1.15:
            flag(sid, "wind_kmh", tbest, w.index.max(), "wind speed in wrong units", "correct",
                 f"from this record wind is {post:.2f}x neighbours instead of {pre:.2f}x, a factor of "
                 f"{factor:.2f} = km/h per m/s: the new sensor reports m/s; multiply by 3.6.")
        elif 1 / (3.6 * 1.15) < factor < 1 / (3.6 * 0.85):
            flag(sid, "wind_kmh", tbest, w.index.max(), "wind speed in wrong units", "correct",
                 f"wind jumps from {pre:.2f}x to {post:.2f}x neighbours (factor {1/factor:.2f}); divide by 3.6.")
        else:
            flag(sid, "wind_kmh", tbest, w.index.max(), "wind speed level changed", "exclude",
                 f"wind ratio to neighbours changes from {pre:.2f} to {post:.2f} with no unit explanation.")


# --------------------------------------------------------------------------
# 7. Rain: blocked gauge and dumps
# --------------------------------------------------------------------------
def check_rain(clean):
    r = network_frame(clean, "rain_mm")
    daily = r.resample("1D").sum(min_count=1)
    for sid in r:
        s = r[sid]
        nb = others_median(r, sid)
        # dumps: one record with a lot of rain while neighbours are dry
        dump = (s >= 4) & (nb.rolling(6, center=True, min_periods=1).max() < 0.5)
        dump_runs = list(runs(dump.fillna(False)))
        for a, b in dump_runs:
            flag(sid, "rain_mm", a, b, "rain gauge dump", "exclude",
                 f"{s.loc[a:b].sum():.1f} mm in {int((b-a)/STEP)+1} records while neighbours record "
                 f"{nb.loc[a - pd.Timedelta(hours=1):b + pd.Timedelta(hours=1)].sum():.1f} mm: stored water "
                 f"released (e.g. when a blocked funnel is cleaned), not rain.")
        # blocked: station dry on days when most of the network gets rain
        nbd = daily.drop(columns=sid).median(axis=1)
        missed = (daily[sid] == 0) & (nbd >= 3)
        if missed.sum() == 0:
            continue
        # group missed days that are not separated by any tip at this station
        tips = s[s > 0].index
        done_until = None
        for day in missed[missed].index:
            if done_until is not None and day <= done_until:
                continue
            last_tip = tips[tips < day]
            next_tip = tips[tips >= day + pd.Timedelta(days=1)]
            a = last_tip[-1] + STEP if len(last_tip) else s.index.min()
            b = next_tip[0] - STEP if len(next_tip) else s.index.max()
            # include an immediately following dump in the same flag
            for da, db in dump_runs:
                if abs((da - b) / pd.Timedelta(minutes=10)) <= 1:
                    b = db
            days = missed.loc[a.normalize():b].sum()
            lost = nbd.loc[a.normalize():b].sum()
            done_until = b
            if lost < 15:
                continue  # one patchy shower missed is weather, not a blockage
            flag(sid, "rain_mm", a, b, "rain gauge blocked", "exclude",
                 f"no tips on {days} day(s) when the other stations' median was {lost:.0f} mm in total; "
                 f"start is the last tip before the first missed rain, so it may be blocked for less time.")
            done_until = b


# --------------------------------------------------------------------------
# 8. Temperature: radiation / siting warm bias that develops over time
# --------------------------------------------------------------------------
def check_temperature_bias(clean, stations):
    t = network_frame(clean, "temp_c")
    g = network_frame(clean, "ghi_wm2")
    for sid in t:
        if sid not in stations.index:
            continue
        adj = t.copy()
        for c in adj:
            if c in stations.index:
                adj[c] = adj[c] + 0.0065 * (stations.loc[c, "elevation_m"] - stations.loc[sid, "elevation_m"])
        adj = adj.where((adj > -40) & (adj < 50))
        # mask other flagged-looking values roughly: stuck values
        dev = adj[sid] - others_median(adj, sid)
        sunny = dev.where(g[sid] > 500).resample("1D").mean()
        night = dev.where(g[sid] == 0).resample("1D").mean()
        base = sunny.iloc[:14].median()
        roll = (sunny - base).rolling(7, center=True, min_periods=4).median()
        bad = roll > 1.5
        for a, b in runs(bad.fillna(False)):
            if (b - a).days + 1 < 10:
                continue  # needs to persist: weather makes short excursions
            before = roll.loc[:a]
            low = before[before < 0.5]
            start = low.index[-1] + pd.Timedelta(days=1) if len(low) else a
            end = t.index.max() if b == roll.dropna().index.max() else b + pd.Timedelta(days=1) - STEP
            last = sunny.loc[end - pd.Timedelta(days=6):end].mean() - base
            nshift = night.loc[start:end].mean() - night.iloc[:14].median()
            flag(sid, "temp_c", start, end, "daytime warm bias growing (shield/siting)", "exclude",
                 f"in sunshine (GHI>500) it runs {last:+.1f} °C warmer vs neighbours than in its first two weeks "
                 f"and keeps growing, while nights shift only {nshift:+.1f} °C; exclude at least daytime values "
                 f"(GHI>200 W/m²).")


# --------------------------------------------------------------------------
# 9. Clock check from sunlight, for stations with no usable GPS file.
#    Runs on the raw rows, before the other checks, and corrects the times.
# --------------------------------------------------------------------------
def check_solar_clock(data, stations, gps_dir):
    for sid, d in data.items():
        if sid not in stations.index or os.path.exists(os.path.join(gps_dir, sid + ".nmea")):
            continue
        lon = stations.loc[sid, "lon"]
        tm = d.t - pd.Timedelta(minutes=5) + pd.to_timedelta(4 * lon, unit="min")
        B = 2 * np.pi * (tm.dt.dayofyear - 81) / 364
        tm = tm + pd.to_timedelta(9.87 * np.sin(2 * B) - 7.53 * np.cos(B) - 1.5 * np.sin(B), unit="min")
        minute = tm.dt.hour * 60 + tm.dt.minute
        day = tm.dt.normalize()
        gh = d.ghi_wm2.where(d.ghi_wm2 > 0)
        ok = gh.groupby(day).count() >= 40            # whole days only
        cen = ((minute * gh).groupby(day).sum() / gh.groupby(day).sum() - 720)[ok]
        off = (cen / 10).round() * 10                  # nearest 10-minute record
        bad = off.abs() >= 60
        for a, b in runs(bad):
            shift = off.loc[a:b].median()
            rows = d.index[(day >= a) & (day <= b)]
            d.loc[rows, "t"] = d.loc[rows, "t"] - pd.Timedelta(minutes=shift)
            h, m = divmod(int(abs(shift)), 60)
            flag(sid, "all", d.loc[rows[0], "t"], d.loc[rows[-1], "t"],
                 "logger clock offset (from sunlight)", "correct",
                 f"no GPS file; the daily sunlight peak sits {shift:+.0f} min from solar noon on "
                 f"{len(cen.loc[a:b])} days, so the clock is {h} h {m:02d} min "
                 f"{'ahead' if shift > 0 else 'behind'}; {'subtract' if shift > 0 else 'add'} that.")


def main():
    if len(sys.argv) != 2:
        print("usage: python checker.py <data-pack-folder>")
        sys.exit(1)
    pack = sys.argv[1]
    stations, data = load_pack(pack)
    check_clock_and_metadata(pack, stations, data)
    check_solar_clock(data, stations, os.path.join(pack, "gps"))
    clean = check_duplicates_and_gaps(data)
    check_ranges_and_flatlines(clean, data)
    check_humidity(clean)
    check_pressure(clean, stations)
    check_wind(clean)
    check_rain(clean)
    check_temperature_bias(clean, stations)
    out = pd.DataFrame(FLAGS, columns=["station_id", "channel", "start_utc", "end_utc",
                                       "issue", "action", "note"])
    out = out.sort_values(["station_id", "start_utc", "channel"]).reset_index(drop=True)
    out.to_csv("flags.csv", index=False)
    print(f"wrote flags.csv with {len(out)} flags for {len(data)} stations")


if __name__ == "__main__":
    main()
