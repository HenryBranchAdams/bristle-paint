// Manufactured films bypass brush deposition, then use the production wait and cells.
// This translation unit is built only by the verification script.
#include "../agent/src/bristle.cpp"

extern "C" int ridge_fixture(int w, int h, double dx, double rate, double threshold, double lifetime,
                             const double *input, const double *waits, int count, double *output) {
    try {
        Engine engine(w, h, 1, 0xffffff, float(lifetime), false, 1);
        engine.pitch = float(dx);
        engine.cell_area = float(dx * dx);
        if (!bp_enable_leveling(&engine, rate, threshold))
            return 0;
        size_t n = size_t(w) * h;
        for (size_t i = 0; i < n; ++i) {
            Cell &c = engine.canvas[i];
            auto field = [&](int k) { return float(input[k * n + i]); };
            c.exposed = {field(0), {.18f + field(3), .32f, .54f, field(3)}};
            c.pass = {field(1), {.75f, .42f + field(4), .12f, field(4)}};
            c.bound = field(2);
            c.bound_tracer = field(5);
            c.exposed_at = -field(6);
            c.pass_at = -field(7);
            c.contact = uint32_t(field(8));
            c.exposed_film = .2f * c.exposed.amount;
            c.pass_film = .7f * c.pass.amount;
            if (c.pass.amount + c.exposed.amount > 0)
                engine.ridge.mark(int(i % w), int(i / w));
        }
        for (int k = 0; k < count; ++k)
            bp_wait(&engine, waits[k]);
        for (size_t i = 0; i < n; ++i) {
            const Cell &c = engine.canvas[i];
            auto write = [&](int k, double value) { output[k * n + i] = value; };
            write(0, RidgeFlow::height(c));
            write(1, engine.mobile_depth(c, float(engine.time)));
            write(2, c.bound_tracer + double(c.exposed.amount) * c.exposed.color.tracer +
                     double(c.pass.amount) * c.pass.color.tracer);
            write(3, c.bound);
            write(4, c.bound_tracer);
            write(5, double(c.exposed_film) + c.pass_film);
            write(6, double(c.exposed.amount) * c.exposed.color.r + double(c.pass.amount) * c.pass.color.r);
            write(7, double(c.exposed.amount) * c.exposed.color.g + double(c.pass.amount) * c.pass.color.g);
            write(8, double(c.exposed.amount) * c.exposed.color.b + double(c.pass.amount) * c.pass.color.b);
        }
        return 1;
    } catch (...) {
        return 0;
    }
}
