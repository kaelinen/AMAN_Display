import os
import tempfile
import unittest
from AMAN_lib.ConfigPaths import load_paths, validate_paths

class ConfigPathTests(unittest.TestCase):
    def test_three_independent_absolute_paths(self):
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for name in ('a.cfg', 'b.cfg', 'c.dat'):
                path = os.path.join(d, name)
                with open(path, 'w') as f: f.write('test')
                paths.append(path)
            ini = os.path.join(d, 'config.ini')
            with open(ini, 'w') as f:
                f.write('[adaptation_paths]\nstar={}\narrival_routes={}\nnavpoints={}\n'.format(*paths))
            actual = load_paths(ini)
            self.assertEqual([actual[k] for k in ('star','arrival_routes','navpoints')], paths)
            self.assertEqual(validate_paths(actual), [])
    def test_missing_file_reported(self):
        with tempfile.TemporaryDirectory() as d:
            ini = os.path.join(d, 'config.ini')
            with open(ini, 'w') as f:
                f.write('[adaptation_paths]\nstar=missing.cfg\narrival_routes=missing2.cfg\nnavpoints=missing.dat\n')
            self.assertEqual(len(validate_paths(load_paths(ini))), 3)
    def test_missing_key_fails(self):
        with tempfile.TemporaryDirectory() as d:
            ini = os.path.join(d, 'config.ini')
            with open(ini, 'w') as f:f.write('[adaptation_paths]\nstar=a\n')
            with self.assertRaises(ValueError):load_paths(ini)

if __name__ == '__main__':unittest.main()
