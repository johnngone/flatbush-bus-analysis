import sys
import unittest
import tempfile
import json
import gzip
import io
from unittest.mock import patch
from pathlib import Path
from datetime import datetime, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from tracker import build_day, normalize, epoch, iso, NY
import tracker

class StraightCorridor:
    start, end = 0, 1000
    def project(self,lat,lon): return lon

def snap(t,pos,trip='run1',stamp=None):
    return {'ts': iso(t), 'vehicles':[{'id':'bus1','route':'B41','lat':0,'lon':pos,
        'timestamp':iso(t if stamp is None else stamp),'trip':trip,'phase':''}]}

class TrackerTest(unittest.TestCase):
    def setUp(self): self.t=epoch('2026-12-08T02:00:00Z')
    def rows(self,snaps): return build_day(snaps,StraightCorridor())['rows']
    def test_stops_count_and_duplicates_do_not_double_weight(self):
        snaps=[snap(self.t+i*30,p) for i,p in enumerate([100,200,200,200,300])]
        a=self.rows(snaps);b=self.rows(snaps+snaps)
        self.assertEqual(a,b);self.assertEqual(a[0]['seconds'],120)
        self.assertAlmostEqual(a[0]['meters'],200)
    def test_no_pairs_across_collection_gaps(self):
        self.assertEqual(self.rows([snap(self.t,100),snap(self.t+1800,200)]),[])
    def test_trip_changes_are_not_connected(self):
        self.assertEqual(self.rows([snap(self.t+i*30,100+i*10,str(i)) for i in range(6)]),[])
    def test_gps_jumps_are_rejected(self):
        self.assertEqual(self.rows([snap(self.t+i*30,100 if i%2 else 1000) for i in range(6)]),[])
    def test_stale_recorded_timestamps_are_rejected(self):
        self.assertEqual(self.rows([snap(self.t+i*30,100+i*20,stamp=self.t-900+i*30) for i in range(6)]),[])
    def test_hour_boundary_splits_time_and_distance(self):
        t=epoch('2026-12-08T02:58:30Z')
        rows=self.rows([snap(t+i*30,100+i*30) for i in range(9)])
        self.assertEqual({r['hour'] for r in rows},{21,22})
        self.assertAlmostEqual(sum(r['seconds'] for r in rows),240)
        self.assertAlmostEqual(sum(r['meters'] for r in rows),240)
    def test_dst_repeated_hour_is_pooled(self):
        a=epoch('2026-11-01T05:00:00Z');b=epoch('2026-11-01T06:00:00Z')
        rows=self.rows([snap(t+i*30,100+i*30) for t in (a,b) for i in range(5)])
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['hour'],1)
        self.assertEqual(rows[0]['seconds'],240)
    def test_normalization_keeps_only_b41_and_fresh_positions(self):
        activity=lambda route,stamp:{'RecordedAtTime':iso(stamp),'MonitoredVehicleJourney':{
            'LineRef':route,'VehicleRef':'1','VehicleLocation':{'Latitude':40.68,'Longitude':-73.98}}}
        payload={'Siri':{'ServiceDelivery':{'VehicleMonitoringDelivery':[{'VehicleActivity':[
            activity('MTA NYCT_B41',self.t),activity('MTA NYCT_B45',self.t),activity('MTA NYCT_B41',self.t-500)]}]}}}
        self.assertEqual(len(normalize(payload,self.t)['vehicles']),1)
    def test_feed_errors_do_not_erase_saved_data(self):
        with self.assertRaises(ValueError): normalize({'Siri':{}},self.t)

    def test_successive_collector_runs_preserve_prior_bursts(self):
        clock=[0.]
        observations=[snap(self.t+i*30,100+i*30) for i in range(8)]
        def fetch(*args,**kwargs): return io.StringIO('{}')
        def sleep(n): clock[0]+=n
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch.object(tracker,'ROOT',root), patch.object(tracker,'CORRIDOR',StraightCorridor()), \
                 patch.dict(tracker.os.environ,{'MTA_BUSTIME_API_KEY':'test-placeholder'}), \
                 patch.object(tracker.urllib.request,'urlopen',side_effect=fetch), \
                 patch.object(tracker,'normalize',side_effect=observations), \
                 patch.object(tracker.time,'monotonic',side_effect=lambda:clock[0]), \
                 patch.object(tracker.time,'sleep',side_effect=sleep), \
                 patch('builtins.print'):
                tracker.collect(minutes=2)
                tracker.collect(minutes=2)
            raw=list((root/'data/raw').glob('*.gz'))
            self.assertEqual(len(raw),1)
            with gzip.open(raw[0],'rt') as fh: self.assertEqual(len(fh.readlines()),8)
            data=json.loads((root/'dist/data/hourly.json').read_text())
            self.assertEqual(data['rows'][0]['pairs'],7)
            self.assertEqual(data['rows'][0]['seconds'],210)
            self.assertTrue(data['collection']['active'])
            self.assertNotIn('test-placeholder',(root/'dist/data/hourly.json').read_text())

if __name__=='__main__': unittest.main()
