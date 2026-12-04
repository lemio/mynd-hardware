"""The block diagram that opens into the schematic (variant B).

Its shape is Teufel's own: the top page of the Main schematic, with the charger, microcontroller, USB and audio detection as
a spine, and the other boards left and right of it. annotations.py (DIAGRAM) says where each block sits. Its main chip grows
into the block when zooming out. Every wire between two blocks is kept, in bundles by kind, on one route per pair of blocks
with as few bends as possible, and it goes on inside the block to the pin it belongs to:
  redraw()   the microcontroller and the connectors: a symbol whose pins sit where the lines arrive, as on Teufel's top page
  connect()  the other circuits keep their drawing; the lines find their way to the name they belong to
"""
import copy, heapq, itertools, re
from collections import Counter, defaultdict, deque
from compact import compact
from blocks import SMALL, lift, pieces, pack, signals
from roles import levels
from overview import overview
from simplify import Q, U, translate, move_label

CELL = 16 * U                        # mm: the grid of the diagram as a whole; blocks on its lines, connections on those or halfway
PITCH, G = U, U / 2                  # mm between two wires of a bundle when it is spread out; the grid

def spread(ws):
    """the place of each wire in its bundle, in mm from the middle: wires of one kind together, some room between the kinds,
    and beside a wire with a pull-up for the resistor"""
    at = [0]
    for a, b in zip(ws, ws[1:]): at.append(at[-1] + max(1 if a["t"] == b["t"] else 3, 3 if b.get("pu") else 1) * PITCH)
    return [round(v - at[-1] / 2, 3) for v in at]

def wires(nets, of, power, meta, net_names, conf):
    """every wire between two blocks: {(a, b): [(group, kind, power, name, nets)]} (not the supplies that nearly every block has)"""
    group_of, blocks_on, short, group = signals(nets, of, power, meta, net_names, conf)
    idx = {n: i for i, n in enumerate(net_names)}; home = {b: d["id"] for d in conf["DIAGRAM"] for b in d["blocks"]}
    out, order = defaultdict(list), {d["id"]: i for i, d in enumerate(conf["DIAGRAM"])}
    for key, bs in blocks_on.items():
        s = short.get(key, ""); bs = {home[b] for b in bs}
        if len(bs) < 2 or s == "GND": continue
        ns = sorted(idx[n] for n in group_of[key])
        if key in power and s not in conf["RAIL_AS_SIGNAL"]:
            src, label, as_tag = conf["RAILS_FROM"][s]; src = home[src]
            for b in bs - {src}:
                if not as_tag: out[(src, b)].append((group[key], label, 1, s, ns))
            continue
        named = sorted((n for n in group_of[key] if short[n]), key=lambda n: (len(short[n]), short[n]))
        g = Counter(group[n] for n in named).most_common(1)[0][0] if named else len(meta["groups"]) - 1
        name = short[named[0]] if named else ""
        kind = next((k for rx, k in conf["BUNDLES"] if re.search(rx, name)), conf["LINE_NAMES"].get(meta["groups"][g][1], ""))
        hub = conf["WIRE_HUB"].get(kind) or ("mcu" if "mcu" in bs else min(bs, key=lambda b: order[b]))
        for b in sorted(bs - {hub}):                                   # by the name it has at that block
            there = [n for n in named if any(home.get(of.get(r)) == b and not SMALL.match(r) for r, _, _ in nets[n])]
            out[(hub, b)].append((g, kind, 0, short[there[0]] if there else name, ns))
    return out

