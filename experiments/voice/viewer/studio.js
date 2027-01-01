import {Surface} from './surface.js';
import {section,drawSection,heightAt,pick,projectPoint} from './section.js';

const $ = id => document.getElementById(id);
const {min, max, floor, ceil, round, exp, log10, hypot, abs} = Math;
const clamp = (x,a,b) => min(b,max(a,x));
const mix = (a,b,t) => a+(b-a)*t;
const wrap = a => (a%360+360)%360;
const format = (n,d=2) => n.toFixed(d).replace(/\.?0+$/, '') || '0';
const volume = v => abs(v)>=1 ? format(v,4)+' µL' : format(v*1000,3)+' nL';
const time = () => performance.now();
const nextFrame = () => new Promise(resolve => requestAnimationFrame(resolve));
const tempo = clamp(Number(new URLSearchParams(location.search).get('tempo')) || 1,.2,8);
const canvas = $('panel');
const camera = {tilt:0,focus:0};
let state, scene, surface, lamp, home, mode=0, tool='move', lock=false, playing=false;
let animation=0, refinement=0, settle, failure, probeTimer, probeSeq=0;
let ready=false, atHome=true;
const onPanel = ([x,y]) => x>=0 && y>=0 && x<=state.width/state.scale && y<=state.height/state.scale;

function alertError(error) {
    console.error(error);
    $('error').textContent = error.message;
    $('error').hidden = false;
    clearTimeout(failure);
    failure = setTimeout(() => $('error').hidden=true, 10000);
}
function caption(message='') { $('caption').textContent = message; }
function busy(value) {
    lock = value;
    document.body.classList.toggle('busy',lock);
    $('stop').hidden = !playing;
    document.body.classList.toggle('tour',playing);
}
async function request(url, options={}) {
    const response = await fetch(url, options);
    const body = await response.json();
    if (!response.ok) throw Error(body.error || 'The studio did not answer');
    return body;
}
function mm(width) { return format(width*state.pitch*state.scale/1000)+' mm'; }

function settings() {
    const painting = tool==='paint';
    $('width-label').hidden=tool==='fold';
    $('press-params').hidden=tool!=='fold';
    $('peel-val').textContent=$('peel').value+'°';
    $('width').disabled = !painting && !!(state.locked_width || choosing?.skim);
    if (state.locked_width && !painting) $('width').value = state.locked_width;
    $('gap-label').hidden = tool!=='skim';
    $('brush-load').hidden = !painting;
    $('mm').textContent = mm(+$('width').value);
    $('pr').textContent = $('pressure').value+'%';
    $('um').textContent = $('gap').value+' µm';
    $('pigment').disabled = $('dirty').checked;
}
function instrument(name) {
    clearPrint();
    if (tool==='fold') pressPressure=+$('pressure').value;
    else bladePressure=+$('pressure').value;
    $('pressure').value=name==='fold'?pressPressure:bladePressure;
    tool = name;
    for (const b of document.querySelectorAll('[data-tool]'))
        b.classList.toggle('selected',b.dataset.tool===tool);
    canvas.classList.toggle('tool',tool!=='move');
    $('settings').hidden = tool==='move';
    $('tip').textContent = {
        move:'Scroll or pinch to zoom. Drag to pan.',
        skim:'Drag across wet paint or tap for a short cut.',
        lay:'Drag to lay the load. The knife keeps any paint left on it.',
        fold:'Drag a rectangle over wet paint. Press Esc to cancel.',
        paint:'Draw a pull with the filbert. Right-drag to pan.'
    }[tool];
    settings();
}
let edgeScale=0;
function showEdge(load, amount=null) {
    const charge=amount??load.reduce((s,t)=>s+t[0],0);
    const trace=load.reduce((s,t)=>s+t[1],0);
    $('held').textContent=charge ? volume(charge) : 'Clean';
    $('held').classList.toggle('clean',!charge);
    const plot=$('edge-chart');
    plot.hidden=!charge;
    if (!charge) {
        edgeScale=0;
        return;
    }
    edgeScale=max(edgeScale,...load.map(t=>t[0]),1e-12);
    const ratio=min(2,devicePixelRatio||1), w=plot.clientWidth, h=plot.clientHeight;
    plot.width=w*ratio;
    plot.height=h*ratio;
    const ctx=plot.getContext('2d');
    ctx.scale(ratio,ratio);
    for (let k=0;k<load.length;k++) {
        const left=k*w/load.length, width=w/load.length;
        for (const lane of [0,1]) {
            ctx.fillStyle=lane?'#f3ecdd':'#c28558';
            ctx.fillRect(left,h,max(.5,width-1),-h*load[k][lane]/edgeScale);
        }
    }
    plot.title=volume(charge)+' along the edge'+(state.tube==='paint'?'':', including '+volume(trace)+' '+state.tube);
    plot.setAttribute('aria-label',plot.title);
}

