// A display cache of one live panel. Lamp and camera choices never call
// the simulation. Original/current comparisons only re-upload edited cells.
const {cos, sin, sqrt, floor, ceil, min, max, PI} = Math;

function program(gl, fragment, defines) {
    const id = gl.createProgram();
    function compile(type, source) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS))
            throw Error(gl.getShaderInfoLog(shader));
        gl.attachShader(id, shader);
        gl.deleteShader(shader);
    }
    compile(gl.VERTEX_SHADER, `#version 300 es
        void main() {
            gl_Position = vec4(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1., 0., 1.);
        }`);
    compile(gl.FRAGMENT_SHADER, fragment.replace('\n', '\n'+defines+'\n'));
    gl.linkProgram(id);
    if (!gl.getProgramParameter(id, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(id));
    const uniform = {};
    for (let i=0; i<gl.getProgramParameter(id, gl.ACTIVE_UNIFORMS); i++) {
        const {name, type} = gl.getActiveUniform(id, i);
        const f = type === gl.FLOAT ? gl.uniform1f : type === gl.FLOAT_VEC2 ? gl.uniform2fv :
                  type === gl.FLOAT_VEC3 ? gl.uniform3fv : gl.uniform1i;
        uniform[name] = f.bind(gl, gl.getUniformLocation(id, name));
    }
    return value => {
        gl.useProgram(id);
        for (const [k,set] of Object.entries(uniform)) set(value[k]);
    };
}

// Max-height hierarchy for visibility. Unlike a mipmap, the bound on a
// block includes two neighbouring samples around *every* side of it.
export class Bounds {
    constructor(w,h) {
        this.w = w;
        this.h = h;
        this.nx = ceil(w/8);
        this.ny = 0;
        this.levels = [];
        this.z = new Float32Array(w*h);
        this.floor=0;
        for (let step = 8;; step*=4) {
            const rows = ceil(h/step);
            this.levels.push({top:this.ny, step, rows, cols:ceil(w/step)});
            this.ny += rows;
            if (step >= max(w,h)) break;
        }
        this.blocks = new Float32Array(this.nx*this.ny);
    }
    patch([x,y,w,h], z) {
        // Keeping any old minimum is conservative after a change.
        let low=this.floor;
        for (let i=0;i<z.length;i++) low=min(low,z[i]);
        this.floor=low;
        for (let j=0;j<h;j++)
            this.z.set(z.subarray(j*w,(j+1)*w), (j+y)*this.w+x);
    }
    build([x,y,w,h]) {
        const {nx,blocks} = this;
        let field = this.z, stride=this.w, base=0, rows=this.h, cols=this.w;
        for (const {top,step} of this.levels) {
            const halo = top ? 0 : 2, edge = top ? 4 : 8;
            const endX = ceil(min(this.w,x+w+2)/step);
            const endY = ceil(min(this.h,y+h+2)/step);
            for (let j=max(0,floor((y-2)/step)); j<endY; ++j) {
                const last = min(rows, (j+1)*edge+halo);
                for (let i=max(0,floor((x-2)/step)); i<endX; ++i) {
                    const right = min(cols,(i+1)*edge+halo), left = max(0,i*edge-halo);
                    let upper = -Infinity;
                    for (let b=max(0,j*edge-halo); b<last; b++) {
                        const row = (b+base)*stride;
                        for (let k=row+left; k<row+right; ++k) upper = max(upper,field[k]);
                    }
                    blocks[(j+top)*nx+i] = upper;
                }
            }
            field = blocks;
            stride = nx;
            base = top;
            rows = ceil(this.h/step);
            cols = ceil(this.w/step);
        }
        this.ceiling = blocks[(this.ny-1)*nx];
    }
}

function directional(az,el) {
    return [cos(az)*cos(el),sin(az)*cos(el),sin(el)];
}

// Same area source and normalization as Plate.pixels. Accumulate in linear
// radiance, spreading both lamp and sensor samples over successive frames.
function lampRays(lamp,n) {
    const rad = PI/180;
    const az = lamp.azimuth*rad, el = lamp.elevation*rad;
    const l = directional(az,el), a=directional(az+PI/2,0), b=directional(az,el+PI/2);
    const rays = [];
    for (let j=0;j<n;j++) {
        const c = 1-(1-cos(lamp.radius*rad))*(n===1 ? 0 : (j+.5)/n);
        const r = sqrt(max(0,1-c*c)), t = j*2.39996323;
        const wi = l.map((x,i)=>x*c+a[i]*r*cos(t)+b[i]*r*sin(t));
        if (wi[2] > 0) rays.push(wi);
    }
    const intensity = (1-lamp.fill)*rays.length/rays.reduce((sum,r)=>sum+r[2],0);
    return {rays,intensity};
}

