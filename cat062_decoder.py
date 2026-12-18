#!/usr/bin/env python3
"""Conservative ASTERIX CAT062 decoder for Linux Python 3.6.8.
Uses CAT062 UAP edition 1.21. Stops on unsupported items rather than
risk silently misaligning subsequent records. CAT065 is skipped by length.
"""
import argparse
import datetime
import math
import socket
import struct
import sys

# CAT062 edition 1.21 UAP: FSPEC FRNs are consecutive; FX bits are not FRNs.
UAP_ITEMS = ['010', None, '015', '070', '105', '100', '185', '210',
             '060', '245', '380', '040', '080', '290', '200', '295',
             '136', '130', '135', '220', '390', '270', '300', '110',
             '120', '510', '500', '340', None, None, None, None,
             None, 'RE', 'SP']

class DecodeError(Exception):
    pass

def need(data, pos, n, end):
    if pos + n > end:
        raise DecodeError('truncated item at byte {}'.format(pos))
    return data[pos:pos+n], pos+n

def fspec(data, pos, end):
    frns = []
    for group in range(8):
        b, pos = need(data, pos, 1, end)
        for i in range(7):
            if b[0] & (0x80 >> i):
                frns.append(group*7 + i + 1)
        if not b[0] & 1:
            return frns, pos
    raise DecodeError('FSPEC too long')

def extended(data, pos, end):
    start = pos
    while True:
        b, pos = need(data, pos, 1, end)
        if not b[0] & 1:
            return data[start:pos], pos

def signed(raw, bits):
    return raw - (1 << bits) if raw & (1 << (bits-1)) else raw

def callsign_icao(raw):
    value = int.from_bytes(raw, 'big')
    alphabet = ' ABCDEFGHIJKLMNOPQRSTUVWXYZ     0123456789'
    result = []
    for i in range(8):
        code = (value >> (42 - 6*i)) & 63
        if 1 <= code <= 26:
            result.append(chr(64 + code))
        elif 48 <= code <= 57:
            result.append(chr(code))
        else:
            result.append(' ')
    return ''.join(result).strip()

# I062/380 subfields in Edition 1.21 order (compound FSPEC).
# Fixed sizes in octets; variable-length fields handled explicitly.
SF380 = ['ADR','ID','MHG','IAS','TAS','SAL','FSS',
         'TIS','TID','COM','SAB','ACS','BVR','GVR',
         'RAN','TAR','TAN','GS','VUN','MET','EMC',
         'POS','GAL','PUN','BDSDATA','IAR','MAC','BPS']
SF380_SIZE = {'ADR':3,'ID':6,'MHG':2,'IAS':2,'TAS':2,'SAL':2,
              'FSS':2,'COM':2,'SAB':2,'ACS':7,'BVR':2,'GVR':2,
              'RAN':2,'TAR':2,'TAN':2,'GS':2,'VUN':1,'EMC':1,
              'POS':6,'GAL':2,'PUN':1,'IAR':2,'MAC':2,'BPS':2}

def decode_380(data, pos, end, out):
    present, pos = fspec(data, pos, end)
    out['i062_380_subfields'] = []
    for sf in present:
        if sf > len(SF380):
            raise DecodeError('I062/380 unknown subfield {}'.format(sf))
        name = SF380[sf-1]
        out['i062_380_subfields'].append(name)
        if name in SF380_SIZE:
            raw, pos = need(data, pos, SF380_SIZE[name], end)
            if name == 'ADR': out['aircraft_address'] = raw.hex().upper()
            elif name == 'ID': out['aircraft_derived_callsign'] = callsign_icao(raw)
            elif name == 'MHG': out['magnetic_heading_deg'] = round(int.from_bytes(raw,'big') * 360.0/65536,1)
            elif name == 'TAS': out['true_airspeed_kt'] = int.from_bytes(raw,'big') & 0x7fff
            elif name == 'POS':
                a = signed(int.from_bytes(raw[:3],'big'),24)
                b = signed(int.from_bytes(raw[3:],'big'),24)
                out['aircraft_derived_lat'] = a * 180.0/(2**23)
                out['aircraft_derived_lon'] = b * 180.0/(2**23)
            elif name == 'GS':
                out['aircraft_derived_gs_kt'] = round(signed(int.from_bytes(raw,'big'),16)*3600.0/(2**14),1)
        elif name == 'TIS':
            _,pos = extended(data,pos,end)
        elif name == 'TID':
            rep,pos = need(data,pos,1,end)
            if rep[0] > 100: raise DecodeError('I062/380/TID REP too large')
            _,pos = need(data,pos,rep[0]*15,end)
        elif name == 'BDSDATA':
            rep,pos = need(data,pos,1,end)
            if rep[0] > 100: raise DecodeError('I062/380/BDSDATA REP too large')
            _,pos = need(data,pos,rep[0]*8,end)
        elif name == 'MET':
            flags,pos = need(data,pos,1,end)
            n = (2 if flags[0]&0x80 else 0) + (2 if flags[0]&0x40 else 0) + (2 if flags[0]&0x20 else 0) + (1 if flags[0]&0x10 else 0)
            _,pos = need(data,pos,n,end)
        else:
            raise DecodeError('I062/380 unsupported subfield {}'.format(name))
    return pos

