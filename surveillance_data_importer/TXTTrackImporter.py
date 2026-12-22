#!/usr/bin/env python3
"""Two-pass Swiss CAT062 semicolon TXT importer, Python 3.6 compatible.
Conservative LSZH arrival-candidate classifier, not touchdown verification.
"""
import argparse
import csv
import datetime as dt
import json
import math
import os
import sqlite3
import tempfile
from collections import Counter

LAT, LON = 47.4581, 8.5555  # LSZH airport reference, not threshold

def distance_nm(lat, lon):
    a, b, c, d = map(math.radians, (lat, lon, LAT, LON))
    x = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 3440.065*2*math.asin(min(1, math.sqrt(x)))

def read_field(row, names, key):
    return row[names[key]].strip()

def process_line(row, names, offset):
    if read_field(row, names, 'Plot type HR').upper() != 'CAT062':
        return None
    lat = float(read_field(row,names,"WGS84 lat Float '[-]dd.dddddd' [deg]"))
    lon = float(read_field(row,names,"WGS84 lon Float '[-]ddd.ddddd' [deg]"))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError('coordinates')
    epoch = read_field(row,names,'Time since epoch Int [ms]')
    if epoch:
        stamp = dt.datetime(1970,1,1,tzinfo=dt.timezone.utc) + dt.timedelta(milliseconds=int(epoch))
    else:
        date = read_field(row,names,"Date HR '20121112'")
        clock = read_field(row,names,"Time HR 'hh:mm:ss.sss'")
        naive = dt.datetime.strptime(date+' '+clock,'%Y%m%d %H:%M:%S.%f')
        stamp = naive.replace(tzinfo=dt.timezone(dt.timedelta(hours=offset))).astimezone(dt.timezone.utc)
    callsign = read_field(row,names,'Callsign String').upper().replace(' ','')
    address = read_field(row,names,'ModeS Int [hex]').lower().zfill(6)
    if not address.strip('0') and not callsign:
        return None
    identity = 'M:'+address if address.strip('0') else 'C:'+callsign
    def optional(key):
        value = read_field(row,names,key)
        return float(value) if value else None
    return (identity,stamp.isoformat(timespec='milliseconds'),callsign,address,
            lat,lon,int(read_field(row,names,'Tracknumber Int') or 0),
            optional('ModeC Float [ft]'),optional('Speed Float [kt]'),
            optional('Heading true Float [deg]'),distance_nm(lat,lon))

def parse_timestamp(value):
    # Python 3.6 strptime requires a non-colon UTC offset.
    return dt.datetime.strptime(value[:-3] + value[-2:], '%Y-%m-%dT%H:%M:%S.%f%z')

