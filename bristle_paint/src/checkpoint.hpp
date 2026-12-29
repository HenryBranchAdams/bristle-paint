#pragma once

#include <cstddef>
#include <cstring>
#include <type_traits>
#include <tuple>

namespace {
using RestartIO = int (*)(void *, int);

// Same-build checkpoint format. Read into a newly configured engine and discard it
// on any error. No C++ object with a pointer is written as raw bytes.
struct RestartStream {
    RestartIO io;
    bool writing;
    bool ok = true;
    std::array<unsigned char, 256 * 1024> buffer{};
    size_t begin = 0, end = 0, position = 0;
    bool counting = false;
    bool framed = false;
    size_t section_end = size_t(-1);
    const std::array<uint64_t, 3> *sizes = nullptr;

    bool close_section() {
        if (position != section_end && section_end != size_t(-1)) return false;
        section_end = size_t(-1);
        return ok;
    }

    // Three required sections, in order: state/planes, brushes/tools, curing.
    // Unknown sections or flags fail closed instead of guessing the ABI layout.
    bool section(uint32_t id) {
        if (!close_section()) return false;
        if (!framed) return true;
        uint32_t kind = id;
        uint64_t length = writing ? (*sizes)[id - 1] : 0;
        fields(kind, length);
        if (!ok || kind != id || length > size_t(-1) - position - 1) return false;
        section_end = position + size_t(length);
        return true;
    }

    void flush() {
        if (end && io(buffer.data(), int(end)) != int(end))
            ok = false;
        end = 0;
    }

    void bytes(void *data, size_t size) {
        if (!ok || size > section_end - position) {
            ok = false;
            return;
        }
        if (counting) {
            position += size;
            return;
        }
        auto *p = static_cast<unsigned char *>(data);
        while (ok && size) {
            if (writing) {
                const size_t n = std::min(size, buffer.size() - end);
                std::memcpy(buffer.data() + end, p, n);
                end += n;
                if (end == buffer.size())
                    flush();
                p += n;
                position += n;
                size -= n;
            } else {
                if (begin == end) {
                    const int n = io(buffer.data(), int(buffer.size()));
                    if (n <= 0 || n > int(buffer.size())) {
                        ok = false;
                        break;
                    }
                    begin = 0;
                    end = size_t(n);
                }
                const size_t n = std::min(size, end - begin);
                std::memcpy(p, buffer.data() + begin, n);
                begin += n;
                p += n;
                position += n;
                size -= n;
            }
        }
    }

    template<class T> void array(T *values, size_t count = 1) {
        static_assert(std::is_trivially_copyable<T>::value);
        bytes(values, count * sizeof(T));
    }

    template<class... T> void fields(T &...value) { (array(&value), ...); }

    // Group like bytes in a small block for gzip. A single row is the
    // original layout, also used by in-memory copies and previews.
    static constexpr size_t batch = 128;  // One block of wet cells fits the 32 KiB deflate window.
    bool packed = false;
    std::vector<unsigned char> block{};

    template<class Row> bool rows(size_t n, Row row) {
        if (!ok || !n) return ok;
        const size_t stride = std::apply([](auto &...v) { return (sizeof(v) + ...); }, row(0));
        if (counting) {
            position += n * stride;
            return true;
        }
        if (n == 1) {
            std::apply([&](auto &...v) { fields(v...); }, row(0));
            return ok;
        }
        // Flatten sparse layer fields without including object pointers or padding.
        const size_t size = n * stride;
        if (block.size() < 2 * size) block.resize(2 * size);
        auto *raw = block.data() + size;
        if (!writing) {
            bytes(block.data(), size);
            if (!ok) return false;
            transpose(block.data(), raw, n, stride);
        }
        auto *p = raw;
        auto transfer = [&](auto &value) {
            static_assert(std::is_trivially_copyable_v<std::remove_reference_t<decltype(value)>>);
            if (writing) std::memcpy(p, &value, sizeof(value));
            else std::memcpy(&value, p, sizeof(value));
            p += sizeof(value);
        };
        for (size_t i = 0; i < n; ++i)
            std::apply([&](auto &...v) { (transfer(v), ...); }, row(i));
        if (writing) {
            transpose(raw, block.data(), stride, n);
            bytes(block.data(), size);
        }
        return ok;
    }

