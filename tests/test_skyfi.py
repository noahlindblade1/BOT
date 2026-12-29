"""Offline archive connector tests. All vendor requests are mocked."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import skyfi as s

NOW = datetime(2026, 12, 29, 20, tzinfo=timezone.utc)
SAMPLE = dict(openData=True, captureTimestamp='2026-12-28T08:00:00Z',
              provider='SENTINEL2', cloudCoveragePercent=0, overlapRatio=.97,
              thumbnailUrls={'200x200': 'sensitive'}, tilesUrl='sensitive')


class Skyfi(unittest.TestCase):
    def test_areas_are_closed(self):
        areas = s.areas(json.loads((s.ROOT / 'docs/places.json').read_text()))
        self.assertEqual(len(areas), 25)
        self.assertEqual(areas['AUSTIN'], s.AUSTIN)
        self.assertNotEqual(areas['AUSTIN'], areas['KXLOWTAUS'])
        for aoi in areas.values():
            pts = aoi.split('((')[1].split('))')[0].split(', ')
            self.assertEqual(pts[0], pts[-1])
            self.assertEqual(len(pts), 5)

    def test_open_recent_high_coverage_metadata_only(self):
        def fake(payload):
            self.assertTrue(payload['openData'])
            self.assertEqual(payload['aoi'], s.AUSTIN)
            self.assertEqual(payload['resolutions'], ['LOW'])
            self.assertEqual(payload['productTypes'], ['DAY'])
            return dict(archives=[SAMPLE, dict(SAMPLE, openData=False, provider='VANTOR'),
                                  dict(SAMPLE, captureTimestamp='2026-06-25T11:00:00Z'),
                                  dict(SAMPLE, captureTimestamp='2026-12-29T22:00:00Z'),
                                  dict(SAMPLE, provider='https://example.com'),
                                  dict(SAMPLE, provider='OTHER', overlapRatio=.3),
                                  dict(SAMPLE, captureTimestamp='2026-12-29T15:00:00+02:00',
                                       cloudCoveragePercent=-1)])
        result = s.search(s.AUSTIN, NOW, fake)
        self.assertEqual(result['asOf'], '2026-12-29T20:00:00Z')
        self.assertEqual(len(result['rows']), 2)
        self.assertEqual(result['rows'][0]['captured'], '2026-12-29T13:00:00Z')
        self.assertIsNone(result['rows'][0]['cloud'])
        self.assertEqual(result['rows'][1]['cloud'], 0)
        self.assertNotIn('sensitive', json.dumps(result))

    def test_network_target_and_auth(self):
        with patch.dict(os.environ, {'SKYFI_API_KEY': 'fixture'}), patch.object(s, 'build_opener') as opener:
            reply = opener.return_value.open.return_value.__enter__.return_value
            reply.status, reply.read.return_value = 200, b'{"archives":[]}'
            self.assertEqual(s.query({}), {'archives': []})
            req = opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url, 'https://app.skyfi.com/platform-api/archives')
            self.assertEqual(req.get_method(), 'POST')
            self.assertNotIn('fixture', str(req.data))
            self.assertEqual(req.get_header('X-skyfi-api-key'), 'fixture')
            self.assertIsNone(s.NoRedirect().redirect_request(req))

    def test_missing_key_fails_offline(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(RuntimeError):
            s.query({})

    def test_failed_query_preserves_previous_result(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / 'skyfi.json'
            areas = {'AUSTIN': s.AUSTIN}
            s.update(['AUSTIN'], areas, dest, lambda _: {'archives': []})
            first = dest.read_bytes()
            with self.assertRaises(ValueError):
                s.update(['AUSTIN'], areas, dest, lambda _: {'error': 'no data'})
            self.assertEqual(first, dest.read_bytes())
            self.assertEqual(json.loads(first)['AUSTIN']['rows'], [])