def run(txt, database, offset=0, terminal_nm=8, terminal_alt_ft=5000,
        minimum_approach_nm=15, minimum_duration_s=300, max_gap_s=1200):
    stats = Counter()
    handle,tmp = tempfile.mkstemp(prefix='lszh_txt_',suffix='.sqlite')
    os.close(handle)
    stage = sqlite3.connect(tmp)
    stage.execute('CREATE TABLE points (line INTEGER PRIMARY KEY, ident TEXT, ts TEXT, cs TEXT, addr TEXT, lat REAL, lon REAL, track INTEGER, alt REAL, gs REAL, hdg REAL, dist REAL)')
    stage.execute('CREATE INDEX idx_ident_ts ON points(ident,ts)')
    try:
        print('[1/3] Reading TXT and staging observations...', flush=True)
        with open(txt,'r',encoding='utf-8-sig',newline='') as stream:
            reader=csv.reader(stream,delimiter=';')
            header=next(reader)
            names={h.strip():i for i,h in enumerate(header)}
            required=['Plot type HR',"Date HR '20121112'","Time HR 'hh:mm:ss.sss'",'Time since epoch Int [ms]',"WGS84 lat Float '[-]dd.dddddd' [deg]","WGS84 lon Float '[-]ddd.ddddd' [deg]",'Callsign String','ModeS Int [hex]','Tracknumber Int','ModeC Float [ft]','Speed Float [kt]','Heading true Float [deg]']
            for field in required:
                if field not in names: raise ValueError('Missing TXT field: '+field)
            for lineno,row in enumerate(reader,2):
                stats['rows']+=1
                try:
                    point=process_line(row,names,offset)
                except (ValueError,IndexError,OverflowError):
                    stats['invalid']+=1;continue
                if point is None:
                    stats['skipped']+=1;continue
                stage.execute('INSERT INTO points VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(lineno,)+point)
                if lineno%10000==0:stage.commit()
                if stats['rows']%100000==0:
                    print('  Read {:,} rows; invalid {:,}; skipped {:,}'.format(stats['rows'],stats['invalid'],stats['skipped']),flush=True)
        stage.commit()
        # Split reused identities into time-contiguous sessions. Evaluate the full
        # session before importing any upstream observations.
        print('[2/3] Classifying aircraft sessions...',flush=True)
        accepted=[]
        for (ident,) in stage.execute('SELECT DISTINCT ident FROM points'):
            records=stage.execute('SELECT line,ts,dist,alt FROM points WHERE ident=? ORDER BY ts,line',(ident,)).fetchall()
            sessions=[]; current=[]; prev=None
            for r in records:
                when=parse_timestamp(r[1])
                if prev and (when-prev).total_seconds()>max_gap_s:
                    sessions.append(current);current=[]
                current.append(r);prev=when
            if current:sessions.append(current)
            for session in sessions:
                start,end=session[0],session[-1]
                duration=(parse_timestamp(end[1])-parse_timestamp(start[1])).total_seconds()
                # End near LSZH and low, with substantial earlier approach.
                # This remains a CANDIDATE; not proof of landing.
                near = end[2]<=terminal_nm and end[3] is not None and end[3]<=terminal_alt_ft
                approached = max(r[2] for r in session)-end[2]>=minimum_approach_nm
                if near and approached and duration>=minimum_duration_s:
                    accepted.extend(r[0] for r in session)
                    stats['accepted_sessions']+=1
                else:stats['rejected_sessions']+=1
            total=stats['accepted_sessions']+stats['rejected_sessions']
            if total and total%500==0:
                print('  Sessions assessed: {:,}; accepted: {:,}'.format(total,stats['accepted_sessions']),flush=True)
        print('[3/3] Inserting {:,} candidate observations...'.format(len(accepted)),flush=True)
        db=sqlite3.connect(database)
        try:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='surveillance_observations'").fetchone():
                raise ValueError('Existing surveillance_observations table required')
            source='txt:'+os.path.abspath(txt)
            now=dt.datetime.now(dt.timezone.utc).isoformat(timespec='microseconds')
            sql='''INSERT OR IGNORE INTO surveillance_observations
                (timestamp_utc,received_at_utc,sac,sic,track_number,callsign,latitude,longitude,
                 groundspeed_kt,heading_deg,flight_level,aircraft_address,source_file,source_sequence,raw_json)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)'''
            for i in range(0,len(accepted),900):
                batch=accepted[i:i+900]
                placeholders=','.join('?' for _ in batch)
                rows=stage.execute('SELECT line,ts,cs,addr,lat,lon,track,alt,gs,hdg,dist FROM points WHERE line IN ('+placeholders+')',batch).fetchall()
                values=[]
                for line,ts,cs,addr,lat,lon,track,alt,gs,hdg,dist in rows:
                    values.append((ts,now,65535,65535,track,cs,lat,lon,gs,hdg,alt/100 if alt is not None else None,addr or None,source,line,json.dumps({'candidate':True,'distance_to_lszh_nm':dist})))
                before=db.total_changes
                with db:db.executemany(sql,values)
                stats['inserted']+=db.total_changes-before
                if i//900%100==0:
                    print('  Inserted {:,} / {:,}'.format(stats['inserted'],len(accepted)),flush=True)
        finally:db.close()
        stats['accepted_observations']=len(accepted)
        return dict(stats)
    finally:
        stage.close()
        os.remove(tmp)

def main():
    p=argparse.ArgumentParser(description='Import likely LSZH arrivals from whole-Switzerland semicolon CAT062 TXT')
    p.add_argument('--txt',required=True)
    p.add_argument('--db',default='lszh_trajectories.sqlite')
    p.add_argument('--timezone-offset-hours',type=float,default=0)
    p.add_argument('--terminal-nm',type=float,default=8)
    p.add_argument('--terminal-alt-ft',type=float,default=5000)
    a=p.parse_args()
    print(run(a.txt,a.db,a.timezone_offset_hours,a.terminal_nm,a.terminal_alt_ft))
if __name__=='__main__':main()
