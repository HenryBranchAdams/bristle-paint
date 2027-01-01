#version 300 es
// Port of impasto_relief.hpp and impasto_light.hpp with a tilting eye.
// Grid coordinates start at the top-left cell centre. No view-dependent
// state enters the material textures or the shadow acceleration structure.
precision highp float;
precision highp int;
precision highp sampler2D;
out vec4 outColor;
uniform sampler2D heights, paint, white, sky, bounds, film;
uniform vec2 panel, screen, centre, span, jitter;
uniform vec3 wi, view;
uniform float exposure, ceiling, floorZ, focus, fill, gloss, intensity;
uniform int mode;
uniform bool floating;

float sq(float x) { return x*x; }
float fifth(float x) { return sq(sq(x))*x; }
vec3 pigment(ivec2 i) {
    vec3 c = texelFetch(paint, i, 0).rgb;
    return c*c;
}
bool outside(vec2 p) {
    return any(lessThan(p, vec2(0.0))) || any(greaterThanEqual(p, panel));
}

#ifdef SKY
// Eight horizon directions. Unroll the eight irregular distances to avoid
// dynamic texture indices on software GPUs. A tap outside the panel never
// wins. Keep the nearest point when two slopes are exactly equal.
void main() {
    const ivec2 dirs[8] = ivec2[8](
        ivec2(1, 0), ivec2(1, 1), ivec2(0, 1), ivec2(-1, 1),
        ivec2(-1, 0), ivec2(-1, -1), ivec2(0, -1), ivec2(1, -1));
    ivec2 i = ivec2(gl_FragCoord.xy);
    float g = texelFetch(heights, i, 0).r;
    float block = 0.;
    vec3 bounce = vec3(0.);
    ivec2 reach0=min(i,ivec2(61)), reach1=min(ivec2(panel)-i-1,ivec2(61));
    for (int k=0;k<8;k++) {
        ivec2 d=dirs[k];
        ivec2 available=ivec2(d.x==0?61:(d.x<0?reach0.x:reach1.x),
                              d.y==0?61:(d.y<0?reach0.y:reach1.y));
        int reach=min(available.x,available.y);
        float slope=0.;
        int offset=0;
#define CHECK(n) { float delta=texelFetch(heights,i+n*d,0).r-g; \
    bool better=n<=reach && delta>slope*float(n); \
    slope=better?delta/float(n):slope; offset=better?n:offset; }
        CHECK(1) CHECK(2) CHECK(4) CHECK(7) CHECK(12) CHECK(21) CHECK(36) CHECK(61)
#undef CHECK
        float q=sq(slope)/(sq(slope)+float(1+(k%2)));
        block+=q;
        bounce+=pigment(i+offset*d)*q;
    }
    outColor=vec4(bounce*(.62/8.),1.-block/8.);
}
#endif