async function showSweep(frames,{points,width}) {
    if (!frames.length) return;
    const id=animation, start=time(), interval=(playing?1250/tempo:300)/frames.length;
    for (const frame of frames) {
        if (id!==animation) break;
        if (frame.rect) {
            const bytes=Uint8Array.from(atob(frame.data),c=>c.charCodeAt(0));
            surface.upload(frame.rect,bytes.buffer);
            surface.rebuild([frame.rect]);
        }
        showEdge(frame.load);
        guide(points,width,frame.index/frames.length);
        paint(true);
        await new Promise(resolve=>setTimeout(resolve,max(0,start+frame.index*interval-time())));
        await nextFrame();
    }
    guide();
}

function ledger() {
    const {knife,tracer,tube,last,ledger:s,changed,saved,fork,revision,echo} = state;
    $('echo').hidden=!echo;
    if (echo) {
        $('echo-title').textContent='Echo  ·  '+format(echo.spacing_um/1000)+' mm apart';
        $('echo-help').textContent='Each touch starts with the same '+volume(echo.initial)+' left after the cuff.';
        $('remaining').textContent='On steel  ·  '+volume(knife)+' oil  ·  '+volume(tracer)+' '+tube;
        $('echo-export').download=saved;
        for (const b of document.querySelectorAll('[data-echo]')) {
            const selected=b.dataset.echo===echo.position;
            b.classList.toggle('selected',selected);
            b.setAttribute('aria-pressed',String(selected));
            b.title=b.dataset.echo==='bare'?'Reopen the saved cuff and blade':
                'A trial on a fork laid '+volume(echo.prediction[b.dataset.echo])+' here.';
        }
    }
    $('compare').disabled = !changed.length;
    $('reveal-controls').hidden = !state.printed || !scene.reveal;
    $('undo').disabled = !state.edits;
    $('wipe').disabled = !knife;
    $('reopen').disabled = !saved;
    $('saved').textContent = saved ? '↓ '+saved : '';
    $('saved').download = saved || '';
    $('branch').textContent = (fork ? 'Fork' : 'Original') + ' · '+revision;
    showEdge(state.load,knife);
    $('last').textContent = last?.op==='fold' ? volume(last.to_target)+' ⇄ '+volume(last.to_source) : last ? (last.op==='skim'?'Lifted ':'Laid ')+volume(last.volume) : '';
    const items = [
        [tube+' on knife',tracer],['Wet panel',s.wet],['Dry panel',s.dry],
        ['All tools',s.held],['Wiped',s.wiped],['Missed',s.missed],['Supplied',s.supplied],
        ['Balance error',s.balance_error],
    ];
    if (last?.op==='fold') items.unshift(['To print',last.to_target],['Returned',last.to_source],
                                        ['Squeezed',last.squeezed],['Drawn',last.drawn]);
    $('ledger').replaceChildren();
    for (const [label,x] of items) {
        const term = document.createElement('dt'), amount = document.createElement('dd');
        term.textContent = label;
        amount.textContent = volume(x);
        $('ledger').append(term,amount);
    }
    settings();
}
function syncLamp() {
    $('az-val').textContent = round(wrap(lamp.azimuth))+'°';
    $('el-val').textContent = round(lamp.elevation)+'°';
    $('azimuth').value = wrap(lamp.azimuth);
    $('elevation').value = lamp.elevation;
    for (const b of document.querySelectorAll('[data-mode]'))
        b.classList.toggle('selected', Number(b.dataset.mode)===mode);
}
function scaleBar() {
    const um = camera.pixel*state.pitch;
    const desired = um*min(camera.w*.16,95);
    const order = 10**floor(log10(desired));
    const length = [5,2,1].find(n=>n*order<=desired)*order;
    $('scale').style.width = length/um+'px';
    $('scale').textContent = length>=1000 ? format(length/1000)+' mm' : format(length)+' µm';
    $('zoom').textContent = format(home.pixel/camera.pixel,1)+'×';
}
function resize() {
    const {clientWidth:w,clientHeight:h} = $('stage');
    if (!w || !h) return;
    home = {tilt:0,cx:state.width/2,cy:state.height/2,pixel:max(state.width/w,state.height/h)/.96};
    Object.assign(camera,{w,h});
    if (atHome) Object.assign(camera,home);
    if (state.knife) showEdge(state.load,state.knife);
    paint();
}
let plot, hovering=false, drawn=0;
function profileRule() {
    const rule=$('rule');
    if (!hovering || !plot || !$('profile').open) return rule.removeAttribute('d');
    const points=[];
    for (let i=0;i<=64;i++) {
        const q=plot.start.map((x,k)=>mix(x,plot.end[k],i/64));
        points.push(projectPoint(surface,camera,...q));
    }
    rule.setAttribute('d','M'+points.join(' L'));
}
function profile(moving=false) {
    if (!$('profile').open || (moving && time()-drawn<65)) return;
    drawn=time();
    plot=section(surface,camera,lamp);
    drawSection($('curve'),plot,state.pitch);
    const height = value=>format(value*state.pitch,1);
    $('length').textContent=mm(plot.length/state.scale);
    $('source-line').hidden=!plot.compare;
    $('axis').textContent = height(plot.low)+'–'+height(plot.high)+' µm'+
        (abs(plot.change)>.005?'  ·  Δ '+(plot.change>0?'+':'')+height(plot.change)+' µm':'');
    const shadow=$('shadow-length');
    const lost=round(plot.exposed*state.pitch), gained=round(plot.shaded*state.pitch);
    shadow.hidden=!(lost || gained);
    shadow.textContent=[lost && lost+' µm exposed',gained && gained+' µm shaded'].filter(Boolean).join(' · ');
    profileRule();
}
function showProfile(open) {
    $('profile').open=open;
    profileRule();
    profile();
}
function paint(moving=false) {
    if (!ready) return;
    canvas.setAttribute('aria-busy','true');
    cancelAnimationFrame(refinement);
    clearTimeout(settle);
    scaleBar();
    $('tilt-val').textContent=round(camera.tilt)+'°';
    $('tilt').value=camera.tilt;
    profile(moving);
    guidePrint();
    const fast=moving || (playing && tempo>1.5 && surface.software);
    const settled = !fast && !mode && Object.keys(scene.lamp).every(k=>lamp[k]===scene.lamp[k]);
    surface.begin(camera,lamp,mode,fast,{touring:playing,samples:settled?scene.day_samples:undefined});
    function draw() {
        const more = surface.draw();
        if (more) refinement = requestAnimationFrame(draw);
        else if (!moving) {
            surface.check();
            canvas.setAttribute('aria-busy','false');
        }
    }
    draw();
    if (moving) settle = setTimeout(()=>paint(),150);
}
function local(x,y) {
    const r = canvas.getBoundingClientRect();
    return [x-r.left, y-r.top];
}
function world([u,v]) {
    const {cx,cy,w,h,pixel} = camera;
    return pick(surface,camera,cx+(u-w/2)*pixel,cy+(v-h/2)*pixel).map(x=>x/state.scale);
}
function project([x,y]) {
    return projectPoint(surface,camera,x*state.scale,y*state.scale);
}
function focus(path, factor=1) {
    const [a,b] = path;
    const d = hypot(b[0]-a[0],b[1]-a[1]);
    const field = max(64/state.scale,scene.blade_width*1.85,d*1.8);
    return {tilt:0,cx:(a[0]+b[0])*.5*state.scale, cy:(a[1]+b[1])*.5*state.scale,
            pixel:min(home.pixel,field*state.scale*factor/min(camera.w,camera.h))};
}

