// Section through the optical axis, parallel to the lamp. Distances and
// elevations in this file are in material cells until the final labels.
const {min,max,floor,ceil,sin,cos,tan,abs,PI} = Math;

function spline(t) {
    const r = 1-t;
    return [r*r*r/6,(4-6*t*t+3*t*t*t)/6,(4-6*r*r+3*r*r*r)/6,t*t*t/6];
}
export function heightAt(surface,x,y,original) {
    const i=floor(x-.5), j=floor(y-.5), u=spline(x-.5-i), v=spline(y-.5-j);
    let z=0;
    for (let a=0;a<4;a++)
        for (let b=0;b<4;b++)
            z+=surface.cell(i+b-1,j+a-1,original)*u[b]*v[a];
    return z;
}

function range(x,v,width) {
    if (abs(v)<1e-9) return [-Infinity,Infinity];
    const a=-x/v, b=(width-x)/v;
    return [min(a,b),max(a,b)];
}

export function section(surface,camera,lamp) {
    const {cx,cy,pixel,w,h}=camera, [width,height]=surface.args.panel;
    const angle=lamp.azimuth*PI/180;
    const fromRight=cos(angle)>0, sign=fromRight ? 1 : -1;
    const dx=sign*cos(angle), dy=sign*sin(angle);
    const [left,right]=range(cx,dx,width), [top,bottom]=range(cy,dy,height);
    const span=.47*pixel*min(w/abs(dx),h/abs(dy));
    const a=max(-span,left,top), b=min(span,right,bottom);
    const n=max(256,ceil((b-a)/.42)), step=(b-a)/n;
    const slope=tan(lamp.elevation*PI/180);
    const current=new Float32Array(n+1), source=new Float32Array(n+1);
    let low=Infinity, high=-Infinity, change=0;
    const at=t=>[cx+dx*t,cy+dy*t];
    const read=(t,original)=>heightAt(surface,...at(t),original);
    const compare=surface.comparisons.size>0 && !surface.original;
    for (let i=0;i<=n;i++) {
        const t=a+i*step;
        current[i]=read(t,surface.original);
        source[i]=compare?read(t,true):current[i];
        const delta=current[i]-source[i];
        if (abs(delta)>abs(change)) change=delta;
        low=min(low,current[i],source[i]);
        high=max(high,current[i],source[i]);
    }
    // Project the horizon of the lamp centre. A central ray sees even
    // off-screen ridges. The full rendered oil integrates the area source.
    const outside=fromRight ? min(right,bottom)-b : a-max(left,top);
    const end=fromRight ? b : a;
    function cast(heights,original) {
        const envelope=new Float32Array(n+1);
        let upper=-Infinity;
        // A removed peak may be higher than today's global maximum.
        const ceiling=original && compare ? Infinity : surface.args.ceiling;
        for (let t=.42;t<outside && ceiling-t*slope>low;t+=.42)
            upper=max(upper,read(end+t*sign,original)-t*slope);
        for (let k=0;k<=n;k++) {
            const i=fromRight ? n-k : k;
            upper=max(heights[i],k ? upper-step*slope : upper);
            envelope[i]=upper;
        }
        return envelope;
    }
    const horizon=cast(current,surface.original);
    const previous=compare ? cast(source,true) : horizon;
    let exposed=0, shaded=0;
    if (compare) {
        for (let i=0;i<=n;i++) {
            const before=previous[i]>source[i], now=horizon[i]>current[i];
            if (before===now) continue;
            const ds=(i===0 || i===n) ? step*.5 : step;
            if (before) exposed+=ds;
            else shaded+=ds;
        }
    }
    return {start:at(a),end:at(b),length:b-a,current,source,horizon,previous,
            low,high,change,compare,exposed,shaded};
}

export function drawSection(canvas,data,pitch) {
    const {current,source,horizon,low,high,compare}=data;
    const w=canvas.clientWidth, h=canvas.clientHeight;
    if (!w || !h) return;
    const ratio=min(devicePixelRatio||1,2);
    canvas.width=w*ratio;
    canvas.height=h*ratio;
    const ctx=canvas.getContext('2d');
    ctx.scale(ratio,ratio);
    const n=current.length-1, dy=(h-13)/max(high-low,.05);
    const x=i=>w*i/n;
    const y=z=>h-6-(z-low)*dy;
    function line(plane,reverse=false) {
        for (let i=0;i<=n;i++) {
            const j=reverse?n-i:i;
            ctx.lineTo(x(j),y(plane[j]));
        }
    }
    // Shadow wedge, measured surface and source before the transfer.
    ctx.beginPath();
    line(current);
    line(horizon,true);
    ctx.closePath();
    ctx.fillStyle='#87a9c96b';
    ctx.fill();
    ctx.beginPath();
    line(current);
    ctx.strokeStyle='#e6b589';
    ctx.lineWidth=1.4;
    ctx.stroke();
    if (compare) {
        ctx.beginPath();
        line(source);
        ctx.strokeStyle='#f2eee7aa';
        ctx.setLineDash([3,4]);
        ctx.lineWidth=1;
        ctx.stroke();
        // Draw just the shadow that used to reach past the ridge.
        ctx.beginPath();
        for (let i=0;i<=n;i++) {
            const height=data.previous[i];
            if (height<=source[i]) ctx.moveTo(x(i),y(height));
            else ctx.lineTo(x(i),y(height));
        }
        ctx.strokeStyle='#9ecaf1';
        ctx.stroke();
    }
    const excursion=((high-low)*pitch).toFixed(1);
    canvas.setAttribute('aria-label','Surface elevation range '+excursion+' micrometres');
}

// Inverse projection for picking, including the first visible crossing
// when the nearer lip of a ridge hides paint behind it.
export function pick(surface,camera,x,y) {
    if (!camera.tilt) return [x,y];
    const [width,height]=surface.args.panel;
    if (x<0 || x>=width) return [x,-1];
    const a=camera.tilt*PI/180, fall=1/tan(a);
    const {ceiling,floorZ}=surface.args;
    const from=camera.cy+(y-camera.cy)/cos(a)+(ceiling-camera.focus)/fall;
    const start=max(0,from-height), end=min(from,(ceiling-floorZ+.002)/fall);
    if (end<start) return [x,-1];
    const inside=t=>ceiling-t*fall<=heightAt(surface,x,min(height,max(0,from-t)),surface.original);
    let low=start;
    for (let t=start;;t=min(end,t+.42)) {
        if (inside(t)) {
            if (t===start && start>0) break;
            let high=t;
            for (let k=0;k<12 && high-low>.0004;k++) {
                const mid=(high+low)*.5;
                if (inside(mid)) high=mid;
                else low=mid;
            }
            return [x,from-high];
        }
        if (t>=end) break;
        low=t;
    }
    return [x,-1];
}

// Project a point on the wet surface back into CSS pixels.
export function projectPoint(surface,camera,x,y) {
    const {cx,cy,w,h,pixel,tilt,focus}=camera;
    let offset=y-cy;
    if (tilt) {
        const a=tilt*PI/180;
        const z=heightAt(surface,x,y,surface.original);
        offset=offset*cos(a)-(z-focus)*sin(a);
    }
    return [w/2+(x-cx)/pixel,h/2+offset/pixel];
}