# I062/290 and I062/295 are compound presence maps, not fixed-size fields.
AGE290 = ['TRK','PSR','SSR','MDS','ADS','ES','VDL','UAT','LOP','MLT']
AGE295 = ['MFL','MD1','MD2','MDA','MD4','MD5','MHG','IAS','TAS',
          'SAL','FSS','TID','COM','SAB','ACS','BVR','GVR','RAN',
          'TAR','TAN','GSP','VUN','MET','EMC','POS','GAL','PUN',
          'MB','IAR','MAC','BPS']

def decode_age_compound(data, pos, end, item, out):
    names = AGE290 if item == '290' else AGE295
    present, pos = fspec(data, pos, end)
    ages = {}
    for sf in present:
        if sf > len(names):
            raise DecodeError('I062/{} unknown age subfield {}'.format(item, sf))
        name = names[sf-1]
        n = 2 if item == '290' and name == 'ADS' else 1
        raw, pos = need(data, pos, n, end)
        ages[name] = int.from_bytes(raw, 'big') / 4.0
    out['i062_{}_ages_s'.format(item)] = ages
    return pos

# CAT062 1.21 I062/390: flight-plan related data, compound FSPEC.
SF390 = ['TAG','CS','IFI','FCT','TAC','WTC','DEP','DST',
         'RDS','CFL','CTL','TOD','AST','STS','STD','STA','PEM','PEC']
SF390_SIZE = {'TAG':2,'CS':7,'IFI':4,'FCT':1,'TAC':4,'WTC':1,
              'DEP':4,'DST':4,'RDS':3,'CFL':2,'CTL':2,'AST':6,
              'STS':1,'STD':7,'STA':7,'PEM':2,'PEC':7}

def decode_390(data, pos, end, out):
    present, pos = fspec(data, pos, end)
    out['i062_390_subfields'] = []
    for sf in present:
        if sf > len(SF390):
            raise DecodeError('I062/390 unknown subfield {}'.format(sf))
        name = SF390[sf-1]
        out['i062_390_subfields'].append(name)
        if name == 'TOD':
            rep, pos = need(data, pos, 1, end)
            if rep[0] > 100:
                raise DecodeError('I062/390/TOD REP too large')
            _, pos = need(data, pos, rep[0]*4, end)
        else:
            raw, pos = need(data, pos, SF390_SIZE[name], end)
            if name == 'CS':
                out['flight_plan_callsign'] = raw.decode('ascii', 'replace').strip()
            elif name == 'DST':
                out['destination_airport'] = raw.decode('ascii', 'replace').strip()
            elif name == 'DEP':
                out['departure_airport'] = raw.decode('ascii', 'replace').strip()
            elif name == 'STA':
                out['star'] = raw.decode('ascii', 'replace').strip()
            elif name == 'RDS':
                out['runway_designation'] = raw.decode('ascii', 'replace').strip()
    return pos

# I062/340 Measured Information: six compound subfields, CAT062 Ed 1.21.
SF340 = ['SID','POS','HEIGHT','MDC','MDA','TYP']
SF340_SIZE = {'SID':2, 'POS':4, 'HEIGHT':2, 'MDC':2, 'MDA':2, 'TYP':1}

def decode_340(data, pos, end, out):
    present, pos = fspec(data, pos, end)
    measured = {}
    for sf in present:
        if sf > len(SF340):
            raise DecodeError('I062/340 unknown subfield {}'.format(sf))
        name = SF340[sf-1]
        raw, pos = need(data, pos, SF340_SIZE[name], end)
        if name == 'SID':
            measured['sensor_sac'] = raw[0]
            measured['sensor_sic'] = raw[1]
        elif name == 'POS':
            rho, theta = struct.unpack('>HH', raw)
            measured['range_nm'] = round(rho / 256.0, 3)
            measured['azimuth_deg'] = round(theta * 360.0 / 65536.0, 3)
        elif name == 'HEIGHT':
            measured['height_ft'] = struct.unpack('>h', raw)[0] * 25
        elif name == 'MDC':
            value = int.from_bytes(raw, 'big')
            measured['mode_c_fl'] = signed(value & 0x3fff, 14) / 4.0
            measured['mode_c_validated'] = not bool(value & 0x8000)
            measured['mode_c_garbled'] = bool(value & 0x4000)
        elif name == 'MDA':
            value = int.from_bytes(raw, 'big')
            measured['mode_3a_octal'] = '{:04o}'.format(value & 0x0fff)
            measured['mode_3a_validated'] = not bool(value & 0x8000)
            measured['mode_3a_garbled'] = bool(value & 0x4000)
        elif name == 'TYP':
            measured['report_type'] = (raw[0] >> 5) & 7
            measured['simulated'] = bool(raw[0] & 0x10)
            measured['test_target'] = bool(raw[0] & 0x04)
    out['i062_340_measured'] = measured
    return pos

