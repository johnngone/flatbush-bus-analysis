"""Export historical backfills separately from the live collector's output.

This lets historical imports deploy while the collector keeps writing live data.
The browser deduplicates date/hour/direction keys when the live summary catches up.
"""
import json
from pathlib import Path
from tracker import ROOT, atomic_json, iso
import time

def main():
    parts=[json.loads(p.read_text(encoding='utf-8')) for p in sorted((ROOT/'data/days').glob('*.json')) if p.stem<='2026-11-23']
    rows=[r for part in parts for r in part['rows']]
    coverage=[c for part in parts for c in part.get('coverage',[])]
    latest=max((part['latestSnapshot'] for part in parts if part.get('latestSnapshot')),default=None)
    atomic_json(ROOT/'dist/data/comparison-history.json',{'version':1,'rows':rows,'coverage':coverage,
        'latestSnapshot':latest,'generatedAt':iso(time.time()),
        'source':'Josh Greenman public B41 GPS archive',
        'sourceRevision':'52a3999794c33a68f4b5fc807c0dceb8b10f6a52'})
    print(f'Exported {len(rows)} historical hour/direction estimates across {len(parts)} dates.')

if __name__=='__main__': main()
