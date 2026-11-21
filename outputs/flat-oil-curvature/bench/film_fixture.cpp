// Drive the production solver from known initial films without simulating a brush.
#include "../agent/src/bristle.cpp"

extern "C" void film_run(int w, int h, double dx, double ratio, double coefficient,
                         double threshold, double fraction, int face_step, double life,
                         const double *bed, const double *film, const double *tag,
                         int samples, const double *times, double *state, double *stats) {
    const size_t count = size_t(w) * h;
    std::vector<Cell> canvas(count);
    RidgeFlow flow;
    flow.configure(w, h, dx, coefficient, threshold);
    flow.ground_to_depth = 1;
    flow.depth_to_length = ratio;
    flow.face_mobility_step = face_step != 0;
    flow.timestep_fraction = fraction;
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x) {
            const size_t i = flow.index(x, y);
            Cell &cell = canvas[i];
            cell.ground_um = float(bed[i]);
            cell.pass.amount = float(film[i]);
            cell.pass_roundoff = film[i] - cell.pass.amount;
            cell.pass.color = {.25f, .5f, .75f, float(tag[i])};
            if (film[i] > 0) flow.mark(x, y);
        }
    for (int t = 0; t < samples; ++t) {
        flow.advance(canvas, times[t], life);
        const bool wet = flow.x0 <= flow.x1;
        if (wet) flow.prepare(canvas, life);
        double pressure_error = 0;
        for (int y = 0; y < h; ++y)
            for (int x = 0; x < w; ++x) {
                const size_t i = flow.index(x, y);
                const Cell &cell = canvas[i];
                const double pressure = flow.pressure_at(canvas, x, y);
                double *dst = state + size_t(t) * 3 * count + i;
                dst[0] = RidgeFlow::height(cell);
                dst[count] = RidgeFlow::upper(cell) * cell.pass.color.tracer +
                             RidgeFlow::lower(cell) * cell.exposed.color.tracer;
                dst[2 * count] = pressure;
                if (wet && x >= flow.x0 - 1 && x <= flow.x1 + 1 && y >= flow.y0 - 1 && y <= flow.y1 + 1)
                    pressure_error = std::max(pressure_error, std::abs(pressure - flow.nodes[i].pressure));
            }
        double *row = stats + size_t(t) * 4;
        row[0] = double(flow.steps);
        row[1] = double(flow.limited_donors);
        row[2] = flow.moved;
        row[3] = pressure_error;
    }
}
