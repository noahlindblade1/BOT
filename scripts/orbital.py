"""Collect paired NASA GIBS true-color images and decode the VIIRS daytime cloud-top map."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import json
import math
import os
from pathlib import Path
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from PIL import Image, ImageStat

DOCS = Path(__file__).resolve().parents[1] / 'docs'
WMS = 'https://gibs.earthdata.nasa.gov/wms/epsg3857/best/wms.cgi'
PALETTE = 'https://gibs.earthdata.nasa.gov/colormaps/v1.3/MODIS_VIIRS_Cloud_Top_Height.xml'
RGB = 'VIIRS_NOAA20_CorrectedReflectance_TrueColor'
CLOUD = 'VIIRS_NOAA20_Cloud_Top_Height_Day'
WIDTH, HEIGHT = 1200, 650
THRESHOLD = 8000
REGIONS = [
    ('gulf', 'Gulf Coast', 'Energy', (-93, 29.2, 13),
     'Compare weather over Texas and Louisiana. Check port and offshore notices before inferring an outage.'),
    ('valley', 'California', 'Agriculture', (-120, 37.3, 11),
     'Inspect the Central Valley and Sierra Nevada. Confirm rainfall and snowpack with ground sensors.'),
    ('desert', 'Arizona', 'Solar power', (-112, 34, 10),
     'Review the desert Southwest. Verify local irradiance and generation separately.'),
    ('lakes', 'Great Lakes', 'Weather', (-85, 43.5, 16),
     'Compare cloud patterns over the lakes. Check station observations for precipitation and temperature.'),
]


def fetch(url):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'User-Agent': 'MarketLab/1.0 Earth imagery research'}),
                         timeout=35) as response:
                content = response.read(6_000_001)
                if not content or len(content) > 6_000_000:
                    raise ValueError('Empty or oversized NASA response')
                return content
        except (TimeoutError, URLError) as exc:
            if attempt == 2 or isinstance(exc, HTTPError) and exc.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(2 ** (attempt + 1))


def bounds(spec):
    """Return a Web Mercator rectangle with square display pixels and the matching lon/lat box."""
    lon, lat, span = spec
    radius = 6378137
    x = math.radians(lon) * radius
    y = math.asinh(math.tan(math.radians(lat))) * radius
    dx = math.radians(span / 2) * radius
    dy = dx * HEIGHT / WIDTH
    projected = (x-dx, y-dy, x+dx, y+dy)
    south, north = (math.degrees(math.atan(math.sinh(v / radius))) for v in [y-dy, y+dy])
    return projected, [lon-span/2, round(south, 6), lon+span/2, round(north, 6)]


def map_url(spec, day, layer):
    coords, _ = bounds(spec)
    fmt = 'jpeg' if layer == RGB else 'png'
    params = dict(SERVICE='WMS', VERSION='1.1.1', REQUEST='GetMap', LAYERS=layer,
                  STYLES='', SRS='EPSG:3857', BBOX=','.join(f'{v:.2f}' for v in coords),
                  WIDTH=WIDTH, HEIGHT=HEIGHT, FORMAT='image/'+fmt, TIME=day.isoformat())
    return WMS + '?' + urlencode(params, safe=',:/')


def palette(xml):
    """Only exact palette colors, in meters, can provide a cloud height classification."""
    codes = {}
    for layer in ElementTree.fromstring(xml).iter('ColorMap'):
        if layer.get('units') != 'm':
            continue
        for row in layer.iter('ColorMapEntry'):
            if row.get('transparent') != 'false' or row.get('nodata') == 'true':
                continue
            rgb = tuple(map(int, row.attrib['rgb'].split(',')))
            low, high = row.attrib['value'][1:-1].split(',')
            if rgb in codes or float(low) < THRESHOLD < float(high):
                raise ValueError('Ambiguous NASA cloud-height palette')
            codes[rgb] = float(low) >= THRESHOLD
    if set(codes.values()) != {True, False}:
        raise ValueError('Unrecognized NASA cloud-height palette')
    return codes


def read_image(raw, expected):
    image = Image.open(BytesIO(raw))
    if image.format != expected or image.size != (WIDTH, HEIGHT):
        raise ValueError('Unexpected format or dimensions in NASA response')
    image.load()
    return image


def cloud_counts(image, codes):
    """Map pixel counts, unweighted by geographic area. Transparent cells carry no height."""
    if image.mode != 'RGBA':
        raise ValueError('Cloud map must include an alpha channel')
    total = image.width * image.height
    observed = above = 0
    for count, rgba in image.getcolors(total):
        if not rgba[3]:
            continue
        if rgba[3] != 255 or rgba[:3] not in codes:
            raise ValueError('Cloud map includes an unrecognized color or transparency')
        observed += count
        if codes[rgba[:3]]:
            above += count
    return dict(validPixels=observed, highPixels=above, totalPixels=total,
                coverage=round(100*observed/total, 2),
                metric=round(100*above/observed, 2) if observed else None)


def frame(job, codes):
    key, spec, stamp = job
    url = map_url(spec, stamp, RGB)
    metric_url = map_url(spec, stamp, CLOUD)
    raw = fetch(url)
    image = read_image(raw, 'JPEG')
    if image.mode != 'RGB' or max(ImageStat.Stat(image).stddev) < 2:
        raise ValueError('Blank or unusable image returned for ' + key + ' on ' + str(stamp))
    metric_raw = fetch(metric_url)
    counts = cloud_counts(read_image(metric_raw, 'PNG'), codes)
    digest = sha256(raw).hexdigest()
    name = f'earth/{key}-{stamp.isoformat()}-{digest[:8]}.jpg'
    return dict(date=stamp.isoformat(), image=name, url=url, metricUrl=metric_url,
                sha256=digest, metricSha256=sha256(metric_raw).hexdigest(), **counts), raw


def persist(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        file.write(payload)
    try:
        temp.chmod(0o644)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def refresh(end, destination=DOCS, interval=7):
    if interval < 1 or end >= datetime.now(timezone.utc).date():
        raise ValueError('Select completed UTC dates separated by at least one day.')
    stamps = [end - timedelta(days=interval), end]
    xml = fetch(PALETTE)
    colors = palette(xml)
    jobs = [(key, spec, stamp) for key, _, _, spec, _ in REGIONS for stamp in stamps]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda j: frame(j, colors), jobs))
    if len({item['sha256'] for item, _ in results}) != len(jobs):
        raise ValueError('NASA returned duplicate images across regions or days.')
    if any(not any(item['validPixels'] for item, _ in results[i::2]) for i in (0, 1)):
        raise ValueError('Missing cloud observations across all regions. Try an earlier date.')
    regions = []
    for idx, (key, name, sector, spec, context) in enumerate(REGIONS):
        records = [row for row, _ in results[2*idx:2*idx+2]]
        regions.append(dict(id=key, name=name, sector=sector, context=context,
                            bbox=bounds(spec)[1], frames=records))
    manifest = dict(as_of=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z'),
                    source='NASA GIBS', layer='NOAA-20 VIIRS · True color', layerId=RGB,
                    attribution='NASA Earthdata GIBS · NOAA-20 VIIRS',
                    metricLabel='Cloud tops ≥8 km', metricUnit='%', metricLayer=CLOUD,
                    paletteUrl=PALETTE, paletteSha256=sha256(xml).hexdigest(),
                    caveat=('Share of valid cloud-top pixels at or above 8 km. Coverage is the share of '
                            'all map pixels with a valid reading. Missing readings can include clear skies '
                            'or data gaps. Daily images may be revised. Original release times are unknown.'),
                    regions=regions)
    # Store only the source JPEG bytes. Publish the new index last so a failed download
    # cannot break the previous snapshot. Old image files are left available to clients.
    for item, raw in results:
        persist(destination / item['image'], raw)
    persist(destination / 'orbital.json', (json.dumps(manifest, ensure_ascii=False, indent=2)+'\n').encode())
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--end', type=date.fromisoformat,
                        default=datetime.now(timezone.utc).date()-timedelta(days=2),
                        help='Most recent UTC map date in YYYY-MM-DD, default two days ago')
    parser.add_argument('--interval', type=int, default=7, help='Days separating the maps')
    parser.add_argument('--out', type=Path, default=DOCS, help='Directory for manifest and earth/ images')
    args = parser.parse_args()
    document = refresh(args.end, args.out, args.interval)
    print('Saved satellite maps at', args.out)
    for region in document['regions']:
        for item in region['frames']:
            print(region['name'], item['date'], 'high tops (%)', item['metric'],
                  'valid map coverage (%)', item['coverage'])
