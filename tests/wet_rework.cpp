#include "../engine/src/bristle.cpp"
#include <cassert>
#include <cmath>
#include <iostream>

static void close_to(double actual,double expected,double tolerance=1e-6) {
    assert(std::abs(actual-expected)<=tolerance);
}

static void squeeze_controls(int scale) {
    int n=32*scale;
    Engine brush(n,n,13,0xffffff,60,false,scale);
    bp_rework_depth(&brush,2);
    ++brush.stroke_number;
    for (Cell &c : brush.canvas) {
        c.exposed.add(.25f,{1,0,0,0});
        c.buried.add(1.5f,{0,0,1,1});
        c.bound=.125f;
    }
    double mass=bp_canvas_amount(&brush), donor=bp_canvas_donor(&brush);
    SqueezePatch::Tip tip{n*.5,n*.5,4.*scale,.75};
    brush.squeeze({tip},0,0,8);
    double expected=pi*16*.75/2;
    close_to(brush.squeezed_volume,expected,.002);
    assert(brush.squeezed_donor>0 && brush.squeezed_donor<brush.squeezed_volume);
    // A rotationally symmetric press on a uniform surface has zero angular
    // harmonics. Measure the rim alone, excluding the depressed footprint.
    double rim=0, mode4=0, mode8=0;
    for (int y=0;y<n;++y) for (int x=0;x<n;++x) {
        double gain=std::max(0.,RidgeFlow::height(brush.canvas[n*y+x])-1.875)*brush.cell_area;
        double angle=std::atan2(y+.5-tip.y,x+.5-tip.x);
        rim+=gain;
        mode4+=gain*std::cos(4*angle);
        mode8+=gain*std::cos(8*angle);
    }
    close_to(rim,expected,.002);
    std::cout<<"Disk at "<<scale<<"x: moved "<<rim<<", cos(4a) "<<mode4/rim
             <<", cos(8a) "<<mode8/rim<<"\n";
    double centre=RidgeFlow::height(brush.canvas[n*(n/2)+n/2]);
    assert(centre<1.3);
    // A current-pass deposit expelled onto clean ground must remain in the
    // new coat there. An approaching hair can recover it on its next stroke.
    Engine print(n,n,13,0xffffff,60,false,scale);
    bp_rework_depth(&print,2);
    ++print.stroke_number;
    Cell &source=print.canvas[n*(n/2)+n/2];
    source.contact=print.stroke_number;
    source.pass.add(1,{0,0,1,1});
    print.squeeze({tip},0,0,8);
    assert(print.squeezed_donor>0);
    for (Cell &c : print.canvas) {
        if (c.pass.amount<=0 || &c==&source) continue;
        print.expose(c,0,0,8);
        assert(c.pass.amount>0 && print.reachable(c,1).first==0);
    }
    ++print.stroke_number;
    for (Cell &c : print.canvas) {
        if (c.pass.amount<=0) continue;
        print.expose(c,0,0,8);
        assert(print.reachable(c,1).first>0);
    }
    double first=brush.squeezed_volume;
    // Identical pose and overlapping identical hairs cannot expel the film twice.
    brush.squeeze({tip,tip},0,0,8);
    brush.squeeze({},0,0,8);
    close_to(brush.squeezed_volume,first);
    // Follow a displaced source to an edge where some routes are closed.
    tip.x=.2;
    brush.squeeze({tip},0,0,8);
    assert(brush.squeezed_volume>first);
    close_to(bp_canvas_amount(&brush),mass,1e-5);
    close_to(bp_canvas_donor(&brush),donor,1e-5);
    for (const Cell &c : brush.canvas) {
        close_to(c.bound,.125);
        assert(c.exposed.amount>=0 && c.buried.amount>=0 && c.pass.amount>=0);
    }
    first=brush.squeezed_volume;
    brush.squeeze({},780,0,8);
    brush.squeeze({tip},780,0,8);
    close_to(brush.squeezed_volume,first);
}

int main() {
    for (int scale : {1,2,4}) squeeze_controls(scale);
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
    std::cout<<"Fresh five-unit promotion, depth-dependent access, set donor, buried ridge, displacement and fresh parcel identity passed.\n";
}
