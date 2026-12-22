#!/usr/bin/env python3
"""LSZH runway-corridor classifier, Python 3.6.8, read-only SQLite.
Runway crossing is estimated, never a verified touchdown.
"""
import argparse
import csv
import math
import sqlite3
from collections import Counter
from TrajectoryValidator import parse_time, distance_nm, angle_diff
from TrajectoryValidatorV2 import evaluate as quality_evaluate, load_runways, bearing


def corridor(lat,lon,threshold_lat,threshold_lon,course):
    # Local tangent-plane NM; inbound unit vector points toward runway.
    east=(threshold_lon-lon)*60*math.cos(math.radians((lat+threshold_lat)/2))
    north=(threshold_lat-lat)*60
    rad=math.radians(course)
    along=east*math.sin(rad)+north*math.cos(rad)
    lateral=east*math.cos(rad)-north*math.sin(rad)
    return along,lateral


def runway_score(points,name,geometry,min_points=5,min_seconds=15):
    lat,lon,course=geometry
    candidates=[]
    for i,p in enumerate(points):
        along,lateral=corridor(p[1],p[2],lat,lon,course)
        if not (2<=along<=15 and abs(lateral)<=1):continue
        # Use actual movement between samples rather than last reported heading.
        if i==0:continue
        prev=points[i-1]
        sec=(parse_time(p[0])-parse_time(prev[0])).total_seconds()
        if not (0<sec<=15):continue
        step=distance_nm((prev[1],prev[2]),(p[1],p[2]))
        if step<0.025 or step*3600/sec>650:continue
        direction=bearing((prev[1],prev[2]),(p[1],p[2]))
        heading_error=angle_diff(direction,course)
        if heading_error>20:continue
        candidates.append((i,p[0],along,abs(lateral),heading_error))
    # Longest consecutive qualifying run. Prevent unrelated isolated hits.
    runs=[];run=[]
    for hit in candidates:
        if run and hit[0]!=run[-1][0]+1:
            runs.append(run);run=[]
        run.append(hit)
    if run:runs.append(run)
    qualifying=[]
    for r in runs:
        duration=(parse_time(r[-1][1])-parse_time(r[0][1])).total_seconds()
        if len(r)>=min_points and duration>=min_seconds:
            qualifying.append((r,duration))
    best=max(qualifying,key=lambda x:(len(x[0]),x[1]),default=None)
    if not best:
        return {'runway':name,'aligned_points':len(candidates),'aligned_duration_s':0,
                'mean_lateral_nm':None,'mean_heading_error_deg':None,'score':0,
                'alignment_start_utc':'','alignment_end_utc':''}
    r,duration=best
    lateral=sum(x[3] for x in r)/len(r)
    heading=sum(x[4] for x in r)/len(r)
    # Diagnostic score only, not a calibrated probability.
    score=(min(1,len(r)/12)*.45+min(1,duration/45)*.25+
           max(0,1-lateral)*.2+max(0,1-heading/20)*.1)
    return {'runway':name,'aligned_points':len(r),'aligned_duration_s':round(duration,1),
            'mean_lateral_nm':round(lateral,3),'mean_heading_error_deg':round(heading,1),
            'score':round(score,3),'alignment_start_utc':r[0][1],
            'alignment_end_utc':r[-1][1]}


