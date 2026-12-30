import base64
import copy
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import windows_runner as w


class WindowsTests(unittest.TestCase):
    def setUp(self):
        self.before = json.loads((w.ROOT/'docs'/'team.json').read_bytes())
        self.before['asOf'] = int(time.time())-300
        self.after = copy.deepcopy(self.before)
        self.after.update(runner='windows',asOf=int(time.time())-1,radar=dict(venues=[],opportunities=[]))
        self.blob = dict(encoding='base64',sha='initial',content=base64.b64encode(json.dumps(self.before).encode()))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for mock in (patch.object(w,'LOG',Path(folder.name)/'worker.log'),
                     patch.object(w,'calculate',return_value=self.after),
                     patch.object(w,'api',return_value=self.blob)):
            mock.start()
            self.addCleanup(mock.stop)

    def test_single_put_to_ledger_only(self):
        w.api.side_effect = [self.blob,dict(content=dict(path='team.json'),commit=dict(sha='new'))]
        w.run()
        self.assertEqual(w.api.call_count,2)
        self.assertEqual(w.api.call_args_list[0].args,(w.FILE+'?ref=paper-feed',))
        path,body = w.api.call_args.args
        self.assertEqual(path,'repos/noahlindblade1/BOT/contents/team.json')
        self.assertEqual((body['sha'],body['branch']),('initial','paper-feed'))
        self.assertEqual(json.loads(base64.b64decode(body['content'])),self.after)

    def test_dry_run_and_bad_data_never_publish(self):
        w.run(True)
        self.assertEqual(w.api.call_count,1)
        for broken in ('cash','realized','equity'):
            self.after['accounts'][0][broken]+=1
            with self.assertRaises(ValueError):
                w.run()
            self.after['accounts'][0][broken]-=1
        self.assertEqual(w.api.call_count,4)

    def test_stale_scan_cannot_publish(self):
        self.after['asOf']=self.before['asOf']
        with self.assertRaises(ValueError):
            w.run()
        self.assertEqual(w.api.call_count,1)

    def test_reject_conflict_and_no_retry(self):
        w.api.side_effect = [self.blob, FileExistsError()]
        with self.assertRaises(FileExistsError):
            w.run()
        self.assertEqual(w.api.call_count,2)

    def test_unconfirmed_does_not_retry(self):
        w.api.side_effect = [self.blob,{}]
        with self.assertRaises(RuntimeError):
            w.run()
        self.assertEqual(w.api.call_count,2)

    def test_identity_and_ledger(self):
        for change in ({'id':'lab'},{'cash':1.5},{'equity':False}):
            bad=copy.deepcopy(self.before)
            bad['accounts'][0].update(change)
            with self.assertRaises(ValueError):
                w.verify(bad)
