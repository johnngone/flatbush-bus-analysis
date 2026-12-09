const MPH=2.236936292;
export const WEEKDAYS=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
const weekday=date=>(new Date(date+'T12:00:00Z').getUTCDay()+6)%7;

// Merge historical imports with ongoing collection, preferring the live file
// for duplicate date/hour/direction records. No observation is counted twice.
export function mergeObservations(history,live){
  const map=new Map();
  for(const row of [...history,...live])map.set(`${row.date}|${row.hour}|${row.direction}`,row);
  return [...map.values()];
}

function summarize(rows){
  const dates=new Map();
  for(const row of rows){
    const d=dates.get(row.date)||{meters:0,seconds:0,limited:false};
    d.meters+=row.meters;d.seconds+=row.seconds;d.limited||=Boolean(row.limited);dates.set(row.date,d);
  }
  const values=[...dates.values()].filter(d=>d.seconds>0).map(d=>d.meters/d.seconds*MPH);
  const mph=values.length?(values.some(v=>v===0)?0:values.length/values.reduce((sum,v)=>sum+1/v,0)):null;
  return {mph,days:values.length,limited:[...dates.values()].some(d=>d.limited),
    dates:[...dates.keys()].sort()};
}

export function compareWeekHours(rows,{beforeStart,beforeEnd,afterStart,afterEnd,direction='S'}){
  const buckets=new Map();
  for(const row of rows){
    if(row.direction!==direction)continue;
    const period=row.date>=beforeStart&&row.date<=beforeEnd?'before':row.date>=afterStart&&row.date<=afterEnd?'after':null;
    if(!period)continue;
    const key=weekday(row.date)+'|'+row.hour;
    const bucket=buckets.get(key)||{before:[],after:[]};bucket[period].push(row);buckets.set(key,bucket);
  }
  return WEEKDAYS.flatMap((name,day)=>Array.from({length:24},(_,hour)=>{
    const b=buckets.get(day+'|'+hour)||{before:[],after:[]};
    const before=summarize(b.before),after=summarize(b.after);
    const change=before.mph!=null&&after.mph!=null?after.mph-before.mph:null;
    return {day,weekday:name,hour,direction,before,after,change,
      percent:change!=null?(before.mph>0?100*change/before.mph:change===0?0:null):null,
      limited:Math.min(before.days,after.days)<3||before.limited||after.limited};
  }));
}

export function changeColor(value,metric='percent'){
  if(value==null)return null;
  const neutral=metric==='percent'?2:0.1;
  if(Math.abs(value)<=neutral)return '#dce2e5';
  const cap=metric==='percent'?50:4;
  const t=Math.min(1,(Math.abs(value)-neutral)/(cap-neutral));
  const origin=[220,226,229],target=value>0?[50,166,108]:[212,77,76];
  return `rgb(${origin.map((v,i)=>Math.round(v+(target[i]-v)*t)).join(',')})`;
}