function stretch() { return 1/Math.cos(camera.tilt*Math.PI/180); }
function tilt(angle) {
    if (angle && !camera.tilt)
        camera.focus=heightAt(surface,camera.cx,camera.cy,surface.original);
    camera.tilt=angle;
}
function zoom(by,u=camera.w/2,v=camera.h/2) {
    stop();
    atHome=false;
    const pixel = clamp(camera.pixel/by,1/48,home.pixel*1.6);
    camera.cx = clamp(camera.cx+(u-camera.w/2)*(camera.pixel-pixel),0,state.width);
    camera.cy = clamp(camera.cy+(v-camera.h/2)*(camera.pixel-pixel)*stretch(),0,state.height);
    camera.pixel = pixel;
    paint(true);
}
function showOriginal(value) {
    if (!ready || value===surface.original || !state.changed.length) return;
    surface.compare(value);
    $('compare').classList.toggle('selected',value);
    $('branch').textContent = value ? 'Original · '+state.source : 'Fork · '+state.revision;
    if (!playing) caption(value ? 'Original' : '');
    paint();
}

async function edit(op, options={}) {
    showOriginal(false);
    const edge=op==='skim' || op==='lay';
    const frames=edge ? (playing && tempo<=2 ? 20 : 7) : 0;
    const next = await request('api/edit',{
        method:'POST',
        headers:{'Content-Type':'application/json','X-Voice':'edit'},
        body:JSON.stringify({op,version:state.version,frames,...options})
    });
    if (frames) await showSweep(next.observations,options);
    delete next.observations;
    state = next;
    await surface.fetch(state,false);
    ledger();
    if (state.patches.length) paint();
    return next;
}
async function action(op, options) {
    if (lock || state.replay) return;
    stop();
    busy(true);
    try {
        await edit(op,options);
        if (op==='skim' && state.knife) instrument('lay');
        if (op==='skim' && !state.knife) $('tip').textContent='No wet paint met the blade. Try the glint or use the brush.';
        if (op==='lay') instrument('move');
        if (op==='fold') {
            const m=state.last;
            $('tip').textContent=volume(m.to_target)+' across, '+volume(m.to_source)+' back over '+
                format(m.contact_mm2,3)+' mm².';
        }
    } catch(e) { alertError(e); }
    finally { busy(false); }
}
function probe(pt) {
    if (state.replay) return;
    const id = ++probeSeq;
    clearTimeout(probeTimer);
    if (!onPanel(pt)) { $('probe').textContent=''; return; }
    probeTimer = setTimeout(async()=>{
        try {
            const q = 'api/probe?x='+pt[0]+'&y='+pt[1]+(surface.original?'&original=1':'');
            const result = await request(q);
            if (id!==probeSeq) return;
            const readings=[result.color, round(result.height)+' µm high', format(result.wet,1)+' µm wet'];
            if (state.tube!=='paint') readings.push(format(result.tracer,1)+' µm '+state.tube);
            $('probe').textContent = readings.join('  ·  ');
        } catch(e) { if (id===probeSeq) alertError(e); }
    },85);
}