def classify(points,runways):
    result=quality_evaluate(points,runways={})
    scores=[runway_score(points,name,geometry) for name,geometry in runways.items()]
    scores.sort(key=lambda x:x['score'],reverse=True)
    winner=scores[0] if scores else None
    second=scores[1] if len(scores)>1 else None
    result.update(runway='',alignment_score=0,aligned_points=0,aligned_duration_s=0,
                  mean_lateral_nm=None,mean_heading_error_deg=None,
                  alignment_start_utc='',alignment_end_utc='',
                  threshold_crossing_utc='',threshold_min_distance_nm=None,
                  runway_confidence='NONE',runway_reason='NO_SUSTAINED_CORRIDOR_ALIGNMENT',
                  runner_up_runway='',runner_up_score=0,touchdown_verified=False)
    if winner and winner['score']>0:
        margin=winner['score']-(second['score'] if second else 0)
        result.update(runway=winner['runway'],alignment_score=winner['score'],
                      aligned_points=winner['aligned_points'],
                      aligned_duration_s=winner['aligned_duration_s'],
                      mean_lateral_nm=winner['mean_lateral_nm'],
                      mean_heading_error_deg=winner['mean_heading_error_deg'],
                      alignment_start_utc=winner['alignment_start_utc'],
                      alignment_end_utc=winner['alignment_end_utc'],
                      runner_up_runway=second['runway'] if second else '',
                      runner_up_score=second['score'] if second else 0)
        result['runway_confidence']='HIGH' if winner['score']>=.75 and margin>=.2 else 'MEDIUM' if winner['score']>=.55 and margin>=.1 else 'LOW'
        result['runway_reason']='CORRIDOR_ALIGNMENT' if margin>=.1 else 'AMBIGUOUS_RUNWAYS'
        lat,lon,course=runways[winner['runway']]
        near=[(distance_nm((p[1],p[2]),(lat,lon)),p[0]) for p in points
              if parse_time(p[0])>=parse_time(winner['alignment_end_utc'])]
        if near:
            nearest=min(near)
            result['threshold_min_distance_nm']=round(nearest[0],3)
            if nearest[0]<=.5:
                result['threshold_crossing_utc']=nearest[1]
    return result


def run(db_path,out_path,runway_path,source_prefix='txt:',split_gap=1200):
    runways=load_runways(runway_path)
    if not runways:raise ValueError('Runway CSV must contain threshold geometry')
    conn=sqlite3.connect('file:{}?mode=ro'.format(db_path.replace('\\','/')),uri=True)
    conn.row_factory=sqlite3.Row
    stats=Counter()
    cols=['session_id','identity','callsign','quality','quality_reasons','runway',
          'runway_confidence','runway_reason','alignment_score','aligned_points',
          'aligned_duration_s','mean_lateral_nm','mean_heading_error_deg',
          'alignment_start_utc','alignment_end_utc','threshold_crossing_utc',
          'threshold_min_distance_nm','runner_up_runway','runner_up_score',
          'samples','start_utc','end_utc','duration_s','end_airport_distance_nm',
          'end_altitude_ft','max_gap_s','gaps','jumps','duplicates',
          'observed_distance_nm','touchdown_verified']
    query='''SELECT timestamp_utc,latitude,longitude,flight_level,groundspeed_kt,
        heading_deg,callsign,track_number,aircraft_address,observation_id
        FROM surveillance_observations WHERE source_file LIKE ?
        ORDER BY COALESCE(NULLIF(aircraft_address,''),callsign),timestamp_utc,observation_id'''
    try:
        with open(out_path,'w',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=cols);writer.writeheader()
            current=[];identity=None;previous=None;session=0
            def emit():
                nonlocal session
                if not current:return
                session+=1
                r=classify(current,runways)
                r={k:r.get(k) for k in cols}
                r.update(session_id=session,identity=identity)
                writer.writerow(r)
                stats['quality_'+r['quality']]+=1
                stats['runway_'+(r['runway'] or 'UNIDENTIFIED')]+=1
                stats['confidence_'+r['runway_confidence']]+=1
                if session%100==0:print('Validated {} sessions'.format(session),flush=True)
            for row in conn.execute(query,(source_prefix+'%',)):
                ident=row['aircraft_address'] or row['callsign'] or 'UNKNOWN'
                when=parse_time(row['timestamp_utc'])
                if current and (ident!=identity or (when-previous).total_seconds()>split_gap):
                    emit();current=[]
                if not current:identity=ident
                current.append(tuple(row[k] for k in ('timestamp_utc','latitude','longitude',
                    'flight_level','groundspeed_kt','heading_deg','callsign','track_number')))
                previous=when
            emit()
    finally:conn.close()
    stats['sessions']=session
    return dict(stats)

def main():
    p=argparse.ArgumentParser(description='LSZH v3 runway corridor classification (read-only)')
    p.add_argument('--db',default='lszh_trajectories.sqlite')
    p.add_argument('--runways',default='lszh_runways.csv')
    p.add_argument('--out',default='trajectory_validation_v3.csv')
    p.add_argument('--source-prefix',default='txt:')
    a=p.parse_args()
    print(run(a.db,a.out,a.runways,a.source_prefix))
    print('Report:',a.out)
if __name__=='__main__':main()
