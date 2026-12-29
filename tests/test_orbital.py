"""Offline verification of the independently acquired color and cloud products."""
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

try:
    from scripts import orbital
except ModuleNotFoundError as exc:
    if exc.name != 'PIL':
        raise
    orbital = None


class PublishedImages(unittest.TestCase):
    def test_published_pairs_and_source_provenance(self):
        docs = Path(__file__).resolve().parents[1] / 'docs'
        manifest = json.loads((docs/'orbital.json').read_text(encoding='utf-8'))
        self.assertEqual(len(manifest['regions']), 4)
        digests = set()
        for region in manifest['regions']:
            frames = region['frames']
            self.assertEqual(len(frames), 2)
            self.assertLess(frames[0]['date'], frames[1]['date'])
            boxes = set()
            for frame in frames:
                path = docs / frame['image']
                self.assertEqual(path.parent, docs/'earth')
                self.assertEqual(sha256(path.read_bytes()).hexdigest(), frame['sha256'])
                self.assertNotIn(frame['sha256'], digests)
                digests.add(frame['sha256'])
                for field, layer in [('url','layerId'), ('metricUrl','metricLayer')]:
                    url = urlparse(frame[field])
                    self.assertEqual(url.scheme, 'https')
                    self.assertEqual(url.hostname, 'gibs.earthdata.nasa.gov')
                    query = parse_qs(url.query)
                    self.assertEqual(query['LAYERS'], [manifest[layer]])
                    self.assertEqual(query['TIME'], [frame['date']])
                    boxes.add(query['BBOX'][0])
                valid = frame['validPixels']
                self.assertLessEqual(frame['highPixels'], valid)
                self.assertEqual(frame['coverage'], round(100*valid/frame['totalPixels'], 2))
                self.assertEqual(frame['metric'], round(100*frame['highPixels']/valid, 2) if valid else None)
            self.assertEqual(len(boxes), 1)


@unittest.skipIf(orbital is None, 'Install Pillow to test the optional collector.')
class CloudMetrics(unittest.TestCase):
    XML = b"""<ColorMaps><ColorMap units="m"><Entries>
    <ColorMapEntry rgb="0,0,0" transparent="true" nodata="true"/>
    <ColorMapEntry rgb="0,80,0" transparent="false" value="[7200,7250)"/>
    <ColorMapEntry rgb="0,136,238" transparent="false" value="[8000,8050)"/>
    </Entries></ColorMap></ColorMaps>"""

    def test_missing_and_low_values_have_different_denominators(self):
        codes = orbital.palette(self.XML)
        low = (0,80,0,255)
        high = (0,136,238,255)
        missing = (0,0,0,0)

        class Grid:
            mode, width, height = 'RGBA', 10, 10

            def getcolors(self, maximum):
                return self.pixels

        grid = Grid()
        grid.pixels = [(2,high),(8,low),(90,missing)]
        result = orbital.cloud_counts(grid, codes)
        self.assertEqual(result['metric'], 20)
        self.assertEqual(result['coverage'], 10)
        grid.pixels = [(100, missing)]
        self.assertIsNone(orbital.cloud_counts(grid, codes)['metric'])
        grid.pixels = [(100, low)]
        self.assertEqual(orbital.cloud_counts(grid, codes)['metric'], 0)
        grid.pixels = [(100, (0,0,0,255))]
        with self.assertRaises(ValueError):
            orbital.cloud_counts(grid, codes)

    def test_cannot_silently_mix_height_bins_or_units(self):
        for xml in [self.XML.replace(b'7250',b'8300'), self.XML.replace(b'"m"',b'"km"')]:
            with self.assertRaises(ValueError):
                orbital.palette(xml)

    def test_failed_refresh_preserves_existing_index(self):
        with TemporaryDirectory() as folder:
            target = Path(folder)
            before = target / 'orbital.json'
            before.write_text('unchanged')
            with patch.object(orbital, 'fetch', return_value=self.XML), \
                    patch.object(orbital, 'frame', side_effect=TimeoutError):
                with self.assertRaises(TimeoutError):
                    orbital.refresh(date(2020,1,1), target)
            self.assertEqual(before.read_text(), 'unchanged')
            self.assertFalse((target/'earth').exists())

    def test_invalid_dates_rejected_before_network(self):
        with self.assertRaises(ValueError):
            orbital.refresh(date(2050,1,1))
        with self.assertRaises(ValueError):
            orbital.refresh(date(2020,1,1),interval=0)


if __name__ == '__main__':
    unittest.main()
