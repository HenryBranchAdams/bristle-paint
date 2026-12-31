
#include <algorithm>
#include <cmath>
#include <vector>
// Finite volumes for the backwash at the reef. Units m, kg, s.
// Audusse, Bouchut et al. (2004), hydrostatic reconstruction (2.13-14).
namespace {
using std::max;
using std::min;
struct Cell {
    float h, q, r, foam;
    void transport(float mass, float x, float y, float f) {
        h += mass;
        q += x;
        r += y;
        foam += f;
    }
    float area() const { return h; }
};
struct P {
    float h, u, v, c, b;
};
struct Land {
    float boundary = 0;
    double debit = 0, initial = 0, tracer = 0;
    int w, h;
    float dx, g = 9.81f;
    const float *rock;
    std::vector<P> rec;
    std::vector<Cell> water, balance;
    Land(int nx, int ny, float d, const float *z)
        : w(nx), h(ny), dx(d), rock(z), rec(w * h), water(w * h), balance(w * h) {}
    void init(Cell *initials) {
        for (int i = 0; i < w * h; i++) {
            water[i] = initials[i];
            initial += water[i].h;
            tracer += water[i].foam;
        }
    }
    float prior() {
        float top = 0;
        for (int i = 0; i < w * h; i++) {
            auto a = water[i];
            auto &p = rec[i];
            p.h = a.h;
            p.b = rock[i];
            float div = a.h < 1.e-6f ? 0 : 1 / a.h;
            p.u = a.q * div;
            p.v = a.r * div;
            p.c = a.foam * div;
            balance[i] = {};
            float s = max(std::abs(p.u), std::abs(p.v)) + sqrtf(g * a.h);
            top = max(top, s);
        }
        return .355f * dx / max(.001f, top);
    }
    template <int dir> void face(int i, int j) {
        bool bound = (i < 0 || j < 0);
        P a = rec[i < 0 ? j : i], b = rec[j < 0 ? i : j];
        if (dir) {
            std::swap(a.u, a.v);
            std::swap(b.u, b.v);
        }
        if (bound && boundary == 0) {
            if (i < 0)
                a.u = -a.u;
            if (j < 0)
                b.u = -b.u;
        }
        float z = max(a.b, b.b);
        float u = max(0.f, a.h + (a.b - z)), v = max(0.f, b.h + (b.b - z));
        if (u + v == 0)
            return;
        float cl = sqrtf(u * g), cr = sqrtf(v * g);
        float l = min(0.f, min(a.u - cl, b.u - cr)), r = max(0.f, max(a.u + cl, b.u + cr));
        if (u <= 0)
            l = min(l, b.u - 2 * cr);
        if (v <= 0)
            r = max(r, a.u + 2 * cl);
        float d = 1 / max(1.e-12f, r - l);
        float fl = u * r * (a.u - l) * d, fr = v * l * (r - b.u) * d;
        float mass = fl + fr;
        float normal = fl * a.u + fr * b.u;
        float delta = .5f * g * (u * u - v * v) * d;
        float ql = normal + l * delta, qr = normal + r * delta;
        // Tangential momentum and bubble equivalent depth pass with mass.
        float side = mass * (mass >= 0 ? a.v : b.v);
        float white = mass * (mass >= 0 ? a.c : b.c);
        if (i >= 0)
            balance[i].transport(-mass, dir ? -side : -ql, dir ? -ql : -side, -white);
        else
            debit += mass;
        if (j >= 0)
            balance[j].transport(mass, dir ? side : qr, dir ? qr : side, white);
        else
            debit -= mass;
    }
    void step(float dt, float aerate, float friction, float life) {
        debit = 0;
        for (int y = 0, i = 0; y < h; y++) {
            face<0>(-1, i);
            for (int x = 0; x < w; x++, i++) {
                face<0>(i, x + 1 < w ? i + 1 : -1);
                if (!y)
                    face<1>(-1, i);
                face<1>(i, y + 1 < h ? i + w : -1);
            }
        }
        float k = dt / dx;
        initial += debit * k;
        float decay = std::exp(-dt / life);
        for (int i = 0; i < w * h; i++) {
            auto &a = water[i];
            auto v = balance[i];
            float h = a.h + k * v.h;
            if (h < 0) {
                a = {};
                continue;
            }
            // Use the positive height tendency and speed as a cheap proxy
            // for aeration. Transport the tracer with the following surge.
            float q = a.q + k * v.q, r = a.r + k * v.r;
            float inv = 1 / max(h, .0001f);
            float speed = sqrtf(q * q + r * r) * inv;
            float damp = 1 / (1 + friction * dt * speed * inv + .38f * dt);
            float source = 0;
            if (h > 1.e-4f && aerate > 0) {
                float rise = max(0.f, v.h / dx);
                float gain = max(0.f, speed - .48f);
                source = dt * aerate * max(0.f, rise - .47f) * min(1.f, gain * .42f) * min(1.f, h / .09f);
            }
            a.h = h;
            a.q = q * damp;
            a.r = r * damp;
            a.foam = (a.foam + k * v.foam) * decay + source;
        }
    }
};
} // namespace
extern "C" int wash(int nx, int ny, float dx, const float *z, Cell *from, int n, float span, float outside,
                    float aeration, float friction, float life, Cell *out, double *residual) {
    Land solver(nx, ny, dx, z);
    solver.init(from);
    solver.boundary = outside;
    int steps = 0;
    for (int k = 0; k < n; k++) {
        float t = 0;
        while (t < span) {
            float dt = std::min(span - t, solver.prior());
            if (dt <= 1.e-9f || !std::isfinite(dt) || steps > 20000)
                return -1;
            solver.step(dt, aeration, friction, life);
            t += dt;
            ++steps;
        }
        double height = 0;
        for (auto a : solver.water) {
            height += a.h;
            *out++ = a;
        }
        residual[k] = height - solver.initial;
    }
    return steps;
}
