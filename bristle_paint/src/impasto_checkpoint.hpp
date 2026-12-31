// A checkpoint accelerates continuation on the same build. The portable
// source of truth remains the journal. Stream explicit fields, never
// native pointers, object padding, transient contacts or render caches.
// In particular, rebuild each wet stack from bottom to top and allocate
// its links locally. No file-provided offset is ever dereferenced.
struct Checkpoint {
    using Transfer = int (*)(void *, int);
    bool load, with_tilt;
    Transfer transfer;
    std::vector<unsigned char> buffer;
    int pos = 0, end = 0;
    Checkpoint(bool reading, bool tilt, Transfer call)
        : load(reading), with_tilt(tilt), transfer(call), buffer(1 << 20) {}
    static void require(bool valid) {
        if (!valid)
            throw std::runtime_error("invalid oil checkpoint");
    }
    void flush() {
        if (load)
            require(pos == end);
        else if (pos)
            require(transfer(buffer.data(), pos) == pos);
        pos = 0;
    }
    void bytes(void *data, size_t count) {
        auto *p = static_cast<unsigned char *>(data);
        while (count) {
            if (load && pos == end) {
                end = transfer(buffer.data(), int(buffer.size()));
                require(end > 0 && end <= int(buffer.size()));
                pos = 0;
            } else if (!load && pos == int(buffer.size()))
                flush();
            size_t n = std::min(count, (load ? size_t(end) : buffer.size()) - pos);
            if (load)
                std::memcpy(p, buffer.data() + pos, n);
            else
                std::memcpy(buffer.data() + pos, p, n);
            p += n;
            pos += int(n);
            count -= n;
        }
    }
    template<class... T> void fields(T &...args) {
        static_assert((std::is_trivially_copyable_v<T> && ...));
        (bytes(&args, sizeof(T)), ...);
    }
    template<class T> void expect(T value) {
        auto actual = value;
        fields(actual);
        require(value == actual);
    }
    bool present(bool value) {
        uint8_t flag = value;
        fields(flag);
        require(flag <= 1);
        return flag != 0;
    }
    void oil(Oil &m) {
        fields(m.v);
        if (load) {
            require(m.h() >= 0);
            for (float x : m.v)
                require(std::abs(x) < 1e27f);
        }
    }
    void rack(Brush &b) {
        expect(b.seed);
        expect(b.width);
        expect(uint32_t(b.head));
        expect(uint32_t(b.tips.size()));
        for (auto &a : b.tips) {
            // The named tool regenerates its dry geometry. Persist the
            // menisci, bonds and all paint, including the ordered heel.
            fields(a.clump, a.adhesion, a.crown, a.breaks, a.core.volume);
            // Another stroke resets tilt. Combing before that stroke
            // instead uses it to partition a bridge between its hairs.
            if (with_tilt) {
                fields(a.tilt);
                require(std::abs(a.tilt) < 1e7f);
            }
            require(std::abs(a.clump) < 1e7f && std::abs(a.adhesion) < 1e7f &&
                    std::abs(a.crown) < 1e7f && std::abs(a.core.volume) < 1e27);
            oil(a.foot);
            oil(a.bead);
            oil(a.web);
            oil(a.core.root);
            uint32_t count = uint32_t(a.core.packets.size());
            fields(count);
            require(count <= 256);
            if (load)
                a.core.packets.resize(count);
            double volume = 0;
            for (auto &m : a.core.packets) {
                oil(m);
                volume += m.h();
            }
            require(std::abs(volume - a.core.volume) < 1e-4 * (1 + volume));
        }
    }
    // Fixed spectra are smooth both across wavelength and along the
    // panel. Reversible second differences in wavelength followed by
    // first differences across each row of a page leave mostly small
    // signed residuals. All arithmetic wraps modulo 2^16.
    void spectra(Bed::Solid &base) {
        std::array<uint8_t, Bed::block * 31 * 2> packed;
        if (load)
            fields(packed);
        for (int k = 0; k < 31; ++k) {
            uint16_t previous = 0;
            for (int i = 0; i < Bed::block; ++i) {
                auto &r = base.light[i];
                int j = k * Bed::block + i;
                int u = j + Bed::block * 31;
                int prediction = previous + (k ? 2 * r[k - 1] : 0) - (k > 1 ? r[k - 2] : 0);
                if (load) {
                    int x = packed[j] + 256 * packed[u];
                    r[k] = uint16_t(prediction + ((x >> 1) ^ -(x & 1)));
                } else {
                    uint16_t d = uint16_t(int(r[k]) - prediction);
                    int x = (d << 1) ^ -(d >> 15);
                    packed[j] = uint8_t(x);
                    packed[u] = uint8_t(uint16_t(x) >> 8);
                }
                previous = uint16_t(previous + int(r[k]) - prediction);
            }
        }
        if (!load)
            fields(packed);
    }
    void solid(Bed::Solid &base, bool scatter) {
        fields(base.dry, base.alpha);
        spectra(base);
        if (scatter) {
            if (load)
                base.moments = std::make_unique<Bed::Moments>();
            fields(*base.moments);
        }
        if (load)
            for (int j = 0; j < Bed::block; j++) {
                require(base.dry[j] >= 0 && base.dry[j] < 1e16f);
                require(base.alpha[j] >= 0 && base.alpha[j] <= 2);
                if (scatter) {
                    auto m = (*base.moments)[j];
                    require(m.x >= 0 && m.x <= 40000 && m.y >= 0 && m.y <= 40000 &&
                            m.z >= 0 && m.z <= 40000);
                }
            }
    }
    void column(Site &c, Coats &store, uint32_t stroke) {
        fields(c.last_shear, c.mark, c.buried);
        oil(c.top);
        if (load) {
            require(std::isfinite(c.last_shear) || c.last_shear == -INFINITY);
            require(c.mark <= stroke && c.buried >= 0 && c.buried < 1e16f);
            while (present(false)) {
                Oil m;
                oil(m);
                c.head = store.push(c.head, m);
                if (!c.base)
                    c.base = c.head;
                auto &layer = store[c.head];
                // Keep the actual accumulated depth. Summing rounded
                // thicknesses again can change a future shallow cut.
                fields(layer.depth);
                require(layer.depth >= 0 && layer.depth < 1e16f);
            }
            require(c.buried == (c.head ? store[c.head].depth : 0));
        } else {
            const Coats &stack = store;
            for (auto id = c.base; id; id = stack[id].above) {
                present(true);
                auto layer = stack[id];
                oil(layer.oil);
                fields(layer.depth);
            }
            present(false);
        }
    }
    void panel(Panel &p, bool linen) {
        expect(p.w);
        expect(p.h);
        expect(p.pitch);
        expect(p.seed);
        expect(uint32_t(pigments));
        expect(uint32_t(p.brushes.size()));
        expect(uint32_t(Bed::block));
        expect(uint32_t(linen));
        fields(p.elapsed, p.stroke, p.supplied, p.wiped, p.picked, p.moved, p.missed);
        for (double q : {p.elapsed, p.supplied, p.wiped, p.picked, p.moved, p.missed})
            require(std::isfinite(q) && q >= 0);
        auto &r = p.dirty;
        fields(r.x0, r.y0, r.x1, r.y1);
        require(r.x0 >= 0 && r.y0 >= 0 && r.x1 >= 0 && r.y1 >= 0 && r.x1 <= p.w && r.y1 <= p.h);
        for (auto &b : p.brushes)
            rack(b);
        auto &bed = p.bed;
        bool dried = present(bed.dried);
        if (load && dried) {
            bed.dried = true;
            for (float &x : p.palette.paper)
                x = uint16_t(65535 * x + .5f) * (1.f / 65535);
        }
        if (linen) {
            if (load)
                bed.linen = std::make_shared<std::vector<float>>(bed.size());
            require(bool(bed.linen));
            bytes(bed.linen->data(), size_t(bed.size()) * sizeof(float));
            if (load)
                for (float x : *bed.linen)
                    require(std::abs(x) < 1e5f);
        }
        for (int i = 0; i < int(bed.base.size()); ++i) {
            auto &base = bed.base[i];
            if (present(bool(base))) {
                require(dried);
                if (load)
                    base = std::make_shared<Bed::Solid>();
                solid(*base, p.lateral > 0);
            }
            if (!present(bed.wet.read(i) != nullptr))
                continue;
            for (int j = 0; j < bed.extent(i); ++j) {
                int n = i * Bed::block + j;
                if (load)
                    column(bed[n], p.store, p.stroke);
                else {
                    Site c = static_cast<const Bed &>(bed)[n];
                    column(c, p.store, p.stroke);
                }
            }
        }
        flush();
    }
};