    // Group matching bytes in columns for gzip, or undo that transpose.
    // Specialize full plane blocks for their fixed strides. Sparse layers
    // use runtime dimensions. memcpy handles unaligned records in both.
    template<size_t Width = 0, size_t Height = 0>
    static void transpose(const unsigned char *source, unsigned char *target,
                          size_t width = Width, size_t height = Height) {
        // The word operations below number bytes from low to high.
        const uint16_t one = 1;
        const bool little_endian = *reinterpret_cast<const unsigned char *>(&one) == 1;
        const size_t full_width = little_endian ? width / 8 * 8 : 0;
        const size_t full_height = height / 8 * 8;
        for (size_t y = 0; y < full_height; y += 8) {
            for (size_t x = 0; x < full_width; x += 8) {
                uint64_t tile[8];
                for (size_t i = 0; i < 8; ++i)
                    std::memcpy(tile + i, source + (y + i) * width + x, 8);
                // Exchange off-diagonal groups of 1, 2, then 4 bytes.
                // The masks select alternating groups (00ff, 0000ffff, ...).
                for (unsigned step = 1; step <= 4; step *= 2) {
                    const unsigned shift = step * 8;
                    const uint64_t mask = UINT64_MAX / ((uint64_t(1) << shift) + 1);
                    for (unsigned i = 0; i < 8; ++i) {
                        if (i & step) continue;
                        const uint64_t diff = ((tile[i] >> shift) ^ tile[i + step]) & mask;
                        tile[i] ^= diff << shift;
                        tile[i + step] ^= diff;
                    }
                }
                for (size_t i = 0; i < 8; ++i)
                    std::memcpy(target + (x + i) * height + y, tile + i, 8);
            }
        }
        // Partial tiles, or the entire batch on big-endian machines.
        if (full_width != width || full_height != height)
            for (size_t y = 0; y < height; ++y)
                for (size_t x = y < full_height ? full_width : 0; x < width; ++x)
                    target[x * height + y] = source[y * width + x];
    }

    template<class T> bool plane(std::vector<T> &values) {
        if (!packed || counting) {
            array(values.data(), values.size());
            return ok;
        }
        size_t i = 0;
        if (values.size() >= batch) {
            block.resize(batch * sizeof(T));
            for (; i + batch <= values.size(); i += batch) {
                auto *raw = reinterpret_cast<unsigned char *>(values.data() + i);
                if (writing) transpose<sizeof(T), batch>(raw, block.data());
                bytes(block.data(), block.size());
                if (!ok) return false;
                if (!writing) transpose<batch, sizeof(T)>(block.data(), raw);
            }
        }
        return rows(values.size() - i, [&](size_t j) { return std::tie(values[i + j]); });
    }

