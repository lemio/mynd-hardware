"""What a part tells the reader, and so when it may disappear.

lod 0  carries information: chips, power transistors, inductors, connectors, parts that set a value (dividers, current sense)
lod 1  needed, but follows from other choices: compensation, bootstrap, line filters, pull-ups, bulk capacitors
lod 2  the same everywhere: the 100 nF at a supply pin, test points, parts that are not fitted

Rules look at the circuit (what is on both ends of the part), not at designators; ROLE_OVERRIDES in annotations.py has the
last word. levels() then works out which wires, dots, names and ground symbols disappear along with the parts.
"""
import re
from collections import Counter, defaultdict
from simplify import Q, split_wires

LOD = {"function": 0, "sets a value": 0, "in line": 0, "other": 0,
       "compensation": 1, "bootstrap": 1, "snubber": 1, "filter": 1, "pull-up": 1, "bulk capacitor": 1, "signal capacitor": 1,
       "supply capacitor": 2, "test point": 2, "not fitted": 2, "mechanical": 2}
BOXES = {"compensation": "Compensation network", "filter": "Filter", "snubber": "Snubber", "bootstrap": "Bootstrap"}

def number(v, units):
    m = re.match(r"([\d.]+)\s*([a-zA-Zµ]?)", v or "")
    if not m or m.group(2) and m.group(2) not in units: return None
    return float(m.group(1)) * units.get(m.group(2), 1)
ohms = lambda v: number(v, {"R": 1, "k": 1e3, "K": 1e3, "M": 1e6})
farads = lambda v: number(v, {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6})

def assign_roles(sheets, comps, nets, net_names, meta, overrides):
    power = {n for n, m in zip(net_names, meta["nets"]) if meta["groups"][m[1]][2]}
    named = {n for n, m in zip(net_names, meta["nets"]) if m[0]}
    on, chip = defaultdict(set), defaultdict(set)                      # part → nets; net → functions of the chip pins on it
    for n, nodes in nets.items():
        for ref, pin, func in nodes:
            on[ref].add(n)
            if ref[0] == "U": chip[n].add(re.sub(r"_\d+$", "", func or ""))
    has = lambda n, pat: any(re.search(pat, f) for f in chip[n])
    two = {r for r in comps if re.match(r"[RC]\d", r) and len(on[r]) == 2}
    role = {}
    # parts that hang on one kind of chip pin and lead nowhere else (over unnamed nets, until ground)
    def chain(pat, name, kinds=r"[RC]\d"):
        for start in [n for n in nets if has(n, pat) and n not in power and n not in named]:
            seen, todo = {start}, [start]
            while todo:
                n = todo.pop()
                for ref, _, _ in nets[n]:
                    if ref not in two or not re.match(kinds, ref): continue
                    other = next(x for x in on[ref] if x != n)
                    dead_end = other not in named and other not in power and not chip[other] and all(r in two for r, _, _ in nets[other])
                    if other == "GND" or dead_end or other in seen:
                        role.setdefault(ref, name)
                        if dead_end and other not in seen: seen.add(other); todo.append(other)
    chain(r"^COMP\d?$", "compensation")
    for r in comps:
        k, v, ns = re.match(r"[A-Za-z_]+", r).group(0), comps[r].get("value", ""), on[r]
        sig = [n for n in ns if n not in power]
        if re.match(r"(NC|DNP|DNF)$", v): role[r] = "not fitted"
        elif k == "TP": role[r] = "test point"
        elif k in ("MH", "MK") or k.startswith("Teufel"): role[r] = "mechanical"
        elif k in ("U", "P", "Q", "L", "D"): role[r] = "function"
        elif r in role: continue
        elif k == "ESD": role[r] = "filter"
        elif k == "FB": role[r] = "filter" if sig else "in line"
        elif r not in two: role[r] = "other"
        elif any(has(n, r"^BOOT$|BTST|VBST") for n in sig): role[r] = "bootstrap"
        elif k == "C" and "GND" in ns:
            c = farads(v) or 0
            supply = not sig or all(has(n, r"REGN|VCC|VDDA|^VS$|VIN") for n in sig)
            role[r] = ("supply capacitor" if c <= 1.01e-6 else "bulk capacitor") if supply else "signal capacitor"
        elif k == "C": role[r] = "supply capacitor" if not sig else "signal capacitor" if "GND" in ns else "in line"
        else:
            o = ohms(v)
            if o is not None and 0 < o <= 0.1: role[r] = "sets a value"                                   # current sense
            elif any(has(n, r"^V?FB$|ILIM|^RT|UVLO|MODE|CELL|IADPT|^SS|VSET|VOUT|CMP|IBAT|IN[+-]|ADCIN") for n in sig): role[r] = "sets a value"
            elif len(sig) == 1 and "GND" not in ns and o and o >= 1000: role[r] = "pull-up"
            elif len(sig) == 2: role[r] = "in line"
            else: role[r] = "sets a value"
    role.update(overrides)
    for S in sheets:
        for p in S["parts"]:
            if "pwr" in p: continue
            p["role"] = role.get(p["r"], "other"); p["lod"] = LOD[p["role"]]
    c = Counter(role[r] for r in comps)
    print("roles:", ", ".join(f"{n} {k}" for k, n in c.most_common()))
    print(f"parts that convey no choice (lod 1 and 2): {sum(n for k, n in c.items() if LOD[k])} of {len(comps)}")
    left = [r for r in comps if role[r] == "other"]
    if left: print("no rule covers:", left)
    return role, power

