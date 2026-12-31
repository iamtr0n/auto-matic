/* The floor plan: rooms, furniture as the robot sees it, no-go zones, photo spots and the robot with what its camera sees.
   Drag to move it, pinch or scroll to zoom. Map metres have y up, the drawing has y down. */
const NS = 'http://www.w3.org/2000/svg', VIEW = 1.9; // m, how far the drawn camera beam reaches
const s = (tag, at = {}, ...kids) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); e.append(...kids); return e; };
const points = b => b.map(p => `${p[0]},${-p[1]}`).join(' ');
export const inside = (b, x, y) => { let hit = false; for (let i = 0, j = b.length - 1; i < b.length; j = i++) if ((b[i][1] > y) !== (b[j][1] > y) && x < (b[j][0] - b[i][0]) * (y - b[i][1]) / (b[j][1] - b[i][1]) + b[i][0]) hit = !hit; return hit; };
/* a name goes where the room is widest, not where its corners average */
function middle(b) {
  const xs = b.map(p => p[0]), ys = b.map(p => p[1]), y0 = Math.min(...ys), y1 = Math.max(...ys); let best = [(Math.min(...xs) + Math.max(...xs)) / 2, (y0 + y1) / 2, 0];
  for (let i = 3; i <= 17; i++) {
    const y = y0 + (y1 - y0) * i / 20, cut = []; for (let k = 0, j = b.length - 1; k < b.length; j = k++) if ((b[k][1] > y) !== (b[j][1] > y)) cut.push((b[j][0] - b[k][0]) * (y - b[k][1]) / (b[j][1] - b[k][1]) + b[k][0]);
    cut.sort((p, q) => p - q); for (let k = 0; k + 1 < cut.length; k += 2) { const w = cut[k + 1] - cut[k], fair = w - Math.abs(i - 10) * 0.05; if (fair > best[2]) best = [(cut[k] + cut[k + 1]) / 2, y, fair, w]; }
  }
  return best;
}

export class FloorMap {
  /* tap(x, y), aim(x, y): dragged from a new spot; pick(name): a spot was chosen */
  constructor(svg, { tap, aim, pick }) {
    Object.assign(this, { svg, tap, aim, pick, placing: false, box: null, fit: null, cells: null });
    const id = 'beam' + Math.random().toString(36).slice(2, 8);
    this.layer = Object.fromEntries(['rooms', 'marks', 'zones', 'names', 'goal', 'beam', 'spots', 'draft', 'robot'].map(n => [n, s('g', { class: n })]));
    svg.append(s('defs', {}, s('radialGradient', { id, gradientUnits: 'userSpaceOnUse', cx: 0, cy: 0, r: VIEW }, s('stop', { offset: 0, class: 'beam-in' }), s('stop', { offset: 1, class: 'beam-out' }))), ...Object.values(this.layer));
    const a = 62 * Math.PI / 180, x = Math.cos(a) * VIEW, y = Math.sin(a) * VIEW;
    this.layer.beam.append(s('path', { d: `M0 0L${x} ${-y}A${VIEW} ${VIEW} 0 0 1 ${x} ${y}Z`, fill: `url(#${id})` }));
    this.layer.robot.append(s('circle', { r: 0.19, class: 'body' }), s('path', { d: 'M.13 0L-.05 .09L-.01 0L-.05 -.09Z', class: 'nose' })); this.layer.robot.style.display = this.layer.beam.style.display = 'none';
    this.hands();
    new ResizeObserver(() => this.frame()).observe(svg);
  }

  at(e) { const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(this.svg.getScreenCTM().inverse()); return [p.x, -p.y]; }

