// A dried 31-band spectrum is smooth both across wavelengths and
// between neighbouring cells. Take two differences across wavelengths,
// then one along the page, all modulo 2^16. These are exactly the
// checkpoint residuals. Store sixteen of them at a time at the minimum
// common width. No spectral approximation or new quantization.
struct FixedLight {
    static constexpr int cells = 128;
    using Band = std::array<uint16_t, 31>;
    using Spectra = std::array<Band, cells>;
    using Codes = std::array<uint16_t, cells * 31>;
    std::vector<uint8_t> packed;

    static Codes predict(const Spectra &r) {
        Codes codes;
        for (int k = 0; k < 31; ++k) {
            int previous = 0;
            for (int i = 0; i < cells; ++i) {
                int curvature = r[i][k] - (k ? 2 * r[i][k - 1] : 0) + (k > 1 ? r[i][k - 2] : 0);
                uint16_t d = uint16_t(curvature - previous);
                codes[k * cells + i] = uint16_t((d << 1) ^ -int(d >> 15));
                previous = curvature;
            }
        }
        return codes;
    }
    static constexpr size_t group = 16;
    explicit FixedLight(const Codes &codes) {
        std::array<uint8_t, sizeof(Codes) + sizeof(Codes) / (group * 2)> out;
        size_t pos = 0;
        for (size_t i = 0; i < codes.size(); i += group) {
            unsigned mask = 0;
            for (size_t k = 0; k < group; ++k)
                mask |= codes[i + k];
            unsigned bits = 0;
            while (mask) {
                ++bits;
                mask >>= 1;
            }
            out[pos++] = uint8_t(bits);
            unsigned held = 0, word = 0;
            for (size_t k = 0; k < group; ++k) {
                word |= unsigned(codes[i + k]) << held;
                held += bits;
                while (held >= 8) {
                    out[pos++] = uint8_t(word);
                    held -= 8;
                    word >>= 8;
                }
            }
        }
        packed.assign(out.begin(), out.begin() + pos);
    }
    Codes unpack() const {
        Codes codes;
        size_t pos = 0;
        for (size_t i = 0; i < codes.size(); i += group) {
            unsigned bits = packed[pos++], mask = (1u << bits) - 1;
            unsigned held = 0, word = 0;
            for (size_t k = 0; k < group; ++k) {
                while (held < bits) {
                    word |= unsigned(packed[pos++]) << held;
                    held += 8;
                }
                codes[i + k] = uint16_t(word & mask);
                held -= bits;
                word >>= bits;
            }
        }
        return codes;
    }
    void expand(Spectra &r) const {
        auto codes = unpack();
        for (int k = 0; k < 31; ++k) {
            uint16_t curvature = 0;
            for (int i = 0; i < cells; ++i) {
                int x = codes[k * cells + i];
                curvature = uint16_t(curvature + ((x >> 1) ^ -(x & 1)));
                r[i][k] = uint16_t(curvature + (k ? 2 * r[i][k - 1] : 0) - (k > 1 ? r[i][k - 2] : 0));
            }
        }
    }

    // Readers scan across rows. Keep just the last immutable page per
    // optical worker. The strong reference prevents address reuse, even
    // if a fork is closed and a new painting immediately takes its place.
    static const Band *band(const std::shared_ptr<const FixedLight> &page, int n) {
        thread_local std::shared_ptr<const FixedLight> previous;
        thread_local Spectra data;
        if (previous != page) {
            page->expand(data);
            previous = page;
        }
        return &data[n];
    }
};