def ends(S, skip=lambda p: False):
    """point → what ends there"""
    t = defaultdict(list)
    for i, part in enumerate(S["parts"]):
        for p in part["p"]:
            if len(p) > 8 and p[8] == -1: continue
            if "pwr" in part: t[Q(p[0], p[1])].append(("pwr", i))
            elif not skip(part): t[Q(p[0], p[1])].append(("pin", i))
    for i, L in enumerate(S["labels"]): t[Q(L["x"], L["y"])].append(("label", i))
    for e in S["sheets"]:
        for p in e["pins"]: t[Q(p["x"], p["y"])].append(("pin", -1))
    return t

def components(wires, alive, points):
    """groups of connected wires (by net and shared end points), each with its points; lone points are groups too"""
    adj = defaultdict(list)
    for i in alive:
        w = wires[i]; a, b = (w[4], Q(w[0], w[1])), (w[4], Q(w[2], w[3])); adj[a].append((i, b)); adj[b].append((i, a))
    out, seen, at = [], set(), set()
    for s in list(adj):
        if s in seen: continue
        seen.add(s); stack, ws, ps = [s], set(), {s[1]}
        while stack:
            for i, m in adj[stack.pop()]:
                ws.add(i)
                if m not in seen: seen.add(m); ps.add(m[1]); stack.append(m)
        out.append((ws, ps)); at |= ps
    out += [(set(), {p}) for p in points if p not in at]
    return out

def alive_without(S, hidden):
    """what is left of wires, ground and supply symbols and names when these parts are not drawn"""
    t = ends(S, lambda p: hidden(p) and not p.get("bridge"))
    for x, y in S["nc"]: t[Q(x, y)].append(("pin", -1))
    wires, live = S["wires"], set(range(len(S["wires"])))
    while True:
        deg = Counter(e for i in live for e in (Q(wires[i][0], wires[i][1]), Q(wires[i][2], wires[i][3])))
        gone = {i for i in live if any(deg[e] == 1 and not t.get(e) for e in (Q(wires[i][0], wires[i][1]), Q(wires[i][2], wires[i][3])))}
        # a group that no part hangs on any more: a lone ground symbol with its stub
        for ws, ps in components(wires, live - gone, [p for p in t]):
            there = [e for p in ps for e in t.get(p, [])]
            if there and not any(k == "pin" for k, _ in there):
                gone |= ws
                for p in ps: t.pop(p, None)
        if not gone: break
        live -= gone
    left = {e for es in t.values() for e in es}
    deg = Counter(e for i in live for e in (Q(wires[i][0], wires[i][1]), Q(wires[i][2], wires[i][3])))
    for p, es in t.items(): deg[p] += len(es)
    return live, left, deg

