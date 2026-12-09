import test from 'node:test';
import assert from 'node:assert/strict';
import {mergeObservations,compareWeekHours,changeColor} from '../dist/comparison.mjs';
const MPH=2.236936292;
const row=(date,hour,speed,direction='S',seconds=300)=>({date,hour,direction,meters:speed/MPH*seconds,seconds,mph:speed,limited:false});
const options={beforeStart:'2026-10-13',beforeEnd:'2026-11-06',afterStart:'2026-11-09',afterEnd:'2026-12-09',direction:'S'};
test('compares matching calendar weekday, clock hour and direction',()=>{
  const rows=[row('2026-10-19',8,5),row('2026-11-09',8,7),row('2026-11-10',8,20),row('2026-11-09',9,30),row('2026-11-09',8,40,'N')];
  const cell=compareWeekHours(rows,options).find(c=>c.day===0&&c.hour===8);
  assert.ok(Math.abs(cell.change-2)<1e-8);assert.ok(Math.abs(cell.percent-40)<1e-8);
  assert.equal(cell.before.days,1);assert.equal(cell.after.days,1);
});
test('calendar Monday 1 AM remains Monday rather than Sunday night',()=>{
  const rows=[row('2026-10-19',1,5),row('2026-11-09',1,6)];
  const cells=compareWeekHours(rows,options);
  assert.ok(Math.abs(cells.find(c=>c.day===0&&c.hour===1).percent-20)<1e-8);
  assert.equal(cells.find(c=>c.day===6&&c.hour===1).percent,null);
});
test('weights dates equally instead of giving dense collection days more weight',()=>{
  const rows=[row('2026-10-19',8,5,'S',60),row('2026-10-26',8,15,'S',3600),row('2026-11-09',8,10)];
  const cell=compareWeekHours(rows,options)[8];
  assert.ok(Math.abs(cell.before.mph-7.5)<1e-8);assert.ok(Math.abs(cell.after.mph-10)<1e-8);
});
test('missing baseline is not zero change, and no comparison is never neutral gray',()=>{
  const cell=compareWeekHours([row('2026-11-09',1,12)],options)[1];
  assert.equal(cell.before.mph,null);assert.equal(cell.change,null);assert.equal(cell.percent,null);
  assert.equal(changeColor(null),null);assert.equal(changeColor(0),'#dce2e5');
});
test('speed changes have red, gray and green semantics in both units',()=>{
  const rgb=s=>s.match(/\d+/g).map(Number);
  const red=rgb(changeColor(-30)),green=rgb(changeColor(30));
  assert.ok(red[0]>red[1]);assert.ok(green[1]>green[0]);
  assert.equal(changeColor(1),'#dce2e5');assert.equal(changeColor(0.05,'change'),'#dce2e5');
});
test('a zero baseline has an mph change without an infinite percentage',()=>{
  const cell=compareWeekHours([row('2026-10-19',8,0),row('2026-11-09',8,5)],options)[8];
  assert.ok(Math.abs(cell.change-5)<1e-8);assert.equal(cell.percent,null);
});
test('historical imports and the live summary never double count an observation',()=>{
  const old=row('2026-11-09',8,5),updated=row('2026-11-09',8,6);
  const merged=mergeObservations([old],[updated]);
  assert.equal(merged.length,1);assert.equal(merged[0].mph,6);
});