  hands() {
    const f = new Map(), svg = this.svg; let far = 0, from = null;
    const mid = () => { const [a, b = a] = [...f.values()]; return { x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, d: Math.hypot(a[0] - b[0], a[1] - b[1]) }; };
    svg.addEventListener('pointerdown', e => { if (!this.box || e.target.closest('.spot')) return; f.set(e.pointerId, [e.clientX, e.clientY]); far = f.size > 1 ? 99 : 0; from = this.at(e); svg.setPointerCapture(e.pointerId); if (this.placing && f.size === 1) this.tap(...from); });
    svg.addEventListener('pointermove', e => {
      if (!f.has(e.pointerId)) return; const a = mid(); f.set(e.pointerId, [e.clientX, e.clientY]); const b = mid(); far += Math.abs(b.x - a.x) + Math.abs(b.y - a.y);
      if (this.placing && f.size === 1) { if (far > 8) this.aim(...this.at(e)); return; }
      if (far < 6) return; const m = svg.getScreenCTM().a; this.zoom(a.d > 20 && b.d > 20 ? a.d / b.d : 1, b.x, b.y, (a.x - b.x) / m, (a.y - b.y) / m);
    });
    const up = e => { if (!f.delete(e.pointerId)) return; if (e.type === 'pointerup' && far < 6 && !this.placing) this.tap(...from); };
    ['pointerup', 'pointercancel'].forEach(n => svg.addEventListener(n, up));
    svg.addEventListener('wheel', e => { if (!this.box) return; e.preventDefault(); this.zoom(Math.exp(e.deltaY * 0.0015), e.clientX, e.clientY, 0, 0); }, { passive: false });
  }

  zoom(k, cx, cy, dx, dy) {
    const [x, y, w, h] = this.box, full = this.fit[2], size = Math.max(full / 8, Math.min(full, w * k)); k = size / w; const p = new DOMPoint(cx, cy).matrixTransform(this.svg.getScreenCTM().inverse());
    const hold = (v, size, lo, room) => size >= room ? lo + (room - size) / 2 : Math.max(lo, Math.min(lo + room - size, v)); const W = w * k, H = h * k;
    this.view([hold(p.x - (p.x - x) * k + dx, W, this.fit[0], this.fit[2]), hold(p.y - (p.y - y) * k + dy, H, this.fit[1], this.fit[3]), W, H]);
  }
  view(box) { this.box = box; this.svg.setAttribute('viewBox', box.map(v => +v.toFixed(3)).join(' ')); this.svg.style.setProperty('--m', `${box[2] / this.svg.clientWidth || 0.01}px`); } // --m: metres in one pixel, so that text keeps its size
  whole() { if (this.fit) this.view([...this.fit]); }
  /* the frame takes the shape of the place it is shown in */
  frame() {
    const all = (this.rooms || []).flatMap(r => r.b), W = this.svg.clientWidth, H = this.svg.clientHeight; if (!all.length || !W || !H) return;
    const xs = all.map(p => p[0]), ys = all.map(p => -p[1]), x = Math.min(...xs) - 0.4, y = Math.min(...ys) - 0.4, w = Math.max(...xs) + 0.4 - x, h = Math.max(...ys) + 0.4 - y, k = Math.max(w / W, h / H);
    this.fit = [x - (W * k - w) / 2, y - (H * k - h) / 2, W * k, H * k]; this.whole();
  }