def decode_record(data, pos, end):
    frns, pos = fspec(data, pos, end)
    out = {}
    fixed = {'010':2, '015':1, '070':3, '105':8, '100':6,
             '185':4, '210':2, '060':2, '245':7, '040':2,
             '136':2, '130':2, '135':2, '220':2, '300':1, '120':2}
    for frn in frns:
        if frn > len(UAP_ITEMS) or UAP_ITEMS[frn-1] is None:
            raise DecodeError('unsupported FRN {}'.format(frn))
        item = UAP_ITEMS[frn-1]
        if item in fixed:
            raw, pos = need(data, pos, fixed[item], end)
            if item == '010': out['sac'], out['sic'] = raw[0], raw[1]
            elif item == '070': out['time_utc_seconds'] = int.from_bytes(raw,'big') / 128.0
            elif item == '105':
                a,b = struct.unpack('>ii',raw)
                out['lat'],out['lon'] = a*180.0/(2**25),b*180.0/(2**25)
            elif item == '100': out['cartesian_raw'] = raw.hex()
            elif item == '185':
                vx,vy = struct.unpack('>hh',raw)
                out['groundspeed_kt'] = round(math.hypot(vx,vy)*0.25*1.94384449,1)
                out['heading_deg'] = round((math.degrees(math.atan2(vx,vy))+360)%360,1)
            elif item == '040': out['track'] = int.from_bytes(raw,'big')
            elif item == '245': out['callsign'] = callsign_icao(raw[1:])
        elif item == '340':
            pos = decode_340(data, pos, end, out)
        elif item == '390':
            pos = decode_390(data, pos, end, out)
        elif item in ('290', '295'):
            pos = decode_age_compound(data, pos, end, item, out)
        elif item == '380':
            pos = decode_380(data,pos,end,out)
        elif item == '080':
            raw,pos = extended(data,pos,end)
            out['track_status_octets'] = len(raw)
        elif item in ('RE','SP'):
            size,pos1 = need(data,pos,1,end)
            if size[0] < 1: raise DecodeError('invalid explicit length')
            _,pos = need(data,pos1,size[0]-1,end)
        else:
            raise DecodeError('item I062/{} not yet supported (FRN {})'.format(item,frn))
    return out,pos

def decode_datagram(payload, offset):
    if offset >= len(payload): raise DecodeError('offset beyond datagram')
    pos = offset
    tracks = []
    blocks = []
    while pos < len(payload):
        header,pos1 = need(payload,pos,3,len(payload))
        category = header[0]
        length = (header[1]<<8)|header[2]
        if length < 3 or pos+length > len(payload):
            raise DecodeError('bad block length {} at {}'.format(length,pos))
        end = pos+length
        blocks.append((category,length))
        if category == 62:
            cursor = pos1
            while cursor < end:
                track,cursor2 = decode_record(payload,cursor,end)
                if cursor2 <= cursor: raise DecodeError('decoder made no progress')
                tracks.append(track)
                cursor = cursor2
        pos = end
    return blocks,tracks

def main():
    p = argparse.ArgumentParser(description='CAT062 track decoder (conservative, UAP 1.21)')
    p.add_argument('--group',default='239.193.28.3')
    p.add_argument('--port',type=int,default=6935)
    p.add_argument('--interface',default='0.0.0.0')
    p.add_argument('--offset',type=int,default=4)
    p.add_argument('--count',type=int,default=0)
    args = p.parse_args()
    if not 1 <= args.port <= 65535 or args.offset < 0 or args.count < 0:
        p.error('invalid port, offset or count')
    sock = socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(('0.0.0.0',args.port))
        if args.group:
            membership = socket.inet_aton(args.group)+socket.inet_aton(args.interface)
            sock.setsockopt(socket.IPPROTO_IP,socket.IP_ADD_MEMBERSHIP,membership)
        sock.settimeout(5)
        print('Listening {}:{} offset={} CAT062 UAP=1.21'.format(args.group,args.port,args.offset),flush=True)
        count=0
        while not args.count or count < args.count:
            try:payload,addr=sock.recvfrom(65535)
            except socket.timeout:
                print('Waiting for UDP...',flush=True)
                continue
            count+=1
            try:
                blocks,tracks=decode_datagram(payload,args.offset)
                print('UDP #{} from {} blocks={} tracks={}'.format(count,addr[0],blocks,len(tracks)),flush=True)
                for t in tracks:
                    print('  track={} callsign={} lat={} lon={} gs_kt={} hdg={} tod_s={} sac/sic={}/{}'.format(
                        t.get('track','?'),t.get('callsign',t.get('flight_plan_callsign',t.get('aircraft_derived_callsign','?'))),t.get('lat','?'),t.get('lon','?'),
                        t.get('groundspeed_kt','?'),t.get('heading_deg','?'),
                        t.get('time_utc_seconds','?'),t.get('sac','?'),t.get('sic','?')),flush=True)
            except DecodeError as exc:
                print('UDP #{} DECODE_UNSUPPORTED: {} ({} bytes)'.format(count,exc,len(payload)),flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()

if __name__=='__main__':
    main()
