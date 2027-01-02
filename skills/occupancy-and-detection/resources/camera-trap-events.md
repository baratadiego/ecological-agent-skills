# Camera-Trap Events, Effort and RAI

How `camera_history.R` turns photos into the numbers used by occupancy models and indices.

## Independent events

One animal in front of a camera gives many photos. Photos of one species at one station are reduced to events by a
minimum gap, 30 minutes by convention. There are two ways to measure the gap, and they are not equivalent:

| `--rule` | A photo starts a new event if the gap is reached since | 7 photos, one every 20 min, 30 min gap |
|---|---|---|
| `last_event` (default) | the last **independent** event | 4 events (minutes 0, 40, 80, 120) |
| `last_photo` | the last photo, kept or not | 1 event |

`last_photo` merges a long stay into one event; `last_event` counts it again every 30 minutes or so. Report the minutes
and the rule, and use the same pair for every year and area compared. `rai.csv` records both.

- A gap equal to the limit counts as independent.
- All cameras of a station are treated together: two cameras that photograph the same passage give one event.
- The gap is a convention, not proof that the animals differ. Justify another value with the behaviour of the species.

**What the choice changes:** the number of events and therefore RAI. The 1/0 history does not change: one
photo in the occasion is enough, independent or not. If the conclusion depends on RAI, repeat the run with other values.

## Trap nights

| Day | Trap nights |
|---|---|
| Setup day, retrieval day | 0.5 each |
| Day listed in the problems table (`from` to `to`, both included) | 0 |
| Any other day of the deployment | 1 |

A camera set on 1 June and retrieved on 29 June has 28 trap nights; with a failure from 8 to 14 June, 21.
Trap nights are counted per station, not per camera. List in the problems table only days on which no camera of the
station worked for the whole day; photos taken on those days are left out.

- **No effort in an occasion:** the cell is empty (`NA`), never 0. A 0 says that the camera worked and the species did not appear.
- **Part of an occasion:** the cell is 0 or 1 and `effort.csv` holds the trap nights. Use it as a covariate of detection.
- **Stations without photos** stay in the history and in the effort. Without them, occupancy and RAI are too high.
- **Station moved or set again:** another place is another station. For the same place, give the first setup and the last
  retrieval, and put the gap in the problems table.

## Relative abundance index

RAI = 100 × independent events / trap nights of **all** stations, also those where the species was not recorded.

RAI mixes abundance with detection: body size, speed, trail use, camera model and placement all change it. Do not read
a difference in RAI between species as a difference in abundance. Between years or areas, it needs the same protocol and
still assumes equal detection. Occupancy models estimate detection instead of assuming it.

## Dates

- State the format if it is not `YYYY-MM-DD HH:MM:SS`. `03/04/2024` is 3 April or March 4, and nothing in the cell tells which.
  `%Y` needs four digits; for `03/04/24` use `%y`.
- Clock times are used as written, with no time zone or daylight saving. Correct cameras with a wrong clock first.
- Records outside the deployment usually mean a reset clock (often the year 2000) or a typing error in the stations table.

## Reference

- Burton, A.C. et al. (2015). Wildlife camera trapping: a review and recommendations for linking surveys to ecological processes. *Journal of Applied Ecology*, 52(3), 675–685. DOI: 10.1111/1365-2664.12432
