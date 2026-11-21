// Experimental upper bound on the part of an expelled film that can clear a
// rise in the firm bed. Lengths and volumes are in the engine's depth units.
template<class EngineType, class Batches>
void route_over_relief(EngineType &brush, RimPressure &field, Batches &batches,
                       int x0,int y0,float t,float distance,float width,int mode) {
    const int nx=field.nx, count=nx*field.ny;
    std::vector<double> firm(count), resident(count), retained(count);
    std::vector<double> initial_wet(count);
    // Freeze geometry after withdrawal, before any routing. Each incoming batch
    // will be added to the remaining wet column exactly once at its own cell.
    for (int i=0;i<count;++i) {
        const auto &cell=brush.canvas[size_t(y0+i/nx)*brush.w+x0+i%nx];
        resident[i]=brush.mobile_depth(cell,t);
        initial_wet[i]=resident[i]+batches[i].fresh.amount+batches[i].older.amount;
        firm[i]=brush.firm_surface_um(cell,t)/brush.paint_unit_um;
    }
    field.route([&](int i,int j,double share) {
        auto &from=batches[i];
        double column=resident[i]+from.older.amount+from.fresh.amount;
        if (column<=0) return; // Empty parcel.
        double rise=std::max(0.,firm[j]-firm[i]);
        if (mode==2 && initial_wet[j]>0) rise=0;
        if (mode==3) rise=std::max(0.,rise-initial_wet[j]);
        double pass=share*std::max(0.,1.-rise/column);
        retained[i]+=share-pass;
        if (pass>0) {
            batches[j].older.add_fraction(from.older,pass);
            batches[j].fresh.add_fraction(from.fresh,pass);
        }
    },[&](int i,double share) {retained[i]+=share;});
    for (int i=0;i<count;++i) {
        if (retained[i]<=0) continue;
        int x=x0+i%nx, y=y0+i/nx;
        brush.receive_displacement(x,y,batches[i].older,retained[i],false,t,distance,width);
        brush.receive_displacement(x,y,batches[i].fresh,retained[i],true,t,distance,width);
    }
}
