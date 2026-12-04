"""Functional blocks: every part belongs to one, each block carries its own circuit, and lines join the blocks.

KiCad's sheets mix functions, so each block's circuit is lifted out of its sheet. Where a wire went on to another block it
ends in its net name instead. The connection itself is kept as a line between the two blocks, one per kind of signal.
Which parts make up a block is in annotations.py (BLOCKS): the main parts are named there, the rest joins what it hangs on.
"""
import copy, math, re
from collections import Counter, defaultdict
from simplify import Q, U, split_wires, translate, move_label
from roles import components, ends, levels

SMALL = re.compile(r"(R|C|ESD|TP)\d")

def assign_blocks(sheets, nets, power, blocks):
    of = {r: b["id"] for b in blocks for r in b["parts"]}
    missing = [r for r in of if not any(p["r"] == r for S in sheets for p in S["parts"])]
    if missing: print("blocks name parts that are not drawn:", missing)
    refs = {p["r"] for S in sheets for p in S["parts"] if "pwr" not in p and p.get("role") != "mechanical"}
    on = defaultdict(set)
    for n, nodes in nets.items():
        for ref, _, _ in nodes: on[ref].add(n)
    outside = {b["id"] for b in blocks if b.get("board")}
    wire = defaultdict(set); spot = {}
    for si, S in enumerate(sheets):
        at = ends(S)
        for _, pts in components(S["wires"], range(len(S["wires"])), list(at)):
            here = {S["parts"][i]["r"] for p in pts for k, i in at.get(p, []) if k == "pin" and i >= 0}
            for r in here: wire[r] |= here
        for p in S["parts"]: spot.setdefault(p["r"], (si, (p["b"][0] + p["b"][2]) / 2, (p["b"][1] + p["b"][3]) / 2))
    # a filter belongs to the connector it protects; then whatever shares a signal, then a wire, then the nearest part
    for r in sorted(refs - set(of)):
        if re.match(r"FB\d", r):
            c = Counter(of[x] for n in on[r] - power for x, _, _ in nets[n] if of.get(x) in outside)
            if c: of[r] = c.most_common(1)[0][0]
    for how in ("signal", "wire"):
        while True:
            new = {}
            for r in sorted(refs - set(of)):
                pool = [x for n in on[r] - power for x, _, _ in nets[n]] if how == "signal" else wire[r]
                near = [x for x in set(pool) if x in of]
                if not near: continue
                # same sheet counts most, then the nearest: a resistor between two blocks stays where it is drawn
                d = lambda x: (spot[x][0] != spot[r][0], math.dist(spot[x][1:], spot[r][1:]))
                new[r] = of[min(near, key=d)]
            if not new: break
            of.update(new)
    for r in sorted(refs - set(of)): of[r] = of[min((x for x in of if x in spot and spot[x][0] == spot[r][0]), key=lambda x: math.dist(spot[x][1:], spot[r][1:]))]
    for S in sheets:
        for p in S["parts"]:
            if p["r"] in of: p["blk"] = of[p["r"]]
    n = Counter(of[r] for r in refs)
    print(f"blocks: {len(refs)}/{len(refs)} parts in {len(n)} blocks:", ", ".join(f"{k} {v}" for k, v in n.items()))
    return of

