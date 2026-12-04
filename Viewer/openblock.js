"use strict";
// =====================================================================
// Variant C: the block diagram, and one block opened over the whole page, with the others in a panel.
// The overview (mynd_main.diagram.json) has the blocks of variant B, with a line of its own for every kind of signal, far
// enough from the next to point at. An open block shows its circuit as KiCad draws it (mynd_main.blocks.json). The panel on
// the left has the blocks it connects to, with one straight line per kind of signal, and, small, those it has nothing to do
// with. It can be hidden, for more room. Pointing at a line, here or in the circuit, lights everything attached to it.
// =====================================================================
function openBlock({ smooth, textW, wrap, circuit, litAreas, regionNames, glide, hops }) {
  let lanes = [], O = null, open = null, rects = new Map(), from = null, t0 = 0, hot = null, drawn = [], stubs = [], links = [], last = null, hidden = false, fade = true;
  const HIDE = "mynd-circuit-hide-blocks"; try { hidden = !!localStorage.getItem(HIDE); } catch {}
  async function load() {
    const [c, d] = await Promise.all(["mynd_main.blocks.json", "mynd_main.diagram.json"].map(async u => (await fetch(u, { cache: "no-cache" })).json()));
    D.areas = c.areas; lanes = d.lanes; O = d.overview;
  }
  const px = () => ctx.setTransform(DPR, 0, 0, DPR, 0, 0), areaOf = id => D.areas.find(a => a.name === id), title = id => areaOf(id).title;
  const colour = g => MULTI && g ? D.netMeta.groups[g][0] : INK.ink, clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const over = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
  const LEFT = 12, PAD = 10, GAP = 42, ROW = 16, SIDE = () => clamp(W * 0.12, 112, 170), PANEL = () => PAD + SIDE() + GAP;

  // ------------------------------------------------------------------ where everything is
  const other = l => l.a === open ? l.b : l.a, near = () => lanes.filter(l => l.a === open || l.b === open);
  // the neighbours, from top to bottom as in the overview, with a line for each kind of signal
  function sides() {
    return near().map(l => { const id = other(l), kinds = [...new Map(l.w.map(w => [w.t + w.g + w.to, w])).values()].map(w => ({ l, t: w.t, g: w.g, pw: w.pw, to: w.to, ws: l.w.filter(v => v.t === w.t && v.g === w.g && v.to === w.to) })); for (const k of kinds) k.n = [...new Set(k.ws.flatMap(w => w.n))]; return { l, id, kinds }; })
      .sort((p, q) => O.boxes[p.id][1] - O.boxes[q.id][1] || O.boxes[p.id][0] - O.boxes[q.id][0]);
  }
  const wide = () => W > 790;                // room for the title beside the search box
  // the circuit is drawn over the whole page; this is the part nothing lies on, where it is fitted
  function frame() {
    if (!open) return { x: 0, y: 0, w: W, h: H };
    const x = hidden ? 16 : LEFT + PANEL(), y = wide() ? 56 : 82;
    return { x, y, w: Math.max(80, W - x - 16), h: Math.max(80, H - y - 52) };
  }
  // blocks without a line to the open one: small, in rows below the others
  function small() {
    const ids = new Set(near().map(other)), list = [], x0 = LEFT + PAD, end = LEFT + PANEL() - PAD; let x = x0, row = 0;
    for (const a of D.areas) if (a.name !== open && !ids.has(a.name)) { const full = textW(a.title, 10.5), size = Math.min(10.5, 10.5 * (SIDE() - 8) / full), w = Math.min(SIDE(), full + 10); if (x + w > end && x > x0) { x = x0; row++; } list.push([a.name, { x, row, w, h: 18, small: 1, size }]); x += w + 5; }
    return { list, h: list.length ? (row + 1) * 22 + 4 : 0 };
  }
  function target() {
    if (!open) {
      const [w, h] = O.size, u = Math.min((W - 64) / w, (H - 138) / h), x0 = (W - w * u) / 2, y0 = 70 + (H - 138 - h * u) / 2, R = new Map();
      for (const [id, b] of Object.entries(O.boxes)) R.set(id, { x: x0 + b[0] * u, y: y0 + b[1] * u, w: (b[2] - b[0]) * u, h: (b[3] - b[1]) * u });
      R.u = u; R.at = ([x, y]) => [x0 + x * u, y0 + y * u]; return R;
    }
    const F = frame(), R = new Map([[open, { x: 0, y: 0, w: W, h: H }]]), L = sides(), S = small(), room = F.h - 2 * PAD - S.h;
    const want = L.map(n => 30 + n.kinds.length * ROW), sum = want.reduce((p, q) => p + q, 0), gaps = Math.max(1, L.length - 1), f = Math.min(1, (room - 6 * gaps) / sum), gap = clamp((room - sum * f) / gaps, 6, 12);
    let y = F.y + PAD; L.forEach((n, i) => { const h = want[i] * f; R.set(n.id, { x: LEFT + PAD, y, w: SIDE(), h, n, f }); y += h + gap; });
    for (const [id, q] of S.list) { q.y = y + q.row * 22; R.set(id, q); }
    R.P = { x: LEFT, y: F.y, w: PANEL(), h: y + (S.h ? S.h - 8 : -gap) + PAD - F.y };
    if (hidden) for (const q of [R.P, ...[...R].filter(([id]) => id !== open).map(([, q]) => q)]) q.x -= LEFT + PANEL() + 8;         // off the left edge
    return R;
  }
  // where the camera is when the whole circuit is in view; of what does not fit, the main part
  function home() {
    const A = areaOf(open), b = A.box, F = frame(), s = Math.max(fitScale(b, 16), 0.28 / K), m = ((D.byRef.get(A.main) || []).find(x => D.areas[x.area] === A) || { box: b }).box;
    const mid = (i, len) => { const half = len / 2 / s - 8; return b[i + 2] - b[i] < 2 * half + 16 ? (b[i] + b[i + 2]) / 2 : clamp((m[i] + m[i + 2]) / 2, b[i] + half, b[i + 2] - half); };
    return { s, x: F.x + F.w / 2 - mid(0, F.w) * s, y: F.y + F.h / 2 - mid(1, F.h) * s };
  }
  function move() { const step = () => { paint(); if (performance.now() - t0 < 380) requestAnimationFrame(step); else { from = null; paint(); } }; from = new Map(rects); from.P = rects.P; fade = true; t0 = performance.now(); return step; }
  function show(id, fly = true) {
    const step = move(); open = id && areaOf(id) ? id : null; hot = null; history.replaceState(null, "", open ? "#" + open : location.pathname + location.search);
    if (open) { last = open; D.extent = areaOf(open).box; if (fly) { anim = null; Object.assign(cam, home()); } }
    step();
  }
  const whole = () => !!open && Math.abs(cam.s / home().s - 1) < 0.03;
  // the other blocks, there or not; a circuit that was shown whole takes the room this gives
  function toggle() {
    const was = whole(), step = move(); hidden = !hidden; hot = null; fade = false; try { localStorage.setItem(HIDE, hidden ? "1" : ""); } catch {}
    if (was) glide(home()); step();
  }

  // ------------------------------------------------------------------ the overview
  const touches = (sel, l) => l.n.some(n => sel.nets.has(n));
  function arrow(q, e, thick) { const [x, y] = q[e ? q.length - 1 : 0], [u, v] = q[e ? q.length - 2 : 1], dx = Math.sign(Math.round(x - u)), dy = Math.sign(Math.round(y - v)), h = thick * 1.2 + 1, L = 2 * h; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x - dx * L - dy * h, y - dy * L - dx * h); ctx.lineTo(x - dx * L + dy * h, y - dy * L + dx * h); ctx.fill(); }
  function paintOverview(sel, lit, moving) {
    px(); ctx.lineJoin = "round"; ctx.lineCap = "butt"; drawn = []; const pins = new Map([...rects.keys()].map(id => [id, []])), block = sel && sel.kind === "block" ? sel.id.slice(1) : null;
    const on = l => hot ? l === hot || l.n.some(n => hot.n.includes(n)) : !sel || (block ? l.a === block || l.b === block : touches(sel, l));
    const keep = !sel && !hot ? null : new Set([...(hot ? [] : lit || []), ...O.lines.filter(on).flatMap(l => [l.a, l.b])]);
    if (!moving) for (const l of O.lines.slice().sort((a, b) => on(a) - on(b))) {
      const q = l.p.map(rects.at), thick = (l.pw ? 4 : 2.5) + (l === hot ? 1.5 : 0); ctx.globalAlpha = on(l) ? 1 : 0.13; ctx.strokeStyle = ctx.fillStyle = colour(l.g); ctx.lineWidth = thick;
      ctx.beginPath(); q.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); ctx.stroke(); if (l.to) arrow(q, l.to === l.b, thick); drawn.push({ l, q, c: colour(l.g), w: thick, o: on(l) ? 1 : 0.13, id: l });
      // what a line carries stands inside the block, as a pin's name does
      for (const [[x, y], [u, v], id] of [[q[0], q[1], l.a], [q[q.length - 1], q[q.length - 2], l.b]]) { ctx.font = `400 10px ${FACE.mono}`; const w = ctx.measureText(l.t).width, dx = Math.sign(Math.round(x - u)), dy = Math.sign(Math.round(y - v));
        pins.get(id).push({ l, x, y, dx, dy, w, q: dx ? [dx > 0 ? x : x - w - 6, y - 5, dx > 0 ? x + w + 6 : x, y + 5] : [x - 5, dy > 0 ? y : y - w - 6, x + 5, dy > 0 ? y + w + 6 : y] }); }
    }
    if (!moving) hops(drawn);
    for (const [id, b] of rects) {
      const dim = keep && !keep.has(id); ctx.globalAlpha = 1; ctx.fillStyle = INK.bg; ctx.fillRect(b.x, b.y, b.w, b.h);
      ctx.globalAlpha = dim ? 0.3 : 1; ctx.strokeStyle = INK.ink; ctx.lineWidth = block === id ? 2.4 : 1.2; ctx.strokeRect(b.x, b.y, b.w, b.h);
      // the name: in the middle, or as near to it as the pins allow
      let size = clamp(rects.u || 15, 11, 17), ls = wrap(title(id), size, b.w - 16); while (size > 9 && ls.some(l => textW(l, size, 500) > b.w - 10)) { size -= 0.5; ls = wrap(title(id), size, b.w - 16); }
      const w = Math.max(...ls.map(l => textW(l, size, 500))) / 2 + 5, h = ls.length * size * 0.6 + 1, P = pins.get(id) || []; let best = null;
      for (let dy = 0; dy <= b.h / 2 - h - 2; dy += 4) for (const sy of [-1, 1]) for (let dx = 0; dx <= b.w / 2 - w - 2; dx += 6) for (const sx of [-1, 1]) {
        const x = b.x + b.w / 2 + dx * sx, y = b.y + b.h / 2 + dy * sy, c = P.filter(p => over(p.q, [x - w, y - h, x + w, y + h])).length * 1000 + dy + dx * 1.5; if (!best || c < best.c) best = { c, x, y }; }
      const { x, y } = best || { x: b.x + b.w / 2, y: b.y + b.h / 2 }, taken = [[x - w, y - h, x + w, y + h]];
      ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillStyle = INK.ink; ls.forEach((l, i) => { textW(l, size, 500); ctx.fillText(l, x, y + (i - (ls.length - 1) / 2) * size * 1.2); });
      ctx.textAlign = "left"; ctx.font = `400 10px ${FACE.mono}`;
      for (const p of P) { if (taken.some(t => over(t, p.q)) || p.q[0] < b.x - 1 || p.q[2] > b.x + b.w + 1 || p.q[1] < b.y - 1 || p.q[3] > b.y + b.h + 1) continue; taken.push(p.q);
        if (p.dy) ctx.setTransform(0, -DPR, DPR, 0, p.x * DPR, (p.y + p.dy * 5) * DPR); else ctx.setTransform(DPR, 0, 0, DPR, (p.x + p.dx * 5) * DPR, p.y * DPR);
        ctx.globalAlpha = on(p.l) ? 1 : 0.15; ctx.fillStyle = colour(p.l.g); ctx.fillText(p.l.t, p.dx < 0 || p.dy > 0 ? -p.w : 0, 0.5); px(); }
    }
    ctx.globalAlpha = 1;
  }

  // ------------------------------------------------------------------ one block open
  function paintOpen(sel, lit, k) {
    const F = rects.get(open), vis = D.areas.map(a => a.name === open), o = fade ? smooth(0.5, 1, k) : 1, P = rects.P, shown = sel && sel.kind === "block" ? null : sel; stubs = [];
    // a neighbour pointed at: only its own lines; a line pointed at: every line it is attached to
    const on = c => hot && hot.block ? c.l === hot.l : !shown || c.n.some(n => shown.nets.has(n));
    px(); ctx.save(); ctx.beginPath(); ctx.rect(F.x, F.y, F.w, F.h); ctx.clip(); if (o > 0) { circuit(K * cam.s, shown, vis, o); regionNames(vis, o * (shown ? 0.3 : 1)); } ctx.restore();
    px(); ctx.strokeStyle = INK.ink; ctx.lineWidth = 1.2; if (k < 1) ctx.strokeRect(F.x, F.y, F.w, F.h);
    if (!hidden || k < 1) { ctx.globalAlpha = from && !from.P ? k : 1; ctx.fillStyle = INK.bg; ctx.fillRect(P.x - LEFT, P.y - LEFT, P.w + LEFT, P.h + LEFT); ctx.strokeStyle = INK.ink3; ctx.lineWidth = 1; ctx.strokeRect(P.x, P.y, P.w, P.h); }
    ctx.globalAlpha = 1; ctx.lineCap = "butt"; ctx.lineJoin = "round";
    for (const [id, q] of rects) {
      if (id === open || (hidden && k === 1)) continue; const n = q.n, strong = sel && ((n && n.kinds.some(on)) || (lit && lit.has(id) && !(hot && hot.block && sel.kind !== "block"))), dim = sel && !strong;
      px(); ctx.globalAlpha = 1; ctx.fillStyle = INK.bg; ctx.fillRect(q.x, q.y, q.w, q.h); ctx.globalAlpha = dim ? 0.3 : 1;
      ctx.strokeStyle = q.small && !strong ? INK.ink3 : INK.ink; ctx.lineWidth = strong ? 2 : q.small ? 1 : 1.2; ctx.strokeRect(q.x, q.y, q.w, q.h); ctx.textBaseline = "middle"; ctx.fillStyle = q.small ? INK.ink2 : INK.ink;
      if (q.small) { ctx.textAlign = "center"; textW(title(id), q.size); ctx.fillText(title(id), q.x + q.w / 2, q.y + q.h / 2 + 0.5); continue; }
      let size = 13, ls = [title(id)]; while (size > 10.5 && textW(ls[0], size, 500) > q.w - 14) size -= 0.5; if (textW(ls[0], size, 500) > q.w - 14) ls = wrap(ls[0], size, q.w - 14);
      textW("x", size, 500); ctx.textAlign = "left"; ls.forEach((t, i) => ctx.fillText(t, q.x + 7, q.y + (14 + (i - (ls.length - 1) / 2) * 12) * q.f));
      if (k < 1 && fade) continue;
      // one line per kind of signal, named where it leaves the block
      n.kinds.forEach((c, i) => { const x0 = q.x + q.w, x1 = P.x + P.w, y = q.y + (28 + (i + 0.5) * ROW) * q.f, yes = on(c), thick = (c.pw ? 4 : 2.5) + (sel && yes ? 1 : 0), pts = [[x0, y], [x1, y]];
        ctx.globalAlpha = yes ? 1 : 0.13; ctx.strokeStyle = ctx.fillStyle = colour(c.g); ctx.lineWidth = thick; ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke(); if (c.to) arrow(pts, c.to === open, thick); stubs.push({ c, q: pts });
        ctx.font = `400 ${Math.min(11, ROW * q.f)}px ${FACE.mono}`; ctx.textAlign = "right"; ctx.fillText(c.t || "other", x0 - 6, y + 0.5); });
    }
    ctx.globalAlpha = 1; ctx.textAlign = "left"; ctx.textBaseline = "alphabetic"; const w = textW(title(open), 16, 500), y = wide() ? 33 : 68; let x = wide() ? 358 : 16;
    const go = [["all blocks", () => show(null)], [hidden ? "show other blocks" : "hide other blocks", toggle]], all = go.reduce((s, [t]) => s + textW(t, 12) + 16, w);
    ctx.fillStyle = INK.bg; ctx.fillRect(0, 0, x + all, y + 17); textW(title(open), 16, 500); ctx.fillStyle = INK.ink; ctx.fillText(title(open), x, y); x += w + 16;
    for (const [t, f] of go) { const bw = textW(t, 12); ctx.fillStyle = INK.ink2; ctx.fillText(t, x, y); ctx.fillRect(x, y + 2, bw, 1); links.push({ go: f, q: [x - 6, y - 17, x + bw + 6, y + 8] }); x += bw + 16; }
  }
  function paintAll(sel) {
    const goal = target(), k = from ? smooth(0, 1, (performance.now() - t0) / 360) : 1; links = [];
    if (k < 1) { const R = new Map([...goal].map(([id, q]) => { const p = from.get(id) || q, m = {}; for (const c of "xywh") m[c] = p[c] + (q[c] - p[c]) * k; return [id, { ...q, ...m }]; })); R.u = goal.u; R.at = goal.at; R.P = goal.P && from.P ? { ...goal.P, x: from.P.x + (goal.P.x - from.P.x) * k, h: from.P.h + (goal.P.h - from.P.h) * k } : goal.P; rects = R; } else rects = goal;
    const lit = sel && litAreas(sel); if (open) paintOpen(sel, lit, k); else paintOverview(sel, lit, k < 1); px(); ctx.globalAlpha = 1;
  }

  // ------------------------------------------------------------------ pointing
  function nearest(list, x, y, max) { let best = null, bd = max; for (const d of list) for (let i = 0; i + 1 < d.q.length; i++) { const t = segDist(x, y, ...d.q[i], ...d.q[i + 1]); if (t < bd) { bd = t; best = d; } } return best; }
  const partsOn = nets => [...new Set(nets.flatMap(n => [...(D.netParts.get(n) || [])]))];
  const line = (nets, ws, l, more) => ({ kind: "bundle", nets, parts: partsOn(nets), ws, l, ...more });
  function pick(x, y) { const was = hot && hot.key; hot = null; const h = find(x, y); if (was !== (hot && hot.key)) draw(); return h; }
  function find(x, y) {
    for (const { q, go } of links) if (x > q[0] && x < q[2] && y > q[1] && y < q[3]) return { kind: "back", go };
    if (open) {
      const d = nearest(stubs, x, y, ROW / 2); if (d) { hot = { l: d.c.l, key: d.c.l.a + d.c.l.b + d.c.t + d.c.g }; return line(d.c.n, d.c.ws, d.c.l); }
      for (const [id, q] of rects) if (id !== open && x > q.x && x < q.x + q.w && y > q.y && y < q.y + q.h) {
        if (!q.n) return { kind: "block", id: "+" + id };
        // the name of a line counts as the line; the rest of the block as all its lines
        const i = Math.floor(((y - q.y) / q.f - 28) / ROW), c = q.n.kinds[i], l = q.n.l; if (c && x > q.x + q.w - 80) { hot = { l, key: l.a + l.b + c.t + c.g }; return line(c.n, c.ws, l, { block: id }); }
        hot = { l, block: id, key: id }; return line([...new Set(l.w.flatMap(w => w.n))], l.w, l, { block: id }); }
      const q = rects.P; return x > q.x && x < q.x + q.w && y > q.y && y < q.y + q.h ? null : undefined;
    }
    for (const [id, q] of rects) if (x > q.x && x < q.x + q.w && y > q.y && y < q.y + q.h) return { kind: "block", id: "+" + id };
    const d = nearest(drawn, x, y, Math.max(6, rects.u * 0.5)); if (!d) return null; hot = d.l; hot.key = d.l.a + d.l.b + d.l.t + d.l.g;
    return line(d.l.n, lanes.find(l => l.a === d.l.a && l.b === d.l.b).w.filter(w => w.t === d.l.t && w.g === d.l.g), d.l);
  }
  // a signal in the circuit goes on past the parts in series with it, to the other blocks
  function attached(sel) {
    if (!sel || sel.kind !== "net") return sel; const nets = new Set(sel.nets);
    for (const l of lanes) for (const w of l.w) if (!w.pw && w.n.some(n => sel.nets.has(n))) for (const n of w.n) if (shortName(n) || new Set(partsOn([n]).flatMap(r => (D.byRef.get(r) || []).map(x => x.area))).size > 1) nets.add(n);
    return nets.size === sel.nets.size ? sel : groupSel([...nets], partsOn([...nets]));
  }
  // what a line means: its kind, and what each wire in it does
  function tip(h) {
    const by = new Map(); for (const w of h.ws) (by.get(w.t) || by.set(w.t, []).get(w.t)).push(w);
    const to = h.ws.length && h.ws.every(w => w.to === h.ws[0].to) && h.ws[0].to, [a, b] = to === h.l.a ? [h.l.b, h.l.a] : [h.l.a, h.l.b];
    const row = w => { const n = w.n.find(n => shortName(n) === w.s) ?? w.n[0], d = netDesc(n); return `${esc(plain(w.s))}${d ? `: ${esc(d)}` : ""}`; };
    return `<div class="t-name">${esc(by.size === 1 ? [...by.keys()][0] || "connection" : title(a) + " – " + title(b))}</div>` + (by.size === 1 ? `<div class="t-desc">${esc(title(a))} ${to ? "→" : "–"} ${esc(title(b))}</div>` : "") +
      (by.size === 1 && h.ws[0] ? `<div class="t-net">${esc(D.netMeta.groups[h.ws[0].g][3] || "")}</div>` : "") + `<div class="t-pins">${[...by].map(([t, ws]) => by.size === 1 ? ws.map(row).join("<br>") : `${esc(t)}: ${ws.map(w => esc(plain(w.s))).join(" · ")}`).join("<br>")}</div>`;
  }
  return { load, show, toggle, home, frame, get whole() { return whole(); }, get last() { return last; }, target, paint: paintAll, pick, tip, title, attached, lines: () => O.lines, get open() { return open; }, set open(v) { open = v; } };
}
