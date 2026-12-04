"use strict";
// =====================================================================
// Three ways to read the circuit, to choose from: ?variant=a | b | c   (without it the page is as it was; V is null)
//   a  map          KiCad's drawing; zooming out drops parts by role, named boxes and block names take their place
//   b  morph        one drawing that is a schematic up close and a block diagram from afar (morph.js)
//   c  open a block: the block diagram stays; one block opens in the middle, the others stay around it (openblock.js)
// Data: roles and blocks from tools/roles.py and tools/blocks.py. The drawing, search and selection are schematic.html's.
// =====================================================================
const VARIANT = (v => ["a", "b", "c"].includes(v) ? v : "")((new URLSearchParams(location.search).get("variant") || "").toLowerCase());
if (VARIANT) document.documentElement.dataset.variant = VARIANT;
const V = VARIANT && (() => {
  const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  const A = VARIANT === "a", B = VARIANT === "b", C = VARIANT === "c";
  // r = screen pixels per drawing unit. Where each step of detail comes in (from → to, fading):
  const STEP = { same: [0.62, 0.8],        // parts that are the same everywhere (100 nF at a pin, test points)
                 follow: [0.2, 0.28],      // parts that follow from other choices; below "boxed" a named box stands in for them
                 boxed: [0.47, 0.53] };
  const SMALLEST = 9;                      // px: text never gets smaller than this; it gives way instead
  const detail = r => [1, smooth(...STEP.follow, r), smooth(...STEP.same, r)];
  let blocks = new Map(), order = [], boxed = [], cache = { key: "" };
  let hoverBlock = null, regions = [], bodies = [];
  const textW = (s, size, w = 400) => { ctx.font = `${w} ${size}px "IBM Plex Sans", sans-serif`; return ctx.measureText(s).width; };
  function wrap(s, size, max) { const out = []; for (const w of s.split(" ")) { const l = out.length ? out[out.length - 1] + " " + w : w; if (out.length && textW(l, size, 500) <= max) out[out.length - 1] = l; else out.push(w); } return out; }
  const O = C ? openBlock({ smooth, textW, wrap, circuit: (...a) => circuit(...a), litAreas: s => litAreas(s), regionNames: (vis, o) => regionNames(vis, o, null), glide: to => glide(to), hops: l => hops(l) }) : null;
  const M = B ? morph({ smooth, detail, textW, wrap, whole: s => whole(s), hops: l => hops(l) }) : null;

  // ------------------------------------------------------------------ data
  async function load() {
    if (A) return; await (B ? M : O).load();
  }
  const lodOf = new Map();
  function prepare() {
    for (const a of D.areas) for (const p of a.parts) if (p.blk) { (blocks.get(p.blk) || blocks.set(p.blk, new Set()).get(p.blk)).add(p.r); lodOf.set(p.r, p.lod); }
    boxed = D.areas.map(a => new Set((a.boxes || []).flatMap(x => x.r)));
    // how much each text matters: names, pins that lead somewhere, values that were chosen, other values, designators
    const leads = new Map();
    for (const [n, nodes] of D.nets.map((name, n) => [n, D.netNodes[name] || []])) {
      const rs = [...new Set(nodes.map(x => x[0]))]; leads.set(n, shortName(n) ? 2 : rs.filter(r => lodOf.get(r) === 0).length > 1 ? 1 : 0); }
    const netOfPin = new Map(); for (const a of D.areas) for (const p of a.parts) for (const q of p.p) netOfPin.set(p.r + "|" + q[2], q[4]);
    for (const t of TEXTS) {
      if (t.pin) t.leads = netOfPin.get(t.part + "|" + t.pin) ?? -1;
      const kind = (D.byRef.get(t.part) || [{ part: {} }])[0].part;
      t.pr = t.lvl === "title" ? 100 : t.lvl === "tag" ? 90
        : t.lvl === "pin" ? (t.role === "lead" ? 80 : /^P\d/.test(t.part) ? 45 : [40, 78, 86][leads.get(netOfPin.get(t.part + "|" + t.pin)) ?? 0])
        : t.lvl === "ref" ? 15 : kind.k === "box" ? 25 : kind.role === "sets a value" ? 72 : kind.lod === 0 ? 68 : kind.lod === 1 ? 55 : 30;
      const recs = D.byRef.get(t.part); t.below = t.base === "alphabetic" && t.lvl !== "title" && recs && kind.k !== "box" && t.y > (recs[0].box[1] + recs[0].box[3]) / 2 + 0.6;
    }
    for (const recs of D.byRef.values()) for (const rec of recs) { if (rec.part.k === "box" || !rec.prims) continue;        // values stay off the symbols
      const b = [1e9, 1e9, -1e9, -1e9]; for (let i = rec.prims[0]; i < rec.prims[1]; i++) { const p = PRIMS[i]; if (p.role !== "body" || !p.box) continue; b[0] = Math.min(b[0], p.box[0]); b[1] = Math.min(b[1], p.box[1]); b[2] = Math.max(b[2], p.box[2]); b[3] = Math.max(b[3], p.box[3]); }
      if (b[0] < b[2]) bodies.push({ a: rec.prims[1] > rec.prims[0] ? PRIMS[rec.prims[0]].a : 0, lod: rec.part.lod || 0, b, d: rec.part.d || [0, 0] }); }
    // beside its part, or off to one side when a line is in the way
    for (const { lab: L, a, i } of TEXTS) if (L && !i) {
      const free = q => !OBST[a].some(o => q[0] < o[2] - 0.05 && q[2] > o[0] + 0.05 && q[1] < o[3] - 0.05 && q[3] > o[1] + 0.05), h = 4 * TEXTSCALE * K, w = monoW(L.lines[0], 9);
      L.off = L.horiz || free(L.anc === "left" ? [L.x, L.cy - h, L.x + w, L.cy + h] : [L.x - w, L.cy - h, L.x, L.cy + h]) ? 0 : L.row ? L.y - L.cy - 3 * TEXTSCALE * K : L.y - L.cy + TEXTSCALE * K;
      L.mid = !L.horiz || !L.row || free([L.cx - L.w1 / 2, L.slot[1], L.cx + L.w1 / 2, L.slot[3]]) ? 0 : (L.slot[0] + L.slot[2]) / 2 - L.cx;
    }
    order = TEXTS.slice().sort((x, y) => y.pr - x.pr);
    if (B) M.prepare();
    findCrossings();
    D.areas.forEach((a, ai) => {      // broad names for when the detail is gone, as countries on a map
      const by = new Map();
      for (const p of a.parts) if (p.blk && p.role === "function" && !/^P\d/.test(p.r)) { const b = by.get(p.blk) || by.set(p.blk, [1e9, 1e9, -1e9, -1e9, 0]).get(p.blk);
        b[0] = Math.min(b[0], p.b[0] + a.ox); b[1] = Math.min(b[1], p.b[1] + a.oy); b[2] = Math.max(b[2], p.b[2] + a.ox); b[3] = Math.max(b[3], p.b[3] + a.oy); }
      const own = !A && (a.parts.find(p => p.r === a.main) || {}).blk;
      for (const [id, b] of by) if (id !== own && (A || by.size > 1)) regions.push({ id, a: ai, b, d: (a.parts.find(p => p.blk === id && p.d) || { d: [0, 0] }).d });
    });
  }
  const title = id => id[0] === "+" ? (D.areas.find(a => a.name === id.slice(1)) || { title: id }).title : (D.blocks.find(b => b.id === id) || { title: id }).title;
  function blockSel(id) {
    const area = id[0] === "+" ? D.areas.find(a => a.name === id.slice(1)) : null;       // a block of the diagram
    const parts = area ? new Set(area.parts.filter(p => p.blk).map(p => p.r)) : blocks.get(id) || new Set(), nets = new Set();
    D.nets.forEach((name, n) => { const rs = (D.netNodes[name] || []).map(x => x[0]).filter(r => lodOf.has(r)); if (rs.length && rs.every(r => parts.has(r))) nets.add(n); });
    const areas = !A && new Set(D.areas.filter(a => a.parts.some(p => parts.has(p.r))).map(a => a.name));
    return { kind: "block", id, parts, nets, fromNet: false, areas };
  }
  function litAreas(sel) {                 // variant c: the blocks of the diagram a selection touches
    if (sel.kind === "block") return sel.areas;
    const out = new Set(); for (const r of sel.parts) for (const rec of D.byRef.get(r) || []) out.add(D.areas[rec.area].name);
    if (sel.kind !== "part") for (const l of O.lines()) if (l.n.some(n => sel.nets.has(n))) { out.add(l.a); out.add(l.b); }
    return out;
  }
  // the blocks a selection touches
  function litBlocks(sel) {
    if (hoverBlock && !sel) return new Set([hoverBlock]);
    if (!sel) return null;
    if (sel.kind === "block") return new Set([sel.id]);
    const out = new Set(); for (const [id, rs] of blocks) for (const r of sel.parts) if (rs.has(r)) { out.add(id); break; }
    return out.size ? out : null;
  }

  // ------------------------------------------------------------------ text: what matters most gets the room
  // a part's value sits centred on the part; with its number beside or under it, the two are centred together
  const numbered = (t, r) => !/^(R|C|L|FB)\d/.test(t.part) || r >= SHOW_AT.ref;
  function labelAt(t, i, both, size, X, Y, r) {
    const L = t.lab, cw = size * 0.6, len = L.lines.map(s => bare(s).length * cw), s = cam.s, side = Math.sign(L.x - L.cx) * Math.max(Math.abs(L.x - L.cx) * s, L.hh * K * s + 3.5), total = len[0] + cw + (len[1] || 0);
    if (!L.horiz) {                                    // beside an upright part
      const y = Y + L.off * s; if (!both) return { x: X + side, y, align: L.anc, base: "middle" };
      if (!L.row) return { x: X + side, y: y + (i ? 0.5 : -0.5) * size, align: L.anc, base: "middle" };
      return { x: X + side + (L.anc === "left" ? (i ? len[0] + cw : 0) : (i ? 0 : -len[1] - cw)), y, align: L.anc, base: "middle" };
    }
    const near = Y + (L.y - L.cy + (L.up && !L.row && L.lines.length > 1 ? 9 * TEXTSCALE * K : 0)) * s + (L.up ? 0 : Math.max(0, size * 0.75 - 7 * TEXTSCALE * r));      // above or under a lying part
    if (!both) return { x: X, y: near, align: "center", base: "alphabetic" };
    if (!L.row) return { x: X, y: near + (L.up ? (i ? 0 : -size) : i ? size : 0), align: "center", base: "alphabetic" };
    return { x: X + L.mid * s - total / 2 + (i ? len[0] + cw : 0), y: near, align: "left", base: "alphabetic" };
  }
  function placeTexts(r, vis) {
    const key = r.toFixed(4) + vis.join(); if (key === cache.key) return cache.list;
    const m = B ? M.closed(r) : 0, warp = m > 0 ? D.areas.map((_, a) => M.stretch(a, m)) : null, d = detail(r), cover = m > 0 ? 0 : 1 - smooth(...STEP.boxed, r), grid = new Map(), list = [], G = 48;
    const cells = (q, f) => { for (let i = Math.floor(q[0] / G); i <= Math.floor(q[2] / G); i++) for (let j = Math.floor(q[1] / G); j <= Math.floor(q[3] / G); j++) if (f(i + "," + j)) return true; return false; };
    const taken = q => cells(q, k => (grid.get(k) || []).some(o => q[0] < o[2] && q[2] > o[0] && q[1] < o[3] && q[3] > o[1]));
    const take = q => { cells(q, k => { (grid.get(k) || grid.set(k, []).get(k)).push(q); }); };
    if (cover > 0.5) D.areas.forEach((a, i) => { if (vis[i] && d[1] > 0.5) for (const b of a.boxes || []) take([(b.b[0] + a.ox) * cam.s, (b.b[1] + a.oy) * cam.s, (b.b[2] + a.ox) * cam.s, (b.b[3] + a.oy) * cam.s]); });
    if ((A && r < 0.43) || (B && m < 0.2) || C) for (const g of regions) { if (!vis[g.a]) continue;
      const w = textW(title(g.id), 13, 500), x = warp ? warp[g.a].x(g.b[0] + m * g.d[0]) - cam.x : g.b[0] * cam.s; let y = (warp ? warp[g.a].y(g.b[1] + m * g.d[1]) - cam.y : g.b[1] * cam.s) - 12; while (taken([x, y - 13, x + w, y + 3])) y -= 4; take([x - 3, y - 14, x + w + 3, y + 4]); g.at = [x, y]; }
    const solid = new Map(), hits = q => cells(q, k => (solid.get(k) || []).some(o => q[0] < o[2] && q[2] > o[0] && q[1] < o[3] && q[3] > o[1]));
    for (const { a, lod, b, d: to } of bodies) if (vis[a] && d[lod] > 0.5) { const S = warp && warp[a], x = (b[0] + b[2]) / 2 + (S ? m * to[0] : 0), y = (b[1] + b[3]) / 2 + (S ? m * to[1] : 0), k = S ? S.k(x, y) : 1, hw = (b[2] - b[0]) / 2 * k * cam.s - 1.5, hh = (b[3] - b[1]) / 2 * k * cam.s - 1.5, cx = S ? S.x(x) - cam.x : x * cam.s, cy = S ? S.y(y) - cam.y : y * cam.s, q = [cx - hw, cy - hh, cx + hw, cy + hh]; if (q[0] < q[2] && q[1] < q[3]) cells(q, k => { (solid.get(k) || solid.set(k, []).get(k)).push(q); }); }
    for (const t of order) {
      if (!vis[t.a] || d[t.lod || 0] < 0.5 || (cover > 0.5 && boxed[t.a].has(t.part))) continue;
      const size = r >= 1 ? t.px * Math.min(r, GROW_MAX) : Math.max(SMALLEST, t.px * Math.pow(r, 0.3)), f = size / t.px, own = warp && t.part === D.areas[t.a].main;
      // when a block closes, a pin that is only a number (PA5, 13) says what is on it instead, and the name beside it goes
      const says = own && m > 0.4 && t.leads >= 0 && !isGround(t.leads) && shortName(t.leads) && /^(P[A-F]?\d+|\d+)$/.test(t.s), s = says ? shortName(t.leads) : t.full || t.s;
      if (t.lvl !== "title" && t.lvl !== "tag" && r < (B ? 0.15 : C ? 0.26 : 0.33)) continue;
      if (t.lvl === "ref" && !numbered(t, r)) continue;      // 10k says more than R21
      if (warp && t.lvl !== "tag" && !own && (r < 0.24 || warp[t.a].k(t.x + m * t.d[0], t.y + m * t.d[1]) < 0.7)) continue;
      if (own && t.lvl !== "pin" && m > 0.25) continue;
      if (B && t.lvl === "ref" && r < 1 && D.byRef.get(t.part)?.[0].part.inl) continue;      // on a line between two others: no room
      if (warp && t.lvl === "tag" && warp[t.a].k(t.x + m * t.d[0], t.y + m * t.d[1]) < 0.5) continue;        // squeezed into the edge of its block
      if (t.lab) {
        const L = t.lab, X = warp ? warp[t.a].x(L.cx + m * t.d[0]) - cam.x : L.cx * cam.s, Y = warp ? warp[t.a].y(L.cy + m * t.d[1]) - cam.y : L.cy * cam.s;
        const at = (i, both) => { const p = labelAt(t, i, both, size, X, Y, r), w = bare(L.lines[i]).length * size * 0.6, x = p.align === "left" ? p.x : p.align === "right" ? p.x - w : p.x - w / 2, y = p.base === "middle" ? p.y - size * 0.4 : p.y - size * 0.8; return { ...p, q: [x, y, x + w, y + size * 0.8] }; };
        const ok = p => !taken([p.q[0] - 1, p.q[1], p.q[2] + 1, p.q[3]]) && !hits(L.horiz ? p.q : [p.q[0] - 1, p.q[1] - 2, p.q[2] + 1, p.q[3] + 2]);
        if (t.i) continue;                               // placed along with the value
        const pair = L.lines.length > 1 && numbered(t, r) && !(B && r < 1 && D.byRef.get(t.part)?.[0].part.inl) ? [at(0, true), at(1, true)] : null, show = pair && pair.every(ok) ? pair : [at(0, false)].filter(ok);
        show.forEach((p, i) => { take(p.q); list.push({ t, s: L.lines[i], size, x: p.x, y: p.y, col: i ? "ink2" : t.col, align: p.align, base: p.base }); }); continue;
      }
      const tx = warp ? warp[t.a].x(t.x + m * t.d[0]) - cam.x : t.x * cam.s, ty = warp ? warp[t.a].y(t.y + m * t.d[1]) - cam.y : t.y * cam.s;
      const w = bare(s).length * size * (t.face === "name" ? 0.56 : 0.6), h = size * (t.lvl === "pin" ? (m > 0 ? 0.95 : 0.6) : 0.8), x = tx + (t.dx || 0) * f;
      const y = ty + (t.dy || 0) * f + (t.below ? Math.max(0, size * 0.75 - 7 * TEXTSCALE * r) : 0);
      const a0 = t.align === "left" ? 0 : t.align === "right" ? -w : -w / 2, b0 = t.base === "middle" ? -h / 2 : t.base === "top" ? 0 : -h;
      const q = t.angle ? [x + b0, y - a0 - w, x + b0 + h, y - a0] : [x + a0, y + b0, x + a0 + w, y + b0 + h];
      if (warp && t.lvl === "tag") { const F = M.boxAt(D.areas[t.a], m); if (q[0] < F[0] * cam.s - 3 || q[2] > F[2] * cam.s + 3 || q[1] < F[1] * cam.s - 3 || q[3] > F[3] * cam.s + 3) continue; }       // inside its block
      if (taken([q[0] - 1, q[1], q[2] + 1, q[3]]) || ((t.lvl === "value" || t.lvl === "ref") && hits(q))) continue;
      take(q); list.push({ t, s, size, x, y, col: says ? t.leads : t.col });
    }
    cache = { key, list }; return list;
  }
  function paintTexts(r, sel, vis, alpha) {
    lastFont = ""; ctx.lineJoin = "round"; 
    // first what keeps the lines behind the text apart from it, then the text, so no text cuts into another
    for (const halo of [true, false]) for (const { t, s, size, x: X, y: Y, col, align = t.align, base = t.base } of placeTexts(r, vis)) {
      const x = X + cam.x, y = Y + cam.y; if (x < -300 || x > W + 300 || y < -200 || y > H + 200) continue;
      ctx.globalAlpha = alpha * (sel && !litTest(sel, t.role, t.net, t.part) ? 0.15 : 1);
      const font = `${t.face === "name" ? 500 : 400} ${size.toFixed(1)}px ${FACE[t.face === "name" ? "name" : "mono"]}`;
      if (font !== lastFont) { ctx.font = font; lastFont = font; }
      ctx.textAlign = align; ctx.textBaseline = base;
      if (t.angle) ctx.setTransform(0, -DPR, DPR, 0, x * DPR, y * DPR); else ctx.setTransform(DPR, 0, 0, DPR, x * DPR, y * DPR);
      if (halo && t.on) { const w = ctx.measureText(bare(s)).width; ctx.fillStyle = INK.bg; ctx.fillRect(t.align === "left" ? -2 : -w - 2, -size / 2, w + 4, size); continue; }
      if (halo) { ctx.strokeStyle = INK.bg; ctx.lineWidth = Math.max(3, size * 0.3); ctx.strokeText(bare(s), 0, 0); continue; }
      ctx.fillStyle = ctx.strokeStyle = resolve(col);
      if (/[~_^]\{/.test(s)) drawMarkup(s, size, t.align); else ctx.fillText(s, 0, 0);
    }
    ctx.globalAlpha = 1; ctx.lineJoin = "miter";
  }

  const px = () => ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  // ------------------------------------------------------------------ painting
  // a hidden part that is picked is drawn in full; otherwise what is hidden stays hidden, so no line ends in nothing
  const whole = sel => sel.kind === "part" && [...sel.parts].some(r => lodOf.get(r) > 0);
  function circuit(r, sel, vis, alpha) {
    const d = detail(r), minW = 1 / cam.s, cover = A || B || C ? 1 - smooth(...STEP.boxed, r) : 0;
    ctx.setTransform(cam.s * DPR, 0, 0, cam.s * DPR, cam.x * DPR, cam.y * DPR); ctx.lineJoin = "miter"; ctx.miterLimit = 4;
    const run = (list, k, all) => { for (const b of list) { if (!vis[b.a]) continue; const o = all ? 1 : b.lod < 0 ? 1 - d[-b.lod] : d[b.lod]; if (o < 0.02) continue; ctx.globalAlpha = alpha * k * o;
      if (b.fill) { ctx.fillStyle = b.fill; ctx.fill(b.path); } if (b.stroke) { ctx.strokeStyle = b.stroke; ctx.lineWidth = Math.max(b.w, minW); ctx.lineCap = b.cap; ctx.stroke(b.path); } } };
    run(BATCH, sel ? 0.15 : 1);
    // a named box stands in for parts that only follow from other choices
    if (cover > 0.02 && d[1] > 0.02) D.areas.forEach((a, i) => { if (!vis[i]) return; for (const b of a.boxes || []) {
      const x = (b.b[0] + a.ox) * cam.s + cam.x, y = (b.b[1] + a.oy) * cam.s + cam.y, w = (b.b[2] - b.b[0]) * cam.s, h = (b.b[3] - b.b[1]) * cam.s, fits = z => { const l = wrap(b.t, z, w - 6); return l.every(l => textW(l, z) < w - 2) && l.length * z * 1.15 <= h; }; let size = Math.min(11, w / 5, h * 0.7); while (size > 7 && !fits(size)) size = Math.max(7, size - 0.5);
      px(); ctx.globalAlpha = alpha * cover * d[1]; ctx.fillStyle = INK.bg; ctx.fillRect(x, y, w, h); ctx.globalAlpha *= sel ? 0.25 : 1; ctx.strokeStyle = INK.ink3; ctx.lineWidth = 1.2; ctx.strokeRect(x, y, w, h);
      const ls = wrap(b.t, size, w - 6); if (size >= 7 && ls.every(l => textW(l, size) < w - 2) && ls.length * size * 1.15 <= h) { ctx.fillStyle = INK.ink2; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ls.forEach((l, j) => { textW(l, size); ctx.fillText(l, x + w / 2, y + h / 2 + (j - (ls.length - 1) / 2) * size * 1.15); }); }
    } });
    ctx.setTransform(cam.s * DPR, 0, 0, cam.s * DPR, cam.x * DPR, cam.y * DPR);
    if (sel) run(litBatches(sel), 1, whole(sel));
    bridges(r, sel, vis, alpha);
    paintTexts(r, sel, vis, alpha);
  }
  // ------------------------------------------------------------------ lines that cross without being joined
  // the upper line gets a see-through edge where it passes over the other
  function hop(x, y, flat, top, low, strong) {          // top, low: { c: colour, w: width, o: opacity }
    const gap = 2.5, part = h => { ctx.beginPath(); if (flat) { ctx.moveTo(x - h, y); ctx.lineTo(x + h, y); } else { ctx.moveTo(x, y - h); ctx.lineTo(x, y + h); } ctx.stroke(); };
    ctx.lineCap = "butt"; ctx.globalAlpha = 0.8 * strong; ctx.strokeStyle = INK.bg; ctx.lineWidth = top.w + 2 * gap; part(low.w / 2 + 0.75);
    ctx.globalAlpha = top.o * strong; ctx.strokeStyle = top.c; ctx.lineWidth = top.w; part(low.w / 2 + 1.25);
  }
  // between the blocks: lines is [{ q: points, c, w, o, id }], in the order they were drawn
  function hops(lines) {
    const H = [], U = []; px();
    lines.forEach((l, n) => l.q.forEach(([x, y], i) => { if (!i) return; const [u, v] = l.q[i - 1]; if (Math.abs(y - v) < 0.1) H.push({ l, n, y, lo: Math.min(x, u), hi: Math.max(x, u) }); else U.push({ l, n, x, lo: Math.min(y, v), hi: Math.max(y, v) }); }));
    for (const h of H) if (h.y > -5 && h.y < H_()) for (const u of U) if (h.l.id !== u.l.id && u.x > h.lo + 2 && u.x < h.hi - 2 && h.y > u.lo + 2 && h.y < u.hi - 2) {
      const tip = t => t.l.head && Math.hypot(t.l.head.x - u.x, t.l.head.y - h.y) < t.l.head.L + 4, flat = tip(h) !== tip(u) ? tip(h) : h.n > u.n, top = (flat ? h : u).l;   // an arrowhead stays whole
      hop(u.x, h.y, flat, top, (flat ? u : h).l, 1); if (tip(flat ? h : u)) { ctx.globalAlpha = top.o; ctx.fillStyle = top.head.c; top.head.draw(); }
    }
    ctx.globalAlpha = 1;
  }
  const H_ = () => cv.clientHeight + 5;
  const crossings = [];                                 // in the circuits: per area, [line across, line down]
  function findCrossings() {
    D.areas.forEach((_, a) => {
      const ws = PRIMS.filter(p => p.a === a && p.role === "net" && p.pts && p.pts.length === 4 && !p.part && p.cap === "square" && p.lod >= 0), flat = ws.filter(p => Math.abs(p.pts[1] - p.pts[3]) < 0.02), up = ws.filter(p => Math.abs(p.pts[0] - p.pts[2]) < 0.02), e = 0.3;
      crossings[a] = flat.flatMap(h => up.filter(u => u.net !== h.net && u.pts[0] > Math.min(h.pts[0], h.pts[2]) + e && u.pts[0] < Math.max(h.pts[0], h.pts[2]) - e && h.pts[1] > Math.min(u.pts[1], u.pts[3]) + e && h.pts[1] < Math.max(u.pts[1], u.pts[3]) - e).map(u => [h, u]));
    });
  }
  function bridges(r, sel, vis, alpha) {
    const strong = alpha * smooth(0.22, 0.32, r); if (strong < 0.02) return; const d = detail(r); px();
    const look = p => ({ c: resolve(p.stroke), w: Math.max(1, p.w * K * cam.s), o: d[p.lod] * (sel && !litTest(sel, p.role, p.net, p.part) ? 0.15 : 1) });
    crossings.forEach((list, a) => { if (vis[a]) for (const [h, u] of list) {
      const x = u.pts[0] * cam.s + cam.x, y = h.pts[1] * cam.s + cam.y; if (x < -9 || y < -9 || x > W + 9 || y > H_()) continue;
      const A = look(h), B = look(u); if (Math.min(d[h.lod], d[u.lod]) < 0.5) continue; const flat = A.o !== B.o ? A.o > B.o : isGround(u.net) || !isGround(h.net); hop(x, y, flat, flat ? A : B, flat ? B : A, strong);
    } });
    ctx.globalAlpha = 1;
  }
  function paintAll() {
    const r = K * cam.s, sel = current();
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.fillStyle = INK.bg; ctx.fillRect(0, 0, cv.width, cv.height);
    if (C) return O.paint(sel);
    const vis = D.areas.map(a => onScreen(B ? M.boxAt(a) : a.box)), lit = litBlocks(sel);
    if (A) circuit(r, sel, vis, 1); else M.paint(r, sel, vis, () => circuit(r, sel, vis, 1), alpha => paintTexts(r, sel, vis, alpha));
    regionNames(vis, A ? 1 - smooth(0.36, 0.43, r) : 1 - smooth(0.08, 0.2, M.closed(r)), lit);
  }
  function regionNames(vis, far, lit) {
    px(); ctx.textAlign = "left"; ctx.textBaseline = "alphabetic"; if (far > 0.02) for (const g of regions) { if (!vis[g.a] || !g.at) continue; const x = g.at[0] + cam.x, yy = g.at[1] + cam.y, t = title(g.id); textW(t, 13, 500);
      ctx.globalAlpha = far * (lit && !lit.has(g.id) ? 0.25 : 1); ctx.strokeStyle = INK.bg; ctx.lineWidth = 5; ctx.strokeText(t, x, yy); ctx.fillStyle = INK.ink; ctx.fillText(t, x, yy); }
    ctx.globalAlpha = 1;
  }

  // ------------------------------------------------------------------ pointing, clicking, the legend
  function pickBlock(x, y) {               // undefined: let the page look for a part or a line
    if (A) return undefined;
    return B ? M.pick(x, y, K * cam.s) : O.pick(x, y);
  }
  function click(h) {
    if (h.kind === "back") { pinned = hover = null; unpinTip(); hideTip(); send(null, true); h.go(); return true; }
    if (C && h.block) h = { kind: "block", id: "+" + h.block };
    if (h.kind !== "block") return false;
    unpinTip(); hideTip(); hover = null; pinned = null;
    const s = blockSel(h.id); send(s, true);
    if (C) O.show(h.id.slice(1)); else if (B) { const a = h.id[0] === "+" && D.areas.find(a => a.name === h.id.slice(1)); if (a) flyTo(a.box, 50, 1e9, 0.42 / K); else flyToSel({ ...s, kind: "part", nets: new Set() }); }
    return true;
  }
  function tipOf(id) {
    const rs = [...blockSel(id).parts], chips = rs.filter(r => /^U\d/.test(r)).map(r => `${r} ${((D.byRef.get(r) || [{ part: {} }])[0].part.name || "").replace(/\n/g, " ")}`);
    const ls = B ? M.lanes().filter(l => "+" + l.a === id || "+" + l.b === id).map(l => `${[...new Set(l.w.map(w => w.t))].join(", ")} with ${M.nameOf("+" + l.a === id ? l.b : l.a)}`) : [];
    return `<div class="t-name">${esc(title(id))}</div><div class="t-pins">${rs.length} parts${chips.length ? "<br>" + chips.map(esc).join("<br>") : ""}</div>${ls.length ? `<div class="t-desc">${ls.slice(0, 9).map(esc).join("<br>")}</div>` : ""}`;
  }
  // ------------------------------------------------------------------ Z with the arrows: to the zoom where more, or less, is shown
  // named boxes open, every part is there, pin names have room, part numbers appear
  const STOPS = [...(A ? [0.35] : B ? [0.14, 0.23, 0.35] : []), 0.53, 0.8, 1.2, 1.75];
  let aim = null;                            // the zoom it is on its way to
  function glide(to) {
    const a = { ...cam }, t0 = performance.now(), f = to.s / a.s, flat = Math.abs(f - 1) < 1e-3, px_ = flat ? 0 : (to.x - a.x * f) / (1 - f), py = flat ? 0 : (to.y - a.y * f) / (1 - f);
    const step = anim = now => {
      if (anim !== step) return; const k = clamp01((now - t0) / 380), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2, g = Math.pow(f, e);
      if (k === 1) Object.assign(cam, to); else if (flat) { cam.x = a.x + (to.x - a.x) * e; cam.y = a.y + (to.y - a.y) * e; } else { cam.s = a.s * g; cam.x = px_ - (px_ - a.x) * g; cam.y = py - (py - a.y) * g; }
      interactingUntil = k < 1 ? now + 100 : 0; paint(); if (k < 1) requestAnimationFrame(step); else { anim = null; saveView(); }
    };
    requestAnimationFrame(step); return step;
  }
  const clamp01 = v => Math.max(0, Math.min(1, v));
  function zoomStep(dir, at) {
    hideTip();
    if (C && !O.open) { if (dir > 0) { const h = at && O.pick(at.x, at.y); O.show(h && h.kind === "block" ? h.id.slice(1) : O.last || D.areas[0].name); } return; }
    const F = frameOf(), s0 = fitScale(D.extent, 24), b = D.extent, home = C ? O.home() : { s: s0, x: W / 2 - (b[0] + b[2]) / 2 * s0, y: H / 2 - (b[1] + b[3]) / 2 * s0 };
    const now = anim && aim && anim === aim.step ? aim.s : cam.s, S = [home.s, ...STOPS.map(r => r / K).filter(s => s > home.s * 1.08)], s = dir > 0 ? S.find(s => s > now * 1.03) : S.filter(s => s < now / 1.03).pop();
    if (!s) { if (C && dir < 0) { aim = null; O.show(null); } return; }
    const m = at && at.x > F.x && at.x < F.x + F.w && at.y > F.y && at.y < F.y + F.h ? at : { x: F.x + F.w / 2, y: F.y + F.h / 2 }, f = s / cam.s;
    if (B) { if (s === home.s) M.fly(D.extent, 24, 1e9); else M.travel(s, M.hold(m.x, m.y), m.x, m.y); aim = { s, step: anim }; return; }
    aim = { s, step: glide(s === home.s ? home : { s, x: m.x - (m.x - cam.x) * f, y: m.y - (m.y - cam.y) * f }) };
  }
  // before something is shown: make sure its block is open (c); true when the page need not fly any further
  function reveal(sel) {
    if (!C) return;
    const ids = sel.kind === "block" ? null : litAreas(sel); if (ids && ids.size && !ids.has(O.open)) O.show([...ids][0]);
  }
  function legend(box, head) {
    head("Blocks");
    for (const b of C ? D.areas.map(a => ({ id: "+" + a.name, title: a.title })) : D.blocks) {
      const el = document.createElement("button"); el.className = "lg-area"; el.textContent = b.title; box.append(el); const sel = blockSel(b.id);
      el.onpointerenter = () => { if (!pinned) { hover = sel; hoverBlock = b.id; draw(); send(sel, false); } };
      el.onpointerleave = () => { hoverBlock = null; if (!pinned) { hover = null; draw(); send(null, false); } };
      el.onclick = () => { if (A) { const again = selKey(pinned) === selKey(sel); pinned = again ? null : sel; hover = null; draw(); send(pinned, true); if (!again) flyToSel(sel); } else click({ kind: "block", id: b.id }); };
    }
  }
  return { load, prepare, attached: s => C ? O.attached(s) : s, paint: paintAll, pick: pickBlock, click, tipOf, reveal, legend, blockSel, hold: B && M.hold, put: B && M.put, fly: B && M.fly, now: b => B ? M.onto(b) : b, whole: () => C && O.whole, refit: () => { anim = null; Object.assign(cam, O.home()); }, zoomStep, frame: () => C ? O.frame() : { x: 0, y: 0, w: W, h: H }, isOpen: i => !C || D.areas[i].name === O.open, overview: () => C && !O.open, show: id => O.show(id),
           hide: p => { const r = K * cam.s; return detail(r)[p.lod || 0] < 0.5; }, showsAll: C, bundleTip: h => (B ? M : O).tip(h), unwarp: (x, y) => B ? M.unwarp(x, y) : [x, y], get minS() { return B ? 0.42 / K : 0; } };
})();
if (VARIANT === "c") addEventListener("keydown", e => { if (e.key === "Escape" && !pinned && !V.overview() && e.target.tagName !== "INPUT") V.show(null); });       // Esc: first lets go of what is picked, then back to all blocks
// hold Z and press the up or down arrow
if (V) addEventListener("DOMContentLoaded", () => {
  let at = null; const typing = e => e.target.tagName === "INPUT";
  addEventListener("keydown", e => {
    if (typing(e) || e.metaKey || e.ctrlKey || e.altKey) return; if (/^z$/i.test(e.key) && !V.still && D) { hoverAt(-1e5, -1e5, 0, 0); V.still = true; }        // nothing lights up under the mouse meanwhile
    if (!V.still || !D || !/^Arrow(Up|Down)$/.test(e.key)) return; e.preventDefault(); if (!e.repeat || !anim) V.zoomStep(e.key === "ArrowUp" ? 1 : -1, at);
  });
  addEventListener("keyup", e => { if (/^z$/i.test(e.key)) V.still = false; }); addEventListener("blur", () => { V.still = false; });
  cv.addEventListener("pointermove", e => { const r = cv.getBoundingClientRect(); at = { x: e.clientX - r.left, y: e.clientY - r.top }; }); cv.addEventListener("pointerleave", () => { at = null; });
  // beside the 3D board: the keys go to the side the mouse is on, unless someone is typing on the other
  cv.addEventListener("pointerenter", () => { try { const f = parent !== window && parent.document.activeElement; if (f && !(f.contentDocument && f.contentDocument.activeElement.tagName === "INPUT")) focus(); } catch {} });
});
// the switch, always there while we choose
addEventListener("DOMContentLoaded", () => {
  const el = document.createElement("div"); el.className = "variants";
  el.innerHTML = [["", "now"], ["a", "A map"], ["b", "B morph"], ["c", "C open a block"]].map(([v, t]) => { const q = new URLSearchParams(location.search); v ? q.set("variant", v) : q.delete("variant"); return `<a href="?${q}"${v === VARIANT ? ' class="on"' : ""}>${t}</a>`; }).join("");
  document.body.append(el);
});