// A dirty rectangle may be a diagonal pull running from corner to corner.
// Retain only tiles with actual differences. Repeated passes on a wet edge
// replace their display patch instead of appending another panel-sized copy.
const tile = 64;

function cover(rects,[w,h],limit) {
    const rows=new Map(), result=[];
    for (const [x,y,r,s] of rects) {
        for (let j=floor(y/tile)*tile;j<y+s;j+=tile) {
            if (!rows.has(j)) rows.set(j,new Set());
            for (let i=floor(x/tile)*tile;i<x+r;i+=tile) rows.get(j).add(i);
        }
    }
    const last=new Map();
    for (const j of [...rows.keys()].sort((a,b)=>a-b)) {
        const cols=[...rows.get(j)].sort((a,b)=>a-b);
        for (let k=0;k<cols.length;k++) {
            const x=cols[k], height=min(h-j,tile);
            while (cols[k+1]===cols[k]+tile) k++;
            const width=min(w,cols[k]+tile)-x;
            const old=last.get(x);
            if (old && old[2]===width && old[1]+old[3]===j && width*(old[3]+height)<=limit)
                old[3]+=height;
            else {
                const rect=[x,j,width,height];
                last.set(x,rect);
                result.push(rect);
            }
        }
    }
    return result;
}

function extract(buffer,r,t) {
    const [x,y,w,h]=r, [i,j,m,n]=t;
    if (m===w && n===h) return buffer;
    const src=new Uint8Array(buffer), out=new Uint8Array(m*n*9);
    for (let row=0;row<n;row++) {
        const k=(row+j-y)*w+i-x;
        out.set(src.subarray(k*4,(k+m)*4),row*m*4);
        out.set(src.subarray((k+w*h)*4,(k+w*h+m)*4),(row*m+m*n)*4);
        out.set(src.subarray(k+w*h*8,k+w*h*8+m),row*m+m*n*8);
    }
    return out.buffer;
}
function differs(before,after) {
    const a=new Uint8Array(before), b=new Uint8Array(after);
    for (let i=0;i<a.length;i++) if (a[i]!==b[i]) return true;
    return false;
}

