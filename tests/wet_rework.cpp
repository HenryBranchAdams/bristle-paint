#include "../bristle_paint/src/bristle.cpp"
#include <cassert>
#include <cmath>
#include <iostream>
#include <numeric>

static void close_to(double actual,double expected,double tolerance=1e-6) {
    assert(std::abs(actual-expected)<=tolerance);
}

static void srgb_rounding() {
    for (int i=0;i<256;++i) assert(srgb.encode(srgb.decoded[i])==i);
    for (int i=0;i<255;++i) {
        double threshold=srgb.boundaries[i];
        assert(srgb.encode(std::nextafter(threshold,0.))==i);
        assert(srgb.encode(threshold)==i+1);
        assert(srgb.encode(std::nextafter(threshold,1.))==i+1);
    }
    assert(srgb.encode(-std::numeric_limits<double>::infinity())==0);
    assert(srgb.encode(std::numeric_limits<double>::infinity())==255);
    assert(srgb.encode(std::numeric_limits<double>::quiet_NaN())==255);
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
        c.exposed.add(.25f,{{1,0,0},0});
        c.buried.add(1.5f,{{0,0,1},1});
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
    source.pass.add(1,{{0,0,1},1});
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
        bed.add(.4f, {{0, 0, 1}, 1});
    }
    Pose path[] = {{0, 8, 18, .7, 90, 0}, {480, 56, 18, .7, 90, 0}};
    double initial = bp_canvas_donor(&engine);
    bp_stroke(&engine, flat, path, 2);
    return initial - bp_canvas_donor(&engine);
}

