// Exercise physical responses which cannot be initialized with a brush.
#include "../../bristle_paint/src/impasto.cpp"
#include <cstdio>

using namespace impasto;

// Compare occupied tiles with a dense solve on exactly the same domain.
// The wide dry collar keeps every possible receiving site in both solves.
static bool diagonal() {
    constexpr int w = 320;
    float table[2048]{};
    Panel sparse(w, w, 50, 42, {1, 1, 1}, 0, 0, 0, table);
    sparse.map.resize(w * w, -1);
    for (int y = 0; y < w; ++y)
        for (int x = 0; x < w; ++x) {
            int i = y * w + x;
            if (std::abs(x - y) < 10)
                sparse.touch(i);
            if (std::abs(x - y) < 3)
                sparse.bed[i].top.v[0] = 40 + 20 * random_signed(i);
        }
    Panel dense(sparse);
    for (int i = 0; i < w * w; ++i)
        dense.touch(i);
    sparse.relax(2, .16f);
    dense.relax(2, .16f);
    for (int i = 0; i < w * w; ++i)
        if (sparse.bed[i].height() != dense.bed[i].height())
            return false;
    return sparse.moved > 0;
}

static bool ripples() {
    // Neumann modes of a closed, uniform trough. Linear Newtonian limit
    // of Henle & Levine (2007), Eqs. 15 and 19, with zero slip. Use the
    // finite-volume wave number to isolate the temporal integrator.
    float table[2048]{};
    int cases = 0;
    double worst = 0, error = 0;
    for (int dx : {5, 10, 20, 40, 80}) {
        int w = 6400 / dx, h = 7;
        Panel p(w, h, dx, 42, {1, 1, 1}, 0, 0, 0, table);
        for (int depth : {20, 100, 300, 1000})
            for (int n : {8, 16, 32, 64, 128, 256, 512}) {
                if (n >= 2 * w / 3)
                    continue;
                double phase = double(n) * pi / w, k = 2 * std::sin(.5 * phase) / dx;
                double u = k * depth;
                double rate =
                    32000 * k / (2 * 34.) * (std::sinh(2 * u) - 2 * u) / (std::cosh(2 * u) + 2 * u * u + 1);
                double expected = std::exp(-.16 * rate);
                constexpr float a = .2f;
                auto mode = [&](int i) { return std::cos((i % w + .5) * phase); };
                for (int i = 0; i < w * h; i++)
                    p.bed[i].top.v[0] = depth + a * mode(i);
                if (!bp_body_settle(&p, .16f, 4))
                    return false;
                double dot = 0, volume = 0;
                for (int i = 0; i < w * h; i++) {
                    double z = p.bed[i].height() - depth;
                    dot += z * mode(i);
                    volume += z;
                }
                if (std::abs(volume) > w * h * .0005)
                    return false;
                double diff = 2 * dot / (a * w * h) - expected;
                error += diff * diff;
                worst = std::max(worst, std::abs(diff));
                ++cases;
            }
    }
    double rmse = std::sqrt(error / cases);
    std::printf("ripples %d, amplitude RMS %g, worst %g\n", cases, rmse, worst);
    return cases == 100 && rmse < .012 && worst < .05;
}

