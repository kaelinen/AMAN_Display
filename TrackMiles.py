"""Conservative surveillance-position distance along configured LSZH arrival route.
Python 3.6.8. Nominal route distance, NOT a vectoring-aware track-mile prediction.
"""
import math
from AMAN_lib.DistanceToGo import great_circle

class TrackMiles(object):
    def __init__(self, dtg, max_cross_track_nm=8.0):
        self.dtg = dtg
        self.max_cross_track_nm = max_cross_track_nm

    def estimate(self, flight, match):
        if not match or match.get('status') != 'MATCHED':
            return None, 'NO_MATCH'
        track = match.get('track') or {}
        try:
            lat, lon = float(track['lat']), float(track['lon'])
        except (KeyError, TypeError, ValueError):
            return None, 'NO_POSITION'
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None, 'INVALID_POSITION'
        feeder = str(flight.get('iaf') or '').strip()
        runway = str(flight.get('runway') or '').strip()
        route = self.dtg.routes.get(feeder + '-' + runway)
        if not route or any(x in ('VECT', 'ORBIT') for x in route):
            return None, 'NO_NOMINAL_ROUTE'
        if len(route) < 2 or route[-1] != runway or any(x not in self.dtg.coords for x in route):
            return None, 'NO_GEOMETRY'
        points = [self.dtg.coords[x] for x in route]
        remaining = [0.0] * len(points)
        for i in range(len(points)-2, -1, -1):
            remaining[i] = remaining[i+1] + great_circle(points[i], points[i+1])
        # Local tangent-plane projection in nautical miles; segment lengths use great circles.
        # Avoid extrapolating beyond route endpoints.
        best = None
        for i in range(len(points)-1):
            a, b = points[i], points[i+1]
            mean_lat = math.radians((a[0]+b[0]+lat)/3.0)
            scale = 60.0 * math.cos(mean_lat)
            bx, by = (b[1]-a[1])*scale, (b[0]-a[0])*60.0
            px, py = (lon-a[1])*scale, (lat-a[0])*60.0
            denom = bx*bx + by*by
            if denom < 1e-10:
                continue
            fraction = max(0.0, min(1.0, (px*bx + py*by)/denom))
            offset = math.hypot(px-fraction*bx, py-fraction*by)
            if best is None or offset < best[0]:
                best = (offset, remaining[i] - fraction*(remaining[i]-remaining[i+1]), i)
        if best is None:
            return None, 'NO_GEOMETRY'
        if best[0] > self.max_cross_track_nm:
            return None, 'OFF_ROUTE {:.1f}NM'.format(best[0])
        return round(max(0.0, best[1]), 1), 'NOMINAL xtrk={:.1f}NM seg={}-{}'.format(
            best[0], route[best[2]], route[best[2]+1])
