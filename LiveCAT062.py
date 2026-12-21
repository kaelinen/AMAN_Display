"""Non-blocking CAT062 multicast collector; Python 3.6.8."""
import datetime
import socket
import threading
from cat062_decoder import decode_datagram, DecodeError
from TrackCorrelator import TrackCorrelator

class LiveCAT062(object):
    def __init__(self, group='239.193.28.3', port=6935, interface='0.0.0.0', offset=4):
        self.correlator = TrackCorrelator()
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.errors = 0
        self.received = 0
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(('0.0.0.0', port))
        self.socket.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                               socket.inet_aton(group) + socket.inet_aton(interface))
        self.socket.settimeout(1.0)
        self.offset = offset
        self.worker = threading.Thread(target=self._receive, name='CAT062-receiver')
        self.worker.daemon = True
        self.worker.start()

    def _receive(self):
        while not self.stop_event.is_set():
            try:
                packet, _ = self.socket.recvfrom(65535)
                stamp = datetime.datetime.now(datetime.timezone.utc)
                _, tracks = decode_datagram(packet, self.offset)
                for t in tracks:
                    t['received_at'] = stamp
                with self.lock:
                    self.received += 1
                    self.correlator.update_cat062_tracks(tracks)
                    # Bound memory from historical track numbers.
                    cutoff = stamp - datetime.timedelta(seconds=60)
                    self.correlator.tracks = {
                        k: v for k, v in self.correlator.tracks.items()
                        if v.get('received_at') and v['received_at'] >= cutoff
                    }
            except socket.timeout:
                continue
            except (OSError, DecodeError, ValueError):
                with self.lock:
                    self.errors += 1

    def matches(self, flights):
        with self.lock:
            self.correlator.update_aman_flights(flights)
            return self.correlator.correlate()

    def close(self):
        self.stop_event.set()
        self.socket.close()
        self.worker.join(2.0)
