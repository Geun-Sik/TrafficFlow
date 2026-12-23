'use strict';
const $=id=>document.getElementById(id),fmt=n=>n==null?'–':Number(n).toLocaleString('ko-KR'),timefmt=v=>v?new Date(v).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}):'관측 없음';
const national=[[34.58,126.28],[38.30,129.55]];
const map=L.map('map',{preferCanvas:false,zoomSnap:.25,zoomDelta:.75,minZoom:5.5,maxBounds:[[31,121],[41,135]]});
const renderer=L.svg({padding:.18});
function fitNational(){map.fitBounds(national,{padding:[12,12],maxZoom:8,animate:false})}
fitNational();
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(map);
let layer=L.layerGroup().addTo(map),meta,times=[],source='archive',idx=0,revision=0,timer=null,selected=null,drawTimer=null,request=null,moveTimer=null;
let viewTouched=false,fitting=false,currentRecords=[];
map.on('dragstart zoomstart',()=>{if(!fitting)viewTouched=true});
let size=map.getSize();
const onResize=()=>{
 const el=$('map'),next=L.point(el.clientWidth,el.clientHeight);
 if(!next.x||!next.y||size.equals(next))return;
 size=next;map.invalidateSize({pan:false,debounceMoveend:true});
 if(!viewTouched){fitting=true;fitNational();fitting=false}
 scheduleDraw();
};
if(typeof ResizeObserver!=='undefined')new ResizeObserver(()=>{cancelAnimationFrame(drawTimer);drawTimer=requestAnimationFrame(onResize)}).observe($('map'));
window.addEventListener('orientationchange',()=>requestAnimationFrame(onResize));