function guide(points=null,width=0,t=1) {
    const path=$('path'), edge=$('edge');
    if (!points) {
        path.removeAttribute('d');
        edge.removeAttribute('d');
        return;
    }
    path.setAttribute('d','M'+points.map(project).join(' L'));
    if (width) {
        const [[x,y],[x1,y1]]=points;
        const u=mix(x,x1,t), v=mix(y,y1,t);
        const scale=.5*width/max(1e-6,hypot(x1-x,y1-y));
        const dx=(y-y1)*scale, dy=(x1-x)*scale;
        edge.setAttribute('d','M'+project([u-dx,v-dy])+' L'+project([u+dx,v+dy]));
    }
}

function stop() {
    animation++;
    if (playing) {
        playing = false;
        guide();
        caption();
    }
}
const stopped = new Error('Stopped');
async function animate(id,duration,fn) {
    const start=time();
    while (true) {
        if (id!==animation) throw stopped;
        const f = min(1,(time()-start)*tempo/max(1,duration));
        fn(f*f*(3-2*f),f);
        if (f===1) return;
        await nextFrame();
    }
}
async function fly(id, target, duration, light=null) {
    const from={...camera}, initial={...lamp};
    const ratio=target.pixel/from.pixel;
    atHome=false;
    await animate(id,duration,(t)=>{
        // Exponential magnification with the target held under its
        // projected point. A straight centre tween would whip past it.
        const s = abs(ratio-1)<1e-6 ? t : (ratio**t-1)/(ratio-1);
        camera.cx=mix(from.cx,target.cx,s);
        camera.cy=mix(from.cy,target.cy,s);
        camera.pixel=from.pixel*ratio**t;
        tilt(mix(from.tilt,target.tilt,t));
        if (light) {
            for (const name of Object.keys(light))
                lamp[name] = t===1 ? light[name] : mix(initial[name]??0,light[name],t);
            syncLamp();
        }
        paint(t<1);
    });
    atHome=target===home;
}
async function move(target, light=null, duration=820) {
    if (lock) return;
    stop();
    const id=animation;
    if (light) mode=0;
    try { await fly(id,target??{...camera},duration,light); }
    catch(e) { if (e!==stopped) alertError(e); }
}
function reverse() {
    move(null,{...lamp,azimuth:lamp.azimuth+180},1300);
}

