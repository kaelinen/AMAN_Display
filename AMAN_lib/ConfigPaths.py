"""External AMAN adaptation paths, Python 3.6 compatible."""
import configparser
import os

KEYS = ('star', 'arrival_routes', 'navpoints')


def load_paths(config_file):
    config_file = os.path.abspath(os.path.expanduser(config_file))
    if not os.path.isfile(config_file):
        raise ValueError('Configuration file not found: {}'.format(config_file))
    cfg = configparser.ConfigParser(interpolation=None)
    with open(config_file, 'r') as handle:
        cfg.read_file(handle)
    if not cfg.has_section('adaptation_paths'):
        raise ValueError('Missing [adaptation_paths] in {}'.format(config_file))
    result = {}
    for key in KEYS:
        if not cfg.has_option('adaptation_paths', key):
            raise ValueError('Missing adaptation_paths.{} in {}'.format(key, config_file))
        raw = cfg.get('adaptation_paths', key).strip()
        if not raw:
            raise ValueError('Empty adaptation_paths.{}'.format(key))
        expanded = os.path.expandvars(os.path.expanduser(raw))
        if not os.path.isabs(expanded):
            expanded = os.path.join(os.path.dirname(config_file), expanded)
        result[key] = os.path.abspath(expanded)
    return result


def validate_paths(paths):
    problems = []
    for key in KEYS:
        path = paths[key]
        if not os.path.isfile(path):
            problems.append('{}: not a file: {}'.format(key, path))
        elif not os.access(path, os.R_OK):
            problems.append('{}: not readable: {}'.format(key, path))
    return problems