function classify(v){return v==null?0:v<40?3:v<80?2:1}
const colors=['#546477','#4be1aa','#ffbf50','#ff536d'];
function linesFor(f){
 const g=f.geometry;if(!g)return [];
 const lines=g.type==='LineString'?[g.coordinates]:g.type==='MultiLineString'?g.coordinates:[];
 return lines.filter(l=>l.length>=2).map(l=>l.map(c=>L.latLng(c[1],c[0])));
}
function closest(records,p,tolerance=14){
 let best=null,distance=tolerance;
 const a0=map.layerPointToLatLng(p.subtract([tolerance,tolerance])),b0=map.layerPointToLatLng(p.add([tolerance,tolerance]));
 const near=L.latLngBounds(a0,b0);
 for(const r of records){if(!near.intersects(r.bounds))continue;for(const line of r.lines){
  for(let i=1;i<line.length;i++){
   const a=map.latLngToLayerPoint(line[i-1]),b=map.latLngToLayerPoint(line[i]);
   const d=L.LineUtil.pointToSegmentDistance(p,a,b);
   if(d<distance){distance=d;best=r.feature.properties}
  }
 }
 }
 return best;
}
function buildRoadLayer(features){
 // Small SVG batches avoid large single-Canvas clipping / full-canvas redraws on iOS.
 // Each input link appears once in a colored batch; nearest-link selection is preserved.
 const groups=[[],[],[],[]];
 for(const feature of features){const lines=linesFor(feature);if(lines.length)groups[classify(feature.properties.speed)].push({feature,lines,bounds:L.latLngBounds(lines.flat())})}
 const next=L.layerGroup();
 next.records=groups.flat();
 groups.forEach((group,color)=>{
  for(let start=0;start<group.length;start+=250){
   const records=group.slice(start,start+250),coords=records.flatMap(r=>r.lines);
   const path=L.polyline(coords,{renderer,color:colors[color],weight:map.getZoom()>=11?5:2.8,opacity:color===0?.45:.94,lineCap:'round',lineJoin:'round',bubblingMouseEvents:false,interactive:true});
   path.on('click',e=>{const found=closest(records,e.layerPoint);if(found)detail(found).catch(()=>{$('segment').textContent='구간 이력을 불러오지 못했습니다.'})});
   next.addLayer(path);
  }
 });
 return next;
}
async function get(path,signal){const r=await fetch(path,{signal});if(!r.ok)throw new Error('HTTP '+r.status);return r.json()}
async function init(){
 meta=await get('api/meta');$('links').textContent=fmt(meta.geometry.links);
 meta.routes.forEach(r=>{const o=document.createElement('option');o.value=r.road_no;o.textContent=(r.name||'노선')+' · '+r.road_no;$('route').append(o)});
 source=meta.times.some(t=>t.source==='live')?'live':'archive';$('source-select').value=source;
 $('source-select').addEventListener('change',async()=>{if(timer){clearInterval(timer);timer=null;$('play').textContent='▶ 재생'}source=$('source-select').value;selected=null;$('selected').textContent='구간을 선택하세요';$('segment').textContent='지도 위 도로를 누르면 관측 속도 및 이력을 확인할 수 있습니다.';$('chart').replaceChildren();await refresh(true)});
 map.invalidateSize({pan:false});fitting=true;fitNational();fitting=false;
 await refresh(true);
 setInterval(()=>{if(source==='live'&&!timer)refresh(false).catch(()=>{$('source').textContent='새 데이터 확인 실패 · 기존 관측 유지'})},30000);
}
async function refresh(force){
 const prev=times[idx]?.observed_at,follow=force||idx===times.length-1;
 meta=await get('api/meta');times=meta.times.filter(t=>t.source===source);
 $('source-select').querySelector('option[value="archive"]').disabled=!meta.times.some(t=>t.source==='archive');
 idx=follow?Math.max(0,times.length-1):Math.max(0,times.findIndex(t=>t.observed_at===prev));
 $('time').max=Math.max(0,times.length-1);$('time').value=idx;$('time').disabled=!times.length;$('play').disabled=times.length<2;
 const last=times.at(-1),stale=source==='live'&&last&&Date.now()-new Date(last.observed_at)>15*60000;
 $('source').textContent=last?(source==='live'?(stale?'최신 관측 15분 초과 · ':'API 관측 · '):'실제 과거 관측 재생 · ')+timefmt(last.observed_at):'도로망만 표시 · 교통 관측 미적재';
 const a=meta.audit.find(x=>x.status==='success'&&x.source===source);
 $('audit').textContent=a?'최근 '+a.source+' 적재: '+fmt(a.accepted)+'건 / 범위 외 '+fmt(a.unmatched)+'건 / 오류 '+fmt(a.rejected)+'건':'교통 관측 적재 대기';
 if(force||times[idx]?.observed_at!==prev)await draw();
}
function scheduleDraw(){if(!meta)return;clearTimeout(moveTimer);moveTimer=setTimeout(draw,160)}
async function draw(){
 if(!meta)return;
 const v=++revision,t=times[idx];request?.abort();request=new AbortController();
 $('observed').textContent=fmt(t?.links);$('coverage').textContent=t?('전국 도로망의 '+(100*t.links/meta.geometry.links).toFixed(1)+'% 관측'):'선택 시간 기준';$('speed').textContent=t?fmt(t.avg_speed)+' km/h':'–';$('congested').textContent=fmt(t?.congested);$('clock').textContent=timefmt(t?.observed_at);
 const z=map.getZoom(),b=map.getBounds().pad(.15);
 // A small mobile viewport must not determine the nationwide overview's data extent.
 const query=z<=8?{west:124,south:33,east:132,north:39}:{west:Math.max(120,b.getWest()),south:Math.max(30,b.getSouth()),east:Math.min(133,b.getEast()),north:Math.min(44,b.getNorth())};
 const q=new URLSearchParams({...query,zoom:Math.floor(z),route:$('route').value,source});if(t)q.set('ts',t.observed_at);
 try{
  const data=await get('api/map?'+q,request.signal);if(v!==revision)return;
  const next=buildRoadLayer(data.features);
  next.addTo(map);layer.removeFrom(map);layer=next;currentRecords=next.records;
  $('map-note').textContent=fmt(data.features.length)+'개 표시 · '+(data.truncated?'표시 한도에 도달하여 확대가 필요합니다':'회색은 해당 시각 관측 없음')+(t?' · 관측 구간 요약 지표':'');
 }catch(e){if(v===revision&&e.name!=='AbortError')$('map-note').textContent='지도 요청 실패: '+e.message}
}
async function detail(p){
 selected=p.link_id;$('selected').textContent=p.road_name||'고속도로';$('segment').textContent='링크 '+p.link_id+' · '+fmt(Math.round(p.length_m))+'m · '+(p.speed==null?'미관측':fmt(p.speed)+' km/h')+(p.travel_time==null?'':' · 통행 '+fmt(p.travel_time)+'초');
 const points=await get('api/history/'+p.link_id+'?source='+source);if(selected!==p.link_id)return;
 const s=$('chart');s.replaceChildren();const ns='http://www.w3.org/2000/svg';function el(n,a){const x=document.createElementNS(ns,n);for(const [k,v] of Object.entries(a))x.setAttribute(k,v);s.append(x);return x}
 for(const y of [25,75,125])el('line',{x1:12,x2:288,y1:y,y2:y,stroke:'#2a4052'});
 if(!points.length){el('text',{x:16,y:70,fill:'#9cb1c7','font-size':12}).textContent='관측 이력 없음';return}
 const xy=points.map((p,i)=>[12+i*276/Math.max(1,points.length-1),125-Math.min(1,p.speed/130)*100]);
 el('polyline',{points:xy.map(p=>p.join(',')).join(' '),stroke:'#4be1aa','stroke-width':2,fill:'none'});for(const [x,y] of xy)el('circle',{cx:x,cy:y,r:2,fill:'#4be1aa'});
 el('text',{x:12,y:14,fill:'#92a8bd','font-size':10}).textContent='최근 '+points.length+'개 관측 · km/h';
}
map.on('click',e=>{const found=closest(currentRecords,e.layerPoint);if(found)detail(found).catch(()=>{$('segment').textContent='구간 이력을 불러오지 못했습니다.'})});
map.on('movestart',()=>{revision++;request?.abort();clearTimeout(moveTimer)});
map.on('moveend',scheduleDraw);$('route').addEventListener('change',draw);$('time').addEventListener('input',()=>{idx=+$('time').value;draw()});
$('play').onclick=()=>{if(timer){clearInterval(timer);timer=null;$('play').textContent='▶ 재생';return}$('play').textContent='Ⅱ 정지';timer=setInterval(()=>{idx=(idx+1)%times.length;$('time').value=idx;draw()},1800)};
init().catch(e=>{$('source').textContent='연결 실패: '+e.message});
