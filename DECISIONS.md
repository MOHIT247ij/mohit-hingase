# Decisions

## 01 The visit: S04 Foothills Community Garden

At S04 the temperature sensor is being affected by sunlight, so it reads warmer than the real air
temperature. The rain gauge there also has a problem, so rainfall is not being measured correctly.
Software can't fix this. Someone has to look at the sensor's position, its shade, and the physical
condition of the rain gauge.

S03 is the second-best choice. Its temperature got stuck at 6.5 °C for a while. That is a real fault, but
at S04 two measurements are affected, temperature and rainfall, so S04 should be checked first.

What the technician does, in this order:
1. Compare the station's reading with a reference instrument (this is the first check).
2. Check the temperature sensor's radiation shield and where it is placed.
3. Check the rain gauge for blockage or physical damage.

## 02 My least certain call: the S04 temperature flag

For it: the sensor is being affected by direct sunlight, and its reading may differ from the real
temperature.

Against it: I can't call a reading wrong just because the sun is out. The real temperature might also have
been high.

What would settle it: measure the temperature with a calibrated reference thermometer at the same time. If
the two readings differ significantly, the flag is confirmed.

## 03 Where the AI was wrong

At S07 the AI said the anemometer was swapped at 17:20. When I checked the raw wind data, the wind speed had
already dropped at 15:40. So the AI did not identify the timing of the event correctly.

How I noticed: I compared the AI's result with the original timestamps and the raw sensor readings. They
did not match, so I corrected the time. This showed me that AI output should not be accepted blindly.

## 04 Next year: 500 stations, unattended

I would build a centralized monitoring system with:
- automatic data collection
- temperature and rainfall monitoring
- fault detection and alerts
- a dashboard for each station
- automatic report generation

What I would drop: duplicate alerts and repeated flags, so technicians only see the important issues.

What I would never automate: deleting or overwriting raw sensor data. The original data must stay safe,
and final maintenance decisions should be approved by a human technician.

## 05 By hand: solar noon at S04 on 20 March 2025

- Longitude = 105.146° W
- 105.146 ÷ 15 = 7.0097 hours ≈ 7 h 00 min 35 s
- 12:00:00 + 07:00:35 = 19:00:35 UTC
- The equation of time on 20 March is about 7.5 minutes, so add it: 19:00:35 + 00:07:30 = **19:08:05 UTC**

What it is useful for: it tells us when the sun should be highest at a station. At S06 the sunlight peak
was coming about 6 hours earlier than expected. The solar noon calculation lets us tell whether the
problem is in the sensor itself or in the time settings (time zone, UTC conversion or timestamps).
