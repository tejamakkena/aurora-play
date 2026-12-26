// Searches for Knot Alone's boards and prints them, one per line.
//
//     g++ -O2 -o rope_levels tools/rope_levels.cpp
//     ./rope_levels <row> <seed>          one kind of board, see ROWS
//
// It is C++ because finding a shortest answer takes hundreds of thousands of
// positions. It was run by hand, and tools/make_rope_levels.py puts what it
// printed into the server and the app; tests/test_knot_alone.py plays every one.
//
// The rules (games/native_hub/engines/knot_alone.py): a rope can move only while
// no rope lies over it, a moved rope lands on top, and it is solved when no two
// ropes cross. What makes a level hard is how seldom "move whatever clears the
// most crossings" finds the shortest answer.
//
// A board must also be easy to read: along its shortest answer no rope runs
// over the end of another or close by an empty hole, and no two pegs touch.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <numeric>
#include <random>
#include <set>
#include <unordered_map>
#include <vector>
using namespace std;

struct Row { const char* set; int cols, rows, ropes, nails, least, most, detour; double lo, hi; int count; };
// detour: moves beyond the fewest ropes that have to move at all, so that a
// rope must be parked on the way. lo, hi: how often the greedy player gets it.
const Row ROWS[] = {
    {"Learn", 3, 2, 2, 0, 1, 1, 0, 0, 1, 2},    {"Learn", 3, 3, 3, 0, 1, 1, 0, 0, 1, 2},
    {"Learn", 3, 3, 3, 0, 2, 2, 0, 0, 1, 3},    {"Learn", 4, 3, 4, 0, 2, 2, 0, .2, 1, 3},
    {"Buried", 4, 3, 4, 0, 3, 3, 1, 0, .6, 6},  {"Buried", 4, 3, 5, 0, 3, 3, 1, 0, .5, 7},
    {"Buried", 4, 4, 6, 0, 4, 4, 1, 0, .4, 7},  {"Tight", 3, 3, 4, 0, 3, 4, 1, 0, .3, 6},
    {"Tight", 4, 3, 5, 0, 4, 5, 1, 0, .2, 9},   {"Tight", 5, 3, 6, 0, 4, 5, 1, 0, .2, 10},
    {"Nailed", 4, 3, 5, 2, 3, 4, 1, 0, .3, 8},  {"Nailed", 4, 4, 6, 3, 4, 5, 1, 0, .2, 9},
    {"Nailed", 4, 4, 7, 4, 4, 5, 1, 0, .15, 8}, {"Expert", 4, 4, 7, 0, 5, 6, 1, 0, .1, 8},
    {"Expert", 5, 4, 8, 3, 5, 7, 1, 0, .1, 6},  {"Expert", 5, 4, 9, 3, 6, 8, 0, 0, .08, 6},
    // For a room: more empty holes, because several people move at once.
    {"Room", 4, 3, 4, 0, 3, 3, 0, 0, .7, 14},   {"Room", 4, 4, 5, 0, 3, 4, 0, 0, .6, 14},
    {"Room", 4, 4, 6, 0, 4, 5, 0, 0, .5, 14},   {"Room", 5, 4, 7, 2, 4, 5, 0, 0, .4, 14},
    {"Room", 5, 4, 8, 2, 5, 6, 0, 0, .3, 14},
};

mt19937 rng;
double chance() { return rng() / 4294967296.0; }

int P;                                   // holes on the board
double X[24], Y[24];
bool CROSS[24][24][24][24];

double side(int a, int b, int c) { return (X[b] - X[a]) * (Y[c] - Y[a]) - (Y[b] - Y[a]) * (X[c] - X[a]); }
double away(int p, int a, int b) {
    double dx = X[b] - X[a], dy = Y[b] - Y[a];
    double t = max(0., min(1., ((X[p] - X[a]) * dx + (Y[p] - Y[a]) * dy) / (dx * dx + dy * dy)));
    return hypot(X[p] - X[a] - t * dx, Y[p] - Y[a] - t * dy);
}
const double APART = 9.4;                // a peg is 8.4 across
double clearance() {
    double m = 99;
    for (int a = 0; a < P; a++) for (int b = a + 1; b < P; b++) {
        double apart = hypot(X[a] - X[b], Y[a] - Y[b]);
        m = min(m, apart < APART ? apart - APART : apart / 2.2);       // no two pegs touch, before anything else
        for (int p = 0; p < P; p++) if (p != a && p != b) m = min(m, away(p, a, b));
    }
    return m;
}
double keep(double v) { return min(94., max(6., v)); }

