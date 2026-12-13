// Studio optical lens & 3D virtual camera shader (OpenMP C++ port of mrsarac/ff-tracking lens.sksl).
// Performs per-pixel 3D ray-plane perspective projection onto a tilted oil panel plus
// golden-angle Vogel-spiral optical depth-of-field rack focus locked onto (focus_x, focus_y).
//
// RSI Step 1 Optimization:
// - Precomputed Vogel-spiral unit tables (6 / 10 / 16 taps) selected adaptively by CoC
// - Precomputed 256-entry spin (cos, sin) LUT + fast integer hash (zero trig/sqrt per pixel)
// - Hoisted perspective & scale constants
#pragma once

#include <cmath>
#include <cstdint>
#include <algorithm>

namespace bp_lens {

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

static inline uint32_t fast_hash_u32(uint32_t x, uint32_t y) {
    uint32_t h = x * 374761393u + y * 668265263u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return h ^ (h >> 16);
}

struct LensTables {
    float vogel6_x[6], vogel6_y[6];
    float vogel10_x[10], vogel10_y[10];
    float vogel16_x[16], vogel16_y[16];
    float spin_cos[256], spin_sin[256];

    LensTables() {
        const float golden = 2.39996323f;
        for (int i = 0; i < 6; ++i) {
            float r = std::sqrt((i + 0.5f) / 6.0f);
            float a = i * golden;
            vogel6_x[i] = std::cos(a) * r;
            vogel6_y[i] = std::sin(a) * r;
        }
        for (int i = 0; i < 10; ++i) {
            float r = std::sqrt((i + 0.5f) / 10.0f);
            float a = i * golden;
            vogel10_x[i] = std::cos(a) * r;
            vogel10_y[i] = std::sin(a) * r;
        }
        for (int i = 0; i < 16; ++i) {
            float r = std::sqrt((i + 0.5f) / 16.0f);
            float a = i * golden;
            vogel16_x[i] = std::cos(a) * r;
            vogel16_y[i] = std::sin(a) * r;
        }
        for (int i = 0; i < 256; ++i) {
            float a = (float)i * (6.28318530718f / 256.0f);
            spin_cos[i] = std::cos(a);
            spin_sin[i] = std::sin(a);
        }
    }
};

static inline const LensTables& tables() {
    static const LensTables t;
    return t;
}

// Bilinear RGB sample from src (src_w x src_h x 3 uint8) with edge clamping (zero black border leaks).
static inline void sample_rgb(
    const uint8_t* __restrict src, int src_w, int src_h, float max_x, float max_y,
    float qx, float qy,
    float& r, float& g, float& b
) {
    float cx = clampf(qx, 0.0f, max_x);
    float cy = clampf(qy, 0.0f, max_y);
    int x0 = (int)cx;
    int y0 = (int)cy;
    int x1 = x0 + 1 < src_w ? x0 + 1 : src_w - 1;
    int y1 = y0 + 1 < src_h ? y0 + 1 : src_h - 1;
    float fx = cx - (float)x0;
    float fy = cy - (float)y0;
    float ifx = 1.0f - fx;
    float ify = 1.0f - fy;
    float w00 = ifx * ify;
    float w10 = fx * ify;
    float w01 = ifx * fy;
    float w11 = fx * fy;

    const size_t row0 = (size_t)y0 * (size_t)src_w;
    const size_t row1 = (size_t)y1 * (size_t)src_w;
    const uint8_t* p00 = src + (row0 + (size_t)x0) * 3;
    const uint8_t* p10 = src + (row0 + (size_t)x1) * 3;
    const uint8_t* p01 = src + (row1 + (size_t)x0) * 3;
    const uint8_t* p11 = src + (row1 + (size_t)x1) * 3;

    r = p00[0] * w00 + p10[0] * w10 + p01[0] * w01 + p11[0] * w11;
    g = p00[1] * w00 + p10[1] * w10 + p01[1] * w01 + p11[1] * w11;
    b = p00[2] * w00 + p10[2] * w10 + p01[2] * w01 + p11[2] * w11;
}

} // namespace bp_lens

