# Market locations

[Station coordinates](../docs/places.json) anchor geographic searches for the 24 Kalshi daily-low series used by [the forward collector](forward.py). They identify observation sites, which may be several miles from the named city center.

On December 29, 2026, the [Kalshi events API](https://docs.kalshi.com/api-reference/events/get-events) returned six contracts for each of the 24 events ending in `-26DEC29`. All 144 contracts named the expected CLI station in their primary rules and identified The Weather Company as the source. The market city comes from the event title. The three-letter station follows the CLI prefix. Chicago uses Midway (MDW), New York City uses Central Park (NYC), Dallas uses Dallas–Fort Worth (DFW) and Houston uses Hobby (HOU).

For each station, prefix the station code with K and match the resulting ICAO identifier to the [NOAA Aviation Weather Center station table](https://aviationweather.gov/data/cache/stations.cache.json.gz). The table supplied the site names, shortened for display, and the decimal latitude and longitude at published precision. Coordinates were cross-checked against the [NOAA METAR API](https://aviationweather.gov/data/api/) for every site, allowing 0.000051 degrees for rounding. Longitude is negative west of Greenwich. GeoJSON and WKT polygons use longitude first.

Austin's KAUS observation site is at 30.1831° N, 97.68063° W, about 11 km southeast of the supplied downtown Austin polygon center. Keep those areas separate. Nearby imagery is contextual evidence only. Cameras and satellite pixels do not measure the contract's official daily low.