// A press connects two disjoint panels of the same painting. The native
// solver decides how much crosses the gap in *each* direction.
let sheet=null, placement=null, bladePressure=100, pressPressure=48;
function outline([x,y,w,h],axis,flip=false) {
    const pt=(u,v)=>project([x+w*u,y+h*v]);
    let path='M'+[pt(0,0),pt(1,0),pt(1,1),pt(0,1)].join(' L')+' Z';
    const end=flip ? .82 : .18;
    const a=axis==='x' ? pt(end,.5) : pt(.5,end);
    const b=axis==='x' ? pt(1-end,.5) : pt(.5,1-end);
    const d=Math.atan2(a[1]-b[1],a[0]-b[0]), size=min(8,.3*hypot(a[0]-b[0],a[1]-b[1]));
    const tip=t=>[a[0]-size*Math.cos(d+t),a[1]-size*Math.sin(d+t)];
    return path+' M'+b+' L'+a+' M'+tip(.55)+' L'+a+' L'+tip(-.55);
}
function guidePrint() {
    if (!sheet) return;
    const axis=playing ? scene.print.axis||'y' : $('axis-choice').value;
    $('sheet').setAttribute('d',outline(sheet,axis));
    if (placement) {
        $('target').setAttribute('d',outline([...placement,...sheet.slice(2)],axis,true));
        $('target').classList.toggle('overlap',overlap());
    }
}
function clearPrint() {
    sheet=null;
    placement=null;
    $('sheet').removeAttribute('d');
    $('target').removeAttribute('d');
}
function overlap() {
    return abs(placement[0]-sheet[0])<sheet[2] && abs(placement[1]-sheet[1])<sheet[3];
}
function place([x,y]) {
    placement=[clamp(round(x-sheet[2]/2),0,state.width/state.scale-sheet[2]),
               clamp(round(y-sheet[3]/2),0,state.height/state.scale-sheet[3])];
    guidePrint();
}
function rect(path) {
    const [x,y]=path[0].map(round), [u,v]=path[path.length-1].map(round);
    return [min(x,u),min(y,v),abs(x-u),abs(y-v)];
}
function selectSheet(path) {
    if (!sheet) {
        const box=rect(path);
        if (!box[2] || !box[3]) {
            $('tip').textContent='Drag a rectangle over wet paint.';
            $('sheet').removeAttribute('d');
            return;
        }
        sheet=box;
        $('tip').textContent=mm(sheet[2])+' × '+mm(sheet[3])+'. Tap the centre of a separate area to print.';
        guidePrint();
    } else {
        place(path[path.length-1]);
        if (overlap()) {
            $('tip').textContent='These regions overlap. Choose another centre.';
            return;
        }
        const params={rect:sheet,at:placement,pressure:+$('pressure').value/100,
                      axis:$('axis-choice').value,peel:+$('peel').value};
        clearPrint();
        action('fold',params);
    }
}
function printFocus(receiving) {
    const {rect:[x,y,w,h],at}=scene.print;
    const [a,b]=receiving?at:[x,y];
    return {tilt:0,cx:(a+w/2)*state.scale,cy:(b+h/2)*state.scale,
            pixel:min(home.pixel,max(w/camera.w,h/camera.h)*1.18*state.scale)};
}
async function reveal() {
    if (lock || !state.printed || !scene.reveal) return;
    stop();
    const id=animation, wait=ms=>animate(id,ms,()=>{});
    const {start,end,focus:[x,y]}=scene.reveal;
    const points=[start,end];
    const gap=+$('reveal-depth').value;
    playing=true; busy(true); resize();
    instrument('move');
    try {
        const pose={cx:x*state.scale,cy:y*state.scale,tilt:0,
                    pixel:1.25*scene.blade_width*state.scale/min(camera.w,camera.h)};
        mode=0;
        await fly(id,pose,2600,scene.lamp);
        caption('Wet reflection');
        await wait(1400);
        caption('Skim  ·  '+gap+' µm clearance');
        guide(points,scene.blade_width,0);
        await wait(750);
        await edit('skim',{points,width:scene.blade_width,clearance_um:gap,pressure:1});
        guide();
        caption(volume(state.last.volume)+' lifted');
        await wait(1800);
        await edit('save');
        await edit('reopen');
        showOriginal(false);
        caption('Reopened  ·  Undo to try another depth');
        await wait(1700);
    } catch(e) { if (e!==stopped) alertError(e); }
    finally {
        guide(); caption();
        playing=false; busy(false);
        paint();
    }
}
async function impression() {
    if (lock || !scene.print) return;
    stop();
    const id=animation, wait=ms=>animate(id,ms,()=>{});
    const {rect,at,axis,pressure,gap_um,ms,peel}=scene.print;
    playing=true;
    busy(true);
    resize();
    instrument('move');
    $('probe').textContent='';
    try {
        mode=0;
        await fly(id,home,850,scene.lamp);
        await edit('fork');
        await wait(1000);
        sheet=rect; placement=at;
        guidePrint();
        caption('Face to face');
        await wait(1600);
        caption('Press  ·  '+round((pressure??.48)*100)+'%');
        await wait(450);
        const result=await edit('fold',{rect,at,axis,pressure,gap_um,ms,peel});
        clearPrint();
        caption(volume(result.last.to_target)+' across  ·  '+volume(result.last.to_source)+' back');
        await wait(2400);
        await edit('save');
        await edit('reopen');
        caption('Reopened impression');
        await fly(id,home,2300,scene.rake);
        await fly(id,home,3200,{...scene.rake,azimuth:scene.rake.azimuth+180});
        caption();
        await fly(id,home,1700,scene.lamp);
        showOriginal(true);
        caption('Before contact');
        await wait(1900);
        showOriginal(false);
        caption('After contact');
        await wait(1700);
    } catch(e) { if (e!==stopped) alertError(e); }
    finally {
        clearPrint(); caption();
        playing=false;
        busy(false);
        showOriginal(false);
        paint();
    }
}

// Choosing a route records two physical gestures and a journal bookmark.
// Repetition always starts from the same wet state, including new paint.
let choosing=null;
function routeUI() {
    scene={...state.scene,...state.route};
    $('eye').textContent=state.route?'Source':scene.labels[0];
    $('cuff').textContent=state.route?'Landing':scene.labels[1];
    $('play').querySelector('span').textContent=state.route||scene.custom?'Repeat transfer':'Steal the light';
    $('play').disabled=!!choosing;
    $('play').hidden=!scene.transfer && !state.route;
    $('impression').hidden=!scene.print;
    $('impression').disabled=!!choosing;
    $('choose').textContent=choosing?'Cancel':'Choose two gestures';
    $('export').hidden=!!choosing || !state.route;
    $('reset-route').hidden=!!choosing || !state.route;
}
function endChoice() {
    choosing=null;
    caption();
    guide();
    instrument('move');
    routeUI();
}
function choose() {
    if (lock) return;
    if (choosing) { endChoice(); return; }
    choosing={};
    instrument('skim');
    caption('Drag or tap across a wet mark');
    routeUI();
}
async function record(options) {
    if (!choosing.skim) {
        Object.assign(choosing,{skim:options.points,width:options.width,
                               clearance_um:options.clearance_um,skim_pressure:options.pressure});
        caption('Drag or tap where the paint should go');
        instrument('lay');
        $('width').disabled=true;
        return;
    }
    await action('bookmark',{...choosing,lay:options.points,pressure:options.pressure});
    endChoice();
}