extern "C" void bp_studio_lens_frame(
    const uint8_t* src_rgb,
    int src_w,
    int src_h,
    uint8_t* out_rgb,
    int out_w,
    int out_h,
    float aim_x_norm,
    float aim_y_norm,
    float zoom,
    float tilt_x_rad,
    float tilt_y_rad,
    float roll_rad,
    float focus_x_norm,
    float focus_y_norm,
    float blur_strength,
    float vignette_strength
) {
    using namespace bp_lens;
    const LensTables& tbl = tables();

    const float FOCAL = 1.75f;
    const float lw = (float)src_w;
    const float lh = (float)src_h;
    const float rw = (float)out_w;
    const float rh = (float)out_h;
    const float inv_rh = 1.0f / rh;
    const float inv_rw = 1.0f / rw;
    const float max_x = (float)(src_w - 1) - 1e-4f;
    const float max_y = (float)(src_h - 1) - 1e-4f;

    // 3D rotation matrix R = Rz * Ry * Rx (matching ff-tracking lens.sksl)
    float cx = std::cos(tilt_x_rad), sx = std::sin(tilt_x_rad);
    float cy = std::cos(tilt_y_rad), sy = std::sin(tilt_y_rad);
    float cz = std::cos(roll_rad),   sz = std::sin(roll_rad);

    float eu_x = cz * cy;
    float eu_y = sz * cy;
    float eu_z = -sy;

    float ev_x = cz * sy * sx - sz * cx;
    float ev_y = sz * sy * sx + cz * cx;
    float ev_z = cy * sx;

    float n_x  = cz * sy * cx + sz * sx;
    float n_y  = sz * sy * cx - cz * sx;
    float n_z  = cy * cx;

    float tilt_mag = std::hypot(tilt_x_rad, tilt_y_rad) + std::fabs(roll_rad);
    float safe_zoom = std::max(zoom, 1.0f + 0.65f * tilt_mag);
    float K = FOCAL * lh / safe_zoom;

    float margin_x = (0.5f / safe_zoom) * lw;
    float margin_y = (0.5f / safe_zoom) * lh;
    float aim_x = clampf(aim_x_norm * lw, margin_x, lw - margin_x);
    float aim_y = clampf(aim_y_norm * lh, margin_y, lh - margin_y);
    float foc_x = clampf(focus_x_norm * lw, 0.0f, lw);
    float foc_y = clampf(focus_y_norm * lh, 0.0f, lh);

    float fl_x = (foc_x - aim_x) / K;
    float fl_y = (foc_y - aim_y) / K;
    float zf = 1.0f + eu_z * fl_x + ev_z * fl_y;
    float p0_dot_n = n_z;
    const float coc_scale = blur_strength * 150.0f;
    const float r_src_scale = lh / (safe_zoom * rh);
    const bool do_blur = (blur_strength > 1e-4f);
    const bool do_vig = (vignette_strength > 1e-4f);
    const float lum_r = 0.299f / 255.0f;
    const float lum_g = 0.587f / 255.0f;
    const float lum_b = 0.114f / 255.0f;

    #pragma omp parallel for schedule(static)
    for (int py = 0; py < out_h; ++py) {
        float sy_ndc = ((float)py + 0.5f - 0.5f * rh) * inv_rh;
        float vy = ((float)py * inv_rw * (rw * inv_rh) - 0.5f) * 2.0f; // unused when !do_vig
        if (do_vig) {
            vy = ((float)py * inv_rh - 0.5f) * 2.0f;
        }
        float vy2 = vy * vy;
        float base_dn = sy_ndc * n_y + FOCAL * n_z;
        uint8_t* __restrict row_out = out_rgb + (size_t)py * (size_t)out_w * 3;

        for (int px = 0; px < out_w; ++px) {
            float sx_ndc = ((float)px + 0.5f - 0.5f * rw) * inv_rh;
            float dn = sx_ndc * n_x + base_dn;
            if (dn < 1e-4f) dn = 1e-4f;
            float t_hit = p0_dot_n / dn;
            float hx = sx_ndc * t_hit;
            float hy = sy_ndc * t_hit;
            float hz = FOCAL * t_hit;
            float dz = hz - 1.0f;

            float loc_u = hx * eu_x + hy * eu_y + dz * eu_z;
            float loc_v = hx * ev_x + hy * ev_y + dz * ev_z;
            float bx = aim_x + loc_u * K;
            float by = aim_y + loc_v * K;

            float r = 0.0f, g = 0.0f, b = 0.0f;
            float coc = do_blur ? clampf(coc_scale * std::fabs(1.0f - zf / hz), 0.0f, 18.0f) : 0.0f;

            if (coc < 0.35f) {
                sample_rgb(src_rgb, src_w, src_h, max_x, max_y, bx, by, r, g, b);
            } else {
                float r_src = coc * r_src_scale * hz;
                uint32_t h_idx = fast_hash_u32((uint32_t)px, (uint32_t)py) & 255u;
                float cs = tbl.spin_cos[h_idx] * r_src;
                float sn = tbl.spin_sin[h_idx] * r_src;

                const float* vx_arr;
                const float* vy_arr;
                int taps;
                if (coc < 2.2f) {
                    vx_arr = tbl.vogel6_x; vy_arr = tbl.vogel6_y; taps = 6;
                } else if (coc < 5.5f) {
                    vx_arr = tbl.vogel10_x; vy_arr = tbl.vogel10_y; taps = 10;
                } else {
                    vx_arr = tbl.vogel16_x; vy_arr = tbl.vogel16_y; taps = 16;
                }

                float ar = 0.0f, ag = 0.0f, ab = 0.0f, wsum = 0.0f;
                for (int i = 0; i < taps; ++i) {
                    float ux = vx_arr[i];
                    float uy = vy_arr[i];
                    float ox = ux * cs - uy * sn;
                    float oy = ux * sn + uy * cs;
                    float tr, tg, tb;
                    sample_rgb(src_rgb, src_w, src_h, max_x, max_y, bx + ox, by + oy, tr, tg, tb);
                    float lum = lum_r * tr + lum_g * tg + lum_b * tb;
                    float w = 1.0f + 1.8f * lum * lum;
                    ar += tr * w;
                    ag += tg * w;
                    ab += tb * w;
                    wsum += w;
                }
                float invw = 1.0f / wsum;
                r = ar * invw;
                g = ag * invw;
                b = ab * invw;
            }

            if (do_vig) {
                float vx = ((float)px * inv_rw - 0.5f) * 2.0f;
                float vig = 1.0f - vignette_strength * clampf(vx * vx + vy2, 0.0f, 1.5f);
                r *= vig; g *= vig; b *= vig;
            }

            row_out[px * 3 + 0] = (uint8_t)clampf(r + 0.5f, 0.0f, 255.0f);
            row_out[px * 3 + 1] = (uint8_t)clampf(g + 0.5f, 0.0f, 255.0f);
            row_out[px * 3 + 2] = (uint8_t)clampf(b + 0.5f, 0.0f, 255.0f);
        }
    }
}