  plan({ rooms, zones, spots }) {
    const shape = JSON.stringify(rooms), first = shape !== this.shape; this.shape = shape; this.rooms = rooms; this.spots = spots;
    this.layer.rooms.replaceChildren(...rooms.map(r => s('polygon', { points: points(r.b) })));
    this.layer.zones.replaceChildren(...zones.map(z => s('polygon', { points: points(z.b), class: z.kind }, s('title', {}, z.kind === 'stairs' ? 'Stairs' : 'No-go zone'))));
    this.layer.names.replaceChildren(...rooms.map(r => { const [x, y, , w] = middle(r.b), t = s('text', { x, y: -y }, r.name); t.style.setProperty('--fit', `${Math.max(0.14, (w || 2) * 1.7 / Math.max(6, r.name.length))}px`); return t; }));
    this.draw(); if (first) this.frame();
  }
  draw() {
    this.layer.spots.replaceChildren(...(this.spots || []).filter(p => p.name !== this.draft?.old).map(p => {
      const g = s('g', { class: `spot ${p.use || 'other'}${p.name === this.chosen ? ' on' : ''}`, transform: `translate(${p.x} ${-p.y})`, tabindex: 0, role: 'button', 'aria-label': `Spot ${p.name}` }, this.pin(p.h), s('circle', { r: 0.3, class: 'reach' }));
      const go = () => this.pick(p.name); g.addEventListener('click', go); g.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } }); return g;
    }));
    const d = this.draft; this.layer.draft.replaceChildren(...d && d.x != null ? [s('g', { transform: `translate(${d.x} ${-d.y})` }, s('circle', { r: 0.28, class: 'room' + (d.tight ? ' tight' : '') }), this.pin(d.h, 1.1))] : []);
  }
  /* a drop with its point towards what it looks at */
  pin(h, far = 0.42) { const g = s('g', { transform: `rotate(${-h})`, class: 'pin' }, s('line', { x1: 0, y1: 0, x2: far, y2: 0 }), s('path', { d: `M${far + 0.12} 0L${far - 0.04} .1L${far - 0.04} -.1Z` }), s('circle', { r: 0.12 })); return g; }

  /* one bit for each cell, bottom row first */
  furniture(m) {
    if (!m) { this.cells = null; this.layer.marks.replaceChildren(); return; }
    const raw = atob(m.bits), c = Object.assign(document.createElement('canvas'), { width: m.w, height: m.h }), g = c.getContext('2d'), img = g.createImageData(m.w, m.h), full = (x, y) => { const i = y * m.w + x; return x >= 0 && y >= 0 && x < m.w && y < m.h && raw.charCodeAt(i >> 3) >> (i & 7) & 1; };
    for (let y = 0; y < m.h; y++) for (let x = 0; x < m.w; x++) if (full(x, y)) img.data.set([126, 176, 188, 255], ((m.h - 1 - y) * m.w + x) * 4);
    g.putImageData(img, 0, 0); this.cells = { ...m, full };
    this.layer.marks.replaceChildren(s('image', { x: m.x, y: -(m.y + m.h * m.cell), width: m.w * m.cell, height: m.h * m.cell, href: c.toDataURL(), preserveAspectRatio: 'none' })); if (this.draft) this.draw();
  }
  /* something stands within its reach: there it often cannot turn */
  tight(x, y, reach = 0.27) {
    const m = this.cells; if (!m) return false; const r = Math.ceil(reach / m.cell), cx = Math.floor((x - m.x) / m.cell), cy = Math.floor((y - m.y) / m.cell); let n = 0;
    for (let j = -r; j <= r; j++) for (let i = -r; i <= r; i++) if (i * i + j * j <= r * r && m.full(cx + i, cy + j)) n++; return n > 3;
  }

  /* free metres in front of the robot, as wide as it is. Only what is on its map: a chair that moved since then is not */
  ahead(max = 0.7) {
    const m = this.cells, p = this.pos; if (!m || !p || p[2] == null) return max; const a = p[2] * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
    for (let d = 0.17; d < 0.17 + max; d += m.cell) { let n = 0; for (let w = -0.15; w <= 0.15; w += m.cell) if (m.full(Math.floor((p[0] + c * d - s * w - m.x) / m.cell), Math.floor((p[1] + s * d + c * w - m.y) / m.cell))) n++; if (n > 1) return d - 0.17; }
    return max;
  }

  robot(at) {
    this.pos = at; const on = !!at; this.layer.robot.style.display = on ? '' : 'none'; this.layer.beam.style.display = on && at[2] != null ? '' : 'none'; if (!on) return;
    this.turn = this.turn == null ? -(at[2] || 0) : this.turn + (((-(at[2] || 0) - this.turn) % 360) + 540) % 360 - 180; // the short way round
    const t = `translate(${at[0]}px,${-at[1]}px) rotate(${this.turn}deg)`; this.layer.robot.style.transform = t; this.layer.beam.style.transform = t;
    if (this.goal && Math.hypot(at[0] - this.goal[0], at[1] - this.goal[1]) < 0.2) this.target(null);
  }
  target(p) { this.goal = p; this.layer.goal.replaceChildren(...p ? [s('circle', { cx: p[0], cy: -p[1], r: 0.22 }), s('circle', { cx: p[0], cy: -p[1], r: 0.06, class: 'dot' })] : []); }
}
