// A single diagnostic intervention at the end of the press. Both destinations
// accept the same dose on every hair, limited by the two stores' free space.
extern "C" double trial_move_stock(Engine *e, int tool, int destination) {
    double moved = 0;
    for (Hair &hair : e->brushes[tool].hairs) {
        float dose = std::min({hair.belly.amount, .25f * hair.skin_capacity,
                               std::max(0.f, hair.skin_capacity - hair.skin.amount),
                               std::max(0.f, hair.tip_capacity - hair.tip.amount)});
        if (destination != 0) {
            Paint &target = destination == 1 ? hair.tip : hair.skin;
            target.add(hair.belly.remove(dose), hair.belly.color);
        }
        moved += dose;
    }
    return moved;
}
