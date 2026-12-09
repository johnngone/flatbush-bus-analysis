export const NIGHT = [21,22,23,0,1,2,3,4,5];
export const ALL = Array.from({length:24},(_,i)=>i);
export const DAY = Array.from({length:12},(_,i)=>i+7);
export function shiftDate(date, n) {
  const d=new Date(date+'T12:00:00Z'); d.setUTCDate(d.getUTCDate()+n); return d.toISOString().slice(0,10);
}
export function dayKey(row, hours) {
  return hours[0]>hours.at(-1)&&row.hour<hours[0] ? shiftDate(row.date,-1):row.date;
}
export function latestWindowDate(rows,hours) {
  const selected=rows.filter(r=>hours.includes(r.hour));
  return (selected.length?selected:rows).reduce((latest,r)=>{const d=dayKey(r,hours);return d>latest?d:latest;},'');
}
export function meanHours(rows) {
  const map=new Map();
  for(const r of rows){const v=map.get(r.hour)||{meters:0,seconds:0};v.meters+=r.meters;v.seconds+=r.seconds;map.set(r.hour,v);}
  const speeds=[...map.values()].filter(v=>v.seconds>0).map(v=>v.meters/v.seconds*2.236936292);
  if(!speeds.length)return null;
  // A zero-speed observed hour is valid, and makes the harmonic mean zero.
  return speeds.some(v=>v===0)?0:speeds.length/speeds.reduce((s,v)=>s+1/v,0);
}
export function filterRows(rows, {start,end,days='all',hours=NIGHT}) {
  return rows.filter(r=>{
    const d=dayKey(r,hours), dow=new Date(d+'T12:00:00Z').getUTCDay();
    return d>=start&&d<=end&&hours.includes(r.hour)&&(days==='all'||(days==='weekday'?![0,6].includes(dow):[0,6].includes(dow)));
  });
}
export function dailySeries(rows,hours) {
  const map=new Map();
  for(const r of rows){const key=dayKey(r,hours)+'|'+r.direction;const a=map.get(key)||[];a.push(r);map.set(key,a);}
  return [...map].map(([key,a])=>({date:key.split('|')[0],direction:key.split('|')[1],mph:meanHours(a),
    observed:new Set(a.map(r=>r.hour)).size,expected:hours.length,limited:a.some(r=>r.limited)})).sort((a,b)=>a.date.localeCompare(b.date));
}
export function hourlySeries(rows, hours) {
  return ['S','N'].flatMap(direction=>hours.map(hour=>{
    const a=rows.filter(r=>r.direction===direction&&r.hour===hour);
    const seconds=a.reduce((s,r)=>s+r.seconds,0), meters=a.reduce((s,r)=>s+r.meters,0);
    return {hour,direction,mph:seconds?meters/seconds*2.236936292:null,days:a.length,limited:a.some(r=>r.limited)};
  }));
}
export function dateRange(start,end) {
  const a=[]; for(let d=start;d<=end;d=shiftDate(d,1))a.push(d);return a;
}
