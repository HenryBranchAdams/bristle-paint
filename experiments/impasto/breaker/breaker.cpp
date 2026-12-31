
#include "surgebank.hpp"
#include <chrono>
using namespace flow;
using namespace std;
struct Particle {
    X p, v;
    float volume, air, time, shine;
};
struct Burst {
    Hierarchy g;
    vector<X> mass, predicted, speed, cell;
    int w, h, d, n, sz, sy;
    Plane bed, pressure, dir, prod;
    float gravity, dx, sigma, blend, ratio;
    vector<bool> solid;
    X gust;
    Burst(int x, int y, int z, float unit, float *terrain)
        : g(x, y, z), mass(g.n), predicted(g.n), speed(g.n), cell(g.n), w(x), h(y), d(z), n(g.n), sz(g.sz),
          sy(g.sy), bed(sz), pressure(n), dir(n), prod(n), gravity(9.81), dx(unit), sigma(.0002f),
          blend(.96f), ratio(480), solid(n) {
        for (int j = 0; j < h + 2; j++)
            for (int i = 0; i < w + 2; i++) {
                int u = clamp(i - 1, 0, w - 1), v = clamp(j - 1, 0, h - 1);
                int m = i + sy * j;
                bed[m] = int(terrain[u + w * v] + .5f);
                for (int k = 0; k <= d + 1; k++)
                    solid[k * sz + m] = k <= bed[m] || k == 0;
            }
    }
    void initial(X flow) {
        gust = flow;
        fill(cell.begin(), cell.end(), gust);
        fill(speed.begin(), speed.end(), X{});
    }
    template <class Op> void kernel(const X &p, Op op) {
        int i = clamp((int)p.u, 0, w), j = clamp((int)p.v, 0, h), k = clamp((int)p.w, 0, d);
        float x = clamp(p.u - i, 0.f, 1.f), y = clamp(p.v - j, 0.f, 1.f), z = clamp(p.w - k, 0.f, 1.f);
        int at = g.at(i, j, k);
        for (int iz = 0; iz < 2; iz++)
            for (int iy = 0; iy < 2; iy++) {
                int a = at + sz * iz + sy * iy;
                float s = (iz ? z : 1 - z) * (iy ? y : 1 - y);
                op(a, s * (1 - x));
                op(a + 1, s * x);
            }
    }
    X sample(X p) {
        X v{};
        kernel(p, [&](int i, float t) { v += cell[i] * t; });
        return v;
    }
    template <class Op> void transfer(X p, Op op) {
        for (int k = 0; k < 3; k++) {
            p[k] += .5f;
            kernel(p, [&](int i, float s) { op(i, k, s); });
            p[k] -= .5f;
        }
    }
    void scatter(Particle *parts, int count) {
        fill(mass.begin(), mass.end(), X{});
        fill(predicted.begin(), predicted.end(), X{});
        for (int j = 0; j < count; ++j) {
            auto &a = parts[j];
            if (a.volume <= 0)
                continue;
            transfer(a.p, [&](int i, int k, float s) {
                if (solid[i] || solid[i - g.offset[k]])
                    return;
                float v = a.volume * s;
                mass[i][k] += v;
                predicted[i][k] += v * a.v[k];
            });
        }
    }
    void advect(float dt) {
        // MUSCL not used here. The bulk water travels with FLIP markers.
        // The air is transported semi-Lagrangian on the same staggered mesh.
        fill(g.f.begin(), g.f.end(), X{});
        for (int z = 1; z <= d + 1; z++)
            for (int y = 1; y <= h + 1; y++)
                for (int x = 1; x <= w + 1; x++) {
                    int i = g.at(x, y, z);
                    X back = X{float(x), float(y), float(z)} - cell[i] * (dt / dx);
                    X wind = sample(back);
                    for (int k = 0; k < 3; k++) {
                        int j = i - g.offset[k];
                        if (solid[i] || solid[j] || (x > w && k != 0) || (y > h && k != 1) ||
                            (z > d && k != 2)) {
                            speed[i][k] = predicted[i][k] = 0;
                            continue;
                        }
                        float raw = mass[i][k];
                        float q = clamp(raw, 0.f, 1.f);
                        float air = (1 - q) / ratio;
                        float wv = raw + air;
                        float density = q + air;
                        float up = wind[k];
                        float mix = (predicted[i][k] + air * up) / wv;
                        g.f[i][k] = 1 / density;
                        predicted[i][k] = mix;
                        speed[i][k] = mix - (k == 2 ? (gravity * dt) * (q / density) : 0);
                    }
                }
    }
    float project(int it, float tolerance, float &error) {
        g.build();
        auto flux = [&](int i) {
            return speed[i].u + speed[i].v + speed[i].w - speed[i + 1].u - speed[i + sy].v - speed[i + sz].w;
        };
        g.cells([&](int i) { g.rhs[i] = flux(i); });
        double denom = inner(g.rhs, g.rhs);
        int cnt = g.solve(pressure, dir, prod, error, it, tolerance);
        g.faces([&](int i) {
            for (int k = 0; k < 3; k++) {
                int j = i - g.offset[k];
                speed[i][k] -= g.f[i][k] * (pressure[i] - pressure[j]);
            }
        });
        // Rebuild velocity for gas backtracing. Interior FLIP uses faces.
        g.cells([&](int i) {
            cell[i] = {.5f * (speed[i].u + speed[i + 1].u), .5f * (speed[i].v + speed[i + sy].v),
                       .5f * (speed[i].w + speed[i + sz].w)};
        });
        double sum = 0;
        g.cells([&](int i) {
            float a = flux(i);
            sum += double(a) * a;
        });
        error = sqrt(sum / max(1.e-15, denom));
        return float(cnt);
    }
    float gather(Particle *parts, int count, float dt) {
        float peak = 0;
        for (int j = 0; j < count; j++) {
            auto &a = parts[j];
            if (a.volume <= 0)
                continue;
            X pic{}, change{};
            float fraction = 0;
            transfer(a.p, [&](int i, int k, float s) {
                pic[k] += s * speed[i][k];
                fraction += s * mass[i][k] / 3;
                change[k] += s * (speed[i][k] - predicted[i][k]);
            });
            float mix = blend;
            X flip = a.v + change;
            // In dilute parcels split off an inertial droplet. It still
            // transfers momentum back on the next step.
            X vel = pic * (1 - mix) + flip * mix;
            float airmass = clamp(1 - fraction / .19f, 0.f, 1.f);
            if (airmass > 0) {
                X gas = sample(a.p);
                X lag = a.v - X{0, 0, gravity * dt};
                X rel = lag - gas;
                float resistance = .75f * .66f / ratio / (.0014f + .012f * fraction);
                X drop = gas + rel * (1 / (1 + resistance * sqrtf(rel.sq()) * dt));
                vel = vel * (1 - airmass) + drop * airmass;
            }
            a.air = fraction;
            float churn = sqrtf(change.sq());
            a.shine = clamp(a.shine * (1 - dt * 1.46f) + .177f * max(0.f, churn - .08f), 0.f, 1.f);
            X transport = pic * (1 - airmass) + vel * airmass;
            X p = a.p + transport * (dt / dx);
            if (p.u < 1 || p.v < 1 || p.w >= d || p.u >= w || p.v >= h) {
                a.volume = 0;
                continue;
            }
            // Non-penetration on bed and sides of exposed rock cells.
            int bx = int(p.u + .5f), by = int(p.v + .5f);
            float ground = bed[bx + sy * by] + .51f;
            if (p.w < ground) {
                if (a.p.w >= ground - .09f) {
                    vel.w = max(.0f, vel.w);
                    p.w = ground + .001f;
                } else {
                    int ax = int(a.p.u + .5f), ay = int(a.p.v + .5f);
                    if (ax != bx && bed[bx + sy * ay] + .5f > p.w) {
                        p.u = a.p.u;
                        vel.u *= -.035f;
                        bx = ax;
                    }
                    if (ay != by && bed[bx + sy * by] + .5f > p.w) {
                        p.v = a.p.v;
                        vel.v *= -.035f;
                        by = ay;
                    }
                    if (p.w < bed[bx + sy * by] + .5f) {
                        p.w = bed[bx + sy * by] + .51f;
                        vel.w = max(0.f, vel.w);
                    }
                }
            }
            if (vel.sq() > 576)
                vel = vel * (24 / sqrtf(vel.sq()));
            peak = max(peak, vel.sq());
            a.p = p;
            a.v = vel;
            a.time += dt;
        }
        return sqrtf(peak);
    }
};
extern "C" int break3(int w, int h, int d, float unit, float *bed, Particle *points, int n, float *params) {
    Burst b(w, h, d, unit, bed);
    b.initial({params[0], params[1], params[2]});
    b.blend = params[3];
    b.ratio = params[4];
    float peak = params[5];
    int it = int(params[6]);
    float target = params[7], tol = params[8];
    int steps = 0;
    float time = 0;
    float small = 1, large = 0, work = 0;
    while (time < target) {
        float dt = min(target - time, min(.013f, .77f * unit / max(2.f, peak)));
        if (dt < 1e-8f)
            break;
        b.scatter(points, n);
        b.advect(dt);
        float err = 0;
        float count = b.project(it, tol, err);
        if (count < 0 || !std::isfinite(err))
            return -1;
        work += count;
        small = min(small, err);
        large = max(large, err);
        peak = b.gather(points, n, dt);
        if (++steps > 2048)
            return -2;
        time += dt;
    }
    params[9] = small;
    params[10] = large;
    params[11] = work / steps;
    params[12] = peak;
    return steps;
}