static void pressure_order() {
    // Exact ties, small negative residuals and nearly flat gradients all affect
    // the order in which a receiver mixes its upstream parcels.
    for (int count : {511, 512, 4097}) {
        RimPressure field(count,1);
        std::vector<int> expected(count);
        for (int flat : {0,1}) {
            std::iota(expected.begin(),expected.end(),0);
            for (int i=0;i<count;++i) {
                double p=flat ? 1.+std::ldexp(double(i),-45) : double(hash32(i)%151)-37;
                field.pressure[i]=i%7 ? p : (i%2 ? -0. : 0.);
            }
            std::stable_sort(expected.begin(),expected.end(),[&](int i,int j) {
                return field.pressure[i]>field.pressure[j];
            });
            field.route([](int,int,double){},[](int,double){});
            assert(field.order==expected);
        }
    }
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

// Each iteration can move the influence of a source by one site. With the
// walls still out of reach, padding the window must preserve every bit.
static void spreading_pressure() {
    auto pulse = [](int r, int steps) {
        const int n = 2*r+1;
        RimPressure field(n,n);
        field.max_iterations=steps;
        for (int i=0;i<n*n;++i) {
            const int x=i%n-r, y=i/n-r;
            field.release[i]=.18+.01*(x*x+y*y);
        }
        field.source[n*r+r]=.75;
        field.solve();
        return field.pressure;
    };
    for (int steps : {1,2,4,7}) {
        const int r=steps, large=steps+8;
        auto center=pulse(r,steps), padded=pulse(large,steps);
        for (int y=-large;y<=large;++y) for (int x=-large;x<=large;++x) {
            const double p=padded[(y+large)*(2*large+1)+x+large];
            if (std::abs(x)+std::abs(y)>=steps) assert(p==0.);
            else {
                assert(p>0.);
                assert(p==center[(y+r)*(2*r+1)+x+r]);
            }
        }
    }
}

// Compare optical order as well as the material ledger on an undisturbed stack.
static void aging_order(bool reversed,bool deep,int n,float through) {
    Engine e(3,3,1,0xffffff,60,false,1);
    bp_rework_depth(&e,1);
    assert(bp_record_layers(&e,1,1,1,1));
    Cell &c=e.canvas[4];
    Tint blue=pigment(rgb(0x0000ff)), red=pigment(rgb(0xff0000));
    blue.tracer=1;
    Paint &lower=deep ? c.buried : c.exposed;
    Paint &upper=deep ? c.exposed : c.pass;
    lower.add(2,reversed ? red : blue);
    upper.add(3,reversed ? blue : red);
    unsigned char original[3],aged[3];
    e.image(original,1,1,1,1);
    for (int i=0;i<n;++i) bp_wait(&e,double(through)/n);
    e.image(aged,1,1,1,1);
    assert(std::equal(aged,aged+3,original));
    double wet=through>=720 ? 0 : std::exp(-through/60.);
    close_to(RidgeFlow::height(c),5);
    close_to(bp_canvas_donor(&e),reversed ? 3 : 2);
    close_to(e.mobile_depth(c,through),5*wet);
    close_to(c.bound,5*(1-wet));
    uint64_t offset[2]; double amount[4],donor[4]; uint8_t kind[4];
    int count=bp_read_layers(&e,1,1,1,1,offset,amount,donor,kind,4);
    assert(count==(wet>0 ? 4 : 2));
    for (int i=0;i<count;++i) {
        bool bottom=i<count/2;
        close_to(donor[i],(bottom!=reversed) ? amount[i] : 0);
        bool mobile=wet>0 && i%2==1;
        close_to(amount[i],(bottom?2:3)*(mobile?wet:1-wet));
        assert(kind[i]==(mobile ? (bottom ? (deep?3:1) : (deep?1:2)) : 0));
    }
    if (!reversed && !deep && through==300)
        std::cout<<"Stationary blue under red at 300 s, "<<n<<" updates: RGB "
                 <<int(aged[0])<<" "<<int(aged[1])<<" "<<int(aged[2])
                 <<", layers "<<count<<", remaining wet "<<e.mobile_depth(c,through)<<"\n";
}

// After aging, the wet fraction can still move. Its fixed red portion must
// stay over the older blue. A later green pass must appear above both.
static void rework_aged_stack() {
    Engine e(3,3,1,0xffffff,60,false,1);
    bp_rework_depth(&e,8);
    assert(bp_record_layers(&e,1,1,1,1));
    Cell &c=e.canvas[4];
    Tint blue=pigment(rgb(0x0000ff)), red=pigment(rgb(0xff0000)), green=pigment(rgb(0x00ff00));
    blue.tracer=1;
    c.exposed.add(2,blue); c.pass.add(3,red);
    c.exposed_film=.25f; c.pass_film=.5f;
    for (int i=0;i<6;++i) bp_wait(&e,5);
    ++e.stroke_number;
    e.expose(c,30,0,8);
    double accessible=3*std::exp(-.5);
    close_to(e.reachable(c,1).first,accessible);
    RidgeFlow::Mixture removed;
    double budget=accessible;
    e.lift_wet(c.exposed,c.exposed_roundoff,c.exposed_film,budget,removed);
    close_to(removed.tag,0);
    close_to(removed.amount,accessible);
    c.pass.add(1,green); c.pass_at=30;
    bp_wait(&e,30);
    uint64_t offsets[2]; double amount[8],donor[8]; uint8_t kind[8];
    int n=bp_read_layers(&e,1,1,1,1,offsets,amount,donor,kind,8);
    double traced=0,untagged=0;
    bool above_blue=false;
    for (int i=0;i<n;++i) {
        if (donor[i]==0) above_blue=true;
        else assert(!above_blue);
        traced+=donor[i]; untagged+=amount[i]-donor[i];
    }
    close_to(traced,2); close_to(untagged,4-removed.amount);
    Color expected=optics.coat(c.base,blue.parts,2,.25f);
    expected=optics.coat(expected,red.parts,float(3-accessible),float(.5*(1-std::exp(-.5))));
    expected=optics.coat(expected,green.parts,1);
    auto actual=e.surface_color(c,4);
    close_to(actual.r,expected.r,2e-6); close_to(actual.g,expected.g,2e-6); close_to(actual.b,expected.b,2e-6);
}

// Bookkeeping at a new contact must leave the light coat above the blue one.
// The grouped paint remains available to a deeper pass and can age in place.
static void ordered_buried_coat(int steps) {
    Engine e(3,3,1,0xffffff,60,false,1);
    bp_rework_depth(&e,8);
    bp_ordered_buried_optics(&e);
    assert(bp_record_layers(&e,1,1,1,1));
    Cell &c=e.canvas[4];
    Tint blue=pigment(rgb(0x152438)), pale=pigment(rgb(0xdadfe1));
    Tint green=pigment(rgb(0x426d42));
    blue.tracer=1;
    c.buried.add(2,blue);
    c.exposed.add(.83f,pale);
    c.pass.add(.01f,blue);
    c.buried_film=.2f;
    c.exposed_film=.14f;
    uint8_t before[3], after[3];
    bp_albedo(&e,before,1,1,1,1);
    ++e.stroke_number;
    e.expose(c,0,0,8);
    bp_albedo(&e,after,1,1,1,1);
    assert(std::equal(before,before+3,after));
    close_to(RidgeFlow::height(c),2.84);
    close_to(bp_canvas_donor(&e),2.01);
    close_to(e.reachable(c,1).second,2.83);
    for (int i=0;i<steps;++i) bp_wait(&e,3./steps);
    bp_albedo(&e,after,1,1,1,1);
    assert(std::equal(before,before+3,after));

    RidgeFlow::Mixture collected;
    double remaining=.60;
    e.lift_buried(c,remaining,collected);
    close_to(remaining,0);
    close_to(collected.amount,.60);
    close_to(collected.tag,.60*2/2.83);
    close_to(bp_canvas_donor(&e)+collected.tag,2.01);
    close_to(RidgeFlow::height(c)+collected.amount,2.84);
    c.pass.add(.4f,green);
    c.pass_at=3;
    float proportion=float(1.-.60/2.83);
    Color expected=optics.coat(c.base,blue.parts,2*proportion,.2f*proportion);
    expected=optics.coat(expected,pale.parts,.83f*proportion,.14f*proportion);
    expected=optics.coat(expected,blue.parts,.01f);
    expected=optics.coat(expected,green.parts,.4f);
    for (double delay : {0.,800.}) {
        for (int i=0;i<steps;++i) bp_wait(&e,delay/steps);
        auto actual=e.surface_color(c,4);
        close_to(actual.r,expected.r); close_to(actual.g,expected.g); close_to(actual.b,expected.b);
        uint64_t offsets[2]; double amount[16],donor[16]; uint8_t kind[16];
        int n=bp_read_layers(&e,1,1,1,1,offsets,amount,donor,kind,16);
        double sum=0,tag=0;
        assert(n>=4);
        assert(donor[0]>0 && donor[n-1]==0);
        for (int i=0;i<n;++i) { sum+=amount[i]; tag+=donor[i]; }
        close_to(sum+collected.amount,3.24);
        close_to(tag+collected.tag,2.01);
    }
    close_to(e.mobile_depth(c,803),0);

    for (unsigned i=0;i<CuringCell::pooled_coats+3;++i) {
        c.pass.add(.13f,i%2 ? blue : pale);
        c.pass_at=803;
        ++e.stroke_number;
        e.expose(c,803,0,8);
    }
    assert(e.curing.at(4));
    const auto &layers=e.curing[4]->buried;
    assert(layers && layers->size()==CuringCell::pooled_coats);
    close_to(RidgeFlow::height(c)+collected.amount,3.24+.13*(CuringCell::pooled_coats+3));
    close_to(bp_canvas_donor(&e)+collected.tag,2.01+.13*((CuringCell::pooled_coats+3)/2));
}

// A cut through 60 um of cream over 80 um of blue must give the same
// material whether the cream arrived in one layer or many.
static void wet_section() {
    // Setting can leave a positive depth smaller than the float store.
    // A subsequent lift must clear its film and depth correction together.
    {
        Engine e(1,1,7,0xffffff,60,false,1);
        auto &c=e.canvas[0];
        c.buried_film=std::numeric_limits<float>::denorm_min();
        c.buried_roundoff=.4*c.buried_film;
        e.tool_take(0,0,1.,0);
        assert(c.buried_roundoff==0. && c.buried_film==0.f);
    }
    for (int coats : {1,2,3,5,8,32}) {
        Engine e(1,1,7,0xffffff,60,false,1);
        bp_rework_depth(&e,.75f);
        bp_ordered_buried_optics(&e);
        bp_pickup_undercoat(&e,2);
        assert(bp_record_layers(&e,0,0,1,1));
        auto &c=e.canvas[0];
        auto lay=[&](float q,Tint ink) {
            ++e.stroke_number;
            e.expose(c,0,0,8);
            c.pass.add(q,ink);
            c.pass_film=.2f*q;
        };
        Tint blue=pigment(rgb(0x103576)), pale=pigment(rgb(0xe7ded3));
        blue.tracer=1;
        lay(2,blue);
        for (int i=0;i<coats;++i) lay(1.5f/coats,pale);
        ++e.stroke_number;
        e.expose(c,0,0,8);
        auto skim=e.tool_take(0,0,1.,0);
        close_to(skim.amount,1.);
        close_to(skim.tag,0.);
        close_to(skim.film,.2);
        close_to(skim.color().parts[0],pale.parts[0]);
        // 20 um of cream remain. A 30 um contact reaches 10 um of blue.
        auto [top,deep]=e.reachable(c,1);
        close_to(e.brush_pickup(c,deep,top+deep,0).tracer,1./3);
        close_to(bp_canvas_amount(&e),2.5);
        close_to(e.brush_pickup(c,deep,top+deep,.15f).tracer,1./3);
        RidgeFlow::Mixture older,fresh;
        ++e.stroke_number;
        e.take_displacement(0,0,.60,0,older,fresh);
        close_to(older.amount,.60);
        close_to(older.tag,.20);
        close_to(older.film,.12);
        close_to(bp_canvas_amount(&e),1.75);
        close_to(bp_canvas_donor(&e),1.75);
        auto under=optics.coat(c.base,blue.parts,1.75,.35f);
        auto actual=e.surface_color(c,0);
        close_to(actual.r,under.r); close_to(actual.g,under.g); close_to(actual.b,under.b);
        bp_wait(&e,780);
        close_to(e.mobile_depth(c,780),0);
        close_to(c.bound_tracer,1.75);
    }
}

// A fully confined 3-cell charge has enough space immediately beside it.
// The outside canvas must receive nothing. An immobile undercoat stays fixed.
static void confined_charge() {
    Engine e(11,7,13,0xffffff,60,false,1);
    bp_rework_depth(&e,1);
    ++e.stroke_number;
    for (auto &c:e.canvas) c.bound=.125;
    for (int x=4;x<=6;++x) {
        auto &c=e.canvas[3*11+x];
        c.pass.add(.5,{{1,0,0},0});
        c.contact=e.stroke_number;
        c.buried.add(.5,{{0,0,1},1});
    }
    auto &f=e.contact_gap;
    f.reset(0,0,11,7);
    for (int y=1;y<6;++y) for (int x=1;x<10;++x) f.gap[y*11+x]=.6;
    double mass=bp_canvas_amount(&e), donor=bp_canvas_donor(&e);
    for (int n=0;n<2;++n) e.project_contact_gap(0,0,1);
    assert(e.gap_status[ContactGap::projected]>=1);
    assert(e.gap_status[ContactGap::unconverged]==0);
    close_to(bp_canvas_amount(&e),mass);
    close_to(bp_canvas_donor(&e),donor);
    for (int y=0;y<7;++y) for (int x=0;x<11;++x) {
        const auto &c=e.canvas[y*11+x];
        close_to(c.bound,.125);
        double wet=e.mobile_depth(c,0);
        assert(wet<=.600001);
        if (x==0 || x==10 || y==0 || y==6) close_to(wet,0);
        if (x>=4 && x<=6 && y==3) close_to(c.buried.amount,.5);
    }
}

// Two identical occupied footprints impose the same gap as one. A held tip
// has no second volume budget. A lifted tip clears the film on this support.
static void gap_tip_controls(bool pressure_layers=false) {
    std::vector<double> original;
    for (int duplicate : {0,1}) {
        Engine e(24,24,2,0xffffff,60,false,1);
        e.paint_unit_um=40; e.full_indent_um=500; e.gap_pixel_um=50;
        bp_sliding_contact(&e,pressure_layers ? 3 : 0);
        bp_rework_depth(&e,1);
        for (int y=0;y<24;++y) for (int x=0;x<24;++x) {
            auto &c=e.canvas[y*24+x];
            c.ground_um=x>=12 ? 20 : 0;
            c.exposed.add(.6f,{{0,0,1},1});
        }
        double mass=bp_canvas_amount(&e);
        SqueezePatch::Tip disk{12.2,12.,3.,.25,100};
        e.squeeze({disk},0,0,4);
        close_to(e.squeezed_volume,0);
        disk.plane_um=-100;
        std::vector<SqueezePatch::Tip> tips(1+duplicate,disk);
        e.squeeze(tips,0,0,4);
        double first=e.squeezed_volume;
        assert(first>0);
        e.squeeze(tips,0,0,4);
        close_to(first,e.squeezed_volume,1e-6);
        close_to(bp_canvas_amount(&e),mass,1e-5);
        close_to(bp_canvas_donor(&e),mass,1e-5);
        std::vector<double> heights;
        for (const auto &c:e.canvas) heights.push_back(RidgeFlow::height(c));
        if (duplicate) assert(original==heights);
        else original=heights;
    }
}

// The two-wall, no-slip solution moves the center of a compact patch by half
// the wall travel. Include diagonal, subdivided and opposing wall motions.
static void sliding_controls() {
    SlidingFace partial;
    partial.cover(.1,.5,.3);
    partial.cover(.3,.7,-.1);
    close_to(partial.mean_film_travel(),.5*(.2*.3+.2*.1-.2*.1));
    for (int kind=0;kind<7;++kind) {
        Engine e(24,18,13,0xffffff,60,false,1);
        bp_rework_depth(&e,2);
        e.stroke_number=1;
        Cell &source=e.canvas[9*e.w+12];
        source.exposed.add(1,{{0,0,1},1});
        source.bound=2;
        e.paint_unit_um=40; e.gap_pixel_um=50;
        // A flat platen over a uniform-depth wet film, with a compact donor.
        for (Cell &c:e.canvas) {
            c.exposed.add(&c==&source ? 2 : 3,{{1,0,0},0});
            c.bound=2;
        }
        SqueezePatch::Tip tip{12,9,60,100,200,1.2,-.6,true};
        if (kind==1) {tip.dx=-1.2; tip.dy=.6;}
        if (kind==3) tip.sustained=false;
        if (kind==6) tip.plane_um=280; // Entire wall above even the blue patch.
        auto second=tip;
        if (kind==4) {second.dx=-tip.dx; second.dy=-tip.dy;}
        std::vector<SqueezePatch::Tip> tips={tip};
        if (kind==2 || kind==4) tips.push_back(second);
        e.slide_under_tips(tips,kind==5 ? 780 : 0,0,5);
        double xshift=0,yshift=0;
        for (int y=0;y<e.h;++y) for (int x=0;x<e.w;++x) {
            const Cell &c=e.canvas[y*e.w+x];
            double film=c.exposed.amount*c.exposed.color.tracer+c.pass.amount*c.pass.color.tracer+c.buried.amount*c.buried.color.tracer;
            xshift+=(x-12)*film; yshift+=(y-9)*film;
            assert(film>=-1e-12);
        }
        close_to(xshift,kind<3 ? .5*tip.dx : 0);
        close_to(yshift,kind<3 ? .5*tip.dy : 0);
        close_to(bp_canvas_donor(&e),1);
        close_to(bp_canvas_amount(&e),24*18*5,1e-5);
    }
}

// Uniform wet film under a translating plane. Tag a single column in each
// stratum in turn, then measure motion and migration across stratum boundaries.
static void layered_slide_control() {
    for (int tag=0;tag<3;++tag) for (int mirror:{-1,1}) for (int repeats:{1,24}) {
        const int w=64,h=5;
        Engine e(w,h,19,0xffffff,60,false,1);
        e.stroke_number=1; e.paint_unit_um=40; e.gap_pixel_um=50;
        bp_rework_depth(&e,2);
        bp_sliding_contact(&e,2);
        const double depth[]={2.,2.,1.},speed[]={.2,.6,.9};
        for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
            Cell &c=e.canvas[size_t(y)*w+x];
            c.contact=1;
            auto slots=e.wet_slots(c);
            for (int k=0;k<3;++k)
                slots[k].paint.add(depth[k],{{float(k==2),float(k==1),float(k==0)},float(k==tag && x==32)});
        }
        double amount=bp_canvas_amount(&e), donor=bp_canvas_donor(&e);
        SqueezePatch::Tip tip{32,2,120,200,190,mirror*.2,0,true};
        for (int k=0;k<repeats;++k) e.slide_under_tips({tip,tip},0,0,8);
        double centroid=0,misplaced=0;
        for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
            auto slots=e.wet_slots(e.canvas[size_t(y)*w+x]);
            for (int k=0;k<3;++k) {
                double q=slots[k].depth()*slots[k].paint.color.tracer;
                centroid+=(x-32)*q;
                if (k!=tag) misplaced+=q;
            }
        }
        close_to(centroid/donor,tip.dx*repeats*speed[tag],2e-5);
        close_to(misplaced,0);
        close_to(bp_canvas_amount(&e),amount,1e-5);
        close_to(bp_canvas_donor(&e),donor,1e-5);
    }
}