// Holes on a loose grid, nudged until ropes keep well away from other holes.
void lay(int cols, int rows) {
    P = cols * rows;
    for (int i = 0; i < P; i++) {
        X[i] = keep(8 + 84.0 * (i % cols) / (cols - 1) + (chance() - .5) * 12);
        Y[i] = keep(8 + 84.0 * (i / cols) / (rows - 1) + (chance() - .5) * 12);
    }
    double best = clearance();
    int steps = P > 16 ? 5000 : P > 12 ? 8000 : 12000;
    for (int t = 0; t < steps; t++) {
        int i = rng() % P;
        double x = X[i], y = Y[i], z = 12. * (1 - t / double(steps)) + 1;
        X[i] = keep(x + (chance() - .5) * z);
        Y[i] = keep(y + (chance() - .5) * z);
        double now = clearance();
        if (now >= best) best = now; else X[i] = x, Y[i] = y;
    }
    for (int i = 0; i < P; i++) X[i] = round(X[i] * 10) / 10, Y[i] = round(Y[i] * 10) / 10;
    for (int a = 0; a < P; a++) for (int b = 0; b < P; b++) for (int c = 0; c < P; c++) for (int d = 0; d < P; d++)
        CROSS[a][b][c][d] = a != b && c != d && a != c && a != d && b != c && b != d &&
            side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
}

struct State { int n; signed char end[10][2], height[10]; unsigned nailed; };
struct Move { int rope, end, hole; };

bool crossing(const State& s, int i, int j) { return CROSS[s.end[i][0]][s.end[i][1]][s.end[j][0]][s.end[j][1]]; }
int crossings(const State& s) {
    int c = 0;
    for (int i = 0; i < s.n; i++) for (int j = 0; j < i; j++) c += crossing(s, i, j);
    return c;
}
unsigned taken(const State& s) {
    unsigned u = 0;
    for (int i = 0; i < s.n; i++) u |= 1u << s.end[i][0] | 1u << s.end[i][1];
    return u;
}
// The fewest ropes that must move, whatever the order: every crossing needs one of its two.
int least(const State& s) {
    int with[10] = {}, best = 99;
    bool any = false;
    for (int i = 0; i < s.n; i++) for (int j = 0; j < i; j++)
        if (crossing(s, i, j)) with[i] |= 1 << j, with[j] |= 1 << i, any = true;
    if (!any) return 0;
    for (int m = 0; m < 1 << s.n; m++) {
        int c = __builtin_popcount(m);
        if (c >= best) continue;
        bool ok = true;
        for (int i = 0; i < s.n && ok; i++) if (!(m >> i & 1) && (with[i] & ~m)) ok = false;
        if (ok) best = c;
    }
    return best;
}
bool open(const State& s, int r) {
    for (int j = 0; j < s.n; j++) if (j != r && s.height[j] > s.height[r] && crossing(s, r, j)) return false;
    return true;
}
vector<Move> moves(const State& s) {
    vector<Move> out;
    unsigned used = taken(s);
    for (int r = 0; r < s.n; r++) if (open(s, r))
        for (int e = 0; e < 2; e++) if (!(s.nailed >> (r * 2 + e) & 1))
            for (int p = 0; p < P; p++) if (!(used >> p & 1)) out.push_back({r, e, p});
    return out;
}
State after(State s, Move m) {
    int from = s.height[m.rope];
    for (int i = 0; i < s.n; i++) if (s.height[i] > from) s.height[i]--;
    s.height[m.rope] = s.n - 1;
    s.end[m.rope][m.end] = m.hole;
    return s;
}
unsigned long long key(const State& s) {
    unsigned long long k = 1469598103934665603ULL;
    auto add = [&](int v) { k = (k ^ v) * 1099511628211ULL; k ^= k >> 29; };
    for (int i = 0; i < s.n; i++) add(s.end[i][0]), add(s.end[i][1]);
    for (int i = 0; i < s.n; i++) for (int j = 0; j < i; j++)
        if (crossing(s, i, j)) add(i * 40 + j * 2 + (s.height[i] > s.height[j]));
    return k;
}

