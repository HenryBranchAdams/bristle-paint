#pragma once
// Studio relighting of the pigment and the upper oil surface. The glaze
// can smooth relief, change gloss and absorb light along its refracted path.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

#ifdef _OPENMP
#include <omp.h>
#endif

namespace bp_ggx {

static constexpr float kPi = 3.14159265358979323846f;
static constexpr float kIorOil = 1.50f;
static constexpr float kF0Oil = ((kIorOil - 1.0f) / (kIorOil + 1.0f)) *
                                ((kIorOil - 1.0f) / (kIorOil + 1.0f));
static constexpr float kAlphaPigment = 0.50f;
static constexpr float kAlphaGlaze = 0.05f;
static constexpr float kAlphaBare = 0.55f;

struct ColorLuts {
    float srgb_to_lin[256];
    uint8_t lin_to_srgb_u8[4097];

    ColorLuts() {
        for (int i = 0; i < 256; ++i) {
            float c = (float)i * (1.0f / 255.0f);
            srgb_to_lin[i] = (c <= 0.04045f) ? (c / 12.92f) : std::pow((c + 0.055f) / 1.055f, 2.4f);
        }
        for (int i = 0; i <= 4096; ++i) {
            float c = (float)i * (1.0f / 4096.0f);
            float s = (c <= 0.0031308f) ? (12.92f * c) : (1.055f * std::pow(c, 1.0f / 2.4f) - 0.055f);
            lin_to_srgb_u8[i] = (uint8_t)std::clamp(s * 255.0f + 0.5f, 0.0f, 255.0f);
        }
    }
};

static inline const ColorLuts& color_luts() {
    static const ColorLuts luts;
    return luts;
}

static inline uint8_t fast_lin_to_srgb_u8(float c, const ColorLuts& luts) {
    float cl = std::clamp(c, 0.0f, 1.0f);
    int idx = (int)(cl * 4096.0f + 0.5f);
    return luts.lin_to_srgb_u8[idx];
}

inline void dir_vec(float az_deg, float el_deg, float &lx, float &ly, float &lz) {
    float az = az_deg * (kPi / 180.0f);
    float el = el_deg * (kPi / 180.0f);
    float ce = std::cos(el);
    lx = ce * std::cos(az);
    ly = -ce * std::sin(az);
    lz = std::sin(el);
}

inline void half_vec(float lx, float ly, float lz, float vx, float vy, float vz,
                     float &hx, float &hy, float &hz) {
    hx = lx + vx;
    hy = ly + vy;
    hz = lz + vz;
    float inv = 1.0f / std::sqrt(hx * hx + hy * hy + hz * hz + 1e-12f);
    hx *= inv;
    hy *= inv;
    hz *= inv;
}

inline float schlick_fresnel(float cos_t, float f0 = kF0Oil) {
    float m = std::clamp(1.0f - cos_t, 0.0f, 1.0f);
    float m2 = m * m;
    return f0 + (1.0f - f0) * (m2 * m2 * m);
}

inline float ggx_spec(float ndotl, float ndotv, float ndoth, float vdoth, float alpha) {
    float a = std::max(alpha, 0.02f);
    float a2 = a * a;
    float denom_d = ndoth * ndoth * (a2 - 1.0f) + 1.0f;
    float D = a2 / (kPi * denom_d * denom_d + 1e-12f);
    float k = (a + 1.0f) * (a + 1.0f) * 0.125f;
    float g_l = ndotl / (ndotl * (1.0f - k) + k + 1e-12f);
    float g_v = ndotv / (ndotv * (1.0f - k) + k + 1e-12f);
    float F = schlick_fresnel(vdoth, kF0Oil);
    float spec = (D * g_l * g_v * F) / std::max(4.0f * ndotl * ndotv, 1e-5f);
    return (ndotl > 0.0f) ? (spec * ndotl) : 0.0f;
}

inline float snell_cos(float cos_i) {
    float c = std::clamp(cos_i, 0.0f, 1.0f);
    float sin2_t = (1.0f - c * c) / (kIorOil * kIorOil);
    return std::sqrt(std::max(1.0f - sin2_t, 1e-4f));
}

inline void gaussian_blur_f32(const float *src, float *dst, int w, int h, float sigma) {
    const int n = w * h;
    if (sigma <= 1e-4f) {
        std::copy(src, src + n, dst);
        return;
    }
    int rad = std::max(1, int(std::ceil(3.5f * sigma)));
    std::vector<float> kern(2 * rad + 1);
    float sum = 0.0f;
    float inv2s2 = 0.5f / (sigma * sigma);
    for (int k = -rad; k <= rad; ++k) {
        float v = std::exp(-float(k * k) * inv2s2);
        kern[k + rad] = v;
        sum += v;
    }
    for (float &v : kern) v /= sum;

    std::vector<float> tmp(n);
    #pragma omp parallel for schedule(static) if(n >= 32768)
    for (int y = 0; y < h; ++y) {
        const float *row = src + y * w;
        float *out = tmp.data() + y * w;
        for (int x = 0; x < w; ++x) {
            float acc = 0.0f;
            for (int k = -rad; k <= rad; ++k) {
                int xx = std::clamp(x + k, 0, w - 1);
                acc += row[xx] * kern[k + rad];
            }
            out[x] = acc;
        }
    }
    #pragma omp parallel for schedule(static) if(n >= 32768)
    for (int y = 0; y < h; ++y) {
        float *out = dst + y * w;
        for (int x = 0; x < w; ++x) {
            float acc = 0.0f;
            for (int k = -rad; k <= rad; ++k) {
                int yy = std::clamp(y + k, 0, h - 1);
                acc += tmp[yy * w + x] * kern[k + rad];
            }
            out[x] = acc;
        }
    }
}

inline void compute_normals(const float *h_map, int w, int h, float pitch_um,
                            float relief_gain, const float *gain_scale_map,
                            float *nx_out, float *ny_out, float *nz_out) {
    const float inv_pitch = 1.0f / std::max(1.0f, pitch_um);
    const int n = w * h;
    #pragma omp parallel for schedule(static) if(n >= 32768)
    for (int y = 0; y < h; ++y) {
        int ym = (y > 0) ? (y - 1) : 0;
        int yp = (y + 1 < h) ? (y + 1) : (h - 1);
        float dy_div = (y > 0 && y + 1 < h) ? 0.5f : 1.0f;
        for (int x = 0; x < w; ++x) {
            int xm = (x > 0) ? (x - 1) : 0;
            int xp = (x + 1 < w) ? (x + 1) : (w - 1);
            float dx_div = (x > 0 && x + 1 < w) ? 0.5f : 1.0f;
            int idx = y * w + x;
            float gx = (h_map[y * w + xp] - h_map[y * w + xm]) * dx_div;
            float gy = (h_map[yp * w + x] - h_map[ym * w + x]) * dy_div;
            float sc = (gain_scale_map ? gain_scale_map[idx] : relief_gain) * inv_pitch;
            float nx = -gx * sc;
            float ny = -gy * sc;
            float nz = 1.0f;
            float inv = 1.0f / std::sqrt(nx * nx + ny * ny + nz * nz + 1e-12f);
            nx_out[idx] = nx * inv;
            ny_out[idx] = ny * inv;
            nz_out[idx] = nz * inv;
        }
    }
}

} // namespace bp_ggx