static void pressure_pigment_control() {
    Engine e(14,1,4,0xffffff,60,false,1);
    e.stroke_number=1; bp_rework_depth(&e,2); bp_sliding_contact(&e,3);
    for (int x=1;x<13;++x) {
        Cell &c=e.canvas[x];
        c.contact=1;
        c.buried.add(2,{{0,0,1},float(x==1 || x==12)});
        c.pass.add(3,{{1,0,0},0});
    }
    auto &f=e.contact_gap;
    f.reset(0,0,14,1);
    for (int x=1;x<13;++x) f.gap[x]=4.99;
    e.project_contact_gap(0,0,8);
    for (int x:{0,13}) {
        const Cell &c=e.canvas[x];
        close_to(c.buried.amount,.06*.352,2e-7);
        close_to(c.buried.color.tracer,1);
        close_to(c.pass.amount,.06*(1.-.352),2e-7);
        close_to(c.pass.color.tracer,0);
        close_to(c.exposed.amount,0);
    }
    close_to(bp_canvas_donor(&e),4);
    close_to(bp_canvas_amount(&e),60);
    // Outside the occupied footprint the upper surface is shear-free.
    Engine open(1,1,2,0xffffff,60,false,1);
    open.stroke_number=1; bp_rework_depth(&open,2);
    open.canvas[0].buried.add(2,{{0,0,1},1});
    open.canvas[0].exposed.add(3,{{1,0,0},0});
    Engine::Layers parcel{};
    close_to(open.draw_pressure_layers(0,0,1,false,parcel,0,0,8),1);
    close_to(parcel[0].tag,.208);
}

// Both engines remain alive while aging folds each thin red/blue stack.
static void independent_optical_depths() {
    Engine normal(3,3,11,0xffffff,60,false,1),strong(3,3,11,0xffffff,60,false,1);
    assert(bp_set_optical_depth(&strong,2) && !bp_set_optical_depth(&normal,0));
    Tint red=pigment(rgb(0xe74025)),blue=pigment(rgb(0x254ce0));
    blue.tracer=1;
    for (auto *e : {&normal,&strong}) {
        e->stroke_number=1;
        Cell &c=e->canvas[4];
        c.exposed.add(.13,blue); c.exposed_film=.02;
        c.pass.add(.21,red); c.pass_film=.07;
        assert(!bp_set_optical_depth(e,3));
    }
    Color initial[2];
    for (int step=0;step<=12;++step) {
        Color results[2];
        int arm=0;
        for (auto *e : {&normal,&strong}) {
            Cell &c=e->canvas[4];
            results[arm++]=e->surface_color(c,4);
            close_to(bp_canvas_amount(e),.34,1e-6); close_to(bp_canvas_donor(e),.13,1e-6);
        }
        if (step==0) {
            for (int i=0;i<2;++i) initial[i]=results[i];
            assert(std::abs(initial[0].g-initial[1].g)>.05);
        }
        for (int i=0;i<2;++i) {
            close_to(results[i].r,initial[i].r,2e-6); close_to(results[i].g,initial[i].g,2e-6);
            close_to(results[i].b,initial[i].b,2e-6);
        }
        bp_wait(&normal,60); bp_wait(&strong,60);
    }
}

// A diagonal sliding tip on a rectangular source patch. Compare the swept
// geometry to a dense time integral of independently placed stationary tips.
static void sliding_footprint_control() {
    auto tip = EllipticFootprint::oriented(.68,.39,.8,.6);
    auto swept = EllipticFootprint::oriented(.68,.39,.8,.6,.18,.24);
    // Sample just inside and outside the last quadrature footprint.
    // A narrow corner can be reachable even when the cell center isn't.
    const auto narrow=EllipticFootprint::oriented(.71,.07,1,0);
    const auto moving=EllipticFootprint::oriented(.71,.07,1,0,0,.63);
    for (double pitch : {1.,.25,.125}) for (double side : {-1.,1.}) {
        for (double offset : {-.0001,.0001}) {
            const double y=side*(.07+.5*pitch+.63*EllipticFootprint::outer_node+offset);
            const double dy=y-side*.63*EllipticFootprint::outer_node;
            const float expected=float(.1739274225687269*narrow.stationary_mean<true>(0,dy,pitch));
            assert((expected>0)==(offset<0));
            assert(moving.mean<true>(0,y,pitch)==expected);
        }
    }
    for (double x : {-.35,.05,.24}) {
        for (double y : {-.19,.07,.31}) {
            double expected=0, thick_expected=0;
            for (int i=0; i<1024; ++i) {
                double time=(i+.5)/512.-1.;
                expected+=tip.rectangle<false>(x+time*.18,y+time*.24,.17,.35)/1024;
                thick_expected+=tip.rectangle<true>(x+time*.18,y+time*.24,.17,.35)/1024;
            }
            close_to(swept.rectangle<false>(x,y,.17,.35),expected,.003);
            close_to(swept.rectangle<true>(x,y,.17,.35),thick_expected,.003);
        }
    }
    // Grip and film can switch dominance as a thick donor crosses unit depth.
    for (double depth : {.1,1.,1.1,3.}) {
        for (double grip : {0.,.6,2.}) {
            for (double film : {0.,.7,2.5}) {
                double single=depth-integrated_pickup(depth,grip,film);
                double remaining=depth;
                for (int i=0;i<16;++i)
                    remaining-=integrated_pickup(remaining,grip/16,film/16);
                close_to(single,remaining,1e-12);
            }
        }
    }
}

// A level set coat hides a corrugated ground. A fresh wedge on it becomes
// part of the firm interface as it ages. Compare the native separable filter
// with a direct box average, including its boundary convention.
static void firm_bed_control(int scale) {
    int width = 17*scale, height = 9*scale;
    Engine e(width,height,11,0xffffff,60,false,scale);
    e.full_indent_um = 500;
    e.paint_unit_um = 40;
    e.full_rework_depth = 1;
    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            Cell &c = e.canvas[y*width+x];
            c.ground_um = x % 2 ? -25 : 25;
            c.bound = (50-c.ground_um)/40;
            c.pass.amount = x < width/2 ? .5f : 0.f;
        }
    }
    for (double time : {0.,60.}) {
        e.time = time;
        e.average_bed(1, true);
        int reach = 4*scale;
        for (int x = 0; x < width; ++x) {
            double expected = 0;
            for (int i = x-reach; i <= x+reach; ++i) {
                double depth = std::clamp(i,0,width-1) < width/2 ? .5 : 0.;
                expected += .5 + (50+40*depth*(-std::expm1(-time/60)))/500;
            }
            close_to(e.canvas[x].bed, expected/(2*reach+1), 2e-6);
        }
    }
}

// Compare every cell, including the far side of each sliding sum. Moving
// windows can carry a rounding difference well past the last touched cell.
static void updated_bed_control(int scale, bool oil) {
    const bool large = oil && scale == 3;
    const int w = large ? 537 : 73, h = large ? 257 : 39;
    Engine e(w,h,11,0xffffff,60,false,scale);
    e.full_indent_um = 500;
    e.paint_unit_um = 40;
    e.full_rework_depth = 1;
    e.relative_release = oil;
    e.oil_clock = oil;
    if (large) e.palette = std::make_unique<OilSpectrum>();
    for (size_t i=0; i<e.canvas.size(); ++i)
        e.canvas[i].ground_um = float(std::sin(i*0.08)*42.);
    auto check = [&] {
        e.refresh_bed();
        std::vector<float> cached;
        for (const auto &cell:e.canvas) cached.push_back(cell.bed);
        e.average_bed(1.f,true);
        for (size_t i=0; i<cached.size(); ++i)
            assert(cached[i]==e.canvas[i].bed);
    };
    check();
    for (int i : {0, w-1, w, 18*w+17, w*h-1}) {
        Cell &cell = e.canvas[i];
        e.before_surface_write(cell);
        cell.bound = 0.12345f;
        cell.pass.amount = 3.25f;
        cell.pass_roundoff = 1.e-8;
        cell.pass_at = float(e.time);
        if (oil) {
            // A faster pigment beneath a fresh top coat must wake the block.
            cell.buried.amount = .42f;
            cell.buried_at = cell.pass_at;
            cell.buried.color.parts[3] = 1.f;
            cell.buried.color.exposure = .00004;
        }
        check();
        if (oil) {
            const OilClock clock(0.,e.open_seconds,0.,large);
            float next = clock.fully_open_until(cell.buried.color,cell.buried_at);
            e.time = std::nextafter(next,0.f);
            check();
            e.time = next;
            check();
            e.time += .035;
            check();
        }
        e.time += 23.;  // Remaining wet regions age even without a write.
        check();
        check();  // A second dab at the same clock value can reuse the bed.
        e.before_surface_write(cell);
        cell.bound += 0.5f;
        check();
        e.time = std::nextafter(float(e.time), std::numeric_limits<float>::infinity());
        check();
    }
    e.finish_wait(e.time+1200.,true);
    check();
    check();
    e.before_surface_write(e.canvas[w+7]);
    e.canvas[w+7].bound = 1.5f;
    check();
}

static void mapped_bed_control(int w, int h, int scale, int nx, int ny, bool relative) {
    Engine e(w,h,11,0xffffff,60,false,scale,true);
    Engine plain(w,h,11,0xffffff,60,false,scale,true);
    if (relative) {
        bp_relative_release(&e, scale);
        bp_relative_release(&plain, scale);
    }
    std::vector<float> scan(size_t(nx)*ny);
    for (size_t i=0; i<scan.size(); ++i) scan[i]=float(std::sin(i*0.08)*421.);
    bp_firm_tuft_bed(&e,1);
    for (auto *candidate : {&e,&plain}) {
        assert(bp_set_ground(candidate,scan.data(),nx,ny,23.17,500.,40.,0xeafbca,2));
    }
    assert(e.bed_reference_um==plain.bed_reference_um);
    assert(e.contact_ground.limits==plain.contact_ground.limits);
    assert(!e.firm_bed.revisit.empty());
    for (size_t i=0; i<e.canvas.size(); ++i) {
        const Cell &cell=e.canvas[i];
        assert(cell.ground_um==plain.canvas[i].ground_um);
        assert(cell.tooth==plain.canvas[i].tooth);
        assert(cell.bed==plain.canvas[i].bed);
        assert(e.firm_bed.heights[i]==e.bed_height(e.free_surface_um(cell)));
    }
    for (size_t i: {size_t(0), e.canvas.size()-1, e.canvas.size()/2}) {
        e.before_surface_write(e.canvas[i]);
        e.canvas[i].bound=plain.canvas[i].bound=.5f;
        e.canvas[i].pass.amount=plain.canvas[i].pass.amount=.2f;
        e.time=plain.time=e.time+.001;
        e.refresh_bed();
        plain.average_bed(1.f,true);
        for (size_t j=0; j<e.canvas.size(); ++j)
            assert(e.canvas[j].bed==plain.canvas[j].bed);
    }
}

