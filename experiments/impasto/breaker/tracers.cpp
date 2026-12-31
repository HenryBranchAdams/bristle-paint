
struct V {
    float x, y;
    V operator*(float k) const { return {x * k, y * k}; }
    V operator+(V b) const { return {x + b.x, y + b.y}; }
    static float unit(float x) { return x < 0 ? x + 1 : x >= 1 ? x - 1 : x; }
    V wrap() const { return {unit(x), unit(y)}; }
};
extern "C" void move(V *a, int n, V *pts, int size, float dt) {
    auto vel = [&](V p) {
        V t = p.wrap() * n;
        int i = int(t.x), j = int(t.y);
        float x = t.x - i, y = t.y - j;
        V *top = a + (j % n) * n, *bot = a + ((j + 1) % n) * n;
        int k = (i + 1) % n;
        return (top[i % n] * (1 - x) + top[k] * x) * (1 - y) + (bot[i % n] * (1 - x) + bot[k] * x) * y;
    };
    for (int i = 0; i < size; ++i) {
        V p = pts[i];
        pts[i] = (p + vel(p + vel(p) * (.5f * dt)) * dt).wrap();
    }
}
