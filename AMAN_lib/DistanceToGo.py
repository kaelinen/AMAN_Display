"""ETO-interpolated predicted distance to runway, with interpolation-fix diagnostics.
Python 3.6 compatible. No surveillance position is inferred.
"""
import math
import re
from datetime import datetime, timezone

BASE = '{http://www.orthogon.com/osyris/backendInterface/base}'
EARTH_NM = 3440.065


def blocks(text, kind):
    text = re.sub(r'(?m)#.*$', '', text)
    start = re.compile(r'\b' + re.escape(kind) + r'\s*\{')
    offset = 0
    while True:
        match = start.search(text, offset)
        if not match:
            return
        depth = 1
        i = match.end()
        begin = i
        while i < len(text) and depth:
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
            i += 1
        if depth:
            raise ValueError('Unbalanced {} block'.format(kind))
        yield text[begin:i - 1]
        offset = i


def field(text, key):
    m = re.search(r'(?m)^\s*' + re.escape(key) + r'\s*=\s*([^\s#]+)', text)
    return m.group(1).strip('"') if m else None


def load_route_defs(path, kind):
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    result = {}
    for body in blocks(text, kind):
        name = field(body, 'name')
        if name:
            result[name] = [field(p, 'fixRef') for p in blocks(body, 'point')]
    return result


def load_navpoints(path):
    result = {}
    with open(path, encoding='utf-8') as handle:
        for line in handle:
            if line.lstrip().startswith('#') or not line.strip():
                continue
            parts = [p.strip() for p in line.split(';')]
            if len(parts) < 3:
                continue
            try:
                lat, lon = float(parts[1]), float(parts[2])
            except ValueError:
                continue
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                result[parts[0]] = (lat, lon)
    return result


def great_circle(a, b):
    la1, lo1 = map(math.radians, a)
    la2, lo2 = map(math.radians, b)
    x = math.sin((la2 - la1) / 2.0) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2.0) ** 2
    return EARTH_NM * 2.0 * math.atan2(math.sqrt(x), math.sqrt(max(0.0, 1.0 - x)))


def timestamp(text):
    if not text or not text.endswith('Z'):
        return None
    try:
        return datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class DistanceToGo(object):
    def __init__(self, paths, max_age_seconds=120):
        self.stars = load_route_defs(paths['star'], 'star')
        self.routes = load_route_defs(paths['arrival_routes'], 'route')
        self.coords = load_navpoints(paths['navpoints'])
        self.max_age_seconds = max_age_seconds
        self.flights = {}
        self.last_aman_update = {}

    def ingest(self, root):
        backend = root if root.get('messageTime') else next((node for node in root.iter() if node.tag.split('}')[-1] == 'BackendIf'), None)
        message_time = timestamp(backend.get('messageTime')) if backend is not None else None
        if message_time is None:
            return
        for flight in root.iter('flight'):
            identifier = flight.findtext('./projectSequenceData/FlightIdentifier') or flight.findtext('./projectFlightData/FlightIdentifier')
            if not identifier:
                continue
            if message_time >= self.last_aman_update.get(identifier, message_time):
                self.last_aman_update[identifier] = message_time
            terminated = flight.get('isTerminated') == 'true' or flight.find('terminateFlightPlanData') is not None
            desequenced = flight.find('./arrivalSequenceData/arrivalStatus/' + BASE + 'deSequenced')
            if terminated or (desequenced is not None and desequenced.text == 'true'):
                self.flights.pop(identifier, None)
                continue
            arrival = flight.find('arrivalSequenceData')
            if arrival is None:
                continue
            runway = arrival.findtext('runwayId')
            star = arrival.findtext('starName')
            anchors = []
            for fix in arrival.findall('sequenceFix'):
                when = timestamp(fix.findtext('./eto/' + BASE + 'time'))
                if when is not None and fix.get('name'):
                    anchors.append((fix.get('name'), when))
            old = self.flights.get(identifier)
            if old is not None and message_time < old[0]:
                continue
            if old is not None and ((runway and runway != old[1]) or (star and star != old[2])):
                self.flights.pop(identifier, None)
            if runway and star and len(anchors) >= 2:
                self.flights[identifier] = (message_time, runway, star, anchors)

    def time_diagnostics(self, identifier, now=None):
        """UTC reference and anchor timing, independent of route geometry."""
        if now is None:
            now = datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError('DTG reference must be timezone-aware')
        now = now.astimezone(timezone.utc)
        state = self.flights.get(identifier)
        result = {'calc_utc': now.isoformat(), 'source_utc': None,
                  'first_eto_utc': None, 'last_eto_utc': None,
                  'fix_count': 0, 'delta_first_s': None, 'age_s': None}
        if state is None:
            return result
        updated, runway, star, anchors = state
        result.update(source_utc=updated.isoformat(),
                      first_eto_utc=anchors[0][1].isoformat(),
                      last_eto_utc=anchors[-1][1].isoformat(),
                      fix_count=len(anchors),
                      delta_first_s=round((now - anchors[0][1]).total_seconds(), 1),
                      age_s=round((now - updated).total_seconds(), 1))
        return result

    def estimate(self, identifier, now=None):
        """Return (DTG_NM or None, status); status includes active ETO fix pair."""
        if now is None:
            now = datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError('DTG reference must be timezone-aware')
        now = now.astimezone(timezone.utc)
        state = self.flights.get(identifier)
        if state is None:
            return None, 'NO_TRAJECTORY'
        updated, runway, star, anchors = state
        age = (now - updated).total_seconds()
        if age < -5:
            return None, 'FUTURE_TIMESTAMP'
        feeder = star.rsplit('-', 1)[-1]
        route = self.routes.get(feeder + '-' + runway)
        if not route or any(x in ('VECT', 'ORBIT') for x in route):
            return None, 'NO_ROUTE'
        if route[-1] != runway or len(route) < 2 or any(x not in self.coords for x in route):
            return None, 'NO_GEOMETRY'
        remaining = [0.0] * len(route)
        for i in range(len(route) - 2, -1, -1):
            remaining[i] = remaining[i + 1] + great_circle(self.coords[route[i]], self.coords[route[i + 1]])
        values = []
        for name, when in anchors:
            matches = [i for i, fix in enumerate(route) if fix == name]
            if len(matches) != 1:
                return None, 'ANCHOR_MISMATCH'
            values.append((when, matches[0], remaining[matches[0]], name))
        if any(values[i + 1][0] <= values[i][0] or values[i + 1][1] <= values[i][1]
               for i in range(len(values) - 1)):
            return None, 'INVALID_ETOS'
        for (t0, idx0, d0, name0), (t1, idx1, d1, name1) in zip(values, values[1:]):
            if t0 <= now <= t1:
                ratio = (now - t0).total_seconds() / (t1 - t0).total_seconds()
                label = 'PRED' if age <= self.max_age_seconds else 'OLD_PRED'
                # Keep the existing (value, status) interface: DisplayAMAN
                # already prints the status for every numeric DTG.
                status = '{} age={}s {}->{} ({}->RWY {}={:.1f}NM)'.format(
                    label, int(max(0, age)), name0, name1,
                    name1, runway, d1)
                return round(d0 + ratio * (d1 - d0), 1), status
        if now < values[0][0]:
            return None, 'BEFORE_FIRST_ETO'
        return None, 'AFTER_LAST_ETO'
