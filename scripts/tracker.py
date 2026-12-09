"""B41 corridor GPS estimates. All timestamps stored in UTC; buckets use New York time.

Projection and pair method adapted from Josh Greenman's NYC Bus Tracker.
No API key or full MTA response is written to a public file.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
from datetime import datetime, timezone, timedelta
import gzip
import json
import math
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo('America/New_York')
MPH = 2.236936292
API = 'https://bustime.mta.info/api/siri/vehicle-monitoring-v2.json'

def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace('+00:00', 'Z')

def epoch(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()

def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(data, separators=(',', ':'), allow_nan=False), encoding='utf-8')
    temp.replace(path)

class Corridor:
    def __init__(self, path=ROOT / 'data/corridor.json'):
        self.shape = json.loads(Path(path).read_text(encoding='utf-8'))
        self.xy = [self.to_xy(*p) for p in self.shape['points']]
        self.segments = []
        self.grid = defaultdict(list)
        cum = 0
        for a, b in zip(self.xy, self.xy[1:]):
            length = math.dist(a, b)
            if not length:
                continue
            i = len(self.segments)
            self.segments.append((a, b, length, cum))
            for x in range(int(min(a[0], b[0]) // 200) - 1, int(max(a[0], b[0]) // 200) + 2):
                for y in range(int(min(a[1], b[1]) // 200) - 1, int(max(a[1], b[1]) // 200) + 2):
                    self.grid[x, y].append(i)
            cum += length
        self.start = self.project(40.68730, -73.97990)
        self.end = self.project(40.67500, -73.97090)
        if self.start is None or self.end is None or self.end <= self.start:
            raise ValueError('GTFS shape does not match corridor endpoints')

    @staticmethod
    def to_xy(lat, lon):
        return math.radians(lon) * 6371000 * math.cos(math.radians(40.65)), math.radians(lat) * 6371000

    def project(self, lat, lon):
        x, y = self.to_xy(lat, lon)
        best = (float('inf'), None)
        for i in self.grid.get((int(x // 200), int(y // 200)), []):
            a, b, length, cum = self.segments[i]
            dx, dy = b[0] - a[0], b[1] - a[1]
            f = max(0, min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / length ** 2))
            dist = math.hypot(x - a[0] - f * dx, y - a[1] - f * dy)
            if dist < best[0]:
                best = dist, cum + f * length
        return best[1] if best[0] <= 35 else None

def normalize(payload, now=None):
    now = time.time() if now is None else now
    delivery = payload.get('Siri', {}).get('ServiceDelivery', {}).get('VehicleMonitoringDelivery', [])
    if not delivery or delivery[0].get('ErrorCondition') or delivery[0].get('Status') is False:
        raise ValueError('MTA returned no usable delivery')
    vehicles = []
    for a in delivery[0].get('VehicleActivity', []):
        j = a.get('MonitoredVehicleJourney', {})
        route = j.get('LineRef', '').split('_')[-1]
        if route != 'B41':
            continue
        loc = j.get('VehicleLocation', {})
        try:
            t = epoch(a['RecordedAtTime'])
            lat, lon = float(loc['Latitude']), float(loc['Longitude'])
        except (KeyError, TypeError, ValueError):
            continue
        if not -30 <= now - t <= 180 or not math.isfinite(lat + lon):
            continue
        phase = j.get('ProgressStatus', '')
        vehicles.append({'id': j.get('VehicleRef', ''), 'route': route,
            'lat': lat, 'lon': lon, 'timestamp': iso(t),
            'trip': j.get('FramedVehicleJourneyRef', {}).get('DatedVehicleJourneyRef', ''),
            'phase': ','.join(phase) if isinstance(phase, list) else phase})
    # An empty route delivery may be a genuine no-service period. Record it as
    # a successful poll, without inventing zero-speed observations.
    return {'ts': iso(now), 'vehicles': vehicles}

def build_day(snapshots, corridor):
    fixes = defaultdict(dict)
    polls = defaultdict(set)
    latest = None
    for snap in snapshots:
        st = epoch(snap['ts'])
        latest = max(latest or st, st)
        local = datetime.fromtimestamp(st, NY)
        polls[(local.date().isoformat(), local.hour)].add(int(st // 30))
        for v in snap.get('vehicles', []):
            if v.get('route') != 'B41' or 'LAYOVER' in str(v.get('phase', '')).upper():
                continue
            try:
                t = epoch(v['timestamp'])
                if not -30 <= st - t <= 180:
                    continue
                pos = corridor.project(float(v['lat']), float(v['lon']))
            except (KeyError, ValueError, TypeError):
                continue
            if pos is not None and corridor.start - 50 <= pos <= corridor.end + 50:
                fixes[v['id']][t] = (pos, v.get('trip', ''))
    acc = defaultdict(lambda: {'meters': 0., 'seconds': 0., 'pairs': 0, 'vehicles': set()})
    for vid, ff in fixes.items():
        fx = sorted((t, *v) for t, v in ff.items())
        pairs = []
        for (t1, s1, tr1), (t2, s2, tr2) in zip(fx, fx[1:]):
            dt, ds = t2 - t1, s2 - s1
            if not 15 <= dt <= 180 or (tr1 and tr2 and tr1 != tr2) or abs(ds) / dt > 22:
                pairs.append(None)
            else:
                pairs.append([t1, t2, s1, s2, 'S' if ds > 5 else 'N' if ds < -5 else None])
        # Give stopped buses the direction of a neighboring moving pair,
        # without carrying direction across gaps, trips, or rejected jumps.
        for seq in (pairs, list(reversed(pairs))):
            direction = None
            for p in seq:
                if p is None:
                    direction = None
                elif p[4] is None:
                    p[4] = direction
                else:
                    direction = p[4]
        for p in pairs:
            if p is None or p[4] is None:
                continue
            t1, t2, s1, s2, direction = p
            lo, hi = sorted((s1, s2))
            if hi - lo <= 5:
                if not corridor.start <= (lo + hi) / 2 < corridor.end:
                    continue
                begin, end = t1, t2
            else:
                # Clip time as well as distance to the corridor boundaries.
                fa, fb = sorted(((corridor.start - s1) / (s2 - s1), (corridor.end - s1) / (s2 - s1)))
                fa, fb = max(0., fa), min(1., fb)
                if fb <= fa:
                    continue
                begin, end = t1 + (t2 - t1) * fa, t1 + (t2 - t1) * fb
            while begin < end:
                boundary = (math.floor(begin / 3600) + 1) * 3600
                stop = min(end, boundary)
                local = datetime.fromtimestamp(begin, NY)
                key = local.date().isoformat(), local.hour, direction
                a = acc[key]
                a['meters'] += abs(s2 - s1) * (stop - begin) / (t2 - t1)
                a['seconds'] += stop - begin
                a['pairs'] += 1
                a['vehicles'].add(vid)
                begin = stop
    rows = []
    for (date, hour, direction), a in sorted(acc.items()):
        if a['seconds'] < 60 or a['pairs'] < 3:
            continue
        sampled = min(7200, len(polls[(date, hour)]) * 30)
        rows.append({'date': date, 'hour': hour, 'direction': direction,
            'meters': round(a['meters'], 2), 'seconds': round(a['seconds'], 2),
            'mph': round(a['meters'] / a['seconds'] * MPH, 2),
            'pairs': a['pairs'], 'vehicles': len(a['vehicles']),
            'sampledSeconds': sampled,
            'limited': sampled < 300 or a['seconds'] < 300 or len(a['vehicles']) < 2})
    coverage = [{'date': d, 'hour': h, 'polls': len(v), 'sampledSeconds': len(v)*30} for (d,h),v in sorted(polls.items())]
    return {'rows': rows, 'coverage': coverage, 'latestSnapshot': iso(latest) if latest else None}

def publish_summary():
    parts = [json.loads(p.read_text(encoding='utf-8')) for p in sorted((ROOT / 'data/days').glob('*.json'))]
    rows = [r for p in parts for r in p['rows']]
    latest = max((p['latestSnapshot'] for p in parts if p.get('latestSnapshot')), default=None)
    config_path = ROOT / 'data/collection.json'
    config = json.loads(config_path.read_text()) if config_path.exists() else {'mode': 'archive', 'active': False}
    atomic_json(ROOT / 'dist/data/hourly.json', {'version': 1, 'generatedAt': iso(time.time()),
        'latestSnapshot': latest, 'timezone': 'America/New_York', 'collection': config,
        'corridor': {'name': 'Livingston Street to Grand Army Plaza', 'miles': round((CORRIDOR.end-CORRIDOR.start)/1609.344, 3)},
        'rows': rows, 'coverage': [c for p in parts for c in p.get('coverage', [])]})

CORRIDOR = Corridor()

def collect(minutes=6, continuous=False):
    key = os.environ.get('MTA_BUSTIME_API_KEY')
    if not key:
        raise SystemExit('Set MTA_BUSTIME_API_KEY in the collector environment or GitHub Actions secrets.')
    start = time.monotonic()
    # Keep a restart-safe per-day raw file; no API credentials are persisted.
    success = failures = 0
    while continuous or time.monotonic() - start < minutes * 60:
        tick = time.monotonic()
        try:
            url = API + '?' + urllib.parse.urlencode({'key': key, 'LineRef': 'MTA NYCT_B41'})
            with urllib.request.urlopen(url, timeout=25) as res:
                snap = normalize(json.load(res))
            date = datetime.fromtimestamp(epoch(snap['ts']), NY).date().isoformat()
            raw = ROOT / f'data/raw/{date}.jsonl.gz'
            raw.parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(raw, 'at', encoding='utf-8') as fh:
                fh.write(json.dumps(snap, separators=(',', ':')) + '\n')
            with gzip.open(raw, 'rt', encoding='utf-8') as fh:
                part = build_day((json.loads(line) for line in fh if line.strip()), CORRIDOR)
            # Rebuild from the complete persisted day, so restarts and later
            # bursts retain previously collected or imported observations.
            atomic_json(ROOT / f'data/days/{date}.json', part)
            atomic_json(ROOT / 'data/collection.json', {'mode': 'continuous' if continuous else 'github-actions',
                'active': True, 'pollSeconds': 30, 'burstMinutes': None if continuous else minutes,
                'lastSuccessfulPoll': snap['ts']})
            publish_summary()
            success += 1
            failures = 0
            print(f"{snap['ts']}: {len(snap['vehicles'])} B41 buses", flush=True)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            # Do not log URLs, exception strings, or response bodies: keys can
            # occur in errors returned by an upstream service.
            failures += 1
            print('MTA poll failed; retaining last good data.', flush=True)
            if failures >= 3:
                raise SystemExit('Three consecutive MTA polls failed.')
        remaining = 30 - (time.monotonic() - tick)
        if remaining > 0 and (continuous or time.monotonic() - start < minutes * 60):
            time.sleep(remaining)
    if not success:
        raise SystemExit('No successful MTA polls.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--minutes', type=float, default=6)
    parser.add_argument('--continuous', action='store_true')
    parser.add_argument('--build', action='store_true')
    args = parser.parse_args()
    if args.build:
        publish_summary()
    elif args.minutes <= 0:
        parser.error('--minutes must be positive')
    else:
        collect(args.minutes, args.continuous)