export class Surface {
    constructor(canvas, shader, state) {
        const {width:w,height:h} = state;
        this.canvas = canvas;
        const gl = this.gl = canvas.getContext('webgl2', {
            antialias:false, depth:false, stencil:false, preserveDrawingBuffer:true,
        });
        if (!gl) throw Error('A WebGL 2 browser is needed to light this panel.');
        if (max(w,h)>gl.getParameter(gl.MAX_TEXTURE_SIZE))
            throw Error('The panel exceeds this device’s maximum texture size.');
        const ext = gl.getExtension('WEBGL_debug_renderer_info');
        this.software = ext && /SwiftShader|llvmpipe|software/i.test(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL));
        const linear = !!gl.getExtension('OES_texture_float_linear');
        const floating = !!gl.getExtension('EXT_color_buffer_float');
        this.prepare = program(gl, shader, '#define SKY');
        this.expose = program(gl, shader, '#define RELIEF'+(linear?'\n#define FLOAT_LINEAR':''));
        this.print = program(gl, shader, '#define PRINT');
        this.cache = new Bounds(w,h);
        this.args = {panel:[w,h], floating};
        const textures = this.tex = {};
        let unit = 0;
        const texture = (name, internal, filter, tw=w, th=h, wrap=gl.CLAMP_TO_EDGE) => {
            this.args[name] = unit;
            gl.activeTexture(gl.TEXTURE0+(unit++));
            textures[name] = gl.createTexture();
            gl.bindTexture(gl.TEXTURE_2D,textures[name]);
            gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,filter);
            gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,filter);
            gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,wrap);
            gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,wrap);
            if (internal) gl.texStorage2D(gl.TEXTURE_2D,1,internal,tw,th);
        };
        gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
        texture('heights',gl.R32F,linear?gl.LINEAR:gl.NEAREST,w,h,gl.MIRRORED_REPEAT);
        texture('paint',gl.RGBA8,gl.LINEAR);
        texture('white',gl.R8,gl.LINEAR);
        texture('bounds',gl.R32F,gl.NEAREST,this.cache.nx,this.cache.ny);
        texture('sky',gl.RGBA8,gl.LINEAR);
        texture('film',null,gl.LINEAR);
        this.target = gl.createFramebuffer();
        this.comparisons = new Map();
        this.whole = [0,0,w,h];
        this.original = false;
        this.check();
    }
    check() {
        const err = this.gl.getError();
        if (err) throw Error('GPU error '+err+' while drawing the panel');
    }
    attach(name,w,h) {
        const gl = this.gl;
        gl.bindFramebuffer(gl.FRAMEBUFFER,name ? this.target : null);
        if (name) {
            gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,this.tex[name],0);
            if (gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)
                throw Error('The GPU could not reserve enough memory to light this panel.');
        }
        gl.viewport(0,0,w,h);
    }
    upload(rect,buffer) {
        const gl = this.gl;
        const n = rect[2]*rect[3];
        if (buffer.byteLength!==9*n) throw Error('Incomplete material patch');
        const z = new Float32Array(buffer,0,n);
        gl.activeTexture(gl.TEXTURE0+this.args.heights);
        gl.texSubImage2D(gl.TEXTURE_2D,0,...rect,gl.RED,gl.FLOAT,z);
        gl.activeTexture(gl.TEXTURE0+this.args.paint);
        gl.texSubImage2D(gl.TEXTURE_2D,0,...rect,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(buffer,4*n,4*n));
        gl.activeTexture(gl.TEXTURE0+this.args.white);
        gl.texSubImage2D(gl.TEXTURE_2D,0,...rect,gl.RED,gl.UNSIGNED_BYTE,new Uint8Array(buffer,8*n,n));
        this.cache.patch(rect,z);
    }
    rebuild(rects, sky=true) {
        if (!rects.length) return;
        const gl = this.gl, {nx,ny,blocks} = this.cache;
        for (const rect of rects) this.cache.build(rect);
        this.args.ceiling = this.cache.ceiling;
        this.args.floorZ = this.cache.floor;
        gl.activeTexture(gl.TEXTURE0+this.args.bounds);
        gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,nx,ny,gl.RED,gl.FLOAT,blocks);
        if (sky) this.illuminate(rects,61);
        this.check();
    }
    illuminate(rects,halo) {
        const gl=this.gl;
        this.attach('sky',...this.args.panel);
        gl.disable(gl.BLEND);
        this.prepare(this.args);
        gl.enable(gl.SCISSOR_TEST);
        for (const [x,y,w,h] of rects) {
            gl.scissor(x-halo,y-halo,w+2*halo,h+2*halo);
            gl.drawArrays(gl.TRIANGLES,0,3);
        }
        gl.disable(gl.SCISSOR_TEST);
        this.check();
    }
    compare(original) {
        if (this.original===original) return;
        const rects = [];
        for (const patch of this.comparisons.values()) {
            this.upload(patch.rect, original ? patch.before : patch.after);
            rects.push(patch.rect);
        }
        this.rebuild(cover(rects,this.args.panel,Infinity));
        this.original = original;
    }
    cell(i,j,original) {
        const {z,w,h}=this.cache;
        i=min(2*w-i-1,max(i,-i-1));
        j=min(2*h-j-1,max(j,-j-1));
        if (original!==this.original) {
            const x=floor(i/tile)*tile, y=floor(j/tile)*tile;
            const data=this.comparisons.get(y*w+x);
            if (data) return (original ? data.oldZ : data.newZ)[(j-y)*data.rect[2]+i-x];
        }
        return z[j*w+i];
    }
    async remember(rect,after,read) {
        const [x,y,w,h]=rect;
        let source;
        for (let j=y;j<y+h;j+=tile) {
            for (let i=x;i<x+w;i+=tile) {
                const key=j*this.cache.w+i;
                const part=[i,j,min(tile,x+w-i),min(tile,y+h-j)];
                const prior=this.comparisons.get(key);
                if (!prior && !source) source=await read(rect,true);
                const before=prior ? prior.before : extract(source,rect,part);
                const now=extract(after,rect,part);
                if (differs(before,now)) {
                    const n=part[2]*part[3];
                    this.comparisons.set(key,{rect:part, before, after:now,
                        oldZ:new Float32Array(before,0,n), newZ:new Float32Array(now,0,n)});
                } else this.comparisons.delete(key);
            }
        }
    }
    // Use y bands solely to cap HTTP and transient decode memory.
    async fetch(state,initial,progress) {
        const read = async (rect,original) => {
            const url = 'api/material?rect='+rect.join(',')+'&version='+state.version+
                (original?'&original=1':'')+(state.replay?'&field=1':'');
            const res = await fetch(url);
            if (!res.ok) throw Error((await res.json()).error);
            return res.arrayBuffer();
        };
        if (initial) {
            const {width:w,height:h} = state;
            const chunk = floor(state.max_cells/w);
            let rows = 0, lit = 0;
            const band = async y => {
                const rect = [0,y,w,min(chunk,h-y)];
                this.upload(rect,await read(rect,false));
                rows+=rect[3];
                progress(rows/h);
            };
            // While the next bands travel, integrate the sky over the
            // rows with complete horizon support, never a clipped edge.
            for (let y=0;y<h;y+=2*chunk) {
                await Promise.all(y+chunk<h?[band(y),band(y+chunk)]:[band(y)]);
                const end = rows===h?h:max(0,rows-61);
                if (end>lit) {
                    this.illuminate([[0,lit,w,end-lit]],0);
                    this.gl.flush();
                    lit=end;
                }
            }
        }
        const patches = initial ? state.changed.filter(Boolean) : state.patches;
        const rects = cover(patches,this.args.panel,state.max_cells);
        for (const rect of rects) {
            const after=await read(rect,false);
            if (state.changed.length) await this.remember(rect,after,read);
            this.upload(rect,after);
        }
        if (!state.changed.length) this.comparisons.clear();
        this.rebuild(initial?[this.whole]:rects,!initial);
        if (initial) {
            // Finish the one-time sky calculation while the opening status
            // is still visible. Avoid a blank first frame on software GPUs.
            const gl=this.gl;
            const done=gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);
            gl.flush();
            while (gl.clientWaitSync(done,0,0)===gl.TIMEOUT_EXPIRED)
                await new Promise(resolve=>setTimeout(resolve,24));
            gl.deleteSync(done);
        }
    }
    begin(camera, lamp, mode, moving, quality={}) {
        const gl = this.gl;
        const {w,h,pixel,cx,cy} = camera;
        const budget = this.software ? (moving ? (camera.tilt ? 54000 : 92000)
            : (quality.touring ? 380000 : 1200000)) : (moving ? 1050000 : 4100000);
        const ratio = min(devicePixelRatio||1,sqrt(budget/(w*h)));
        const width=max(1,Math.round(w*ratio)), height=max(1,Math.round(h*ratio));
        if (this.canvas.width!==width || this.canvas.height!==height || !this.started) {
            this.canvas.width = width;
            this.canvas.height = height;
            gl.activeTexture(gl.TEXTURE0+this.args.film);
            gl.texImage2D(gl.TEXTURE_2D,0,this.args.floating?gl.RGBA16F:gl.RGBA8,width,height,0,
                gl.RGBA,this.args.floating?gl.HALF_FLOAT:gl.UNSIGNED_BYTE,null);
            this.started = true;
        }
        const n = quality.samples ?? (moving || mode===1 || mode===3 ? 1 : 9);
        const {rays,intensity} = lampRays(lamp,n);
        this.rays = rays;
        // Stratify the sensor and the angular light source together.
        // Complete whole disks even when additional pixel samples are needed.
        this.aa = quality.aa ?? (moving || pixel/ratio<=1 ? 1 :
            (!this.software && pixel/ratio>3 ? 6 : 3));
        this.count = ceil(this.aa*this.aa/rays.length)*rays.length;
        this.index = 0;
        const angle=(camera.tilt||0)*PI/180;
        Object.assign(this.args,{...lamp, mode, intensity, centre:[cx,cy],
            view:[0,sin(angle),cos(angle)], focus:camera.focus??0,
            screen:[width,height], span:[w*pixel,h*pixel]});
        if (mode===3) this.args.exposure = 0;
    }
    draw() {
        const gl = this.gl;
        const j = this.index, n = this.aa, u = this.args;
        if (j>=this.count) return false;
        this.attach('film',...u.screen);
        u.wi = this.rays[j % this.rays.length];
        gl.blendColor(0,0,0,1/(j+1));
        const k=n===3 ? [4,0,8,2,6,5,7,3,1][j%9] : j;
        u.jitter = n===1 ? [0,0] :
            [(k%n+.5)/n-.5, (floor(k/n)%n+.5)/n-.5];
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.CONSTANT_ALPHA,gl.ONE_MINUS_CONSTANT_ALPHA);
        this.expose(u);
        gl.drawArrays(gl.TRIANGLES,0,3);
        this.attach(null,...u.screen);
        gl.disable(gl.BLEND);
        this.print(u);
        gl.drawArrays(gl.TRIANGLES,0,3);
        this.index++;
        return this.index < this.count;
    }
}