#ifdef RELIEF
vec4 weights(float u) {
    float i = 1.-u;
    return vec4(i*i*i, 4.-6.*u*u+3.*u*u*u, 4.-6.*i*i+3.*i*i*i, u*u*u)/6.;
}
vec4 derivative(float u) {
    float i = 1.-u;
    return vec4(-.5*i*i, 1.5*u*u-2.*u, 2.*i-1.5*i*i, .5*u*u);
}
float cell(ivec2 p) {
    // Mirror two ghost cells to preserve the integral along panel edges.
    ivec2 i = min(2*ivec2(panel)-p-1, max(p, -p-1));
    return texelFetch(heights, i, 0).r;
}
float evaluate(vec2 p, out vec3 normal) {
    vec2 f = fract(p);
    vec4 u = weights(f.x), v = weights(f.y), dx = derivative(f.x);
    vec4 row, slope;
    for (int k = 0; k < 4; k++) {
        ivec2 i = ivec2(floor(p)) + ivec2(-1, k-1);
        vec4 a = vec4(cell(i), cell(i+ivec2(1,0)), cell(i+ivec2(2,0)), cell(i+ivec2(3,0)));
        row[k] = dot(u, a);
        slope[k] = dot(dx, a);
    }
    normal = normalize(vec3(-dot(v, slope), -dot(derivative(f.y), row), 1.));
    return dot(v, row);
}
float heightAt(vec2 p) {
#ifdef FLOAT_LINEAR
    // Group four positive spline coefficients into two linear taps.
    vec4 u = weights(fract(p.x)), v = weights(fract(p.y));
    vec2 a = vec2(u.x+u.y, v.x+v.y), b = vec2(u.z+u.w, v.z+v.w);
    vec2 low = (floor(p)-.5 + vec2(u.y,v.y)/a)/panel;
    vec2 high = (floor(p)+1.5 + vec2(u.w,v.w)/b)/panel;
    return mix(mix(textureLod(heights, low, 0.).r, textureLod(heights, vec2(high.x, low.y), 0.).r, b.x),
               mix(textureLod(heights, vec2(low.x, high.y), 0.).r, textureLod(heights, high, 0.).r, b.x), b.y);
#else
    vec3 n;
    return evaluate(p,n);
#endif
}

float skipBlocks(vec3 p, vec2 inv) {
    float size = 8.;
    float top = 0.;
    float safe = 0.;
    for (int level = 0; level < 7; level++) {
        vec2 b = floor(p.xy/size);
        float upper = texelFetch(bounds, ivec2(b.x, b.y+top), 0).r;
        if (p.z <= upper) break;
        vec2 run = ((b+step(vec2(0), inv))*size-p.xy)*inv;
        safe = max(safe, min(run.x, run.y));
        if (size >= max(panel.x, panel.y)) break;
        top += ceil(panel.y/size);
        size *= 4.;
    }
    return safe;
}
bool visible(vec3 p) {
    vec3 delta = wi/max(1.e-7, max(abs(wi.x), abs(wi.y)));
    p += .62*delta;
    if (p.z >= ceiling) return true;
    vec2 inv = (2.*step(vec2(0),delta.xy)-1.)/max(abs(delta.xy), vec2(1.e-9));
    // Every bound includes the support of the B-spline, even for a
    // blocker outside the viewport. No screen-space occlusion shortcut.
    while (p.z < ceiling && !outside(p.xy)) {
        float jump = skipBlocks(p, inv);
        if (jump > .84) p += delta*(jump+.001);
        else {
            if (heightAt(p.xy-.5) > p.z+.002) return false;
            p += .84*delta;
        }
    }
    return true;
}

// Orthographic eye, bearing 90 degrees. Start at the top of the paint
// slab and march towards the panel. The first crossing hides the rest.
float skipRows(vec3 p,float fall) {
    float size=8., top=0., safe=0.;
    for (int level=0;level<7;level++) {
        vec2 b=floor(p.xy/size);
        float upper=texelFetch(bounds,ivec2(b.x,b.y+top),0).r;
        if (p.z<=upper) break;
        safe=max(safe,min(p.y-b.y*size,(p.z-upper)/fall));
        if (size>=max(panel.x,panel.y)) break;
        top+=ceil(panel.y/size);
        size*=4.;
    }
    return safe;
}
bool hit(inout vec2 p) {
    if (view.y<1.e-5) return !outside(p);
    if (p.x<0. || p.x>=panel.x) return false;
    float fall=view.z/view.y;
    float initial=centre.y+(p.y-centre.y)/view.z+(ceiling-focus)/fall;
    float start=max(0.,initial-panel.y);
    float end=min(initial,(ceiling-floorZ+.002)/fall);
    if (end<start) return false;
    float lo=start, t=start;
    while (t<=end+.43) {
        float u=min(t,end);
        vec3 q=vec3(p.x,clamp(initial-u,0.,panel.y-.001),ceiling-u*fall);
        if (q.z<=heightAt(q.xy-.5)) {
            if (t==start && start>0.) return false;
            float hi=u;
            for (int k=0;k<12 && hi-lo>.0004;k++) {
                float mid=.5*(hi+lo);
                float h=heightAt(vec2(p.x,clamp(initial-mid,0.,panel.y))-.5);
                if (ceiling-mid*fall<=h) hi=mid;
                else lo=mid;
            }
            p.y=initial-hi;
            return !outside(p);
        }
        if (t>=end) break;
        lo=t;
        t=min(end,t+max(.42,skipRows(q,fall)));
    }
    return false;
}

