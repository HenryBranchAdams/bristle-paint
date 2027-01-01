using namespace impasto;
extern "C" {
#ifdef BP_REVIGO
void bp_match(const float *data, const float *target, float depth, float cover, uint32_t allowed,
              float *out) {
    Palette palette(data, {target[3], target[4], target[5]});
    auto result = Mixer(palette, {target[0], target[1], target[2]}, depth, cover, allowed).solve();
    std::copy(result.q.begin(), result.q.end(), out);
}
void bp_body_match(const Panel *p, const int *index, int count, const float *target, float depth, float cover,
                   uint32_t allowed, float *out) {
    Palette palette = p->palette;
    std::array<double, 31> mean{};
    for (int i = 0; i < count; i++) {
        auto r = p->reflectance(index[i]);
        for (int j = 0; j < 31; j++)
            mean[j] += r[j];
    }
    for (int j = 0; j < 31; j++)
        palette.paper[j] = float(mean[j] / count);
    auto result = Mixer(palette, {target[0], target[1], target[2]}, depth, cover, allowed).solve();
    std::copy(result.q.begin(), result.q.end(), out);
}
#endif
void bp_body_probe(const Panel *p, const int *index, int count, float *out) {
    for (int n = 0; n < count; n++) {
        int i = index[n];
        const Site &c = p->bed[i];
        int side[4];
        p->neighbors(i, side);
        V3 rgb = p->palette.color(p->reflectance(i));
        auto gradient = [&](int k) {
            int a = side[k], b = side[k + 1];
            return (p->bed[b].height() - p->bed[a].height()) / ((a == i || b == i ? 1 : 2) * p->pitch);
        };
        float sample[] = {rgb.x,
                          rgb.y,
                          rgb.z,
                          c.height(),
                          c.wet(),
                          c.ground,
                          gradient(0),
                          gradient(2),
                          p->roughness(c, false),
                          p->resistance(c, 0)};
        out = std::copy_n(sample, 10, out);
    }
}
Panel *bp_body_create(int w, int h, float pitch, uint32_t seed, float r, float g, float b, float tooth,
                      float grind, float lateral, const float *rows) noexcept {
    try {
        return new Panel(w, h, pitch, seed, {r, g, b}, tooth, grind, lateral, rows);
    } catch (...) {
        return nullptr;
    }
}
void bp_body_rheology(Panel *p, float viscosity, float tension, float thixotropy, float recovery) {
    p->viscosity = viscosity;
    p->tension = tension * 1000;
    p->thixotropy = thixotropy;
    p->recovery = recovery;
}
Panel *bp_body_copy(const Panel *p) noexcept {
    try {
        return new Panel(*p);
    } catch (...) {
        return nullptr;
    }
}
void bp_body_trial(Panel *p) {
    p->begin_trial();
}
void bp_body_restore(Panel *p) {
    p->revert();
}
void bp_body_delete(Panel *p) {
    delete p;
}
int bp_body_checkpoint(Panel *p, int load, int linen, int tilt, Checkpoint::Transfer transfer) noexcept {
    try {
        Checkpoint(load, tilt, transfer).panel(*p, linen);
        return 1;
    } catch (const std::bad_alloc &) {
        return 0;
    } catch (...) {
        return -1;
    }
}
int bp_body_press(Panel *p, Panel *board, int x, int y, int w, int h, int bx, int by, int flip_y,
                  float load, float gap, float ms, float angle, double *result) noexcept {
    try {
        Press(*p, *board, x, y, w, h, bx, by, flip_y, load, ms, angle * pi / 180).run(gap, result);
        return 1;
    } catch (...) {
        return 0;
    }
}
void bp_body_sync(Panel *p, Panel *tile) {
    tile->elapsed = p->elapsed;
}
void bp_body_location(Panel *p, int x, int y, int full, float tooth) {
    p->locate(x, y, full, tooth);
}
int bp_body_import(Panel *p, Panel *tile, int index) noexcept {
    try {
        tile->elapsed = p->elapsed;
        auto &a = p->brushes[index], &b = tile->brushes[index];
        Boundary transfer(a, b);
        transfer.refresh(a, b, {}, 0, 0, true);
        return 1;
    } catch (...) {
        return 0;
    }
}
void bp_body_exchange(Panel *from, Panel *to) {
    from->brushes.swap(to->brushes);
    to->elapsed = from->elapsed;
}
int bp_body_brush(Panel *p, float width, int kind, uint32_t seed) noexcept {
    try {
        p->brushes.emplace_back(width, Head(kind), p->pitch, seed);
        return int(p->brushes.size() - 1);
    } catch (...) {
        return -1;
    }
}
int bp_body_dip(Panel *p, int brush, const float *data, int n, float amount, float thickness, float lo,
                float hi, int folds, const float *parts) noexcept {
    try {
        std::array<Oil, 20> paints;
        for (int i = 0; i < n; ++i)
            std::copy_n(data + Oil::size * i, Oil::size, paints[i].v.begin());
        p->use(brush).dip(paints.data(), n, amount, thickness, p->stroke, lo, hi, p->supplied, p->wiped,
                          folds, parts);
        return 1;
    } catch (...) {
        return 0;
    }
}
int bp_body_wipe(Panel *p, int brush, float fraction) noexcept {
    try {
        p->wiped += p->use(brush).wipe(fraction);
        return 1;
    } catch (...) {
        return 0;
    }
}
int bp_body_comb(Panel *p, int brush) noexcept {
    try {
        p->use(brush).comb();
        return 1;
    } catch (...) {
        return 0;
    }
}
int bp_body_tines(const Panel *p, int brush, int channel, double *out) noexcept {
    const auto &b = p->brushes[brush];
    if (out) {
        int j = 0;
        double unit = sq(p->pitch) / 1e9;
        for (const Tine &a : b.tips) {
            double core = a.core.root.v[channel];
            for (auto &m : a.core.packets)
                core += m.v[channel];
            *out++ = j++ / b.columns;
            *out++ = a.u;
            *out++ = a.clump * p->pitch;
            *out++ = core * unit;
            *out++ = a.bead.v[channel] * unit;
            *out++ = a.foot.v[channel] * unit;
            *out++ = a.web.v[channel] * unit;
            *out++ = a.breaks;
        }
    }
    return int(b.tips.size());
}
int bp_body_stroke(Panel *p, int brush, const Pose *poses, int n, float feed, float shear, int steps,
                   float scoop, float tack, Panel *tile) noexcept {
    p->tack = tack;
    p->gathering = scoop;
    try {
        p->pull(p->use(brush), poses, n, feed, shear, steps, tile, brush);
        return 1;
    } catch (...) {
        return 0;
    }
}
int bp_body_edge_observe(Panel *p, int brush, int skim, float x, float y, float u, float v, float clearance,
                 float pressure, float lean, float ms, int steps, int frames, Panel::Observer observe,
                 double *volume) noexcept {
    try {
        *volume = p->edge(p->use(brush), skim, {x, y}, {u, v}, clearance, pressure, lean, ms, steps,
                          frames, observe);
        return 1;
    } catch (...) {
        return 0;
    }
}
int bp_body_roll(Panel *p, int brush, int skim, float x, float y, float u, float v,
                 const float *pressure, int np, const float *lean, int nl, const float *clearance, int nc,
                 float ms, int steps, int frames, Panel::Observer observe, double *volume) noexcept {
    try {
        Panel::EdgeMotion motion{{pressure, np}, {lean, nl}, {clearance, nc}};
        *volume = p->edge(p->use(brush), skim, {x, y}, {u, v}, *clearance,
                          *std::max_element(pressure, pressure + np), *lean, ms, steps, frames, observe, &motion);
        return 1;
    } catch (...) {
        return 0;
    }
}
int bp_body_edge(Panel *p, int brush, int skim, float x, float y, float u, float v, float clearance,
                 float pressure, float lean, float ms, int steps, double *volume) noexcept {
    return bp_body_edge_observe(p, brush, skim, x, y, u, v, clearance, pressure, lean, ms, steps,
                                0, nullptr, volume);
}
int bp_body_dirty(const Panel *p, int *out) {
    auto b = p->dirty;
    if (b.x1 <= b.x0)
        return 0;
    out[0] = b.x0;
    out[1] = b.y0;
    out[2] = b.x1 - b.x0;
    out[3] = b.y1 - b.y0;
    return 1;
}
int bp_body_flick(Panel *p, int index, float x, float y, float height, float speed, float duration,
                  float angle, float tilt, float spread, int steps, Panel *tile, int *count) noexcept {
    try {
        *count = p->flick(index, {x, y}, height, speed, duration, angle, tilt, spread, steps, tile);
        return 1;
    } catch (...) {
        return 0;
    }
}
int bp_body_settle(Panel *p, float seconds, int steps) noexcept {
    try {
        if (p->map.empty())
            p->map.resize(p->bed.size(), -1);
        for (int i = 0; i < int(p->bed.size()); ++i)
            if (static_cast<const Panel &>(*p).bed[i].wet() > 0) {
                p->touch(i);
                int side[4];
                p->neighbors(i, side);
                for (int j : side)
                    p->touch(j);
            }
        p->relax(steps, seconds);
        p->elapsed += seconds;
        p->clear_active();
        return 1;
    } catch (...) {
        return 0;
    }
}
int bp_body_dry(Panel *p) noexcept {
    try {
        p->dry();
        return 1;
    } catch (...) {
        return 0;
    }
}
void bp_body_stats(const Panel *p, double *out) {
    double wet = 0, dry = 0, held = 0;
    p->bed.inventory(wet, dry);
    int i = 8;
    for (const auto &b : p->brushes) {
        out[i++] = b.inventory();
        held += out[i - 1];
    }
    out[0] = p->supplied;
    out[1] = p->wiped;
    out[2] = held;
    out[3] = wet;
    out[4] = dry;
    out[5] = p->picked;
    out[6] = p->moved;
    out[7] = p->missed;
}
uint64_t bp_body_scratch(const Panel *p) {
    const auto &pages = p->store.chunks;
    return (pages.depot ? pages.depot->reserved() : 0) + (pages.temporary ? pages.temporary->reserved() : 0);
}
void bp_body_storage(const Panel *p, uint64_t *out) {
    std::fill_n(out, 14, 0);
    out[0] = Bed::block;
    auto page = [&](int index, const auto &ptr, size_t size) {
        if (!ptr)
            return;
        out[index]++;
        out[index + 2] += size;
        if (!ptr.unique()) {
            out[index + 1]++;
            out[11] += size;
        }
    };
    for (auto &slot : p->bed.wet.slots)
        page(1, slot.data, sizeof(*slot.data));
    for (auto &slot : p->store.chunks.slots)
        page(4, slot.data, sizeof(*slot.data));
    for (auto &slot : p->store.tube.slots)
        if (slot.data) {
            out[6] += sizeof(*slot.data);
            if (!slot.data.unique())
                out[11] += sizeof(*slot.data);
        }
    for (auto &fixed : p->bed.base)
        if (fixed)
            page(7, fixed, sizeof(*fixed) + sizeof(FixedLight) + fixed->light->packed.capacity() +
                           (fixed->moments ? sizeof(Bed::Moments) : 0));
    if (p->bed.linen) {
        out[10] = p->bed.linen->size() * sizeof(float);
        if (!p->bed.linen.unique())
            out[11] += out[10];
    }
    auto bytes = [](const auto &a) { return a.capacity() * sizeof(*a.data()); };
    out[12] = p->active.capacity() * sizeof(Panel::Node) + p->streaks.capacity() * sizeof(Oil)
              + bytes(p->accessible) + bytes(p->contact_points);
    for (auto &a : p->map.pages)
        if (a)
            out[12] += sizeof(*a);
    out[13] = bytes(p->brushes);
    for (auto &b : p->brushes) {
        out[13] += bytes(b.tips) + bytes(b.sheets);
        for (auto &a : b.tips)
            out[13] += bytes(a.core.packets);
    }
}
void bp_body_plane(const Panel *p, int what, float *out, int x, int y, int w, int h) {
    for (int m = 0; m < w * h; m++) {
        if (what >= 5 && (m & 524287) == 524287)
            p->cool(true);
        const auto &c = p->bed[(y + m / w) * p->w + x + m % w];
        switch (what) {
        case -1:
            *out++ = p->resistance(c);
            break;
        case -2:
            *out++ = c.wet() > 0 ? 1 - p->damaged(c, p->elapsed) : 0;
            break;
        case 0:
            *out++ = c.ground;
            break;
        case 1:
            *out++ = c.height();
            break;
        case 2:
            *out++ = c.wet();
            break;
        case 3:
            *out++ = c.dry;
            break;
        case 4:
            *out++ = c.top.h();
            break;
        case 5: {
            float q = c.top.colorant();
            for (auto i = c.head; i; i = p->store[i].below)
                q += p->store.oil(i).colorant();
            *out++ = q;
            break;
        }
        default:
            *out++ = c.amount(p->store, what - 5);
            break;
        }
    }
}
int bp_body_field(const Panel *p, float lateral, int x, int y, int w, int h, float *out) noexcept {
    try {
        p->illuminate(lateral, [&](int i, const Spectrum &light, V3) {
            const auto &c = p->bed[i];
            auto color = p->palette.color(light);
            float *q = out + ((i / p->w - y) * w + i % p->w - x) * 5;
            q[0] = color.x;
            q[1] = color.y;
            q[2] = color.z;
            q[3] = p->roughness(c, false);
            q[4] = c.height();
        }, x, y, w, h);
        return 1;
    } catch (...) {
        return 0;
    }
}
static void optical_patch(const Panel *p, Plate *s, float lateral, int ox, int oy, int left, int top,
                          int width, int height) {
    p->illuminate(lateral, [&](int i, const Spectrum &light, V3 moment) {
        int x = i % p->w - ox, y = i / p->w - oy;
        int m = y * s->w + x;
        if (lateral > 0)
            s->paths[m] = {std::sqrt(moment.x * lateral), std::sqrt(moment.y * lateral),
                           std::sqrt(moment.z * lateral)};
        const auto &c = p->bed[i];
        V3 color = p->palette.color(light);
        if (!s->bands.empty())
            for (int k = 0; k < 31; ++k)
                s->bands[m][k] = uint16_t(.5f + 65535 * clamp(Palette::external(light[k])));
        float alpha = p->roughness(c, false);
        s->cell(x, y) = c.height() / p->pitch;
        s->surface[m] = {color, alpha, {}, 1};
    }, left, top, width, height);
    s->build(left - ox, top - oy, width, height);
}
int bp_body_refresh(const Panel *p, Plate *s) noexcept {
    try {
        if (s->w != p->w || s->h != p->h || !s->paths.empty())
            return 0;
        auto b = p->dirty;
        if (b.x1 > b.x0)
            optical_patch(p, s, 0, 0, 0, b.x0, b.y0, b.x1 - b.x0, b.y1 - b.y0);
        return 1;
    } catch (...) {
        return 0;
    }
}
Plate *bp_body_plate(const Panel *p, int spectral, float lateral, int left, int top, int w, int h) noexcept {
    try {
        auto s = std::make_unique<Plate>(w, h, p->pitch, spectral);
        if (lateral > 0)
            s->paths.resize(s->surface.size());
        optical_patch(p, s.get(), lateral, left, top, left, top, w, h);
        return s.release();
    } catch (...) {
        return nullptr;
    }
}
#include "impasto_plate.inc"
void bp_plate_delete(Plate *s) {
    delete s;
}
int bp_plate_render(const Plate *s, uint8_t *out, int nx, int ny, const Light *light,
                    const Room *room) noexcept {
    try {
        if (room)
            Studio(*s, *light, *room).print(out, nx, ny);
        else
            s->print(out, nx, ny, *light);
        return 1;
    } catch (...) {
        return 0;
    }
}
}