extern "C" {

// Full two-layer Callewaert GGX oil shader in native C++ with OpenMP + directional impasto self-shadowing.
// Optional pointers (roughness, glaze_um, glaze_abs_rgb) may be nullptr.
void bp_shade_oil_ggx(
    int w, int h,
    const uint8_t *albedo_u8,
    const float *depth_um,
    float pitch_um,
    float relief_gain,
    float az_deg, float el_deg,
    float sub_sigma, float top_sigma, float ao_sigma,
    float ao_strength, float ao_scale_um, float cov_scale_um,
    const float *roughness,
    const float *glaze_um,
    const float *glaze_abs_rgb,
    float vx_in, float vy_in, float vz_in,
    uint8_t *out_rgb_u8
) {
    using namespace bp_ggx;
    const int n = w * h;
    if (n <= 0 || !albedo_u8 || !depth_um || !out_rgb_u8) return;
    const ColorLuts& luts = color_luts();

    // 1. Dual-interface smoothed height fields & normals
    std::vector<float> h_sub(n), h_top(n), h_macro(n);
    gaussian_blur_f32(depth_um, h_sub.data(), w, h, sub_sigma);

    std::vector<float> nx_s(n), ny_s(n), nz_s(n);
    compute_normals(h_sub.data(), w, h, pitch_um, relief_gain, nullptr,
                    nx_s.data(), ny_s.data(), nz_s.data());

    std::vector<float> nx_t(n), ny_t(n), nz_t(n);
    const float bare_gain = relief_gain * 0.85f;
    if (glaze_um && std::none_of(glaze_um, glaze_um + n, [](float g) { return g > 0; }))
        glaze_um = nullptr;
    if (glaze_um) {
        std::vector<float> h_top_raw(n), h_strong(n), top_gain(n);
        #pragma omp parallel for schedule(static) if(n >= 32768)
        for (int i = 0; i < n; ++i) {
            float g = std::max(0.0f, glaze_um[i]);
            h_top_raw[i] = h_sub[i] + g;
        }
        gaussian_blur_f32(h_top_raw.data(), h_top.data(), w, h, std::max(top_sigma, sub_sigma + 0.8f));
        gaussian_blur_f32(h_top_raw.data(), h_strong.data(), w, h, std::max(top_sigma * 2.5f, 4.0f));
        #pragma omp parallel for schedule(static) if(n >= 32768)
        for (int i = 0; i < n; ++i) {
            float g = std::max(0.0f, glaze_um[i]);
            float gl = 1.0f - std::exp(-g / 18.0f);
            h_top[i] = h_top[i] * (1.0f - gl) + h_strong[i] * gl;
            top_gain[i] = bare_gain * (1.0f - gl) + relief_gain * 0.45f * gl;
        }
        compute_normals(h_top.data(), w, h, pitch_um, relief_gain, top_gain.data(),
                        nx_t.data(), ny_t.data(), nz_t.data());
    } else {
        gaussian_blur_f32(h_sub.data(), h_top.data(), w, h, std::max(top_sigma, sub_sigma + 0.8f));
        compute_normals(h_top.data(), w, h, pitch_um, bare_gain, nullptr,
                        nx_t.data(), ny_t.data(), nz_t.data());
    }

    gaussian_blur_f32(h_sub.data(), h_macro.data(), w, h, ao_sigma);

    std::vector<float> paint_mask(n);
    #pragma omp parallel for schedule(static) if(n >= 32768)
    for (int i = 0; i < n; ++i) {
        float pm = std::clamp(depth_um[i] / cov_scale_um, 0.0f, 1.0f);
        if (glaze_um) {
            float g = std::max(0.0f, glaze_um[i]);
            pm = std::max(pm, 1.0f - std::exp(-g / 12.0f));
        }
        paint_mask[i] = pm;
    }
    if (sub_sigma >= 0.8f) {
        std::vector<float> pm_blur(n);
        gaussian_blur_f32(paint_mask.data(), pm_blur.data(), w, h, 1.0f);
        paint_mask.swap(pm_blur);
    }

    // 2. Light & view vectors
    float vn = 1.0f / std::sqrt(vx_in * vx_in + vy_in * vy_in + vz_in * vz_in + 1e-12f);
    float vx = vx_in * vn, vy = vy_in * vn, vz = vz_in * vn;
    float kx, ky, kz, fx, fy, fz, px, py, pz;
    dir_vec(az_deg, el_deg, kx, ky, kz);
    dir_vec(112.0f, 37.0f, fx, fy, fz);
    dir_vec(302.0f, 58.0f, px, py, pz);

    // Precompute 4 directional horizon-shadow step offsets along (kx, ky) in pixel space
    float k_xy = std::hypot(kx, ky);
    float sdx = (k_xy > 1e-4f) ? (kx / k_xy) : 0.0f;
    float sdy = (k_xy > 1e-4f) ? (ky / k_xy) : 0.0f;
    const float tan_el = kz / std::max(k_xy, 1e-3f);
    const float shadow_steps[4] = {1.5f, 3.0f, 5.5f, 9.0f};
    int step_dx[4], step_dy[4];
    float step_rise_um[4];
    const float safe_pitch = std::max(1.0f, pitch_um);
    for (int s = 0; s < 4; ++s) {
        step_dx[s] = (int)std::round(sdx * shadow_steps[s]);
        step_dy[s] = (int)std::round(sdy * shadow_steps[s]);
        step_rise_um[s] = shadow_steps[s] * safe_pitch * tan_el / std::max(0.25f, relief_gain);
    }

    float hkx, hky, hkz, hpx, hpy, hpz;
    half_vec(kx, ky, kz, vx, vy, vz, hkx, hky, hkz);
    half_vec(px, py, pz, vx, vy, vz, hpx, hpy, hpz);
    float vdoth_key = std::clamp(vx * hkx + vy * hky + vz * hkz, 0.0f, 1.0f);
    float vdoth_panel = std::clamp(vx * hpx + vy * hpy + vz * hpz, 0.0f, 1.0f);

    static constexpr float kKeyR = 1.02f, kKeyG = 1.00f, kKeyB = 0.96f;
    static constexpr float kFillR = 0.94f, kFillG = 0.97f, kFillB = 1.03f;

    // 3. Per-pixel GGX + Fresnel + Beer-Lambert + directional impasto self-shadowing
    const float* __restrict h_sub_ptr = h_sub.data();
    #pragma omp parallel for schedule(static) if(n >= 16384)
    for (int y = 0; y < h; ++y) {
        const int row_base = y * w;
        for (int x = 0; x < w; ++x) {
            const int i = row_base + x;
            float nxs = nx_s[i], nys = ny_s[i], nzs = nz_s[i];
            float nxt = nx_t[i], nyt = ny_t[i], nzt = nz_t[i];

            float ndotl_key_s = std::clamp(nxs * kx + nys * ky + nzs * kz, 0.0f, 1.0f);
            float ndotl_fill_s = std::clamp(nxs * fx + nys * fy + nzs * fz, 0.0f, 1.0f);
            float ndotv_s = std::clamp(nxs * vx + nys * vy + nzs * vz, 1e-4f, 1.0f);

            float ndotl_key_t = std::clamp(nxt * kx + nyt * ky + nzt * kz, 0.0f, 1.0f);
            float ndotl_fill_t = std::clamp(nxt * fx + nyt * fy + nzt * fz, 0.0f, 1.0f);
            float ndotl_panel_t = std::clamp(nxt * px + nyt * py + nzt * pz, 0.0f, 1.0f);
            float ndotv_t = std::clamp(nxt * vx + nyt * vy + nzt * vz, 1e-4f, 1.0f);

            float h0 = h_sub_ptr[i];
            float furrow = std::clamp((h_macro[i] - h0) / ao_scale_um, 0.0f, 1.0f);
            float ao = 1.0f - ao_strength * furrow;

            // Directional 4-step impasto self-shadowing (zero effect on flat skin, crisp shadows behind thick ridges)
            float occ = 0.0f;
            for (int s = 0; s < 4; ++s) {
                int sx_i = std::clamp(x + step_dx[s], 0, w - 1);
                int sy_i = std::clamp(y + step_dy[s], 0, h - 1);
                float dh = h_sub_ptr[sy_i * w + sx_i] - h0 - step_rise_um[s];
                if (dh > 0.0f) {
                    float o = dh / (dh + 110.0f);
                    if (o > occ) occ = o;
                }
            }
            float key_vis = 1.0f - 0.22f * occ;

            float alpha_top;
            if (roughness) {
                // bp_surface already includes the glaze in measured roughness.
                alpha_top = std::clamp(roughness[i], kAlphaGlaze, kAlphaBare);
            } else {
                float cov = std::clamp(depth_um[i] / 65.0f, 0.0f, 1.0f);
                alpha_top = kAlphaBare * (1.0f - cov) + 0.18f * cov;
                if (glaze_um) {
                    const float g = std::max(0.0f, glaze_um[i]);
                    alpha_top = kAlphaGlaze + (alpha_top - kAlphaGlaze) * std::exp(-g / 18.0f);
                }
            }

            float pm = paint_mask[i];
            float ndoth_key_t = std::clamp(nxt * hkx + nyt * hky + nzt * hkz, 0.0f, 1.0f);
            float ndoth_panel_t = std::clamp(nxt * hpx + nyt * hpy + nzt * hpz, 0.0f, 1.0f);
            float ndoth_key_s = std::clamp(nxs * hkx + nys * hky + nzs * hkz, 0.0f, 1.0f);

            float spec_key_top = ggx_spec(ndotl_key_t, ndotv_t, ndoth_key_t, vdoth_key, alpha_top) * key_vis;
            float spec_panel_top = ggx_spec(ndotl_panel_t, ndotv_t, ndoth_panel_t, vdoth_panel,
                                            std::max(alpha_top, 0.14f));
            float spec_key_sub = ggx_spec(ndotl_key_s, ndotv_s, ndoth_key_s, vdoth_key, kAlphaPigment) * key_vis;

            float fl = schlick_fresnel(ndotl_key_t, kF0Oil);
            float fv = schlick_fresnel(ndotv_t, kF0Oil);
            float f_trans = (1.0f - fl * pm) * (1.0f - fv * pm);

            float tk_r = 1.0f, tk_g = 1.0f, tk_b = 1.0f;
            float tf_r = 1.0f, tf_g = 1.0f, tf_b = 1.0f;
            float ta_r = 1.0f, ta_g = 1.0f, ta_b = 1.0f;
            if (glaze_abs_rgb) {
                float ar = std::max(0.0f, glaze_abs_rgb[3 * i + 0]);
                float ag = std::max(0.0f, glaze_abs_rgb[3 * i + 1]);
                float ab = std::max(0.0f, glaze_abs_rgb[3 * i + 2]);
                if (ar + ag + ab > 1e-6f) {
                    // Color already includes the downward and return paths at
                    // normal incidence. Only account for extra travel at an angle.
                    auto extra = [](float cosine) { return 1.f / snell_cos(cosine) - 1.f; };
                    float eye = extra(ndotv_t);
                    float pf_k = extra(ndotl_key_t) + eye;
                    float pf_f = extra(ndotl_fill_t) + eye;
                    float pf_a = extra(0.7071f) + eye;
                    tk_r = std::exp(-ar * pf_k); tk_g = std::exp(-ag * pf_k); tk_b = std::exp(-ab * pf_k);
                    tf_r = std::exp(-ar * pf_f); tf_g = std::exp(-ag * pf_f); tf_b = std::exp(-ab * pf_f);
                    ta_r = std::exp(-ar * pf_a); ta_g = std::exp(-ag * pf_a); ta_b = std::exp(-ab * pf_a);
                }
            }

            float k_scale = 0.56f * ndotl_key_s * ao * f_trans * key_vis;
            float diff_r = 0.54f * ao * ta_r + k_scale * kKeyR * tk_r + 0.18f * ndotl_fill_s * kFillR * tf_r;
            float diff_g = 0.54f * ao * ta_g + k_scale * kKeyG * tk_g + 0.18f * ndotl_fill_s * kFillG * tf_g;
            float diff_b = 0.54f * ao * ta_b + k_scale * kKeyB * tk_b + 0.18f * ndotl_fill_s * kFillB * tf_b;

            float spec_top = pm * (0.28f * spec_key_top + 0.12f * spec_panel_top);
            float spec_sub = pm * 0.18f * spec_key_sub * f_trans;
            float spec_tot = spec_top / (1.0f + 0.85f * spec_top) + spec_sub;

            float alb_r = luts.srgb_to_lin[albedo_u8[3 * i + 0]];
            float alb_g = luts.srgb_to_lin[albedo_u8[3 * i + 1]];
            float alb_b = luts.srgb_to_lin[albedo_u8[3 * i + 2]];

            float lr = alb_r * diff_r + spec_tot * kKeyR;
            float lg = alb_g * diff_g + spec_tot * kKeyG;
            float lb = alb_b * diff_b + spec_tot * kKeyB;

            lr = lr / (1.0f + 0.10f * std::max(lr - 0.90f, 0.0f));
            lg = lg / (1.0f + 0.10f * std::max(lg - 0.90f, 0.0f));
            lb = lb / (1.0f + 0.10f * std::max(lb - 0.90f, 0.0f));

            out_rgb_u8[3 * i + 0] = fast_lin_to_srgb_u8(lr, luts);
            out_rgb_u8[3 * i + 1] = fast_lin_to_srgb_u8(lg, luts);
            out_rgb_u8[3 * i + 2] = fast_lin_to_srgb_u8(lb, luts);
        }
    }
}

} // extern "C"
