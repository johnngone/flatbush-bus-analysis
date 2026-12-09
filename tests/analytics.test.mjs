import test from 'node:test';
import assert from 'node:assert/strict';
import {NIGHT,ALL,dayKey,latestWindowDate,meanHours,filterRows,dailySeries,hourlySeries} from '../dist/analytics.mjs';
const row=(date,hour,direction='S',meters=100,seconds=20)=>({date,hour,direction,meters,seconds,mph:meters/seconds*2.236936292});
test('after midnight belongs to the previous evening in the overnight window',()=>{
  assert.equal(dayKey(row('2026-12-08',2),NIGHT),'2026-12-07');
  assert.equal(dayKey(row('2026-12-08',2),ALL),'2026-12-08');
  assert.equal(dayKey(row('2026-12-08',4),[22,23,0,1,2,3,4]),'2026-12-07');
});
test('overnight rolling range advances by night rather than calendar midnight',()=>{
  const rows=[row('2026-12-08',22),row('2026-12-09',1)];
  assert.equal(latestWindowDate(rows,NIGHT),'2026-12-08');
  assert.equal(latestWindowDate(rows,ALL),'2026-12-09');
});
test('overnight end date includes the following morning and excludes 6 AM',()=>{
  const rows=[row('2026-12-07',21),row('2026-12-08',2),row('2026-12-08',6),row('2026-12-08',21)];
  assert.equal(filterRows(rows,{start:'2026-12-07',end:'2026-12-07',hours:NIGHT}).length,2);
});
test('weekend filtering uses the night start date, including Monday morning',()=>{
  const rows=[row('2026-12-07',2),row('2026-12-07',21)];
  assert.deepEqual(filterRows(rows,{start:'2026-12-06',end:'2026-12-07',days:'weekend',hours:NIGHT}),[rows[0]]);
});
test('daily means give observed hours equal time-per-mile weight',()=>{
  const a=row('2026-12-07',21,'S',100,10),b=row('2026-12-07',22,'S',100,20);
  const v=meanHours([a,b]);assert.ok(Math.abs(v-(2/(1/a.mph+1/b.mph)))<1e-8);
  assert.equal(dailySeries([a,b],NIGHT)[0].observed,2);
  assert.equal(dailySeries([a,b],NIGHT)[0].expected,9);
});
test('unobserved hours are null, not zero; a measured standstill remains zero',()=>{
  const series=hourlySeries([row('2026-12-07',21,'S',0,120)],NIGHT);
  assert.equal(series.find(r=>r.hour===21&&r.direction==='S').mph,0);
  assert.equal(series.find(r=>r.hour===0&&r.direction==='S').mph,null);
  assert.equal(meanHours([]),null);assert.equal(meanHours([row('2026-12-07',21,'S',0,120)]),0);
});