static void relative_bed_control(int scale) {
    int w = 18 * scale, h = 10 * scale;
    Engine centered(w, h, 11, 0xffffff, 60, false, scale);
    Engine raised(w, h, 11, 0xffffff, 60, false, scale);
    std::vector<float> ground(w * h);
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x)
            ground[y * w + x] = float(5 * x) / scale + (x / scale % 2 ? -12.f : 12.f);
    bp_relative_release(&centered, scale);
    bp_relative_release(&raised, scale);
    assert(bp_set_ground(&centered, ground.data(), w, h, 0., 500., 40., 0xffffff, 0));
    assert(bp_set_ground(&raised, ground.data(), w, h, -500., 500., 40., 0xffffff, 0));
    for (size_t i = 0; i < ground.size(); ++i) {
        close_to(raised.canvas[i].ground_um - centered.canvas[i].ground_um, 500.);
        close_to(raised.canvas[i].bed, centered.canvas[i].bed, 2e-6);
        if (ground[i] < 34.f)
            centered.canvas[i].bound = raised.canvas[i].bound = (34.f - ground[i]) / 40.f;
    }
    centered.average_bed(1.f, true);
    raised.average_bed(1.f, true);
    for (size_t i = 0; i < ground.size(); ++i) {
        close_to(raised.canvas[i].bed, centered.canvas[i].bed, 2e-6);
        close_to(raised.local_tip_tooth(raised.canvas[i], BrushHead::flat),
                 centered.local_tip_tooth(centered.canvas[i], BrushHead::flat));
    }
    assert(centered.canvas[14 * scale].bed - centered.canvas[4 * scale].bed > .04f);
}

// A calibrated incline gives the same normal at all material pitches,
// including crop and canvas edges. An opaque level fill hides the incline.
static void surface_light_control(int scale) {
    int w=12*scale,h=8*scale;
    Engine e(w,h,1,0x999999,60,false,scale);
    double pitch_um=200./scale;
    e.paint_unit_um=40;
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
        Cell &cell=e.canvas[y*w+x];
        cell.ground_um=float((.25*x-.125*y)*pitch_um);
        cell.bound=2;
        cell.base=rgb(0x999999);
    }
    auto check = [&](int x,int y,int width,int height,double dx,double dy,double az,double el,double ambient) {
        std::vector<uint8_t> pixels(3*width*height);
        bp_albedo(&e,pixels.data(),x,y,width,height);
        bp_surface_light(&e,pixels.data(),x,y,width,height,pitch_um,az,el,ambient);
        double rad=std::acos(-1.)/180.;
        double dot=(std::sin(el*rad)-std::cos(el*rad)*(dx*std::cos(az*rad)+dy*std::sin(az*rad)))/
                   std::sqrt(1+dx*dx+dy*dy);
        double gain=ambient+(1-ambient)*std::max(0.,dot);
        double v=gain*std::pow((.6+.055)/1.055,2.4);
        int code=std::lround(255*(v<=.0031308 ? 12.92*v : 1.055*std::pow(v,1/2.4)-.055));
        for (auto pixel:pixels) assert(pixel==code);
    };
    for (double az : {0.,90.,180.,270.}) {
        check(0,0,w,h,.25,-.125,az,20,.15);
        check(w/2,h/2,1,1,.25,-.125,az,0,0);
    }
    for (Cell &cell : e.canvas) cell.bound=float((1024.-cell.ground_um)/e.paint_unit_um);
    check(0,0,w,h,0,0,40,20,.15);
}

// Prescribe two upwind face transfers so a tagged old coat reaches a third
// cell. A younger coat occupies a separate stratum throughout the trip.
static void traveling_age(bool deep, int wait_steps) {
    Engine e(3,1,7,0xffffff,60,false,1);
    bp_rework_depth(&e,1);
    bp_deposition_clock(&e);
    e.ridge.configure(3,1,1,.001,0);
    Tint blue=pigment(rgb(0x22499b)), red=pigment(rgb(0xc04435));
    blue.tracer=1;
    for (int x=0;x<3;++x) {
        Cell &c=e.canvas[x];
        c.contact=1;
        (deep ? c.buried : c.exposed).add(x==0 ? 4 : .5f,blue);
        e.ridge.mark(x,0);
    }
    e.finish_wait(300);
    for (Cell &c:e.canvas) {
        c.pass.add(1,red);
        e.date_deposit(c,1,300);
    }
    for (int donor=0;donor<2;++donor) {
        e.ridge.time=300+120*donor;
        e.ridge.prepare(e.canvas,60);
        for (auto &n:e.ridge.nodes) n.east=n.south=0;
        e.ridge.nodes[donor].east=.35*e.ridge.nodes[donor].wet();
        e.ridge.transport(e.canvas,1,60);
    }
    assert(e.ridge.moved>0);
    for (int x=0;x<3;++x) {
        const Cell &c=e.canvas[x];
        assert((deep ? c.buried : c.exposed).workable_until==720);
        assert(c.pass.workable_until==1020);
    }
    // The shared flow workspace and the read-only export agree at expiry,
    // even before a subsequent settle has changed the local inventories.
    e.ridge.time=720;
    e.ridge.prepare(e.canvas,60);
    float tracer[3];
    e.last_sample_time=720;
    bp_surface(&e,tracer,12,0,0,3,1);
    for (int x=0;x<3;++x) {
        assert(tracer[x]==0 && e.ridge.nodes[x].buried+e.ridge.nodes[x].lower==0);
        assert(e.ridge.nodes[x].upper>0);
    }
    for (int j=1;j<=wait_steps;++j) e.finish_wait(420.+300.*j/wait_steps);
    double red_wet=0, bound_blue=0;
    for (Cell &c:e.canvas) {
        assert((deep ? c.buried : c.exposed).amount==0);
        red_wet+=e.mobile_depth(c,720);
        bound_blue+=c.bound_tracer;
    }
    close_to(red_wet,3*std::exp(-7.),1e-6);
    close_to(bound_blue,5.,1e-6);
    e.finish_wait(1020);
    for (Cell &c:e.canvas) assert(e.mobile_depth(c,1020)==0);
    close_to(bp_canvas_amount(&e),8.,2e-6);
    close_to(bp_canvas_donor(&e),5.,2e-6);
}

static void surface_sheen() {
    constexpr float day=86400;
    Engine e(5,1,7,0xffffff,day,false,1);
    e.paint_unit_um=40;
    bp_rework_depth(&e,1);
    bp_ordered_buried_optics(&e);
    bp_pickup_undercoat(&e,2);
    bp_oil_clock(&e);
    auto lay=[&](int x,float amount) {
        Cell &c=e.canvas[x];
        ++e.stroke_number;
        e.expose(c,e.time,0,1);
        c.pass.add(amount,Tint{});
        e.date_deposit(c,amount,e.time);
    };
    auto skin=[&](int x) {
        const Cell &c=e.canvas[x];
        return OilSurface(e,c,e.time,40.*RidgeFlow::height(c));
    };
    for (int x=1;x<5;++x) lay(x,3);
    bp_wait(&e,6*day);
    lay(0,.2f);
    lay(1,.2f);
    for (int i=0;i<8;++i) lay(2,.025f);
    lay(3,.025f);
    close_to(skin(0).wet,1.);
    close_to(skin(1).wet,1.); // Same thin film over 120 micrometres of dry paint.
    close_to(skin(2).wet,1.);
    close_to(skin(3).wet,.25); // The thin edge reveals part of the dry surface.
    close_to(skin(4).wet,0.);
    bp_wait(&e,60);
    close_to(skin(1).shine,std::exp(-1.));
    close_to(skin(1).shine,skin(2).shine);
    bp_wait(&e,2.5*day-60);
    close_to(skin(1).wet,.5);
    close_to(skin(2).wet,.5);
    close_to(skin(1).shine,0.);
    bp_wait(&e,2.5*day);
    close_to(skin(1).wet,0.);
    e.canvas[1].glaze(e.time,8,0,0,0);
    close_to(skin(1).shine,1.);
    bp_wait(&e,5*day);
    close_to(skin(1).wet,0.);
}

static void finite_oil() {
    OilSpectrum oils{};
    for (auto &s : oils.scattering) s.fill(2.);
    for (int i=0;i<OilSpectrum::bands;++i) oils.absorption[0][i]=.3*i;
    for (float ground : {0.f,.42f,1.f}) {
        OilSpectrum::Film whole;
        whole.fill(ground);
        auto split=whole;
        const Recipe red{1,0,0,0};
        oils.coat(whole,red,0.);
        assert(whole==split);
        oils.coat(whole,red,.65);
        // Same pigment column in four times the volume of liquid.
        auto diluted = split;
        const Recipe wash{.25f,0,0,0,.75f};
        oils.coat(diluted,wash,4*.65);
        assert(diluted == whole);
        oils.coat(diluted,{0,0,0,0,1},.9);
        assert(diluted == whole);
        for (int i=0;i<20;++i) oils.coat(split,red,.65/20.);
        for (int i=0;i<OilSpectrum::bands;++i) close_to(whole[i],split[i]);
        // No absorption in band zero. In an opaque coat the ground disappears.
        close_to(whole[0],1.-(1.-ground)/(1.+1.3*(1.-ground)));
        oils.coat(whole,red,1.e8);
        for (int i=0;i<OilSpectrum::bands;++i) {
            const double ratio=.3*i/2.;
            close_to(whole[i],1./(1.+ratio+std::sqrt(ratio*(2.+ratio))));
        }
    }
}

static void oil_panel(Engine &e,float reach) {
    e.paint_unit_um=40;
    e.palette=std::make_unique<OilSpectrum>();
    for (auto &s : e.palette->scattering) s.fill(1.);
    bp_rework_depth(&e,reach);
    bp_ordered_buried_optics(&e);
    bp_pickup_undercoat(&e,2);
    bp_oil_clock(&e);
}