async function tour() {
    if (lock) return;
    stop();
    const id=animation, wait=ms=>animate(id,ms,()=>{});
    const blade = async (op,clearance=scene.clearance_um) => {
        const points = scene[op];
        guide(points,scene.blade_width,0);
        await wait(550);
        const depth=Array.isArray(clearance)?
            format(min(...clearance),1)+'–'+format(max(...clearance),1):format(clearance,1);
        caption(op==='skim'?(clearance?'Skimming at '+depth+' µm':'Skimming'):'Laying down');
        await edit(op,{points,width:scene.blade_width,clearance_um:clearance,
            lean:scene[op+'_lean']??0,
            pressure:op==='lay'?scene.lay_pressure:scene.skim_pressure});
        guide();
        if (id!==animation) throw stopped;
    };
    const profileWasOpen=$('profile').open;
    const tourProfile=window.innerWidth>760 && window.innerHeight>610;
    playing=true;
    busy(true);
    resize();
    instrument('move');
    $('probe').textContent='';
    try {
        mode=0;
        await fly(id,home,760,scene.lamp);
        await edit(state.route?'repeat':'fork');
        if (state.knife) await edit('wipe');
        await wait(1250);
        const eye=focus(scene.skim), cuff=focus(scene.lay);
        await fly(id,eye,4250);
        await wait(500);
        showProfile(tourProfile);
        caption(state.route||scene.custom?'The chosen mark':'The window is paint.');
        await fly(id,eye,2200,scene.rake);
        const tipped={...eye,tilt:scene.tilt};
        if (scene.tilt) {
            caption('Along the surface');
            await fly(id,tipped,1750);
            await wait(650);
        }
        const high=!state.route && scene.first_clearance_um>
            (Array.isArray(scene.clearance_um)?max(...scene.clearance_um):scene.clearance_um);
        if (high) {
            await fly(id,eye,1250,scene.rake);
            caption('Clean blade  ·  '+mm(scene.blade_width));
            await blade('skim',scene.first_clearance_um);
            caption(volume(state.knife)+' from the crest');
            await wait(1650);
        }
        caption('The lamp moves.');
        await fly(id,eye,3150,{...scene.rake,azimuth:scene.rake.azimuth+180});
        await wait(600);
        caption(high?'Lower the same blade':'Clean blade  ·  '+mm(scene.blade_width));
        await blade('skim');
        if (!state.knife) throw Error('No wet paint here. Choose a wet mark, then skim and lay it.');
        const held=state.knife;
        caption(volume(held)+' on the knife');
        await wait(2400);
        await edit('save');
        showProfile(false);
        caption('Saved with the blade loaded');
        await fly(id,focus(scene.skim,3.6),1600,scene.lamp);
        caption();
        await wait(1350);
        await fly(id,home,2700,scene.lamp);
        await edit('reopen');
        if (abs(state.knife-held)>1e-9) throw Error('Charge changed across restart');
        caption('Reopened  ·  '+volume(state.knife)+' still on the knife');
        await wait(1100);
        await fly(id,cuff,2800,scene.rake);
        showProfile(tourProfile);
        caption('Lay the charge');
        await blade('lay');
        caption(volume(state.last.volume)+' laid  ·  '+volume(state.knife)+' retained');
        await wait(2300);
        caption('Turn the lamp');
        await fly(id,cuff,2900,{...scene.rake,azimuth:scene.rake.azimuth+180});
        await wait(1650);
        showProfile(false);
        const relief=(state.route||scene.custom) && !scene.tube;
        caption(relief?'Relief without pigment colour':'Wet '+state.tube+'  ·  0–300 µm');
        mode=relief?2:3; syncLamp(); paint();
        await wait(1200);
        mode=0; syncLamp(); paint();
        caption();
        await fly(id,home,3100,scene.lamp);
        await edit('save',{arm_echo:!state.route});
        await edit('reopen');
        await wait(3100);
        if (state.route) {
            await edit('before');
            caption('Before transfer');
            try { await wait(1900); }
            finally { await edit('reopen'); }
        } else {
            showOriginal(true);
            caption('Original');
            await wait(1900);
            showOriginal(false);
        }
        caption('Reopened fork');
        await wait(1100);
        caption();
        await wait(2300);
    } catch(e) { if (e!==stopped) alertError(e); }
    finally {
        guide(); caption();
        showProfile(profileWasOpen);
        playing=false;
        busy(false);
        showOriginal(false);
        paint();
    }
}

