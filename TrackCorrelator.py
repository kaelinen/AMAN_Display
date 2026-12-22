"""Conservative AMAN-to-CAT062 callsign correlation. Python 3.6.8.
No network I/O; all timestamps use timezone-aware UTC datetimes.
"""
import datetime
import re

UTC = datetime.timezone.utc
CALLSIGN = re.compile(r'^[A-Z0-9]{2,8}$')


def normalize_callsign(value):
    if not isinstance(value, str):
        return None
    normalized = ''.join(value.upper().split())
    return normalized if CALLSIGN.match(normalized) else None


def utc_datetime(value):
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            return None
        return value.astimezone(UTC)
    return None


def time_of_day_to_utc(seconds, received_at):
    """Resolve CAT062 I062/070 seconds since UTC midnight near receive time."""
    received = utc_datetime(received_at)
    try:
        seconds = float(seconds)
    except (ValueError, TypeError):
        return None
    if received is None or not 0 <= seconds < 86400:
        return None
    midnight = received.replace(hour=0, minute=0, second=0, microsecond=0)
    candidate = midnight + datetime.timedelta(seconds=seconds)
    return min((candidate + datetime.timedelta(days=delta) for delta in (-1, 0, 1)),
               key=lambda dt: abs((dt - received).total_seconds()))


class TrackCorrelator(object):
    """Accepts dicts of active AMAN flights and decoded CAT062 tracks.

    AMAN fields: identifier, callsign (or callSign).
    CAT062 fields: sac, sic, track, callsign (or flight_plan_callsign,
    aircraft_derived_callsign), lat, lon, time_utc_seconds, received_at.
    received_at must be a timezone-aware UTC datetime supplied by the receiver.
    """
    def __init__(self, max_age_seconds=10.0, future_tolerance_seconds=2.0):
        if max_age_seconds <= 0 or future_tolerance_seconds < 0:
            raise ValueError('Invalid freshness thresholds')
        self.max_age_seconds = float(max_age_seconds)
        self.future_tolerance_seconds = float(future_tolerance_seconds)
        self.aman = {}
        self.tracks = {}
        self._matches = {}

    def update_aman_flights(self, flights):
        new = {}
        for flight in flights:
            identifier = flight.get('identifier')
            if identifier is None or not str(identifier).strip():
                continue
            identifier = str(identifier)
            new[identifier] = {'identifier': identifier,
                               'callsign': normalize_callsign(flight.get('callsign', flight.get('callSign')))}
        self.aman = new
        self._matches = {}

    def update_cat062_tracks(self, tracks):
        for item in tracks:
            try:
                key = tuple(int(item[k]) for k in ('sac', 'sic', 'track'))
            except (KeyError, ValueError, TypeError):
                continue
            if any(n < 0 or n > 65535 for n in key):
                continue
            callsign = normalize_callsign(item.get('callsign') or item.get('flight_plan_callsign')
                                          or item.get('aircraft_derived_callsign'))
            received_at = utc_datetime(item.get('received_at'))
            event_time = time_of_day_to_utc(item.get('time_utc_seconds'), received_at)
            track = dict(item)
            track['callsign'] = callsign
            track['received_at'] = received_at
            track['event_time'] = event_time
            old = self.tracks.get(key)
            if old and old['event_time'] and event_time and event_time < old['event_time']:
                continue
            self.tracks[key] = track
        self._matches = {}

    @staticmethod
    def _position_valid(track):
        try:
            lat, lon = float(track['lat']), float(track['lon'])
        except (KeyError, TypeError, ValueError):
            return False
        return -90 <= lat <= 90 and -180 <= lon <= 180 and lat == lat and lon == lon

    def _track_status(self, track, now):
        event = track.get('event_time')
        if event is None:
            return 'INVALID_TIME'
        age = (now - event).total_seconds()
        if age < -self.future_tolerance_seconds:
            return 'INVALID_TIME'
        if age > self.max_age_seconds:
            return 'STALE_TRACK'
        if not self._position_valid(track):
            return 'INVALID_POSITION'
        return 'MATCHED'

    def correlate(self, now=None):
        now = utc_datetime(now or datetime.datetime.now(UTC))
        if now is None:
            raise ValueError('now must be timezone-aware')
        by_aman = {}
        for flight in self.aman.values():
            if flight['callsign']:
                by_aman.setdefault(flight['callsign'], []).append(flight)
        by_track = {}
        for key, track in self.tracks.items():
            if track['callsign']:
                by_track.setdefault(track['callsign'], []).append((key, track))
        results = {}
        for identifier, flight in self.aman.items():
            cs = flight['callsign']
            status, selected = 'NO_CALLSIGN', None
            if cs:
                if len(by_aman.get(cs, [])) > 1:
                    status = 'DUPLICATE_AMAN'
                else:
                    candidates = by_track.get(cs, [])
                    eligible = [(key, track) for key, track in candidates
                                if self._track_status(track, now) == 'MATCHED']
                    if len(eligible) > 1:
                        status = 'DUPLICATE_TRACK'
                    elif len(eligible) == 1:
                        status, selected = 'MATCHED', eligible[0]
                    elif not candidates:
                        status = 'NO_TRACK'
                    else:
                        statuses = [self._track_status(track, now) for _, track in candidates]
                        status = ('INVALID_TIME' if 'INVALID_TIME' in statuses else
                                  'INVALID_POSITION' if 'INVALID_POSITION' in statuses else 'STALE_TRACK')
            results[identifier] = {'status': status, 'callsign': cs,
                                   'track_key': selected[0] if selected else None,
                                   'track': dict(selected[1]) if selected else None}
        self._matches = results
        return results

    def get_match(self, flight_identifier):
        return self._matches.get(str(flight_identifier),
                                 {'status': 'NO_AMAN_FLIGHT', 'track_key': None, 'track': None})
