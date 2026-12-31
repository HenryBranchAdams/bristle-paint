
#pragma once
#include <cmath>
#include <algorithm>
#include <memory>
#include <vector>
#include <cstdio>
namespace flow {
using std::vector;
struct X {
    float u = 0, v = 0, w = 0;
    float &operator[](int i) { return i == 0 ? u : (i == 1 ? v : w); }
    X operator+(X a) const { return {u + a.u, v + a.v, w + a.w}; }
    X operator-(X a) const { return {u - a.u, v - a.v, w - a.w}; }
    X operator*(float f) const { return {f * u, f * v, f * w}; }
    X &operator+=(X a) { return *this = *this + a; }
    float sq() const { return u * u + v * v + w * w; }
};
using Plane = vector<float>;
double inner(Plane &a, Plane &b) {
    // Partial sums bounded by a cache line. Keep CG recurrences in double.
    double val = 0;
    for (int s = 0; s < int(a.size()); s += 64) {
        float small = 0;
        for (int i = s; i < std::min(s + 64, int(a.size())); i++)
            small += a[i] * b[i];
        val += small;
    }
    return val;
}
// Orthogonal aggregates. Project the variable-coefficient operator exactly
// into functions constant over each 2x2x2 cube. Air has a prescribed
// outer pressure, the bed a zero normal velocity. No rectangular assumption
// inside the cube.
struct Hierarchy {
    int nx, ny, nz, sy, sz, n, offset[3];
    vector<X> f; // face coefficient on minus x,y,z faces
    Plane diagonal, inv, u, rhs, temp;
    vector<int> parent;
    std::unique_ptr<Hierarchy> child;
    Hierarchy(int a, int b, int c)
        : nx(a), ny(b), nz(c), sy(nx + 2), sz(sy * (ny + 2)), n(sz * (nz + 2)), offset{1, sy, sz}, f(n),
          diagonal(n), inv(n), u(n), rhs(n), temp(n) {
        if (nx >= 4 && ny >= 4 && nz >= 4 && (nx % 2 + ny % 2 + nz % 2) == 0) {
            child.reset(new Hierarchy(nx / 2, ny / 2, nz / 2));
            parent.resize(n);
            for (int k = 0; k <= nz + 1; k++)
                for (int j = 0; j <= ny + 1; j++)
                    for (int i = 0; i <= nx + 1; i++)
                        parent[at(i, j, k)] = child->at((i + 1) / 2, (j + 1) / 2, (k + 1) / 2);
        }
    }
    int at(int x, int y, int z) const { return x + sy * y + sz * z; }
    template <class Body> void cells(Body body) const {
        for (int z = 1; z <= nz; z++)
            for (int y = 1; y <= ny; y++) {
                int row = at(1, y, z);
                for (int i = row; i < row + nx; i++)
                    body(i);
            }
    }
    template <class Body> void faces(Body body) const {
        // Include exterior faces adjacent to a real cell.
        for (int z = 1; z <= nz + 1; z++)
            for (int y = 1; y <= ny + 1; y++) {
                int row = at(1, y, z);
                for (int i = row; i < row + nx + 1; i++)
                    body(i);
            }
    }
    void build() {
        cells([&](int i) {
            float a = f[i].u + f[i].v + f[i].w + f[i + 1].u + f[i + sy].v + f[i + sz].w;
            diagonal[i] = a;
            inv[i] = a > 0 ? 1 / a : 0;
        });
        if (child) {
            std::fill(child->f.begin(), child->f.end(), X{});
            faces([&](int i) {
                int j = parent[i];
                for (int k = 0; k < 3; k++)
                    if (parent[i - offset[k]] != j)
                        child->f[j][k] += f[i][k];
            });
            child->build();
        }
    }
    float sum(const Plane &d, int i) const {
        return d[i - 1] * f[i].u + d[i - sy] * f[i].v + d[i - sz] * f[i].w + d[i + 1] * f[i + 1].u +
               d[i + sy] * f[i + sy].v + d[i + sz] * f[i + sz].w;
    }
    void apply(const Plane &d, Plane &r) const {
        cells([&](int i) { r[i] = diagonal[i] * d[i] - sum(d, i); });
    }
    void smooth(int rep) {
        for (int j = 0; j < rep; j++) {
            cells([&](int i) { temp[i] = u[i] * .26f + .74f * inv[i] * (rhs[i] + sum(u, i)); });
            temp.swap(u);
        }
    }
    void precondition() {
        cells([&](int i) { u[i] = .74f * inv[i] * rhs[i]; });
        if (!child) {
            smooth(11);
            return;
        }
        smooth(1);
        std::fill(child->rhs.begin(), child->rhs.end(), 0);
        cells([&](int i) { child->rhs[parent[i]] += rhs[i] - diagonal[i] * u[i] + sum(u, i); });
        child->precondition();
        cells([&](int i) { u[i] += child->u[parent[i]]; });
        smooth(2);
    }
    int solve(Plane &out, Plane &dir, Plane &prod, float &residual, int it, float limit) {
        double rr0 = inner(rhs, rhs);
        std::fill(out.begin(), out.end(), 0);
        residual = 0;
        if (rr0 < 1.e-23)
            return 0;
        double rz = 0;
        for (int j = 0; j < it; j++) {
            precondition();
            double current = inner(rhs, u);
            if (!(current > 1.e-32))
                return j;
            float beta = j ? current / rz : 0;
            rz = current;
            cells([&](int i) { dir[i] = u[i] + beta * dir[i]; });
            apply(dir, prod);
            double div = inner(dir, prod);
            if (div <= 0)
                return -j - 1;
            float alpha = current / div;
            cells([&](int i) {
                out[i] += alpha * dir[i];
                rhs[i] -= alpha * prod[i];
            });
            residual = float(std::sqrt(inner(rhs, rhs) / rr0));
            if (residual < limit)
                return j + 1;
        }
        return it;
    }
};
} // namespace flow
