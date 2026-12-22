#!/usr/bin/env python3
"""Build ESTIMATED distance-to-runway-threshold labels, not verified touchdown ground truth.
Python 3.6.8. Requires v3 CSV and original SQLite surveillance observations.
"""
import argparse
import csv
import datetime as dt
import math
import os
import sqlite3
from collections import Counter

EARTH_NM=3440.065

def utc(s):
    s=s.replace('Z','+00:00')
    if len(s)>=6 and s[-6] in '+-' and s[-3]==':':s=s[:-3]+s[-2:]
    return dt.datetime.strptime(s,'%Y-%m-%dT%H:%M:%S.%f%z')

def nm(a,b):
    x,y=map(math.radians,a);p,q=map(math.radians,b)
    h=math.sin((p-x)/2)**2+math.cos(x)*math.cos(p)*math.sin((q-y)/2)**2
    return 2*EARTH_NM*math.asin(min(1,math.sqrt(max(0,h))))

SCHEMA='''CREATE TABLE IF NOT EXISTS estimated_trackmile_samples (
 source_file TEXT NOT NULL, session_id INTEGER NOT NULL, observation_id INTEGER NOT NULL,
 runway TEXT NOT NULL, endpoint_time_utc TEXT NOT NULL,
 endpoint_type TEXT NOT NULL CHECK(endpoint_type='ESTIMATED_THRESHOLD_PROXIMITY'),
 timestamp_utc TEXT NOT NULL, remaining_to_threshold_nm REAL NOT NULL,
 time_to_endpoint_s REAL NOT NULL, segment_count INTEGER NOT NULL,
 PRIMARY KEY(source_file,session_id,observation_id));
CREATE INDEX IF NOT EXISTS idx_estimated_trackmile_runway
 ON estimated_trackmile_samples(runway,timestamp_utc);
CREATE TABLE IF NOT EXISTS estimated_trackmile_sessions (
 source_file TEXT NOT NULL, session_id INTEGER NOT NULL, callsign TEXT,
 runway TEXT NOT NULL, endpoint_time_utc TEXT NOT NULL,
 sample_count INTEGER NOT NULL, start_time_utc TEXT NOT NULL,
 observed_distance_nm REAL NOT NULL, quality TEXT NOT NULL,
 runway_confidence TEXT NOT NULL, endpoint_type TEXT NOT NULL,
 PRIMARY KEY(source_file,session_id));'''

def calculate(rows,endpoint_time,max_gap_s=15,max_speed_kt=650):
    """rows chronological: (observation_id, timestamp, lat, lon).
    Returns (samples, rejection reason). No interpolation over gaps.
    """
    eligible=[r for r in rows if utc(r[1])<=utc(endpoint_time)]
    if len(eligible)<2:return [],'INSUFFICIENT_ENDPOINT_COVERAGE'
    # Require a real surveillance observation at the selected endpoint.
    if abs((utc(eligible[-1][1])-utc(endpoint_time)).total_seconds())>1:
        return [],'ENDPOINT_NOT_OBSERVED'
    backwards=[];remaining=0.0;segments=0
    backwards.append((eligible[-1][0],eligible[-1][1],0.0,0.0,0))
    end=utc(endpoint_time)
    for i in range(len(eligible)-2,-1,-1):
        a,b=eligible[i],eligible[i+1]
        seconds=(utc(b[1])-utc(a[1])).total_seconds()
        if seconds<=0:return [],'NON_MONOTONIC_TIME'
        step=nm((a[2],a[3]),(b[2],b[3]))
        if seconds>max_gap_s:return [],'SURVEILLANCE_GAP'
        if step*3600/seconds>max_speed_kt:return [],'IMPLAUSIBLE_JUMP'
        remaining+=step;segments+=1
        backwards.append((a[0],a[1],remaining,(end-utc(a[1])).total_seconds(),segments))
    return list(reversed(backwards)),None

def run(db_path,validation_csv,source_prefix='txt:',min_duration_s=600):
    db=sqlite3.connect(db_path)
    stats=Counter()
    try:
        db.executescript(SCHEMA)
        with open(validation_csv,newline='',encoding='utf-8-sig') as f:
            reader=csv.DictReader(f)
            for row in reader:
                stats['sessions_seen']+=1
                if row['quality']!='GOOD':stats['excluded_quality']+=1;continue
                if row['runway_confidence']!='HIGH' or not row['runway']:
                    stats['excluded_runway']+=1;continue
                endpoint=row['threshold_crossing_utc']
                if not endpoint:stats['excluded_endpoint']+=1;continue
                if float(row['duration_s'])<min_duration_s:
                    stats['excluded_duration']+=1;continue
                ident=row['identity'];start=row['start_utc'];end=row['end_utc']
                # Match the same source, aircraft identity and exact session time range.
                sql='''SELECT observation_id,timestamp_utc,latitude,longitude
                       FROM surveillance_observations WHERE source_file LIKE ?
                       AND COALESCE(NULLIF(aircraft_address,''),callsign)=?
                       AND timestamp_utc>=? AND timestamp_utc<=?
                       ORDER BY timestamp_utc,observation_id'''
                data=db.execute(sql,(source_prefix+'%',ident,start,end)).fetchall()
                samples,error=calculate(data,endpoint)
                if error:
                    stats['excluded_'+error.lower()]+=1;continue
                source='v3:'+os.path.abspath(validation_csv)
                sid=int(row['session_id'])
                with db:
                    # Re-runs replace this session atomically; do not touch raw observations.
                    db.execute('DELETE FROM estimated_trackmile_samples WHERE source_file=? AND session_id=?',(source,sid))
                    db.execute('DELETE FROM estimated_trackmile_sessions WHERE source_file=? AND session_id=?',(source,sid))
                    db.execute('''INSERT INTO estimated_trackmile_sessions
                      (source_file,session_id,callsign,runway,endpoint_time_utc,sample_count,
                       start_time_utc,observed_distance_nm,quality,runway_confidence,endpoint_type)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
                       (source,sid,row['callsign'],row['runway'],endpoint,len(samples),
                        samples[0][1],samples[0][2],'GOOD','HIGH','ESTIMATED_THRESHOLD_PROXIMITY'))
                    db.executemany('''INSERT INTO estimated_trackmile_samples
                      (source_file,session_id,observation_id,runway,endpoint_time_utc,endpoint_type,
                       timestamp_utc,remaining_to_threshold_nm,time_to_endpoint_s,segment_count)
                       VALUES (?,?,?,?,?,?,?,?,?,?)''',
                       [(source,sid,s[0],row['runway'],endpoint,'ESTIMATED_THRESHOLD_PROXIMITY',
                         s[1],s[2],s[3],s[4]) for s in samples])
                stats['accepted_sessions']+=1
                stats['inserted_samples']+=len(samples)
                if stats['sessions_seen']%50==0:
                    print('Evaluated {} sessions; accepted {}'.format(stats['sessions_seen'],stats['accepted_sessions']),flush=True)
        return dict(stats)
    finally:db.close()

def main():
    p=argparse.ArgumentParser(description='Build estimated runway-threshold track miles, not verified touchdown labels')
    p.add_argument('--db',default='lszh_trajectories.sqlite')
    p.add_argument('--validation',default='trajectory_validation_v3.csv')
    p.add_argument('--source-prefix',default='txt:')
    a=p.parse_args()
    print(run(a.db,a.validation,a.source_prefix))
if __name__=='__main__':main()
