// The moving line is sampled in ferrule coordinates. Each small bundle
// carries a deep charge and a much shorter lived surface film. A load
// can bury a previous color in the tuft without erasing it.
enum class Head { hog, filbert, round, blade, mop, scumble, badger, spring };
// Palette sweeps fold successive parcels into a capillary. A fresh
// squeeze expresses the nearest packet first, with some bypass from
// deep oil. Pool the oldest deposits at the root of the tuft.
struct Reservoir {
    Oil root;
    std::vector<Oil> packets;
    double volume = 0;

    float h() const { return root.h() + float(volume); }
    void add(const Oil &paint, float q) {
        for (const auto &m : packets)
            root.add(m);
        packets.clear();
        volume = 0;
        root.add(paint, q);
    }
    void pack(const Oil &parcel, float bin, size_t limit = 20) {
        if (parcel.h() <= 0)
            return;
        if (packets.empty() || packets.back().h() >= bin) {
            if (packets.size() >= limit) {
                volume -= packets.front().h();
                root.add(packets.front());
                packets.erase(packets.begin());
            }
            packets.push_back(parcel);
            volume += parcel.h();
        } else {
            Oil &m = packets.back();
            float before = m.h();
            m.add(parcel);
            volume += double(m.h()) - before;
        }
    }
    Oil take(float q) {
        if (packets.empty() || q <= 0)
            return root.take(q);
        if (q >= h()) {
            Oil out = root;
            root = {};
            for (const auto &m : packets)
                out.add(m);
            packets.clear();
            volume = 0;
            return out;
        }
        Oil out = root.take(.11f * q);
        while (!packets.empty() && out.h() < q) {
            Oil &m = packets.back();
            float before = m.h();
            out.add(m.take(q - out.h()));
            volume += double(m.h()) - before;
            if (m.h() > 0)
                break;
            packets.pop_back();
        }
        if (packets.empty()) {
            volume = 0;
            out.add(root.take(q - out.h()));
        }
        return out;
    }
};
struct Tine {
    float u = 0, recess = 0, front = 0, flex = 0, flow = 0, bias = 0;
    float capacity = 0, track = 0;
    V2 pos{};
    float slip = 0, tilt = 0, deflect = 0, lock = 0;
    V2 sweep{};
    float offset = 0, bond = 0, head = 0, shove = 0;
    Oil sideflow, roll;
    float normal = 0, contact = 0, last = 0, bend = 0;
    V2 anchor{};
    float depth = 0, root = 0, row = 0, shear = 0, channel = 0, drag = 0;
    float spring = 0, grip = 0;
    Reservoir core;
    Oil foot, bead, plug, tongue, wick;
    float opened = 0;
    float last_p = 0, gate = 0;
    float clump = 0, adhesion = 0, crown = 0;
    float grit = 0, parting = 0, loose = 0;
    Oil web;
    uint32_t breaks = 0;
};
struct Brush {
    Head head;
    bool leaf;
    int lanes = 1, columns = 0;
    float width, spacing, pitch;
    uint32_t seed;
    std::vector<Tine> tips;
    struct Span {
        int start, end;
    };
    // In a local simulation only a subset of columns of each sheet
    // needs fine integration. On the primary grid use entire sheets.
    std::vector<Span> sheets;
    // Divide the physical ferrule into filaments once. Even a blade has
    // bins for the parcels along its edge. None depend on the support.
    float diameter_um() const { return std::min(hair_um(), spacing * lanes * pitch); }
    float toe_um() const {
        // A narrow tuft tapers. Limit overlap by the projected spacing
        // across all its rows. The flat steel edge is continuous.
        float rad = std::clamp(.32f * hair_um(), 16.f, 30.f);
        return std::max(.5f, std::min(rad, .75f * spacing * pitch));
    }
    float station_um() const {
        return std::min(head == Head::blade ? 15.f : 19.f, toe_um());
    }
    float hair_um() const {
        switch (head) {
        case Head::blade: return 32;
        case Head::scumble: return 107;
        case Head::hog: return 79;
        case Head::badger: return 53;
        case Head::round: return 46;
        case Head::mop: return 74;
        default: return 63;
        }
    }
    Brush(float size, Head type, float pitch_um, uint32_t salt)
        : head(type == Head::spring ? Head::blade : type), leaf(type == Head::spring),
          width(size), pitch(pitch_um), seed(salt) {
        // Each row is a sheet of deformable hairs, with independent
        // paint, contact and capillary bundles. The drawing weight of
        // a tine is divided by the number of sheets, preserving width.
        lanes = head == Head::blade ? 1 : (head == Head::mop || head == Head::badger ? 5 : 3);
        float resolution =
            lanes > 1 ? std::clamp(75 / pitch, 1.38f, 1.67f) : std::clamp(46 / pitch, .55f, .74f);
        columns = std::clamp(int(std::ceil(width / resolution)), 6, 16384);
        if constexpr (fibres)
            columns = std::clamp(int(std::round(width * pitch / hair_um())), 6, 16384);
        const int n = columns * lanes;
        spacing = width / n;
        tips.resize(n);
        for (int i = 0; i < n; i += columns)
            sheets.push_back({i, i + columns});
        const float length = 4.2f * width + 3500 / pitch;
        for (int i = 0; i < n; ++i) {
            Tine &a = tips[i];
            int lane = i / columns;
            uint32_t layer = seed + uint32_t(lane) * 13721;
            float fraction =
                lanes > 1 ? (lane + .5f + .33f * random_signed(layer + uint32_t(i))) / lanes : .5f;
            a.u = (i % columns + fraction) * 2 / columns - 1;
            a.depth = 2 * fraction - 1;
            float x = .5f * a.u * width * pitch;
            auto tuft = [&](int k) {
                uint32_t s = layer + 171u * k;
                return .60f * noise(x / 410, s) + .70f * noise(x / 165, s + 1) + .51f * noise(x / 71, s + 2);
            };
            float bunch = tuft(0), fiber = tuft(1);
            a.recess = .16f * bunch + .12f * fiber + .09f * noise(x / 54, seed + 29);
            a.spring = tuft(10);
            a.grip = tuft(11);
            a.flow = std::max(.24f, 1 + .44f * fiber + .21f * tuft(3));
            a.flex = std::max(.32f, 1 + .32f * bunch + .21f * tuft(4));
            a.front = .052f * tuft(5) + .032f * tuft(6);
            a.bias = (31 * tuft(7) + 14 * fiber) / pitch;
            if (head == Head::blade) {
                a.recess = 0;
                a.flow = 1;
                a.front = 0;
                a.flex = 0;
                a.bias = 0;
            }
            float root = x / (head == Head::scumble ? 1470.f : 735.f);
            a.grit = noise(root, seed + 110);
            a.root = .53f * noise(x / 890, seed + 130) + .47f * noise(x / 401, seed + 103) +
                     .18f * noise(x / 184, seed + 107);
            a.row = .67f * a.depth + .43f * random_signed(seed + uint32_t(i) * 17) + .29f * tuft(17);
            a.front += .029f * a.root;
            a.recess += .073f * a.depth + .077f * tuft(21);
            a.channel = .87f * tuft(18) + .41f * a.root;
            a.loose = tuft(13);
            // The bonds to the next tine are nonuniform, even in a new brush.
            a.parting = random_signed(seed + uint32_t(i) * 13 + 244);
            if (head == Head::badger) {
                a.recess *= .34f;
                a.flex *= 1.23f;
                a.front *= .73f;
            }
            if (head == Head::scumble) {
                a.recess += .19f * a.grit + .125f * a.loose;
                a.front += .07f * a.grit;
                a.flex *= .62f;
                a.flow = std::max(.02f, 1 + .71f * fiber + .39f * a.grit);
            }
            a.capacity = length * spacing * std::max(.28f, 1 + .25f * tuft(8));
        }
    }
    void couple(float travel, float p, float skew, float lean) {
        if (head == Head::blade)
            return;
        float ds = travel * pitch, dx = spacing * lanes * pitch;
        float clumpLength = std::min(width * pitch * .23f, head == Head::scumble ? 1020.f : 550.f);
        float tuftLength = std::max(dx, clumpLength);
        // Recurring groups of bristles pulled together by oil. A bond
        // is extended on spreading, or lost to transverse shear. Relax
        // toward the centroid instead of snapping at a change of group.
        for (auto row : sheets) {
            int start = row.start;
            for (int i = start; i < row.end; ++i) {
                Tine &a = tips[i];
                float wet =
                    clamp((a.bead.h() + a.foot.h()) / (spacing * (255 + .034f * width * pitch) * 39 / pitch));
                float force = clamp(p + .61f * a.u * lean);
                float strain = std::abs(skew) * (.62f + .24f * a.grit);
                float pull = (.26f + .74f * wet) * clamp(1.3f - .87f * force - .71f * strain);
                float interval = tuftLength * (.13f + .96f * pull);
                bool edge = i + 1 == row.end || a.parting > 1 - 2 * dx / interval ||
                            (i - start) * dx > tuftLength * 1.8f;
                if (!edge)
                    continue;
                float mean = .5f * (a.u + tips[start].u);
                float flex = .55f * (a.grit + tips[start].grit);
                float bond = clamp(ds / (172.f + .5f * tuftLength));
                float longResponse = clamp(ds / (537.f + tuftLength));
                for (int j = start; j <= i; ++j) {
                    Tine &b = tips[j];
                    float buckle = skew * (b.flow - .8f) + .37f * flex * lean;
                    float motion = std::min(width * .033f, 181 / pitch) * buckle;
                    float amount = head == Head::scumble ? .61f : .21f;
                    b.adhesion += bond * (amount * pull - b.adhesion);
                    b.clump += bond * (b.adhesion * (mean - b.u) * .5f * width + motion - b.clump);
                    b.crown += longResponse * (clamp(.45f * force + .34f * strain) * flex - b.crown);
                }
                start = i + 1;
            }
        }
    }
#include "impasto_web.inc"
    double inventory() const {
        double q = 0;
        for (const Tine &a : tips)
            q += double(a.core.h()) + a.foot.h() + a.bead.h() + a.web.h();
        return q;
    }
    double wipe(float fraction) {
        double removed = 0;
        for (Tine &a : tips) {
            removed += a.web.take(a.web.h() * fraction).h();
            removed += a.foot.take(a.foot.h() * fraction).h();
            removed += a.bead.take(a.bead.h() * fraction).h();
            removed += a.core.take(a.core.h() * fraction).h();
        }
        return removed;
    }
    void prime(Tine &a, float q) {
        float contact = head == Head::blade ? std::min(1350.f, 200 + .155f * width * pitch) / pitch
                                            : width * .09f + 290 / pitch;
        a.bead.add(a.core.take(q * std::min(.23f, contact * spacing / a.capacity)));
    }
#include "impasto_fold.inc"
    void dip(const Oil *colors, int n, float amount, float thickness, uint32_t count, float first, float last,
             double &supplied, double &wiped, int turns = -1, const float *parts = nullptr) {
        float band = last - first;
        std::vector<Charge> loads;
        uint32_t key = seed + count * 57u;
        for (Tine &a : tips) {
            float u = (.5f + .5f * a.u - first) / band;
            if (u < 0 || u > 1)
                continue;
            float x = .5f * a.u * width * pitch;
            float depth = std::max(.14f, 1 + .28f * noise(u * 4, key) + .19f * noise(x / 419, key + 4) +
                                             .2f * noise(x / 146, key + 3));
            if (head != Head::blade && head != Head::scumble) {
                depth *=
                    std::max(.037f, 1 + .51f * noise(x / 1092, key + 22) + .41f * noise(x / 390, key + 34) +
                                        .21f * a.channel + .21f * a.row - .24f * sq(sq(a.u)));
            }
            if (head == Head::scumble) {
                float load = amount + .5f * noise(x / 790, key + 16) + .28f * a.grit + .24f * a.loose;
                depth *= 1.36f * ramp((load + .06f) / .83f);
            }
            if (head == Head::blade)
                depth = std::max(.02f, 1 + .74f * noise(u * 3, key) + .54f * noise(x / 605, key + 4) +
                                           .26f * noise(x / 295, key + 3) + .13f * noise(x / 120, key + 7) -
                                           .35f * sq(a.u));
            if (lanes > 1) {
                float wet = 1 + .39f * a.depth * noise(x / 749, key + 34) + .18f * a.row;
                depth *= std::max(.11f, wet);
            }
            float q = thickness * amount * depth * a.capacity;
            if (q <= 0)
                continue;
            // Displaced oil remains on the palette, accounted with wipes.
            float cover = clamp(q / (thickness * a.capacity));
            wiped += a.web.take(a.web.h() * cover * .64f).h();
            wiped += a.foot.take(a.foot.h() * cover * .91f).h();
            wiped += a.core.take(a.core.h() * cover * .87f).h();
            supplied += q;
            wiped += a.bead.take(a.bead.h() * cover * .91f).h();
            if (turns >= 0) {
                a.core.add({}, 0);
                loads.push_back({int(&a - tips.data()), u, q});
                continue;
            }
            // A split dip has a feathered, irregular join.
            float at =
                std::clamp(u * n - .5f + .22f * noise(x / 117, key + 1) + .18f * noise(x / 320, key + 2) +
                               a.depth * (.31f * noise(x / 347, key + 5) + .19f),
                           0.f, float(n - 1));
            int i = int(at);
            float t = ramp((at - i - .34f) / .32f);
            Oil paint;
            paint.add(colors[i], 1 - t);
            paint.add(colors[std::min(i + 1, n - 1)], t);
            a.core.add(paint, q);
            prime(a, q);
        }
        if (turns >= 0)
            fold(loads, band, colors, n, parts, turns, key + 2567);
    }
};
struct Pose {
    float ms, x, y, pressure, angle, lean;
};