static void shared_footprint() {
    // Turn the brush and two equal wet colors together. Reading either
    // side first must give the same pickup, even on a saturated hair.
    for (bool full : {false,true}) for (int sign : {-1,1}) {
        Engine e(32,32,7,0xffffff,86400,false,4);
        oil_panel(e,.75f);
        bp_integrate_footprint(&e,1);
        bp_sliding_film(&e,40);
        bp_split_wet_film(&e,1);
        bp_coated_contact(&e,1);
        for (int i=0;i<32*32;++i) {
            Cell &c=e.canvas[i];
            c.tooth=.5f;
            bool blue=(i%32<16)==(sign>0);
            c.pass.add(1.5f,blue ? Tint({0,0,1,0},1) : Tint({1,0,0,0}));
        }
        ++e.stroke_number;
        Hair a{};
        a.radius=.55f;
        a.grip=1.5f;
        a.skin_share=.8f;
        a.tip_capacity=a.belly_capacity=10;
        a.skin_capacity=20;
        if (full) a.skin.add(20,Tint{});
        Brush b{16};
        b.feed.wet_length_widths=1;
        e.touch(a,4,4,.25,.25,.8,.25,b,0,0,0,.8,0,sign,sign,0);
        assert(e.transferred_in>.05);
        close_to(e.picked_tracer,.5*e.transferred_in);
        if (full) close_to(e.transferred_in,e.transferred_out);
        close_to(bp_canvas_amount(&e)+e.transferred_in-e.transferred_out,96.);
        close_to(bp_canvas_donor(&e)+e.picked_tracer,48.);
    }
    // The last drop stretches across the lifting tip. A dry tip
    // can also draw the film out of an unmetered belly.
    for (bool fed : {false,true}) {
        Engine e(24,24,7,0xffffff,86400,false,2);
        oil_panel(e,.75f);
        bp_integrate_footprint(&e,1);
        bp_sliding_film(&e,40);
        bp_split_wet_film(&e,1);
        bp_coated_contact(&e,1);
        bp_inventory_tip_shape(&e,1);
        for (auto &c : e.canvas) c.tooth=.5f;
        Hair a{};
        a.radius=a.flex=.7f;
        a.grip=1.5f;
        a.skin_share=.8f;
        a.mechanical_contact=true;
        a.tip_capacity=10;
        a.skin_capacity=20;
        a.belly_capacity=30;
        (fed ? a.tip : a.belly).add(.001f,Tint{});
        Brush b{16};
        if (fed) b.feed.wet_length_widths=1;
        e.touch(a,6,6,.75,.75,.8,1,b,0,0,.8,.8,0,1,1,0);
        close_to(bp_canvas_amount(&e),.001,1e-9);
        close_to(a.tip.amount+a.belly.amount,0.,1e-9);
        for (int i=0;i<24*12;++i)
            close_to(RidgeFlow::height(e.canvas[i]),RidgeFlow::height(e.canvas[24*24-1-i]),1e-10);
    }
}

// Two fluid colors fit in the cell. They still shield and age each other
// when the first wait carries the faster undercoat past its dry day.
static void fresh_coats() {
    constexpr float day=86400;
    for (int coats : {1,2,3}) {
        Engine e(1,1,7,0xffffff,day,false,1);
        oil_panel(e,100);
        Cell &c=e.canvas[0];
        for (int j=0;j<coats;++j) {
            ++e.stroke_number;
            e.expose(c,e.time,0,1);
            const float amount=j==0 ? 25.f : .75f;
            c.pass.add(amount,j==0 ? Tint({0,0,0,1},1) : Tint{});
            e.date_deposit(c,amount,e.time);
            bp_wait(&e,1.);
            e.settle_workable(c,e.time);
            assert(bool(e.curing[0])==(j>=2));
        }
        // Reading mobility before touching the surface must use the
        // same depth clock as the first touch itself.
        const float now=e.time+4*day;
        const double observed=e.oil_available(c,now);
        e.settle_workable(c,now);
        assert(e.curing[0] || coats==1);
        close_to(observed,e.oil_available(c,now));
        close_to(RidgeFlow::height(c),25.+.75*(coats-1));
        close_to(bp_canvas_donor(&e),25.);
    }
}

// A complete lift can leave set pigment, but no mobile film. Compare
// the recorded section against the tagged paint still on the panel.
static void lift_setting_stack() {
    constexpr float day=86400;
    for (int n : {3,9,15}) {
        Engine e(1,1,7,0xffffff,day,false,1);
        oil_panel(e,10);
        assert(bp_record_layers(&e,0,0,1,1));
        Cell &c=e.canvas[0];
        for (int j=0;j<n;++j) {
            ++e.stroke_number;
            e.expose(c,e.time,0,1);
            c.pass.add(.5f,j%2 ? Tint({0,0,0,1},1) : Tint({1,0,0,0}));
            e.date_deposit(c,.5f,e.time);
            if (n==15) bp_wait(&e,3600);
        }
        bp_wait(&e,200);
        auto lift=e.tool_take(0,0,10,e.time);
        assert(e.tool_available(0,0,e.time)==0);
        assert(!e.curing[0]);
        close_to(bp_canvas_amount(&e)+lift.amount,n*.5);
        close_to(bp_canvas_donor(&e)+lift.tag,(n/2)*.5);
        uint64_t offset[2]; double amount[128],donor[128]; uint8_t kind[128];
        int count=bp_read_layers(&e,0,0,1,1,offset,amount,donor,kind,128);
        assert(count>0);
        close_to(std::accumulate(donor,donor+count,0.),bp_canvas_donor(&e));
    }
}

// Same-age films. A slow top stays workable. An earth skin screens the slower red.
static void oil_drying(int steps) {
    constexpr float day=86400;
    Engine e(8,1,7,0xffffff,day,false,1);
    oil_panel(e,2);
    const Tint earth({0,0,0,1},1), white, red({1,0,0,0});
    auto lay=[&](int x,Tint ink,float amount=1) {
        Cell &c=e.canvas[x];
        ++e.stroke_number;
        e.expose(c,0,0,1);
        c.pass.add(amount,ink);
        e.date_deposit(c,amount,0);
    };
    lay(0,earth);
    lay(1,earth,25);
    lay(2,earth); lay(2,white);
    lay(3,red); lay(3,earth);
    lay(4,red,.25f); lay(4,earth,.25f);
    for (int j=0;j<4;++j) lay(4,white,.25f);
    lay(5,red);
    const double stock=bp_canvas_amount(&e),tag=bp_canvas_donor(&e);
    for (int n=0;n<steps;++n) bp_wait(&e,day/steps);
    close_to(e.tool_available(0,0,day),.5);
    // Neither a squeezed parcel nor a tool load becomes fresh paint again.
    RidgeFlow::Mixture old,recent;
    e.take_displacement(0,0,.125,day,old,recent);
    e.receive_displacement(6,0,old,1.,false,day,0,1);
    // Lifting 5 µm from a half-set film also uncovers 5 µm of set
    // pigment. A 15 µm reach now touches 10 µm of undisturbed film.
    close_to(e.tool_available(0,0,day,.25),.0625);
    auto ink=e.tool_take(0,0,.375,day);
    close_to(ink.amount,.125);
    e.tool_release(ink,false,7,0,.125,day);
    for (int x : {6,7}) close_to(e.tool_available(x,0,day),.125);
    // Read-only projections must agree with the later settlement.
    float projected[8],wet[8],donor[8];
    e.last_sample_time=2*day;
    bp_surface(&e,projected,1,0,0,8,1);
    for (int n=0;n<steps;++n) bp_wait(&e,day/steps);
    bp_surface(&e,wet,1,0,0,8,1);
    bp_surface(&e,donor,12,0,0,8,1);
    for (int x=0;x<8;++x) {
        close_to(projected[x],wet[x],1.e-5);
        assert(e.has_mobile(e.canvas[x],2*day)==(wet[x]>0));
    }
    for (int x : {0,3,6,7}) assert(wet[x]==0 && e.tool_available(x,0,2*day)==0);
    assert(wet[1]>0 && wet[1]<25 && wet[5]>wet[2]);
    close_to(wet[2],.648);
    close_to(wet[4],wet[2]); // Thin white passes across the buried stack, no red below the earth.
    assert(!donor[2] && !donor[4]);
    bp_wait(&e,3*day);
    assert(e.tool_available(2,0,5*day)==0 && e.tool_available(5,0,5*day)>0);
    bp_wait(&e,2*day);
    for (int x=0;x<8;++x) assert(!e.tool_available(x,0,7*day));
    close_to(bp_canvas_amount(&e),stock);
    close_to(bp_canvas_donor(&e),tag);
}

// A 30 µm reach into 60 µm of half-set umber cannot touch the slow
// red underneath. With only 10 µm of umber, the same reach sees both.
static void setting_surface(int coats,int waits) {
    constexpr float day=86400;
    Engine e(2,1,7,0xffffff,day,false,1);
    oil_panel(e,.75f);
    for (int x : {0,1}) {
        Cell &c=e.canvas[x];
        for (int j=0;j<=coats;++j) {
            ++e.stroke_number;
            e.expose(c,0,0,1);
            float depth=j ? (x ? .25f : 1.5f)/coats : 1.f;
            c.pass.add(depth,j ? Tint({0,0,0,1}) : Tint({1,0,0,0},1));
            e.date_deposit(c,depth,0);
        }
    }
    for (int j=0;j<waits;++j) bp_wait(&e,day/waits);
    const double mass=bp_canvas_amount(&e);
    for (int x : {0,1}) {
        auto &cell=e.canvas[x];
        ++e.stroke_number;
        e.expose(cell,day,0,1);
        auto [top,deep]=e.reachable(cell,1);
        close_to(top+deep,.375);
        auto sample=e.brush_pickup(cell,deep,top+deep,0);
        auto cut=e.tool_take(x,0,.75,day);
        close_to(cut.amount,.375);
        close_to(cut.tag,x ? .25 : 0.);
        close_to(cut.tag,sample.tracer*cut.amount);
    }
    close_to(bp_canvas_amount(&e)+.75,mass);
    close_to(bp_canvas_donor(&e)+.25,2.);
    // A surface observation should agree with the next 4 µm lift.
    // Here the previous pass has left 15 µm of set pigment at the top.
    close_to(OilSurface(e,e.canvas[0],day,85).wet,0);

    // The 60 µm umber layer still has 30 µm of set paint. Repeated
    // 30 µm lifts can remove oil, but cannot reach the red beneath it.
    double lifted=.375;
    for (int pass=0;pass<8;++pass) {
        auto cut=e.tool_take(0,0,.75,day);
        close_to(cut.tag,0.);
        close_to(cut.amount,std::ldexp(.375,-1-pass));
        lifted+=cut.amount;
    }
    close_to(bp_canvas_amount(&e)+lifted+.375,mass);
    close_to(bp_canvas_donor(&e)+.25,2.);

    // At x=1 the lift took all 5 µm of mobile umber, leaving 5 µm of
    // setting pigment over the slow red. That skin still dries overnight.
    close_to(e.oil_available(e.canvas[1],day,true),.25);
    close_to(e.oil_available(e.canvas[1],2*day,true),0);
    for (int j=0;j<waits;++j) bp_wait(&e,day/waits);
    close_to(e.tool_take(1,0,2,2*day).amount,0);
    close_to(bp_canvas_amount(&e)+lifted+.375,mass);
    close_to(bp_canvas_donor(&e)+.25,2.);
}

