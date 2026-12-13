#pragma once
// Native C++ broad oiled-wash (imprimatura) flat brush & badger-hair soft-mop wet-on-wet blender.
// Operates directly on Engine::canvas wet paint cells (Cell::exposed) in optical-density space
// for O(1 ms) native 1080x1920 full-panel underpainting (0.00% bare ground) and seamless
// feathered atmospheric/skin transitions without hard rectangular strip edges.

#include <algorithm>
#include <cmath>
#include <cstdint>

extern "C" {

// Folds any pending top-layer stroke pass (Cell::pass) down into Cell::exposed so broad washes
// and badger-hair soft-mop strokes interact with the true visible top paint layer (preventing
// Act 1 chalk lines or latest bristle strokes in Cell::pass from floating untouched above Cell::exposed).
static inline void bp_fold_pass_into_exposed(Cell &c) {
    if (c.pass.amount > 1e-6f) {
        c.exposed.add(c.pass.amount, c.pass.color);
        c.exposed_film += c.pass_film;
        c.exposed_roundoff += c.pass_roundoff;
        c.pass = {};
        c.pass_film = 0.f;
        c.pass_roundoff = 0.;
        c.pass_at = 0.f;
    }
}

// Deposits a broad, bristle-ribbed, softly feathered wet oil wash stroke along pts_xy[0..2*n_pts-1].
// Returns number of pixels updated.
int bp_broad_wash_stroke(
    Engine *e,
    const float *pts_xy,
    int n_pts,
    uint32_t rgb_hex,
    float width_px,
    float depth_um,
    float opacity,
    float bristle_rib_strength,
    uint32_t stroke_seed
) {
    if (!e || !pts_xy || n_pts < 2 || width_px < 1.f || depth_um <= 0.f) return 0;
    const int W = e->w, H = e->h;
    const float unit_um = (e->paint_unit_um > 1e-6) ? float(e->paint_unit_um) : 100.f;
    const float target_units = depth_um / unit_um;
    const Color pig = pigment(rgb(rgb_hex));
    const float half_w = 0.5f * width_px;
    const float half_l = std::max(2.5f, 0.14f * width_px);
    const float t_now = float(e->time);
    // Lean imprimatura tacks up matte (fat-over-lean optics: matte dark shadows vs glossy fresh impasto)
    const float t_lean = t_now - float(e->open_seconds) * 2.1f;

    // Precompute total arc length for smooth entry/exit pressure taper
    float total_len = 0.f;
    for (int i = 1; i < n_pts; ++i) {
        total_len += std::hypot(pts_xy[2 * i] - pts_xy[2 * (i - 1)],
                                pts_xy[2 * i + 1] - pts_xy[2 * (i - 1) + 1]);
    }
    if (total_len < 1e-3f) return 0;

    const float step_px = std::clamp(width_px * 0.06f, 2.0f, 6.0f);
    const float phase = float(hash32(stroke_seed) & 0xFFFFu) * (6.2831853f / 65536.f);
    const float rib_freq = std::clamp(width_px * 0.42f, 8.f, 48.f);

    float accum_len = 0.f;
    int touched = 0;

    for (int seg = 0; seg < n_pts - 1; ++seg) {
        const float x0 = pts_xy[2 * seg], y0 = pts_xy[2 * seg + 1];
        const float x1 = pts_xy[2 * (seg + 1)], y1 = pts_xy[2 * (seg + 1) + 1];
        const float dx = x1 - x0, dy = y1 - y0;
        const float seg_len = std::hypot(dx, dy);
        if (seg_len < 1e-4f) continue;
        const float tx = dx / seg_len, ty = dy / seg_len;
        const float nx = -ty, ny = tx;
        const int n_steps = std::max(1, int(std::ceil(seg_len / step_px)));

        for (int s = 0; s <= n_steps; ++s) {
            if (seg > 0 && s == 0) continue;
            const float f = float(s) / float(n_steps);
            const float cx = x0 + dx * f;
            const float cy = y0 + dy * f;
            const float u_arc = (accum_len + seg_len * f) / total_len;
            // Smooth bristle entry/exit pressure + oval width-taper envelope (zero rectangular brick endcaps!)
            const float taper = std::min(1.f, std::min(u_arc / 0.24f, (1.f - u_arc) / 0.24f));
            const float p_env = taper * taper * (3.f - 2.f * taper);
            if (p_env <= 0.02f) continue;
            const float eff_half_w = std::max(1.5f, half_w * (0.40f + 0.60f * p_env));

            const float pad_r = eff_half_w + half_l + 2.f;
            const int ix0 = std::max(0, int(std::floor(cx - pad_r)));
            const int ix1 = std::min(W - 1, int(std::ceil(cx + pad_r)));
            const int iy0 = std::max(0, int(std::floor(cy - pad_r)));
            const int iy1 = std::min(H - 1, int(std::ceil(cy + pad_r)));

            for (int y = iy0; y <= iy1; ++y) {
                const float ry = float(y) - cy;
                for (int x = ix0; x <= ix1; ++x) {
                    const float rx = float(x) - cx;
                    const float u_along = (rx * tx + ry * ty) / half_l;
                    if (std::abs(u_along) >= 1.f) continue;
                    const float u_across = (rx * nx + ry * ny) / eff_half_w;
                    if (std::abs(u_across) >= 1.f) continue;

                    // Soft feathered edges (Gaussian-like shoulder falloff -> zero hard strip lines)
                    const float wa = 1.f - u_along * u_along;
                    const float wc = 1.f - u_across * u_across;
                    const float soft_mask = (wa * wa) * (wc * std::sqrt(wc));

                    // Authentic subtle bristle-comb relief modulation across width
                    const float rib = 1.f + bristle_rib_strength * (
                        0.65f * std::sin(u_across * rib_freq + phase) +
                        0.35f * std::sin(u_across * (rib_freq * 1.73f) - phase * 0.7f)
                    );
                    const float w_eff = soft_mask * p_env * std::max(0.35f, rib);
                    if (w_eff < 0.015f) continue;

                    Cell &c = e->canvas[size_t(y) * W + x];
                    bp_fold_pass_into_exposed(c);
                    // Deposit incremental wet coat smoothly capped so overlapping substeps stay controlled
                    const float want_q = target_units * w_eff * 0.24f;
                    const float cap_q = target_units * (0.95f + 0.35f * rib);
                    const float room = std::max(0.f, cap_q - c.exposed.amount);
                    const float add_q = std::min(want_q, room);
                    if (add_q > 1e-6f) {
                        const bool had_paint = (c.exposed.amount > 1e-6f);
                        c.exposed.add(add_q, pig);
                        if (had_paint && opacity > 0.f) {
                            // Opaque oiled wash film sits on top of prior underdrawing
                            const float coat_f = std::clamp(opacity * w_eff * 0.38f, 0.f, 0.72f);
                            c.exposed.color = mix(c.exposed.color, pig, coat_f);
                        }
                        c.exposed_at = t_lean;
                        c.last_touch = t_lean;
                        touched++;
                    } else if (c.exposed.amount > 1e-6f && opacity > 0.f) {
                        // Strong wet-on-wet opaque overpaint when cell already exceeds cap_q (e.g. Act 1 chalk)
                        const float blend_f = std::clamp(opacity * w_eff * 0.58f, 0.f, 0.85f);
                        c.exposed.color = mix(c.exposed.color, pig, blend_f);
                        c.exposed_at = t_lean;
                        c.last_touch = t_lean;
                        touched++;
                    }
                }
            }
        }
        accum_len += seg_len;
    }
    e->time += 0.05;
    e->stroke_number++;
    return touched;
}

// Deposits one continuous wet oil film inside an arbitrary polygon. This is a
// material operation rather than a bitmap composite: pigment, film height,
// wet age and later pickup all enter the normal Cell state. A softly irregular
// boundary and low-frequency film variation preserve a hand-laid plane without
// exposing parallel lane seams.
int bp_polygonal_oil_plane(
    Engine *e,
    const float *pts_xy,
    int n_pts,
    uint32_t rgb_hex,
    float depth_um,
    float opacity,
    float edge_feather_px,
    float texture_strength,
    uint32_t stroke_seed
) {
    if (!e || !pts_xy || n_pts < 3 || depth_um <= 0.f || edge_feather_px < 0.f) return 0;
    const int W = e->w, H = e->h;
    float min_x = pts_xy[0], max_x = pts_xy[0], min_y = pts_xy[1], max_y = pts_xy[1];
    for (int i = 1; i < n_pts; ++i) {
        min_x = std::min(min_x, pts_xy[2 * i]);
        max_x = std::max(max_x, pts_xy[2 * i]);
        min_y = std::min(min_y, pts_xy[2 * i + 1]);
        max_y = std::max(max_y, pts_xy[2 * i + 1]);
    }
    const int ix0 = std::max(0, int(std::floor(min_x)) - 1);
    const int ix1 = std::min(W - 1, int(std::ceil(max_x)) + 1);
    const int iy0 = std::max(0, int(std::floor(min_y)) - 1);
    const int iy1 = std::min(H - 1, int(std::ceil(max_y)) + 1);
    const float unit_um = (e->paint_unit_um > 1e-6) ? float(e->paint_unit_um) : 100.f;
    const float target_units = depth_um / unit_um;
    const Color pig = pigment(rgb(rgb_hex));
    const float t_lean = float(e->time) - float(e->open_seconds) * 1.35f;
    const float phase = float(hash32(stroke_seed) & 0xFFFFu) * (6.2831853f / 65536.f);
    const float texture = std::clamp(texture_strength, 0.f, .35f);
    int touched = 0;

    for (int y = iy0; y <= iy1; ++y) {
        const float py = float(y) + .5f;
        for (int x = ix0; x <= ix1; ++x) {
            const float px = float(x) + .5f;
            bool inside = false;
            float min_dist2 = 1e30f;
            int j = n_pts - 1;
            for (int i = 0; i < n_pts; j = i++) {
                const float ax = pts_xy[2 * j], ay = pts_xy[2 * j + 1];
                const float bx = pts_xy[2 * i], by = pts_xy[2 * i + 1];
                const bool crosses = ((ay > py) != (by > py)) &&
                    (px < (bx - ax) * (py - ay) / (by - ay + 1e-12f) + ax);
                if (crosses) inside = !inside;
                const float dx = bx - ax, dy = by - ay;
                const float len2 = dx * dx + dy * dy;
                const float t = (len2 > 1e-8f)
                    ? std::clamp(((px - ax) * dx + (py - ay) * dy) / len2, 0.f, 1.f)
                    : 0.f;
                const float ex = px - (ax + t * dx), ey = py - (ay + t * dy);
                min_dist2 = std::min(min_dist2, ex * ex + ey * ey);
            }
            if (!inside) continue;
            const float edge_dist = std::sqrt(min_dist2);
            const float edge = (edge_feather_px <= 1e-4f)
                ? 1.f
                : std::clamp(edge_dist / edge_feather_px, 0.f, 1.f);
            const float edge_mask = edge * edge * (3.f - 2.f * edge);
            const float variation = 1.f + texture * (
                .48f * std::sin(px * .071f + py * .029f + phase) +
                .30f * std::sin(px * .019f - py * .053f - phase * .61f) +
                .22f * std::sin((px + py) * .011f + phase * 1.37f)
            );
            const float film = edge_mask * std::max(.20f, variation);
            if (film < .02f) continue;
            Cell &c = e->canvas[size_t(y) * W + x];
            bp_fold_pass_into_exposed(c);
            const float add_q = target_units * film;
            const bool had_paint = c.exposed.amount > 1e-6f;
            c.exposed.add(add_q, pig);
            if (had_paint && opacity > 0.f) {
                const float broken_cover = std::clamp(.82f + 1.55f * (variation - 1.f), .58f, 1.08f);
                c.exposed.color = mix(
                    c.exposed.color, pig,
                    std::clamp(opacity * edge_mask * broken_cover, 0.f, .92f)
                );
            }
            c.exposed_film += add_q * (.72f + .18f * variation);
            c.exposed_at = t_lean;
            c.last_touch = t_lean;
            touched++;
        }
    }
    e->time += .05;
    e->stroke_number++;
    return touched;
}

// Physical badger-hair soft-mop wet-on-wet blender along pts_xy[0..2*n_pts-1].
// Picks up and redistributes existing wet pigment on Engine::canvas with a smooth Gaussian
// footprint so hard flat-brush strip edges dissolve into velvety atmospheric/skin gradients.
int bp_soft_mop_stroke(
    Engine *e,
    const float *pts_xy,
    int n_pts,
    float radius_px,
    float strength,
    float ridge_leveling
) {
    if (!e || !pts_xy || n_pts < 2 || radius_px < 2.f || strength <= 0.f) return 0;
    const int W = e->w, H = e->h;
    const float sigma = std::max(1.5f, radius_px * 0.45f);
    const float inv_2sig2 = 0.5f / (sigma * sigma);
    const float step_px = std::clamp(radius_px * 0.18f, 1.8f, 6.0f);
    const float t_now = float(e->time);

    Color mop_color{};
    float mop_amount = 0.f;
    bool mop_primed = false;
    int touched = 0;

    for (int seg = 0; seg < n_pts - 1; ++seg) {
        const float x0 = pts_xy[2 * seg], y0 = pts_xy[2 * seg + 1];
        const float x1 = pts_xy[2 * (seg + 1)], y1 = pts_xy[2 * (seg + 1) + 1];
        const float dx = x1 - x0, dy = y1 - y0;
        const float seg_len = std::hypot(dx, dy);
        if (seg_len < 1e-4f) continue;
        const int n_steps = std::max(1, int(std::ceil(seg_len / step_px)));

        for (int s = 0; s <= n_steps; ++s) {
            if (seg > 0 && s == 0) continue;
            const float f = float(s) / float(n_steps);
            const float cx = x0 + dx * f;
            const float cy = y0 + dy * f;

            const int ix0 = std::max(0, int(std::floor(cx - radius_px)));
            const int ix1 = std::min(W - 1, int(std::ceil(cx + radius_px)));
            const int iy0 = std::max(0, int(std::floor(cy - radius_px)));
            const int iy1 = std::min(H - 1, int(std::ceil(cy + radius_px)));

            // 1. Sample wet paint under the Gaussian badger-mop footprint
            double sum_w = 0.0, sum_a = 0.0, sum_bur = 0.0, sum_r = 0.0, sum_g = 0.0, sum_b = 0.0;
            for (int y = iy0; y <= iy1; ++y) {
                const float dy2 = (float(y) - cy) * (float(y) - cy);
                for (int x = ix0; x <= ix1; ++x) {
                    const float d2 = (float(x) - cx) * (float(x) - cx) + dy2;
                    if (d2 > radius_px * radius_px) continue;
                    Cell &c = e->canvas[size_t(y) * W + x];
                    bp_fold_pass_into_exposed(c);
                    if (c.exposed.amount <= 1e-6f) continue;
                    const double g = std::exp(-double(d2) * inv_2sig2);
                    const double wa = g * double(c.exposed.amount);
                    sum_w += g;
                    sum_a += wa;
                    sum_bur += g * double(c.buried.amount);
                    sum_r += wa * double(c.exposed.color.r);
                    sum_g += wa * double(c.exposed.color.g);
                    sum_b += wa * double(c.exposed.color.b);
                }
            }
            if (sum_a <= 1e-7 || sum_w <= 1e-7) continue;

            const Color local_col{float(sum_r / sum_a), float(sum_g / sum_a), float(sum_b / sum_a)};
            const float local_amt = float(sum_a / sum_w);
            const float local_buried = float(sum_bur / sum_w);
            if (!mop_primed) {
                mop_color = local_col;
                mop_amount = local_amt;
                mop_primed = true;
            } else {
                // Physical pickup/exchange: mop retains ~58% carried paint and picks up ~42% local wet paint
                mop_color = mix(mop_color, local_col, 0.42f);
                mop_amount = blend(mop_amount, local_amt, 0.42f);
            }

            // 2. Redeposit smoothly blended wet pigment & gently level harsh micro-steps
            for (int y = iy0; y <= iy1; ++y) {
                const float dy2 = (float(y) - cy) * (float(y) - cy);
                for (int x = ix0; x <= ix1; ++x) {
                    const float d2 = (float(x) - cx) * (float(x) - cx) + dy2;
                    if (d2 > radius_px * radius_px) continue;
                    const float g = std::exp(-d2 * inv_2sig2);
                    const float mix_f = std::clamp(strength * g, 0.f, 0.65f);
                    const float lf = (ridge_leveling > 0.f) ? std::clamp(ridge_leveling * g, 0.f, 0.65f) : 0.f;
                    if (mix_f < 0.005f && lf < 0.005f) continue;

                    Cell &c = e->canvas[size_t(y) * W + x];
                    if (c.exposed.amount > 1e-6f) {
                        if (mix_f >= 0.005f) {
                            c.exposed.color = mix(c.exposed.color, mop_color, mix_f);
                        }
                        if (lf >= 0.005f) {
                            // True local Gaussian surface-tension leveling across both exposed & workable buried wet strata
                            c.exposed.amount = blend(c.exposed.amount, local_amt, lf);
                            if (c.buried.amount > 1e-6f || local_buried > 1e-6f) {
                                c.buried.amount = blend(c.buried.amount, local_buried, lf);
                            }
                        }
                        c.last_touch = t_now;
                        touched++;
                    }
                }
            }
        }
    }
    e->time += 0.04;
    e->stroke_number++;
    return touched;
}


// Deposits a feathered brushstroke-shaped translucent oil glaze / stand-oil varnish layer
// directly onto Cell::glaze_um and Cell::glaze_abs so wet focal highlights, water glints,
// and varnished surfaces achieve true matte-ground vs glossy-impasto GGX contrast.
int bp_glaze_stroke(
    Engine *e,
    const float *pts_xy,
    int n_pts,
    float width_px,
    float thickness_um,
    float abs_r,
    float abs_g,
    float abs_b,
    float cap_um
) {
    if (!e || !pts_xy || n_pts < 2 || width_px < 1.f || thickness_um <= 0.f) return 0;
    const int W = e->w, H = e->h;
    const float half_w = 0.5f * width_px;
    const float half_l = std::max(2.0f, 0.22f * width_px);
    const float max_um = (cap_um > 0.f) ? cap_um : (thickness_um * 2.0f);

    float total_len = 0.f;
    for (int i = 1; i < n_pts; ++i) {
        total_len += std::hypot(pts_xy[2 * i] - pts_xy[2 * (i - 1)],
                                pts_xy[2 * i + 1] - pts_xy[2 * (i - 1) + 1]);
    }
    if (total_len < 1e-3f) return 0;

    const float step_px = std::clamp(width_px * 0.12f, 1.8f, 6.0f);
    float accum_len = 0.f;
    int touched = 0;

    for (int seg = 0; seg < n_pts - 1; ++seg) {
        const float x0 = pts_xy[2 * seg], y0 = pts_xy[2 * seg + 1];
        const float x1 = pts_xy[2 * (seg + 1)], y1 = pts_xy[2 * (seg + 1) + 1];
        const float dx = x1 - x0, dy = y1 - y0;
        const float seg_len = std::hypot(dx, dy);
        if (seg_len < 1e-4f) continue;
        const float tx = dx / seg_len, ty = dy / seg_len;
        const float nx = -ty, ny = tx;
        const int n_steps = std::max(1, int(std::ceil(seg_len / step_px)));

        for (int s = 0; s <= n_steps; ++s) {
            if (seg > 0 && s == 0) continue;
            const float f = float(s) / float(n_steps);
            const float cx = x0 + dx * f;
            const float cy = y0 + dy * f;
            const float u_arc = (accum_len + seg_len * f) / total_len;
            const float taper = std::min(1.f, std::min(u_arc / 0.16f, (1.f - u_arc) / 0.16f));
            const float p_env = taper * taper * (3.f - 2.f * taper);
            if (p_env <= 0.02f) continue;

            const float pad_r = half_w + half_l + 1.5f;
            const int ix0 = std::max(0, int(std::floor(cx - pad_r)));
            const int ix1 = std::min(W - 1, int(std::ceil(cx + pad_r)));
            const int iy0 = std::max(0, int(std::floor(cy - pad_r)));
            const int iy1 = std::min(H - 1, int(std::ceil(cy + pad_r)));

            for (int y = iy0; y <= iy1; ++y) {
                const float ry = float(y) - cy;
                for (int x = ix0; x <= ix1; ++x) {
                    const float rx = float(x) - cx;
                    const float u_along = (rx * tx + ry * ty) / half_l;
                    if (std::abs(u_along) >= 1.f) continue;
                    const float u_across = (rx * nx + ry * ny) / half_w;
                    if (std::abs(u_across) >= 1.f) continue;

                    const float wa = 1.f - u_along * u_along;
                    const float wc = 1.f - u_across * u_across;
                    const float w_eff = (wa * wa) * (wc * wc) * p_env;
                    if (w_eff < 0.015f) continue;

                    Cell &c = e->canvas[size_t(y) * W + x];
                    const float room = std::max(0.f, max_um - c.glaze_um);
                    if (room <= 1e-5f) continue;
                    const float add_um = std::min(thickness_um * w_eff * 0.45f, room);
                    if (add_um > 1e-5f) {
                        const float ratio = add_um / std::max(1e-5f, thickness_um);
                        c.glaze_um += add_um;
                        c.glaze_abs[0] += std::max(0.f, abs_r) * ratio;
                        c.glaze_abs[1] += std::max(0.f, abs_g) * ratio;
                        c.glaze_abs[2] += std::max(0.f, abs_b) * ratio;
                        touched++;
                    }
                }
            }
        }
        accum_len += seg_len;
    }
    return touched;
}

} // extern "C"