def lift(S, blk, meta, name_of, gnd, power_idx):
    """this block's part of a sheet: its parts, the wires between them, and a name wherever a wire left the block"""
    at = ends(S)
    out = {"parts": [copy.deepcopy(p) for p in S["parts"] if p.get("blk") == blk], "wires": [], "junctions": [], "nc": [], "labels": [], "sheets": []}
    if not out["parts"]: return out
    pin_pts = {Q(p[0], p[1]) for part in out["parts"] for p in part["p"] if p[8] != -1}
    out["nc"] = [n for n in S["nc"] if Q(*n) in pin_pts]
    W = S["wires"]
    for ws, pts in components(W, range(len(W)), list(at)):
        things = [(p, k, i) for p in pts for k, i in at.get(p, [])]
        blk_at = lambda k, i: S["parts"][i].get("blk") if k == "pin" and i >= 0 else None
        mine = {p for p, k, i in things if blk_at(k, i) == blk}
        if not mine: continue
        others = {p for p, k, i in things if k == "pin" and blk_at(k, i) != blk}
        dist = {}                                                      # distance along the wires to my pins and to the others'
        for tag, src in (("m", mine), ("o", others - mine)):
            d = {p: 0.0 for p in src}; todo = list(src)
            while todo:
                a = todo.pop(0)
                for i in ws:
                    u, v = Q(W[i][0], W[i][1]), Q(W[i][2], W[i][3])
                    if a not in (u, v): continue
                    b = v if a == u else u; nd = d[a] + math.dist(u, v)
                    if nd < d.get(b, 1e18) - 1e-6: d[b] = nd; todo.append(b)
            dist[tag] = d
        names = [(p, k, i) for p, k, i in things if k != "pin" and dist["m"].get(p, 1e18) <= dist["o"].get(p, 1e18)]
        keep, stop = set(ws), mine | {p for p, _, _ in names}
        while True:
            deg = Counter(e for i in keep for e in (Q(W[i][0], W[i][1]), Q(W[i][2], W[i][3])))
            gone = {i for i in keep if any(deg[e] == 1 and e not in stop for e in (Q(W[i][0], W[i][1]), Q(W[i][2], W[i][3])))}
            if not gone: break
            keep -= gone
        out["wires"] += [list(W[i][:5]) for i in sorted(keep)]
        seen = set()
        for p, k, i in names:
            if (k, i) in seen: continue
            seen.add((k, i))
            if k == "label": out["labels"].append(copy.deepcopy(S["labels"][i]))
            else: out["parts"].append(copy.deepcopy(S["parts"][i]))
        if names or not others: continue
        # the wire went on to another block: end it in its name, where and in the direction it left
        net = next((q[4] for p in out["parts"] for q in p["p"] if Q(q[0], q[1]) in mine and q[4] >= 0), -1)
        if net < 0: continue
        cut = []
        for i in ws - keep:
            u, v = Q(W[i][0], W[i][1]), Q(W[i][2], W[i][3])
            for a, b in ((u, v), (v, u)):
                if a in mine or any(a in (Q(W[j][0], W[j][1]), Q(W[j][2], W[j][3])) for j in keep):
                    cut.append((a, ((b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1]))))
        if cut: a, d = min(cut, key=lambda c: (c[1][0] == 0, c[0]))
        else:
            q = next(q for p in out["parts"] for q in p["p"] if Q(q[0], q[1]) in mine)
            a = Q(q[0], q[1]); dx, dy = q[0] - q[5], q[1] - q[6]; d = ((dx > .01) - (dx < -.01), (dy > .01) - (dy < -.01))
        x, y = a[0] / 100, a[1] / 100
        if net in power_idx:
            out["parts"].append({"r": "#PWR?", "u": 1, "b": [x, y, x, y], "g": [], "t": [], "pwr": name_of(net), "gnd": net == gnd, "dir": [d[0], d[1]] if d != (0, 0) else [0, 1],
                                 "p": [[x, y, "", "", net, x, y, 0, 0]]})
        else:
            # no further than the next line
            clear = lambda f: not any(w[4] != net and min(w[0], w[2]) - .1 <= f[0] <= max(w[0], w[2]) + .1 and min(w[1], w[3]) - .1 <= f[1] <= max(w[1], w[3]) + .1 for w in W)
            far = next((f for f in ([x + d[0] * k * U, y + d[1] * k * U] for k in (2, 1.5, 1)) if clear(f)), [x + d[0] * 2 * U, y + d[1] * 2 * U])
            if d != (0, 0): out["wires"].append([x, y, *far, net])
            else: far = [x, y]
            other = next((S["parts"][i]["r"] for p, k, i in things if k == "pin" and i >= 0 and blk_at(k, i) != blk), "")
            out["labels"].append({"s": name_of(net) or "to " + other, "x": far[0], "y": far[1], "n": net, "z": 1.27, "kind": "l", "a": 90 if d[1] else 0, "h": -1, "v": 1})
    live = defaultdict(int)
    for w in out["wires"]: live[Q(w[0], w[1])] += 1; live[Q(w[2], w[3])] += 1
    for p in out["parts"]:
        for q in p["p"]:
            if q[8] != -1: live[Q(q[0], q[1])] += 1
    out["junctions"] = [list(j[:3]) for j in S["junctions"] if live[Q(j[0], j[1])] >= 3]
    return out

