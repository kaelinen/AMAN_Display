"""AMAN Display with diagnostic CAT062 callsign correlation; Python 3.6.8."""
import argparse
import os
import socket
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
import AMAN_lib
from AMAN_lib.ConfigPaths import load_paths, validate_paths
from AMAN_lib.DistanceToGo import DistanceToGo
from TrackMiles import TrackMiles
from HistoricalLiveTrackMiles import HistoricalLiveTrackMiles
from LiveCAT062 import LiveCAT062
from collections import Counter

SERVER = 'localhost'
PORT = 25796
initial_download = ''

class Download(AMAN_lib.BifConnection):
    def HandleConnection(self, root, raw_msg):
        if root[0][0].tag.split('}')[-1] == 'download':
            globals()['initial_download'] = raw_msg
            self.Disconnect()
            return False
        print('Keep going => ' + root[0][0].tag.split('}')[-1])
        return True

def render_screen(basics, systemstatus, commands, sequence, strategy, display, dtg, cat, reference_mode="live", diagnostics=False, track_miles=None):
    entries = sequence.get_updated_sequence()
    now = datetime.now(timezone.utc)
    references = {}
    for e in entries:
        identifier = e['identifier']
        state = dtg.flights.get(identifier)
        references[identifier] = (state[0] if reference_mode == 'message' and state else now)
    dtg_values = {e['identifier']: dtg.estimate(e['identifier'], references[e['identifier']]) for e in entries}
    matches = cat.matches(entries) if cat else {}
    track_values = {e['identifier']: track_miles.estimate(e, matches.get(e['identifier']))
                    for e in entries} if track_miles else {}
    os.system('clear')
    display.display_screen(basics, systemstatus.get_systemstatus(),
                           commands.get_commandentries(), entries,
                           strategy.get_strategy(), strategy.get_separation(),
                           dtg_values, matches, track_values)
    if diagnostics:
        print('DTG reference={} (live=system UTC; message=last stored Osyris message UTC)'.format(reference_mode))
        print('{:<10} {:<20} {:<20} {:<20} {:<20} {:>4} {:>9} {:>8}  {}'.format('CALLSIGN', 'CALC_UTC', 'SOURCE_UTC', 'FIRST_ETO', 'LAST_ETO', 'FIX', 'DELTA_S', 'AGE_S', 'STATUS'))
        for e in entries:
            ident = e['identifier']
            info = dtg.time_diagnostics(ident, references[ident])
            fmt = lambda value: value[11:19] if value else '-'
            print('{:<10} {:<20} {:<20} {:<20} {:<20} {:>4} {:>9} {:>8}  {}'.format(
                e.get('callsign', e.get('callSign', '?')), info['calc_utc'],
                info['source_utc'] or '-', info['first_eto_utc'] or '-',
                info['last_eto_utc'] or '-', info['fix_count'],
                str(info['delta_first_s']) if info['delta_first_s'] is not None else '-',
                str(info['age_s']) if info['age_s'] is not None else '-', dtg_values[ident][1]))
    if cat:
        counts = Counter(m['status'] for m in matches.values())
        print('CAT062: UDP={} errors={} matches={} statuses={}'.format(cat.received, cat.errors, counts.get('MATCHED', 0), dict(counts)))

def main_process(basics, systemstatus, commands, sequence, strategy, display, process_xml, dtg, cat, reference_mode="live", diagnostics=False, track_miles=None):
    data = process_xml.get_systemstatus()
    if data: systemstatus.add_systemstatus(data)
    data = process_xml.get_commands()
    if data: commands.add_commandentries(data)
    data = process_xml.get_sequence()
    if data: sequence.add_sequence_entry(data)
    data = process_xml.get_strategy()
    if data: strategy.add_strategy_entry(data)
    data = process_xml.get_separation()
    if data: strategy.add_separation_entry(data)
    render_screen(basics, systemstatus, commands, sequence, strategy, display, dtg, cat, reference_mode, diagnostics, track_miles)

