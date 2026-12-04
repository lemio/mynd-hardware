"use strict";
// =====================================================================
// Variant B: one drawing that is a schematic up close and a block diagram from afar.
// Inside a block: the drawing is stretched around the block's main chip until the chip is the block. Across and down are
// stretched separately, so every line stays straight and connected; the parts around the chip shrink into the edge.
// Between blocks: every wire has its place in a bundle. Zooming out, SCL and SDA slide together into "I²C", and further out
// everything between two blocks into one line. The routes come from tools/diagram.py.
// Open, everything stands closer together than in the diagram (tools/compact.py). While a block opens, each thing moves from its
// place in the diagram to its place in the circuit, and what is under the mouse stays there.
// =====================================================================
function morph({ smooth, detail, textW, wrap, whole, hops }) {
  const PITCH = 2.54;                                              // mm between two wires, as in tools/diagram.py
  const OPEN = [0.172, 0.35], KINDS = [0.118, 0.14], WIRES = [0.175, 0.23];  // r: block → circuit, one line → kinds, kinds → wires
  const mix = (a, b, t) => a + (b - a) * t;
  let lanes = [], main = [], groups = [], drawn = [];
  async function load() { const d = await (await fetch("mynd_main.diagram.json", { cache: "no-cache" })).json(); D.areas = d.areas; lanes = d.lanes; }
  const closed = r => 1 - smooth(...OPEN, r);                      // 0: circuit, 1: block

  // ------------------------------------------------------------------ closed and open: two places for everything
  const now = () => closed(K * cam.s);
  const boxAt = (A, m = now()) => A.box.map((v, i) => mix(v, A.grid[i], m));
  let spots = [];                                                  // per block: x, y in the circuit, and the way to the diagram
  function near(a, x, y, m = 0) { const s = spots[a]; let best = 0, bd = Infinity; for (let i = 0; i < s.length; i += 4) { const u = s[i] + m * s[i + 2] - x, v = s[i + 1] + m * s[i + 3] - y, d = u * u + v * v; if (d < bd) { bd = d; best = i; } } return [s[best + 2], s[best + 3]]; }
  const areaAt = (x, y, m) => { let best = 0, bd = Infinity; D.areas.forEach((A, a) => { const b = boxAt(A, m), d = Math.hypot(Math.max(b[0] - x, 0, x - b[2]), Math.max(b[1] - y, 0, y - b[3])); if (d < bd) { bd = d; best = a; } }); return best; };
  // keeps hold of what is at a point of the screen: says where it is at another zoom
  function hold(sx, sy) {
    const m = now(), x = (sx - cam.x) / cam.s, y = (sy - cam.y) / cam.s, d = near(areaAt(x, y, m), x, y, m);
    return s => { const t = closed(K * s) - m; return [x + t * d[0], y + t * d[1]]; };
  }
  const put = (w, sx, sy) => { cam.x = sx - w[0] * cam.s; cam.y = sy - w[1] * cam.s; };
  const onto = (b, m = now()) => { const at = (x, y) => { const d = near(areaAt(x, y, 0), x, y); return [x + m * d[0], y + m * d[1]]; }, p = at(b[0], b[1]), q = at(b[2], b[3]); return [...p, ...q]; };
  const span = (bs, top = 0) => [0, 1, 2, 3].map(i => (i < 2 ? Math.min : Math.max)(...bs.map(b => b[i])) - (i === 1 ? top : 0));
  function fly(b, pad = 40, maxS = 30, minS = 0) {
    const A = D.areas.find(A => A.box === b), at = b === D.extent ? m => span(D.areas.map(A => boxAt(A, m)), 16) : A ? m => boxAt(A, m) : m => onto(b, m);
    let s = cam.s; for (let i = 0; i < 24; i++) s = Math.sqrt(s * Math.max(minS, Math.min(fitScale(at(closed(K * s)), pad), maxS)));
    const start = hold(W / 2, H / 2); travel(s, (v, e) => { const p = start(v), q = at(closed(K * v)); return [mix(p[0], (q[0] + q[2]) / 2, e), mix(p[1], (q[1] + q[3]) / 2, e)]; }, W / 2, H / 2);
  }
  // to another zoom, with some place of the circuit at a point of the screen
  function travel(s, where, sx, sy) {
    const s0 = cam.s, t0 = performance.now();
    const step = anim = t => {
      if (anim !== step) return; const k = Math.max(0, Math.min(1, (t - t0) / 450)), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      cam.s = k === 1 ? s : s0 * Math.pow(s / s0, e); put(where(cam.s, e), sx, sy);
      interactingUntil = k < 1 ? t + 100 : 0; paint_(); if (k < 1) requestAnimationFrame(step); else { anim = null; saveView(); }
    };
    requestAnimationFrame(step); return step;
  }
  const paint_ = () => window.paint();

  function prepare() {
    spots = D.areas.map(A => [...A.pts, ...A.parts.flatMap(p => p.d ? p.p.flatMap(q => [q[0], q[1], ...p.d]) : [])]);
    D.extent = span(D.areas.map(A => A.grid), 16);
    for (const t of TEXTS) { const p = t.part && D.areas[t.a].parts.filter(p => p.r === t.part && p.d); t.d = p && p.length === 1 ? p[0].d : near(t.a, t.x, t.y); }
    const recOf = new Map(); for (const recs of D.byRef.values()) for (const rec of recs) for (let i = rec.prims[0]; i < rec.prims[1]; i++) recOf.set(i, rec);
    main = D.areas.map((A, a) => { const recs = (D.byRef.get(A.main) || []).filter(x => x.area === a), size = b => (b[2] - b[0]) * (b[3] - b[1]);
      const rec = recs.sort((x, y) => size(y.box) - size(x.box))[0]; const c = A.chip || rec.box, d = A.chip ? [...near(a, c[0], c[1]), ...near(a, c[2], c[3])] : [...rec.part.d, ...rec.part.d]; return { rec, c, d }; });
    const per = D.areas.map(() => new Map());
    PRIMS.forEach((p, i) => {
      const rec = recOf.get(i), A = D.areas[p.a], pins = rec ? rec.part.p.map(q => [q[0] + A.ox, q[1] + A.oy]) : [], isMain = rec === main[p.a].rec && p.role === "body";
      // which points stretch with the drawing (wires, pins, outlines of chips) and which belong to a symbol that keeps its shape
      let far = 0; if (p.o && p.role === "lead" && p.z !== 3) for (let j = 2; j < p.pts.length; j += 2) if (Math.hypot(p.pts[j] - p.o[0], p.pts[j + 1] - p.o[1]) > Math.hypot(p.pts[far] - p.o[0], p.pts[far + 1] - p.o[1])) far = j;
      if (p.fix) p.fixed = [p.fix & 4, p.fix & 1, p.fix & 8, p.fix & 2];      // a line that arrives stays where it arrives
      const loose = p.pts && Array.from({ length: p.pts.length / 2 }, (_, j) => !p.o || (p.role === "lead" && p.z !== 3 && (j * 2 === far || pins.some(q => Math.hypot(q[0] - p.pts[j * 2], q[1] - p.pts[j * 2 + 1]) < 0.3))));
      const own = rec && rec.part.d, to = (x, y) => own || near(p.a, x, y);
      p.d = p.pts && p.pts.flatMap((_, j) => j % 2 ? [] : to(p.pts[j], p.pts[j + 1])); p.od = p.o ? to(p.o[0], p.o[1]) : p.circle ? to(p.circle[0], p.circle[1]) : null;
      const key = (isMain ? "main" : p.lod) + styleKey(p), m = per[p.a]; (m.get(key) || m.set(key, { z: p.z, w: p.w || 0, stroke: p.stroke, fill: p.fill, cap: p.cap || "butt", lod: p.lod, isMain, items: [] }).get(key)).items.push({ p, loose });
    });
    groups = per.map(m => [...m.values()].sort((a, b) => a.z - b.z));
  }
  // the stretch of one area: world mm → screen px, and how much a symbol there shrinks
  function stretch(a, m) {
    const F = boxAt(D.areas[a], m), c = main[a].c.map((v, i) => v + m * main[a].d[i]), ax = i => {
      const f0 = F[i], f1 = F[i + 2], c0 = c[i], c1 = c[i + 2], d0 = mix(c0, f0, m), d1 = mix(c1, f1, m), o = i ? cam.y : cam.x;
      const k0 = (d0 - f0) / (c0 - f0), k1 = (d1 - d0) / (c1 - c0), k2 = (f1 - d1) / (f1 - c1);
      // a chip whose pins sit where the lines arrive: they stay there, only its corners move
      if (D.areas[a].chip) { const E = 3, xs = [f0, c0, c0 + E, c1 - E, c1, f1], ys = [f0, d0, c0 + E, c1 - E, d1, f1], run = (v, p, q) => { let i = 0; while (i < 4 && v > p[i + 1]) i++; return q[i] + (v - p[i]) * (q[i + 1] - q[i]) / ((p[i + 1] - p[i]) || 1); };
        return { at: v => run(v, xs, ys) * cam.s + o, k: v => v < c0 ? k0 : v > c1 ? k2 : 1, back: v => run(v, ys, xs) }; }
      return { at: v => (v < c0 ? f0 + (v - f0) * k0 : v > c1 ? d1 + (v - c1) * k2 : d0 + (v - c0) * k1) * cam.s + o, k: v => v < c0 ? k0 : v > c1 ? k2 : k1,
               back: v => v < d0 ? f0 + (v - f0) / (k0 || 1) : v > d1 ? c1 + (v - d1) / (k2 || 1) : c0 + (v - d0) / k1 }; };
    const X = ax(0), Y = ax(1);
    return { x: X.at, y: Y.at, k: (x, y) => Math.min(1, X.k(x), Y.k(y)), back: (x, y) => [X.back(x), Y.back(y)] };
  }
  function circuit(a, r, m, sel) {
    const S = stretch(a, m), d = detail(r), rest = D.areas[a].chip ? 1 - smooth(0.95, 0.998, m) : 1 - smooth(0.62, 0.9, m); ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.lineJoin = "miter"; ctx.miterLimit = 4;
    const pass = (dim, only) => { for (const g of groups[a]) {
      const o = only && whole(sel) ? 1 : (g.lod < 0 ? 1 - d[-g.lod] : d[g.lod]) * (g.isMain ? 1 : rest); if (o < 0.02) continue;
      ctx.beginPath(); let any = false;
      for (const { p, loose } of g.items) {
        if (only && !litTest(sel, p.role, p.net, p.part)) continue; any = true;
        const od = p.od, k = p.o ? S.k(p.o[0] + m * od[0], p.o[1] + m * od[1]) : 1, ox = p.o && S.x(p.o[0] + m * od[0]), oy = p.o && S.y(p.o[1] + m * od[1]), q = p.pts, d = p.d;
        if (p.circle) { const [x, y, R] = p.circle, X = p.o ? ox + (x - p.o[0]) * k * cam.s : S.x(x + m * od[0]), Y = p.o ? oy + (y - p.o[1]) * k * cam.s : S.y(y + m * od[1]), R2 = R * cam.s * (p.o ? k : S.k(x + m * od[0], y + m * od[1])); ctx.moveTo(X + R2, Y); ctx.arc(X, Y, R2, 0, 7); continue; }
        for (let j = 0; j < q.length; j += 2) { const X = p.fixed && p.fixed[j] ? (q[j] + m * d[j]) * cam.s + cam.x : loose[j / 2] ? S.x(q[j] + m * d[j]) : ox + (q[j] - p.o[0]) * k * cam.s, Y = p.fixed && p.fixed[j + 1] ? (q[j + 1] + m * d[j + 1]) * cam.s + cam.y : loose[j / 2] ? S.y(q[j + 1] + m * d[j + 1]) : oy + (q[j + 1] - p.o[1]) * k * cam.s; j ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); }
        if (p.closed) ctx.closePath();
      }
      if (!any) continue; ctx.globalAlpha = o * (dim ? 0.15 : 1);
      if (g.fill != null) { ctx.fillStyle = resolve(g.fill); ctx.fill(); }
      if (g.stroke != null) { ctx.strokeStyle = resolve(g.stroke); ctx.lineCap = g.cap; ctx.lineWidth = Math.max(1, g.w * K * cam.s); ctx.stroke(); }
    } };
    pass(!!sel, false); if (sel) pass(false, true); ctx.globalAlpha = 1;
  }

  // ------------------------------------------------------------------ the bundles between the blocks
  // a line beside another, o px away, with the same corners
  function beside(P, off) {                                        // off: one distance, or one before the bend and one after
    const n = P.length - 1, L = []; for (let i = 0; i < n; i++) { const o = off.length ? off[i ? 1 : 0] : off; const [a, b] = [P[i], P[i + 1]], across = Math.abs(a[1] - b[1]) < 0.01; L.push([across, across ? a[1] + o * Math.sign(b[0] - a[0]) : a[0] - o * Math.sign(b[1] - a[1])]); }
    return P.map((p, i) => { const u = L[Math.max(0, i - 1)], v = L[Math.min(n - 1, i)]; return i === 0 || i === n ? (u[0] ? [p[0], u[1]] : [u[1], p[1]]) : u[0] ? [v[1], u[1]] : [u[1], v[1]]; });
  }
  const rgb = c => { const h = c.replace("#", ""), f = h.length === 3 ? [...h].map(x => x + x).join("") : h; return [0, 2, 4].map(i => parseInt(f.slice(i, i + 2), 16)); };
  const blend = (a, b, t) => { if (t <= 0) return a; if (t >= 1) return b; const p = rgb(a), q = rgb(b); return `rgb(${p.map((v, i) => Math.round(mix(v, q[i], t))).join()})`; };
  const colour = g => MULTI && g ? D.netMeta.groups[g][0] : INK.ink;
  const weak = t => t === "control" || t === "sensing";
  const touches = (sel, w) => w.n.some(n => sel.nets.has(n));
  // closed blocks read like chips: what a line carries stands inside the block, where the line arrives, as a pin name does
  let inside = []; const lift = [];
  const boxOf = id => { const b = boxAt(D.areas.find(A => A.name === id)); return [b[0] * cam.s + cam.x, b[1] * cam.s + cam.y, b[2] * cam.s + cam.x, b[3] * cam.s + cam.y]; };
  function pins(l, P, single, on, s) {
    const named = [...new Set(l.w.map(w => w.t))].filter(Boolean), strong = named.filter(t => !weak(t)), list = single ? [(strong.length ? strong : named).map(t => l.w.find(w => w.t === t))] : named.map(t => [l.w.find(w => w.t === t)]);
    for (const ws of list) { const q = single ? P : beside(P, ws[0].k * s), n = q.length;
      for (const [[x, y], [u, v], id] of [[q[0], q[1], l.a], [q[n - 1], q[n - 2], l.b]]) inside.push({ x, y, box: boxOf(id), dx: Math.sign(Math.round(x - u)), dy: Math.sign(Math.round(y - v)), t: ws.map(w => [w.t, colour(w.g)]), on: on(single ? null : ws[0].t) }); }
  }
  const fits = ({ q, box: A }) => q[0] >= A[0] - 1 && q[2] <= A[2] + 1 && q[1] >= A[1] - 1 && q[3] <= A[3] + 1;
  function measure() {
    textW("x", 10, 400); ctx.font = `400 10px ${FACE.mono}`; const gap = ctx.measureText(" ").width;
    for (const p of inside) { const len = p.t.reduce((v, [t]) => v + ctx.measureText(t).width + gap, -gap); p.len = len; p.gap = gap;
      p.q = p.dx ? [p.dx > 0 ? p.x : p.x - len - 6, p.y - 4.5, p.dx > 0 ? p.x + len + 6 : p.x, p.y + 4.5] : [p.x - 4.5, p.dy > 0 ? p.y : p.y - len - 6, p.x + 4.5, p.dy > 0 ? p.y + len + 6 : p.y]; }
    textW("x", 11, 400);
  }
  function paintPins(full) {
    ctx.textBaseline = "middle"; const size = 10;
    const over = q => full.some(o => q[0] < o[2] && q[2] > o[0] && q[1] < o[3] && q[3] > o[1]);
    for (const p of inside) {
      const { q, len, gap } = p, back = p.dx < 0 || p.dy > 0; if (over(q) || !fits(p)) continue; full.push(q);       // the other end says it too
      ctx.font = `400 ${size}px ${FACE.mono}`;
      if (p.dy) ctx.setTransform(0, -DPR, DPR, 0, p.x * DPR, (p.y + p.dy * 5) * DPR); else ctx.setTransform(DPR, 0, 0, DPR, (p.x + p.dx * 5) * DPR, p.y * DPR);
      let x = back ? -len : 0; ctx.textAlign = "left"; ctx.globalAlpha = p.on ? 1 : 0.15;
      for (const [t, c] of p.t) { ctx.fillStyle = c; ctx.fillText(t, x, 0.5); x += ctx.measureText(t).width + gap; }
    }
    ctx.globalAlpha = 1; ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  }
  function paintLanes(r, sel, lit) {
    const k2 = smooth(...KINDS, r), k3 = smooth(...WIRES, r), s = cam.s, m = closed(r), boxes = D.areas.map(A => boxAt(A, m)).map(b => [b[0] * s + cam.x, b[1] * s + cam.y, b[2] * s + cam.x, b[3] * s + cam.y]);
    const path = l => l.p.map((p, i) => [mix(l.q[i][0], p[0], m), mix(l.q[i][1], p[1], m)]), off = w => w.o.map((o, e) => mix(w.c[e], o, m)); drawn = []; const asChip = closed(r) > 0.985; inside = [];
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.lineCap = "butt"; ctx.lineJoin = "round";
    const words = [], half = l => mix(mix(2, Math.max(...l.w.map(w => Math.abs(w.k))) * s + 4, k2), Math.max(...l.w.flatMap(off).map(Math.abs)) * s + 4, k3);
    const walls = lanes.flatMap(l => path(l).slice(1).map((b, i) => { const a = path(l)[i], h = half(l) + 1; return { l, q: [Math.min(a[0], b[0]) * s + cam.x - h, Math.min(a[1], b[1]) * s + cam.y - h, Math.max(a[0], b[0]) * s + cam.x + h, Math.max(a[1], b[1]) * s + cam.y + h] }; }));
    const over = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
    // a name on its line: in the visible part of a straight stretch, clear of blocks and of the lines that cross it
    const name = (l, q, t, size, len, on) => {
      const runs = q.slice(1).map((b, i) => { const a = q[i], across = Math.abs(a[1] - b[1]) < 0.5, j = across ? 0 : 1; return { across, at: a[1 - j], lo: Math.max(8, Math.min(a[j], b[j])), hi: Math.min((across ? W : H) - 8, Math.max(a[j], b[j])) }; }).sort((x, y) => (y.hi - y.lo) - (x.hi - x.lo));
      for (const u of runs) for (const up of u.across ? [false] : k2 < 0.5 && len < 90 ? [false, true] : [true]) { const along = u.across || up ? len : size; if (u.hi - u.lo < along + 18) continue;
        for (const f of [0.5, 0.38, 0.62, 0.25, 0.75, 0.12, 0.88]) { const c = u.lo + 9 + along / 2 + (u.hi - u.lo - along - 18) * f, x = u.across ? c : u.at, y = u.across ? u.at : c, w = up ? size / 2 : len / 2 + 2, h = up ? len / 2 + 2 : size / 2, r = [x - w, y - h, x + w, y + h];
          if (boxes.some(b => over(r, b)) || walls.some(b => b.l !== l && over(r, b.q)) || words.some(o => over(r, o.r))) continue;
          words.push({ l, r, x, y, up, t, size, len, on }); return true; } }
      return false;
    };
    for (const l of lanes) {
      const P = path(l).map(([x, y]) => [x * s + cam.x, y * s + cam.y]), kinds = [...new Set(l.w.map(w => w.t))];
      const pw = l.w.find(w => w.pw), one = new Set(l.w.map(w => w.g)).size === 1, whole = pw ? colour(pw.g) : one ? colour(l.w[0].g) : INK.ink2;
      const on = w => !sel || (sel.kind === "block" ? lit && (lit.has(l.a) || lit.has(l.b)) && sel.areas && (sel.areas.has(l.a) || sel.areas.has(l.b)) : touches(sel, w));
      const seen = new Set(), strands = l.w.map((w, i) => ({ w, i, o: off(w).map(o => mix(w.k * s * k2, o * s, k3)) }));
      for (const { w, o } of strands.sort((a, b) => on(a.w) - on(b.w) || a.w.pw - b.w.pw)) {
        const key = o.map(v => v.toFixed(1)) + "|" + on(w); if (k3 === 0 && seen.has(key) && !w.pw) continue; seen.add(key);
        const q = beside(P, o), thick = Math.min(mix(mix(4, w.pw ? 4 : 2.5, k2), Math.max(1.2, (w.pw ? 1.6 : 1) * LW * K * s), k3), k3 > 0 && !w.pw ? Math.max(1.2, PITCH * s * 0.45) : 9), c = on(w) && sel ? colour(w.g) : blend(whole, colour(w.g), k2);
        ctx.globalAlpha = on(w) ? 1 : 0.12; ctx.strokeStyle = ctx.fillStyle = c; ctx.lineWidth = thick; ctx.beginPath(); q.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); ctx.stroke();
        let head = null;
        if (w.to) { const e = w.to === l.b ? q.length - 1 : 0, [x, y] = q[e], [u, v] = q[e ? e - 1 : 1], dx = Math.sign(Math.round(x - u)), dy = Math.sign(Math.round(y - v)), h = thick * 1.3 + 1.5, L = 2 * h; head = { x, y, L, c, draw() { ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x - dx * L - dy * h, y - dy * L - dx * h); ctx.lineTo(x - dx * L + dy * h, y - dy * L + dx * h); ctx.fill(); } }; head.draw(); }
        drawn.push({ q, l, w, kind: w.t, c, thick, head, o: on(w) ? 1 : 0.12 });
      }
      // names on the lines, as roads have on a map: all kinds together, then each kind on its line, then each wire
      if (asChip) { pins(l, P, k2 < 0.5, of => l.w.some(w => (of == null || w.t === of) && on(w)), s); continue; }
      const single = k2 < 0.5, each = k3 > 0.9 && PITCH * s >= 7.4, size = each ? Math.min(11, Math.max(8.5, PITCH * s * 0.95)) : 10.5, of = t => l.w.find(w => w.t === t), mean = t => { const x = strands.filter(x => x.w.t === t).sort((a, b) => a.o[0] - b.o[0]); return x[x.length >> 1].o; };
      const width = list => list.reduce((x, t) => x + textW(t, size, 500) + 6, -6);
      if (single) { let ks = kinds.filter(t => t && !weak(t)); if (!ks.length) ks = kinds.filter(Boolean);
        for (; ks.length; ks = ks.slice(0, -1)) if (name(l, P, ks.map(t => [t, colour(of(t).g)]), size, width(ks), l.w.some(on))) break; }
      else for (const { o, t, w } of each ? strands.map(x => ({ o: x.o, t: bare(x.w.s) || x.w.t, w: x.w })) : kinds.map(t => ({ o: mean(t), t, w: of(t) }))) if (t) name(l, beside(P, o), [[t, colour(w.g)]], size, textW(t, size, 500), on(w));
    }
    hops(drawn.map(d => ({ q: d.q, c: d.c, w: d.thick, o: d.o, head: d.head || (drawn.find(e => e.l === d.l && e.head) || d).head, id: d.l })));
    ctx.textBaseline = "middle"; ctx.textAlign = "left";
    for (const w of words) {
      if (w.up) ctx.setTransform(0, -DPR, DPR, 0, w.x * DPR, w.y * DPR); else ctx.setTransform(DPR, 0, 0, DPR, w.x * DPR, w.y * DPR);
      ctx.globalAlpha = 1; ctx.fillStyle = INK.bg; ctx.fillRect(-w.len / 2 - 3, -w.size * 0.5, w.len + 6, w.size); ctx.globalAlpha = w.on ? 1 : 0.15;
      let x = -w.len / 2; for (const [t, c] of w.t) { textW(t, w.size, 500); ctx.fillStyle = c; ctx.fillText(t, x, 0.5); x += ctx.measureText(t).width + 6; }
    }
    ctx.globalAlpha = 1; ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  }

  // ------------------------------------------------------------------ the whole picture
  function paint(r, sel, vis, plain, texts) {
    const m = closed(r), lit = sel && areasOf(sel); paintLanes(r, sel, lit);
    D.areas.forEach((A, a) => {
      if (!vis[a]) return; const b = boxAt(A, m), q = [b[0] * cam.s + cam.x, b[1] * cam.s + cam.y, (b[2] - b[0]) * cam.s, (b[3] - b[1]) * cam.s], dim = lit && !lit.has(A.name);
      ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.globalAlpha = 1; ctx.fillStyle = INK.bg; ctx.fillRect(...q);
      if (m < 1) { ctx.strokeStyle = INK.ink3; ctx.lineWidth = 1; ctx.strokeRect(...q); ctx.globalAlpha = 1; }
      if (m > 0 && m < 1) { ctx.save(); ctx.beginPath(); ctx.rect(q[0] - 1.5, q[1] - 1.5, q[2] + 3, q[3] + 3); ctx.clip(); circuit(a, r, m, sel); ctx.restore(); }
      if (m === 1) { ctx.globalAlpha = dim ? 0.3 : 1; ctx.strokeStyle = INK.ink; ctx.lineWidth = lit && !dim ? 2.2 : 1.2; ctx.strokeRect(...q); }
    });
    if (m === 0) plain(); else if (m < 0.99) texts(1 - smooth(0.95, 0.995, m));
    // the name of a block: in the middle while it is closed; opening, it moves up to stand above its circuit, as a chip's does
    if (inside.length) measure();
    const t = smooth(0.9, 0.995, m), size = mix(14, 17, t), names = [];
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    D.areas.forEach((A, a) => {
      if (!vis[a]) return; const b = boxAt(A, m), w = (b[2] - b[0]) * cam.s, h = (b[3] - b[1]) * cam.s, x = b[0] * cam.s + cam.x, y = b[1] * cam.s + cam.y;
      let sz = size, ls = wrap(A.title, sz, w - 16); while (t > 0 && sz > 9 && ls.some(l => textW(l, sz, 500) > w - 10)) { sz -= 0.5; ls = wrap(A.title, sz, w - 16); }
      const ws = ls.map(l => textW(l, sz, 500)), tw = Math.max(...ws), tops = drawn.flatMap(d => [d.q[0], d.q[d.q.length - 1]]).filter(p => Math.abs(p[1] - y) < 1 && p[0] > x && p[0] < x + w).map(p => p[0]);
      const at = [x, x + w - tw, ...tops.map(t => t + 9)].find(X => !tops.some(t => t > X - 7 && t < X + tw + 7)) ?? x;
      const hh = ls.length * sz * 0.6 + 2, box = d => [x + (w - tw) / 2 - 8, y + h / 2 + d - hh, x + (w + tw) / 2 + 8, y + h / 2 + d + hh];
      // a little up or down when a signal's name reaches the middle
      if (inside.length) { const own = inside.filter(p => fits(p) && p.q[0] > x - 2 && p.q[2] < x + w + 2 && p.q[1] > y - 2 && p.q[3] < y + h + 2).map(p => p.q), hit = d => own.filter(q => { const b = box(d); return q[0] < b[2] && q[2] > b[0] && q[1] < b[3] && q[3] > b[1]; }).length;
        lift[a] = [0, -8, 8, -16, 16, -24, 24, -32, 32].filter(d => Math.abs(d) + hh < h / 2 - 2).reduce((b, d) => hit(d) < hit(b) ? d : b, 0); }
      const up = lift[a] || 0, L = ls.map((l, i) => ({ l, x: mix(at, x + (w - ws[i]) / 2, t), y: mix(y - 6 - (ls.length - 1 - i) * sz * 1.15, y + h / 2 + up + (i - (ls.length - 1) / 2) * sz * 1.2 + sz * 0.35, t) }));
      names.push({ L, sz, dim: sel && lit && !lit.has(A.name), box: box(up) });
    });
    if (inside.length) paintPins(names.map(n => n.box));
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.textBaseline = "alphabetic"; ctx.textAlign = "left"; ctx.lineJoin = "round";
    for (const n of names) { textW("x", n.sz, 500); ctx.globalAlpha = n.dim ? 0.3 : 1; ctx.strokeStyle = INK.bg; ctx.lineWidth = 4; ctx.fillStyle = INK.ink; for (const { l, x, y } of n.L) { ctx.strokeText(l, x, y); ctx.fillText(l, x, y); } }
    ctx.globalAlpha = 1;
  }
  function areasOf(sel) {
    if (sel.areas) return sel.areas; const out = new Set();
    for (const ref of sel.parts) for (const rec of D.byRef.get(ref) || []) out.add(D.areas[rec.area].name);
    if (sel.kind !== "part") for (const l of lanes) if (l.w.some(w => touches(sel, w))) { out.add(l.a); out.add(l.b); }
    return out;
  }
  // ------------------------------------------------------------------ pointing
  function pick(x, y, r) {
    const wx = (x - cam.x) / cam.s, wy = (y - cam.y) / cam.s, a = D.areas.findIndex(A => inBox(boxAt(A), wx, wy));
    if (a >= 0) return closed(r) > 0.6 ? { kind: "block", id: "+" + D.areas[a].name } : undefined;
    let best = null, bd = 7;
    for (const d of drawn) for (let i = 0; i + 1 < d.q.length; i++) { const t = segDist(x, y, ...d.q[i], ...d.q[i + 1]); if (t < bd) { bd = t; best = d; } }
    if (!best) return null;
    const k2 = smooth(...KINDS, r), k3 = smooth(...WIRES, r), ws = k3 > 0.5 ? [best.w] : k2 > 0.5 ? best.l.w.filter(w => w.t === best.kind) : best.l.w;
    return { kind: "bundle", nets: [...new Set(ws.flatMap(w => w.n))], ws, l: best.l };
  }
  const nameOf = id => D.areas.find(A => A.name === id).title;
  function tip(h) {
    const by = new Map(); for (const w of h.ws) (by.get(w.t) || by.set(w.t, []).get(w.t)).push(bare(w.s));
    return `<div class="t-name">${esc(nameOf(h.l.a))} – ${esc(nameOf(h.l.b))}</div><div class="t-pins">${[...by].map(([t, ss]) => `${esc(t)}: ${esc(ss.filter(Boolean).join(" · "))}`).join("<br>")}</div>`;
  }
  return { load, prepare, boxAt, hold, put, fly, travel, onto, paint, pick, tip, closed, stretch, main: a => main[a], lanes: () => lanes, nameOf,
           unwarp: (x, y) => { const m = closed(K * cam.s), a = m > 0 ? D.areas.findIndex(A => inBox(boxAt(A, m), x, y)) : -1; if (a < 0) return [x, y]; const [u, v] = stretch(a, m).back(x, y), d = near(a, u, v, m); return [u - m * d[0], v - m * d[1]]; } };
}
