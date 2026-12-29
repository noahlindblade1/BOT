# SkyFi archive availability

SkyFi offers [open imagery](https://app.skyfi.com/explore/open) and a [catalog API](https://app.skyfi.com/platform-api/docs). This optional local search checks which recent scenes cover an area. It never orders an image, requests a new acquisition, registers a webhook, or downloads pixels. SkyFi tasking offers scheduled image acquisition and later delivery. It does not stream live video.

## Run locally

Create an [API key in your SkyFi profile](https://app.skyfi.com/profile/api-keys-management) and supply it as the private environment variable `SKYFI_API_KEY` in your local terminal. Keep it out of chat, browser JavaScript, GitHub and shell history. Python 3.10+ requires no extra packages.

```sh
python3 scripts/skyfi.py AUSTIN KXLOWTCHI KXLOWTSDF
python3 scripts/skyfi.py --all
```

Use either command. The first checks the supplied central Austin polygon, Chicago Midway and Louisville. The second checks all 25 areas. Running without arguments uses central Austin. `KXLOWTAUS` maps to Austin Bergstrom, a different area from `AUSTIN`. Each station in [places.json](../docs/places.json) uses a roughly 11 km square centered on its coordinates.

## How to interpret the data

The connector sends one catalog search per selected area to `POST /platform-api/archives`, with open data, DAY products, LOW resolution, at least 90% area overlap and a 14-day lookback. It checks the first 100 returned scenes, keeps up to ten qualifying provider and timestamp pairs sorted by capture time, and favors higher overlap for duplicates. Only scenes explicitly marked as open data are retained. Overlap is a fraction of the area. Even 90% coverage cannot ensure the exact observation point is visible. Cloud percentage refers to the scene. Missing values mean unknown.

The connector writes only timestamps, provider codes, overlap fractions and cloud percentages to `private/skyfi.json`. No URLs or API keys are saved. Each run updates only the areas requested. The previous snapshot remains if a request fails. Repeat to refresh. GitHub Pages cannot read these private local results. The capture time and search time may be far apart. The data have no effect on backtests or positions.

Offline tests use mocked network responses. Run `python3 -m unittest discover -s tests -p test_skyfi.py` from the project root. The [API schema](https://app.skyfi.com/platform-api/openapi.json) documents archive searches and distinguishes them from paid ordering.
