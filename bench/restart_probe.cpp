extern "C" int bp_probe_restart(Engine *engine, RestartIO io, int writing, uint64_t *sections) {
    return bp_checkpoint(engine, io, writing, sections);
}

extern "C" uint64_t bp_probe_curing_cells(const Engine *engine) {
    return engine->curing.size();
}