def levels(S, power_idx, gnd_idx):
    """give every wire, dot, name and power symbol the detail level at which it appears; find the boxes that stand in for lod 1"""
    split_wires(S)
    for p in S["parts"]:
        if "pwr" in p: continue
        ns = {q[4] for q in p["p"] if q[4] >= 0}
        # a part in the middle of a signal leaves a line behind when it is hidden, so nothing looks disconnected
        p["bridge"] = int(p.get("lod", 0) > 0 and len(p["p"]) == 2 and len(ns) == 2 and gnd_idx not in ns
                          and len(ns & power_idx) != 1 and p.get("role") in ("filter", "in line", "signal capacitor", "not fitted") and p["r"][0] != "C" and not (p.get("role") == "not fitted" and p["r"][0] != "L"))
    for w in S["wires"]: del w[5:]; w.append(0)
    for j in S["junctions"]: del j[3:]; j.append(0)
    for L in S["labels"]: L["lod"] = 0
    for p in S["parts"]:
        if "pwr" in p: p["lod"] = 0
    for level in (1, 2):                                               # what is gone when parts of this level and above are hidden
        live, left, deg = alive_without(S, lambda p: p.get("lod", 0) >= level)
        for i, w in enumerate(S["wires"]):
            if i not in live: w[5] = level
        for j in S["junctions"]:
            if deg[Q(j[0], j[1])] < 3: j[3] = level
        for i, L in enumerate(S["labels"]):
            if ("label", i) not in left: L["lod"] = level
        for i, p in enumerate(S["parts"]):
            if "pwr" in p and ("pwr", i) not in left: p["lod"] = level
    S["boxes"] = stand_ins(S, power_idx)

def stand_ins(S, power_idx):
    """connected lod 1 parts with one purpose → one named box over them"""
    ps = [p for p in S["parts"] if "pwr" not in p and p.get("role") in BOXES]
    group, boxes = {id(p): {id(p)} for p in ps}, []
    for a in ps:
        for b in ps:
            if a is b or a["role"] != b["role"]: continue
            # one network: they share a signal, or it is all compensation of the same chip
            if (a["role"] == "compensation" or {q[4] for q in a["p"]} & {q[4] for q in b["p"]} - power_idx - {-1}) and abs(a["b"][0] - b["b"][0]) < 45 and abs(a["b"][1] - b["b"][1]) < 30:
                m = group[id(a)] | group[id(b)]
                for x in m: group[x] = m
    for m in {frozenset(g) for g in group.values()}:
        g = [p for p in ps if id(p) in m]
        if len(g) < 2: continue
        caps = [p for p in S["parts"] if p not in g and p.get("role") == "signal capacitor" and {q[4] for q in p["p"]} & {q[4] for x in g for q in x["p"]} - power_idx]
        if g[0]["role"] == "filter": g += caps
        b = [min(p["b"][0] for p in g) - 2, min(p["b"][1] for p in g) - 2, max(p["b"][2] for p in g) + 2, max(p["b"][3] for p in g) + 2]
        for p in S["parts"]:                                           # their ground symbols go under the box as well
            if "pwr" in p and p["lod"] and b[0] - 4 < p["p"][0][0] < b[2] + 4 and b[1] - 4 < p["p"][0][1] < b[3] + 8: b[3] = max(b[3], p["p"][0][1] + 4)
        hit = [p["r"] for p in S["parts"] if p not in g and "pwr" not in p and p.get("lod", 0) < 2 and p["b"][0] < b[2] and p["b"][2] > b[0] and p["b"][1] < b[3] and p["b"][3] > b[1]]
        if not hit: boxes.append({"t": BOXES[g[0]["role"]], "b": [round(v, 2) for v in b], "r": [p["r"] for p in g]})
    return boxes
