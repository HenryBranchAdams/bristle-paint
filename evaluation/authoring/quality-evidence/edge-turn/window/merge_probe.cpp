#include "../../../../../engine/src/bristle.cpp"
#include <cstdio>

int main() {
    Engine engine(8,8,13,0xffffff,60,false,1);
    bp_rework_depth(&engine,2);
    auto &cell=engine.canvas[27];
    Color blue=pigment(rgb(0x152438)), pale=pigment(rgb(0xdadfe1));
    blue.tracer=1;
    cell.buried.add(2,blue);
    cell.exposed.add(.83f,pale);
    cell.pass.add(.01f,blue);
    ++engine.stroke_number;
    auto report=[&] {
        auto color=engine.surface_color(cell,27);
        std::printf("RGB %.6f %.6f %.6f; paint %.9f; donor %.9f; active layers %.6f %.6f %.6f\n",
            color.r,color.g,color.b,bp_canvas_amount(&engine),bp_canvas_donor(&engine),
            cell.buried.amount,cell.exposed.amount,cell.pass.amount);
    };
    report();
    engine.expose(cell,0,0,8);
    report();
}