static bool reciprocal() {
    const int w = 192, h = 144;
    Plate plate(w, h, 9, false);
    plate.paths.resize(w * h);
    for (int i = 0; i < w * h; ++i) {
        float a = std::abs(random_signed(i));
        plate.paths[i] = {5 + a * 26, 6, 9};
    }
    float brightest = 0, defect = 0;
    double total[2]{}, transfer[2]{};
    auto rho = [](int i) { return .525f + .468f * random_signed(i + 41); };
    auto area = [](int i) { return 1.4f + .39f * random_signed(i + 71); };
    auto light = [](int a, int x, int y) {
        return a == 2 ? 1.f : float(a == 1 ? (3 * x + 2 * y > 500) : (3 * x + 2 * y <= 500));
    };
    for (int c = 0; c < 3; ++c) {
        Scatter scatter;
        scatter.compute(plate, 1, 0, 0, w, h, [&](int x, int y) {
            int i = y * w + x;
            V3 r{rho(i), .29f, .039f};
            return Scatter::Incident{r * light(c, x, y), r, .3f * random_signed(i + 67), area(i)};
        });
        for (int y = 0; y < h; ++y)
            for (int x = 0; x < w; ++x) {
                int i = y * w + x;
                auto f = scatter.lookup({float(x), float(y)});
                float source = rho(i) * light(c, x, y);
                float result = f.local.x * source + f.spread.x;
                if (!std::isfinite(result) || result < -.0001f)
                    return false;
                if (c == 2)
                    defect = std::max(defect, std::abs(result - source));
                else {
                    total[c] += double(result - source) * area(i);
                    transfer[c] += double(result) * light(1 - c, x, y) * area(i);
                    if (!source)
                        brightest = std::max(brightest, result);
                }
            }
    }
    std::printf("constant error %g, flux per cell %g / %g, transfer %g / %g\n", defect, total[0] / (w * h),
                total[1] / (w * h), transfer[0], transfer[1]);
    return defect < 1e-5f && std::abs(total[0]) + std::abs(total[1]) < 2e-6 * w * h && brightest > .1f &&
           std::abs(transfer[0] - transfer[1]) < .01;
}

static bool grazing() {
    // Aim just above the shoulder of narrow, closely spaced ridges.
    Relief r(108, 81);
    for (int y = 0; y < r.h; y++)
        for (int x = 0; x < r.w; x++) {
            r.cell(x, y) = 2.8f * std::cos(x * .69f + y * .35f) + .89f * random_signed((y * r.w + x) * 33);
        }
    r.prepare();
    Intersector trace(r);
    int checked = 0, different = 0;
    for (int i = 0; i < 2400; ++i) {
        V3 v = direction(random_signed(i * 41) * pi, (4 + 7 * (1 + random_signed(i * 13))) * pi / 180);
        V2 p{54 + 27 * random_signed(221 * i), 40 + 16 * random_signed(i * 27)};
        V2 t = p;
        bool hit = trace.camera(t, v);
        V3 dir = v * (1 / std::max(std::abs(v.x), std::abs(v.y)));
        for (float d = (r.ceiling + .001f) / dir.z; d * dir.z >= r.floor - .01f; d -= .0125f) {
            float x = p.x + d * dir.x, y = p.y + d * dir.y;
            if (!r.inside(x, y))
                continue;
            if (d * dir.z > r.evaluate(x, y))
                continue;
            if (std::min({x, y, r.w - x, r.h - y}) >= 1) {
                checked++;
                different += !hit || (t - V2{x, y}).norm() > .022f;
            }
            break;
        }
    }
    std::printf("grazing %d, differing %d\n", checked, different);
    return checked > 2000 && different < 3;
}

static bool lift() {
    // Uniform rising disk, full adhesion, no air leaks.
    constexpr int radius = 51, w = radius * 2 + 9;
    V2 center{float(w / 2 + 1), float(w / 2 + 1)};
    LiftField film(w, w);
    for (int y = -radius; y <= radius; y++)
        for (int x = -radius; x <= radius; x++) {
            V2 v{float(x), float(y)};
            if (v.norm() < radius)
                film.seed(center + v, 1);
        }
    film.solve(1e5, 3);
    double error = 0, velocity = 0;
    for (int y = -radius; y <= radius; y++)
        for (int x = -radius; x <= radius; x++) {
            V2 v{float(x), float(y)};
            if (v.norm() > .8f * radius)
                continue;
            error += sq((film.flow(center + v) + v * .5f).norm());
            velocity += sq(v.norm() * .5f);
        }
    double rel = std::sqrt(error / velocity);
    std::printf("radial release, relative RMS %g\n", rel);
    return rel < .01;
}