function controls() {
    for (const b of document.querySelectorAll('[data-echo]'))
        b.onclick=()=>{
            const position=b.dataset.echo;
            if (state.echo && state.echo.position!==position) action('echo',{position});
        };
    $('profile').ontoggle = ()=>{ profileRule(); profile(); };
    $('profile').title = 'Through the centre, parallel to the lamp. Blue shows where the surface blocks its central ray. Dashes mark the original. Distances estimate the change in shadow along the section.';
    $('profile').onpointerenter = ()=>{ hovering=true; profileRule(); };
    $('profile').onpointerleave = ()=>{ hovering=false; profileRule(); };
    $('room').onclick = ()=>move(home);
    $('eye').onclick = ()=>move(!scene.transfer&&!state.route?printFocus(false):focus(scene.skim));
    $('cuff').onclick = ()=>move(!scene.transfer&&!state.route?printFocus(true):focus(scene.lay));
    $('zoom-in').onclick = ()=>zoom(1.45);
    $('zoom-out').onclick = ()=>zoom(1/1.45);
    $('full').onclick = ()=>document.body.classList.toggle('focus');
    $('play').onclick = tour;
    $('impression').onclick = impression;
    $('reveal').onclick = reveal;
    $('reveal-depth').oninput = ()=>$('depth-val').textContent=$('reveal-depth').value+' µm';
    $('reveal-depth').value=scene.reveal?.clearance_um??0;
    $('reveal-depth').oninput();
    $('choose').onclick = choose;
    $('reset-route').onclick = async ()=>{
        await action('reset_route');
        routeUI();
    };
    $('stop').onclick = stop;
    $('day').onclick = ()=>move(null,scene.lamp);
    $('graze').onclick = ()=>move(null,scene.rake);
    $('reverse').onclick = reverse;
    $('tilt').oninput = ()=>{
        if (lock) return;
        stop();
        atHome=false;
        tilt(+$('tilt').value);
        paint(true);
    };
    $('compare').onpointerdown = e=>{
        if (lock) return;
        $('compare').setPointerCapture(e.pointerId);
        showOriginal(true);
    };
    $('compare').onlostpointercapture = ()=>showOriginal(false);
    for (const op of ['fork','save','reopen','undo','wipe'])
        $(op).onclick = ()=>action(op);
    for (const name of ['azimuth','elevation']) $(name).oninput = ()=>{
        if (lock) return;
        stop();
        lamp[name] = Number($(name).value);
        if (mode===1 || mode===3) mode=0;
        if (name==='elevation')
            lamp.radius=min(lamp.radius,max(1,lamp.elevation*.6));
        syncLamp();
        paint(true);
    };
    for (const name of ['pressure','width','gap','dirty','peel']) $(name).oninput = settings;
    $('axis-choice').onchange=guidePrint;
    for (const button of document.querySelectorAll('[data-mode]'))
        button.onclick = ()=>{
            stop();
            mode=Number(button.dataset.mode);
            syncLamp(); paint();
        };
    for (const button of document.querySelectorAll('[data-tool]'))
        button.onclick = ()=>{
            if (choosing) endChoice();
            instrument(button.dataset.tool);
        };
    window.onkeydown = e=>{
        if (e.key==='Escape') {
            if (choosing) endChoice();
            if (tool==='fold') instrument('move');
            stop();
            document.body.classList.remove('focus');
            return;
        }
        if (lock || e.target.tagName==='INPUT') return;
        if (e.ctrlKey || e.metaKey) {
            if (e.key==='s' || e.key==='z') {
                e.preventDefault(); action(e.key==='s'?'save':'undo');
            }
            return;
        }
        if (e.code==='Space' && state.changed.length) {
            e.preventDefault();
            showOriginal(true);
        }
        const keys = {'0':'room','1':'eye','2':'cuff','+':'zoom-in','=':'zoom-in','-':'zoom-out',
                      f:'full',r:'reverse'};
        if (keys[e.key]) $(keys[e.key]).click();
    };
    window.onkeyup = e=>{ if (!lock && e.code==='Space') showOriginal(false); };
    window.onblur = ()=>{ if (!lock) showOriginal(false); };

    const pointers=new Map();
    let path=null;
    const midpoint = () => {
        const [[x,y],[u,v]] = pointers.values();
        return {u:(x+u)*.5,v:(y+v)*.5,distance:max(.1,hypot(x-u,y-v))};
    };
    function pan(dx,dy) {
        atHome=false;
        camera.cx=clamp(camera.cx-camera.pixel*dx,0,state.width);
        camera.cy=clamp(camera.cy-camera.pixel*dy*stretch(),0,state.height);
    }
    function motion(pt) {
        if (!onPanel(pt)) return;
        const last=path[path.length-1];
        const distance=hypot(pt[0]-last[0],pt[1]-last[1])*state.scale;
        if (distance<max(.1,camera.pixel*1.2)) return;
        if (tool==='paint') {
            if (path.length>=511) path=path.filter((_,i)=>i%2===0);
            path.push(pt);
        } else path[1]=pt;
    }
    function gesture() {
        if (path.length>=2) return path;
        const key=tool==='lay'?'lay':'skim';
        const [[x0,y0],[x1,y1]]=scene[key];
        const [x,y]=path[0], k=+$('width').value/(2*scene.blade_width);
        return [-k,k].map(sign=>[clamp(x+(x1-x0)*sign,0,state.width/state.scale),
            clamp(y+(y1-y0)*sign,0,state.height/state.scale)]);
    }
    canvas.oncontextmenu=e=>e.preventDefault();
    canvas.onwheel=e=>{
        e.preventDefault();
        if (lock || path) return;
        const delta=e.deltaY*(e.deltaMode?16:1);
        zoom(exp(-clamp(delta*(e.ctrlKey ? .009 : .0023),-.66,.66)),...local(e.clientX,e.clientY));
    };
    canvas.onpointerdown=e=>{
        if (lock || surface.original) return;
        stop();
        canvas.setPointerCapture(e.pointerId);
        const xy=local(e.clientX,e.clientY), pt=world(xy);
        pointers.set(e.pointerId,xy);
        if (pointers.size>1) { path=null; guide(); return; }
        if (tool!=='move' && e.button===0 && onPanel(pt)) {
            path=[pt];
            if (tool==='fold') {
                if (sheet) place(pt);
            } else guide(gesture(),tool==='paint'?0:+$('width').value,0);
        }
    };
    canvas.onpointermove=e=>{
        if (lock) return;
        const xy=local(e.clientX,e.clientY);
        const prev=pointers.get(e.pointerId);
        if (!prev) {
            const pt=world(xy);
            if (tool==='fold' && sheet && onPanel(pt)) place(pt);
            probe(pt);
            return;
        }
        const pinch=pointers.size===2 ? midpoint() : null;
        pointers.set(e.pointerId,xy);
        if (pinch) {
            const now=midpoint();
            pan(now.u-pinch.u,now.v-pinch.v);
            zoom(now.distance/pinch.distance,now.u,now.v);
        } else if (path) {
            motion(world(xy));
            if (tool==='fold') {
                if (sheet) place(path[path.length-1]);
                else $('sheet').setAttribute('d',outline(rect(path),$('axis-choice').value));
            } else guide(gesture(),tool==='paint'?0:+$('width').value);
        } else {
            pan(xy[0]-prev[0],xy[1]-prev[1]);
            paint(true);
        }
    };
    canvas.onpointerup=e=>{
        pointers.delete(e.pointerId);
        if (!path) return;
        motion(world(local(e.clientX,e.clientY)));
        if (tool==='fold') {
            selectSheet(path);
            path=null;
            return;
        }
        const opt = {points:gesture(),width:+$('width').value,pressure:+$('pressure').value/100,
                     clearance_um:+$('gap').value};
        if (tool==='paint') opt.color = $('dirty').checked?null:$('pigment').value;
        path=null; guide();
        if (choosing) record(opt);
        else action(tool,opt);
    };
    canvas.onlostpointercapture=e=>{
        pointers.delete(e.pointerId);
        path=null;
        guide();
    };
    canvas.onpointerleave=()=>{
        probeSeq++;
        $('probe').textContent='';
    };
}