const long LIMIT = 400000;
unordered_map<unsigned long long, int> seen;
long looked;
vector<Move> way;
bool search(const State& s, int left) {
    int need = least(s);
    if (!need) return true;
    if (need > left || ++looked > LIMIT) return false;
    auto k = key(s);
    auto it = seen.find(k);
    if (it != seen.end() && it->second >= left) return false;
    seen[k] = left;
    for (auto m : moves(s)) {
        way.push_back(m);
        if (search(after(s, m), left - 1)) return true;
        way.pop_back();
        if (looked > LIMIT) return false;
    }
    return false;
}
int shortest(const State& s, int most) {
    for (int d = least(s); d <= most; d++) {
        seen.clear(); looked = 0; way.clear();
        if (search(s, d)) return d;
        if (looked > LIMIT) return -1;
    }
    return -1;
}
double greedy(const State& start, int par) {
    int ok = 0;
    for (int t = 0; t < 150; t++) {
        State s = start;
        for (int i = 0; i < par; i++) {
            int best = 99;
            vector<Move> good;
            for (auto m : moves(s)) {
                int c = crossings(after(s, m));
                if (c < best) best = c, good.clear();
                if (c == best) good.push_back(m);
            }
            if (good.empty()) break;
            s = after(s, good[rng() % good.size()]);
            if (!crossings(s)) { ok++; break; }
        }
    }
    return ok / 150.;
}
bool readable(const State& s) {
    double room = s.n >= 8 ? 3.6 : 4.4;
    unsigned used = taken(s);
    for (int i = 0; i < s.n; i++) for (int p = 0; p < P; p++)
        if (p != s.end[i][0] && p != s.end[i][1] &&
            away(p, s.end[i][0], s.end[i][1]) < (used >> p & 1 ? room : room - 1.6)) return false;
    return true;
}

bool deal(const Row& q, State& s) {
    s.n = q.ropes; s.nailed = 0;
    vector<int> hole(P);
    iota(hole.begin(), hole.end(), 0);
    shuffle(hole.begin(), hole.end(), rng);
    for (int i = 0; i < q.ropes; i++) s.end[i][0] = hole[2 * i], s.end[i][1] = hole[2 * i + 1], s.height[i] = i;
    set<int> which;                                      // never both ends of one rope
    while ((int)which.size() < q.nails) which.insert(rng() % q.ropes);
    for (int r : which) s.nailed |= 1u << (2 * r + rng() % 2);
    if (!readable(s)) return false;
    int need = least(s);
    if (need > q.most || need + 1 < q.least - 1 || crossings(s) < q.least) return false;
    if (q.ropes > 2 && q.ropes < 7) for (int i = 0; i < q.ropes; i++) {      // nobody starts free
        bool tangled = false;
        for (int j = 0; j < q.ropes; j++) tangled |= j != i && crossing(s, i, j);
        if (!tangled) return false;
    }
    int par = shortest(s, q.most);
    if (par < q.least || (q.detour && par - need < q.detour)) return false;
    State t = s;
    for (auto m : way) { t = after(t, m); if (!readable(t)) return false; }
    double g = greedy(s, par);
    return g >= q.lo && g <= q.hi;
}

int main(int argc, char** argv) {
    if (argc < 3) return 1;
    const Row& q = ROWS[atoi(argv[1])];
    rng.seed(atoi(argv[2]));
    for (int k = 0; k < q.count; k++) {
        State s;
        for (long t = 0; ; t++) {
            if (t % 200 == 0) do lay(q.cols, q.rows); while (clearance() < 0);
            if (deal(q, s)) break;
        }
        printf("%s %zu ", q.set, way.size());
        for (int i = 0; i < P; i++) printf("%s%g,%g", i ? ";" : "", round(X[i] * 10), round(Y[i] * 10));
        for (int i = 0; i < s.n; i++) printf("%c%d%s-%d%s", i ? ',' : ' ', s.end[i][0], s.nailed >> (2 * i) & 1 ? "!" : "",
                                             s.end[i][1], s.nailed >> (2 * i + 1) & 1 ? "!" : "");
        for (size_t i = 0; i < way.size(); i++) printf("%c%d%c%d", i ? ',' : ' ', way[i].rope, "ab"[way[i].end], way[i].hole);
        puts("");
        fflush(stdout);
    }
}