// Transfer the wet half of a one-day-old earth stroke onto fresh red.
// Only that half travels. The other half cannot shield the red.
static void transferred_skin(double um) {
    constexpr float day=86400;
    Engine e(2,1,7,0xffffff,day,false,1);
    oil_panel(e,1);
    e.canvas[0].pass.add(2*um/40,Tint({0,0,0,1}));
    bp_wait(&e,day);
    auto stamp=e.tool_take(0,0,1.,day);
    close_to(stamp.amount,um/40);
    auto &c=e.canvas[1];
    c.pass.add(.5f,Tint({1,0,0,0},1));
    e.date_deposit(c,.5f,day);
    ++e.stroke_number;
    e.tool_release(stamp,false,1,0,1.,day);
    const double height=RidgeFlow::height(c);
    close_to(e.tool_available(1,0,day,height),height);
    OilSurface skin(e,c,day,40*height);
    const auto cut=e.tool_take(1,0,.1,day);
    close_to(cut.amount,.1);
    close_to(cut.tag,std::max(0.,4.-um)/40);
    close_to(skin.wet,10*cut.amount);
    close_to(skin.shine,10*cut.tag); // Only the fresh red still shines.
    close_to(40*(bp_canvas_amount(&e)+cut.amount),20+2*um,1.e-5);
}

// Push 20 µm of white across a partly scraped bed of umber. A ridge
// pushed ahead of the brush must sit as high as a stroke from its tip.
static void displaced_color() {
    constexpr float day=86400;
    for (bool touched : {false,true}) {
        Engine e(2,1,7,0xffffff,day,false,1);
        oil_panel(e,1);
        e.palette->absorption[3].fill(8.);
        assert(bp_finite_oil(&e));
        for (auto &c : e.canvas) c.pass.add(1,Tint({0,0,0,1}));
        bp_wait(&e,day);
        ++e.stroke_number;
        RidgeFlow::Mixture white;
        white.add_color(Tint({},1),.5);
        white.wet=white.amount;
        for (int x : {0,1}) {
            close_to(e.tool_take(x,0,.75,day).amount,.375);
            if (touched) e.expose(e.canvas[x],day,0,1);
            e.receive_displacement(x,0,white,1.,x==1,day,0,1);
        }
        const auto fresh=e.surface_color(e.canvas[1],1);
        for (int x : {0,1}) {
            close_to(e.tool_available(x,0,day,.5),.5);
            close_to(e.surface_color(e.canvas[x],x).r,fresh.r);
        }
        bp_wait(&e,6*day);
        for (int x : {0,1}) close_to(e.surface_color(e.canvas[x],x).r,fresh.r);
        close_to(bp_canvas_amount(&e),2.25);
        close_to(bp_canvas_donor(&e),1);
    }
}

// A long contact can change color after part of its own paint has set.
// Recording a cross section in one column must not change the result.
static void setting_during_contact() {
    Engine e(2,1,7,0xffffff,86400,false,1);
    oil_panel(e,1);
    e.palette->absorption[3].fill(8.);
    assert(bp_finite_oil(&e));
    assert(bp_record_layers(&e,1,0,1,1));
    ++e.stroke_number;
    Tint earth({0,0,0,1},1);
    earth.exposure=.9;
    RidgeFlow::Mixture umber, white;
    umber.add_color(earth,1.);
    white.add_color(Tint{},.5);
    umber.wet=umber.amount;
    white.wet=white.amount;
    for (int x : {0,1}) {
        auto &c=e.canvas[x];
        e.receive_displacement(x,0,umber,1.,true,0,0,1);
        e.receive_displacement(x,0,white,1.,true,3600,0,1);
        // Only the earth carries the tag. Its pigment and tracer inventories
        // must still agree in both the mobile and the immobilized paint.
        assert(e.curing[x]);
        const auto &set=e.curing[x]->strata[2];
        assert(set.amount>0);
        close_to(set.amount*set.recipe(c.pass.color.parts)[3],c.bound_tracer);
        close_to(c.pass.color.parts[3],c.pass.color.tracer);
    }
    close_to(e.surface_color(e.canvas[0],0).r,e.surface_color(e.canvas[1],1).r);
}

static void overpaint_clock(int steps) {
    constexpr double day=86400;
    const Tint earth({0,0,0,1}), red({1,0,0,0}), white({},1);
    for (double seconds : {-1.,1.}) {
        Engine e(1,1,7,0xffffff,day,false,1);
        oil_panel(e,1);
        auto &c=e.canvas[0];
        // Put 30 µm of white on 1 mm of umber just before or after
        // the umber sets. It should make less than a second's difference.
        c.pass.add(25,earth);
        bp_wait(&e,3.2*day+seconds);
        ++e.stroke_number;
        e.expose(c,e.time,0,1);
        c.pass.add(.75,white);
        e.date_deposit(c,.75,e.time);
        for (int i=0;i<steps;++i) bp_wait(&e,2.5*day/steps);
        close_to(40*e.oil_available(c,e.time,true),15.,.001);
        for (int i=0;i<steps;++i) bp_wait(&e,2.5*day/steps);
        close_to(40*e.tool_available(0,0,e.time),0.,.001);
    }
    // 1 mm red, 1 µm umber, 20 µm white. The umber sets after two
    // thin-film days. It covers half a grain, so the red stays connected
    // until the white is half set. One day later 21.6% of white can move.
    Engine e(1,1,7,0xffffff,day,false,1);
    oil_panel(e,1);
    auto &c=e.canvas[0];
    for (auto [ink,um] : {std::pair{red,1000.}, {earth,1.}, {white,20.}}) {
        ++e.stroke_number;
        e.expose(c,0,0,1);
        c.pass.add(um/40,ink);
    }
    const double wait=day*(2*(1+921./1500.)+.5*(1+920./1500.)+1);
    close_to(40*e.oil_available(c,wait),4.32,.001);
    for (int i=0;i<steps;++i) bp_wait(&e,wait/steps);
    close_to(40*e.tool_available(0,0,e.time),4.32,.001);
}

static void thin_skin(int coats) {
    constexpr float day=86400;
    for (double um : {0.,1.e-8,1.,2.}) {
        Engine e(1,1,7,0xffffff,day,false,1);
        oil_panel(e,2);
        Cell &c=e.canvas[0];
        for (int j=0;j<=coats;++j) {
            ++e.stroke_number;
            e.expose(c,0,0,1);
            float depth=j ? float(um/40/coats) : 1.f;
            c.pass.add(depth,j ? Tint({0,0,0,1}) : Tint({1,0,0,0},1));
            e.date_deposit(c,depth,0);
        }
        assert(e.has_mobile(c,2*day)==(e.mobile_depth(c,2*day)>0));
        bp_wait(&e,2*day);
        // A vanishing trace leaves the red workable. One micrometre
        // screens half the column, even when split across eleven coats.
        const double wet=e.tool_available(0,0,e.time);
        if (um<1.) close_to(wet,OilClock::workable(2./7.));
        else close_to(wet,1.-um/2.);
        const double surface=OilSurface(e,c,e.time,40+um).wet;
        auto cut=e.tool_take(0,0,.1,e.time);
        close_to(cut.tag,.1*surface);
        close_to(bp_canvas_donor(&e)+cut.tag,1.);
    }
}

static void blade_push() {
    // Full blade on a level 60 µm bed. With no pickup or release, the
    // change of first moment measures direction and distance independently.
    for (double angle : {29.,30.,31.,125.,216.,301.}) {
        Engine e(32,32,7,0xffffff,86400,false,1);
        oil_panel(e,.75f);
        for (Cell &c:e.canvas) c.pass.add(1.5f,Tint({1,0,0,0},1));
        WetTool blade{0,14.,4.,1.,0,{},2,14.};
        blade.retained.amount=blade.retained.wet=1.;
        const double dx=std::cos(angle*pi/180.), dy=std::sin(angle*pi/180.);
        Pose end{10,16,16,.95,angle+90,0};
        Pose start{0,16-.5*dx,16-.5*dy,.95,angle+90,0};
        e.knife_contact(blade,{start,end,0.,10.,.5,false});
        double x=0,y=0,mass=0;
        for (int i=0;i<32*32;++i) {
            double delta=RidgeFlow::height(e.canvas[i])-1.5;
            x+=(i%32)*delta;
            y+=(i/32)*delta;
            mass+=delta;
        }
        assert(e.squeezed_volume>0 && e.picked_tracer==0 && e.transferred_out==0);
        close_to(x,e.squeezed_volume*dx);
        close_to(y,e.squeezed_volume*dy);
        close_to(mass,0.);
        close_to(bp_canvas_donor(&e),32*32*1.5);
    }
}

static void blade_film() {
    // Leave the edge on half-set umber for 480 ms. It cuts to 5 + .45*22
    // µm above the 30 µm support. Only half of that cut can still move.
    for (int steps : {1, 8, 128}) {
        Engine e(1,1,7,0xffffff,86400,false,1);
        oil_panel(e,.75f);
        e.canvas[0].pass.add(1.5f,Tint({0,0,0,1},1));
        bp_wait(&e,86400);
        WetTool blade{0,8.,4.,2.,0,{},2,14.};
        Pose p{0,.5,.5,1.,0,0};
        for (int i=0; i<steps; ++i)
            e.knife_contact(blade,{p,p,e.time,480./steps,0.,false});
        const double available = .5 * (30. - 5. - .45*22.);
        close_to(blade.donor()*40, available * -std::expm1(-.14*480./48.), .0001);
    }

    // A full edge crossing a level film moves oil from start to finish.
    // Away from the ends, each point sees the same sweep. Sampling the
    // motion must not cut grooves in the paint.
    for (double angle : {0., 27., 45.}) {
        Engine e(100,100,7,0xffffff,86400,false,4);
        oil_panel(e,.75f);
        for (Cell &c : e.canvas) c.pass.add(1.5f,Tint({1,0,0,0},1));
        WetTool blade{0,8.,1.,1.,0,{},2,14.};
        blade.retained.amount=blade.retained.wet=1.;
        const double dx=std::cos(angle*pi/180.), dy=std::sin(angle*pi/180.);
        Pose stroke[]={{0,12.5-8.3*dx,12.5-8.3*dy,.94,angle+90,0},
                       {213,12.5+8.3*dx,12.5+8.3*dy,.94,angle+90,0}};
        e.wet_tool_stroke(blade,stroke,2,nullptr,0);
        assert(e.squeezed_volume>0 && e.picked_tracer==0 && e.transferred_out==0);
        for (int y=44; y<56; ++y) for (int x=44; x<56; ++x)
            close_to(e.free_surface_um(e.canvas[y*100+x]),60.,.01);
        close_to(bp_canvas_donor(&e),100*100*1.5/16);
    }
}

