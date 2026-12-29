# Satellite observations

NASA Earthdata's [Global Imagery Browse Services](https://nasa-gibs.github.io/gibs-api-docs/access-basics/) supplies the maps. Credit goes to NASA GIBS and the VIIRS instrument on NOAA-20. This project uses the [WMS service](https://nasa-gibs.github.io/gibs-api-docs/python-usage/) with two layers.

- `VIIRS_NOAA20_CorrectedReflectance_TrueColor` provides the original JPEGs shown on the dashboard. The files are unchanged responses from NASA. A date represents a daily mosaic that can combine multiple satellite passes.
- `VIIRS_NOAA20_Cloud_Top_Height_Day` supplies a separate lossless daytime map for the numerical comparison. The [NASA color map](https://gibs.earthdata.nasa.gov/colormaps/v1.3/MODIS_VIIRS_Cloud_Top_Height.xml) encodes height intervals in meters. NASA provides background on [VIIRS cloud properties](https://ladsweb.modaps.eosdis.nasa.gov/missions-and-measurements/products/CLDPROP_L2_VIIRS_NOAA20/). NOAA explains [cloud-top height above mean sea level](https://star.nesdis.noaa.gov/jpss/clouds.php).

## Reading the measurements

Each pair uses matching bounds, resolution and projection. The collector fetches a 1,200 × 650 Web Mercator image for each product and date. It classifies opaque pixels by exact color-map entry. Transparent pixels have no height value. Unexpected colors or units stop the refresh.

**Cloud tops ≥8 km** gives the percentage of valid cloud-height pixels at or above 8,000 meters. This threshold was chosen for comparison. **Coverage** gives the percentage of all 780,000 display pixels that have a valid height retrieval. Display pixels have unequal geographic area and nearby pixels can share the same underlying observation. Neither percentage estimates total regional cloud cover. Clear skies, missing observations and failed retrievals may all leave gaps.

For example, on December 27, 2026, the Gulf Coast map had 114,016 valid readings and zero readings at or above 8 km. The measured share was 0% with 14.62% coverage. Without any valid readings the share would be unavailable.

## Timing and market use

The published snapshot pairs December 20 and 27, 2026, over the Gulf Coast, California, Arizona and the Great Lakes. The `as_of` timestamp records when the collector finished downloading the data. Original release times are unknown. NASA can revise historical imagery and the two products can appear at different times. A true-color frame by itself cannot establish cloud height, storm damage, station temperature, generation or crop yield.

These maps provide context only. They do not affect strategy selection, trade entries or reported returns. To test a forward signal, first archive the unmodified products with their first confirmed receipt timestamps, define the rule, then use only quotes observed after receipt. The existing snapshot cannot establish a trade-time advantage.

## Refresh

The collector requires Python 3.10+ and Pillow. Viewing the saved maps needs neither. Run these commands from the project root.

```sh
python3 -m pip install Pillow
python3 scripts/orbital.py
python3 -m unittest discover -s tests -p 'test_orbital.py'
```

The default latest map date is two UTC days ago. If the cloud product is delayed, select an older end date. To reproduce the published date pair in a separate directory, run the following command.

```sh
python3 scripts/orbital.py --end 2026-12-27 --interval 7 --out dist/earth-check
```

The collector fetches the palette and sixteen map responses with at most three concurrent requests. It saves the true-color frames under `earth/` and replaces `orbital.json` last. A download failure leaves the earlier index intact. Older images remain available for cached pages. Each frame provides the direct NASA URLs, SHA-256 checksums for both products, displayed JPEG path and unrounded pixel counts. The dashboard is a saved snapshot until refreshed and republished.