// Decode before interpolation so a dark and a light pigment meet in
// linear reflectance, just as they do on the native optical bench.
vec4 field(ivec2 i) {
    vec4 value=texelFetch(paint,clamp(i,ivec2(0),ivec2(panel)-1),0);
    value.rgb*=value.rgb;
    return value;
}
vec4 interpolate(vec2 p) {
    ivec2 i=ivec2(floor(p));
    vec2 f=fract(p);
    return mix(mix(field(i),field(i+ivec2(1,0)),f.x),
               mix(field(i+ivec2(0,1)),field(i+ivec2(1,1)),f.x),f.y);
}
vec3 shade(vec2 p, vec4 c) {
    vec3 n;
    float h = evaluate(p-.5, n);
    float nv = max(.0001,dot(n,view)), nl = dot(n,wi), a2 = sq(c.a);
    float gv = sqrt(a2+(1.-a2)*sq(nv));
    float diffuse = 0., specular = 0.;
    if (nl > 0. && visible(vec3(p,h))) {
        diffuse = nl*(1.-fifth(1.-nl));
        vec3 halfway = normalize(wi+view);
        float f = .038+.962*fifth(1.-clamp(dot(view,halfway),0.,1.));
        float nh = clamp(dot(n,halfway),0.,1.);
        float d = a2 / sq(1.-(1.-a2)*sq(nh));
        float g = sqrt(a2+(1.-a2)*sq(nl));
        specular = .5*d*f*nl/(gv*nl+g*nv);
    }
    vec4 hemi = textureLod(sky,p/panel,0.);
    vec3 ambient = fill*((.65+.35*n.z)*hemi.a+hemi.rgb);
    float edge = fifth(1.-min(gv,1.));
    vec3 color = c.rgb*(diffuse*intensity+ambient)*(1.-edge);
    float window = smoothstep(-.35,.45,2.*nv*n.z-view.z);
    vec3 reflection = ambient*mix(.31,1.,window)*(.038+.962*edge);
    return color+gloss*(specular*intensity+reflection);
}

void main() {
    vec2 p = centre + ((gl_FragCoord.xy+jitter)/screen-.5)*span;
    vec3 color;
    if (!hit(p)) { outColor=vec4(0.); return; }
    else if (mode == 3) {
        float v = textureLod(white,p/panel,0.).r;
        color = vec3(sq(v));
    } else {
        vec4 c = interpolate(p-.5);
        if (mode == 2) c.rgb = vec3(.42);
        color = (mode == 1) ? c.rgb : shade(p,c);
    }
    outColor = vec4(floating ? color : color*.5, 1.);
}
#endif

#ifdef PRINT
vec3 printColor(vec3 x) {
    x *= exp2(exposure);
    if (mode == 0 || mode == 2)
        x = mix(x, 1.-(.22*.22)/max(vec3(.22), x-.56), greaterThan(x, vec3(.78)));
    x = clamp(x, 0., 1.);
    return mix(12.92*x, 1.055*pow(x,vec3(1./2.4))-.055, greaterThan(x,vec3(.0031308)));
}
void main() {
    vec2 uv = gl_FragCoord.xy/screen;
    uv.y = 1.-uv.y;
    vec4 q = texture(film,uv);
    vec3 x = q.rgb / max(.0001,q.a);
    outColor = vec4(printColor(floating ? x : x*2.)*q.a,q.a);
}
#endif
