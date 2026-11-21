// Benchmark-only contact history. A sampled absence can arm the previous
// coat for a new encounter. Only a real exchange consumes the armed state.
struct Revisit {
    size_t step=0;
    uint32_t run=0;
    bool ready=false;
    bool promoted=false;
};
std::vector<Revisit> revisit;
std::vector<double> sample_clock;
double gap_ms=60;
float guard_scale=1;
bool guard_wet=false, reopen=false, count_arrival=true, preserve_touch=false;
size_t promotions=0;
bool recording=false;
std::array<double,10> visits{};
double promoted_volume=0;
void probe_pickup(Cell &c,float contact,float room,float shape,float take) {
    if(!recording) return;
    if(revisit.empty() || !revisit[size_t(&c-canvas.data())].promoted) return;
    ++visits[0];
    if(c.buried.amount+c.exposed.amount<=0) return;
    ++visits[1];
    auto [upper,lower]=reachable(c,contact);
    if(upper+lower<=0) return;
    ++visits[2];
    if(shape<=0) return;
    ++visits[3];
    if(room<=0) return;
    ++visits[4];
    if(take>0) ++visits[5];
}

void visit(Cell &c, float t, float distance, float width, bool exchange) {
    if (revisit.empty()) revisit.resize(canvas.size());
    Revisit &site=revisit[size_t(&c-canvas.data())];
    size_t step=sample_clock.size();
    if (site.run!=stroke_number) site={0,stroke_number,false};
    if (site.step!=step) {
        if (site.step && step>site.step+1 && c.pass.amount>0) {
            bool cleared = gap_ms<0 || (step>site.step+2 &&
                sample_clock[step-2]-sample_clock[site.step]>gap_ms);
            if (cleared) site.ready=true;
        }
        site.step=step;
    }
    if (exchange && site.ready) {
        site.ready=false;
        if (reopen && c.pass.amount>0 && c.contact==stroke_number &&
            distance-c.last_touch<=std::max(8.f,width*.45f)) {
            promoted_volume+=RidgeFlow::upper(c)*cell_area;
            expose(c,t,distance,width,true);
            site.promoted=true;
            ++promotions;
        }
    }
}

// Include the solid tip even if it held still, the attached liquid foot
// even if it emitted nothing, and a conservative span between bridged tips.
void guard_segment(float x,float y,float u,float v,float radius,float t,float d,float width) {
    radius=guard_scale*radius+.71f*pitch;
    int x0=std::max(0,int(std::floor((std::min(x,u)-radius)/pitch)));
    int y0=std::max(0,int(std::floor((std::min(y,v)-radius)/pitch)));
    int x1=std::min(w-1,int(std::floor((std::max(x,u)+radius)/pitch)));
    int y1=std::min(h-1,int(std::floor((std::max(y,v)+radius)/pitch)));
    float dx=u-x,dy=v-y,len2=dx*dx+dy*dy;
    for(int j=y0;j<=y1;++j) for(int i=x0;i<=x1;++i) {
        float rx=(i+.5f)*pitch-x,ry=(j+.5f)*pitch-y;
        float f=len2>0 ? unit((rx*dx+ry*dy)/len2) : 0;
        rx-=f*dx; ry-=f*dy;
        if(rx*rx+ry*ry<=radius*radius) visit(canvas[size_t(j)*w+i],t,d,width,false);
    }
}
void guard_contacts(const Brush &brush,float t,float d) {
    for(size_t i=0;i<brush.hairs.size();++i) {
        const auto &a=brush.hairs[i];
        if(a.down) guard_segment(a.x,a.y,a.x,a.y,a.radius,t,d,brush.width);
        if(a.foot.attached)
            guard_segment(a.foot.x,a.foot.y,a.foot.x,a.foot.y,
                          a.radius+1.42f*std::sqrt(a.foot.capacity),t,d,brush.width);
        if(i && a.down && a.bridged_left && brush.hairs[i-1].down) {
            const auto &b=brush.hairs[i-1];
            guard_segment(b.x,b.y,a.x,a.y,std::min(a.radius,b.radius),t,d,brush.width);
        }
    }
}
