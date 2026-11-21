// Entry points on the temporary, single-threaded measurement kernel.
extern "C" void print_mode(int mode) { print_probe.start(mode); }
extern "C" int print_matched() { return print_probe.matched(); }
extern "C" void print_refine(int n) { print_probe.refinement=n; }
extern "C" double print_flow(int group,int way) { return print_probe.flow[group][way]; }
extern "C" double print_tip_source(int skin) { return skin ? print_probe.skin_out : print_probe.tip_out; }

extern "C" void print_pair(float separation,int steps,int exact,double *out) {
    std::vector<Hair> hairs(2);
    for (auto &a : hairs) {
        a.down=true;
        a.radius=1;
        a.skin_capacity=2;
        a.skin_share=.5;
        a.skin.amount=1;
        a.skin.color.tracer=1;
    }
    hairs[1].x=separation;
    print_probe.start(PrintProbe::gap_limit | (exact ? PrintProbe::exact : 0));
    for (int i=0; i<steps; ++i)
        for (size_t j=0; j<hairs.size(); ++j)
            print_probe.exchange(hairs,j,0,1,1.f/steps);
    out[0]=print_probe.spacing(hairs,0,0,1);
    out[1]=hairs[0].pocket.amount+hairs[1].pocket.amount;
    out[2]=hairs[0].skin.amount+hairs[1].skin.amount+out[1];
}

// Follow one hair after its neighbor separates. The opening branch can
// release only as much as fits on the exterior.
extern "C" void print_open_pair(int steps,float capacity,double *out) {
    Hair hair{};
    hair.pocket.amount=1;
    hair.pocket.color.tracer=1;
    hair.skin_capacity=capacity;
    for (int i=0;i<steps;++i) hair.exchange_pocket(false,1.f/steps,true);
    out[0]=hair.skin.amount*hair.skin.color.tracer;
    out[1]=hair.pocket.amount*hair.pocket.color.tracer;
}
