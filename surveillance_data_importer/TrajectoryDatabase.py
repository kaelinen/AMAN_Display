"""SQLite persistence for CAT062 historical arrival investigations. Python 3.6.8."""
import datetime
import json
import sqlite3

UTC = datetime.timezone.utc
SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS surveillance_observations (
 observation_id INTEGER PRIMARY KEY, timestamp_utc TEXT, received_at_utc TEXT NOT NULL,
 sac INTEGER NOT NULL, sic INTEGER NOT NULL, track_number INTEGER NOT NULL,
 callsign TEXT, latitude REAL, longitude REAL, groundspeed_kt REAL, heading_deg REAL,
 flight_level REAL, aircraft_address TEXT, source_file TEXT, source_sequence INTEGER,
 raw_json TEXT NOT NULL,
 UNIQUE(source_file, source_sequence, sac, sic, track_number)
);
CREATE INDEX IF NOT EXISTS idx_obs_time ON surveillance_observations(timestamp_utc);
CREATE INDEX IF NOT EXISTS idx_obs_track ON surveillance_observations(sac,sic,track_number,timestamp_utc);
CREATE INDEX IF NOT EXISTS idx_obs_callsign ON surveillance_observations(callsign,timestamp_utc);
CREATE TABLE IF NOT EXISTS flights (
 flight_id INTEGER PRIMARY KEY, callsign TEXT, aircraft_address TEXT,
 first_seen_utc TEXT, last_seen_utc TEXT, destination TEXT, arrival_runway TEXT,
 flight_status TEXT NOT NULL DEFAULT 'INCOMPLETE', identification_confidence REAL
);
CREATE INDEX IF NOT EXISTS idx_flights_callsign ON flights(callsign,first_seen_utc);
CREATE TABLE IF NOT EXISTS flight_tracks (
 flight_id INTEGER NOT NULL REFERENCES flights(flight_id),
 observation_id INTEGER NOT NULL UNIQUE REFERENCES surveillance_observations(observation_id),
 association_method TEXT NOT NULL, association_confidence REAL,
 PRIMARY KEY(flight_id,observation_id)
);
CREATE TABLE IF NOT EXISTS aman_flight_data (
 aman_record_id INTEGER PRIMARY KEY, flight_id INTEGER REFERENCES flights(flight_id),
 aman_flight_identifier TEXT, callsign TEXT, message_time_utc TEXT NOT NULL,
 arrival_runway TEXT, iaf TEXT, star_name TEXT, sequence_number INTEGER,
 quality_stage TEXT, eto_iaf_utc TEXT, eto_runway_utc TEXT, eto_touchdown_utc TEXT,
 raw_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_aman_callsign_time ON aman_flight_data(callsign,message_time_utc);
CREATE TABLE IF NOT EXISTS arrival_trajectories (
 trajectory_id INTEGER PRIMARY KEY, flight_id INTEGER NOT NULL UNIQUE REFERENCES flights(flight_id),
 runway TEXT, start_time_utc TEXT, end_time_utc TEXT, touchdown_time_utc TEXT,
 touchdown_source TEXT, total_distance_nm REAL, duration_seconds REAL,
 sample_count INTEGER, maximum_gap_seconds REAL,
 trajectory_quality TEXT NOT NULL DEFAULT 'INCOMPLETE', rejection_reason TEXT
);
CREATE TABLE IF NOT EXISTS trajectory_samples (
 trajectory_id INTEGER NOT NULL REFERENCES arrival_trajectories(trajectory_id),
 sample_index INTEGER NOT NULL, observation_id INTEGER NOT NULL REFERENCES surveillance_observations(observation_id),
 timestamp_utc TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL,
 groundspeed_kt REAL, heading_deg REAL, altitude_ft REAL,
 distance_flown_nm REAL, remaining_distance_nm REAL, time_to_touchdown_s REAL,
 distance_to_runway_nm REAL, PRIMARY KEY(trajectory_id,sample_index),
 UNIQUE(trajectory_id,observation_id)
);
CREATE TABLE IF NOT EXISTS ingest_errors (
 error_id INTEGER PRIMARY KEY, received_at_utc TEXT NOT NULL,
 source_file TEXT, source_sequence INTEGER, error_type TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS touchdown_references (
 flight_id INTEGER PRIMARY KEY REFERENCES flights(flight_id),
 touchdown_time_utc TEXT NOT NULL, runway TEXT NOT NULL,
 source TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0,1))
);
PRAGMA user_version=1;
'''

def iso(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if value.endswith('Z'):
            value = value[:-1] + '+00:00'
        # Normalize ISO numeric timezone offsets for Python 3.6 strptime.
        if len(value) >= 6 and value[-6] in ('+', '-') and value[-3] == ':':
            value = value[:-3] + value[-2:]
        # datetime.fromisoformat is not available in Python 3.6
        try:
            value = datetime.datetime.strptime(value, '%Y-%m-%dT%H:%M:%S%z')
        except ValueError:
            try:
                value = datetime.datetime.strptime(value, '%Y-%m-%dT%H:%M:%S.%f%z')
            except ValueError:
                raise ValueError('Expected timezone-aware ISO UTC timestamp')
    if not isinstance(value, datetime.datetime) or value.tzinfo is None:
        raise ValueError('Timestamp must be timezone-aware')
    return value.astimezone(UTC).isoformat(timespec='microseconds')

def parse_utc(value):
    """Parse timezone-aware ISO timestamps on Python 3.6, including +00:00 offsets."""
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            raise ValueError('Naive datetime is not UTC')
        return value.astimezone(UTC)
    text = iso(value)
    # Python 3.6 strptime %z does not reliably accept colon-separated offsets.
    # Normalize +HH:MM to +HHMM before parsing.
    if len(text) >= 6 and text[-6] in ('+', '-') and text[-3] == ':':
        text = text[:-3] + text[-2:]
    return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M:%S.%f%z').astimezone(UTC)

def resolve_tod(seconds, received_at):
    try:
        seconds = float(seconds)
    except (ValueError, TypeError):
        return None
    if not 0 <= seconds < 86400:
        return None
    received = parse_utc(received_at)
    midnight = received.replace(hour=0, minute=0, second=0, microsecond=0)
    return iso(min((midnight + datetime.timedelta(days=d, seconds=seconds) for d in (-1,0,1)),
                   key=lambda dt: abs((dt-received).total_seconds())))

class TrajectoryDatabase(object):
    def __init__(self, path):
        self.conn = sqlite3.connect(path, timeout=30)
        self.conn.execute('PRAGMA foreign_keys=ON')
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.execute('PRAGMA busy_timeout=30000')
        self.conn.executescript(SCHEMA)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        self.conn.close()

    def commit(self):
        self.conn.commit()

    def insert_observations(self, tracks, received_at, source_file=None, source_sequence=None):
        received = iso(received_at)
        count = 0
        for t in tracks:
            try:
                sac, sic, number = (int(t[k]) for k in ('sac','sic','track'))
            except (KeyError, ValueError, TypeError):
                continue
            if not all(0 <= x <= 65535 for x in (sac,sic,number)):
                continue
            timestamp = resolve_tod(t.get('time_utc_seconds'), received_at)
            callsign = (t.get('callsign') or t.get('flight_plan_callsign') or t.get('aircraft_derived_callsign') or '').strip().upper() or None
            lat, lon = t.get('lat'), t.get('lon')
            if lat is not None and lon is not None:
                try:
                    lat, lon = float(lat), float(lon)
                    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                        lat, lon = None, None
                except (TypeError,ValueError):
                    lat, lon = None, None
            else:
                lat, lon = None, None
            cur = self.conn.execute('''INSERT OR IGNORE INTO surveillance_observations
                (timestamp_utc,received_at_utc,sac,sic,track_number,callsign,latitude,longitude,
                 groundspeed_kt,heading_deg,flight_level,aircraft_address,source_file,source_sequence,raw_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (timestamp,received,sac,sic,number,callsign,lat,lon,
                 t.get('groundspeed_kt'),t.get('heading_deg'),t.get('flight_level'),
                 t.get('aircraft_address'),source_file,source_sequence,json.dumps(t,default=str,sort_keys=True)))
            count += max(0,cur.rowcount)
        return count

    def insert_aman(self, record):
        self.conn.execute('''INSERT INTO aman_flight_data
          (flight_id,aman_flight_identifier,callsign,message_time_utc,arrival_runway,iaf,star_name,
           sequence_number,quality_stage,eto_iaf_utc,eto_runway_utc,eto_touchdown_utc,raw_json)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
           (record.get('flight_id'),record.get('aman_flight_identifier'),record.get('callsign'),
            iso(record['message_time_utc']),record.get('arrival_runway'),record.get('iaf'),
            record.get('star_name'),record.get('sequence_number'),record.get('quality_stage'),
            iso(record.get('eto_iaf_utc')),iso(record.get('eto_runway_utc')),
            iso(record.get('eto_touchdown_utc')),json.dumps(record,sort_keys=True)))

    def insert_error(self, received_at, source, seq, kind, detail):
        self.conn.execute('INSERT INTO ingest_errors(received_at_utc,source_file,source_sequence,error_type,detail) VALUES(?,?,?,?,?)',
                          (iso(received_at),source,seq,kind,str(detail)[:1000]))

if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',default='lszh_trajectories.sqlite')
    args=parser.parse_args()
    db=TrajectoryDatabase(args.db)
    db.close()
    print('Initialized',args.db)