async function waitForOil() {
    document.body.classList.add('replaying');
    $('replay').hidden=false;
    let queued=false;
    const label = $('play').querySelector('span');
    label.textContent='Play when ready';
    $('play').onclick=()=>{
        queued=!queued;
        label.textContent=queued?'Cancel queued tour':'Play when ready';
    };
    for (;;) {
        const {label,count,total}=state.replay;
        $('phase').textContent=total?label+' · '+count.toLocaleString()+' / '+total.toLocaleString():label+'…';
        if (total) $('loaded').value=count/total;
        else $('loaded').removeAttribute('value');
        const now=await request('api/state');
        if (!now.replay) {
            if (!now.verified || now.version!==state.version) {
                $('play').disabled=true;
                $('loaded').hidden=true;
                $('phase').textContent='Material changed. Reload to see the live panel.';
                return;
            }
            // The server has regenerated and compared every byte. No
            // texture replacement or camera reset when the tools unlock.
            state=now;
            break;
        }
        state=now;
        await new Promise(resolve=>setTimeout(resolve,950));
    }
    $('play').onclick=tour;
    $('replay').hidden=true;
    document.body.classList.remove('replaying');
    routeUI();
    ledger();
    if (queued) await tour();
}

async function open() {
    busy(true);
    const [initial, shader] = await Promise.all([
        request('api/state'), fetch('light.frag').then(r=>r.text())
    ]);
    state=initial;
    while (state.opening) {
        const {title,label,count,total} = state.opening;
        if (title) $('title').textContent = title;
        $('opening-text').textContent = total ? label+' · '+count.toLocaleString()+
            ' / '+total.toLocaleString() : label+'…';
        if (total) $('progress').value=count/total;
        else $('progress').removeAttribute('value');
        await new Promise(resolve=>setTimeout(resolve,650));
        state=await request('api/state');
    }
    scene=state.scene;
    lamp={...scene.lamp};
    $('title').textContent = scene.title;
    document.title = scene.title+' · Bristle Paint';
    $('dimensions').textContent = format(state.width*state.pitch/1000)+' × '+
        format(state.height*state.pitch/1000)+' mm  ·  '+format(state.pitch,1)+' µm cells';
    $('width').max=max(75,scene.blade_width);
    $('width').value = scene.blade_width;
    $('gap').value = Array.isArray(scene.clearance_um)?scene.clearance_um[0]:scene.clearance_um;
    routeUI();
    $('tube').textContent = state.tube[0].toUpperCase()+state.tube.slice(1);
    const kind=state.tube==='paint'?'paint':state.tube+' tube';
    $('tube').title = 'Wet '+kind+' thickness. Black is 0 µm, white is 300 µm.';
    $('opening-text').textContent = 'Reading the oil surface…';
    $('progress').value = 0;
    surface = new Surface(canvas,shader,state);
    await surface.fetch(state,true,f=>{
        $('progress').value=f;
        if (f===1) $('opening-text').textContent='Lighting the panel…';
    });
    controls();
    ledger(); syncLamp();
    ready=true;
    resize();
    new ResizeObserver(resize).observe($('stage'));
    $('opening').hidden=true;
    busy(false);
    if (state.replay) await waitForOil();
}
open().catch(e=>{
    $('opening').hidden=true;
    alertError(e);
    clearTimeout(failure);
});
