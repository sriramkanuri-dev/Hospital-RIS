const canvas = document.querySelector("#map");
const ctx = canvas.getContext("2d");
const selector = document.querySelector("#ward");
const el = id => document.querySelector(`#${id}`);
let state, scale = 1, dx = 0, dy = 0, drag, known = "", lastPacket = -1;
let animations = [], animationTime = 0, lastFrame = performance.now();
const wardList = () => state.topology.wards.filter(w => !selector.value || Number(selector.value) === w.id);

let offsets=new Map(), columns=1, paused=false;
el("pause").onclick=()=>{ paused=!paused; el("pause").textContent=paused?"Play animation":"Pause animation"; };
function fit() {
  if (!state) return;
  const wards = wardList();
  columns=Math.max(1,Math.min(wards.length,Math.ceil(Math.sqrt(wards.length*canvas.clientWidth/canvas.clientHeight*.55))));
  const cellW=Math.max(12,...wards.map(w=>w.config.size[0]))+4;
  const cellH=Math.max(8,...wards.map(w=>w.config.size[1]))+5;
  offsets=new Map(wards.map((w,i)=>[w.id,[i%columns*cellW,Math.floor(i/columns)*cellH]]));
  const width=columns*cellW, height=Math.ceil(wards.length/columns)*cellH+4;
  scale=Math.max(.1,Math.min((canvas.clientWidth-24)/width,(canvas.clientHeight-35)/height));
  dx=(canvas.clientWidth-width*scale)/2+2*scale; dy=35+3*scale;
}
selector.onchange = fit;
el("fit").onclick = fit;
el("fullscreen").onclick = () => document.fullscreenElement ? document.exitFullscreen() : canvas.requestFullscreen();
el("mains").onclick = async () => {
  if (!state?.telemetry?.infrastructure_power) return;
  try {
    const currentResponse=await fetch("/api/state");
    if(!currentResponse.ok) throw new Error("Power state unavailable");
    const current=await currentResponse.json();
    const next=!current.telemetry.infrastructure_power.mains_on;
    const response=await fetch("/api/power/mains",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({mains_on:next})});
    if(!response.ok) throw new Error("Power model unavailable");
    state={...state,...await response.json()};
    const power=state.telemetry.infrastructure_power;
    el("mains").textContent=power.mains_on?"Simulate mains cut":"Restore mains";
    el("power-status").textContent=`${power.source} · ${power.powered_aps}/${power.total_aps} APs · ${power.load_w.toFixed(0)} W`;
  } catch(error) { el("status").textContent=error.message; }
};
async function failIcuAp(failed) {
  try {
    const response=await fetch("/api/failure",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({component:"ap",ward_id:11,ap_id:1,failed})});
    if(!response.ok) throw new Error("AP failure control unavailable");
  } catch(error) { el("status").textContent=error.message; }
}
el("icu-ap-fail").onclick=()=>failIcuAp(true);
el("icu-ap-restore").onclick=()=>failIcuAp(false);
new ResizeObserver(fit).observe(canvas);
canvas.addEventListener("wheel", event => {
  event.preventDefault();
  const factor = Math.exp(-event.deltaY * .001);
  dx = event.offsetX - (event.offsetX-dx)*factor;
  dy = event.offsetY - (event.offsetY-dy)*factor;
  scale *= factor;
}, {passive:false});
canvas.onpointerdown = event => {
  drag = [event.clientX-dx,event.clientY-dy];
  canvas.setPointerCapture(event.pointerId);
};
canvas.onpointermove = event => { if (drag) [dx,dy] = [event.clientX-drag[0],event.clientY-drag[1]]; };
canvas.onpointerup = canvas.onpointercancel = () => { drag = null; };

const point = ([x,y]) => {
  if(y<0) return [dx,dy-3*scale];
  const ward=wardList().find(w=>x>=w.origin[0] && x<=w.origin[0]+w.config.size[0]);
  const origin=offsets.get(ward?.id) || [0,0];
  return [(origin[0]+x-(ward?.origin[0] || 0))*scale+dx,(origin[1]+y)*scale+dy];
};
function dot(position,color,size,label) {
  const [x,y] = point(position);
  ctx.fillStyle=color;
  ctx.beginPath(); ctx.arc(x,y,size,0,Math.PI*2); ctx.fill();
  if (label) {ctx.font="11px system-ui";ctx.fillText(label,x+size+3,y+4);}
}
function line(a,b,color,dashed=false) {
  ctx.strokeStyle=color; ctx.setLineDash(dashed ? [3,4] : []);
  ctx.beginPath();ctx.moveTo(...point(a));ctx.lineTo(...point(b));ctx.stroke();ctx.setLineDash([]);
}
function pulse(path,color,progress) {
  const segment=Math.min(path.length-2,Math.floor(progress*(path.length-1)));
  const fraction=progress*(path.length-1)-segment;
  const a=point(path[segment]),b=point(path[segment+1]);
  ctx.fillStyle=color;ctx.beginPath();ctx.arc(a[0]+(b[0]-a[0])*fraction,a[1]+(b[1]-a[1])*fraction,3,0,2*Math.PI);ctx.fill();
}

