#!/usr/bin/env python3
"""LSZH trajectory validation v2, read-only, Python 3.6.8.
Runway thresholds must be supplied from verified survey data for geometry mode.
"""
import argparse
import csv
import math
import sqlite3
from collections import Counter
from TrajectoryValidator import distance_nm, parse_time, angle_diff, AIRPORT, RUNWAY_HEADINGS

def bearing(a,b):
    p1,l1=map(math.radians,a);p2,l2=map(math.radians,b)
    y=math.sin(l2-l1)*math.cos(p2)
    x=math.cos(p1)*math.sin(p2)-math.sin(p1)*math.cos(p2)*math.cos(l2-l1)
    return (math.degrees(math.atan2(y,x))+360)%360

def load_runways(path):
    if not path:return {}
    result={}
    with open(path,newline='',encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            name=row['runway'].strip()
            if name not in ('10','14','16','28','32','34'):raise ValueError('Unsupported runway '+name)
            lat=float(row['threshold_lat']);lon=float(row['threshold_lon'])
            heading=float(row['inbound_course_deg'])%360
            if not (-90<=lat<=90 and -180<=lon<=180):raise ValueError('Invalid threshold')
            result[name]=(lat,lon,heading)
    return result

def evaluate(points,runways=None,gap_limit=15,max_speed=650):
    if not points:return None
    runways=runways or {}
    first,last=points[0],points[-1]
    max_gap=0;gaps=0;jumps=0;duplicate=0;flown=0
    for a,b in zip(points,points[1:]):
        sec=(parse_time(b[0])-parse_time(a[0])).total_seconds()
        if sec<=0:duplicate+=1;continue
        d=distance_nm((a[1],a[2]),(b[1],b[2]))
        max_gap=max(max_gap,sec)
        if sec>gap_limit:gaps+=1
        if d*3600/sec>max_speed:jumps+=1
        if sec<=gap_limit and d*3600/sec<=max_speed:flown+=d
    duration=(parse_time(last[0])-parse_time(first[0])).total_seconds()
    quality_reasons=[]
    if len(points)<30:quality_reasons.append('FEW_SAMPLES')
    if duration<600:quality_reasons.append('SHORT_DURATION')
    if gaps:quality_reasons.append('SURVEILLANCE_GAPS')
    if jumps:quality_reasons.append('IMPLAUSIBLE_JUMPS')
    if duplicate:quality_reasons.append('DUPLICATE_TIMESTAMPS')
    quality='INVALID' if jumps or duplicate else ('DEGRADED' if quality_reasons else 'GOOD')
    endpoint=(last[1],last[2]);end_nm=distance_nm(endpoint,AIRPORT)
    end_alt=last[3]*100 if last[3] is not None else None
    # Multi-point motion course over final 3-10 NM from ARP, using a time-ordered
    # track segment. Does not assume instantaneous heading equals runway heading.
    near=[p for p in points if distance_nm((p[1],p[2]),AIRPORT)<=10]
    recent=near[-min(12,len(near)):]
    motion=None
    if len(recent)>=3 and distance_nm((recent[0][1],recent[0][2]),(recent[-1][1],recent[-1][2]))>=0.2:
        motion=bearing((recent[0][1],recent[0][2]),(recent[-1][1],recent[-1][2]))
    elif last[5] is not None:motion=last[5]
    candidates=[]
    if runways and motion is not None:
        for name,(lat,lon,course) in runways.items():
            threshold=(lat,lon)
            # Geometry: near threshold, moving toward threshold, inbound course.
            endpoint_dist=distance_nm(endpoint,threshold)
            heading_error=angle_diff(motion,course)
            approach_bearing=bearing((recent[0][1],recent[0][2]),threshold) if recent else None
            towards_error=angle_diff(motion,approach_bearing) if approach_bearing is not None else 180
            if endpoint_dist<=5 and heading_error<=20 and towards_error<=35:
                candidates.append((heading_error+towards_error/2+endpoint_dist,name,heading_error,endpoint_dist))
    runway='';heading_error=None;threshold_nm=None
    if candidates:
        candidates.sort()
        _,runway,heading_error,threshold_nm=candidates[0]
    reasons=[]
    if end_nm>3:reasons.append('END_FAR_FROM_AIRPORT')
    if end_alt is None or end_alt>3500:reasons.append('END_ALTITUDE_HIGH_OR_MISSING')
    if not runways:reasons.append('RUNWAY_GEOMETRY_NOT_CONFIGURED')
    elif not runway:reasons.append('NO_GEOMETRIC_RUNWAY_MATCH')
    if len(recent)<3:reasons.append('INSUFFICIENT_FINAL_POINTS')
    if runway and end_nm<=3 and end_alt is not None and end_alt<=3500 and len(recent)>=3:
        landing='RUNWAY_IDENTIFIED'
    elif end_nm<=8 and end_alt is not None and end_alt<=5000:
        landing='RUNWAY_UNCERTAIN'
    else:landing='LANDING_UNCONFIRMED'
    # A runway match is NOT a verified touchdown.
    return dict(callsign=last[6] or first[6] or '',start_utc=first[0],end_utc=last[0],
        samples=len(points),duration_s=round(duration,1),quality=quality,
        quality_reasons=';'.join(quality_reasons),landing_class=landing,
        landing_reasons=';'.join(reasons),runway_hint=runway,
        motion_course_deg=round(motion,2) if motion is not None else None,
        heading_error_deg=round(heading_error,2) if heading_error is not None else None,
        threshold_distance_nm=round(threshold_nm,2) if threshold_nm is not None else None,
        end_airport_distance_nm=round(end_nm,2),end_altitude_ft=end_alt,
        max_gap_s=round(max_gap,2),gaps=gaps,jumps=jumps,duplicates=duplicate,
        observed_distance_nm=round(flown,2),touchdown_verified=False)

def run(db_path,out_path,runway_path=None,source_prefix='txt:',split_gap=1200):
    runways=load_runways(runway_path)
    db=sqlite3.connect('file:{}?mode=ro'.format(db_path.replace('\\','/')),uri=True)
    db.row_factory=sqlite3.Row
    stats=Counter();session=0
    cols=['session_id','identity','callsign','start_utc','end_utc','samples','duration_s',
          'quality','quality_reasons','landing_class','landing_reasons','runway_hint',
          'motion_course_deg','heading_error_deg','threshold_distance_nm',
          'end_airport_distance_nm','end_altitude_ft','max_gap_s','gaps','jumps',
          'duplicates','observed_distance_nm','touchdown_verified']
    query='''SELECT timestamp_utc,latitude,longitude,flight_level,groundspeed_kt,
      heading_deg,callsign,track_number,aircraft_address,observation_id
      FROM surveillance_observations WHERE source_file LIKE ?
      ORDER BY COALESCE(NULLIF(aircraft_address,''),callsign),timestamp_utc,observation_id'''
    try:
        with open(out_path,'w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=cols);writer.writeheader()
            current=[];ident=None;previous=None
            def emit():
                nonlocal session
                if not current:return
                session+=1
                item=evaluate(current,runways)
                item.update(session_id=session,identity=ident)
                writer.writerow(item)
                stats['quality_'+item['quality']]+=1
                stats['landing_'+item['landing_class']]+=1
                if session%100==0:print('Validated {} sessions'.format(session),flush=True)
            for row in db.execute(query,(source_prefix+'%',)):
                identity=row['aircraft_address'] or row['callsign'] or 'UNKNOWN'
                when=parse_time(row['timestamp_utc'])
                if current and (identity!=ident or (when-previous).total_seconds()>split_gap):
                    emit();current=[]
                if not current:ident=identity
                current.append(tuple(row[k] for k in ('timestamp_utc','latitude','longitude',
                    'flight_level','groundspeed_kt','heading_deg','callsign','track_number')))
                previous=when
            emit()
    finally:db.close()
    stats['sessions']=session
    return dict(stats)

def main():
    p=argparse.ArgumentParser(description='LSZH v2 read-only trajectory quality and runway classification')
    p.add_argument('--db',default='lszh_trajectories.sqlite')
    p.add_argument('--out',default='trajectory_validation_v2.csv')
    p.add_argument('--runways',help='Verified runway CSV: runway,threshold_lat,threshold_lon,inbound_course_deg')
    p.add_argument('--source-prefix',default='txt:')
    a=p.parse_args()
    print(run(a.db,a.out,a.runways,a.source_prefix))
    print('Report:',a.out)
if __name__=='__main__':main()
