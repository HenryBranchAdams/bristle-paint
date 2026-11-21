#include "../engine/src/bristle.cpp"
#include <cassert>
#include <cmath>
#include <iostream>

static void close_to(double actual,double expected,double tolerance=1e-6) {
    assert(std::abs(actual-expected)<=tolerance);
}

// A uniform strip ejects into open film on its right. The continuum pressure
// decays as cosh((end-x)/length) with zero slope at the closed outer wall.
static void strip_pressure(int scale) {
    int strip=4*scale, length=2*scale, open=8*length;
    RimPressure field(strip+open,1);
    for (int i=0;i<field.nx;++i) {
        if (i<strip) field.source[i]=1./strip;
        else field.release[i]=1./(length*length);
    }
    field.solve();
    std::vector<double> batch=field.source;
    double received=0,in_first_length=0,max_residual=0;
    for (int i=0;i<field.nx;++i) {
        double net=field.pressure[i]*field.release[i]-field.source[i];
        field.neighbors(i,[&](int j){net+=field.pressure[i]-field.pressure[j];});
        max_residual=std::max(max_residual,std::abs(net));
    }
    close_to(max_residual,0,1e-7);
    field.route([&](int i,int j,double share){batch[j]+=share*batch[i];},
                [&](int i,double share){
                    assert(i>=strip || share*batch[i]<1e-10);
                    received+=share*batch[i];
                    if (i<strip+length) in_first_length+=share*batch[i];
                });
    close_to(received,1,1e-8);
    double exact=1.-std::sinh(7.)/std::sinh(8.);
    close_to(in_first_length,exact,.005/(scale*scale));
    std::cout<<"Strip at "<<scale<<"x: first length "<<in_first_length
             <<", exact "<<exact<<", balance residual "<<max_residual<<"\n";
    // A dry cell collects incoming material. It cannot transmit pressure
    // to a second dry cell beyond it.
    RimPressure edge(5,1);
    edge.source[0]=1;
    edge.dry_edge[2]=edge.dry_edge[3]=edge.dry_edge[4]=1;
    edge.solve();
    std::vector<double> parcels=edge.source, landed(5);
    edge.route([&](int i,int j,double f){parcels[j]+=parcels[i]*f;},
               [&](int i,double f){landed[i]+=parcels[i]*f;});
    close_to(landed[2],1);
    close_to(landed[0]+landed[1]+landed[3]+landed[4],0);
}

static void squeeze_controls(int scale,bool pressure=false,double offset=0) {
    // Keep the outer square canvas beyond the five-radius pressure halo.
    int n=(pressure ? 64 : 32)*scale;
    Engine brush(n,n,13,0xffffff,60,false,scale);
    bp_rework_depth(&brush,2);
    ++brush.stroke_number;
    brush.pressure_rim=pressure;
    for (Cell &c : brush.canvas) {
        c.exposed.add(.25f,{1,0,0,0});
        c.buried.add(1.5f,{0,0,1,1});
        c.bound=.125f;
    }
    double mass=bp_canvas_amount(&brush), donor=bp_canvas_donor(&brush);
    SqueezePatch::Tip tip{n*.5+offset,n*.5+.37*offset,4.*scale,.75};
    brush.squeeze({tip},0,0,8);
    double expected=pi*16*.75/2;
    close_to(brush.squeezed_volume,expected,.002);
    assert(brush.squeezed_donor>0 && brush.squeezed_donor<brush.squeezed_volume);
    // A rotationally symmetric press on a uniform surface has zero angular
    // harmonics. Recover all release, including open area in mixed edge cells.
    double rim=0, mode4=0, mode8=0;
    for (int y=0;y<n;++y) for (int x=0;x<n;++x) {
        double increase=RidgeFlow::height(brush.canvas[n*y+x])-1.875;
        double gain=(increase+brush.previous_patch.at(x,y))*brush.cell_area;
        double angle=std::atan2(y+.5-tip.y,x+.5-tip.x);
        rim+=gain;
        mode4+=gain*std::cos(4*angle);
        mode8+=gain*std::cos(8*angle);
    }
    close_to(rim,expected,.002);
    if (pressure && scale==4) {
        assert(std::abs(mode4/rim)<.015 && std::abs(mode8/rim)<.015);
    }
    std::cout<<(pressure ? "Pressure" : "Rays")<<" disk (offset "<<offset<<") at "<<scale<<"x: moved "<<rim<<", cos(4a) "<<mode4/rim
             <<", cos(8a) "<<mode8/rim<<"\n";
    double centre=RidgeFlow::height(brush.canvas[n*(n/2)+n/2]);
    assert(centre<1.3);
    // A current-pass deposit expelled onto clean ground must remain in the
    // new coat there. An approaching hair can recover it on its next stroke.
    Engine print(n,n,13,0xffffff,60,false,scale);
    bp_rework_depth(&print,2);
    ++print.stroke_number;
    print.pressure_rim=pressure;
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

// An uncovered wet stratum can occupy either store after a covering pass.
static double empty_brush_pickup(bool lower, bool workable) {
    Engine engine(64, 36, 7, 0xffffff, 60, false, 1);
    bp_rework_depth(&engine, .75f);
    bp_pickup_undercoat(&engine, workable);
    int flat = bp_add_brush(&engine, 16, 17);
    assert(flat >= 0);
    for (Cell &c : engine.canvas) {
        Paint &bed = lower ? c.buried : c.exposed;
        bed.add(.4f, {0, 0, 1, 1});
    }
    Pose path[] = {{0, 8, 18, .7, 90, 0}, {480, 56, 18, .7, 90, 0}};
    double initial = bp_canvas_donor(&engine);
    bp_stroke(&engine, flat, path, 2);
    return initial - bp_canvas_donor(&engine);
}

static void disconnected_pressure() {
    // A column of dry ground splits two wet islands. The forced dry cell is
    // an independent identity row. Reset to a differently shaped window too.
    RimPressure field;
    for (int width : {11, 8}) {
        field.reset(width, 7);
        for (int i=0;i<width*7;++i) {
            int x=i%width;
            field.dry_edge[i]=x==width/2;
            field.release[i]=(x==0 || x+1==width) ? .35 : 0;
        }
        field.source[width*3+1]=.07;
        field.source[width*2+width/2]=.012;
        field.solve();
        for (int i=0;i<width*7;++i) {
            if (field.dry_edge[i]) {
                close_to(field.pressure[i],field.source[i],1e-8);
                continue;
            }
            double residual=field.release[i]*field.pressure[i]-field.source[i];
            field.neighbors(i,[&](int j){
                residual+=field.pressure[i]-(field.dry_edge[j] ? 0. : field.pressure[j]);
            });
            close_to(residual,0,1e-8);
            if (i%width>width/2) close_to(field.pressure[i],0);
        }
    }
}

int main() {
    disconnected_pressure();
    double reference = empty_brush_pickup(false, true);
    assert(reference > 0);
    close_to(empty_brush_pickup(true, true), reference);
    close_to(empty_brush_pickup(true, false), 0);
    for (int scale : {1,2,4}) {
        strip_pressure(scale);
        squeeze_controls(scale);
        squeeze_controls(scale,true);
        squeeze_controls(scale,true,.43);
    }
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