static void tool_footprint() {
    // A dab straddles two equal bands. Rotate the panel and tool together:
    // limited room must not give the first row its choice of pigment.
    auto touch=[](int kind, bool flip, double load) {
        Engine e(24,24,7,0xffffff,86400,false,1);
        oil_panel(e,.75f);
        for (int i=0; i<24*24; ++i)
            e.canvas[i].pass.add(1.5f,Tint({1,0,0,0},(i<24*12)!=flip ? 1 : 0));
        WetTool tool{kind,18.,8.,1.,1357};
        tool.retained.add_color(Tint({0,0,1,0}),load);
        tool.retained.wet=load;
        Pose pose{0.,12.,12.,1.,flip ? 180. : 0.,0.};
        e.wet_tool_stroke(tool,&pose,1,nullptr,0);
        close_to(e.deposited_tracer,0.);
        close_to(bp_canvas_amount(&e)+tool.load(),24*24*1.5+load,.0001);
        close_to(bp_canvas_donor(&e)+tool.donor(),24*12*1.5,.0001);
        return std::array<double,3>{tool.donor(),e.transferred_in,e.transferred_out};
    };
    for (int kind : {0,1,2}) {
        const auto plain=touch(kind,false,0.);
        close_to(plain[1],1.);
        close_to(plain[0],touch(kind,true,0.)[0]);
        close_to(plain[1],touch(kind,false,1.e-7)[1],.00001);
        close_to(touch(kind,false,1.)[2],touch(kind,false,1.-1.e-7)[2],.00001);
    }
    // The clean edge of a tilted blade must leave its load on the other edge.
    Engine e(72,24,7,0xffffff,86400,false,1);
    oil_panel(e,.75f);
    for (int y=0; y<24; ++y) for (int x=0; x<24; ++x)
        e.canvas[y*72+x].pass.add(1.5f,Tint({1,0,0,0},1));
    WetTool blade{0,18.,10.,8.,0};
    for (int i=0; i<3; ++i) {
        Pose dab{0.,12.+24.*i,12.,1.,0.,i==1 ? -1. : 1.};
        e.wet_tool_stroke(blade,&dab,1,nullptr,0);
        if (i==0) assert(blade.donor()>0.);
        if (i==1) close_to(e.deposited_tracer,0.);
        if (i==2) assert(e.deposited_tracer>0.);
    }
}

static void displaced_age() {
    Engine e(3,1,7,0xffffff,60,false,1);
    bp_rework_depth(&e,1);
    bp_deposition_clock(&e);
    Tint blue=pigment(rgb(0x22499b)), red=pigment(rgb(0xc04435));
    blue.tracer=1;
    e.canvas[0].exposed.add(2,blue);
    e.finish_wait(300);
    // Place a younger red stratum at one destination and leave the other bare.
    Cell &mixed=e.canvas[2];
    mixed.exposed.add(1,red);
    mixed.exposed_at=300;
    RidgeFlow::Mixture older,fresh;
    e.take_displacement(0,0,1,360,older,fresh);
    assert(older.workable_until==720 && older.tag>0 && fresh.amount==0);
    for (int x : {1,2}) e.receive_displacement(x,0,older,.5,false,360,0,1);
    assert(e.canvas[1].exposed.workable_until==720 && mixed.exposed.workable_until==1020);
    e.finish_wait(720);
    assert(e.canvas[1].exposed.amount==0 && mixed.exposed.amount>0);
    e.finish_wait(1020);
    assert(mixed.exposed.amount==0);
    close_to(bp_canvas_amount(&e),3.,2e-6);
    close_to(bp_canvas_donor(&e),2.,2e-6);
}

// Each store alone supplies a peeling sheet. Check the public observer's
// ordering independently of the passive trace's combined sheet quantity.
static void peeling_sources() {
    for (int supply=0;supply<3;++supply) {
        Engine e(48,32,3,0xffffff,60,false,2);
        Hair a{};
        a.radius=.6f;
        a.skin_share=.8f;
        a.tip_capacity=a.skin_capacity=a.belly_capacity=8;
        Paint *stores[]={&a.skin,&a.tip,&a.belly};
        Tint blue=pigment(rgb(0x22499b));
        blue.tracer=1;
        stores[supply]->add(4,blue);
        e.current_pose_ms=42;
        a.center_clearance_um=5;
        e.touch(a,12,8,1,1,.7,1,Brush{15},0,0,.8,.5,1,0,0,1);
        double amounts[3];
        bp_peeling_supply(&e,amounts);
        assert(amounts[supply]>0);
        double timing[12];
        bp_release_timing(&e,timing);
        close_to(timing[0],amounts[supply],2e-8);
        close_to(timing[1]/timing[0],42,1e-8);
        close_to(timing[2],42,1e-8);
        close_to(timing[3]/timing[0],5,1e-8);
        close_to(timing[4],timing[0],1e-8);
        for (int i=5;i<12;++i) assert(timing[i]==0);
        for (int i=0;i<3;++i) if (i!=supply) assert(amounts[i]==0);
        close_to(amounts[supply],e.lift_film);
        double held=0;
        for (Paint *paint : stores) held+=paint->amount*paint->color.tracer;
        close_to(bp_canvas_donor(&e)+held,4,2e-6);
    }
}

static void bundle_pair_control() {
    for (int touching : {-1,0,1}) {
        Engine e(24,24,1,0xffffff,60,false,1);
        e.resolved_bundles=true;
        e.add_brush(6,1);
        Brush &b=e.brushes[0];
        b.hairs.resize(2);
        int rich=touching==1 ? 1 : 0;
        for (int j=0;j<2;++j) {
            Hair &a=b.hairs[j];
            a.skin_capacity=2;
            a.skin.amount=j==rich ? 2 : 1;
            a.skin.color.tracer=j==rich ? 1 : 0;
            a.x=a.y=12;
            a.u=j==0 ? -.01f : .01f;
            a.bridged_left=j!=0;
            a.bridge_threshold=0;
            a.down=j==touching;
            a.mechanical_contact=j==0 && a.down;
            a.immersed_only=j==1 && a.down;
        }
        e.wet_bundles(b,{10,12,12,.5,0,0},1,0,1,1,0,0,-1,.01);
        double volume=0,tag=0;
        for (auto &a : b.hairs) for (auto *p : {&a.skin,&a.pocket}) {
            volume+=p->amount;
            tag+=p->amount*p->color.tracer;
        }
        close_to(volume,3,1e-6);
        close_to(tag,2,1e-6);
        assert(b.hairs[1-rich].pocket.amount==0);
        assert((b.hairs[rich].pocket.amount>0)==(touching>=0));
        assert((b.hairs[1-rich].skin.color.tracer>0)==(touching>=0));
    }
}

static void idle_coat_observation() {
    Engine e(24,24,1,0xffffff,60,false,1);
    bp_bundle_contact(&e,.25);
    e.add_brush(6,1);
    e.add_brush(6,2);
    Hair &a=e.brushes[0].hairs[0];
    a.skin_capacity=2;
    a.skin.amount=2;
    a.skin.color.tracer=1;
    a.sheltered=true;
    // The second brush is halfway through a stroke and the idle brush has
    // not yet been advanced. A read at this clock must match finalization.
    e.brushes[1].feed_time=.25;
    int count=bp_hair_states(&e,0,nullptr,0);
    std::vector<float> pending(14*count), committed(14*count);
    bp_hair_states(&e,0,pending.data(),count);
    assert(pending[12]>0 && a.pocket.amount==0);
    e.finish_time(.25,&e.brushes[1]);
    bp_hair_states(&e,0,committed.data(),count);
    assert(pending==committed);
}

static void suspended_coat_control() {
    for (int steps : {1,8,64}) {
        Engine e(24,24,1,0xffffff,60,false,1);
        e.resolved_bundles=true;
        e.coat_rest_seconds=.25;
        e.add_brush(6,1);
        Hair &a=e.brushes[0].hairs[0];
        a.skin_capacity=2;
        a.skin_share=1.f/3.f;
        a.sheltered=true;
        a.skin.amount=2;
        a.skin.color.tracer=1;
        a.pocket.amount=.5;
        a.pocket.color.tracer=0;
        for (int k=1;k<=steps;++k) e.finish_wait(.25*k/steps);
        double target=1.25;
        close_to(a.pocket.amount,target+(.5-target)*std::exp(-1.),2e-6);
        close_to(a.skin.amount+a.pocket.amount,2.5,2e-6);
        close_to(a.skin.amount*a.skin.color.tracer+a.pocket.amount*a.pocket.color.tracer,2,3e-6);
        a.sheltered=false;
        e.finish_wait(20);
        close_to(a.skin.amount,2,2e-6);
        close_to(a.pocket.amount,.5,2e-6);
        a.sheltered=true;
        e.wipe(0,1);
        assert(!a.sheltered && !a.bridged_left);
    }
}

// A deliberately thin receiving film can collect blue at the first open
// site. Increasing its mobile depth reopens transport beyond that site.
static void receiving_film() {
    auto press=[](float film,double threshold_um,bool oil=false) {
        Engine e(20,1,13,0xffffff,60,false,1);
        e.paint_unit_um=40;
        bp_rework_depth(&e,1);
        if (oil) oil_panel(e,1);
        bp_pressure_rim(&e,1);
        bp_min_conducting_film(&e,threshold_um);
        ++e.stroke_number;
        for (auto &c:e.canvas) c.exposed.add(film,{{1,0,0},0});
        if (oil) e.canvas[4].exposed={};
        e.canvas[4].exposed.add(1,{{0,0,1},1});
        double mass=bp_canvas_amount(&e),blue=bp_canvas_donor(&e);
        e.squeeze({{4.5,.5,1.25,.5}},0,0,8);
        close_to(bp_canvas_amount(&e),mass,1e-6);
        close_to(bp_canvas_donor(&e),blue,1e-6);
        auto donor=[&](int x) {
            const Cell &c=e.canvas[x];
            return c.exposed.color.tracer*RidgeFlow::lower(c);
        };
        assert(donor(6)>0);
        return donor(7);
    };
    double thin=press(.001f,0);
    assert(thin>0);
    close_to(press(.001f,.02),thin);
    assert(press(.001f,.1)==0);
    close_to(press(.1f,.1),press(.1f,0));
    assert(press(.1f,.1)>0);

    // On an oil panel a vanishing trace should carry as little pressure
    // as bare paper. A deeper receiving film moves more of the same blue.
    const double trace=press(.000025f,0,true);  // 0.001 µm
    const double half=press(.025f,0,true);      // 1 µm
    const double full=press(.05f,0,true);       // 2 µm
    close_to(trace,press(0,0,true),1e-8);
    assert(0<half && half<full);
    assert(press(.025f,1.5,true)==0);
}

