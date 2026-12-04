"""The overview of variant C: the blocks of diagram.py in the same arrangement, with a line for every kind of signal.

Everything is on one grid: a step is the distance between two lines, so each line can be pointed at. Where the blocks are
comes from annotations.py (OVERVIEW); which side a line leaves from, and where it turns, from the route diagram.py found.
"""
import itertools

def overview(lanes, conf):
    boxes = {i: [x, y, x + w, y + h] for i, (x, y, w, h) in conf["OVERVIEW"].items()}
    L = []                                                             # a lane: its kinds, its straight runs, a track per kind in each run
    for l in lanes:
        kinds = {}
        for w in l["w"]: k = kinds.setdefault((w["t"], w["g"], w["pw"], w["to"]), {"n": [], "s": []}); k["n"] += [n for n in w["n"] if n not in k["n"]]; k["s"] += [w["s"]] * (w["s"] not in k["s"])
        runs = [int(abs(p[0] - q[0]) < .01) for p, q in zip(l["p"], l["p"][1:])]                       # 0 across, 1 down
        ends = [side(l["p"][0], l["p"][1]), side(l["p"][-1], l["p"][-2])]
        A, B = boxes[l["a"]], boxes[l["b"]]; room = []
        for e, (b, r) in enumerate(((A, runs[0]), (B, runs[-1]))): room.append((b[1 - r] + 1, b[3 - r] - 1))
        if len(runs) == 1: room = [(max(room[0][0], room[1][0]), min(room[0][1], room[1][1]))]
        assert len(runs) < 3 and all(hi - lo + 1 >= len(kinds) for lo, hi in room), (l["a"], l["b"], room, len(kinds))
        L.append({"a": l["a"], "b": l["b"], "k": [{"t": t, "g": g, "pw": pw, "to": to, **v} for (t, g, pw, to), v in kinds.items()],
                  "runs": runs, "ends": ends, "room": room, "at": [[(lo + hi - len(kinds) + 1) // 2 + j for j in range(len(kinds))] for lo, hi in room]})
    def path(l, j):
        a, b = boxes[l["a"]], boxes[l["b"]]; at = [t[j] for t in l["at"]]; sa, sb = l["ends"]
        if len(at) == 1: return [(a[sa], at[0]), (b[sb], at[0])] if l["runs"][0] == 0 else [(at[0], a[sa]), (at[0], b[sb])]
        return [(a[sa], at[0]), (at[1], at[0]), (at[1], b[sb])] if l["runs"][0] == 0 else [(at[0], a[sa]), (at[0], at[1]), (b[sb], at[1])]
    def segs(l): return [(int(p[0] == q[0]), p[0] if p[0] == q[0] else p[1], *sorted((p[1], q[1]) if p[0] == q[0] else (p[0], q[0]))) for j in range(len(l["k"])) for p, q in zip(path(l, j), path(l, j)[1:])]
    def against(S, T, same):
        c = 0
        for d, v, lo, hi in S:
            for e, u, lo2, hi2 in T:
                if d == e: c += (200 if u == v else 0 if same or abs(u - v) > 1 else 1.5) if lo < hi2 + .5 and lo2 < hi + .5 and not (same and (d, v, lo, hi) == (e, u, lo2, hi2)) else 0
                elif lo < u < hi and lo2 < v < hi2: c += 4
        return c
    def own(l, S):
        c = against(S, S, True) / 2
        for d, v, lo, hi in S:
            for i, b in boxes.items():
                m = 0 if i in (l["a"], l["b"]) else .5
                if b[1 - d] - m <= v <= b[3 - d] + m and lo < b[2 + d] + m and hi > b[d] - m: c += 300
        for t, (lo, hi) in zip(l["at"], l["room"]): c += 3 * (max(t) - min(t) - len(t) + 1) + .3 * abs(sum(t) / len(t) - (lo + hi) / 2) + 500 * sum(v < lo or v > hi for v in t) + 500 * (len(t) - len(set(t)))
        return c
    S = [segs(l) for l in L]
    cost = lambda i, s: own(L[i], s) + sum(against(s, S[j], False) for j in range(len(L)) if j != i)
    better = True
    while better:
        better = False
        for i, l in enumerate(L):
            best = cost(i, S[i]); keep = l["at"]; n = len(l["k"])
            tries = [[list(range(s, s + n)) for s in range(lo, hi - n + 2)] for lo, hi in l["room"]]
            orders = list(itertools.permutations(range(n)))
            for bases in itertools.product(*tries):
                for o in orders if n < 4 else [orders[0], *[o for o in orders if sum(a != b for a, b in enumerate(o)) == 2]]:
                    for flip in ((0, 1) if len(bases) == 2 else (0,)):
                        l["at"] = [[t[j] for j in (o[::-1] if flip and e else o)] for e, t in enumerate(bases)]; s = segs(l); c = cost(i, s)
                        if c < best - 1e-6: best, keep, better = c, l["at"], True
            l["at"] = keep; S[i] = segs(l)
    lines = [{"a": l["a"], "b": l["b"], **k, "p": path(l, j)} for l in L for j, k in enumerate(l["k"])]
    bad = sum(against(S[i], S[j], False) >= 200 for i in range(len(L)) for j in range(i))
    print(f"overview: {len(lines)} lines, {sum(len(l['p']) == 2 for l in lines)} straight, on top of each other: {bad}, through a block: {sum(own(l, s) >= 300 for l, s in zip(L, S))}")
    return {"size": [max(b[2] for b in boxes.values()), max(b[3] for b in boxes.values())], "boxes": boxes, "lines": lines}

def side(p, q):                                                        # which edge of its box a line leaves from: an index in [left, top, right, bottom]
    if abs(p[1] - q[1]) < .01: return 2 if q[0] > p[0] else 0
    return 3 if q[1] > p[1] else 1
