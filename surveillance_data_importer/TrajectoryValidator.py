#!/usr/bin/env python3
"""Read-only LSZH trajectory candidate validation. Python 3.6.8 compatible.
Outputs CSV; never treats a track endpoint as a verified touchdown.
"""
import argparse
import csv
import datetime as dt
import math
import sqlite3
from collections import Counter

AIRPORT=(47.4581,8.5555)  # approximate ARP; NOT runway threshold
RUNWAY_HEADINGS={'14':140.0,'16':160.0,'28':280.0,'34':340.0}

def distance_nm(a,b):
    p,q=map(math.radians,a);r,s=map(math.radians,b)
    x=math.sin((r-p)/2)**2+math.cos(p)*math.cos(r)*math.sin((s-q)/2)**2
    return 6880.13*math.asin(min(1.0,math.sqrt(max(0,x))))

def parse_time(s):
    s=s.replace('Z','+00:00')
    if s[-6:-5] in ('+','-') and s[-3:-2]==':':s=s[:-3]+s[-2:]
    return dt.datetime.strptime(s,'%Y-%m-%dT%H:%M:%S.%f%z')

def angle_diff(a,b):
    return abs((a-b+180)%360-180)

def validate(points, gap_limit=15.0, jump_speed=650.0):
    """Points: (timestamp,lat,lon,flight_level,gs,heading,callsign,track_number)."""
    if not points:return None
    first,last=points[0],points[-1]
    elapsed=(parse_time(last[0])-parse_time(first[0])).total_seconds()
    final_nm=distance_nm((last[1],last[2]),AIRPORT)
    final_alt=last[3]*100 if last[3] is not None else None
    start_nm=distance_nm((first[1],first[2]),AIRPORT)
    farthest=max(distance_nm((p[1],p[2]),AIRPORT) for p in points)
    gaps=0;jumps=0;maxgap=0.0;distance=0.0;duplicates=0
    for a,b in zip(points,points[1:]):
        seconds=(parse_time(b[0])-parse_time(a[0])).total_seconds()
        if seconds<=0:duplicates+=1;continue
        step=distance_nm((a[1],a[2]),(b[1],b[2]))
        maxgap=max(maxgap,seconds)
        if seconds>gap_limit:gaps+=1
        if step*3600/seconds>jump_speed:jumps+=1
        if seconds<=gap_limit and step*3600/seconds<=jump_speed:distance+=step
    # Last 2 NM to 10 NM, where possible, better represents approach than
    # final single heading. A runway heading is only a hint, not assignment.
    near=[p[5] for p in points if p[5] is not None and distance_nm((p[1],p[2]),AIRPORT)<=10]
    heading=near[-1] if near else last[5]
    runway='';difference=None
    if heading is not None:
        runway=min(RUNWAY_HEADINGS,key=lambda r:angle_diff(heading,RUNWAY_HEADINGS[r]))
        difference=angle_diff(heading,RUNWAY_HEADINGS[runway])
        if difference>25:runway=''
    reasons=[]
    if elapsed<600:reasons.append('SHORT_DURATION')
    if len(points)<30:reasons.append('FEW_SAMPLES')
    if farthest-final_nm<15:reasons.append('INSUFFICIENT_APPROACH')
    if final_nm>3:reasons.append('END_FAR_FROM_AIRPORT')
    if final_alt is None or final_alt>3500:reasons.append('END_ALTITUDE_HIGH_OR_MISSING')
    if not runway:reasons.append('NO_RUNWAY_HEADING_HINT')
    if jumps:reasons.append('IMPLAUSIBLE_JUMPS')
    if gaps:reasons.append('SURVEILLANCE_GAPS')
    if duplicates:reasons.append('DUPLICATE_TIMESTAMPS')
    # All records are candidates: even clean endpoints require independent
    # landing confirmation before generating remaining-to-touchdown labels.
    status='PLAUSIBLE' if not reasons else ('REVIEW' if len(reasons)<=2 else 'REJECT')
    return {'status':status,'reasons':';'.join(reasons),'runway_hint':runway,
            'heading_difference_deg':difference,'samples':len(points),
            'callsign':last[6] or first[6] or '',
            'start_utc':first[0],'end_utc':last[0],
            'duration_s':round(elapsed,1),'start_nm':round(start_nm,2),
            'end_nm':round(final_nm,2),'end_altitude_ft':final_alt,
            'max_gap_s':round(maxgap,1),'gaps':gaps,'jumps':jumps,
            'duplicates':duplicates,'observed_distance_nm':round(distance,2)}

def run(database,output,source_prefix='txt:',split_gap=1200.0):
    conn=sqlite3.connect('file:{}?mode=ro'.format(database.replace('\\','/')),uri=True)
    conn.row_factory=sqlite3.Row
    stats=Counter()
    columns=['session_id','identity','callsign','status','reasons','runway_hint',
             'heading_difference_deg','samples','start_utc','end_utc','duration_s',
             'start_nm','end_nm','end_altitude_ft','max_gap_s','gaps','jumps',
             'duplicates','observed_distance_nm']
    try:
        query='''SELECT timestamp_utc,latitude,longitude,flight_level,groundspeed_kt,
              heading_deg,callsign,track_number,aircraft_address,observation_id
              FROM surveillance_observations WHERE source_file LIKE ?
              ORDER BY COALESCE(NULLIF(aircraft_address,''),callsign),timestamp_utc,observation_id'''
        with open(output,'w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
            current=[];key=None;previous=None;session_id=0
            def emit():
                nonlocal session_id
                if not current:return
                session_id+=1
                result=validate(current)
                result['session_id']=session_id;result['identity']=key
                writer.writerow(result)
                stats[result['status']]+=1
                if session_id%100==0:print('Validated {} sessions'.format(session_id),flush=True)
            for row in conn.execute(query,(source_prefix+'%',)):
                ident=row['aircraft_address'] or row['callsign'] or 'UNKNOWN'
                timestamp=row['timestamp_utc']
                when=parse_time(timestamp)
                if current and (ident!=key or (when-previous).total_seconds()>split_gap):
                    emit();current=[]
                if not current:key=ident
                current.append(tuple(row[k] for k in ('timestamp_utc','latitude','longitude',
                    'flight_level','groundspeed_kt','heading_deg','callsign','track_number')))
                previous=when
            emit()
    finally:conn.close()
    return dict(stats)

def main():
    p=argparse.ArgumentParser(description='Read-only LSZH candidate trajectory validation')
    p.add_argument('--db',default='lszh_trajectories.sqlite')
    p.add_argument('--out',default='trajectory_validation.csv')
    p.add_argument('--source-prefix',default='txt:')
    a=p.parse_args()
    print(run(a.db,a.out,a.source_prefix))
    print('Report:',a.out)
if __name__=='__main__':main()
