import {NIGHT,ALL,DAY,shiftDate,dayKey,latestWindowDate,meanHours,filterRows,dailySeries,hourlySeries,dateRange} from './analytics.mjs';
import {WEEKDAYS,mergeObservations,compareWeekHours,changeColor} from './comparison.mjs';
const $=id=>document.getElementById(id);
const state={data:null,window:'night',hours:NIGHT,rows:[],showAll:false,followLatest:true,config:{dataUrl:'./data/hourly.json',refreshSeconds:60},loading:false};
Object.assign(state,{history:null,changeMetric:'percent',changeCells:[],changeSelected:null,changeFollow:true});
const colors={S:'#e6f294',N:'#83c8e9'};
const fmtDate=(d,opts={month:'short',day:'numeric'})=>new Intl.DateTimeFormat('en-US',{...opts,timeZone:'UTC'}).format(new Date(d+'T12:00:00Z'));
const fmtTimestamp=(d,opts={month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'})=>new Intl.DateTimeFormat('en-US',{...opts,timeZone:'America/New_York'}).format(new Date(d));
const hourLabel=h=>`${h%12||12} ${h<12?'AM':'PM'}`;
const mph=v=>v==null?'No data':`${v.toFixed(1)} mph`;
const directionLabel=d=>d==='S'?'Southbound':'Northbound';
const esc=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const tip=document.createElement('div');tip.className='tooltip';tip.hidden=true;document.body.append(tip);
function tooltip(node,text){
  const show=e=>{tip.textContent=text;tip.hidden=false;const b=node.getBoundingClientRect();const x=e.clientX||b.x,y=e.clientY||b.y;tip.style.left=Math.max(8,Math.min(x+14,innerWidth-tip.offsetWidth-12))+'px';tip.style.top=Math.max(8,Math.min(y+16,innerHeight-tip.offsetHeight-12))+'px';};
  node.addEventListener('pointerenter',show);node.addEventListener('focus',show);node.addEventListener('pointerleave',()=>tip.hidden=true);node.addEventListener('blur',()=>tip.hidden=true);
}
function filters(){return {start:$('date-from').value,end:$('date-to').value,days:$('day-type').value,hours:state.hours};}
function rollingDates(){
  const latest=latestWindowDate([...state.data.rows,...(state.data.coverage||[])],state.hours);
  $('date-to').value=latest;$('date-from').value=shiftDate(latest,-13);
}
function reset(){
  state.followLatest=true;
  $('day-type').value='all';state.window='night';state.hours=NIGHT;state.showAll=false;rollingDates();
  document.querySelectorAll('[data-window]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.window==='night')));$('custom-hours').hidden=true;
}
function validate(data){
  if(data.version!==1||!Array.isArray(data.rows)||!data.latestSnapshot||!Number.isFinite(Date.parse(data.latestSnapshot)))throw Error('Invalid data format');
  for(const r of data.rows){
    if(!/^\d{4}-\d{2}-\d{2}$/.test(r.date)||!Number.isInteger(r.hour)||r.hour<0||r.hour>23||!['S','N'].includes(r.direction)||!Number.isFinite(r.mph)||r.mph<0||!Number.isFinite(r.meters)||r.meters<0||!Number.isFinite(r.seconds)||r.seconds<=0)throw Error('Invalid observation');
  }
  if(!data.rows.length)throw Error('No usable speed estimates yet');
  return data;
}
async function loadHistory(){
  if(state.history)return state.history;
  try{
    const response=await fetch('./data/comparison-history.json',{cache:'no-cache'});
    if(!response.ok)return null;
    state.history=validate(await response.json());return state.history;
  }catch{return null;}
}
async function refresh(){
  if(state.loading)return;state.loading=true;$('refresh').disabled=true;
  try{
    const url=new URL(state.config.dataUrl,location.href);url.searchParams.set('_',Date.now());
    const [response,history]=await Promise.all([fetch(url,{cache:'no-store'}),loadHistory()]);if(!response.ok)throw Error('Data request failed');
    const data=validate(await response.json()), first=!state.data;
    if(history){
      data.rows=mergeObservations(history.rows,data.rows);
      const coverage=new Map([...(history.coverage||[]),...(data.coverage||[])].map(c=>[c.date+'|'+c.hour,c]));
      data.coverage=[...coverage.values()];
    }
    state.data=data;
    if(first)reset();
    else if(state.followLatest)rollingDates();
    render();
    const age=(Date.now()-Date.parse(data.latestSnapshot))/60000;
    const archive=!data.collection?.active;
    $('status-label').textContent=archive?'IMPORTED ARCHIVE':age<20?'RECENT MTA SAMPLES':age<90?'COLLECTION DELAYED':'COLLECTION STALE';
    $('freshness').textContent=`Last sample ${fmtTimestamp(data.latestSnapshot)} · Checked ${new Date().toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit',timeZone:'America/New_York'})} ET`;
    $('collection-detail').textContent=archive?'This copy is showing an imported archive. An unattended collector has not been connected.':`Collector mode: ${data.collection.mode}. Last successful poll: ${fmtTimestamp(data.collection.lastSuccessfulPoll||data.latestSnapshot)}. Freshness is based on the latest sample, not the last page refresh.`;
    $('stat-latest').textContent=fmtTimestamp(data.latestSnapshot,{month:'short',day:'numeric'});
    $('stat-latest-note').textContent=fmtTimestamp(data.latestSnapshot,{hour:'numeric',minute:'2-digit',timeZoneName:'short'})+(archive?' · imported archive':age>90?' · stale':'');
  }catch(error){$('status-label').textContent=state.data?'REFRESH FAILED · PREVIOUS DATA RETAINED':'DATA UNAVAILABLE';$('freshness').textContent=state.data?'Showing the last successfully loaded observations.':'Could not load observations. Use Refresh data to retry.';if(!state.data){for(const id of ['daily-chart','hourly-chart'])$(id).innerHTML='<div class="empty-chart">Data could not be loaded. Please try refreshing.</div>';}}
  finally{state.loading=false;$('refresh').disabled=false;}
}
function render(){
  if(!state.data)return;tip.hidden=true;
  renderComparison();
  const f=filters();
  if(!f.start||!f.end||f.start>f.end){$('filter-note').textContent='Choose a start date on or before the end date.';return;}
  if(dateRange(f.start,f.end).length>730){$('filter-note').textContent='Choose a date range of at most two years.';return;}
  state.rows=filterRows(state.data.rows,f);
  const dates=dateRange(f.start,f.end).filter(d=>{const n=new Date(d+'T12:00:00Z').getUTCDay();return f.days==='all'||(f.days==='weekday'?![0,6].includes(n):[0,6].includes(n));});
  const overnight=state.hours[0]>state.hours.at(-1);
  $('daily-title').textContent=overnight?'Night by night':'Day by day';
  $('filter-note').textContent=`${fmtDate(f.start)}–${fmtDate(f.end,{month:'short',day:'numeric',year:'numeric'})} · ${state.hours.length} hours per ${overnight?'night':'day'} · ${f.days==='all'?'All days':f.days==='weekday'?'Weekdays':'Weekends'} · Eastern time${overnight?' · Dates refer to the evening the night begins.':''}`;
  const expected=dates.length*state.hours.length;
  const bins=new Set(state.rows.map(r=>dayKey(r,state.hours)+'|'+r.hour));
  const observedHours=new Set(state.rows.map(r=>r.hour)).size;
  const missingHours=state.hours.filter(h=>!state.rows.some(r=>r.hour===h));
  const archive=!state.data.collection?.active;
  const fraction=expected?Math.round(100*bins.size/expected):0;
  $('coverage-note').innerHTML=`<strong>${bins.size?`${fraction<100?'Only ':''}${fraction}% of selected date-hours have a usable speed estimate.`:'No usable observations in this selection.'}</strong> ${missingHours.length?`Missing throughout the selection: ${esc(missingHours.map(hourLabel).join(', '))}. `:''}${archive?'This copy uses imported observations. Connect the 24-hour collector to begin recording new hours.':'Missing hours mean no usable observation, not an MTA overnight cutoff. Check the latest sample time; collection gaps remain empty.'}`;
  for(const d of ['S','N']){
    const rows=state.rows.filter(r=>r.direction===d), val=meanHours(rows), complete=new Set(rows.map(r=>r.hour)).size===state.hours.length;
    $('stat-'+d.toLowerCase()).innerHTML=val==null?'—':`${val.toFixed(1)}<small>mph${complete?'':' · partial'}</small>`;
    $('stat-'+d.toLowerCase()+'-note').textContent=val==null?'No usable observations':`${new Set(rows.map(r=>r.hour)).size}/${state.hours.length} hours represented · ${d==='S'?'toward Kings Plaza':'toward Downtown Brooklyn'}`;
  }
  $('stat-coverage').innerHTML=`${bins.size}<small>/ ${expected}</small>`;
  $('stat-coverage-note').textContent=`${observedHours}/${state.hours.length} clock hours represented · either direction`;
  const daily=dailySeries(state.rows,state.hours);
  chart('daily-chart',daily,dateRange(f.start,f.end),r=>r.date,d=>fmtDate(d),'daily');
  const hourly=hourlySeries(state.rows,state.hours);
  chart('hourly-chart',hourly,state.hours,r=>r.hour,h=>hourLabel(h),'hourly');
  renderHeatmap(dates);renderTable();
}
function comparisonOptions(){return {beforeStart:$('before-start').value,beforeEnd:$('before-end').value,
  afterStart:$('after-start').value,afterEnd:$('after-end').value,direction:$('change-direction').value};}
function signedChange(value,metric='percent'){
  if(value==null)return 'No comparison';
  if(Math.abs(value)<0.05)value=0;
  return `${value>0?'+':''}${value.toFixed(metric==='percent'?(Math.abs(value)<10&&value!==0?1:0):1)}${metric==='percent'?'%':' mph'}`;
}
function comparisonText(c){
  const before=c.before.mph==null?'No before-period data':`${mph(c.before.mph)} across ${c.before.days} date${c.before.days===1?'':'s'}`;
  const after=c.after.mph==null?'No after-period data':`${mph(c.after.mph)} across ${c.after.days} date${c.after.days===1?'':'s'}`;
  return `${c.weekday}, ${hourLabel(c.hour)} to ${hourLabel((c.hour+1)%24)} ET / ${directionLabel(c.direction)}\nBefore: ${before}\nAfter: ${after}\nChange: ${signedChange(c.percent)} / ${signedChange(c.change,'change')}${c.change!=null&&c.limited?'\nLimited sample: fewer than 3 dates in a period or limited GPS observations.':''}`;
}
function renderComparison(){
  if(state.changeFollow||!$('after-end').value)$('after-end').value=latestWindowDate([...state.data.rows,...(state.data.coverage||[])],ALL);
  const o=comparisonOptions();
  if(!o.beforeStart||!o.beforeEnd||!o.afterStart||!o.afterEnd||o.beforeStart>o.beforeEnd||o.afterStart>o.afterEnd||o.beforeEnd>=o.afterStart){
    $('change-coverage-note').textContent='Choose valid, non-overlapping periods: the before period must end before the after period starts.';
    $('change-matrix').innerHTML='';$('change-detail').textContent='The selected periods cannot be compared.';state.changeCells=[];return;
  }
  state.changeCells=compareWeekHours(state.data.rows,o);
  const valid=state.changeCells.filter(c=>c[state.changeMetric]!=null);
  const limited=valid.filter(c=>c.limited).length;
  const hasBeforeNight=state.changeCells.some(c=>(c.hour<6||c.hour===23)&&c.before.days>0);
  $('change-period-note').textContent=`Before ${fmtDate(o.beforeStart)} to ${fmtDate(o.beforeEnd,{month:'short',day:'numeric',year:'numeric'})}; after ${fmtDate(o.afterStart)} to ${fmtDate(o.afterEnd,{month:'short',day:'numeric',year:'numeric'})}. These dates apply only to this comparison. The default baseline is the last four weeks of construction.`;
  $('change-coverage-note').textContent=`${valid.length} of 168 weekday/hour pairs can be compared; ${limited} use limited samples.${!hasBeforeNight?' No pre-opening 11 p.m.-to-6 a.m. observations are available in this archive, so those overnight changes cannot be calculated.':''}${!state.history?' Historical backfill could not be loaded; using the available live archive.':''}`;
  $('change-scale-note').textContent=state.changeMetric==='percent'?'Gray: within 2% / full color at 50%':'Gray: within 0.1 mph / full color at 4 mph';
  let html='<div class="change-grid"><div class="change-hour">Weekday / hour</div>';
  for(const h of ALL)html+=`<div class="change-hour">${hourLabel(h).replace(' ','')}</div>`;
  for(let day=0;day<7;day++){
    html+=`<div class="change-weekday">${WEEKDAYS[day]}</div>`;
    for(let hour=0;hour<24;hour++){
      const index=day*24+hour,c=state.changeCells[index],v=c[state.changeMetric];
      const available=v!=null;
      const label=available?signedChange(v,state.changeMetric).replace(' mph',''):'—';
      html+=`<button type="button" data-change-cell="${index}" class="change-cell${available?'':' unavailable'}${available&&c.limited?' limited':''}" ${available?`style="background:${changeColor(v,state.changeMetric)}"`:''} aria-pressed="${state.changeSelected===index}" aria-label="${esc(comparisonText(c))}">${esc(label)}</button>`;
    }
  }
  $('change-matrix').innerHTML=html+'</div>';
  $('change-matrix').querySelectorAll('[data-change-cell]').forEach(node=>{
    const index=Number(node.dataset.changeCell);tooltip(node,comparisonText(state.changeCells[index]));
    node.addEventListener('click',()=>{state.changeSelected=index;renderComparisonDetail();});
  });
  if(state.changeSelected==null)state.changeSelected=state.changeCells.findIndex(c=>c.change!=null&&c.day===0&&c.hour===8);
  if(state.changeSelected<0)state.changeSelected=state.changeCells.findIndex(c=>c.change!=null);
  if(state.changeSelected<0)state.changeSelected=0;
  renderComparisonDetail();
}
function renderComparisonDetail(){
  const c=state.changeCells[state.changeSelected];if(!c)return;
  $('change-matrix').querySelectorAll('[data-change-cell]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.changeCell)===state.changeSelected)));
  const missing=c.before.mph==null||c.after.mph==null;
  const reason=missing?`${c.before.mph==null?'Before-period observations are missing. ':''}${c.after.mph==null?'After-period observations are missing. ':''}A missing comparison is not zero change.`:c.percent==null?'The before speed was zero, so percentage change is undefined. The mph change is still available.':c.limited?'Treat this as an early estimate: fewer than three dates contribute to a period, or some GPS samples are limited.':'Each contributing date has equal weight in its period. This is a descriptive before/after comparison.';
  $('change-detail').innerHTML=`<div class="change-detail-title"><span>${c.weekday}, ${hourLabel(c.hour)} to ${hourLabel((c.hour+1)%24)} ET</span><span>${directionLabel(c.direction)}</span></div><div class="change-detail-grid"><div><span>Before / ${c.before.days} date${c.before.days===1?'':'s'}</span><strong>${mph(c.before.mph)}</strong></div><div><span>After / ${c.after.days} date${c.after.days===1?'':'s'}</span><strong>${mph(c.after.mph)}</strong></div><div><span>Speed change</span><strong>${signedChange(c[state.changeMetric],state.changeMetric)}</strong>${!missing?`<span>${signedChange(c[state.changeMetric==='percent'?'change':'percent'],state.changeMetric==='percent'?'change':'percent')}</span>`:''}</div></div><p>${esc(reason)}</p>`;
}
function downloadComparison(){
  const o=comparisonOptions();
  const header=['weekday','hour_et','direction','before_start','before_end','after_start','after_end','before_mph','after_mph','change_mph','change_percent','before_dates','after_dates','limited'];
  const rows=state.changeCells.map(c=>[c.weekday,c.hour,c.direction,o.beforeStart,o.beforeEnd,o.afterStart,o.afterEnd,c.before.mph,c.after.mph,c.change,c.percent,c.before.days,c.after.days,c.limited].map(v=>v==null?'':v).join(','));
  const blob=new Blob([[header.join(','),...rows].join('\r\n')],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='flatbush-weekday-hour-speed-changes.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function chart(id,series,keys,getKey,format,type){
  const host=$(id), W=Math.max(host.clientWidth,300), H=host.clientHeight||285;
  const pad={l:42,r:16,t:24,b:42},width=W-pad.l-pad.r,height=H-pad.t-pad.b;
  const valid=series.filter(r=>r.mph!=null);
  if(!valid.length){host.innerHTML='<div class="empty-chart">No usable observations for these dates and hours.<br>Try a different window or date range.</div>';return;}
  const max=Math.max(5,Math.ceil(Math.max(...valid.map(r=>r.mph))/5)*5), x=k=>pad.l+(keys.length<2?.5:keys.indexOf(k)/(keys.length-1))*width, y=v=>pad.t+height-v/max*height;
  let svg=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${type==='daily'?'Daily':'Hourly'} speed chart, miles per hour. Accessible hourly observations are in the table below.">`;
  for(let v=0;v<=max;v+=max/4){const yy=y(v);svg+=`<line x1="${pad.l}" x2="${W-pad.r}" y1="${yy}" y2="${yy}" class="grid-line"/><text x="${pad.l-10}" y="${yy+4}" text-anchor="end" class="axis-text">${Number(v.toFixed(1))}</text>`;}
  const step=Math.max(1,Math.ceil(keys.length/(W<600?5:10)));
  keys.forEach((k,i)=>{if(i%step===0||i===keys.length-1&&keys.length%step>2)svg+=`<text x="${x(k)}" y="${H-12}" text-anchor="middle" class="axis-text">${esc(format(k))}</text>`;});
  let pointIndex=0;const tips=[];
  for(const direction of ['S','N']){
    const map=new Map(series.filter(r=>r.direction===direction).map(r=>[getKey(r),r]));
    let previous=null;
    for(const k of keys){const r=map.get(k);if(!r||r.mph==null){previous=null;continue;}
      if(previous)svg+=`<line x1="${x(getKey(previous))}" y1="${y(previous.mph)}" x2="${x(k)}" y2="${y(r.mph)}" stroke="${colors[direction]}" stroke-width="2" ${type==='daily'&&(r.observed<r.expected||previous.observed<previous.expected)?'stroke-dasharray="4 4"':''} opacity=".85"/>`;
      const partial=type==='daily'&&r.observed<r.expected;
      const text=`${type==='daily'?fmtDate(k,{weekday:'short',month:'short',day:'numeric',year:'numeric'}):hourLabel(k)} · ${directionLabel(direction)}\n${mph(r.mph)}\n${type==='daily'?`${r.observed}/${r.expected} hours observed${partial?' · partial window':''}`:`${r.days} date${r.days===1?'':'s'} with observations`}${r.limited?'\nIncludes limited samples':''}`;
      tips.push(text);
      svg+=`<circle data-point="${pointIndex++}" tabindex="0" role="img" aria-label="${esc(text)}" cx="${x(k)}" cy="${y(r.mph)}" r="${type==='daily'?4:4.5}" fill="${partial?'#10171d':colors[direction]}" stroke="${colors[direction]}" stroke-width="2"><title>${esc(text)}</title></circle>`;
      previous=r;
    }
  }
  host.innerHTML=svg+'</svg>';
  host.querySelectorAll('[data-point]').forEach(node=>tooltip(node,tips[Number(node.dataset.point)]));
}
function heatColor(v){
  const stops=[[50,65,75],[83,151,137],[230,242,148]],t=Math.min(1,v/20),a=t<.5?stops[0]:stops[1],b=t<.5?stops[1]:stops[2],f=(t%0.5)*2;
  if(t===1)return 'rgb(230,242,148)';
  return `rgb(${a.map((n,i)=>Math.round(n+(b[i]-n)*f)).join(',')})`;
}
function renderHeatmap(dates){
  const direction=$('heat-direction').value;
  const overnight=state.hours[0]>state.hours.at(-1),first=overnight?state.hours[0]:0;
  const hours=ALL.map(h=>(h+first)%24);
  const lookup=new Map(state.data.rows.filter(r=>r.direction===direction).map(r=>[r.date+'|'+r.hour,r]));
  const coverage=new Map((state.data.coverage||[]).map(c=>[c.date+'|'+c.hour,c]));
  let html='<div class="heat-grid"><div class="heat-hour">'+(overnight?'Night of':'Date')+'</div>';
  for(const h of hours)html+=`<div class="heat-hour">${String(h).padStart(2,'0')}</div>`;
  const details=[];
  for(const date of dates.slice().reverse()){
    const weekend=[0,6].includes(new Date(date+'T12:00:00Z').getUTCDay());
    html+=`<div class="heat-date ${weekend?'weekend':''}">${esc(fmtDate(date))}${weekend?' · WE':''}</div>`;
    for(const hour of hours){
      const actualDate=overnight&&hour<first?shiftDate(date,1):date;
      const r=lookup.get(actualDate+'|'+hour),excluded=!state.hours.includes(hour);
      const cov=coverage.get(actualDate+'|'+hour);
      const missing=cov?`No usable speed estimate despite ${cov.polls} MTA polls (~${(cov.sampledSeconds/60).toFixed(1)} sampled minutes). Too few qualifying B41 GPS pairs in this direction.`:'No collection samples for this hour. This is a gap in our archive, not an MTA operating-hours statement.';
      const text=`${fmtDate(actualDate,{weekday:'short',month:'short',day:'numeric',year:'numeric'})}, ${hourLabel(hour)}–${hourLabel((hour+1)%24)} ET · ${directionLabel(direction)}: ${r?`${mph(r.mph)} · ${r.vehicles} buses · ${r.pairs} GPS pairs · ~${(r.sampledSeconds/60).toFixed(1)} sampled minutes${r.limited?' · limited sample':''}`:missing}${excluded?' · Outside the selected time window':''}`;
      const i=details.push(text)-1;
      html+=`<button type="button" data-cell="${i}" class="heat-cell${r?'':' missing'}${!r&&cov?' sampled':''}${excluded?' excluded':''}${r?.limited?' limited':''}" ${r?`style="background:${heatColor(r.mph)};color:${r.mph<7?'#dce7e4':'#13271e'}"`:''} aria-label="${esc(text)}">${r?r.mph.toFixed(0):cov?'·':'–'}</button>`;
    }
  }
  $('heatmap').innerHTML=html+'</div>';
  $('heatmap').querySelectorAll('[data-cell]').forEach(node=>{const text=details[Number(node.dataset.cell)];node.addEventListener('click',()=>{$('cell-detail').textContent=text;});tooltip(node,text);});
  $('heatmap-subtitle').textContent=`${directionLabel(direction)} speed by ${overnight?'night':'date'} and hour. Scroll to see all dates and hours.`;
  $('cell-detail').textContent='Select any hour for speed, sample coverage and observation count.';
}
function renderTable(){
  const rows=state.rows.slice().sort((a,b)=>b.date.localeCompare(a.date)||b.hour-a.hour||a.direction.localeCompare(b.direction));
  const shown=state.showAll?rows:rows.slice(0,100);
  $('observations').innerHTML=shown.length?shown.map(r=>`<tr><td>${r.date}</td><td>${hourLabel(r.hour)}</td><td>${directionLabel(r.direction)}</td><td>${mph(r.mph)}</td><td>${r.vehicles}</td><td>${r.pairs}</td><td>~${(r.sampledSeconds/60).toFixed(1)}</td><td class="tag">${r.limited?'Limited':'Sampled'}</td></tr>`).join(''):'<tr><td colspan="8">No usable speed estimates in this selection.</td></tr>';
  $('table-count').textContent=`Showing ${shown.length} of ${rows.length} hourly estimates. CSV includes the entire selection.`;
  $('show-all').hidden=state.showAll||rows.length<=100;
}
function download(){
  const fields=['date','hour','direction','mph','vehicles','pairs','sampledSeconds','meters','seconds','limited'];
  const lines=[['night_or_day_start',...fields].join(','),...state.rows.map(r=>[dayKey(r,state.hours),...fields.map(f=>r[f])].join(','))];
  const blob=new Blob([lines.join('\r\n')],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`flatbush-b41-${$('date-from').value}-${$('date-to').value}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
document.querySelectorAll('[data-window]').forEach(b=>b.addEventListener('click',()=>{
  state.window=b.dataset.window;document.querySelectorAll('[data-window]').forEach(n=>n.setAttribute('aria-pressed',String(n===b)));
  $('custom-hours').hidden=state.window!=='custom';
  if(state.window==='custom')customHours();else{state.hours=state.window==='night'?NIGHT:state.window==='all'?ALL:DAY;if(state.data&&state.followLatest)rollingDates();render();}
}));
function customHours(){let a=Number($('hour-from').value),b=Number($('hour-to').value);state.hours=[];do{state.hours.push(a);a=(a+1)%24;}while(a!==b&&state.hours.length<24);if(state.data&&state.followLatest)rollingDates();render();}
for(const id of ['hour-from','hour-to']){$(id).innerHTML=ALL.map(h=>`<option value="${h}">${hourLabel(h)}</option>`).join('');$(id).addEventListener('change',customHours);}
$('hour-from').value='21';$('hour-to').value='6';
for(const id of ['date-from','date-to','day-type','heat-direction'])$(id).addEventListener('change',()=>{if(id==='date-from'||id==='date-to')state.followLatest=false;state.showAll=false;render();});
$('reset').addEventListener('click',()=>{reset();render();});$('refresh').addEventListener('click',refresh);$('download').addEventListener('click',download);$('show-all').addEventListener('click',()=>{state.showAll=true;renderTable();});
for(const id of ['before-start','before-end','after-start','after-end','change-direction'])$(id).addEventListener('change',()=>{if(id==='after-end')state.changeFollow=false;renderComparison();});
document.querySelectorAll('[data-change-metric]').forEach(button=>button.addEventListener('click',()=>{
  state.changeMetric=button.dataset.changeMetric;document.querySelectorAll('[data-change-metric]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));renderComparison();
}));
$('change-reset').addEventListener('click',()=>{
  $('before-start').value='2026-10-13';$('before-end').value='2026-11-06';$('after-start').value='2026-11-09';state.changeFollow=true;state.changeSelected=null;renderComparison();
});
$('change-download').addEventListener('click',downloadComparison);
let resizeTimer;addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(render,180);});
function clock(){ $('clock').textContent=new Date().toLocaleTimeString('en-US',{timeZone:'America/New_York',hour:'numeric',minute:'2-digit',timeZoneName:'short'});}
clock();setInterval(clock,30000);
try{const res=await fetch('./config.json',{cache:'no-store'});if(res.ok)Object.assign(state.config,await res.json());}catch{}
await refresh();setInterval(()=>{if(!document.hidden)refresh();},Math.max(30,Number(state.config.refreshSeconds)||60)*1000);