function frame(now) {
  requestAnimationFrame(frame);
  if (!paused) animationTime += Math.min(60,now-lastFrame)*Number(el("speed").value); lastFrame=now;
  const width=canvas.clientWidth,height=canvas.clientHeight,ratio=devicePixelRatio || 1;
  if (canvas.width!==Math.round(width*ratio) || canvas.height!==Math.round(height*ratio)) {
    canvas.width=Math.round(width*ratio);canvas.height=Math.round(height*ratio);
  }
  ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,width,height);
  if (!state) return;
  const wards=wardList(), rows=new Map(state.telemetry.patients.map(p=>[p.id,p]));
  const server=selector.value && wards.length ? [wards[0].origin[0]+wards[0].config.size[0]/2,-3] : state.topology.server;
  dot(server,"#dbe8f2",6,"Central server");
  for (const ward of wards) {
    const [x,y]=point(ward.origin), [w,h]=ward.config.size;
    ctx.fillStyle="#172b40";ctx.fillRect(x,y,w*scale,h*scale);
    ctx.strokeStyle="#34516a";ctx.strokeRect(x,y,w*scale,h*scale);
    ctx.fillStyle="#dbe8f2";ctx.font="12px system-ui";ctx.fillText(`Ward ${ward.id}${ward.config.kind==="icu"?" · ICU":""}`,x+5,y-7);
    for (const obstacle of ward.config.obstacles) {
      ctx.fillStyle="#3d4854";
      const [ox,oy]=point([ward.origin[0]+obstacle.lower[0],obstacle.lower[1]]);
      ctx.fillRect(ox,oy,(obstacle.upper[0]-obstacle.lower[0])*scale,(obstacle.upper[1]-obstacle.lower[1])*scale);
    }
    const detailed=Boolean(selector.value);
    const panels=(ward.ris_panels && ward.ris_panels.length) ? ward.ris_panels : [{label:"RIS",position:ward.ris}];
    for (const panel of panels) dot(panel.position,"#afc4e0",4,detailed?(panel.label||"RIS"):"");
    dot(ward.charger,"#f7c76d",4,detailed?"RF charger":"");
    const active=state.telemetry.active_aps[ward.id] || [];
    for (const [id,ap] of Object.entries(ward.access_points)) dot(ap,active.includes(Number(id))?"#59e1ca":"#6c8097",4,detailed?`AP ${id}`:"");
    const charging = state.running && el("energy").checked && state.telemetry.ward_controls[ward.id]?.charging_w > 0;
    if (charging) for (const panel of panels) line(ward.charger,panel.position,"#a38a45",true);
    for (const bed of ward.beds) {
      const row=rows.get(bed.id), priority=row?.priority;
      const color={normal:"#7d9dbe",moderate:"#f7c76d",critical:"#fa7e82"}[priority] || "#7d9dbe";
      const [bx,by]=point(bed.position);
      ctx.fillStyle="#344c5d";ctx.fillRect(bx-.8*scale,by-.4*scale,1.6*scale,.8*scale);
      ctx.fillStyle=color;ctx.fillRect(bx-.7*scale,by-.32*scale,.3*scale,.64*scale);
      if(detailed){ctx.fillStyle="#dbe8f2";ctx.font="11px system-ui";ctx.fillText(`B${bed.id} · AP ${row?.ap ?? "—"}`,bx-.75*scale,by+.8*scale);}

      const {battery,pmu}=bed;
      if (detailed) {
        dot([bed.sensor[0],bed.sensor[1]-.24],"#59e1ca",2);
        dot(bed.rectenna,"#f7c76d",2);dot(battery,"#a89bff",2);
      }
      if (charging && row?.rf_w > 0) {
        line(ward.ris,bed.rectenna,"#846d37",true);
        pulse([ward.charger,ward.ris,bed.rectenna],"#f7c76d",(animationTime/1600+bed.id*.17)%1);
        if (row.dc_w > 0 && detailed) {
          for (const [a,b] of [[bed.rectenna,pmu],[pmu,battery],[battery,bed.sensor]]) line(a,b,"#a89bff");
          pulse([bed.rectenna,pmu,battery,bed.sensor],"#a89bff",(animationTime/1000)%1);
        }
      }
    }
  }
  animations=animations.filter(item=>animationTime-item.start<1450);
  if (!el("packets").checked) return;
  for (const event of animations) {
    const ward=wards.find(w=>w.id===event.ward), bed=ward?.beds.find(b=>b.id===event.bed);
    if (!bed || !ward.access_points[event.ap]) continue;
    const path=[bed.sensor,ward.ris,ward.access_points[event.ap]];
    if (event.delivered) path.push(server);
    pulse(path,event.delivered?"#59e1ca":"#fa7e82",(animationTime-event.start)/1450);
  }
}
requestAnimationFrame(frame);
const feed=new EventSource("/api/events?view=animation");
feed.onmessage=event=>{
  state={...state,...JSON.parse(event.data)};
  if (state.telemetry.time_s<lastPacket) {lastPacket=-1;animations=[];}
  const selected=selector.value;
  const ids=state.topology.wards.map(w=>w.id+"-"+w.beds.length).join(",");
  if (ids!==known) {
    selector.replaceChildren(new Option("All wards",""),...state.topology.wards.map(w=>new Option(`Ward ${w.id}`,w.id)));
    selector.value=state.topology.wards.some(w=>String(w.id)===selected)?selected:"";known=ids;fit();
  }
  const newer=state.events.filter(item=>item.time_s>lastPacket);
  if (!paused) animations.push(...newer.map(item=>({...item,start:animationTime})));
  if (newer.length) lastPacket=newer.at(-1).time_s;
  el("status").textContent=`${state.running?"Running":"Stopped"} · ${state.telemetry.time_s.toFixed(2)} s`;
  const power=state.telemetry.infrastructure_power;
  if(power){el("power-status").textContent=`${power.source} · ${power.powered_aps}/${power.total_aps} APs · ${power.load_w.toFixed(0)} W`;el("mains").textContent=power.mains_on?"Simulate mains cut":"Restore mains";}
};
feed.onerror=()=>{el("status").textContent="Reconnecting";};
