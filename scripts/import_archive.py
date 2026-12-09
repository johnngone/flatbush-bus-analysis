"""Import actual B41 observations from the upstream public snapshot archive.

Example: python scripts/import_archive.py --start 2026-12-01 --end 2026-12-07 --hours 21 22
Only downloads requested hours. Existing local hours are cached. No synthesized data.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
import gzip
import json
import urllib.request
from tracker import ROOT, CORRIDOR, build_day, atomic_json, publish_summary

def fetch_hour(day, hour, revision):
    cache = ROOT / f'.cache/archive/{day}/{hour:02d}.jsonl.gz'
    if not cache.exists():
        url = f'https://raw.githubusercontent.com/joshgreenman1973/experiments/{revision}/nyc-bus-tracker/data/snapshots/{day}/{hour:02d}.jsonl'
        request = urllib.request.Request(url, headers={'Accept-Encoding': 'gzip', 'User-Agent': 'FlatbushAfterHours/1.0'})
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix('.tmp')
        with urllib.request.urlopen(request, timeout=120) as res, gzip.open(tmp, 'wt', encoding='utf-8') as out:
            stream = gzip.GzipFile(fileobj=res) if res.headers.get('Content-Encoding') == 'gzip' else res
            for line in stream:
                s = json.loads(line)
                # Keep the entire B41 trip to preserve pair and gap detection.
                s['vehicles'] = [v for v in s.get('vehicles', []) if v.get('route') == 'B41']
                out.write(json.dumps(s, separators=(',', ':')) + '\n')
        tmp.replace(cache)
    print(f'{day} {hour:02d}:00 imported', flush=True)
    return day

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--start', required=True)
    p.add_argument('--end', required=True)
    p.add_argument('--hours', type=int, nargs='+', default=list(range(24)))
    p.add_argument('--revision', default='bus-data')
    args = p.parse_args()
    begin, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    if begin > end or any(h < 0 or h > 23 for h in args.hours):
        p.error('Invalid dates or hours')
    days = [(begin + timedelta(days=i)).isoformat() for i in range((end-begin).days+1)]
    errors = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = {pool.submit(fetch_hour, d, h, args.revision): (d, h) for d in days for h in args.hours}
        for future in as_completed(tasks):
            try:
                future.result()
            except Exception as e:
                errors.append(tasks[future])
                print(f'{tasks[future]} unavailable ({type(e).__name__}); left missing', flush=True)
    for day in days:
        all_snaps = {}
        raw = ROOT / f'data/raw/{day}.jsonl.gz'
        sources = sorted((ROOT / f'.cache/archive/{day}').glob('*.jsonl.gz'))
        if raw.exists():
            sources.append(raw)
        for file in sources:
            with gzip.open(file, 'rt', encoding='utf-8') as fh:
                for line in fh:
                    snap = json.loads(line)
                    all_snaps[snap['ts']] = snap
        if not all_snaps:
            continue
        raw.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(raw, 'wt', encoding='utf-8') as fh:
            for snap in sorted(all_snaps.values(), key=lambda s: s['ts']):
                fh.write(json.dumps(snap, separators=(',', ':')) + '\n')
        result = build_day(all_snaps.values(), CORRIDOR)
        result['source'] = 'Josh Greenman public GPS archive'
        result['revision'] = args.revision
        atomic_json(ROOT / f'data/days/{day}.json', result)
    publish_summary()
    if errors:
        print(f'{len(errors)} hour files unavailable; coverage in the dashboard reflects this.')

if __name__ == '__main__':
    main()
