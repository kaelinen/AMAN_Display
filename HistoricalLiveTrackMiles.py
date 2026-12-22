"""Live CAT062 -> historical LSZH estimated distance to threshold (prototype)."""
import math
from HistoricalTrackMilePredictor import Predictor, load

class HistoricalLiveTrackMiles(object):
    def __init__(self, database):
        rows = load(database)
        if not rows:
            raise ValueError('No estimated track-mile samples in database')
        self.model = Predictor(rows)
        self.sample_count = len(rows)
        print('Historical track-mile model loaded: {} observations'.format(len(rows)))

    def estimate(self, flight, match):
        if not match or match.get('status') != 'MATCHED':
            return None, 'NO_MATCH'
        runway = str(flight.get('runway') or '').strip().upper().replace('RWY', '').lstrip('0')
        if not runway:
            return None, 'NO_RUNWAY'
        track = match.get('track') or {}
        def number(*keys):
            for key in keys:
                value = track.get(key)
                if value is not None and value != '':
                    try:
                        result = float(value)
                        if math.isfinite(result):
                            return result
                    except (TypeError, ValueError):
                        pass
            return None
        lat = number('lat', 'latitude')
        lon = number('lon', 'longitude')
        heading = number('heading', 'heading_deg', 'hdg', 'course_deg')
        speed = number('groundspeed_kt', 'speed_kt', 'speed', 'gs_kt', 'groundspeed')
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None, 'NO_POSITION'
        if heading is None or speed is None:
            return None, 'NO_HEADING_OR_SPEED'
        result = self.model.predict(runway, lat, lon, heading, speed)
        if result is None:
            return None, 'NO_HISTORICAL_MATCH'
        return round(result['estimate_nm'], 1), 'HIST_EST k={}'.format(result['neighbors'])