def pieces(A, name_of):
    """the separate drawings a block consists of, each with the room it needs (names included)"""
    items = [("parts", p, {Q(q[0], q[1]) for q in p["p"]}) for p in A["parts"]] + [("wires", w, {Q(w[0], w[1]), Q(w[2], w[3])}) for w in A["wires"]] \
          + [("labels", L, {Q(L["x"], L["y"])}) for L in A["labels"]]
    up = list(range(len(items))); first = {}
    def find(i):
        while up[i] != i: up[i] = up[up[i]]; i = up[i]
        return i
    for i, (_, _, pts) in enumerate(items):
        for p in pts: up[find(i)] = find(first.setdefault(p, i))
    out = defaultdict(lambda: {"parts": [], "wires": [], "labels": [], "junctions": [], "nc": [], "pts": set()})
    for i, (k, o, pts) in enumerate(items): out[find(i)][k].append(o); out[find(i)]["pts"] |= pts
    for P in out.values():
        P["junctions"] = [j for j in A["junctions"] if Q(j[0], j[1]) in P["pts"]]; P["nc"] = [list(n) for n in A["nc"] if Q(*n) in P["pts"]]
        xs, ys = [], []
        for p in P["parts"]:
            pad = 6 if "pwr" in p else 4
            xs += [p["b"][0] - pad, p["b"][2] + pad]; ys += [p["b"][1] - (13 if p.get("k") == "box" else pad), p["b"][3] + pad]
        for w in P["wires"]: xs += [w[0] - 1, w[2] + 1]; ys += [w[1] - 1, w[3] + 1]
        for L in P["labels"]:
            room = 0.95 * len(name_of(L["n"]) or L["s"]) + 2
            ends_ = [w for w in P["wires"] if Q(L["x"], L["y"]) in (Q(w[0], w[1]), Q(w[2], w[3]))]
            dx = 0
            if ends_:
                w = ends_[0]; ox = w[2] if Q(w[0], w[1]) == Q(L["x"], L["y"]) else w[0]; dx = (L["x"] > ox + .01) - (L["x"] < ox - .01)
            xs += [L["x"] - (room if dx <= 0 else 1), L["x"] + (room if dx >= 0 else 1)]; ys += [L["y"] - 2, L["y"] + 2]
        P["bb"] = [min(xs), min(ys), max(xs), max(ys)]
    return list(out.values())

def pack(ps, gap=5, shape=1.5):
    """put the drawings of a block side by side in rows, biggest first"""
    ps.sort(key=lambda P: -(P["bb"][3] - P["bb"][1]) * 1000 - (P["bb"][2] - P["bb"][0]))
    wide = max(max(P["bb"][2] - P["bb"][0] for P in ps), math.sqrt(sum((P["bb"][2] - P["bb"][0] + gap) * (P["bb"][3] - P["bb"][1] + gap) for P in ps) * shape))
    rows = []                                                          # [x used, y, height]
    total = 0
    for P in ps:
        w, h = P["bb"][2] - P["bb"][0], P["bb"][3] - P["bb"][1]
        row = next((r for r in rows if r[0] + w <= wide + .1 and h <= r[2] + .1), None)
        if not row: row = [0, total, h]; rows.append(row); total += h + gap
        # on the same 2.54 mm grid as before, so lines keep lining up
        dx, dy = (round((row[0] - P["bb"][0]) / U) * U, round((row[1] - P["bb"][1]) / U) * U); row[0] += w + gap
        for p in P["parts"]: translate(p, dx, dy)
        for w_ in P["wires"]: w_[0] += dx; w_[2] += dx; w_[1] += dy; w_[3] += dy
        for L in P["labels"]: move_label(L, dx, dy)
        for j in P["junctions"] + P["nc"]: j[0] += dx; j[1] += dy
        P["bb"] = [P["bb"][0] + dx, P["bb"][1] + dy, P["bb"][2] + dx, P["bb"][3] + dy]