    bool finish() {
        if (!ok)
            return false;
        if (writing) {
            flush();
            return ok;
        }
        // Also forces the decompressor to validate its stream trailer.
        return begin == end && io(buffer.data(), 1) == 0;
    }
};

bool valid_window(const Engine &e) {
    const auto &r = e.ridge;
    if (!r.enabled())
        return r.x0 == 0 && r.x1 == -1 && r.y0 == 0 && r.y1 == -1;
    if (r.x0 == e.w && r.y0 == e.h && r.x1 == -1 && r.y1 == -1)
        return true;
    return r.x0 >= 0 && r.x0 <= r.x1 && r.x1 < e.w &&
           r.y0 >= 0 && r.y0 <= r.y1 && r.y1 < e.h;
}

bool valid_exposure(const Tint &color) {
    return color.exposure>=0 && color.exposure<=1;
}

bool valid_hair_flags(const Hair &hair) {
    static_assert(sizeof(bool) == 1 && std::is_standard_layout<Hair>::value);
    static_assert(std::is_standard_layout<WetFoot>::value);
    const auto *bytes = reinterpret_cast<const unsigned char *>(&hair);
    for (size_t field : {offsetof(Hair, bridged_left), offsetof(Hair, down),
                         offsetof(Hair, mechanical_contact), offsetof(Hair, immersed_only),
                         offsetof(Hair, sheltered), offsetof(Hair, foot) + offsetof(WetFoot, attached),
                         offsetof(Hair, foot) + offsetof(WetFoot, breaking)})
        if (bytes[field] > 1)
            return false;
    return valid_exposure(hair.belly.color) && valid_exposure(hair.tip.color) &&
           valid_exposure(hair.skin.color) && valid_exposure(hair.pocket.color) &&
           valid_exposure(hair.lateral_in.color);
}

bool restart_payload(Engine &e, RestartStream &out, uint64_t *sections) {
    if (e.trace || e.tracking_origin || e.layers.width)
        return false;
    const bool has_brayer = std::any_of(e.wet_tools.begin(),e.wet_tools.end(),
                                       [](const WetTool &tool) { return tool.kind == brayer_kind; });
    const bool has_settling_flat = std::any_of(e.brushes.begin(), e.brushes.end(),
        [](const Brush &brush) { return has_seating_lag(brush.head); });
    const uint32_t legacy_version = (has_brayer ? 6u : 5u) + (e.film_backings.empty() ? 0u : 8u)
                           + (has_settling_flat ? 4u : 0u);
    // Distinct magic allows exact same-layout legacy streams to be decoded.
    // ABI metadata remains mandatory; this is not a portable saved study.
    constexpr uint32_t legacy_magic = 0x42525354, framed_magic = 0x42525355;
    // Oil stores a second recipe only for a separately recorded fixed part.
    const uint32_t format_version = e.oil_clock ? 3 : 1;
    enum : uint32_t { brayer = 1u, film = 2u, settling_flat = 4u, ordered_buried = 8u,
                      spectrum = 16u, columns = 32u, surface = 64u, oil = 128u, sliding = 256u, finite_oil = 512u,
                      pickup_face = 1024u };
    const bool face = e.oil_clock && std::any_of(e.wet_tools.begin(),e.wet_tools.end(),
                                       [](const WetTool &tool) { return tool.kind != brayer_kind; });
    const uint32_t features = (has_brayer ? brayer : 0u) |
        (e.film_backings.empty() ? 0u : film) | (has_settling_flat ? settling_flat : 0u) |
        (e.ordered_buried_optics ? ordered_buried : 0u) | (e.palette ? spectrum : 0u) |
        (e.surface_pickup ? surface : 0u) | (e.oil_clock ? oil : 0u) | (e.sliding_film ? sliding : 0u) |
        (e.coating().finite() ? finite_oil : 0u) | (face ? pickup_face : 0u);
    uint32_t magic = out.framed ? framed_magic : legacy_magic;
    uint32_t version = out.framed ? format_version : legacy_version;
    out.fields(magic, version);
    if (!out.ok || (magic != framed_magic && magic != legacy_magic)) return false;
    out.framed = magic == framed_magic;
    if (version != (out.framed ? format_version : legacy_version) ||
        (!out.writing && !out.framed && (e.palette || e.surface_pickup || e.oil_clock || e.sliding_film))) return false;
    if (out.framed) {
        uint32_t flags = features | (out.packed ? columns : 0u);
        out.fields(flags);
        if (!out.ok || (flags & ~columns) != features) return false;
        out.packed = flags & columns;
    }
    const std::array<uint32_t, 8> expected = {uint32_t(e.w), uint32_t(e.h), e.seed,
        uint32_t(e.pixels_per_unit), uint32_t(e.brushes.size()), uint32_t(sizeof(Cell)),
        uint32_t(sizeof(Hair)), uint32_t(e.wet_tools.size())};
    auto header = expected;
    out.array(header.data(), header.size());
    if (!out.ok || header != expected) return false;
    if (has_settling_flat) {
        for (const Brush &brush : e.brushes) {
            uint32_t head = uint32_t(brush.head);
            out.fields(head);
            if (!out.ok || head != uint32_t(brush.head)) return false;
        }
    }
    if (!out.section(1)) return false;
    auto &r = e.ridge;
    if (sections) sections[0] = out.position;
    out.fields(r.x0, r.y0, r.x1, r.y1, r.time, r.moved, r.steps, r.limited_donors, r.maximum_face_sum);
    if (!out.ok || !valid_window(e))
        return false;
    out.fields(e.time, e.stroke_number, e.last_sample_time, e.current_pose_ms, e.supplied, e.waste,
               e.paper_paint, e.transferred_out, e.transferred_in, e.supplied_tracer, e.wiped_tracer,
               e.deposited_tracer, e.picked_tracer, e.lift_film, e.interhair_print, e.edge_bead, e.pickup_film,
               e.squeezed_volume, e.squeezed_donor, e.moving_film, e.pinned_foot, e.peeling_supply, e.gap_status);
    if (!out.ok || !std::isfinite(e.time) || e.time < 0 || !std::isfinite(r.time) || r.time < 0 ||
        !std::isfinite(e.last_sample_time) || !std::isfinite(e.current_pose_ms))
        return false;
    if (!out.plane(e.canvas)) return false;
    if (!out.writing) r.restore_windows(e.canvas);
    if (e.coating().finite()) {
        if (!out.plane(e.palette->backing)) return false;
        if (!out.writing)
            for (const auto &light : e.palette->backing)
                for (float r : light)
                    if (!(r>=0.f && r<=1.f)) return false;
    }
    if (!out.writing && e.oil_clock)
        for (const Cell &c : e.canvas)
            if (!(c.glaze_at>=0 && c.glaze_at<=float(e.time)) ||
                !valid_exposure(c.pass.color) || !valid_exposure(c.exposed.color) ||
                !valid_exposure(c.buried.color)) return false;
    if (!e.film_backings.empty()) {
        if (!out.plane(e.film_backings)) return false;
        if (!out.writing && !std::all_of(e.film_backings.begin(),e.film_backings.end(),
                [](const auto &b) { return std::isfinite(b.bound_film) && b.bound_film>=0.; })) return false;
    }
    if (!out.ok)
        return false;
    if (!out.section(2)) return false;
    if (sections) sections[1] = out.position;
    for (auto &brush : e.brushes) {
        uint32_t size = uint32_t(brush.hairs.size());
        out.fields(size, brush.exterior_fill, brush.feed_time);
        if (!out.ok || size != brush.hairs.size() || !std::isfinite(brush.feed_time) || brush.feed_time < 0 ||
            !std::isfinite(brush.exterior_fill))
            return false;
        out.array(brush.hairs.data(), size);
        if (!out.ok || (!out.writing && !std::all_of(brush.hairs.begin(), brush.hairs.end(), valid_hair_flags)))
            return false;
    }
    const auto transfer_mixture = [&](RidgeFlow::Mixture &r, double capacity) {
        out.fields(r.amount, r.wet, r.film, r.parts, r.tag, r.workable_until);
        if (e.oil_clock) {
            out.fields(r.exposure);
            if (!(r.exposure>=0 && r.exposure<=r.amount+1.e-10)) return false;
        }
        return out.ok && std::isfinite(r.amount) && r.amount >= 0 && r.amount <= capacity + 1.e-10 &&
            std::isfinite(r.wet) && std::isfinite(r.film) && std::isfinite(r.tag) &&
            std::all_of(r.parts.begin(), r.parts.end(), [](double v) { return std::isfinite(v); }) &&
            std::isfinite(r.workable_until);
    };
    for (auto &tool : e.wet_tools) {
        if (tool.kind == brayer_kind) {
            auto &brayer = tool.brayer;
            out.fields(brayer.phase_px);
            if (!out.ok || !std::isfinite(brayer.phase_px) || brayer.phase_px < 0. ||
                brayer.phase_px >= brayer.circumference_px)
                return false;
            const double capacity = tool.bin_capacity();
            for (auto &bin : tool.bins)
                if (!transfer_mixture(bin,capacity)) return false;
        } else if (!transfer_mixture(tool.retained,tool.capacity)) {
            return false;
        } else if (face) {
            uint32_t count = uint32_t(tool.bins.size());
            out.fields(count);
            auto [cols,rows] = tool.face(e.pixels_per_unit);
            if (!out.ok || (count && count != uint32_t(cols*rows))) return false;
            if (!out.writing) tool.bins.resize(count);
            for (auto &bin : tool.bins)
                if (!transfer_mixture(bin,tool.capacity)) return false;
            if (tool.load() > tool.capacity * (1.+1.e-12) + 1.e-10) return false;
        }
    }
    if (!out.section(3)) return false;
    if (sections) sections[2] = out.position;
    uint64_t count = 0;
    if (out.writing)
        count = std::count_if(e.curing.begin(), e.curing.end(), [](const auto &cell) { return bool(cell); });
    out.fields(count);
    if (!out.ok || count > e.canvas.size())
        return false;
    if (sections) sections[3] = out.position;
    const auto oil_fields = [](CoatOptics &coat) {
        return std::tie(coat.amount, coat.film);
    };
    const auto separate_recipe = [&](CoatOptics &coat) {
        uint8_t separate = coat.history != nullptr;
        out.fields(separate);
        if (!out.ok || separate > 1) return false;
        if (separate) out.fields(coat.extend().last);
        return out.ok;
    };
    CoatOptics::Record empty;
    const auto legacy = [&](CoatOptics &coat) -> CoatOptics::Record & {
        return out.writing && !coat.history ? empty : coat.extend();
    };
    const auto optics_fields = [&](CoatOptics &coat) {
        auto &prefix = legacy(coat);
        return std::tie(prefix.additive, prefix.transmission, prefix.last, coat.amount, coat.film);
    };
    const auto fixed_fields = [&](CoatOptics &coat) {
        auto &clock = legacy(coat).timing;
        return std::tuple_cat(optics_fields(coat), std::tie(clock.last_wet, clock.last_at, clock.expires));
    };
    if (!out.writing)
        for (auto &cell : e.curing) cell.reset();
    size_t next = 0;
    const size_t limit = out.packed ? out.batch : 1;
    std::array<uint64_t, RestartStream::batch> indices;
    std::array<uint32_t, RestartStream::batch> sizes{};
    std::array<BuriedCoat *, RestartStream::batch> level;
    while (count && out.ok) {
        const size_t n = std::min<size_t>(limit, count);
        count -= n;
        if (out.writing) {
            for (size_t i = 0; i < n; ++i) {
                while (next < e.curing.size() && !e.curing[next]) ++next;
                if (next == e.curing.size()) return false;
                indices[i] = next++;
            }
        }
        if (!out.rows(n, [&](size_t i) { return std::tie(indices[i]); })) return false;
        for (size_t i = 0; i < n; ++i) {
            const auto index = indices[i];
            if (!out.writing) {
                if (index < next || index >= e.curing.size()) return false;
                next = index + 1;
                e.curing[index] = std::make_unique<CuringCell>();
            }
            auto &cell = *e.curing[index];
            for (const auto &coat : cell.strata)
                if (!coat.recorded_slices().empty()) return false;
            if (out.writing) {
                const size_t depth = cell.buried ? cell.buried->size() : 0;
                if (depth > UINT32_MAX) return false;
                sizes[i] = uint32_t(depth);
            }
        }
        auto strata = [&](auto describe) {
            return out.rows(n, [&](size_t i) {
                auto &cell = *e.curing[indices[i]];
                return std::tuple_cat(std::tie(cell.bound, cell.donor), describe(cell.strata[0]),
                                      describe(cell.strata[1]), describe(cell.strata[2]));
            });
        };
        if (!(e.oil_clock ? strata(oil_fields) : strata(fixed_fields))) return false;
        if (!e.ordered_buried_optics) continue;
        if (e.oil_clock) {
            for (size_t i = 0; i < n; ++i)
                for (auto &coat : e.curing[indices[i]]->strata)
                    if (!separate_recipe(coat)) return false;
            if (!out.rows(n, [&](size_t i) { return std::tie(e.curing[indices[i]]->ground); })) return false;
            for (size_t i=0; i<n; ++i) {
                const auto &cell = *e.curing[indices[i]];
                if (!(cell.ground>=0 && cell.ground<=cell.bound)) return false;
            }
        }
        if (!out.rows(n, [&](size_t i) { return std::tie(sizes[i]); })) return false;
        for (size_t i = 0; i < n; ++i) {
            if (!e.surface_pickup && sizes[i] > CuringCell::pooled_coats) return false;
            if (!out.writing && sizes[i])
                e.curing[indices[i]]->buried = std::make_unique<std::vector<BuriedCoat>>();
        }
        for (size_t j = 0; ; ++j) {
            size_t used = 0;
            for (size_t i = 0; i < n; ++i) {
                if (sizes[i] <= j) continue;
                // Grow as records arrive. A count in a truncated stream
                // must not be enough to allocate a whole column.
                auto &stack = *e.curing[indices[i]]->buried;
                if (!out.writing) stack.emplace_back();
                level[used++] = &stack[j];
            }
            if (!used) break;
            auto row = [&](auto describe) {
                return out.rows(used, [&](size_t i) {
                    auto &coat = *level[i];
                    return std::tuple_cat(std::tie(coat.color, coat.wet, coat.film), describe(coat.fixed));
                });
            };
            if (!(e.oil_clock ? row(oil_fields) : row(optics_fields))) return false;
            for (size_t i = 0; i < used; ++i) {
                auto &coat = *level[i];
                if (e.oil_clock && !separate_recipe(coat.fixed)) return false;
                if (!valid_exposure(coat.color) || !coat.fixed.recorded_slices().empty() || !std::isfinite(coat.wet) || coat.wet < 0 ||
                    !std::isfinite(coat.film) || coat.film < 0) return false;
            }
        }
    }
    if (sections) sections[4] = out.position;
    return out.close_section() && out.finish();
}
} // namespace

// Mode 0 reads either layout, 1 copies paint and 2 prepares it for compression.
extern "C" int bp_checkpoint(Engine *engine, RestartIO io, int mode, uint64_t *sections) {
    if (!engine || !io || mode < 0 || mode > 2)
        return 0;
    try {
        if (!mode) {
            engine->surface_tiles.invalidate_ground();
            engine->firm_bed = {};
        }
        RestartStream stream{io, mode != 0};
        stream.packed = mode == 2;
        std::array<uint64_t, 3> sizes;
        if (stream.writing) {
            // Count without copying large planes.
            stream.counting = true;
            uint64_t offsets[5]{};
            if (!restart_payload(*engine, stream, offsets)) return 0;
            sizes = {offsets[1] - offsets[0], offsets[2] - offsets[1], offsets[4] - offsets[2]};
            stream.position = 0;
            stream.counting = false;
            stream.framed = true;
            stream.sizes = &sizes;
        }
        return restart_payload(*engine, stream, sections);
    } catch (...) {
        return 0;
    }
}
