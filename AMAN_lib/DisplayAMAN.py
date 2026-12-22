"""Terminal presentation for AMAN with CAT062 match diagnostics."""
class DisplayAMAN(object):
    def display_screen(self, basics, statuses, commands, sequences, strategies, separations,
                       dtg_values=None, cat_matches=None, track_values=None):
        dtg_values = dtg_values or {}
        cat_matches = cat_matches or {}
        track_values = track_values or {}
        print(basics)
        print('Name                 | Status')
        print('-' * 140)
        for e in statuses:
            print('{:<20} | {}'.format(e['name'], e['status']))
        print('-' * 140)
        print('Message Time | RequestId | Command | Attributes')
        for e in commands[-10:]:
            print('{} | {} | {} | {}'.format(e['Message Time'][11:19], e['RequestId'], e['Command'], e['Attributes']))
        print('-' * 140)
        columns = [('TTO',8),('RWY',3),('SEQ',3),('CALLSIGN',8),('IDENTIFIER',13),
                   ('FROZEN',17),('QUALITY',20),('DIST',5),('IAF',6),('TTO_IAF',8),
                   ('ETO_IAF',8),('DTG_PRED',24),('DTG_TRACK',24),('CAT062',11),('MATCH',18),
                   ('LAT',10),('LON',11),('GS_KT',6),('HDG',6),('AGE_S',6)]
        def fmt(values):
            return ' | '.join(('{:<%d}' % width).format(str(value)[:width])
                              for value, (_, width) in zip(values, columns))
        print(fmt([name for name, _ in columns]))
        print('-' * (sum(width for _, width in columns) + 3 * (len(columns)-1)))
        for e in sequences[-50:]:
            identifier = e['identifier']
            dtg = dtg_values.get(identifier, (None, 'NO_DATA'))
            dtg_text = '{:.1f} {}'.format(dtg[0], dtg[1]) if dtg[0] is not None else 'N/A {}'.format(dtg[1])
            track_dtg = track_values.get(identifier, (None, 'NO_DATA'))
            track_dtg_text = '{:.1f} {}'.format(track_dtg[0], track_dtg[1]) if track_dtg[0] is not None else 'N/A {}'.format(track_dtg[1])
            match = cat_matches.get(identifier, {'status':'CAT062_OFF','track_key':None,'track':None})
            key = match.get('track_key')
            t = match.get('track') or {}
            track_text = '{}/{}/{}'.format(*key) if key else '-'
            def number(field, digits):
                try: return ('{:.' + str(digits) + 'f}').format(float(t[field]))
                except (KeyError, ValueError, TypeError): return '-'
            age = '-'
            if t.get('event_time'):
                from datetime import datetime, timezone
                age = '{:.1f}'.format((datetime.now(timezone.utc) - t['event_time']).total_seconds())
            values = [e['order'][11:19], e['runway'], e['sequence_number'], e['callsign'], identifier,
                      e['frozen_status'], e['quality_stage'], e['distance'], e['iaf'],
                      e['tto_iaf'][11:19], e['eto_iaf'][11:19], dtg_text, track_dtg_text, track_text,
                      match['status'], number('lat',5), number('lon',5),
                      number('groundspeed_kt',1), number('heading_deg',1), age]
            print(fmt(values))
        print('-' * 140)
        print('AirportStrategyChanges')
        for e in strategies:
            print('{} | {} | {} | {} | {} | {}'.format(e['rwy_start_time'][11:19], e['rwy_end_time'][11:19],
                  e['farp_start_time'][11:19], e['farp_end_time'][11:19], e['strategyname'], e['strategyvalue']))
        print('-' * 140)
        print('Separation')
        for e in separations:
            print('{} | {} | {} | {} | {}'.format(e['rwy_start_time'][11:19], e['rwy_end_time'][11:19],
                  e['strategyname'], e['strategyvalue'], e['distance']))
