"""Search only the SkyFi open-data archive. No imagery orders or tasking."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.error import HTTPError
import argparse
import json
import math
import os
import re
import time

ROOT = Path(__file__).resolve().parents[1]
CATALOG = 'https://app.skyfi.com/platform-api/archives'
AUSTIN = ('POLYGON ((-97.717074 30.289612, -97.717086 30.244508, '
          '-97.769036 30.244508, -97.769048 30.289612, -97.717074 30.289612))')
MIN_OVERLAP = 0.90
WINDOW = timedelta(days=14)


def areas(places):
    out = {'AUSTIN': AUSTIN}
    for key, item in places.items():
        if not re.fullmatch(r'KXLOWT[A-Z]+', key):
            raise ValueError('Unexpected station identifier')
        lat, lon = float(item['lat']), float(item['lng'])
        if not (-85 < lat < 85 and -179 < lon < 179):
            raise ValueError('Invalid station')
        dx = .05 / math.cos(math.radians(lat))
        points = [(lon+dx, lat+.05), (lon+dx, lat-.05), (lon-dx, lat-.05), (lon-dx, lat+.05)]
        out[key] = 'POLYGON ((' + ', '.join(f'{x:.6f} {y:.6f}' for x, y in points + points[:1]) + '))'
    return out


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def query(params):
    key = os.environ.get('SKYFI_API_KEY', '').strip()
    if not key:
        raise RuntimeError('Set SKYFI_API_KEY in the local process environment.')
    req = Request(CATALOG, data=json.dumps(params).encode(), method='POST',
                  headers={'Accept': 'application/json', 'Content-Type': 'application/json'})
    req.add_unredirected_header('X-Skyfi-Api-Key', key)
    with build_opener(NoRedirect()).open(req, timeout=20) as response:
        raw = response.read(8_000_001)
        if response.status != 200 or len(raw) > 8_000_000:
            raise ValueError('Unexpected archive response')
        return json.loads(raw)


def percent(value, limit):
    if type(value) in (float, int) and 0 <= value <= limit:
        return value
    return None


def iso(t):
    return t.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def search(aoi, now, fetch=query):
    start = now - WINDOW
    payload = dict(aoi=aoi, openData=True, productTypes=['DAY'], resolutions=['LOW'],
                   fromDate=iso(start), toDate=iso(now), minOverlapRatio=MIN_OVERLAP, pageSize=100)
    raw = fetch(payload)
    if not isinstance(raw, dict) or not isinstance(raw.get('archives'), list):
        raise ValueError('Malformed archive response')
    rows = {}
    for item in raw['archives']:
        if not isinstance(item, dict) or item.get('openData') is not True:
            continue
        overlap = percent(item.get('overlapRatio'), 1)
        provider = item.get('provider')
        if overlap is None or overlap < MIN_OVERLAP or not isinstance(provider, str):
            continue
        if not re.fullmatch(r'[A-Z][A-Z0-9_]{1,40}', provider):
            continue
        try:
            captured = datetime.fromisoformat(item['captureTimestamp'].replace('Z', '+00:00'))
        except (TypeError, KeyError, ValueError, AttributeError):
            continue
        if captured.tzinfo is None or not start <= captured <= now:
            continue
        row = dict(captured=iso(captured), provider=provider,
                   cloud=percent(item.get('cloudCoveragePercent'), 100), overlap=overlap)
        key = (row['captured'], provider)
        if key not in rows or rows[key]['overlap'] < overlap:
            rows[key] = row
    return dict(asOf=iso(now), rows=[rows[k] for k in sorted(rows, reverse=True)[:10]])


def update(selected, available, output, fetch=query):
    if not selected or not set(selected) <= available.keys():
        raise ValueError('Unknown location')
    data = json.loads(output.read_bytes()) if output.exists() else {}
    if not isinstance(data, dict):
        raise ValueError('Invalid catalog cache')
    for i, key in enumerate(dict.fromkeys(selected)):
        if i:
            time.sleep(.3)
        data[key] = search(available[key], datetime.now(timezone.utc), fetch)
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile('w', dir=output.parent, delete=False, encoding='utf8') as tmp:
        json.dump(data, tmp, allow_nan=False, separators=(',', ':'))
    os.replace(tmp.name, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('locations', nargs='*', help='AUSTIN or series keys from docs/places.json')
    parser.add_argument('--all', action='store_true')
    args = parser.parse_args()
    if not os.environ.get('SKYFI_API_KEY', '').strip():
        parser.error('Set SKYFI_API_KEY privately in the local environment.')
    places = areas(json.loads((ROOT / 'docs/places.json').read_bytes()))
    selected = list(places) if args.all else args.locations or ['AUSTIN']
    if not set(selected) <= places.keys() or (args.all and args.locations):
        parser.error('Specify --all or known location keys.')
    try:
        update(selected, places, ROOT / 'private/skyfi.json')
    except HTTPError as exc:
        parser.exit(1, f'Archive search returned HTTP {exc.code}. Saved data unchanged.\n')
    except (OSError, ValueError, RuntimeError, TypeError):
        parser.exit(1, 'Archive refresh failed. Saved data unchanged.\n')
    print(f'Updated {len(set(selected))} areas in private/skyfi.json')


if __name__ == '__main__':
    main()