def main():
    parser = argparse.ArgumentParser(description='AMAN sequence display with CAT062 correlation')
    parser.add_argument('--config', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app_config.ini'))
    parser.add_argument('--check-config', action='store_true')
    parser.add_argument('--cat062-group', default='239.193.28.3')
    parser.add_argument('--cat062-port', type=int, default=6935)
    parser.add_argument('--cat062-interface', default='0.0.0.0')
    parser.add_argument('--cat062-offset', type=int, default=4)
    parser.add_argument('--no-cat062', action='store_true')
    parser.add_argument('--trackmile-db', default=None, help='SQLite historical estimated track-mile database')
    parser.add_argument('--dtg-reference', choices=('live', 'message'), default='live',
                        help='live: system UTC; message: stored Osyris message UTC (diagnostic/replay)')
    parser.add_argument('--dtg-diagnostics', action='store_true',
                        help='show per-flight UTC anchors and timing differences')
    args = parser.parse_args()
    try:
        paths = load_paths(args.config)
        problems = validate_paths(paths)
        if problems: parser.error('; '.join(problems))
        if args.check_config:
            for key in sorted(paths): print('{}: {}'.format(key, paths[key]))
            return
        dtg = DistanceToGo(paths)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    track_miles = HistoricalLiveTrackMiles(args.trackmile_db) if args.trackmile_db else TrackMiles(dtg)
    systemstatus = AMAN_lib.SystemStatus()
    commands = AMAN_lib.CommandEntries()
    sequence = AMAN_lib.SequenceEntries()
    strategy = AMAN_lib.StrategyEntries()
    display = AMAN_lib.DisplayAMAN()
    Download().MainLoop(SERVER, PORT)
    if not initial_download: raise RuntimeError('No initial AMAN download received')
    root = ET.fromstring(initial_download)
    process_xml = AMAN_lib.ProcessXmlLine()
    basics = process_xml.extract_basic_message_elements(root, 'aman_output')
    process_xml.aman_output(root)
    dtg.ingest(root)
    dtg_diag = {'messages': 1, 'flights': 0, 'anchors': 0, 'stored': len(dtg.flights)}
    cat = None
    if not args.no_cat062:
        try:
            cat = LiveCAT062(args.cat062_group, args.cat062_port,
                             args.cat062_interface, args.cat062_offset)
        except OSError as exc:
            print('[WARN] CAT062 unavailable: {}'.format(exc), file=sys.stderr)
    main_process(basics, systemstatus, commands, sequence, strategy, display, process_xml, dtg, cat, args.dtg_reference, args.dtg_diagnostics, track_miles)
    sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.ntohs(0x0003))
    sock.settimeout(1.0)
    sniffer = AMAN_lib.Port_Sniffer()
    fragments = []
    try:
        while True:
            try:
                packet = sock.recvfrom(65565)
            except socket.timeout:
                render_screen(basics, systemstatus, commands, sequence, strategy, display, dtg, cat, args.dtg_reference, args.dtg_diagnostics, track_miles)
                continue
            data = sniffer.extract_messages(packet, (51003, 29003))
            if data is not None:
                fragments.extend(x for x in data.decode('utf-8', 'replace').split('\r\n') if '<' in x)
            if fragments:
                message = sniffer.construct_xml(fragments)
                if message is not None:
                    fragments = []
                    try:
                        root = ET.fromstring(message[1])
                        process_xml = AMAN_lib.ProcessXmlLine()
                        basics = process_xml.extract_basic_message_elements(root, message[0])
                        getattr(process_xml, message[0])(root)
                        if message[0] == 'aman_output':
                            dtg_diag['messages'] += 1
                            dtg_diag['flights'] += sum(1 for _ in root.iter('flight'))
                            dtg_diag['anchors'] += sum(1 for fix in root.iter('sequenceFix')
                                                       if fix.find('./eto/{http://www.orthogon.com/osyris/backendInterface/base}time') is not None)
                            dtg.ingest(root)
                            dtg_diag['stored'] = len(dtg.flights)
                    except (ET.ParseError, AttributeError, ValueError) as exc:
                        print('[WARN] AMAN message rejected: {}'.format(exc), file=sys.stderr)
                        continue
                    main_process(basics, systemstatus, commands, sequence, strategy, display, process_xml, dtg, cat, args.dtg_reference, args.dtg_diagnostics, track_miles)
                    if dtg_diag['messages'] % 50 == 0:
                        print('DTG diagnostic: {}'.format(dtg_diag), file=sys.stderr)
    finally:
        sock.close()
        if cat: cat.close()

if __name__ == '__main__':
    main()
