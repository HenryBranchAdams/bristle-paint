// Binary archive fields are explicit. No native objects, pointers, padding
// or cached acceleration structures are serialized.
Plate *bp_plate_new(int w, int h, float pitch, int spectral, int paths) noexcept {
    try {
        auto s = std::make_unique<Plate>(w, h, pitch, spectral);
        if (paths)
            s->paths.resize(s->surface.size());
        return s.release();
    } catch (...) {
        return nullptr;
    }
}
void bp_plate_plane(Plate *s, int channel, int start, int count, float *data, int load) {
    for (int i = start; i < start + count; ++i, ++data) {
        auto &pixel = s->surface[i];
        float &slot = channel == 6   ? s->paths[i].x
                      : channel == 7 ? s->paths[i].y
                      : channel == 8 ? s->paths[i].z
                      : channel == 1 ? pixel.alpha
                      : channel == 2 ? pixel.pigment.x
                      : channel == 3 ? pixel.pigment.y
                      : channel == 4 ? pixel.pigment.z
                                     : s->cell(i % s->w, i / s->w);
        if (load)
            slot = *data;
        else
            *data = channel == 5 ? slot * s->pitch : slot;
    }
}
void bp_plate_bands(Plate *s, int start, int count, uint16_t *data, int load) {
    for (int i = start; i < start + count; ++i, data += 31) {
        if (load)
            std::copy_n(data, 31, s->bands[i].begin());
        else
            std::copy_n(s->bands[i].begin(), 31, data);
    }
}
int bp_plate_valid(const Plate *s) noexcept {
    for (int i = 0; i < s->w * s->h; ++i) {
        auto &a = s->surface[i];
        if (!s->paths.empty()) {
            auto p = s->paths[i];
            if (!(p.x >= 0 && p.x <= 300 && p.y >= 0 && p.y <= 300 && p.z >= 0 && p.z <= 300))
                return 0;
        }
        auto valid = [](float q) { return q >= 0 && q <= 1; };
        if (!valid(a.pigment.x) || !valid(a.pigment.y) || !valid(a.pigment.z) ||
            !(a.alpha >= .001f && a.alpha <= 1) || !(std::abs(s->cell(i % s->w, i / s->w)) <= 1e5f))
            return 0;
    }
    return 1;
}
int bp_plate_finish(Plate *s) noexcept {
    if (!bp_plate_valid(s))
        return 0;
    try {
        s->build();
        return 1;
    } catch (...) {
        return -1;
    }
}
// Earlier journals expose their physical surface, glaze depth, GGX
// roughness and 8-bit sRGB albedo. Do not fabricate spectra for them.
Plate *bp_plate_legacy(int w, int h, float pitch, const uint8_t *rgb, const float *z, const float *glaze,
                       const float *alpha) noexcept {
    try {
        auto s = std::make_unique<Plate>(w, h, pitch, false);
        float table[256];
        for (int i = 0; i < 256; ++i) {
            float v = i / 255.f;
            table[i] = v <= .04045f ? v / 12.92f : std::pow((v + .055f) / 1.055f, 2.4f);
        }
        for (int i = 0; i < w * h; ++i, rgb += 3) {
            s->cell(i % w, i / w) = (z[i] + glaze[i]) / pitch;
            V3 pigment{table[rgb[0]], table[rgb[1]], table[rgb[2]]};
            s->surface[i] = {pigment, std::clamp(alpha[i], .001f, 1.f), {}, 1};
        }
        s->build();
        return s.release();
    } catch (...) {
        return nullptr;
    }
}
