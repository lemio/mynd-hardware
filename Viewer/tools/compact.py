"""Less room between things once the blocks of the diagram are open (variant B).

Closed, the blocks stand on a large grid. Opened up at that size there would be a lot of empty paper between and inside them.
So everything slides together, left and right, then up and down, until it meets something: parts and names keep their size,
lines stay straight, nothing changes sides. morph.js moves from one to the other while a block opens, so it is told where
each thing was: "d" of a part, and "pts" (x, y, and the way back) for the ends of the wires.
"""
from collections import defaultdict
from simplify import translate, move_label

CHAR = 1.5                          # width of a character, mm
APART = (26, 20)                    # between two blocks: the lines have their names there
plain = lambda s: s.replace("~{", "").replace("}", "")

def compact(areas, lanes, beside):
    P, idx, own = [], {}, []
    def pt(n, x, y):
        k = (n, round(x, 2), round(y, 2))
        if k not in idx: idx[k] = len(P); P.append([x, y]); own.append(n)
        return idx[k]
    rigid, wires, things, box, chip, pins = [], [], [], {}, {}, defaultdict(list)          # things: (point, room around it)
    for A in areas:
        n, b = A["name"], A["bb"]; box[n] = pt(n, b[0], b[1]), pt(n, b[2], b[3])
        for p in A["parts"]:
            b = p["b"]
            if "chip" in A and p["r"] == A["main"]:
                c = A["chip"]; across = max([len(plain(t[0])) for t in p["t"] if not t[4]] or [3]) * CHAR; down = max([len(plain(t[0])) for t in p["t"] if t[4]] or [0]) * CHAR
                chip[n] = pt(n, c[0], c[1]), pt(n, c[2], c[3]), (2 * across + 4, 2 * down + 8); pins[n] = [(pt(n, q[0], q[1]), q[5], q[6]) for q in p["p"]]
                things += [(i, [-.5, -1.25, .5, 1.25] if abs(u - P[i][0]) > .02 else [-1.25, -.5, 1.25, .5]) for i, u, v in {i: (i, u, v) for i, u, v in pins[n]}.values()]; continue
            ps = [pt(n, q[0], q[1]) for q in p["p"]]; rigid.append(ps); x, y = P[ps[0]]
            if "pwr" in p:
                dx, dy = p["dir"]; s = 1.5 if p.get("gnd") else len(p["pwr"]) * CHAR / (2 if dy else 1); l = 1.2 if p.get("gnd") else 4.5
                things.append((ps[0], [-s, min(0, dy * l), s, max(0, dy * l)] if dy else [min(0, dx * (l if p.get("gnd") else s + 2)), -1.5, max(0, dx * (l if p.get("gnd") else s + 2)), 1.5])); continue
            few = len(p["p"]) == 2; tall = b[3] - b[1] > b[2] - b[0]; e = ([.4, .4, 5.5, .4] if tall else [.6, 2.8, .6, .4]) if few else [.6, 8, .6, .6]      # its value, or its title
            things.append((ps[0], [b[0] - x - e[0], b[1] - y - e[1], b[2] - x + e[2], b[3] - y + e[3]]))
        for w in A["wires"]:
            a, b = pt(n, w[0], w[1]), pt(n, w[2], w[3])
            if a != b: wires.append((a, b, int(abs(w[1] - w[3]) < .02), w[4]))
        ends = defaultdict(list)
        for w in A["wires"]:
            for x, y, u, v in (w[:4], (*w[2:4], *w[:2])): ends[round(x, 2), round(y, 2)].append((x - u, y - v))
        for L in A["labels"]:                                          # a name goes on where its line stops, or stands on its line
            k = len(plain(L["s"])) * CHAR + 1.5; way = ends[round(L["x"], 2), round(L["y"], 2)]
            dx, dy = L["on"] if "on" in L else way[0] if len(way) == 1 else (-L["h"], 0) if not L["a"] else (0, L["h"])
            things.append((pt(n, L["x"], L["y"]), [-k if dx < 0 else -.2, -1.3, k if dx > 0 else .2, 1.3] if abs(dx) > abs(dy) else [-1.3, -k if dy < 0 else -.2, 1.3, k if dy > 0 else .2]))
        for j in A["junctions"] + A["nc"]: pt(n, j[0], j[1])
    inner = list(wires); strands = []
    for l in lanes:
        for i, w in enumerate(l["w"]):
            Q = beside(l["p"], w["o"]); ids = [pt(l["a"], *Q[0])] + [pt((l["a"], l["b"], i, j), *q) for j, q in enumerate(Q[1:-1])] + [pt(l["b"], *Q[-1])]; strands.append((l, w, ids))
            for a, b in zip(ids, ids[1:]): wires.append((a, b, int(abs(P[a][1] - P[b][1]) < .02), -2 - len(strands)))
    inside = defaultdict(list)
    for i, n in enumerate(own): inside[n].append(i)
    edge = [(i, box[n][s // 2], s % 2) for n in box for i in inside[n] for s in range(4) if i not in box[n] and abs(P[i][s % 2] - P[box[n][s // 2]][s % 2]) < .02]
    mid = []                                                           # what sits in the middle of a wire stays on it
    for a, b, f, n in inner:
        o = 1 - f; lo, hi = sorted((P[a][o], P[b][o]))
        mid += [(i, a, b, f) for i in inside[own[a]] if abs(P[i][f] - P[a][f]) < .02 and lo + .02 < P[i][o] < hi - .02 and (i in on_net(n, areas, own[a], P, idx))]
    named = [], []                                                     # a box that stands for several parts has its name in it
    for A in areas:
        pins_ = {p["r"]: p["p"] for p in A["parts"] if p["r"] != A["main"]}
        for B in A["boxes"]:
            qs = [pt(A["name"], q[0], q[1]) for r in B["r"] for q in pins_[r]]
            for ax in (0, 1): named[ax].append((min(qs, key=lambda i: P[i][ax]), max(qs, key=lambda i: P[i][ax]), (30, 11)[ax]))
    cur = [list(p) for p in P]

    # where a line that comes in from above, below or the side turns: what it can slide past there must stay out of its way
    turns = []
    for e in {i for _, _, ids in strands for i in (ids[0], ids[-1])}:
        for a, b, f, _ in inner:
            if e in (a, b) and own[e] not in chip: c = b if a == e else a; turns.append((c, 1 - f, 1 if P[c][1 - f] < P[e][1 - f] else -1))

    def slide(ax):
        o = 1 - ax; up = list(range(len(P)))
        def root(i):
            while up[i] != i: up[i] = up[up[i]]; i = up[i]
            return i
        def join(i, j): up[root(i)] = root(j)
        for ps in rigid:
            for q in ps[1:]: join(q, ps[0])
        for a, b, f, _ in wires:
            if f == ax: join(a, b)
        for i, a, b, f in mid:
            if f == ax: join(i, a)
        for i, e, s in edge:
            if s == ax: join(i, e)
        for n, (q0, q1, _) in chip.items():
            for i, *inn in pins[n]:
                for q in (q0, q1):
                    if abs(inn[ax] - P[q][ax]) < .02: join(i, q)
        least, pull = defaultdict(lambda: -1e9), defaultdict(list)     # shift[j] - shift[i] >= least[i, j]
        def keep(i, j, gap, room):
            i, j = root(i), root(j)
            if i != j: least[i, j] = max(least[i, j], min(gap, room) - gap)
        def spring(i, j, weight):
            g = cur[j][ax] - cur[i][ax]; i, j = root(i), root(j)
            if i != j: pull[i].append((j, g, weight)); pull[j].append((i, -g, weight))
        # everything that takes room: where it is across, from and to along, and what its two ends move with
        S = [(cur[a][o] + r[o], cur[a][o] + r[o + 2], cur[a][ax] + r[ax], cur[a][ax] + r[ax + 2], a, a, None) for a, r in things]
        S += [(cur[a][o], cur[b][o], cur[a][ax] - 3, cur[b][ax] + 3, a, b, "chip") for a, b, _ in chip.values()]
        for a, b, f, n in wires:
            e = 1.25
            if cur[a][0] + cur[a][1] > cur[b][0] + cur[b][1]: a, b = b, a
            S.append((cur[a][o], cur[b][o], cur[a][ax] - e, cur[a][ax] + e, a, a, n) if f == ax else (cur[a][o] - .5, cur[a][o] + .5, cur[a][ax], cur[b][ax], a, b, n))
        by = defaultdict(list)                                         # blocks keep apart as a whole, so only within each, and the lines between them
        for t in S: by["" if isinstance(t[6], int) and t[6] < -1 else own[t[4]]].append(t)
        for S in by.values():
            S.sort(key=lambda s: s[2] + s[3])
            for k, s in enumerate(S):
                for t in S[k + 1:]:
                    if s[0] < t[1] - .3 and t[0] < s[1] - .3 and s[5] != t[4]:
                        if s[6] is not None and t[6] is not None and (s[6] == t[6] or "chip" in (s[6], t[6])): continue
                        if s[3] <= t[2] + 1.3 or not (isinstance(s[6], int) or isinstance(t[6], int)): keep(s[5], t[4], t[2] - s[3], 0)
        for i, a, b, f in mid:
            if f != ax:
                if cur[a][ax] > cur[b][ax]: a, b = b, a
                keep(a, i, cur[i][ax] - cur[a][ax], 1.27); keep(i, b, cur[b][ax] - cur[i][ax], 1.27)
        for a, b, f, n in wires:
            if f != ax:
                if cur[a][ax] > cur[b][ax]: a, b = b, a
                keep(a, b, cur[b][ax] - cur[a][ax], 2); spring(a, b, 1 if n >= 0 else 12)
        for n, (c0, c1) in box.items():
            spring(c0, c1, 400)
            for i in inside[n]: keep(c0, i, cur[i][ax] - cur[c0][ax], 0); keep(i, c1, cur[c1][ax] - cur[i][ax], 0)
        for a, r in things:
            c0, c1 = box[own[a]]; keep(c0, a, cur[a][ax] + r[ax] - cur[c0][ax], 3); keep(a, c1, cur[c1][ax] - cur[a][ax] - r[ax + 2], 3)
            for c in (c0, c1): spring(a, c, .5)                          # and nothing stays behind
        for c, o_, way in turns:
            if o_ != ax: continue
            for a, r in things:
                if own[a] != own[c]: continue
                gap = cur[c][ax] - cur[a][ax] - r[ax + 2] if way > 0 else cur[a][ax] + r[ax] - cur[c][ax]
                if gap > -.3: keep(*((a, c) if way > 0 else (c, a)), gap, 1)
        for a, b, size in named[ax]: keep(a, b, cur[b][ax] - cur[a][ax], size)
        for n, (q0, q1, names) in chip.items():
            c0, c1 = box[n]; keep(q0, q1, cur[q1][ax] - cur[q0][ax], names[ax]); spring(q0, q1, 40)
            keep(c0, q0, cur[q0][ax] - cur[c0][ax], (10, 16)[ax]); keep(q1, c1, cur[c1][ax] - cur[q1][ax], 10)
            for i, *inn in pins[n]: keep(q0, i, cur[i][ax] - cur[q0][ax], 4 if abs(inn[o] - P[q0][o]) < .02 or abs(inn[o] - P[q1][o]) < .02 else 0); keep(i, q1, cur[q1][ax] - cur[i][ax], 4)
        for a, (a0, a1) in box.items():
            near = lambda lo, hi, m: lo < cur[a1][o] + m and hi > cur[a0][o] - m
            for b0, b1 in box.values():
                if cur[a1][ax] <= cur[b0][ax] + .01 and near(cur[b0][o], cur[b1][o], 12): keep(a1, b0, cur[b0][ax] - cur[a1][ax], APART[ax])
            for x, y, f, n in wires:                                   # a line passes a block on the same side as before
                if n < -1 and f == ax and a not in (own[x], own[y]) and near(*sorted((cur[x][o], cur[y][o])), 8):
                    v = cur[x][ax]
                    if v <= cur[a0][ax]: keep(x, a0, cur[a0][ax] - v, 8)
                    elif v >= cur[a1][ax]: keep(a1, x, v - cur[a1][ax], 8)
        # as far back as it goes, as far on as it goes; from halfway, every line and block pulls itself short
        first, last = {}, {}; start = min(p[ax] for p in cur)
        for i in range(len(P)): r = root(i); first[r] = min(first.get(r, 1e9), cur[i][ax]); last[r] = max(last.get(r, -1e9), cur[i][ax])
        into, out = defaultdict(list), defaultdict(list); order = sorted(first, key=first.get)
        after = defaultdict(dict)
        for (i, j), d in least.items(): after[i][j] = d
        for i, j in list(least):                                       # what follows from two other rules is no rule
            d, js = least[i, j], after[i]
            if any(k != j and j in after.get(k, ()) and e + after[k][j] >= d - 1e-6 for k, e in js.items()): del js[j]
        for i, js in after.items():
            for j, d in js.items(): into[j].append((i, d)); out[i].append((j, d))
        back = {k: start - first[k] for k in order}; more = True
        while more:
            more = False
            for k in order:
                v = max([back[k]] + [back[i] + d for i, d in into[k]])
                if v > back[k] + 1e-6: back[k] = v; more = True
        end = max(last[k] + back[k] for k in order); on = {k: end - last[k] for k in order}; more = True
        while more:
            more = False
            for k in order[::-1]:
                v = min([on[k]] + [on[j] - d for j, d in out[k]])
                if v < on[k] - 1e-6: on[k] = v; more = True
        s = {k: (back[k] + on[k]) / 2 for k in order}
        # each thing goes where its lines pull it; what it bumps into comes along if together they still want to go that way
        def force(group):
            f = w = 0
            for i in group:
                for j, g, w_ in pull[i]:
                    if j not in group: f += (s[j] + g - s[i]) * w_; w += w_
            return f, w
        whole = [{root(i) for i in inside[n]} for n in box]
        for turn in range(900):
            most, alone = 0, turn % 10 < 8                            # together only now and then: it takes longer
            for seed in order[::1 if turn % 2 else -1] + ([] if alone else whole):
                k = seed if isinstance(seed, int) else None
                if k is None: f, w = force(seed); want = f / w if w else 0              # a block as a whole
                elif not pull[k]: continue
                else: w = sum(w for *_, w in pull[k]); want = sum((s[j] + g) * w_ for j, g, w_ in pull[k]) / w - s[k]
                if abs(want) < .02: continue
                way = 1 if want > 0 else -1; near = out if want > 0 else into; group = {k} if k is not None else set(seed); todo = list(group); far = abs(want)
                while todo and not alone:
                    i = todo.pop()
                    for j, d in near[i]:
                        if j not in group and (s[j] - s[i]) * way - d < .005: group.add(j); todo.append(j)
                if len(group) > 1:
                    f, w = force(group)
                    if f * way <= 0 or not w: continue
                    far = abs(f) / w
                for i in group:
                    far = min(far, end - last[i] - s[i] if way > 0 else s[i] - start + first[i])
                    for j, d in near[i]:
                        if j not in group: far = min(far, (s[j] - s[i]) * way - d)
                if far > .004:
                    for i in group: s[i] += far * way
                    most = max(most, far)
            if most < .05 and not alone: break
        for i in range(len(P)): cur[i][ax] += round(s[root(i)], 2)
        return end - start

    for turn in range(3): size = slide(1), slide(0)
    R = lambda v: round(v, 3)
    for A in areas:
        n = A["name"]; at = lambda x, y: cur[idx[n, round(x, 2), round(y, 2)]]; was = {p["r"]: list(p["b"]) for p in A["parts"]}; main = None
        for p in A["parts"]:
            if "chip" in A and p["r"] == A["main"]: main = p; continue
            x, y = p["p"][0][:2]; u, v = at(x, y); translate(p, u - x, v - y); p["d"] = [R(x - u), R(y - v)]
        pts = {}
        for w in A["wires"]:
            for i in (0, 2): x, y = w[i], w[i + 1]; u, v = at(x, y); w[i], w[i + 1] = R(u), R(v); pts[R(u), R(v)] = (R(x - u), R(y - v))
        for L in A["labels"]: x, y = L["x"], L["y"]; u, v = at(x, y); move_label(L, u - x, v - y); pts[R(u), R(v)] = (R(x - u), R(y - v))
        for j in A["junctions"] + A["nc"]: x, y = j[:2]; j[0], j[1] = map(R, at(x, y)); pts[j[0], j[1]] = (R(x - j[0]), R(y - j[1]))
        if main:
            c = A["chip"]; c0, c1 = at(c[0], c[1]), at(c[2], c[3]); new = [R(v) for v in (*c0, *c1)]; gone = {}
            for q in main["p"]:
                u, v = at(q[0], q[1]); dx, dy = u - q[0], v - q[1]; gone[q[5], q[6]] = dx, dy
                for x, y in ((q[0], q[1]), (q[5], q[6])): pts[R(x + dx), R(y + dy)] = (R(-dx), R(-dy))
                q[0], q[1], q[5], q[6] = R(u), R(v), R(q[5] + dx), R(q[6] + dy)
            for t in main["t"]: dx, dy = gone[min(gone, key=lambda g: abs(g[0] - t[1]) + abs(g[1] - t[2]))]; t[1] += dx; t[2] += dy
            fit = lambda v, i: new[i] + (v - c[i]) if v <= c[i] + .01 else new[i + 2] + v - c[i + 2]
            for g in main["g"]: g[3] = [R(fit(v, k % 2)) for k, v in enumerate(g[3])]
            b = main["b"]; main["b"] = [R(new[k] + b[k] - c[k]) for k in range(4)]; A["chip"] = new
            for i in (0, 2):
                for j in (1, 3): pts[new[i], new[j]] = (R(c[i] - new[i]), R(c[j] - new[j]))
        now = {p["r"]: p["b"] for p in A["parts"]}
        for B in A["boxes"]:
            old_, new_ = ([f(b[r][k] for r in B["r"]) for k, f in enumerate((min, min, max, max))] for b in (was, now)); B["b"] = [R(v + m - k) for v, m, k in zip(new_, B["b"], old_)]
        A["grid"] = A["bb"]; A["bb"] = [R(v) for i in box[n] for v in cur[i]]; A["pts"] = [v for k, d in pts.items() for v in (*k, *d)]
    # the lines between the blocks: "q" and "c" are to the open blocks what "p" and "o" are to the diagram
    sign = lambda v: (v > 0) - (v < 0)
    for l in lanes:
        p = l["p"]; n = len(p) - 1; mine = [(w, ids) for m, w, ids in strands if m is l]; flat = [int(abs(a[1] - b[1]) < .01) for a, b in zip(p, p[1:])]; at = []
        for i in range(n):
            f = flat[i]; d = sign(p[i + 1][0] - p[i][0]) if f else -sign(p[i + 1][1] - p[i][1]); vs = [cur[ids[i]][f] for _, ids in mine]; at.append((min(vs) + max(vs)) / 2)
            for (w, _), v in zip(mine, vs): w.setdefault("c", [0, 0])[i] = R((v - at[i]) * d)
        if n == 1:
            for w, _ in mine: w["c"][1] = w["c"][0]
        l["q"] = []
        for i in range(n + 1):
            q = [0, 0]; u, v = max(0, i - 1), min(n - 1, i); q[flat[u]] = at[u]; q[flat[v]] = at[v]
            if i in (0, n): q[1 - flat[u]] = cur[mine[0][1][i]][1 - flat[u]]
            l["q"].append([R(x) for x in q])
    span = lambda i: round(max(A["grid"][i + 2] for A in areas) - min(A["grid"][i] for A in areas))
    print(f"  open, the diagram takes {size[1]:.0f} x {size[0]:.0f} mm instead of {span(0)} x {span(1)}")

_on = {}
def on_net(n, areas, name, P, idx):
    """the points of a block that belong to a net"""
    if (name, n) not in _on:
        A = next(A for A in areas if A["name"] == name); k = lambda x, y: idx.get((name, round(x, 2), round(y, 2)))
        _on[name, n] = {k(w[i], w[i + 1]) for w in A["wires"] if w[4] == n for i in (0, 2)} | {k(L["x"], L["y"]) for L in A["labels"] if L["n"] == n} | {k(j[0], j[1]) for j in A["junctions"] if j[2] == n} | {k(q[0], q[1]) for p in A["parts"] for q in p["p"] if q[4] == n}
    return _on[name, n]
