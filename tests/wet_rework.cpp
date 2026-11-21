#include "../engine/src/bristle.cpp"
#include <cassert>
#include <cmath>
#include <iostream>

static void close_to(double actual,double expected,double tolerance=1e-6) {
    assert(std::abs(actual-expected)<=tolerance);
}

int main() {
    for (bool workable : {false,true}) {
        Engine brush(4,4,13,0xffffff,60,false,1);
        if (workable) bp_rework_depth(&brush,8);
        Cell &cell=brush.canvas[5];
        cell.exposed.add(2,{0,0,1,1});
        cell.pass.add(3,{1,0,0,0});
        ++brush.stroke_number;
        brush.expose(cell,0,0,4);
        close_to(RidgeFlow::height(cell),5);
        close_to(bp_canvas_donor(&brush),2);
        close_to(brush.mobile_depth(cell,0),workable?5:3);
        close_to(cell.bound,workable?0:2);
        if (workable) {
            auto shallow=brush.reachable(cell,.25f),deep=brush.reachable(cell,.625f);
            close_to(shallow.first,2);
            close_to(shallow.second,0);
            close_to(deep.first,3);
            close_to(deep.second,2);
            cell.pass.add(1,{0,1,0,0});
            ++brush.stroke_number;
            brush.expose(cell,0,0,4);
            close_to(RidgeFlow::undercoat(cell),5);
            close_to(brush.mobile_depth(cell,0),6);
            close_to(cell.buried.color.tracer,.4f);
            brush.expose(cell,780,0,4);
            close_to(brush.mobile_depth(cell,780),0);
            close_to(cell.bound,6);
            close_to(cell.bound_tracer,2);
            cell.pass.add(2,{1,0,0,0});
            cell.pass_at=780;
            ++brush.stroke_number;
            brush.expose(cell,780,0,4);
            close_to(cell.exposed.color.tracer,0);
            close_to(cell.buried.amount,0);
            close_to(bp_canvas_donor(&brush),2);
        }
    }
    // A corrugated buried stratum must take part in both pressure and flux.
    Engine ridge(12,9,19,0xffffff,60,false,1);
    bp_rework_depth(&ridge,1);
    ridge.ridge.configure(12,9,1,.05,0);
    for (int y=0;y<9;++y) for (int x=0;x<12;++x) {
        Cell &c=ridge.canvas[y*12+x];
        c.buried.add(x==5?1.4f:.8f,{0,0,1,1});
        c.exposed.add(.1f,{1,0,0,0});
        ridge.ridge.mark(x,y);
    }
    double mass=bp_canvas_amount(&ridge), tag=bp_canvas_donor(&ridge);
    double peak=RidgeFlow::height(ridge.canvas[53]);
    ridge.ridge.advance(ridge.canvas,1,60);
    assert(ridge.ridge.moved>0 && RidgeFlow::height(ridge.canvas[53])<peak);
    close_to(bp_canvas_amount(&ridge),mass,1e-5);
    close_to(bp_canvas_donor(&ridge),tag,1e-5);
    std::cout<<"Fresh five-unit promotion, depth-dependent access, set donor and buried ridge passed.\n";
}
