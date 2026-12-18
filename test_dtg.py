import unittest
from datetime import datetime, timedelta, timezone
from AMAN_lib.DistanceToGo import DistanceToGo

class DTGTests(unittest.TestCase):
    def setUp(self):
        import os
        base = os.environ.get('AMAN_TEST_ADAPTATION_DIR')
        if not base:
            self.skipTest('Set AMAN_TEST_ADAPTATION_DIR to folder containing three original files')
        self.d = DistanceToGo({'star':os.path.join(base,'star.cfg.txt'), 'arrival_routes':os.path.join(base,'app_routes_common.cfg.txt'), 'navpoints':os.path.join(base,'navpoints.dat.txt')}, max_age_seconds=3600)
        self.t = datetime(2026,12,15,9,50,tzinfo=timezone.utc)
        self.d.flights['test']=(self.t,'14','RILAX', [('RILAX',self.t),('FARP14',self.t+timedelta(minutes=10)),('14',self.t+timedelta(minutes=15))])
    def test_interpolation(self):
        value,status=self.d.estimate('test',self.t+timedelta(minutes=5))
        self.assertEqual(status,'PRED')
        self.assertGreater(value,0)
    def test_stale(self):
        self.d.max_age_seconds = 120
        self.assertEqual(self.d.estimate('test',self.t+timedelta(minutes=5))[1],'STALE')
    def test_outside(self):
        self.assertEqual(self.d.estimate('test',self.t-timedelta(seconds=1))[1],'OUTSIDE_ETOS')
    def test_missing(self):
        self.assertEqual(self.d.estimate('unknown')[1],'NO_TRAJECTORY')