def route(boxes, doors, lanes, aim):
    """one route per pair of blocks: straight where it can be, else with one bend, never through a block, clear of the others.
    doors: the part of a block's outline where lines may arrive"""
    pairs = {(l["a"], l["b"]): l for l in lanes}; half = {k: (spread(l["w"])[-1] if l["packed"] else 2 * PITCH * (len({w["t"] for w in l["w"]}) - 1)) + 2.5 for k, l in pairs.items()}
    def hits(x0, y0, x1, y1, h, skip):
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        x0, x1, y0, y1 = (x0 - h, x1 + h, y0, y1) if y1 > y0 else (x0, x1, y0 - h, y1 + h)
        return any(x0 < B[2] + 4 and x1 > B[0] - 4 and y0 < B[3] + 4 and y1 > B[1] - 4 for n, B in boxes.items() if n not in skip)
    def steps(lo, hi, h):
        g = CELL / 2; return [i * g for i in range(math_ceil((lo + h) / g), int((hi - h) // g) + 1)]
    mid = lambda v, lo, hi, want=None: abs(v - (lo + hi) / 2) * .12 if want is None else abs(v - want) * .3               # rather in the middle of a side than at its end
    cand = {}
    for k in pairs:
        (a, b), h = k, half[k]; A, B, dA, dB = boxes[a], boxes[b], doors[a], doors[b]; out = []
        for d in (0, 1):                                               # straight: across (d = 1: down) where the two face each other
            o = 1 - d; lo, hi = max(dA[o], dB[o]), min(dA[o + 2], dB[o + 2])
            f, t = (A[d + 2], B[d]) if A[d + 2] <= B[d] else (A[d], B[d + 2])
            if A[d + 2] <= B[d] or B[d + 2] <= A[d]:
                for v in steps(lo, hi, h):
                    P = [(f, v), (t, v)] if d == 0 else [(v, f), (v, t)]
                    if not hits(*P[0], *P[1], h, k): out.append((P, mid(v, dA[o], dA[o + 2], aim.get((a, b, o))) + mid(v, dB[o], dB[o + 2], aim.get((b, a, o)))))
        if not out:
            for C, D, c, d, dC, dD, rev in ((A, B, a, b, dA, dB, 0), (B, A, b, a, dB, dA, 1)):      # one bend: out of C sideways, into D from above or below
                for y, x in itertools.product(steps(dC[1], dC[3], h), steps(dD[0], dD[2], h)):
                    sx = C[2] if x > C[2] + h else C[0] if x < C[0] - h else None; sy = D[1] if y < D[1] - h else D[3] if y > D[3] + h else None
                    if sx is None or sy is None or hits(sx, y, x, y, h, (c,)) or hits(x, y, x, sy, h, (d,)): continue
                    P = [(sx, y), (x, y), (x, sy)]
                    out.append((P[::-1] if rev else P, 60 + mid(y, dC[1], dC[3], aim.get((c, d, 1))) + mid(x, dD[0], dD[2], aim.get((d, c, 0)))))
        cand[k] = out
    segs = lambda P: list(zip(P, P[1:]))
    def clash(P, hp, Q_, hq):
        c = 0
        for (a, b), (u, v) in itertools.product(segs(P), segs(Q_)):
            h1, h2 = a[1] == b[1], u[1] == v[1]
            if h1 != h2:
                (a_, b_), (u_, v_) = ((a, b), (u, v)) if h1 else ((u, v), (a, b))
                if min(a_[0], b_[0]) < u_[0] < max(a_[0], b_[0]) and min(u_[1], v_[1]) < a_[1] < max(u_[1], v_[1]): c += 25
            i, o = (0, 1) if h1 else (1, 0)
            if h1 == h2 and abs(a[o] - u[o]) < hp + hq + 3 and max(min(a[i], b[i]), min(u[i], v[i])) < min(max(a[i], b[i]), max(u[i], v[i])) + 3: c += 2000
        return c
    length = lambda P: sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in segs(P))
    got = {}
    for turn in range(6):
        for k in sorted(pairs, key=lambda k: (len(cand[k]), -half[k])):
            if not cand[k]: continue
            rest = [(q, half[j]) for j, q in got.items() if j != k]
            got[k] = min(cand[k], key=lambda c: c[1] + length(c[0]) * .1 + sum(clash(c[0], half[k], q, hq) for q, hq in rest))[0]
    print(f"block diagram: {len(pairs)} connections, {sum(len(P) == 2 for P in got.values())} straight, {sum(len(P) == 3 for P in got.values())} with one bend;",
          "no route:", [k for k in pairs if k not in got], "too close:", [(j, k) for j, k in itertools.combinations(got, 2) if clash(got[j], half[j], got[k], half[k]) >= 2000])
    for k, l in pairs.items(): l["p"] = [list(q) for q in got[k]]

def math_ceil(v): return -int(-v // 1)

both = lambda o: o if isinstance(o, (list, tuple)) else (o, o)          # a connection with a bend has a place before and one after it

def ports(l, o):
    """where a wire o mm from the middle of a connection meets its two blocks, and the way into the block (as beside() in morph.js)"""
    P = l["p"]; out = []; s = lambda v: (v > 0) - (v < 0)
    for a, b, e, f, o in ((P[0], P[1], P[0], P[1], both(o)[0]), (P[-2], P[-1], P[-1], P[-2], both(o)[1])):
        x, y = (e[0], e[1] + o * s(b[0] - a[0])) if a[1] == b[1] else (e[0] - o * s(b[1] - a[1]), e[1])
        out.append((round(x, 3), round(y, 3), s(e[0] - f[0]), s(e[1] - f[1])))
    return out

def beside(P, o):
    """the course of that wire"""
    L = []; s = lambda v: (v > 0) - (v < 0)
    for a, b, o in zip(P, P[1:], both(o)): L.append((1, a[1] + o * s(b[0] - a[0])) if a[1] == b[1] else (0, a[0] - o * s(b[1] - a[1])))
    out = []
    for i, p in enumerate(P):
        u, v = L[max(0, i - 1)], L[min(len(L) - 1, i)]
        out.append(((p[0], u[1]) if u[0] else (u[1], p[1])) if i in (0, len(P) - 1) else (v[1], u[1]) if u[0] else (u[1], v[1]))
    return out

def slots(l, e, lanes, boxes, doors):
    """where a wire of this connection may run, seen from everything else on the way"""
    strips = []
    for m in lanes:
        if m is l: continue
        for w, o in zip(m["w"], spread(m["w"])):
            P = beside(m["p"], [o if v is None else v for v in w["o"]]); strips += list(zip(P, P[1:]))
    def ok(o):
        bent = len(l["p"]) > 2; at = ((o, 0) if e == 0 else (0, o)) if bent else o; P = beside(l["p"], at); ends_ = ports(l, at)
        for n, (x, y, ix, iy) in [((l["a"], l["b"])[i], ends_[i]) for i in ((e,) if bent else (0, 1))]:
            D = doors[n]
            if not (D[1] <= y <= D[3] if ix else D[0] + (44 if iy > 0 and D[2] - D[0] > 120 and n == "mcu" else 0) <= x <= D[2]): return False       # beside the chip's name
        for a, b in [list(zip(P, P[1:]))[e]] if bent else zip(P, P[1:]):
            h = abs(a[1] - b[1]) < .01; i, j = (0, 1) if h else (1, 0); lo, hi = min(a[i], b[i]), max(a[i], b[i])
            for n, B in boxes.items():
                if n not in (l["a"], l["b"]) and lo < B[i + 2] + 4 and hi > B[i] - 4 and B[j] - 4 < a[j] < B[j + 2] + 4: return False
            for u, v in strips:
                if (abs(u[1] - v[1]) < .01) == h and abs(u[j] - a[j]) < 2 * PITCH - .1 and min(u[i], v[i]) < hi + 2 and max(u[i], v[i]) > lo - 2: return False
        return True
    return [i * G for i in range(-90, 91) if ok(i * G)]

# ---------------------------------------------------------------------
# The microcontroller and the connectors: pins where the lines arrive
# ---------------------------------------------------------------------
LEAD = U
def two_pin(part, x, y, dx, dy, first):
    """the same two-pin part lying on a line from x, y in direction dx, dy; the pin on net `first` comes first"""
    p = copy.deepcopy(part); a, b = p["p"] if p["p"][0][4] == first else p["p"][::-1]; L = 3 * U
    a[0], a[1], a[5], a[6] = x, y, x + dx * U, y + dy * U; b[0], b[1], b[5], b[6] = x + dx * L, y + dy * L, x + dx * 2 * U, y + dy * 2 * U
    xs, ys = sorted((x, x + dx * L)), sorted((y, y + dy * L)); w = 1.0
    p["b"] = [xs[0] - w * abs(dy), ys[0] - w * abs(dx), xs[1] + w * abs(dy), ys[1] + w * abs(dx)]; p["g"] = []; p["t"] = []; p["inl"] = 1
    return p, (b[0], b[1]), b[4]

def pull_ups(i, part, pins, power_idx, gnd):
    """{net: the resistor that holds it up or down}, for the pins of a block's main part (not the dividers: those set a level)"""
    on = defaultdict(list)
    for r, p in part.items():
        if r[0] != "R" or not r[1].isdigit() or len(p["p"]) != 2 or p.get("role") == "mechanical": continue
        a, b = p["p"][0][4], p["p"][1][4]
        for net, rail in ((a, b), (b, a)):
            if net >= 0 and rail in power_idx and net not in power_idx: on[net].append(r)
    users = Counter(q[4] for p in part.values() if re.match(r"R\d", p["r"]) for q in p["p"])
    up = lambda r: all(q[4] != gnd for q in part[r]["p"])
    return {n: rs[0] for n, rs in on.items() if n in pins and len(rs) == 1 and part[rs[0]].get("blk") == i and (up(rs[0]) or users[n] == 1)}

def redraw(d, sheets, arriving, ctx):
    """the block's main part with its pins where the wires arrive; what else is in the block fits around it, joined by name"""
    name_of, gnd, power_idx, of = ctx["name_of"], ctx["gnd"], ctx["power_idx"], ctx["of"]
    x0, y0, x1, y1 = [round(v / G) * G for v in d["chip"]]; B = d["box"]; box = [B[0], B[1], B[0] + B[2], B[1] + B[3]]
    main = copy.deepcopy(next(p for S in sheets for p in S["parts"] if p["r"] == d["main"]))
    A = {"parts": [main], "wires": [], "junctions": [], "nc": [], "labels": []}
    pin_text = {t[8]: t for t in main["t"] if len(t) > 8}; main["t"] = []
    main["g"] = [["P", 0.0254, 2, [x1, y0, x0, y0, x0, y1, x1, y1, x1, y0]]]; main["b"] = [x0 - LEAD, y0 - LEAD, x1 + LEAD, y1 + LEAD]
    tps = defaultdict(list); gone = {d["main"]} | set(ctx["inline"])
    on_main = {q[4] for q in main["p"]} - {-1}
    for S in sheets:
        for p in S["parts"]:
            if p.get("blk") == d["id"] and p["r"][:2] == "TP" and p["p"][0][4] in on_main: tps[p["p"][0][4]].append(p); gone.add(p["r"])
    free = defaultdict(list)                                            # net → its pins: supplies share one
    for q in main["p"]: free[q[4] if q[4] >= 0 else "nc" + q[2]].append(q)
    taken = {"l": [], "r": [], "t": [], "b": []}
    def put(qs, x, y, side):
        """pins on one spot of the outline; returns where its lead ends"""
        dx, dy = {"l": (-1, 0), "r": (1, 0), "t": (0, -1), "b": (0, 1)}[side]
        bx, by = {"l": (x0, y), "r": (x1, y), "t": (x, y0), "b": (x, y1)}[side]
        for i, q in enumerate(qs): q[0], q[1], q[5], q[6] = bx + dx * LEAD, by + dy * LEAD, bx, by; q[8] = -1 if i else len(qs) if len(qs) > 1 else 0
        t = pin_text.get(qs[0][2]) or next((pin_text[q[2]] for q in qs if q[2] in pin_text), None)
        if t: main["t"].append([t[0], bx - dx * .508, by - dy * .508, 1.27, 90 if dy else 0, -dx if dx == 0 else dx, 0, "pn", t[8]] if dx else [t[0], bx, by - dy * .508, 1.27, 90, 1 if dy < 0 else -1, 0, "pn", t[8]])
        taken[side].append(by if dx else bx); return bx + dx * LEAD, by + dy * LEAD, dx, dy
    def pull(net, px, py, dx, dy, ux, uy):
        """the pull-up of a pin, right beside it"""
        r = ctx["pull"][net]; ax, ay = px + ux * U, py + uy * U
        A["wires"].append([px, py, ax, ay, net]); A["junctions"].append([px, py, net, 0])
        part, (bx, by), rail = two_pin(ctx["part"][r], ax, ay, dx, dy, net); A["parts"].append(part); gone.add(r)
        if rail == gnd: A["parts"].append(supply(name_of(rail), rail, 1, bx, by, dx, dy))
        else: A["wires"].append([bx, by, bx + dx * G, by + dy * G, rail]); A["labels"].append(label(name_of(rail), bx + dx * G, by + dy * G, rail, dy))
    direct = named = steps_ = 0; pins_of = {n: qs for n, qs in free.items()}
    for x, y, ix, iy, w, chain, net, up in arriving:
        side = "l" if ix > 0 else "r" if ix < 0 else "t" if iy > 0 else "b"; taken[side].append(y if ix else x)
        pin_net = chain[-1][1] if chain else net
        again = pin_net not in free and pin_net in pins_of
        if again:                                                      # a bus goes to several blocks: its pin is there for each of them
            free[pin_net] = [copy.deepcopy(pins_of[pin_net][0])]; main["p"] += free[pin_net]
        if pin_net in free:                                            # straight on to its pin, through what is in series with it
            px, py, dx, dy = put(free.pop(pin_net), x, y, side); cx, cy = x, y
            runs = [(r, n) for r, n in chain]; room = abs(px - x) + abs(py - y); at = max(G, room - len(runs) * 3 * U - 6 * U - steps_ % 3 * 3 * U)        # in steps, so their values fit beside them
            if runs:
                steps_ += 1; A["wires"].append([x, y, x + ix * at, y + iy * at, net]); cx, cy = x + ix * at, y + iy * at; n0 = net
                for r, n in runs:
                    part, (cx, cy), n0 = two_pin(ctx["part"][r], cx, cy, ix, iy, n0); A["parts"].append(part)
            A["wires"].append([cx, cy, px, py, pin_net])
            spots = [U * 1.5 + i * 2 * U for i in range(len(tps[pin_net]))] if not runs else [None] * len(tps[pin_net])
            for tp, s in zip(tps.pop(pin_net, []), spots):
                p = copy.deepcopy(tp); s = s if s is not None else room - 5 * U
                tx, ty = x + ix * s, y + iy * s; p["p"][0][0], p["p"][0][1], p["p"][0][5], p["p"][0][6] = tx, ty, tx + ix * .01, ty + iy * .01
                p["b"] = [tx - 1, ty - 1, tx + 1, ty + 1]; A["parts"].append(p)
            if up and pin_net in ctx["pull"]: pull(pin_net, px, py, dx, dy, *up); taken[side] += [(y if ix else x) + (up[1] if ix else up[0]) * U * k for k in (1, 2)]
            if name_of(pin_net): A["labels"].append({**label(name_of(pin_net), px - ix * .6, py - iy * .6, pin_net, iy), "on": [-ix, -iy]})
            direct += 1
        else:                                                          # the pin is taken, or it leads elsewhere in this block: by name
            here = sorted(q for q, _, _ in ctx["nets"][net] if ctx["part"].get(q, {}).get("blk") == d["id"]); s = name_of(net) or ("to " + here[0] if here else w["s"]); far = abs((x0 if ix > 0 else x1 if ix < 0 else x) - x) + abs((y0 if iy > 0 else y1 if iy < 0 else y) - y)
            go = max(U, round((far - len(s) - 3) / G) * G); ex, ey = x + ix * go, y + iy * go
            A["wires"].append([x, y, ex, ey, net]); A["labels"].append(label(s, ex, ey, net, iy)); named += 1
    # the other pins: in the free places left and right, with their name
    rest = sorted(free.values(), key=lambda qs: (qs[0][4] in power_idx, qs[0][4] < 0, qs[0][3]))
    rest.sort(key=lambda qs: qs[0][4] not in ctx["pull"]); rows = [i * G for i in range(math_ceil((y0 + U) / G), int((y1 - U) // G) + 1, 2)]; left_ = 0
    for qs in rest:
        net = qs[0][4]; held = net in ctx["pull"]
        spot = min(((sum(abs(y - t) < 4 * U for t in taken[s]), y, s) for s in "lr" for y in rows if (not held or y > y0 + 4 * U) and all(abs(y - U * k - t) > U * .9 for t in taken[s] for k in (range(3) if held else range(1)))), default=None)
        if not spot: left_ += 1; continue
        _, y, side = spot; px, py, dx, dy = put(qs, 0, y, side); others = sorted({r for r, _, _ in ctx["nets"][net] if r != d["main"]}) if net >= 0 else []
        if net < 0 or not others: continue
        ex = px
        if held: pull(net, px, py, dx, dy, 0, -1); taken[side] += [y - U, y - 2 * U]
        for tp in tps.pop(net, []):
            p = copy.deepcopy(tp); tx = ex + dx * U * .8; ex = tx + dx * U * .8; p["p"][0][0], p["p"][0][1], p["p"][0][5], p["p"][0][6] = tx, py, tx + dx * .01, py; p["b"] = [tx - 1, py - 1, tx + 1, py + 1]; A["parts"].append(p)
        if held and not name_of(net) and not [r for r in others if r[:2] != "TP" and r != ctx["pull"][net]]: continue
        ex += dx * U; A["wires"].append([px, py, ex, py, net])
        # a single part between this pin and the rest: on the line
        real = [r for r in others if r[:2] != "TP" and r != ctx["pull"].get(net)]
        if net not in power_idx and len(real) == 1 and re.match(r"(R|FB)\d", real[0]) and real[0] not in gone and ctx["part"][real[0]].get("blk") == d["id"]:
            q, (ex, _), net = two_pin(ctx["part"][real[0]], ex, py, dx, 0, net); A["parts"].append(q); gone.add(real[0]); others = sorted({r for r, _, _ in ctx["nets"][net]} - {real[0]})
            A["wires"].append([ex, py, ex + dx * U, py, net]); ex += dx * U
        if net in power_idx: A["parts"].append(supply(name_of(net), net, net == gnd, ex, py, dx, 0))
        elif name_of(net) or others: A["labels"].append(label(name_of(net) or "to " + others[0], ex, py, net, 0))
    if left_: print(d["id"], "has no room for", left_, "pins")
    for p in A["parts"]: p.setdefault("lod", 0)
    for w in A["wires"]: w.append(0)
    for L in A["labels"]: L["lod"] = 0
    for p in A["parts"]:
        if "pwr" not in p: p["bridge"] = int(len(p["p"]) == 2 and p["lod"] > 0)
    # everything else in the block
    own = copy.deepcopy(sheets)
    for S in own:
        for p in S["parts"]:
            if p["r"] in gone: p["blk"] = "*"
    ps = []
    for S in own:
        R = lift(S, d["id"], None, name_of, gnd, power_idx)
        if R["parts"]: ps += [P for P in pieces(R, name_of) if any("pwr" not in p for p in P["parts"])]
    for b in d["blocks"][1:]:                                          # a circuit with a name of its own stays together, below its name
        own_ = [P for P in ps if Counter(of.get(p["r"]) for p in P["parts"] if "pwr" not in p).most_common(1)[0][0] == b]
        if not own_: continue
        pack(own_, shape=1.5); ps = [P for P in ps if P not in own_]
        ps.append({k: [v for P in own_ for v in P[k]] for k in ("parts", "wires", "junctions", "nc", "labels")})
        ps[-1]["bb"] = [min(P["bb"][0] for P in own_), min(P["bb"][1] for P in own_) - 5, max(P["bb"][2] for P in own_), max(P["bb"][3] for P in own_)]
    func = {q[4]: f"{d['main']} {q[3] or q[2]}" for q in main["p"]}
    rest = {"parts": [], "wires": [], "junctions": [], "nc": [], "labels": [], "sheets": []}
    room_ = 34 if len(main["p"]) > 40 else 20
    # what may not be covered: the chip with its names, and the lines that arrive
    walls = [[x0 - room_, y0 - 9, x1 + room_, y1 + 4]] + [[min(x, x0 if ix > 0 else x1 if ix < 0 else x) - 1.5, min(y, y0 if iy > 0 else y1 if iy < 0 else y) - 1.5, max(x, x0 if ix > 0 else x1 if ix < 0 else x) + 1.5, max(y, y0 if iy > 0 else y1 if iy < 0 else y) + 1.5] for x, y, ix, iy, *_ in arriving]
    lost = fit(ps, walls, box)
    for P in ps:
        for L in P["labels"]:
            if L["s"].startswith("to ") and L["n"] in func: L["s"] = func[L["n"]]
        for k in ("parts", "wires", "junctions", "nc", "labels"): rest[k] += P[k]
    levels(rest, power_idx, gnd)
    for k in ("parts", "wires", "junctions", "nc", "labels"): A[k] += rest[k]
    A["boxes"] = rest["boxes"]; A["sheets"] = []
    print(f"  {d['id']}: {direct} lines straight on to their pin, {named} by name" + (f"; NO ROOM for {lost} pieces" if lost else ""))
    return A

def label(s, x, y, n, vertical, h=-1): return {"s": s, "x": x, "y": y, "n": n, "z": 1.27, "kind": "l", "a": 90 if vertical else 0, "h": h, "v": 1}
def supply(s, n, ground, x, y, dx, dy): return {"r": "#PWR?", "u": 1, "b": [x, y, x, y], "g": [], "t": [], "pwr": s, "gnd": ground, "dir": [dx, dy], "p": [[x, y, "", "", n, x, y, 0, 0]], "lod": 0}

# ---------------------------------------------------------------------
# The other circuits: the lines find their way to the name they belong to
# ---------------------------------------------------------------------
def mirror(P):
    """a piece of drawing seen from the other side, for when its lines arrive from there"""
    c = round((P["bb"][0] + P["bb"][2]) / U) * U
    for p in P["parts"]:
        p["b"] = [c - p["b"][2], p["b"][1], c - p["b"][0], p["b"][3]]
        for q in p["p"]: q[0], q[5] = c - q[0], c - q[5]
        for g in p["g"]: g[3] = c - g[3] if g[0] == "C" else [c - v if i % 2 == 0 else v for i, v in enumerate(g[3])]
        for t in p["t"]:
            t[1] = c - t[1]
            if not t[4]: t[5] = -t[5]
        if "dir" in p: p["dir"] = [-p["dir"][0], p["dir"][1]]
    for w in P["wires"]: w[0], w[2] = c - w[0], c - w[2]
    for L in P["labels"]: L["x"] = c - L["x"]; L["h"] = -L["h"]
    for q in P["junctions"] + P["nc"]: q[0] = c - q[0]
    P["bb"] = [c - P["bb"][2], P["bb"][1], c - P["bb"][0], P["bb"][3]]

def shift(P, dx, dy):
    for p in P["parts"]: translate(p, dx, dy)
    for v in P["wires"]: v[0] += dx; v[2] += dx; v[1] += dy; v[3] += dy
    for L in P["labels"]: move_label(L, dx, dy)
    for j in P["junctions"] + P["nc"]: j[0] += dx; j[1] += dy
    P["bb"] = [P["bb"][0] + dx, P["bb"][1] + dy, P["bb"][2] + dx, P["bb"][3] + dy]

def on_grid(P):
    q = next(q for p in P["parts"] for q in p["p"]); shift(P, round(q[0] / U) * U - q[0], round(q[1] / U) * U - q[1])

def put_aside(S, ref, others, name_of):
    """a part that is not fitted makes room on its lines for the parts that take its place; it is drawn apart, by name"""
    part = next((p for p in S["parts"] if p["r"] == ref), None)
    if not part: return
    for r in others:
        p = next(p for p in S["parts"] if p["r"] == r); a, b = p["p"]; old = {Q(a[0], a[1]), Q(b[0], b[1])}
        u, v = (next(q for q in part["p"] if q[4] == e[4]) for e in (a, b)); dx, dy = u[0] - a[0], u[1] - a[1]; translate(p, dx, dy)
        S["wires"] = [w for w in S["wires"] if Q(w[0], w[1]) not in old and Q(w[2], w[3]) not in old] + [[b[0], b[1], v[0], v[1], b[4], 0]]
    pins = {Q(q[0], q[1]) for p in S["parts"] if p is not part for q in p["p"]} | {Q(L["x"], L["y"]) for L in S["labels"]}
    nets = {q[4] for q in part["p"]}
    while True:                                                        # what led to their old place
        deg = Counter(e for w in S["wires"] for e in (Q(w[0], w[1]), Q(w[2], w[3])))
        keep = [w for w in S["wires"] if w[4] not in nets or all(deg[e] > 1 or e in pins for e in (Q(w[0], w[1]), Q(w[2], w[3])))]
        if len(keep) == len(S["wires"]): break
        S["wires"] = keep
    S["junctions"] = [j for j in S["junctions"] if j[2] not in nets or sum(Q(j[0], j[1]) in (Q(w[0], w[1]), Q(w[2], w[3])) for w in S["wires"]) + (Q(j[0], j[1]) in pins) > 2]
    translate(part, 0, 400 * U)
    for q in part["p"]:
        d = 1 if q[0] > q[5] else -1; S["wires"].append([q[0], q[1], q[0] + d * U, q[1], q[4], 0]); S["labels"].append({**label(name_of(q[4]), q[0] + d * U, q[1], q[4], 0), "lod": part["lod"], "apart": 1})

def along(P):
    """every grid point on the wires of a piece"""
    for w in P["wires"]:
        n = max(1, round((abs(w[0] - w[2]) + abs(w[1] - w[3])) / G))
        for t in range(n + 1): yield (w[0] + (w[2] - w[0]) * t / n, w[1] + (w[3] - w[1]) * t / n)
    for p in P["parts"]:
        if "pwr" in p: yield tuple(p["p"][0][:2])

def fit(ps, walls, box):
    """each piece in the first free spot of the block; how many found none"""
    ps.sort(key=lambda P: -(P["bb"][2] - P["bb"][0]) * (P["bb"][3] - P["bb"][1])); lost = 0
    for P in ps:
        w, h = P["bb"][2] - P["bb"][0], P["bb"][3] - P["bb"][1]; spot = None; y = box[1] + 4
        while y + h < box[3] - 2 and not spot:
            x = box[0] + 4
            while x + w < box[2] - 2:
                hit = next((b for b in walls if x < b[2] + 3 and x + w > b[0] - 3 and y < b[3] + 3 and y + h > b[1] - 3), None)
                if not hit: spot = (x, y); break
                x = hit[2] + 3.01
            y += U
        if not spot: print("    no room for", round(w), "x", round(h), [p["r"] for p in P["parts"] if "pwr" not in p][:4])
        if not spot: lost += 1; spot = (box[2] + 20, box[1] + lost * 20)
        q = next(q for p in P["parts"] for q in p["p"]); dx, dy = spot[0] - P["bb"][0], spot[1] - P["bb"][1]
        shift(P, round((q[0] + dx) / G) * G - q[0], round((q[1] + dy) / G) * G - q[1]); walls.append(list(P["bb"]))
    return lost

def connect(A, d, todo_, name_of):
    """each line from its place in the circuit straight out of the block, or by name when there is no simple way.
    todo_: (lane, its end, wire, net, free places)"""
    x0, y0, w, h = d["box"]; X0, Y0 = math_ceil(x0 / G), math_ceil(y0 / G); NX, NY = int((x0 + w) // G) - X0, int((y0 + h) // G) - Y0
    C = lambda x, y: (round((x + A["ox"]) / G) - X0, round((y + A["oy"]) / G) - Y0)
    W = lambda c: ((c[0] + X0) * G - A["ox"], (c[1] + Y0) * G - A["oy"])
    block, cost, across, goals = set(), {}, {}, defaultdict(dict)      # cells in a part; dear cells; wires by cell: 0 across, 1 down, 2 a bend or end; where a net can be joined
    def cells(b, pad=0):
        (i0, j0), (i1, j1) = C(b[0] - pad, b[1] - pad), C(b[2] + pad, b[3] + pad)
        return ((i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1))
    pins = {C(q[0], q[1]) for p in A["parts"] for q in p["p"] if "pwr" not in p}
    for p in A["parts"]:
        if "pwr" in p:
            x, y = p["p"][0][:2]; dx, dy = p["dir"]
            for c in cells([min(x, x + dx * 3) - 2, min(y, y + dy * 3) - 1, max(x, x + dx * 3) + 2, max(y, y + dy * 3) + 1]): cost[c] = 6
            continue
        block.update(cells(p["b"], .3))
        if p.get("k") == "box":
            for c in cells([p["b"][0], p["b"][1] - 8, p["b"][0] + 24, p["b"][1]]): cost[c] = 8
        else:
            for c in cells([p["b"][0] - 4, p["b"][1] - 3, p["b"][2] + 5, p["b"][3] + 3]): cost[c] = max(cost.get(c, 0), 3)
    def lay(a, b, net):
        if a == b: across.setdefault(a, {})[net] = 2; return
        k = 0 if a[1] == b[1] else 1; n = max(abs(a[0] - b[0]), abs(a[1] - b[1])); dx, dy = (b[0] - a[0]) / n, (b[1] - a[1]) / n
        for t in range(n + 1):
            c = (round(a[0] + dx * t), round(a[1] + dy * t)); end = t in (0, n); m = across.setdefault(c, {}); m[net] = 2 if end or m.get(net, k) != k else k
            fresh.add(c)
            if a[0] == b[0] or a[1] == b[1]: goals[net][c] = 0 if c not in pins else 30
            for e in ((c[0], c[1] + 1), (c[0], c[1] - 1)) if k == 0 else ((c[0] + 1, c[1]), (c[0] - 1, c[1])): close[k].add(e)
    close, fresh = (set(), set()), set()
    apart = {Q(L["x"], L["y"]) for L in A["labels"] if L.get("apart")}
    for v in A["wires"]:
        if Q(v[0], v[1]) not in apart and Q(v[2], v[3]) not in apart: lay(C(v[0], v[1]), C(v[2], v[3]), v[4])
    for p in A["parts"]:
        if "pwr" in p: goals[p["p"][0][4]][C(*p["p"][0][:2])] = 0
    for L in A["labels"]:
        if not L.get("apart"): goals[L["n"]][C(L["x"], L["y"])] = -6
        s = 1.0 * len(name_of(L["n"]) or L["s"]); left = any(Q(L["x"], L["y"]) == Q(v[0], v[1]) and v[2] > v[0] + .1 or Q(L["x"], L["y"]) == Q(v[2], v[3]) and v[0] > v[2] + .1 for v in A["wires"])
        for c in cells([L["x"] - (s if left else 0), L["y"] - .6, L["x"] + (0 if left else s), L["y"] + .6]): cost[c] = max(cost.get(c, 0), 1.5)
    core = {C(*q) for q in A["core"]}
    for n, g in goals.items():
        mine = {c: v for c, v in g.items() if c in core}
        ref = d.get("tap", {}).get(name_of(n)); pin = next((C(*q[:2]) for p in A["parts"] if p["r"] == ref for q in p["p"] if q[4] == n), None)
        if pin: mine = {c: v for c, v in g.items() if abs(c[0] - pin[0]) < 30 and abs(c[1] - pin[1]) < 14}       # where this supply comes out
        if mine: goals[n] = mine
    dirs = [(1, 0), (0, 1), (-1, 0), (0, -1)]; direct = named = bends = 0
    def search(l, e, w, net, free):
        goal = goals.get(net, {}); best, prev, todo = {}, {}, []
        if not goal: return None
        gx0, gx1, gy0, gy1 = min(c[0] for c in goal), max(c[0] for c in goal), min(c[1] for c in goal), max(c[1] for c in goal)
        far = lambda c: max(gx0 - c[0], 0, c[0] - gx1) + max(gy0 - c[1], 0, c[1] - gy1)
        for o in free:
            x, y, ix, iy = ports(l, o)[e]; c = (round(x / G) - X0 + ix, round(y / G) - Y0 + iy)
            if c in block or c in across: continue
            s = (*c, dirs.index((ix, iy))); g = abs(o) * .15
            if g < best.get(s, 1e9): best[s] = g; prev[s] = ("port", o); heapq.heappush(todo, (g + far(c) * .35, g, s))
        while todo:
            _, g, s = heapq.heappop(todo)
            if g > d.get("limit", 260): return None
            if g > best.get(s, 1e9): continue
            if s[2] == 9:
                path = [prev[s]]
                while prev[path[-1]][0] != "port": path.append(prev[path[-1]])
                return g, prev[path[-1]][1], [q[:2] for q in path[::-1]]
            if s[:2] in goal and across.get(s[:2], {}).get(net, 2) != s[2] % 2:
                t = (*s[:2], 9); n = g + 8 + goal[s[:2]]
                if n < best.get(t, 1e9): best[t] = n; prev[t] = s; heapq.heappush(todo, (n, n, t))
            for k, (dx, dy) in enumerate(dirs):
                if (k - s[2]) % 4 == 2: continue
                c = (s[0] + dx, s[1] + dy); turn = k != s[2]
                if not (1 < c[0] < NX - 1 and 1 < c[1] < NY - 1) and (turn or not (-3 < c[0] < NX + 3 and -3 < c[1] < NY + 3)) or (c in block and c not in goal): continue
                u = across.get(c, {}); mine = net in u; other = [v for n_, v in u.items() if n_ != net]
                if other and any(v != 1 - k % 2 for v in other): continue                    # another wire may be crossed, never followed or touched at its end
                if turn and any(n_ != net for n_ in across.get(s[:2], {})): continue
                n = g + .35 + (32 if turn else 0) + cost.get(c, 0) + (7 if other else 0) + (1.2 if c in close[k % 2] else 0) + (.5 if mine else 0); t = (*c, k)
                if n < best.get(t, 1e9): best[t] = n; prev[t] = s; heapq.heappush(todo, (n + far(c) * .35, n, t))
        return None
    open_ = list(todo_); taken = defaultdict(list)                     # places given away, per lane
    key = lambda l, e: (id(l), e if len(l["p"]) > 2 else 0)
    for l, e, w, net, free in todo_:
        if w["o"][e] is not None: taken[key(l, e)].append((w["o"][e], w.get("pu")))
    def give(l, e, w, o):
        if w["o"][e] is None: taken[key(l, e)].append((o, w.get("pu")))
        if len(l["p"]) > 2: w["o"][e] = o
        else: w["o"] = [o, o]
    def clear(l, e, w, free):
        if w["o"][e] is not None: return [w["o"][e]]
        return [o for o in free if all(abs(o - t) > PITCH - .1 and not (w.get("pu") and 0 < o - t < 3 * PITCH - .1) and not (pu and 0 < t - o < 3 * PITCH - .1) for t, pu in taken[key(l, e)])]
    fresh = set(); first = {k: search(l, e, w, net, clear(l, e, w, free)) for k, (l, e, w, net, free) in enumerate(open_)}
    for k in sorted(first, key=lambda k: first[k][0] if first[k] else 1e6):                # the easiest first
        l, e, w, net, free = open_[k]; f = first[k]; now = clear(l, e, w, free)
        if not f or f[0] > 60 or f[1] not in now or any(c in fresh for c in f[2]): f = search(l, e, w, net, now)
        c = f[0] if f else 0
        if not f or c > d.get("limit", 260):
            o = min(clear(l, e, w, free) or [0], key=abs); give(l, e, w, o); x, y, ix, iy = ports(l, o)[e]
            lx, ly = x - A["ox"], y - A["oy"]; ex, ey = lx + ix * 2 * U, ly + iy * 2 * U
            A["wires"].append([lx, ly, ex, ey, net, 0, 3 if ix else 12]); lay(C(lx, ly), C(ex, ey), net); A["labels"].append({**label(name_of(net) or w["s"], ex, ey, net, iy), "lod": 0}); named += 1; print("    by name:", name_of(net) or w["s"]); continue
        _, o, pts = f
        give(l, e, w, o)
        x, y, ix, iy = ports(l, o)[e]; pts = [(pts[0][0] - ix, pts[0][1] - iy)] + pts
        P = [pts[0]] + [b for a, b, c in zip(pts, pts[1:], pts[2:]) if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1])] + [pts[-1]]
        bends += len(P) - 2; end = P[-1]; was = across.get(end, {}).get(net)
        if len(P) == 2: m = ((P[0][0] + P[1][0]) // 2, (P[0][1] + P[1][1]) // 2); P = [P[0], m, m, P[1]]       # room for a bend while the block closes
        deg = sum((Q(v[0], v[1]) == Q(*W(end))) + (Q(v[2], v[3]) == Q(*W(end))) for v in A["wires"] if v[4] == net)
        if was in (0, 1) or deg > 1 or (deg and any("pwr" in p and C(*p["p"][0][:2]) == end for p in A["parts"])):
            if not any(Q(q[0], q[1]) == Q(*W(end)) for q in A["junctions"]): A["junctions"].append([*W(end), net, 0])
        for i, (a, b) in enumerate(zip(P, P[1:])):
            fix = (3 if ix else 12) if i == 0 else (1 if ix else 4) if i == 1 else 0     # the stretch up to the block's edge keeps its place (bits: which ends, in y or in x)
            (ax, ay), (bx, by) = W(a), W(b)
            if i == 0: ax, ay = x - A["ox"], y - A["oy"]
            A["wires"].append([ax, ay, bx, by, net, 0, fix])
            if a != b: lay(a, b, net)
        A["labels"] = [L for L in A["labels"] if name_of(L["n"]) or L["n"] != net or L.get("apart")]       # "to C3D" has become a line
        direct += 1
    print(f"  {d['id']}: {direct} lines on to their place in the circuit with {bends} bends, {named} by name")

def build_diagram(sheets, nets, of, power, meta, net_names, conf):
    idx = {n: i for i, n in enumerate(net_names)}; power_idx = {idx[n] for n in power}; gnd = idx["GND"]
    name_of = lambda n: meta["nets"][n][0] if n >= 0 else ""
    home = {b: d["id"] for d in conf["DIAGRAM"] for b in d["blocks"]}; D = {}
    for d in conf["DIAGRAM"]:
        x, y, w, h = [v * CELL for v in d["box"]]; D[d["id"]] = {**d, "box": [x, y, w, h], **({"chip": [round((v + (x, y)[i % 2]) / U) * U for i, v in enumerate(d["chip"])]} if "chip" in d else {})}
    sheets = copy.deepcopy(sheets)
    for S in sheets:
        for p in S["parts"]:
            if p.get("blk"): p["blk"] = home[p["blk"]]
    part = {p["r"]: p for S in sheets for p in S["parts"] if "pwr" not in p}
    W = wires(nets, of, power, meta, net_names, conf)
    boxes = {i: [d["box"][0], d["box"][1], d["box"][0] + d["box"][2], d["box"][1] + d["box"][3]] for i, d in D.items()}
    inset = lambda b: [b[0] + (b[2] - b[0]) * .05, b[1] + (b[3] - b[1]) * .08, b[2] - (b[2] - b[0]) * .05, b[3] - (b[3] - b[1]) * .08]
    lanes = {}
    for (a, b), ws in W.items():
        l = lanes.setdefault(tuple(sorted((a, b))), {"w": []}); l["a"], l["b"] = sorted((a, b))
        l["w"] += [{"g": g, "t": t, "pw": pw, "s": s, "n": ns, "to": b if pw else None} for g, t, pw, s, ns in ws]
    lanes = list(lanes.values())
    for l in lanes:
        l["packed"] = all("chip" in D[b] for b in (l["a"], l["b"]))
        for w in l["w"]: w["o"] = [None, None]
    for l in lanes: first = {t: min(v["g"] for v in l["w"] if v["t"] == t) for t in {w["t"] for w in l["w"]}}; l["w"].sort(key=lambda w: (-w["pw"], first[w["t"]], w["t"], w["s"]))
    # the circuits that keep their drawing: each piece where annotations.py puts it, the rest around them
    out = {}; as_blocks = [copy.deepcopy(S) for S in sheets]
    for S in as_blocks:
        for p in S["parts"]: p["blk"] = of.get(p["r"], "")
        for r, others in conf["ASIDE"].items(): put_aside(S, r, others, name_of)
    for i, d in D.items():
        if "chip" in d: continue
        ps = []
        for b in d["blocks"]:
            for S in as_blocks:
                A = lift(S, b, meta, name_of, gnd, power_idx)
                if A["parts"]: ps += pieces(A, name_of)
        ps = [P for P in ps if any("pwr" not in p for p in P["parts"])]; box = boxes[i]; walls = []; rest = []
        for P in ps:
            has = {p["r"] for p in P["parts"]}; spec = next((v for k, v in d["draw"].items() if k in has), None)
            if not spec: rest.append(P); continue
            if len(spec) > 2: mirror(P)
            on_grid(P); dx, dy = box[0] + spec[0] - P["bb"][0], box[1] + spec[1] - P["bb"][1]; shift(P, round(dx / U) * U, round(dy / U) * U); walls.append(list(P["bb"]))
            if P["bb"][2] > box[2] or P["bb"][3] > box[3]: print("  ", i, "sticks out:", sorted(has)[-1], [round(a - b) for a, b in zip(P["bb"], box)])
        for P in rest: on_grid(P)
        lost = fit(rest, walls, box)
        if lost: print("  ", i, "has no room for", lost, "pieces")
        A = {k: [x for P in ps for x in P[k]] for k in ("parts", "wires", "junctions", "nc", "labels")}; A["sheets"] = []; A["ox"] = A["oy"] = 0
        A["core"] = [q for P in ps if any(p["r"] == d["main"] for p in P["parts"]) for q in along(P)]
        levels(A, power_idx, gnd); out[i] = A
    # what each wire passes on its way: from a pin, through the parts in series with it, to the other block
    have = {i: {L["n"] for L in A["labels"]} | {q[4] for p in A["parts"] for q in p["p"]} for i, A in out.items()}
    for i, d in D.items():
        if "chip" in d: have[i] = {q[4] for q in part[d["main"]]["p"]} - {-1}
    near = {i: {q[4] for p in part.values() if p.get("blk") == i for q in p["p"]} - {-1} for i in D}
    pull = {i: pull_ups(i, part, {q[4] for q in part[d["main"]]["p"]}, power_idx, gnd) for i, d in D.items() if "chip" in d}
    used, pulled = set(), set()
    for l in sorted(lanes, key=lambda l: -len(l["w"])):
        for w in l["w"]:
            ns = set(w["n"]); step = defaultdict(list)
            for r in {r for n in ns for r, _, _ in nets[net_names[n]] if re.match(r"(R|FB|L|C)\d", r)}:
                m = {q[4] for q in part[r]["p"]} if r in part else set()
                if len(m) == 2 and m <= ns: a, b = m; step[a].append((r, b)); step[b].append((r, a))
            src, goal = (have[b] & ns or near[b] & ns for b in (l["a"], l["b"])); todo, prev, last = deque(sorted(src)), {n: None for n in src}, None
            while todo:
                n = todo.popleft()
                if n in goal: last = n; break
                for r, m in sorted(step[n]):
                    if m not in prev: prev[m] = (r, n); todo.append(m)
            if last is None: last = min(ns); prev[last] = None
            path, n = [], last
            while prev.get(n): path.append((prev[n][0], prev[n][1], n)); n = prev[n][1]
            path = path[::-1]                                          # [(part, net before, net after)] from a to b
            # where the line leaves one block for the other: parts in series are drawn in the block they belong to
            at = [path[0][1]] + [p[2] for p in path] if path else [last]; A_, B_ = "chip" in D[l["a"]], "chip" in D[l["b"]]
            lead = next((j for j, p in enumerate(path) if part[p[0]].get("blk") != l["a"]), len(path))
            good = [j for j in range(len(at)) if (A_ or at[j] in have[l["a"]]) and (B_ or at[j] in have[l["b"]])] or [lead]
            # a part that serves several blocks is drawn once, at the microcontroller's line to one of them
            old = [j for j, p in enumerate(path) if p[0] in used]
            if old: lead = old[-1] + 1 if l["a"] == "mcu" else old[0] if l["b"] == "mcu" else lead
            k = min(good, key=lambda j: abs(j - lead)); w["end"] = []
            for b, parts_ in ((l["a"], [(p[0], p[1]) for p in path[:k][::-1]]), (l["b"], [(p[0], p[2]) for p in path[k:]])):
                if "chip" not in D[b]: parts_ = []
                if any(r in used or part[r].get("blk") in out for r, _ in parts_): parts_ = []               # drawn elsewhere already: by name
                used |= {r for r, _ in parts_}; w["end"].append((parts_, at[k])); pin = parts_[-1][1] if parts_ else at[k]
                if pin in pull.get(b, {}) and pin in have[b] and (b, pin) not in pulled: pulled.add((b, pin)); w["pu"] = b
    doors = {i: [d["chip"][0] + 3, d["chip"][1] + 3, d["chip"][2] - 3, d["chip"][3] - 3] if "chip" in d else [boxes[i][0] + 6, boxes[i][1] + 6, boxes[i][2] - 6, boxes[i][3] - 6] for i, d in D.items()}
    aim = {}
    for l in lanes:
        for e, (b, c) in enumerate(((l["a"], l["b"]), (l["b"], l["a"]))):
            if b not in out: continue
            ns = {w["end"][e][1] for w in l["w"]}; A = out[b]; pts = [(L["x"], L["y"]) for L in A["labels"] if L["n"] in ns and not L.get("apart")] + [tuple(p["p"][0][:2]) for p in A["parts"] if "pwr" in p and p["p"][0][4] in ns]
            if len(pts) and len(l["w"]) < 4: aim[b, c, 0], aim[b, c, 1] = (sorted(q[i] for q in pts)[len(pts) // 2] for i in (0, 1))
    for i, d in D.items():
        for c, (x, y) in d.get("aim", {}).items(): aim[i, c, 0], aim[i, c, 1] = d["box"][0] + x, d["box"][1] + y
    route(boxes, doors, lanes, aim)
    for i in sorted(out, key=lambda i: [d["id"] for d in conf["DIAGRAM"] if "draw" in d].index(i)):
        todo = []
        for l in lanes:
            if i in (l["a"], l["b"]): e = int(l["b"] == i); free = slots(l, e, lanes, boxes, doors); todo += [(l, e, w, w["end"][e][1], free) for w in l["w"]]
        connect(out[i], D[i], todo, name_of)
    arriving = defaultdict(list)
    for l in lanes:
        for e in (0, 1):                                               # at a chip: side by side, in the order of the other end
            ws = [w for w in l["w"] if w["o"][e] is None]
            if ws and not l["packed"]: ws.sort(key=lambda w: w["o"][1 - e])
            for w, o in zip(ws, spread(ws) if ws else []): w["o"][e] = o
        l["w"].sort(key=lambda w: w["o"][0]); ks = sorted({w["t"] for w in l["w"]}, key=lambda t: sum(w["o"][0] for w in l["w"] if w["t"] == t) / sum(w["t"] == t for w in l["w"]))
        for w in l["w"]:
            w["k"] = round((ks.index(w["t"]) - (len(ks) - 1) / 2) * 4 * PITCH, 2)           # its place while there is one line per kind
            for e, b in enumerate((l["a"], l["b"])):
                p, q = ports(l, w["o"])[e], ports(l, [o - PITCH for o in w["o"]])[e]; side = (round((q[0] - p[0]) / PITCH), round((q[1] - p[1]) / PITCH))
                if "chip" in D[b]: arriving[b].append((*p, w, *w["end"][e], side if w.get("pu") == b else None))
        l.pop("packed")
        for w in l["w"]: w.pop("end", None); w.pop("pu", None)
    areas = []
    for i, d in D.items():
        if "chip" in d: A = redraw(d, sheets, arriving[i], {"name_of": name_of, "gnd": gnd, "power_idx": power_idx, "of": of, "pull": pull.get(i, {}), "pulled": pulled, "nets": [nets[n] for n in net_names], "inline": used, "part": part}); A["ox"] = A["oy"] = 0; A["fixed"] = 1
        else: A = out[i]; del A["core"]
        x0, y0, x1, y1 = boxes[i]
        areas.append({"name": i, "title": d["title"], "board": int(bool(d.get("board"))), "file": "", "path": "", **({"chip": d["chip"]} if "chip" in d else {}), "main": d["main"], **A, "bb": [x0 - A["ox"], y0 - A["oy"], x1 - A["ox"], y1 - A["oy"]]})
        for p in A["parts"]:
            if p["r"] in of: p["blk"] = of[p["r"]]
    want = {r for r, b in of.items() if r in part}; got = Counter(p["r"] for A in areas for p in A["parts"] if "pwr" not in p)
    print("  not drawn:", sorted(want - set(got)), "drawn twice:", sorted(r for r, c in got.items() if c > sum(p["r"] == r for S in sheets for p in S["parts"])))
    over = overview(lanes, conf); compact(areas, lanes, beside)
    return {"areas": areas, "lanes": lanes, "overview": over}
