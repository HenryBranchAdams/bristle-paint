// Light notes from the inside of the breaker. No pigment is deposited by
// this program. Write the depth, Lagrangian coordinates, normal, reflectance
// and light paths to help place strokes on the painting.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <cmath>
#include <algorithm>
#include <thread>
#include <array>
#include <vector>
#include <atomic>
#include <stdexcept>
using namespace std;
using real32 = float;
inline float sat(float u) { return max(0.f, min(1.f, u)); }
inline float sq(float x) { return x * x; }
struct V {
    float x = 0, y = 0, z = 0;
    V operator+(V a) const { return {x + a.x, y + a.y, z + a.z}; }
    V operator-(V a) const { return {x - a.x, y - a.y, z - a.z}; }
    V operator*(V a) const { return {x * a.x, y * a.y, z * a.z}; }
    V operator*(float a) const { return {x * a, y * a, z * a}; }
    V operator/(V a) const { return {x / a.x, y / a.y, z / a.z}; }
    V &operator+=(V a) {
        *this = *this + a;
        return *this;
    }
};
float dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
V cross(V a, V b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
V normalize(V a) { return a * (1.f / std::sqrt(max(1e-24f, dot(a, a)))); }
V mix(V a, V b, float f) { return a + (b - a) * f; }
V minimum(V a, V b) { return {min(a.x, b.x), min(a.y, b.y), min(a.z, b.z)}; }
V maximum(V a, V b) { return {max(a.x, b.x), max(a.y, b.y), max(a.z, b.z)}; }
uint32_t permute(uint32_t x) {
    x ^= x >> 16;
    x *= 0x7feb352d;
    x ^= x >> 15;
    x *= 0x846ca68b;
    x ^= x >> 16;
    return x;
}
struct RNG {
    uint32_t k;
    float get() {
        k += 0x9345226d;
        return float(permute(k) >> 8) * (1.f / 16777216);
    }
    V direction() { return V{get() - .5f, get() - .5f, get() - .5f} * 2; }
};
struct Vertex {
    V p, n;
    float u, v, foam, stretch;
    Vertex operator+(const Vertex &b) const {
        return {p + b.p, n + b.n, u + b.u, v + b.v, foam + b.foam, stretch + b.stretch};
    }
    Vertex operator*(float k) const { return {p * k, n * k, u * k, v * k, foam * k, stretch * k}; }
};
struct Box {
    V low{1000, 1000, 1000}, high{-1000, -1000, -1000};
    int a = -1, b = -1, iu = 0, iv = 0;
    void include(V p) {
        low = minimum(low, p);
        high = maximum(high, p);
    }
    bool test(V p, V inv, float end) const {
        V a = (low - p) * inv, b = (high - p) * inv;
        V l = minimum(a, b), u = maximum(a, b);
        return max(max(l.x, l.y), max(l.z, 0.f)) <= min(min(u.x, u.y), min(u.z, end));
    }
};
struct Hit {
    Vertex pt{};
    float t = 1e3;
    bool ok = false;
};
struct Wave {
    vector<Vertex> v;
    vector<Box> boxes;
    int m, n;
    Wave(FILE *fp) {
        int a[2];
        if (fread(a, sizeof(int), 2, fp) != 2)
            throw runtime_error("missing data");
        m = a[0];
        n = a[1];
        v.resize(m * n);
        if (fread(v.data(), sizeof(Vertex), v.size(), fp) != v.size())
            throw runtime_error("invalid wave");
        build(0, m - 1, 0, n - 1);
    }
    int build(int u, int i, int q, int j) {
        Box b;
        int idx = int(boxes.size());
        boxes.push_back(b);
        if (i - u <= 3 && j - q <= 3) {
            b.a = -u - 1;
            b.b = -q - 1;
            b.iu = i;
            b.iv = j;
            for (int k = u; k <= i; k++)
                for (int h = q; h <= j; h++)
                    b.include(v[k * n + h].p);
        } else {
            if (i - u >= j - q) {
                int mid = (u + i) / 2;
                b.a = build(u, mid, q, j);
                b.b = build(mid, i, q, j);
            } else {
                int mid = (q + j) / 2;
                b.a = build(u, i, q, mid);
                b.b = build(u, i, mid, j);
            }
            b.include(boxes[b.a].low);
            b.include(boxes[b.a].high);
            b.include(boxes[b.b].low);
            b.include(boxes[b.b].high);
        }
        boxes[idx] = b;
        return idx;
    }
    void triangle(Hit &h, V p, V d, int i, int j, int k) const {
        V x = v[j].p - v[i].p, y = v[k].p - v[i].p;
        V m0 = cross(d, y);
        float det = dot(m0, x);
        if (abs(det) < 1e-10f)
            return;
        V a = p - v[i].p;
        float u = dot(a, m0) / det;
        if (u < 0 || u > 1)
            return;
        V c = cross(a, x);
        float w = dot(c, d) / det;
        if (w < 0 || u + w > 1)
            return;
        float t = dot(y, c) / det;
        if (t <= .001f || t >= h.t)
            return;
        h.t = t;
        h.pt = v[i] * (1 - u - w) + v[j] * u + v[k] * w;
        h.ok = true;
    }
    Hit cast(V p, V d, float end = 75) const {
        V inv = V{1, 1, 1} / d;
        Hit h;
        h.t = end;
        int stack[128];
        stack[0] = 0;
        int q = 1;
        while (q) {
            auto &node = boxes[stack[--q]];
            if (!node.test(p, inv, h.t))
                continue;
            if (node.a < 0) {
                for (int i = -node.a - 1; i < node.iu; i++)
                    for (int j = -node.b - 1; j < node.iv; j++) {
                        int a = i * n + j;
                        triangle(h, p, d, a, a + 1, a + n);
                        triangle(h, p, d, a + n, a + 1, a + n + 1);
                    }
            } else {
                stack[q++] = node.a;
                stack[q++] = node.b;
            }
        }
        return h;
    }
};
constexpr V one = {1, 1, 1};
V sun = normalize({.141, 1, .114});
float lobe(V d, V l, float variance) { return expf(-(1 - dot(d, l)) / variance); }
V sky(V d) {
    float warm = sat(.61f + d.x * .79f);
    V horiz = mix({.27, .145, .15}, {1.33, .49, .13}, warm);
    V base = mix(horiz, mix({.053, .068, .122}, {.18, .17, .233}, warm), sat(d.z * 2.96f));
    base += V{1, .4, .116} * (3 * lobe(d, sun, .026));
    base += V{1, .78, .368} * (6 * lobe(d, sun, .004f));
    base += V{1, .91, .674} * (46 * lobe(d, sun, .00060f));
    base = mix(V{.015, .024, .045}, base, sat(5 * (d.z + .082f)));
    return mix(V{.092, .122, .21}, base, sat(.36f + d.y));
}
V beer(V k, float t) { return {expf(-t * k.x), expf(-t * k.y), expf(-t * k.z)}; }
V scatter(const Wave &wave, V start, V travel, float depth, RNG &rng) {
    V sigma{.875f, .49f, .582f};
    float f = rng.get();
    float s = -1.39f * logf(1 - f * (1 - expf(-depth / 1.39f)));
    V p = start + travel * s;
    // Beam arriving through the back of the wave. The range of
    // directions accounts for the sun and the bright break in the clouds.
    V l = normalize(V{.133, 1, .58} + rng.direction() * .32f);
    Hit a = wave.cast(p, l, 12);
    float gap = a.t;
    float facing = sat(dot(travel, l));
    float path = gap + s;
    V trans = beer(sigma, path);
    V base{.148, .402, .371};
    float eta = 1.39f * (1 - expf(-depth / 1.39f)) * expf(s / 1.39f);
    float light = (.14f + powf(facing, 9.f) * .86f);
    float plume = sat((p.z - 1.17f) * .39f) * sat(.99f + .13f * p.x);
    float back = sat(.92f + p.x * .18f - p.y * .009f);
    float spread = .46f + plume * (2.68f + back * 3.25f);
    V volume = trans * V{1, .615, .281} * base * (eta * light * spread * 7.1f);
    // Overhead diffuse sky
    V l2 = normalize(V{0, 0, 1} + rng.direction() * .6f);
    float rise = wave.cast(p, l2, 8.f).t;
    volume += beer(sigma, s + rise) * V{.023, .086, .137} * (eta * .84f);
    return volume;
}
struct Surface {
    V mirror, through;
    float F;
    Surface(V d, V N, bool inside) {
        if (dot(N, d) > 0)
            N = N * -1;
        float t = -dot(N, d);
        mirror = d + N * (2 * t);
        float eta = inside ? 1.338f : 1.f / 1.338f;
        float k = 1 - eta * eta * (1 - t * t);
        if (k <= 0) {
            F = 1;
            through = {};
            return;
        }
        float g = sqrtf(k);
        through = normalize(d * eta + N * (eta * t - g));
        F = .5f * (sq((eta * t - g) / (eta * t + g)) + sq((t - eta * g) / (t + eta * g)));
    }
};
V sample(const Wave &wave, Hit h, V d, RNG &rng, float &dist) {
    V N = normalize(h.pt.n + rng.direction() * .076f);
    V p = h.pt.p;
    Surface s(d, N, false);
    V result{};
    bool mirror = rng.get() < s.F;
    V path = mirror ? s.mirror : s.through;
    bool in = !mirror;
    V filter = one;
    if (mirror)
        dist = 0;
    for (int k = 0; k < 5; k++) {
        auto hit = wave.cast(p, path, in ? 12 : 35);
        if (in) {
            dist += k == 0 ? hit.t : 0;
            result += scatter(wave, p, path, hit.t, rng) * filter;
            filter = filter * beer({.945, .555, .605}, hit.t);
        }
        if (!hit.ok) {
            if (!in)
                result += sky(path) * filter * 1.32f;
            break;
        }
        V n = normalize(hit.pt.n + rng.direction() * .093f);
        p = hit.pt.p;
        Surface back(path, n, in);
        if (rng.get() < back.F) {
            path = back.mirror;
        } else {
            path = back.through;
            in = !in;
        }
        if (k > 1 && dot(filter, one) < .02f)
            break;
    }
    return result;
}
struct Note {
    V radiance;
    Vertex point;
    float dist = 0;
};
int main(int argc, char **argv) {
    string prefix = argv[1];
    FILE *in = fopen((prefix + ".mesh").c_str(), "rb");
    if (!in)
        return 2;
    Wave wave(in);
    fclose(in);
    int samples = atoi(argv[2]);
    int step = atoi(argv[3]);
    int W = 1200 / step, H = 640 / step;
    vector<Note> out(W * H);
    vector<thread> pool;
    atomic_int row = 0;
    for (int k = 0; k < 7; k++)
        pool.emplace_back([&]() {
            while (true) {
                int y = row++;
                if (y >= H)
                    break;
                for (int x = 0; x < W; x++) {
                    RNG rng{permute(x + W * y)};
                    Note &o = out[y * W + x];
                    V dir = normalize({(x + .5f) * step - 600, 945, 316 - (y + .5f) * step});
                    auto h = wave.cast({0, 0, 2.9}, dir);
                    if (!h.ok || h.pt.p.y > 24)
                        continue;
                    o.point = h.pt;
                    for (int j = 0; j < samples; j++) {
                        float dist = 0;
                        o.radiance += sample(wave, h, dir, rng, dist) * (1.f / samples);
                        o.dist += dist / samples;
                    }
                }
            }
        });
    for (auto &t : pool)
        t.join();
    FILE *fp = fopen((prefix + ".lighting").c_str(), "wb");
    if (!fp)
        return 3;
    fwrite(out.data(), sizeof(Note), out.size(), fp);
    fclose(fp);
}
