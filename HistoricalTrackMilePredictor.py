#!/usr/bin/env python3
"""Experimental LSZH historical track-mile kNN with flight-level holdout.
Python 3.6.8, standard library. Labels are ESTIMATED threshold-proximity miles.
"""
import argparse
import csv
import hashlib
import math
import random
import sqlite3
import statistics
from collections import defaultdict,Counter

R_EARTH_NM=3440.065

def distance_nm(a,b,c,d):
    p,q,r,s=map(math.radians,(a,b,c,d))
    h=math.sin((r-p)/2)**2+math.cos(p)*math.cos(r)*math.sin((s-q)/2)**2
    return 2*R_EARTH_NM*math.asin(min(1,math.sqrt(max(0,h))))

def angular(a,b):return abs((a-b+180)%360-180)

def percentile(xs,p):
    s=sorted(xs);pos=(len(s)-1)*p;lo=int(pos);hi=min(lo+1,len(s)-1)
    return s[lo]+(s[hi]-s[lo])*(pos-lo)

def split_session(key,seed=20261221,train_ratio=.8):
    value='{}:{}:{}'.format(seed,key[0],key[1]).encode('utf-8')
    return 'train' if int(hashlib.sha256(value).hexdigest()[:12],16)/float(16**12)<train_ratio else 'test'

def load(db_path):
    db=sqlite3.connect('file:{}?mode=ro'.format(db_path.replace('\\','/')),uri=True)
    try:
        query='''SELECT m.source_file,m.session_id,m.runway,m.remaining_to_threshold_nm,
                 o.latitude,o.longitude,o.heading_deg,o.groundspeed_kt,o.timestamp_utc,
                 m.observation_id
                 FROM estimated_trackmile_samples m
                 JOIN surveillance_observations o ON o.observation_id=m.observation_id
                 WHERE m.endpoint_type='ESTIMATED_THRESHOLD_PROXIMITY'
                 ORDER BY m.source_file,m.session_id,m.timestamp_utc,m.observation_id'''
        rows=[]
        for r in db.execute(query):
            if r[4] is None or r[5] is None or r[6] is None or r[7] is None:continue
            rows.append((r[0],r[1],r[2],float(r[3]),float(r[4]),float(r[5]),float(r[6]),float(r[7]),r[8],r[9]))
        return rows
    finally:db.close()

class Predictor(object):
    def __init__(self,rows,cell_deg=.1):
        self.cell=cell_deg;self.grid=defaultdict(list)
        for r in rows:
            key=(r[2],int(math.floor(r[4]/self.cell)),int(math.floor(r[5]/self.cell)))
            self.grid[key].append(r)
    def predict(self,runway,lat,lon,heading,speed,radius_nm=10,max_heading=45,
                max_speed=100,k=10,exclude_session=None):
        if heading is None or speed is None:return None
        # 10 NM search radius needs longitude expansion at Swiss latitude.
        latcells=int(math.ceil((radius_nm/60)/self.cell))+1
        loncells=int(math.ceil((radius_nm/(60*max(.1,math.cos(math.radians(lat)))))/self.cell))+1
        y=int(math.floor(lat/self.cell));x=int(math.floor(lon/self.cell))
        best={}
        for dy in range(-latcells,latcells+1):
            for dx in range(-loncells,loncells+1):
                for r in self.grid.get((runway,y+dy,x+dx),()):
                    sid=(r[0],r[1])
                    if sid==exclude_session:continue
                    dist=distance_nm(lat,lon,r[4],r[5])
                    if dist>radius_nm:continue
                    hdg=angular(heading,r[6]);spd=abs(speed-r[7])
                    if hdg>max_heading or spd>max_speed:continue
                    score=(dist/radius_nm)**2+(hdg/max_heading)**2+(spd/max_speed)**2
                    old=best.get(sid)
                    if old is None or score<old[0]:best[sid]=(score,r[3])
        nearest=sorted(best.values())[:k]
        if not nearest:return None
        vals=[x[1] for x in nearest]
        return {'estimate_nm':statistics.median(vals),'p10_nm':percentile(vals,.1),
                'p90_nm':percentile(vals,.9),'neighbors':len(vals)}

def evaluate(db_path,out_csv='holdout_predictions.csv',sample_stride=20,seed=20261221):
    rows=load(db_path)
    groups=defaultdict(list)
    for r in rows:groups[(r[0],r[1])].append(r)
    train=[];test=[];flight_counts=Counter()
    for sid,items in groups.items():
        side=split_session(sid,seed)
        flight_counts[side]+=1
        (train if side=='train' else test).extend(items)
    predictor=Predictor(train)
    results=[];coverage=Counter();by_runway=defaultdict(list)
    # Downsample evaluation observations, not the training database.
    test_groups=defaultdict(list)
    for r in test:test_groups[(r[0],r[1])].append(r)
    for sid,items in test_groups.items():
        for r in items[::sample_stride]:
            coverage['attempted']+=1
            pred=predictor.predict(r[2],r[4],r[5],r[6],r[7],exclude_session=sid)
            if pred is None:continue
            coverage['predicted']+=1
            error=pred['estimate_nm']-r[3]
            by_runway[r[2]].append(abs(error))
            results.append({'session_id':r[1],'runway':r[2],'timestamp_utc':r[8],
                'actual_estimated_threshold_nm':round(r[3],3),
                'predicted_nm':round(pred['estimate_nm'],3),
                'error_nm':round(error,3),'p10_nm':round(pred['p10_nm'],3),
                'p90_nm':round(pred['p90_nm'],3),'neighbors':pred['neighbors']})
    fields=['session_id','runway','timestamp_utc','actual_estimated_threshold_nm',
            'predicted_nm','error_nm','p10_nm','p90_nm','neighbors']
    with open(out_csv,'w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(results)
    errors=[abs(float(r['error_nm'])) for r in results]
    def metrics(values):
        if not values:return {'n':0}
        return {'n':len(values),'mae_nm':round(statistics.mean(values),2),
                'median_abs_nm':round(statistics.median(values),2),
                'p90_abs_nm':round(percentile(values,.9),2)}
    return {'train_sessions':flight_counts['train'],'test_sessions':flight_counts['test'],
            'train_samples':len(train),'test_samples':len(test),
            'attempted':coverage['attempted'],'predicted':coverage['predicted'],
            'coverage_pct':round(100*coverage['predicted']/max(1,coverage['attempted']),1),
            'overall':metrics(errors),
            'by_runway':{k:metrics(v) for k,v in sorted(by_runway.items())},
            'report':out_csv}

def main():
    p=argparse.ArgumentParser(description='Flight-level holdout evaluation for estimated LSZH track miles')
    p.add_argument('--db',default='lszh_trajectories.sqlite')
    p.add_argument('--out',default='holdout_predictions.csv')
    p.add_argument('--stride',type=int,default=20)
    a=p.parse_args()
    if a.stride<1:p.error('--stride must be >=1')
    print(evaluate(a.db,a.out,a.stride))
if __name__=='__main__':main()