def signals(nets, of, power, meta, net_names, conf):
    """nets that are one signal (a filter or series resistor in between), and the blocks each reaches"""
    short = {n: m[0] for n, m in zip(net_names, meta["nets"])}; group = {n: m[1] for n, m in zip(net_names, meta["nets"])}
    up = {n: n for n in nets}
    def find(n):
        while up[n] != n: n = up[n]
        return n
    on = defaultdict(set)
    for n, nodes in nets.items():
        for r, _, _ in nodes: on[r].add(n)
    kind = {n: group[n] if short.get(n) else None for n in nets}       # two named signals of different kinds stay two signals
    for r, ns in sorted(on.items()):                                   # a signal carries on through a filter or series resistor, audio through a capacitor
        if len(ns) != 2 or ns & power or not re.match(r"(R|FB|L|C)\d", r): continue
        a, b = sorted(find(n) for n in ns)
        if r[0] == "C" and "audio" not in {meta["groups"][kind[x]][1] for x in (a, b) if kind[x] is not None}: continue
        if a != b and (kind[a] is None or kind[b] is None or kind[a] == kind[b]): up[a] = b; kind[b] = kind[a] if kind[b] is None else kind[b]
    group_of, blocks_on = defaultdict(list), defaultdict(set)
    for n, nodes in nets.items():
        key = n if n in power else find(n)
        group_of[key].append(n)
        for r, _, _ in nodes:
            if r in of and (r in conf["RAIL_THROUGH"] or not SMALL.match(r)) and not (n not in power and re.match(r"FB\d", r)): blocks_on[key].add(of[r])
    return group_of, blocks_on, short, group

def build_circuits(sheets, meta, net_names, power, conf):
    """the circuit of each block of the diagram as KiCad draws it, for variant C: its main part first, the rest beside or below it"""
    idx = {n: i for i, n in enumerate(net_names)}; power_idx = {idx[n] for n in power}; gnd = idx["GND"]
    name_of = lambda n: meta["nets"][n][0]
    out, got = [], Counter()
    for d in conf["DIAGRAM"]:
        subs = []
        for b in d["blocks"]:
            ps = [P for S in sheets for A in [lift(S, b, meta, name_of, gnd, power_idx)] if A["parts"] for P in pieces(A, name_of)]
            pack(ps); subs.append([ps, [f(P["bb"][i] for P in ps) for i, f in enumerate((min, min, max, max))]])
        subs.sort(key=lambda s: not any(p["r"] == d["main"] for P in s[0] for p in P["parts"]))
        def move(ps, b, x, y):
            dx, dy = round((x - b[0]) / U) * U, round((y - b[1]) / U) * U
            for P in ps:
                for p in P["parts"]: translate(p, dx, dy)
                for w in P["wires"]: w[0] += dx; w[2] += dx; w[1] += dy; w[3] += dy
                for L in P["labels"]: move_label(L, dx, dy)
                for j in P["junctions"] + P["nc"]: j[0] += dx; j[1] += dy
                P["bb"] = [P["bb"][0] + dx, P["bb"][1] + dy, P["bb"][2] + dx, P["bb"][3] + dy]
        x0, y0, x1, y1 = subs[0][1]; beside = (x1 - x0) < 1.6 * (y1 - y0); x, y, wide = (x1 + 14, y0 + 8, 0) if beside else (x0, y1 + 16, 0)
        for ps, b in subs[1:]:                                         # beside it when it is narrow, else in a row below; with room for a name
            if beside and y > y0 + 8 and y + b[3] - b[1] > y1 + 12: x, y, wide = x + wide + 14, y0 + 8, 0
            move(ps, b, x, y)
            if beside: y += b[3] - b[1] + 20; wide = max(wide, b[2] - b[0])
            else: x += b[2] - b[0] + 24
        ps = [P for s in subs for P in s[0]]
        A = {"name": d["id"], "title": d["title"], "main": d["main"], "board": int(bool(d.get("board"))), "file": "", "path": "", "sheets": [], **{k: [o for P in ps for o in P[k]] for k in ("parts", "wires", "junctions", "nc", "labels")}}
        A["bb"] = [round(f(P["bb"][i] for P in ps) + (-4, -10, 4, 4)[i], 2) for i, f in enumerate((min, min, max, max))]
        levels(A, power_idx, gnd); A["ox"], A["oy"] = -A["bb"][0], sum(B["bb"][3] - B["bb"][1] + 60 for B in out) - A["bb"][1]
        out.append(A); got.update((p["blk"], p["r"]) for p in A["parts"] if "pwr" not in p)
    assert got == Counter((p["blk"], p["r"]) for S in sheets for p in S["parts"] if p.get("blk")), "a part got lost"
    print("circuits:", ", ".join(f"{A['name']} {A['bb'][2] - A['bb'][0]:.0f}×{A['bb'][3] - A['bb'][1]:.0f}" for A in out))
    return {"areas": out}
