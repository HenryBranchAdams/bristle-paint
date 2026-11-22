#include <cstddef>
#include <cstring>
#include <type_traits>

// Pinned to the existing exact-build restart probe's Cell/Hair wire layout.
static_assert(sizeof(Cell) == 168 && std::is_standard_layout<Cell>::value);
static_assert(sizeof(Paint) == 24 && offsetof(Paint, color) == 4 && offsetof(Paint, workable_until) == 20);
static_assert(sizeof(Color) == 16);
static_assert(offsetof(Cell, base) == 0 && offsetof(Cell, exposed) == 16 && offsetof(Cell, pass) == 40);
static_assert(offsetof(Cell, exposed_at) == 64 && offsetof(Cell, pass_at) == 68 && offsetof(Cell, tooth) == 76);
static_assert(offsetof(Cell, bound) == 80 && offsetof(Cell, bed) == 84 && offsetof(Cell, ground_um) == 88);
static_assert(offsetof(Cell, bound_tracer) == 104 && offsetof(Cell, exposed_roundoff) == 112);
static_assert(offsetof(Cell, pass_roundoff) == 120 && offsetof(Cell, buried) == 128);
static_assert(offsetof(Cell, buried_at) == 152 && offsetof(Cell, buried_roundoff) == 160);

extern "C" int bp_probe_empty_ground(const Engine *engine, unsigned char *output, uint64_t count) {
    if (!engine || !output || count != engine->canvas.size() || engine->stroke_number != 0 || engine->paper_paint != 0)
        return 0;
    for (const Cell &cell : engine->canvas) {
        std::memcpy(output, &cell.base, sizeof(Color));
        std::memcpy(output + 16, &cell.tooth, sizeof(float));
        std::memcpy(output + 20, &cell.bed, sizeof(float));
        std::memcpy(output + 24, &cell.ground_um, sizeof(float));
        output += 28;
    }
    return 1;
}

extern "C" int bp_probe_indexed_cells(const Engine *engine, const uint64_t *indices, uint32_t count,
                                     unsigned char *output) {
    if (!engine || !indices || !output || count > 2048)
        return 0;
    for (uint32_t i = 0; i < count; ++i) {
        if (indices[i] >= engine->canvas.size())
            return 0;
        std::memcpy(output + size_t(i) * sizeof(Cell), &engine->canvas[indices[i]], sizeof(Cell));
    }
    return 1;
}