static bool transfers() {
    // Partial dip including a trace component. Check each tube and
    // the load at successive refinements of the ferrule, including
    // all parcels yet to reach the tip.
    Oil colors[4];
    float parts[] = {8, 0, .003f, 12};
    for (int i = 0; i < 4; i++)
        colors[i].v[0] = colors[i].v[2 + i] = 1;
    double worst = 0;
    for (auto head : {Head::hog, Head::scumble, Head::round, Head::blade})
        for (int turns : {0, 2, 7, 16}) {
            Brush b(103, head, 110, 133);
            double v = 0, w = 0;
            b.dip(colors, 4, .72f, 123, 512, .17f, .74f, v, w, turns, parts);
            if (v <= 0 || w != 0)
                return false;
            for (float scale : {1.f, 2.5f, 8.f}) {
                Brush fine(103 * scale, head, 110 / scale, 133);
                Boundary map(b, fine);
                map.refresh(b, fine, {}, 0, 0, true);
                double dye[4]{};
                for (const auto &a : fine.tips) {
                    auto add = [&](const Oil &m) {
                        for (int i = 0; i < 4; i++)
                            dye[i] += m.v[i + 2];
                    };
                    add(a.bead);
                    add(a.core.root);
                    for (const auto &m : a.core.packets)
                        add(m);
                }
                if (std::abs(fine.inventory() / (v * scale * scale) - 1) > 5e-6)
                    return false;
                for (int i = 0; i < 4; i++) {
                    double expected = v * scale * scale * parts[i] / 20.003;
                    if (!std::isfinite(dye[i]) || (expected == 0 && dye[i] != 0))
                        return false;
                    if (expected > 0)
                        worst = std::max(worst, std::abs(dye[i] / expected - 1));
                }
            }
        }
    std::printf("fold and prolongation, worst relative error %g\n", worst);
    return worst < 5e-6;
}

static bool splash() {
    // Affine velocity transfer, including internal angular momentum.
    // A global translation + rigid rotation must survive a complete
    // round trip, even for particles with different masses.
    Impact sim(24.5f);
    for (auto &p : sim.particles) {
        p.u = {.731f - .027f * p.p.y, .152f + .027f * p.p.x};
        p.dx.y = .027f;
        p.dy.x = -.027f;
    }
    auto before = sim.particles;
    sim.scatter();
    for (int i : sim.active)
        sim.grid[i].u = sim.grid[i].u * (1 / sim.grid[i].h);
    sim.gather(0);
    float max_error = 0;
    for (size_t k = 0; k < before.size(); k++) {
        auto &a = before[k], &b = sim.particles[k];
        max_error = std::max({max_error, (a.u - b.u).norm(), (a.dx - b.dx).norm(), (a.dy - b.dy).norm()});
    }
    // Vertical impact. Quadrature volume, zero lateral deflection and
    // more spreading with more available kinetic energy.
    float prev = 0;
    for (float speed : {.25f, 1.f, 3.f, 6.f}) {
        Impact drop(20);
        drop.run(.0005f, {0, 0, speed}, 1380, 34, 85, .032f, [](V2) { return 0.f; });
        double sum = 0, r = 0, x = 0, y = 0;
        for (auto &p : drop.particles) {
            sum += p.h;
            x += p.h * (p.p.x - drop.origin);
            y += p.h * (p.p.y - drop.origin);
            r += p.h * (sq(p.p.x - drop.origin) + sq(p.p.y - drop.origin));
        }
        if (std::abs(sum / (drop.n * drop.n) - pi / 6) > 1.e-5 || std::hypot(x, y) > sum * .0001)
            return false;
        float spread = std::sqrt(r / sum) / drop.n;
        if (!std::isfinite(spread) || spread <= prev)
            return false;
        prev = spread;
    }
    std::printf("affine transfer RMS bound %g, 6 m/s radius of gyration %g D\n", max_error, prev);
    return max_error < .00002f;
}

int main() {
    return diagonal() && splash() && lift() && transfers() && ripples() && reciprocal() && grazing() ? 0 : 1;
}