// Each increasing sample presses farther through the same partly set coat.
// Only lifting and pressing again meets the residue as a new obstruction.
static void press_setting_paint() {
    for (int steps : {1,2,8,64}) for (int mode : {0,1}) {
        constexpr int n=9, center=n*n/2;
        constexpr float day=86400;
        Engine e(n,n,7,0xffffff,day,false,1);
        oil_panel(e,1);
        if (mode) bp_pressure_rim(&e,1);
        auto &c=e.canvas[center];
        c.pass.add(2,{{0,0,0,1},1});
        bp_wait(&e,day);
        close_to(e.mobile_depth(c,day),1.);
        auto press=[&]() {
            for (int i=1;i<=steps;++i)
                e.squeeze({{4.5,4.5,2.,.25*i/steps}},day,0,8);
        };
        press();
        const double reach=e.previous_patch.at(4,4);
        close_to(2.-RidgeFlow::height(c),reach*.5);
        e.squeeze({{4.5,4.5,2.,.25}},day,0,8);
        close_to(2.-RidgeFlow::height(c),reach*.5);
        e.squeeze({},day,0,8);
        press();
        close_to(2.-RidgeFlow::height(c),reach*.75);
        close_to(bp_canvas_amount(&e),2.);
        close_to(bp_canvas_donor(&e),2.);
    }
}

// A thin film resists the last part of a press. Check the fluid limit,
// then check a partly set layer and an undercoat just reaching its dry day.
static void thin_oil_press() {
    constexpr float day=86400;
    auto press=[](float age,float lower_age,int steps) {
        Engine e(9,9,7,0xffffff,day,false,1);
        oil_panel(e,1);
        bp_pressure_rim(&e,1);
        Cell &c=e.canvas[40];
        if (lower_age>0) {
            c.pass.add(1,{{0,0,0,1},1});
            bp_wait(&e,lower_age);
        }
        ++e.stroke_number;
        e.expose(c,e.time,0,8);
        c.pass.add(.05f,Tint{}); // 2 µm white
        e.date_deposit(c,c.pass.amount,e.time);
        if (age>0) bp_wait(&e,age);
        const double before=RidgeFlow::height(c);
        for (int j=1;j<=steps;++j)
            e.squeeze({{4.5,4.5,2.,.25*j/steps}},e.time,0,8);
        close_to(bp_canvas_amount(&e),before);
        return 40.*(before-RidgeFlow::height(c));
    };
    // The parabolic disk presses 23/24 of its peak in the central cell.
    const double push=10.*23./24.;
    for (int n : {1,32}) {
        close_to(press(0,0,n),2.-2./std::sqrt(1.+push));
        close_to(press(2.5*day,0,n),press(2.5*day,0,1));
        close_to(press(100,2*day-101,n),press(100,2*day-99,n));
    }
}

static void pressure_over_set_paint() {
    auto press=[](bool limit,bool set,bool coat,bool duplicate,int steps) {
        constexpr int n=32, edge=n/2;
        Engine e(n,n,13,0xffffff,60,false,1);
        e.paint_unit_um=40;
        bp_rework_depth(&e,2);
        bp_pressure_rim(&e,2);
        bp_pressure_set_underpaint(&e,limit);
        ++e.stroke_number;
        for (int y=0;y<n;++y) for (int x=0;x<n;++x) {
            Cell &c=e.canvas[size_t(y)*n+x];
            if (x<edge) c.exposed.add(.1f,{{0,0,1},1});
            else {
                if (set) c.bound=.5f;
                else c.ground_um=20;
                if (coat) c.exposed.add(1.5f,{{1,0,0},0});
            }
        }
        double started=bp_canvas_amount(&e), blue=bp_canvas_donor(&e);
        std::vector<SqueezePatch::Tip> tips(duplicate ? 2 : 1,{edge-1.,edge,4.,0.});
        for (int i=1;i<=steps;++i) {
            for (auto &tip:tips) tip.depth=.25*i/steps;
            e.squeeze(tips,0,0,8);
        }
        double expelled=e.squeezed_volume;
        e.squeeze(tips,0,0,8);
        close_to(e.squeezed_volume,expelled);
        close_to(bp_canvas_amount(&e),started);
        close_to(bp_canvas_donor(&e),blue);
        double blue_beyond=0;
        for (int y=0;y<n;++y) for (int x=edge;x<n;++x) {
            const Cell &c=e.canvas[size_t(y)*n+x];
            blue_beyond+=RidgeFlow::lower(c)*c.exposed.color.tracer;
        }
        return blue_beyond;
    };
    for (int steps : {1,16}) {
        double stock=press(false,true,false,false,steps);
        assert(stock>0);
        double screened=press(true,true,false,false,steps);
        assert(screened<.6*stock);
        close_to(press(true,true,false,true,steps),screened);
        close_to(press(true,true,true,false,steps),press(false,true,true,false,steps));
        close_to(press(true,false,false,false,steps),press(false,false,false,false,steps));
    }
}

// Two lifting tips compete for the same 0.07-volume wet cell. One offers
// 0.04 and the other can offer the full 0.07. Each keeps its unaccepted oil.
static void overlapping_receding_tips(bool reverse) {
    Engine engine(9,9,7,0xffffff,60,false,1);
    engine.paint_unit_um = 40;
    bp_shared_receding_contact(&engine, 1000);
    Cell &cell = engine.canvas[4*9+4];
    cell.pass.add(.07f, {{0,0,0},0});
    Hair a{}, b{};
    a.radius = b.radius = .4f;
    a.tip.add(.08f,{{1,0,0},1});
    b.skin.add(.32f,{{0,0,1},0});
    std::vector<Engine::Opening> openings{{&a,4.5f,4.5f,1,0}, {&b,4.5f,4.5f,1,0}};
    if (reverse) std::reverse(openings.begin(), openings.end());
    engine.split_receding_beads(openings,3,0,0,.01f,0);
    close_to(engine.edge_bead, .07);
    close_to(RidgeFlow::height(cell), .14);
    close_to(.08 - a.tip.amount, .07 * .04 / .11);
    close_to(.32 - b.skin.amount, .07 * .07 / .11);
    close_to(bp_canvas_donor(&engine), .08 - a.tip.amount);
}

// Lifting straight up, only a tip diameter of the outside coating
// participates. Extra samples on the way up must not reopen the bridge.
static void coated_lift(int steps) {
    Engine e(9,9,7,0xffffff,60,false,1);
    e.paint_unit_um = 40;
    bp_sliding_film(&e, 200);
    e.canvas[4*9+4].pass.add(4, {{0,0,0},0});
    Hair a{};
    a.radius = .5f;
    a.tip.add(.5f,{{1,0,0},0});
    a.skin.add(1.25f,{{0,0,1},1});
    for (int i=0;i<steps;++i)
        e.split_receding_beads({{&a,4.5f,4.5f,1.f-float(i)/steps,1.f-float(i+1)/steps}},
                               12,0,0,.01f/steps,0);
    const double blue = .5*1.25/(1.+.38*12);
    close_to(.5 - a.tip.amount,.25);
    close_to(1.25 - a.skin.amount,blue);
    close_to(e.edge_bead,.25+blue);
    close_to(bp_canvas_donor(&e),blue);
}

int main() {
    srgb_rounding();
    for (int steps : {1,2,30}) coated_lift(steps);
    overlapping_receding_tips(false);
    overlapping_receding_tips(true);
    receiving_film();
    press_setting_paint();
    thin_oil_press();
    pressure_over_set_paint();
    suspended_coat_control();
    bundle_pair_control();
    idle_coat_observation();
    peeling_sources();
    displaced_age();
    finite_oil();
    surface_sheen();
    lift_setting_stack();
    fresh_coats();
    shared_footprint();
    displaced_color();
    setting_during_contact();
    for (int steps : {1,24,600}) oil_drying(steps);
    for (int steps : {1,24}) overpaint_clock(steps);
    for (int passes : {1,8}) for (int waits : {1,24}) setting_surface(passes,waits);
    for (int passes : {1,11}) thin_skin(passes);
    for (double um : {.001,1.,4.,8.}) transferred_skin(um);
    blade_push();
    blade_film();
    tool_footprint();
    for (int steps : {1,60}) for (bool buried : {false,true}) traveling_age(buried,steps);
    for (int scale : {1,2,4}) surface_light_control(scale);
    for (int scale : {1,2,4}) firm_bed_control(scale);
    for (int scale : {1,3,8})
        for (bool oil : {false,true}) updated_bed_control(scale,oil);
    for (bool relative : {false,true}) {
        mapped_bed_control(7,3,8,13,17,relative);
        mapped_bed_control(33,17,3,9,7,relative);
        mapped_bed_control(537,257,2,1037,337,relative);
    }
    for (int scale : {1,2,4}) relative_bed_control(scale);
    sliding_footprint_control();
    independent_optical_depths();
    pressure_pigment_control();
    gap_tip_controls(true);
    layered_slide_control();
    sliding_controls();
    confined_charge();
    gap_tip_controls();
    rework_aged_stack();
    wet_section();
    ordered_buried_coat(1);
    ordered_buried_coat(60);
    for (bool reversed : {false,true})
        for (bool deep : {false,true})
            for (int updates : {1,60})
                for (float t : {300.f,780.f}) aging_order(reversed,deep,updates,t);
    pressure_order();
    disconnected_pressure();
    spreading_pressure();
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
        cell.exposed.add(2,{{0,0,1},1});
        cell.pass.add(3,{{1,0,0},0});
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
            cell.pass.add(1,{{0,1,0},0});
            ++brush.stroke_number;
            brush.expose(cell,0,0,4);
            close_to(RidgeFlow::undercoat(cell),5);
            close_to(brush.mobile_depth(cell,0),6);
            close_to(cell.buried.color.tracer,.4f);
            brush.expose(cell,780,0,4);
            close_to(brush.mobile_depth(cell,780),0);
            close_to(cell.bound,6);
            close_to(cell.bound_tracer,2);
            cell.pass.add(2,{{1,0,0},0});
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
        c.buried.add(x==5?1.4f:.8f,{{0,0,1},1});
        c.exposed.add(.1f,{{1,0,0},0});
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
