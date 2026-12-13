#pragma once

#include <cstddef>
#include <cstring>
#include <type_traits>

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
    return true;
}

bool restart_payload(Engine &e, RestartStream &out, uint64_t *sections) {
    if (e.trace || e.tracking_origin || e.layers.width)
        return false;
    const bool has_brayer = std::any_of(e.wet_tools.begin(),e.wet_tools.end(),
                                       [](const WetTool &tool) { return tool.kind == brayer_kind; });
    const bool has_settling_flat = std::any_of(e.brushes.begin(), e.brushes.end(),
        [](const Brush &brush) { return brush.head == BrushHead::settling_flat; });
    const uint32_t legacy_version = (has_brayer ? 6u : 5u) + (e.film_backings.empty() ? 0u : 8u)
                           + (has_settling_flat ? 4u : 0u);
    // Distinct magic allows exact same-layout legacy streams to be decoded.
    // ABI metadata remains mandatory; this is not a portable saved study.
    constexpr uint32_t legacy_magic = 0x42525354, framed_magic = 0x42525355;
    constexpr uint32_t format_version = 1;
    enum : uint32_t { brayer = 1u, film = 2u, settling_flat = 4u, ordered_buried = 8u, spectrum = 16u };
    const uint32_t features = (has_brayer ? brayer : 0u) |
        (e.film_backings.empty() ? 0u : film) | (has_settling_flat ? settling_flat : 0u) |
        (e.ordered_buried_optics ? ordered_buried : 0u) | (e.palette ? spectrum : 0u);
    uint32_t magic = out.framed ? framed_magic : legacy_magic;
    uint32_t version = out.framed ? format_version : legacy_version;
    out.fields(magic, version);
    if (!out.ok || (magic != framed_magic && magic != legacy_magic)) return false;
    out.framed = magic == framed_magic;
    if (version != (out.framed ? format_version : legacy_version) || (!out.writing && !out.framed && e.palette)) return false;
    if (out.framed) {
        uint32_t flags = features;
        out.fields(flags);
        if (!out.ok || flags != features) return false;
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
    out.array(e.canvas.data(), e.canvas.size());
    if (!e.film_backings.empty()) {
        out.array(e.film_backings.data(),e.film_backings.size());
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
            for (auto &bin : brayer.bins)
                if (!transfer_mixture(bin,capacity)) return false;
        } else if (!transfer_mixture(tool.retained,tool.capacity)) {
            return false;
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
    const auto transfer_optics = [&](CoatOptics &coat) {
        if (coat.history) return false;
        out.fields(coat.additive, coat.transmission, coat.last, coat.amount, coat.film);
        return out.ok;
    };
    const auto transfer_coat = [&](CuringCell &cell) {
        out.fields(cell.bound, cell.donor);
        for (auto &coat : cell.strata) {
            if (!transfer_optics(coat)) return false;
            out.fields(coat.last_wet, coat.last_at, coat.expires);
        }
        if (!e.ordered_buried_optics) return out.ok;
        uint32_t size=cell.buried ? uint32_t(cell.buried->size()) : 0;
        out.fields(size);
        if (!out.ok || size>CuringCell::max_buried_coats) return false;
        if (size>0) {
            if (!out.writing) cell.buried=std::make_unique<std::vector<BuriedCoat>>(size);
            for (auto &coat : *cell.buried) {
                out.fields(coat.color,coat.wet,coat.film);
                if (!transfer_optics(coat.fixed) || !std::isfinite(coat.wet) || coat.wet<0 ||
                    !std::isfinite(coat.film) || coat.film<0) return false;
            }
        }
        return out.ok;
    };
    if (out.writing) {
        for (uint64_t i = 0; i < e.curing.size(); ++i) {
            if (!e.curing[i]) continue;
            out.fields(i);
            if (!transfer_coat(*e.curing[i]))
                return false;
        }
    } else {
        for (auto &cell : e.curing) cell.reset();
        uint64_t previous = 0;
        for (uint64_t row = 0; row < count; ++row) {
            uint64_t index = 0;
            out.fields(index);
            if (!out.ok || index >= e.canvas.size() || (row && index <= previous))
                return false;
            previous = index;
            e.curing[index] = std::make_unique<CuringCell>();
            if (!transfer_coat(*e.curing[index]))
                return false;
        }
    }
    if (sections) sections[4] = out.position;
    return out.close_section() && out.finish();
}
} // namespace

extern "C" int bp_checkpoint(Engine *engine, RestartIO io, int writing, uint64_t *sections) {
    if (!engine || !io)
        return 0;
    try {
        if (!writing) engine->surface_tiles.invalidate_ground();
        RestartStream stream{io, bool(writing)};
        std::array<uint64_t, 3> sizes;
        if (writing) {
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
